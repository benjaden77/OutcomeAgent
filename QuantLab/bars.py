"""Closed-bar research features. Input is one contiguous, homogeneous trading clock."""
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

GLOSSARY = (
    "中频｜每期为一根已结束且口径一致的 K 线，时间导数按交易期计。"
    "O,H,L,C,V,A,M 是开高低收、成交量、成交额和同期基准收盘。B,S 为本期主动买、卖成交量，不能用委托量代替。"
    "p=ln C，r=Δp，m=Δln M，v=ln(1+V)，u=Δv，I=(B−S)/(B+S)。"
    "Δx=x[t]−x[t−1]，x[-k] 表示向过去移 k 期。"
    "sumₙ、avgₙ、minₙ、maxₙ、sdₙ、covₙ、corrₙ 含本期及之前 n−1 期，标准差与协方差用总体分母 n。"
    "zₙ(x)=(x−avgₙ(x)[-1])/sdₙ(x)[-1]。EMAₙ 从首个价格递推，更新率 2/(n+1)，前 n−1 期隐藏。"
    "波动与收益均未年化。完整窗口才计算，零分母、缺数据、常数相关均留空。"
    "多维向量 X=(r,u,I)，Z 为每维按相应窗口标准化，R=ZᵀZ/20，λ 为其特征值。"
)

def _ratio(x, y):
    return (x / y.where(y != 0)).replace([np.inf, -np.inf], np.nan)

def _log(x):
    return np.log(x.where(x > 0))

def _std(x, n=20):
    w = x.rolling(n)
    return w.std(ddof=0).where(w.max() != w.min(), 0.).where(w.count() == n)

def _z(x, n=20):
    return _ratio(x - x.rolling(n).mean().shift(), _std(x, n).shift())

def _corr(x, y, n=20):
    v = _ratio(x.rolling(n).cov(y, ddof=0), _std(x, n)*_std(y, n))
    return v.clip(-1, 1)

def _skew(x):
    if np.ptp(x)==0:
        return np.nan
    z = (x - x.mean()) / x.std()
    return np.sqrt(len(x)*(len(x)-1))/(len(x)-2) * np.mean(z**3)

def _joint(r, u, flow, n=20):
    """Eigenstructure includes today. Innovation only uses the preceding window to fit."""
    x = np.column_stack((r, u, flow)).astype(float)
    out = np.full((len(x), 3), np.nan)
    if len(x) >= n:
        wins = sliding_window_view(x, n, axis=0).transpose(0, 2, 1)
        for start in range(0, len(wins), 8192):
            w = wins[start:start+8192]
            good = np.isfinite(w).all(axis=(1, 2)) & (np.ptp(w, axis=1)>0).all(axis=1)
            if not good.any():
                continue
            idx = np.flatnonzero(good) + start + n - 1
            a = w[good]
            mu = a.mean(axis=1)
            sd = a.std(axis=1)
            z = (a - mu[:,None,:])/sd[:,None,:]
            mat = z.transpose(0, 2, 1) @ z / n
            eig = np.maximum(np.linalg.eigvalsh(mat), 0.)
            mass = eig.sum(axis=1)
            out[idx,0] = eig[:,-1] / mass
            out[idx,1] = mass**2 / np.sum(eig**2, axis=1)
            valid = idx + 1 < len(x)
            now = idx[valid] + 1
            if len(now):
                innov = (x[now] - mu[valid]) / sd[valid]
                reg = mat[valid] + .05*np.eye(3)
                proj = np.linalg.solve(reg, innov[...,None])[...,0]
                out[now,2] = np.sqrt(np.maximum(0.,(innov*proj).sum(axis=1)))
    return tuple(pd.Series(a, index=r.index) for a in out.T)

def compute(g, add):
    """Emit independent columns plus exact dictionary metadata. Caller splits instruments."""
    def record(key, values, formula, meaning, unit, window, requires, caveat):
        add("mf_"+key, values.replace([np.inf, -np.inf], np.nan), group, formula,
            meaning, unit, str(window), requires, caveat)
    o,h,l,c,V,A,B,S,M = [g[k].astype(float) for k in
        ("open","high","low","close","volume","turnover","buy_qty","sell_qty","benchmark")]
    p = _log(c)
    r, m = p.diff(), _log(M).diff()
    v = np.log1p(V.where(V >= 0))
    u = v.diff()
    flow = _ratio(B-S, B+S)
    true = "close"
    vol = "volume"
    bs = "buy_qty,sell_qty"
    mix = "close,volume"
    joint = mix+","+bs
    bench = "close,benchmark"
    ohlc = "open,high,low,close"
    timing = "等间隔交易期，停牌及断档须分段"
    counts = "统一股数或张数，先处理拆并股"
    aggr = "仅用当时可知的主动方向，未分类成交单列"
    market = "与基准同交易时钟、同收益口径，缺值不前填"
    group = "价格运动"
    for k, key, note in [(1,"return_1","最近一期对数价格速度，正值仅说明已上涨"),
                         (5,"return_5","短窗口累计方向，反映延续或反转的待验信号"),
                         (20,"mom_20","中窗口累计动量，用于与短期方向对照")]:
        record(key,p.diff(k),f"p−p[-{k}]",note,"对数收益",k+1,true,timing)
    record("acceleration",r.diff(),"Δ²p","本期涨速相对上期的变化，负值也可能仍在上涨","对数价/期²",3,true,"二阶差分放大噪声")
    record("jerk",r.diff().diff(),"Δ³p","加速度改变的快慢，描述局部拐点","对数价/期³",4,true,"对离散价格跳动敏感，优先消融")
    # Least-squares coefficients at the right endpoint, never symmetric about today.
    j = np.arange(-6.,1.)
    basis = np.linalg.pinv(np.column_stack((np.ones(7),j,j*j)))
    for k,name,about,unit,formula in [
        (1,"speed","尾端平滑速度，比单期差分更重视连续走势","对数价/期","b"),
        (2,"accel","尾端平滑加速度，观察涨跌是否在加速","对数价/期²","2d")]:
        weights = k*basis[k]
        value = p.rolling(7).apply(lambda x: (x-x[-1])@weights,raw=True)
        record("fit_"+name+"_7",value,formula+"，OLS 拟合 p[t+j]=a+bj+dj²，j=−6…0",about,unit,7,true,"仅尾随拟合，窗口长度应在训练期选定")
    d = np.arange(20)-9.5
    slope = p.rolling(20).apply(lambda x: ((x-x[-1])@d)/(d@d),raw=True)
    record("trend_20",slope,"OLS 斜率(p ~ 1 + j)，j=0…19","中期线性趋势的方向及斜率","对数价/期",20,true,timing)
    record("trend_r2_20",_ratio(slope**2*np.mean(d*d),_std(p)**2).clip(0,1),"R²(p ~ 1 + j)，j=0…19","价格路径接近直线的程度，不区分涨跌","比例",20,true,"趋势拟合度没有预测方向")
    record("efficiency_10",_ratio(p.diff(10).abs(),r.abs().rolling(10).sum()),"|p−p[-10]|/sum₁₀|r|","净位移相对总路程，越低说明往返越多","比例",11,true,"完全静止留空")
    record("ema_spread",_log(c.ewm(span=5,adjust=False,min_periods=5).mean())-_log(c.ewm(span=20,adjust=False,min_periods=20).mean()),"ln(EMA₅(C)/EMA₂₀(C))","快慢均线的相对分离程度","对数价差","全历史，至少20期",true,"首值及分段边界影响预热")
    record("deviation_20",_z(p),"z₂₀(p)","当前价格偏离前窗口中心的幅度","标准差",21,true,"趋势性价格未必回归")
    record("gain_share_14",_ratio(r.clip(lower=0).rolling(14).sum(),r.abs().rolling(14).sum()),"sum₁₄ max(r,0)/sum₁₄|r|","正向位移占全部涨跌路程的比例","比例",15,true,"使用简单滚动和，没有 Wilder 平滑")
    record("drawdown_20",_ratio(c,c.rolling(20).max())-1,"C/max₂₀(C)−1","从近期最高收盘回落的幅度","简单收益",20,true,"是当前回撤，未计算区间最大回撤")
    record("peak_age_20",c.rolling(20).apply(lambda x: np.argmax(x[::-1]),raw=True),"到最近一次 max₂₀(C) 的期数","距离上次收盘高点已有多久","期",20,true,"并列时取最近一次")
    group = "区间与形态"
    gap = _log(o)-p.shift()
    lr = _log(h)-_log(l)
    record("gap",gap,"ln(O/C[-1])","开盘或相邻两根间的跳空","对数收益",2,"open,close","分清隔夜、除权与日内停牌")
    record("body",p-_log(o),"ln(C/O)","本期内的净变动方向","对数收益",1,"open,close","与缺口合计等于单期对数收益")
    record("range",lr,"ln(H/L)","期内最高与最低价的相对跨度","对数价差",1,"high,low","异常成交放大极差")
    record("close_location",_ratio(2*c-h-l,h-l),"(2C−H−L)/(H−L)","收盘靠近高端为正、低端为负","比例",1,"high,low,close","无振幅时无定义")
    record("wick_imbalance",_ratio((h-np.maximum(o,c))-(np.minimum(o,c)-l),h-l),"[H−max(O,C)−min(O,C)+L]/(H−L)","上下影线相对长度之差，正值上影更长","比例",1,ohlc,"不能由形态直接推断成交先后")
    prior_h = h.rolling(20).max().shift()
    prior_l = l.rolling(20).min().shift()
    record("channel_position",_ratio(c-prior_l,prior_h-prior_l),"(C−min₂₀(L)[-1])/(max₂₀(H)[-1]−min₂₀(L)[-1])","对前通道位置，大于 1 为上破，小于 0 为下破","比例",21,"high,low,close","不截断突破值，无历史波幅则留空")
    tr = np.maximum(h,c.shift())-np.minimum(l,c.shift())
    record("true_range_14",_ratio(tr.rolling(14).mean(),c),"avg₁₄[max(H,C[-1])−min(L,C[-1])]/C","含跳空的平均真实波幅相对当前价","比例",15,"high,low,close","滚动均值，跳跃可能持续影响窗口")
    record("range_z",_z(lr),"z₂₀(ln(H/L))","本期振幅相对过去是否异常扩大","标准差",21,"high,low","日内 U 形波动可能主导")
    group = "波动与尾部"
    sq=r.pow(2)
    rv=sq.rolling(20).sum()
    std=_std(r)
    record("vol_20",std,"sd₂₀(r)","剔除均值后的每期历史波动","对数收益",21,true,timing)
    record("rv_20",rv,"sum₂₀(r²)","历史累计平方变动，包含趋势及跳跃","对数收益²",21,true,"用于已实现方差代理，细粒度注意微观噪声")
    record("vol_ratio",_ratio(_std(r,5),std),"sd₅(r)/sd₂₀(r)","近期波动相对较长窗口的扩张倍数","倍",21,true,"短窗口嵌入长窗口")
    record("down_share",_ratio(r.clip(upper=0).pow(2).rolling(20).sum(),rv),"sum₂₀[min(r,0)²]/sum₂₀(r²)","向下变动对总平方变动的贡献","比例",21,true,"无变动留空")
    record("largest_move_share",_ratio(sq.rolling(20).max(),rv),"max₂₀(r²)/sum₂₀(r²)","单次最大冲击占平方变动的比重","比例",21,true,"检查错误报价")
    record("bv_20",np.pi/2*(20/19)*(r.abs()*r.shift().abs()).rolling(19).sum(),"(π/2)(20/19)sum₁₉|r·r[-1]|","相邻绝对收益乘积估计的连续波动分量","对数收益²",21,true,"双幂变差代理，不能直接判定跳跃")
    record("parkinson_20",np.sqrt(lr.pow(2).rolling(20).mean()/(4*np.log(2))),"√[avg₂₀ ln²(H/L)/(4 ln 2)]","由高低极差提取的每期波动","对数收益",20,"high,low","连续扩散近似，不含隔夜缺口")
    rs=(_log(h)-p)*(_log(h)-_log(o))+(_log(l)-p)*(_log(l)-_log(o))
    record("rogers_satchell_20",np.sqrt(rs.rolling(20).mean().clip(lower=0)),"√avg₂₀[ln(H/C)ln(H/O)+ln(L/C)ln(L/O)]","兼顾漂移的期内高低开收波动估计","对数收益",20,ohlc,"不含跨期跳空")
    record("left_tail_20",r.rolling(20).apply(lambda x:np.partition(x,1)[:2].mean(),raw=True),"avg(最近20个 r 中最小的2个)","样本内最差一成收益的平均值","对数收益",21,true,"小样本尾部描述，不是风险保证")
    record("skew_20",r.rolling(20).apply(_skew,raw=True),"√(20·19)/18 × avg₂₀[(r−窗口均值)³]/sd₂₀(r)³","收益分布左右尾不对称程度","无量纲",21,true,"短窗三阶矩对极值敏感")
    record("shock_z",_z(r),"z₂₀(r)","本期相对前期波动尺度的收益冲击","标准差",22,true,"极小标准差放大冲击")
    group = "成交量与流动性"
    record("volume_speed",u,"Δln(1+V)","每期成交量的对数变化速度","对数量/期",2,vol,counts)
    record("volume_accel",u.diff(),"Δ²ln(1+V)","量能增长是否加速","对数量/期²",3,vol,counts)
    record("volume_z",_z(v),"z₂₀(v)","本期量能相对前窗口的异常程度","标准差",21,vol,"分钟量应控制时段季节性")
    record("relative_volume",_ratio(V,V.rolling(20).mean().shift()),"V/avg₂₀(V)[-1]","本期成交量相对前期均量的倍数","倍",21,vol,counts)
    record("volume_hhi",_ratio(V.pow(2).rolling(20).sum(),V.rolling(20).sum().pow(2)),"sum₂₀(V²)/sum₂₀(V)²","成交量在时间上的集中程度","比例",20,vol,"不代表持有人或席位集中")
    record("volume_cv",_ratio(_std(V,5),V.rolling(5).mean()),"sd₅(V)/avg₅(V)","短期成交量的相对不稳定程度","比例",5,vol,counts)
    record("value_log",np.log1p(A.where(A>=0)),"ln(1+A)","成交金额规模，衡量潜在容量","对数金额",1,"turnover","币种统一后再比较")
    vwap = _ratio(A,V)
    record("vwap_gap",p-_log(vwap),"ln(CV/A)","收盘相对本期成交量加权均价的偏离","对数价差",1,"close,volume,turnover","总金额与成交量口径必须匹配")
    record("vwap_gap_20",p-_log(_ratio(A.rolling(20).sum(),V.rolling(20).sum())),"ln(C·sum₂₀V/sum₂₀A)","收盘相对过去二十期成交重心的距离","对数价差",20,"close,volume,turnover","不能用单期均价的简单平均替代")
    record("illiquidity_20",_ratio((_ratio(c,c.shift())-1).abs(),A).rolling(20).mean(),"avg₂₀(|C/C[-1]−1|/A)","每单位成交额对应的绝对价格变化","1/本币",21,"close,turnover","Amihud 式代理，分钟版不能直接套用日频结论")
    record("signed_share_20",_ratio((V*np.sign(r)).rolling(20).sum(),V.rolling(20).sum()),"sum₂₀[V·sign(r)]/sum₂₀V","上涨期量减下跌期量占比","比例",21,mix,"方向按涨跌指定，不能当成主动买卖")
    record("return_volume_corr",_corr(r,u),"corr₂₀(r,u)","收益与量变的线性同步程度","相关系数",22,mix,"极端值可能主导")
    record("risk_volume_corr",_corr(r.abs(),v),"corr₂₀(|r|,v)","大幅价格变动与放量的共现程度","相关系数",21,mix,"同向关联不说明因果")
    group = "主动成交与价量耦合"
    for key,x,sym,title in [("buy",B,"B","主动买量"),("sell",S,"S","主动卖量")]:
        dq=np.log1p(x.where(x>=0)).diff()
        record(key+"_speed",dq,"Δln(1+"+sym+")",title+"的变化速度","对数量/期",2,key+"_qty",aggr)
        record(key+"_accel",dq.diff(),"Δ²ln(1+"+sym+")",title+"变化是否在加速","对数量/期²",3,key+"_qty",aggr)
    record("flow_imbalance",flow,"I","主动买卖成交量不平衡，正值为主买占优","比例",1,bs,aggr)
    record("flow_change",flow.diff(),"ΔI","主动方向相对上一期的增减","比例/期",2,bs,aggr)
    record("flow_5",_ratio((B-S).rolling(5).sum(),(B+S).rolling(5).sum()),"sum₅(B−S)/sum₅(B+S)","按成交量聚合的主动方向","比例",5,bs,aggr)
    record("flow_z",_z(B-S),"z₂₀(B−S)","主买减主卖的净流量冲击","标准差",21,bs,aggr)
    record("flow_return_corr",_corr(r,flow),"corr₂₀(r,I)","成交方向与价格方向同步程度","相关系数",21,"close,"+bs,aggr)
    record("flow_lead_corr",_corr(r,flow.shift()),"corr₂₀(r,I[-1])","前期买卖压力与随后一期收益的历史关系","相关系数",21,"close,"+bs,"仅用已结束的配对，不能推出可交易性")
    record("flow_impact",_ratio(r.rolling(20).cov(B-S,ddof=0),_std(B-S)**2),"cov₂₀(r,B−S)/sd₂₀(B−S)²","净主动量每增加一单位对应的同期收益回归斜率","对数收益/数量",21,"close,"+bs,"同期回归，非因果冲击成本")
    record("flow_alignment",r*flow,"r·I","价涨与净买、价跌与净卖同向时为正","对数收益",2,"close,"+bs,"正值不代表下一期上涨")
    group = "多维结构与时间依赖"
    record("rotation",r.shift()*u-u.shift()*r,"r[-1]·u−u[-1]·r","收益与量变二维向量的有向面积，正值为逆时针","对数收益×对数量",3,mix,"受向量长度影响，不是涨跌概率")
    concentration,rank,distance = _joint(r,u,flow)
    record("pc1_share",concentration,"max λ(R)/sum λ(R)","收益、量变、主动方向共同第一主轴的方差占比","比例",21,joint,"第一主轴方向可翻转，仅描述集中度")
    record("effective_dim",rank,"(sum λ)²/sum(λ²)","三维相关矩阵的参与率，接近 1 时共线更强","维",21,joint,"常数或缺失维度留空")
    record("joint_shock",distance,"√[zᵀ(R[-1]+0.05·Id)⁻¹z]，z=z₂₀(X)","当前三维价量与主买状态相对过去协方差的异常距离","无量纲",22,joint,"正则 0.05 为工程设定，Id 为单位矩阵")
    record("return_ac1",_corr(r,r.shift()),"corr₂₀(r,r[-1])","收益延续或交替的历史线性相关","相关系数",22,true,"短窗易受买卖价反跳干扰")
    record("risk_ac1",_corr(r.abs(),r.shift().abs()),"corr₂₀(|r|,|r[-1]|)","大幅波动是否倾向聚集","相关系数",22,true,"不推断未来涨跌")
    record("vr_5",_ratio(_std(p.diff(5))**2,5*std**2),"sd₂₀(p−p[-5])²/(5·sd₂₀(r)²)","跨尺度方差相对单期缩放，描述延续或反转结构","倍",25,true,"长窗收益重叠，未作统计检验")
    parts=[]
    for sign in [-1,0,1]:
        prob=(np.sign(r)==sign).astype(float).where(r.notna()).rolling(20).mean()
        parts.append(-(prob*_log(prob)).where(prob!=0,0))
    record("sign_entropy",sum(parts)/np.log(3),"−sum(q·ln q)/ln 3，q 为20期负、零、正收益频率","涨跌平三类出现频率的均匀程度","比例",21,true,"忽略顺序，不等于可预测性")
    def low_share(x):
        if np.ptp(x)==0: return np.nan
        power=np.abs(np.fft.fft(x-x.mean()))**2
        return (power[1:3].sum()+power[-2:].sum())/power[1:].sum()
    record("low_freq_share",r.rolling(20).apply(low_share,raw=True),"DFT 去均值后频点 ±1,±2 功率和/全部非零频点功率","收益中 10 与 20 期慢变成分的相对能量","比例",21,true,"仅等距交易期，短窗有频谱泄漏")
    group="市场相对强弱"
    excess=r-m
    beta=_ratio(r.rolling(20).cov(m,ddof=0),_std(m)**2)
    record("relative_5",p.diff(5)-_log(M).diff(5),"Δ₅p−Δ₅ln M","本股五期相对市场强弱","对数收益",6,bench,market)
    record("relative_20",p.diff(20)-_log(M).diff(20),"Δ₂₀p−Δ₂₀ln M","本股二十期相对市场强弱","对数收益",21,bench,market)
    record("market_corr",_corr(r,m),"corr₂₀(r,m)","个股与市场同期涨跌的同步程度","相关系数",21,bench,market)
    record("beta_20",beta,"cov₂₀(r,m)/sd₂₀(m)²","近期个股对基准收益的回归敏感度","倍",21,bench,"基准低波动会使估计不稳定")
    record("tracking_error",_std(excess),"sd₂₀(r−m)","相对基准收益的分散程度","对数收益",21,bench,market)
    record("info_ratio",_ratio(excess.rolling(20).mean(),_std(excess)),"avg₂₀(r−m)/sd₂₀(r−m)","单位跟踪风险对应的历史平均相对收益","无量纲",21,bench,"每期信息比率，未年化，未扣交易成本")
    residual=r-r.rolling(20).mean().shift()-beta.shift()*(m-m.rolling(20).mean().shift())
    record("residual",residual,"r−avg₂₀(r)[-1]−β[-1]·(m−avg₂₀(m)[-1])","按上期估计的市场回归，本期未解释的收益","对数收益",22,bench,"使用同期已知基准，非未来超额收益")
    record("market_lead_corr",_corr(r,m.shift()),"corr₂₀(r,m[-1])","个股对上一期市场收益的滞后共变","相关系数",22,bench,"注意异步收盘及停牌")
