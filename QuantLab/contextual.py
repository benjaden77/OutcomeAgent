"""Point-in-time context columns. No release inference, join or forward fill."""
import numpy as np
import pandas as pd

_GROUPS = {
    'fund_at': ('revenue','revenue_py','gross_profit','operating_income','net_income',
                'cfo','avg_assets','total_debt','total_assets','eps_ttm'),
    'forecast_at': ('eps_ntm',),
    'reported_at': ('eps_actual',),
    'consensus_at': ('eps_consensus',),
    'news_at': ('actors','actors_prev','stories','channels','channels_total',
                'theme_confirmed','theme_eligible','positive','negative','neutral'),
    'first_seen_at': (),
}
FIELDS = tuple(k for names in _GROUPS.values() for k in names)
CLOCKS = tuple(_GROUPS)

GLOSSARY = (
    "上下文｜每个样本使用决策可用时刻 D=available_at。F=fund_at，N=news_at，T=first_seen_at。"
    "C 为同期收盘价，TTM 和 NTM 为过去及未来十二个月，每股单位、币种与价格一致。"
    "财务值须同口径，公告前共识须在首次公告前冻结。计数和情绪只比较覆盖一致的固定窗口。"
    "日龄和小时龄按实际经过时长计。缺可选原始值或无有效分母即留空。"
)
INPUTS = """中频扩展输入，全部可选。请按证券、所属报告期或事件及数据版本提前逐行对齐。
每项必须在该行 available_at 之前或当时公开并到达。时钟为含 Z 或 UTC 偏移的 ISO 8601 时间。
同组时钟代表整组观测最晚可用时间，不是财务期末。勿把后来修订值回填。未覆盖记缺失，不能填零。
- fund_at 配 revenue 营收、revenue_py 上年同期营收、gross_profit 毛利、operating_income 营业利益、net_income 净利、cfo 经营现金流、avg_assets 同期平均资产、total_debt 期末有息债务、total_assets 期末总资产、eps_ttm 过去十二个月每股盈余。除单独注明项外用同一会计区间和合并口径，禁止混配月营收与季度损益。
- forecast_at 配 eps_ntm 未来十二个月每股盈余预测。用当时可获得版本，与收盘价同币种、同拆股口径。
- reported_at 配 eps_actual 当次公告实际 EPS，consensus_at 配 eps_consensus 同一事件同会计口径的冻结预期。前者用首次公告时刻，后者为共识可用时刻，须严格早于公告。若实际数据有接收延迟，仅在数据已收到的样本行提供实际 EPS。财报版本与事件 ID 必须由上游核对。
- news_at 配 actors 和 actors_prev 本期及上期去重参与者数、stories 去重消息数、channels 触及的独立渠道数、channels_total 实际监测的渠道数、theme_confirmed 获独立业务证据的题材公司数、theme_eligible 可比题材公司总数、positive 与 negative 及 neutral 正负中性分类数（穷尽 stories）。first_seen_at 可选，表示同一事件最早可核实的可见时刻。计数采用固定等长窗口、同一来源覆盖及去重规则，记录分类器版本。中断或覆盖异常时置空。
时间校验不能证明原始数据的真实性或来源完整。跨行业、跨市场分别比较，不能把关注代理直接当作市场总人数。"""

def _clock(s, name):
    if isinstance(s.dtype,pd.DatetimeTZDtype):
        return s.dt.tz_convert("UTC")
    text = s.astype('string').str.strip().replace("", pd.NA)
    if not text.dropna().str.contains(r'(?:Z|[+-]\d{2}:?\d{2})$',regex=True).all():
        raise ValueError(f"{name} 必须有明确时区")
    # Parse one distinct string at a time to avoid locale inference across rows.
    table = {v: pd.Timestamp(v) for v in text.dropna().unique()}
    if any(pd.isna(v) or v.tzinfo is None for v in table.values()):
        raise ValueError(f"{name} 日期格式错误或缺时区")
    return pd.to_datetime(text.map({k:v.tz_convert('UTC') for k,v in table.items()}),utc=True)

def _number(s, name):
    if pd.api.types.is_bool_dtype(s):
        raise ValueError(f"{name} 布尔值不能当数值")
    x = pd.to_numeric(s,errors='raise').astype(float)
    if np.isinf(x.to_numpy()).any():
        raise ValueError(f"{name} 含无穷数")
    return x

def _ratio(a,b):
    return (a/b.where(b!=0)).replace([np.inf,-np.inf],np.nan)

def compute(g,add):
    """Emit 22 columns even on a price-only panel. Missing clocks with data are invalid."""
    nan = pd.Series(np.nan,index=g.index)
    na_time = pd.Series(pd.NaT, index=g.index,dtype='datetime64[ns, UTC]')
    decision = _clock(g["available_at"],"available_at")
    if decision.isna().any():
        raise ValueError("缺少决策可用时钟")
    clock = {k:_clock(g[k], k) if k in g else na_time for k in CLOCKS}
    x = {k:_number(g[k],k) if k in g else nan for k in FIELDS}
    for name, fields in _GROUPS.items():
        t=clock[name]
        if (t>decision).any():
            raise ValueError(f"{name} 晚于决策时刻，疑似未来信息")
        for k in fields:
            if (x[k].notna() & t.isna()).any():
                raise ValueError(f"{k} 非空但缺少 {name}")
    if (clock['consensus_at'] >= clock['reported_at']).any():
        raise ValueError("consensus_at 须早于 reported_at")
    if (clock["first_seen_at"].notna() & clock["news_at"].isna()).any() or (clock["first_seen_at"]>clock["news_at"]).any():
        raise ValueError("first_seen_at 需要对应的 news_at 且不晚于它")
    for k in _GROUPS['news_at']:
        if ((x[k]<0) | (x[k]%1!=0) & x[k].notna()).any():
            raise ValueError(f"{k} 必须为非负整数")
    for a,b in [('channels','channels_total'),('theme_confirmed','theme_eligible')]:
        if (x[a]>x[b]).any():
            raise ValueError(f"{a} 不能超过 {b}")
    if (x['total_debt']<0).any():
        raise ValueError("total_debt 要求有息债务总额，不能传入净负债")
    c = _number(g["close"], "close")
    if (c<=0).any():
        raise ValueError("close 必须为正")
    total = x['positive']+x['negative']+x['neutral']
    if (total.notna() & x['stories'].notna() & (total!=x['stories'])).any():
        raise ValueError("情绪计数之和必须等于 stories")

    def put(key, values, formula, about, unit, raw, note):
        raw_fields=raw.split(',')
        sources=[k for k,a in _GROUPS.items() if any(f in raw_fields for f in a) and k not in raw_fields]
        add('ctx_'+key,values.replace([np.inf,-np.inf],np.nan),group,formula,about,unit,period,
            ','.join(raw_fields+sources),note)

    group="基本面与财报"
    period="同口径最新可用财务报告"
    rev=x['revenue'].where(x['revenue']>0)
    assets=x['avg_assets'].where(x['avg_assets']>0)
    note="比较前统一财务期间、合并范围与会计口径"
    put('sales_yoy',_ratio(x['revenue'],x['revenue_py'].where(x['revenue_py']>0))-1,
        "revenue/revenue_py−1","同口径收入同比变化","比例","revenue,revenue_py","上年同期非正留空")
    for key,field,meaning in [('gross_margin','gross_profit','每单位收入贡献的毛利'),
                              ('op_margin','operating_income','营业利益相对收入的比例'),
                              ('net_margin','net_income','净利相对收入的比例'),
                              ('cash_margin','cfo','每单位收入对应的经营现金流')]:
        put(key,_ratio(x[field],rev),field+'/revenue',meaning,"比例",field+',revenue',note+"，收入非正留空")
    put("accrual_proxy",_ratio(x["net_income"]-x["cfo"],assets),"(net_income−cfo)/avg_assets",
        "利润超过经营现金流的幅度，以资产规模调整","比例","net_income,cfo,avg_assets","应计代理，受营运资本周期影响，平均资产需为正")
    put("roa",_ratio(x["net_income"],assets),"net_income/avg_assets","同期资产产生净利的能力","比例",
        "net_income,avg_assets","未年化，平均资产需为正")
    put("debt_assets",_ratio(x["total_debt"],x["total_assets"].where(x["total_assets"]>0)),
        "total_debt/total_assets","有息债务相对资产规模的压力","比例","total_debt,total_assets","总资产需为正，金融业单列")
    put("fund_age",(decision-clock["fund_at"]).dt.total_seconds()/86400,
        "(D−F)/86400秒","当前财务快照可用后经过的时间","日","available_at,fund_at","快照更新延迟的代理，不能代表整个报告期的时效性")
    group="估值与预期差"
    for key,field,tag,period in [('trailing','eps_ttm','过去','过去十二个月'),('forward','eps_ntm','预期','未来十二个月预测')]:
        put(key+"_yield",_ratio(x[field],c),field+'/C',tag+"每股盈余相对股价的收益率","比例",field+',close',"保留负值，受周期影响")
        put(key+"_pe",_ratio(c,x[field].where(x[field]>0)),"C/"+field,tag+"本益比，观察市场估值倍数","倍",field+',close',
            "EPS 非正留空，盈利收益率与本益比避免重复计权")
    period="单次财报事件"
    put("eps_surprise",_ratio(x["eps_actual"]-x["eps_consensus"],x["eps_consensus"].abs()),
        "(eps_actual−eps_consensus)/|eps_consensus|","实际每股盈余相对于事前共识的偏差","比例",
        "eps_actual,eps_consensus","预期为零留空，接近零可能产生极端值，按事件去重")
    group="题材、关注与传播"
    period="事先冻结的等长消息窗口"
    note="覆盖和去重口径须稳定，缺证据留空"
    put("attention",np.log1p(x["actors"]),"ln(1+actors)","去重参与人数的对数规模","对数人数","actors",note)
    put("attention_change",np.log1p(x["actors"])-np.log1p(x["actors_prev"]),
        "ln[(1+actors)/(1+actors_prev)]","相邻窗口参与人数的相对变化","对数比","actors,actors_prev",note)
    put("diffusion",_ratio(x["channels"],x["channels_total"]),"channels/channels_total",
        "在可监测独立渠道中的传播广度","比例","channels,channels_total",note)
    put("story_density",_ratio(x["stories"],x["actors"]),"stories/actors",
        "每名参与者对应的去重消息数量","条/人","stories,actors","仅限同一参与者样本，零参与留空")
    put("sentiment",_ratio(x["positive"]-x["negative"],total),"(positive−negative)/(positive+negative+neutral)",
        "正负消息的数量差占已分类消息的份额","比例","positive,negative,neutral","分类模型和语料均须时点可用")
    strength=_ratio(x["theme_confirmed"],x["theme_eligible"])
    put("theme_breadth",strength,"theme_confirmed/theme_eligible","题材中获独立业务证据的公司占比","比例",
        "theme_confirmed,theme_eligible","需冻结可比公司分母，小样本偏差大")
    put("event_age",(decision-clock["first_seen_at"]).dt.total_seconds()/3600,"(D−T)/3600秒",
        "自事件最早可核实曝光已经过的时间","小时","available_at,first_seen_at,news_at","同一事件去重后计算，不等于市场第一次知情")
    put("theme_attention",_ratio(strength,1+np.log1p(x["actors"])),"(theme_confirmed/theme_eligible)/(1+ln(1+actors))",
        "题材获证程度高而参与较少的交互假设","指数","theme_confirmed,theme_eligible,actors",
        "自定义待检验代理，须控制规模与流动性，关注缺失不得填零")
