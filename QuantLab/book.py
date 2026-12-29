"""Backward-only 5-level snapshot features. One instrument/continuous segment per call.
References for event flow and queue imbalance: arXiv 1011.6402, 1907.06230, 1512.03492.
Additional transforms are hypotheses. This is not a fill or profit simulator.
"""
import numpy as np
import pandas as pd

GLOSSARY = (
    "高频｜同一品种、连续交易段内，t 表示当前快照，前缀 Δ 表示相邻快照之差，′ 表示上一快照。"
    "h=相邻时间差（秒）。Σ₈、μ₈、σ₈、ρ₁₆ 分别为含当前值的向后 8 项和、均值、总体标准差及向后 16 项相关，"
    "下标可换，窗口不满或缺数据时留空。bp=万分之一。bᵢ、aᵢ 为买、卖第 i 档价，Bᵢ、Aᵢ 为相应挂量，"
    "m=(a₁+b₁)/2，s=10000(a₁−b₁)/m，r=10000·Δln(m)。"
    "Dᵇ、Dᵃ 分别为买卖五档总量，D=Dᵇ+Dᵃ，d=B₁+A₁，Iₖ=前 k 档买卖总量差除以总和。"
    "每档净变化 eᵢ=Bᵢ·1[bᵢ≥bᵢ′]−Bᵢ′·1[bᵢ≤bᵢ′]−Aᵢ·1[aᵢ≤aᵢ′]+Aᵢ′·1[aᵢ≥aᵢ′]。"
    "nᵢ=2eᵢ/(Bᵢ+Aᵢ+Bᵢ′+Aᵢ′)，x=2Σᵢeᵢ/(D+D′)。档位默认 1 至 5。"
    "U、V 为前一快照至当前快照间的主动买、主动卖成交量，T=U+V，F=U−V。量的单位与原始输入一致，"
    "买卖盘及成交量须用同一单位。快照流仅为代理，缺少中间事件时不能分辨撤单、成交及队列先后。"
)


def _div(n, d):
    return n / d.where(d.ne(0))


def _rho(x, y, w=16):
    """Centered dot products keep constant windows unambiguously missing."""
    out = np.full(len(x), np.nan)
    if len(x) >= w:
        def center(s):
            a = np.lib.stride_tricks.sliding_window_view(s.to_numpy(float), w)
            a = a - a[:, :1]
            return a - a.mean(axis=1, keepdims=True)
        a, b = center(x), center(y)
        denom = np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
        np.divide((a * b).sum(axis=1), denom, out=out[w-1:], where=denom > 0)
    return pd.Series(out.clip(-1, 1), index=x.index)


def _spectrum(series, w=16):
    """PCA on 16x5 trailing normalized flow windows. No full-sample fitting."""
    mat = np.column_stack(series)
    out = np.full((len(mat), 2), np.nan)
    if len(mat) >= w:
        windows = np.lib.stride_tricks.sliding_window_view(mat, w, axis=0)
        for start in range(0, len(windows), 4096):
            x = windows[start:start+4096]
            valid = np.isfinite(x).all(axis=(1, 2))
            x = x[valid]
            x = x - x[:, :, :1]
            x -= x.mean(axis=2, keepdims=True)
            vals = np.linalg.eigvalsh(x @ x.transpose(0, 2, 1)).clip(min=0)
            total = vals.sum(axis=1)
            ok = total > 0
            p = vals[ok] / total[ok, None]
            rows = start + w - 1 + np.flatnonzero(valid)[ok]
            out[rows, 0] = p[:, -1]
            out[rows, 1] = 1 / np.square(p).sum(axis=1)
    return pd.Series(out[:, 0], index=series[0].index), pd.Series(out[:, 1], index=series[0].index)


def compute(g, add):
    """g must be time-sorted, RangeIndex, 5 positive distinct levels on each side."""
    clock, l1, l5 = "ts", "bid1,ask1,bq1,aq1", "bid1…5,ask1…5,bq1…5,aq1…5"
    trades = "buy_qty,sell_qty"
    h = g["ts"].diff().dt.total_seconds()
    if g["ts"].isna().any() or h.le(0).any():
        raise ValueError("单一连续交易段内 ts 必须严格递增且无缺失")
    book = [g[[f"{name}{i}" for i in range(1, 6)]].to_numpy(dtype=float, na_value=np.nan)
            for name in ("bid", "ask", "bq", "aq")]
    bid, ask, B, A = book
    if (any(not np.isfinite(a).all() or (a <= 0).any() for a in book)
            or (np.diff(bid, axis=1) >= 0).any() or (np.diff(ask, axis=1) <= 0).any()
            or (bid[:, 0] >= ask[:, 0]).any()):
        raise ValueError("连续交易五档价格与数量必须有限、为正，价格有序且未锁定或交叉")
    def s(arr):
        return pd.Series(arr, index=g.index, dtype=float)
    def emit(k, data, group, formula, meaning, unit, window, req, caveat):
        arr = s(data).where(lambda a: np.isfinite(a))
        add("hf_" + k, arr, group, formula, meaning, unit, window, req, caveat)

    b, a, qb, qa = [s(x[:, 0]) for x in book]
    db, da = s(B.sum(axis=1)), s(A.sum(axis=1))
    m, d, D = (b+a)/2, qb+qa, db+da
    spread, r = 1e4*(a-b)/m, 1e4*np.log(m/m.shift())
    i1, i5 = (qb-qa)/d, (db-da)/D
    positions = np.arange(1., 6.)
    pace = "采样间隔由行情源与采集方式共同决定，不等于真实委托到达强度。"
    for key, val, formula, meaning, unit, w in [
        ("elapsed_s", h, "h=t−t′", "相邻快照相隔多久，可标出停顿或不规则抽样。", "秒", 1),
        ("snapshot_rate_8", 8/h.rolling(8).sum(), "8/Σ₈h", "过去八次更新的每秒观察频率。", "次/秒", 8),
        ("interval_cv_8", h.rolling(8).std(ddof=0)/h.rolling(8).mean(),
         "σ₈(h)/μ₈(h)", "报价采样节奏的不均匀程度。", "比值", 8)]:
        emit(key, val, "高频 · 采样", formula, meaning, unit, f"{w} 个间隔", clock, pace)

    top = "不含手续费、订单延迟、隐含流动性及自身冲击。"
    emit("spread_bp", spread, "高频 · 报价", "s=10000(a₁−b₁)/m", "立即跨过双边报价的相对价差。", "bp", "当前", l1, top)
    emit("spread_change", spread.diff(), "高频 · 报价", "Δs", "价差在扩张还是收缩。", "bp", "1 个间隔", l1, top)
    past = spread.shift().rolling(16)
    sd = past.std(ddof=0).where(past.max() != past.min())
    emit("spread_z", _div(spread-past.mean(), sd.where(sd > 1e-12)), "高频 · 报价",
         "(s−μ₁₆(s′))/σ₁₆(s′)", "当前价差相对先前常态有多异常。", "标准差", "此前 16 帧及当前", l1, "历史标准差≤10⁻¹² bp 时留空。")
    emit("weighted_mid_gap", spread*i1/2, "高频 · 报价", "10000·[(a₁B₁+b₁A₁)/d−m]/m=s·I₁/2",
         "以对侧最优挂量加权后的报价重心相对中价的偏离。", "bp", "当前", l1, "简单加权中价偏离，不是经状态转移估计的未来价格。")

    shape = "高频 · 五档形状"
    visible = "仅反映此刻可见挂单，可能随后撤销或移价。"
    for k, arr, formula, meaning, req in [
        ("depth_l1", d, "d=B₁+A₁", "最优双边合计挂量。", l1),
        ("bid_depth_5", db, "Dᵇ=ΣᵢBᵢ", "五档内可见买方承接量。", l5),
        ("ask_depth_5", da, "Dᵃ=ΣᵢAᵢ", "五档内可见卖方供应量。", l5)]:
        emit(k, arr, shape, formula, meaning, "数量", "当前", req, visible)
    for k in [1, 2, 3, 4, 5]:
        v1, v2 = B[:, :k].sum(axis=1), A[:, :k].sum(axis=1)
        emit(f"imbalance_l{k}", (v1-v2)/(v1+v2), shape, f"Σᵢ≤{k}(Bᵢ−Aᵢ)/Σᵢ≤{k}(Bᵢ+Aᵢ)",
             f"前 {k} 档累计队列不平衡，正值表示该深度买方挂量较多。", "−1 至 1", "当前", l1 if k == 1 else l5, visible)
    emit("imbalance_weighted", ((B-A)/positions).sum(axis=1)/((B+A)/positions).sum(axis=1),
         shape, "Σᵢ[(Bᵢ−Aᵢ)/i] / Σᵢ[(Bᵢ+Aᵢ)/i]", "按档位倒数衰减的买卖压力，近档占比更高。", "−1 至 1", "当前", l5, "权重为待检验假设，非成交概率。")
    emit("near_far_imb_gap", i1-(db-qb-da+qa)/(D-d), shape, "I₁−Σᵢ₌₂…₅(Bᵢ−Aᵢ)/Σᵢ₌₂…₅(Bᵢ+Aᵢ)",
         "第一档与后四档的压力差，正值表示买方相对优势更集中在第一档。", "−2 至 2", "当前", l5, visible)
    emit("top_depth_share", d/D, shape, "d/D", "双边五档中有多少数量位于最优档。", "占比", "当前", l5, visible)
    emit("imbalance_slope", ((B-A)/(B+A)) @ (positions-3)/10, shape, "Σᵢ[(i−3)(Bᵢ−Aᵢ)/(Bᵢ+Aᵢ)]/10",
         "五个单档压力对档位的最小二乘斜率，正值表示越往外层买方相对越强。", "每档", "当前", l5, "将档位等距离处理，真实价格间距可能不同。")
    for side, q, price, total, sign, text, Q, P, L in [
        ("bid", B, bid, db, -1, "买", "B", "b", "Dᵇ"), ("ask", A, ask, da, 1, "卖", "A", "a", "Dᵃ")]:
        part = q/total.to_numpy()[:, None]
        distances = sign*(price-price[:, :1])/m.to_numpy()[:, None]*1e4
        for key, val, formula, meaning, unit in [
            ("touch_share", part[:, 0], f"{Q}₁/{L}", "方最优档数量占该侧五档的比例。", "占比"),
            ("hhi", (part**2).sum(axis=1), f"Σᵢ({Q}ᵢ/{L})²", "方挂量集中度，接近 1 时单档占优。", "0.2 至 1"),
            ("centroid", (part*positions).sum(axis=1), f"Σᵢ i·{Q}ᵢ/{L}", "方按量加权的平均档位，越大表示挂量越靠后。", "档"),
            ("width", distances[:, -1], f"10000·|{P}₅−{P}₁|/m", "方五档价格跨度，反映覆盖的价格区间。", "bp"),
            ("max_gap", np.diff(distances, axis=1).max(axis=1), f"10000·maxᵢ₌₂…₅|{P}ᵢ−{P}ᵢ₋₁|/m", "方相邻两档最大空隙，提示潜在跳价区间。", "bp"),
            ("vwap_gap", (part*distances).sum(axis=1), f"10000·Σᵢ[{Q}ᵢ·|{P}ᵢ−{P}₁|]/({L}·m)", "方全五档量加权价格离最优报价的距离。", "bp")]:
            emit(side+"_"+key, val, shape, formula, text+meaning, unit, "当前", l5, visible)
        target = .1*np.minimum(db.shift(), da.shift())
        remain = target.to_numpy()[:, None]-(np.cumsum(q, axis=1)-q)
        take = np.minimum(np.maximum(remain, 0), q)
        impact = s((take*distances).sum(axis=1))/target
        emit("walk_"+("buy" if sign > 0 else "sell"), (spread/2+impact).where(total >= target),
             "高频 · 静态成本", f"Q=0.1·min(Dᵇ′,Dᵃ′)，10000·|按{P}由近及远取满Q的均价−m|/m",
             ("主动买入穿透卖盘" if sign > 0 else "主动卖出穿透买盘")+"的静态成本，含半边价差。", "bp", "当前和前一帧", l5,
             "假设可分割成交，五档不足则留空。仅是压力测试，未模拟排队及延迟。")

    motion = "高频 · 因果差分"
    deriv = "向后差分给出最近区间平均变化率。极短间隔会放大噪声，不能解读为未来方向。"
    v = r/h
    for key, val, formula, text, unit, req, w in [
        ("mid_velocity", v, "v=r/h", "中价对数收益的每秒变化率。", "bp/秒", l1, 1),
        ("mid_accel", 2*v.diff()/(h+h.shift()), "2Δv/(h+h′)", "相邻两个区间平均速度之差除以区间中点时间差，正值也可能只是跌速放缓。", "bp/秒²", l1, 2),
        ("mid_speed_8", r.rolling(8).sum()/h.rolling(8).sum(), "Σ₈r/Σ₈h", "过去八个间隔的时间加权方向速度。", "bp/秒", l1, 8),
        ("spread_speed", spread.diff()/h, "Δs/h", "每秒价差扩张量。", "bp/秒", l1, 1),
        ("imbalance_speed", i5.diff()/h, "ΔI₅/h", "五档相对买压的每秒净变化。", "每秒", l5, 1),
        ("bid_depth_speed", db.diff()/h, "ΔDᵇ/h", "可见买方五档总挂量的增减速度。", "数量/秒", l5, 1),
        ("ask_depth_speed", da.diff()/h, "ΔDᵃ/h", "可见卖方五档总挂量的增减速度。", "数量/秒", l5, 1)]:
        emit(key, val, motion, formula, text, unit, f"{w} 个间隔", req+",ts", deriv)
    for side, price, qty, text, P, Q in [("bid", b, qb, "买", "b", "B"), ("ask", a, qa, "卖", "a", "A")]:
        emit(side+"_queue_speed", (qty.diff()/h).where(price.diff() == 0), motion,
             f"若 Δ{P}₁=0 则 Δ{Q}₁/h", f"最优{text}价不变时该档挂量的净变化速度。", "数量/秒",
             "1 个间隔", l1+",ts", "换价时留空，无法拆解撤单、成交或新增。")

    vol = "高频 · 价格路径"
    noise = "按观察次数而非固定秒数计算，受抽样节奏与最小报价单位影响。"
    for w in (1, 8, 32):
        emit(f"mid_ret_{w}", r.rolling(w).sum(), vol, f"10000·ln(m[t]/m[t−{w}])", f"中价最近 {w} 个间隔的累计对数收益。", "bp", f"{w} 个间隔", l1, noise)
    for w in (8, 32):
        emit(f"realized_vol_{w}", (r**2).rolling(w).sum().pow(.5), vol, f"√(最近{w}项 r² 之和)", f"最近 {w} 个间隔累积的波动幅度，未年化。", "bp", f"{w} 个间隔", l1, noise)
    emit("downside_share", _div(r.clip(upper=0).pow(2).rolling(16).sum(), r.pow(2).rolling(16).sum()), vol,
         "Σ₁₆min(r,0)²/Σ₁₆r²", "下跌贡献的波动比例。", "占比", "16 个间隔", l1, "全程不变时留空。")
    emit("path_efficiency", _div(r.rolling(16).sum(), r.abs().rolling(16).sum()), vol,
         "Σ₁₆r/Σ₁₆|r|", "方向效率，接近正负一表示相应方向的单边路径。", "−1 至 1", "16 个间隔", l1, "全程不变时留空。")
    emit("mid_change_share", r.ne(0).astype(float).where(r.notna()).rolling(16).mean(), vol,
         "μ₁₆(1[r≠0])", "中价在多少比例的快照间发生变化。", "占比", "16 个间隔", l1, noise)
    emit("return_acf", _rho(r, r.shift()), vol, "ρ₁₆(r,r′)", "过去的相邻中价收益是否同向，负值表示短期反转倾向。", "相关系数", "17 个间隔", l1, "常数窗口留空，短窗口估计不稳。")

    flow = "高频 · 多档订单流"
    proxy = "相邻快照按同档位比较，价位跳动会重排档位。不能当作真实逐笔委托量。"
    norm, raw = [], []
    for i in range(5):
        pi, ai, qi, vi = [s(x[:, i]) for x in book]
        dp, da_ = pi.diff(), ai.diff()
        net = (qi*dp.ge(0)-qi.shift()*dp.le(0)-vi*da_.le(0)+vi.shift()*da_.ge(0))
        n = 2*net/(qi+vi+qi.shift()+vi.shift())
        norm.append(n)
        raw.append(net)
        emit(f"ofi_l{i+1}", net, flow, f"eᵢ（i={i+1}，定义见符号表）",
             f"第 {i+1} 档的单次净流量代理，买侧增强或卖侧削弱取正。", "数量", "1 个间隔", l1 if i == 0 else l5, proxy)
    e1, e5 = raw[0], sum(raw)
    x = 2*e5/(D+D.shift())
    emit("ofi_l1_norm", norm[0], flow, "n₁=2e₁/(d+d′)", "用两帧平均顶档量归一的净流量。", "比值", "1 个间隔", l1, proxy)
    emit("ofi_l5_norm", x, flow, "x=2Σᵢeᵢ/(D+D′)", "全部五档净流量代理相对于平均挂量的大小。", "比值", "1 个间隔", l5, proxy)
    emit("ofi_l1_sum_8", e1.rolling(8).sum(), flow, "Σ₈e₁", "八次观测的顶档累计净流量。", "数量", "8 个间隔", l1, proxy)
    emit("ofi_l5_sum_8", e5.rolling(8).sum(), flow, "Σ₈(Σᵢeᵢ)", "八次观测的五档累计净流量。", "数量", "8 个间隔", l5, proxy)
    emit("ofi_persistence", _div(x.rolling(16).sum(), x.abs().rolling(16).sum()), flow,
         "Σ₁₆x/Σ₁₆|x|", "净流方向持续性，接近零表示双向抵消。", "−1 至 1", "16 个间隔", l5, "全程零流量留空。")
    emit("ofi_near_far", _rho(norm[0], sum(norm[1:])/4), flow, "ρ₁₆(n₁,(n₂+n₃+n₄+n₅)/4)",
         "顶档净变化与外四档平均净变化的同步程度。", "相关系数", "16 个间隔", l5, "常数窗口留空，相关性不表示因果。")
    share, dim = _spectrum(norm)
    for key, arr, formula, meaning, unit in [
        ("flow_pca_share", share, "max(λᵢ)/Σᵢλᵢ", "五档归一化流量变化有多少可由单一主轴描述，不表达涨跌符号。", "0.2 至 1"),
        ("flow_effective_dim", dim, "(Σᵢλᵢ)²/Σᵢλᵢ²", "参与率维数，越接近五，变化越分散于多个正交方向。", "维")]:
        emit(key, arr, "高频 · 多维协方差", formula, meaning, unit, "16 个间隔", l5,
             "λᵢ 为过去 16 行五维向量 (n₁,…,n₅) 的样本协方差特征值。总方差为零留空，短窗口估计不稳。")

    U, V = (g[k].astype(float) if k in g else s(np.nan) for k in ("buy_qty", "sell_qty"))
    for u in (U, V):
        if (u.dropna() < 0).any() or not np.isfinite(u.dropna()).all():
            raise ValueError("主动成交量只能是非负有限数或缺失")
    paired = U.notna() & V.notna() & h.notna()
    U, V = U.where(paired), V.where(paired)
    T, F = U+V, U-V
    active = "高频 · 主动成交"
    unobs = "需同区间真实主动买卖量。未知、首帧和分母为零留空，未成交与数据缺失须区分。"
    for key, arr, formula, text, unit, w, req in [
        ("trade_net", F, "F=U−V", "主动买入与主动卖出的数量差。", "数量", 1, trades),
        ("trade_imb", _div(F, T), "F/T", "本区间主动交易方向偏好。", "−1 至 1", 1, trades),
        ("trade_imb_8", _div(F.rolling(8).sum(), T.rolling(8).sum()), "Σ₈F/Σ₈T", "按成交量加权的近期方向偏好。", "−1 至 1", 8, trades),
        ("trade_speed", T/h, "T/h", "总成交量的每秒强度。", "数量/秒", 1, trades+",ts"),
        ("trade_net_speed", F/h, "F/h", "主动买卖净量的每秒强度。", "数量/秒", 1, trades+",ts"),
        ("trade_net_accel", 2*(F/h).diff()/(h+h.shift()), "2Δ(F/h)/(h+h′)", "主动净买入速度在两个区间中点之间的变化率。", "数量/秒²", 2, trades+",ts"),
        ("trade_buy_load", U/qa.shift(), "U/A₁′", "主动买量相对前一帧卖一可见量的压力。", "比值", 1, trades+","+l1),
        ("trade_sell_load", V/qb.shift(), "V/B₁′", "主动卖量相对前一帧买一可见量的压力。", "比值", 1, trades+","+l1),
        ("trade_coverage", T.gt(0).astype(float).where(paired).rolling(16).mean(), "μ₁₆(1[T>0])", "过去区间内有主动成交记录的比例。", "占比", 16, trades)]:
        emit(key, arr, active, formula, text, unit, f"{w} 个间隔", req, unobs)

    cross = "高频 · 价量耦合"
    for key, xx, yy, formula, text, req, w in [
        ("ofi_return_corr", x, r, "ρ₁₆(x,r)", "净流与同期中价变化的联动程度。", l5, 16),
        ("lag_ofi_return_corr", x.shift(), r, "ρ₁₆(x′,r)", "历史上净流领先一帧时与后续价格变化的相关性。", l5, 17),
        ("trade_return_corr", F, r, "ρ₁₆(F,r)", "主动净成交与同期中价变化的一致程度。", l1+","+trades, 16),
        ("trade_ofi_corr", F, x, "ρ₁₆(F,x)", "主动净成交与盘口净变化的一致程度。", l5+","+trades, 16)]:
        emit(key, _rho(xx, yy), cross, formula, text, "相关系数", f"{w} 个间隔", req,
             "仅用已观察到的成对数据。缺失或任一侧恒定时留空，历史联动不代表未来可交易收益。")
    emit("pressure_agreement", i5*_div(F, T), cross, "I₅·F/T", "正值为可见压力与主动成交同向，负值为背离。", "−1 至 1", "1 个间隔", l5+","+trades,
         "不表达方向本身。成交量为零或未观测时留空。")
