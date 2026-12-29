"""Single source of truth for causal features, observations, labels and data checks."""
import re
import numpy as np
import pandas as pd
import bars, book
from pathlib import Path

META=['market','symbol','session','ts','available_at']
GROUP=META[:3]
BOOK=[p+str(i) for p in ('ask','bid','aq','bq') for i in range(1,6)]
BARS=['open','high','low','close','volume']
TRADE=['buy_qty','sell_qty']
OPT=['turnover','benchmark']
CAT=['key','group','formula','meaning','unit','window','requires','caveat']
CROSS={'mf_return_1':'单期涨跌','mf_relative_5':'近期相对强弱','mf_mom_20':'中期动量','mf_vol_20':'波动',
       'mf_volume_z':'异常放量','mf_illiquidity_20':'非流动性','mf_residual':'市场未解释的变动','mf_drawdown_20':'高点回撤值'}
GLOSSARY='截面｜以同市场、事件时点 ts、可用时点 available_at 完全一致的输入股票为一组。x 为对应原始特征，N 为有效样本数。midrank=(平均升序名次−0.5)/N，N<5 留空。必须使用当时完整的研究股票池，选择后的子集不能冒充全市场。'

def parse_clock(x,key):
    if isinstance(x.dtype,pd.DatetimeTZDtype):
        return x.dt.tz_convert('UTC')
    if not x.astype(str).str.contains(r'(?:Z|[+-][0-9]{2}:?[0-9]{2})$',regex=True).all():
        raise ValueError(key+' 必须为带时区的时间，不推测本地时区')
    y=pd.to_datetime(x,utc=True,format='ISO8601',errors='raise')
    if y.isna().any(): raise ValueError('缺失 '+key)
    return y

def read(path):
    import csv
    with open(path,encoding='utf-8-sig',newline='') as f:
        cols=next(csv.reader(f),[])
    if len(set(cols))!=len(cols): raise ValueError('重复列名')
    return pd.read_csv(path,dtype={k:str for k in GROUP},keep_default_na=False,
                       na_values=['','NaN','null','NA','nan'],encoding='utf-8-sig')

def validate(df,mode):
    if mode not in ['hf','mf'] or not len(df): raise ValueError('频率或表为空')
    if not df.columns.is_unique: raise ValueError('重复列名')
    req=BOOK if mode=='hf' else BARS
    missing=set(META+req)-set(df.columns)
    if missing: raise ValueError('缺列 '+str(sorted(missing)))
    d=df.copy()
    for col in GROUP:
        if d[col].isna().any() or d[col].astype(str).str.strip().eq('').any(): raise ValueError('空标识 '+col)
        d[col]=d[col].astype(str).str.strip()
    if d.market.nunique()!=1: raise ValueError('一次处理一个市场，台美股请分别验证')
    for c in ('ts','available_at'):
        d[c]=parse_clock(d[c],c)
    if d[META].isna().any().any() or (d.available_at<d.ts).any(): raise ValueError('观测时间早于事件或缺失')
    if d.duplicated(['market','symbol','ts']).any(): raise ValueError('同股同一时刻多行，请先依事件顺序归并')
    if 'outcome_at' in d.columns or any(str(c).startswith(('target','label_')) for c in d.columns): raise ValueError('输入必须与标签物理分开')
    for c in req+TRADE+([] if mode=='hf' else OPT):
        if c not in d:d[c]=np.nan
        d[c]=pd.to_numeric(d[c],errors='raise').astype(float)
        if np.isinf(d[c]).any() or (c in req and d[c].isna().any()): raise ValueError('无穷或关键数值缺失 '+c)
    if (d[TRADE]<0).any().any() or (d.buy_qty.isna()!=d.sell_qty.isna()).any():
        raise ValueError('主动成交量须非负，缺少分类时买卖两列同时留空')
    d=d.sort_values(['market','symbol','ts']).reset_index(drop=True)
    for _, g in d.groupby(['market','symbol'],sort=False):
        if not g.available_at.is_monotonic_increasing: raise ValueError('数据乱序到达，请先按当时可见状态重建')
        if g.session[g.session!=g.session.shift()].duplicated().any(): raise ValueError('同一连续段重复出现，请拆分段标识')
    if mode=='mf':
        import contextual
        if set(contextual.FIELDS+contextual.CLOCKS).intersection(d.columns):
            contextual.compute(d,lambda *args: None)
        if ((d[BARS[:4]]<=0).any().any() or (d.high<d[['open','close','low']].max(axis=1)).any()
          or (d.low>d[['open','close']].min(axis=1)).any() or (d.volume<0).any()
          or (d.turnover<0).any() or (d.benchmark<=0).any()
          or (d.buy_qty+d.sell_qty>d.volume+1e-7).any()):
            raise ValueError('OHLC、成交量或基准异常')
        if (d.groupby('ts').benchmark.nunique()>1).any(): raise ValueError('同期基准有多值')
        if ((d.turnover<d.low*d.volume-1e-5)|(d.turnover>d.high*d.volume+1e-5)).any():
            raise ValueError('成交额与量价口径不一致，请核对或将冲突的成交额留空并留痕')
    else:
        a=d[BOOK].to_numpy()
        if ((a<=0).any() or (np.diff(a[:,:5],axis=1)<=0).any() or (np.diff(a[:,5:10],axis=1)>=0).any()
           or (d.ask1<=d.bid1).any()): raise ValueError('连续竞价要求完整五档正价、正量、不锁盘、价格有序')
        # A multi-day label must never cross a segment. For other markets supply one session per trading day.
        zone={'TW':'Asia/Taipei','US':'America/New_York'}.get(d.market.iat[0])
        if zone and (d.ts.dt.tz_convert(zone).dt.date.groupby([d.symbol,d.session]).nunique()>1).any():
            raise ValueError('高频连续段不可跨当地交易日')
    return d

def feature_set(df,mode):
    d=validate(df,mode)
    info={}
    pieces=[]
    for _,g in d.groupby(GROUP,sort=False):
        g=g.reset_index(drop=True)
        data={}
        def add(key,values,group,formula,meaning,unit,window,requires,caveat):
            if key in data or not re.fullmatch('[a-z][a-z0-9_]*',key):raise ValueError(key)
            if len(values)!=len(g) or not values.index.equals(g.index):raise ValueError('特征索引错位 '+key)
            data[key]=pd.to_numeric(values,errors='raise').astype(float).replace([np.inf,-np.inf],np.nan)
            row=dict(zip(CAT,[key,group,formula,meaning,unit,str(window),requires,caveat]))
            if info.setdefault(key,row)!=row:raise ValueError('定义不一致 '+key)
        if mode=='hf':book.compute(g,add)
        else:
            bars.compute(g,add)
            import contextual
            contextual.compute(g,add)
        pieces.append(pd.concat([g[META],pd.DataFrame(data)],axis=1))
    out=pd.concat(pieces,ignore_index=True)
    if mode=='mf':
        for c,name in CROSS.items():
            k='xs_'+c[3:]
            by=out.groupby(['market','ts','available_at'])[c]
            n=by.transform('count')
            out[k]=((by.rank(method='average')-.5)/n.where(n>=5))
            info[k]=dict(zip(CAT,[k,'同步截面','midrank('+c+')',name+'在同期可见股票池中的位置，越大表示原值越高','0 至 1','同期，至少5个有效值',c+',market,ts,available_at','输入子集、异步报价及行业结构影响分位。数值大未必更好。']))
    return out,pd.DataFrame(info.values(),columns=CAT)

def labels(df,mode,horizon=5,band_bp=0):
    if not isinstance(horizon,int) or horizon<1 or band_bp<0 or not np.isfinite(band_bp):
        raise ValueError('预测期须为正整数，死区须为非负有限数')
    if mode=='mf' and band_bp: raise ValueError('band-bp 仅适用于 HF')
    d=validate(df,mode)
    if mode=='mf' and d.benchmark.isna().all():raise ValueError('超额收益目标要求基准')
    groups=[]
    for _,g in d.groupby(GROUP,sort=False):
        z=g[META].copy()
        if mode=='mf':
            # Observe at t, entry proxy at t+1 close, mark at t+1+h.
            def ret(s):return s.shift(-1-horizon)/s.shift(-1)-1
            y=ret(g.close)-ret(g.benchmark)
            step=horizon+1
            valid=g.available_at<g.ts.shift(-1)
        else:
            m=(g.bid1+g.ask1)/2
            step=horizon
            change=m.shift(-step)-m
            edge=m*(band_bp/10000+8*np.finfo(float).eps)
            y=pd.Series(np.select([change < -edge,change > edge],[0.,2.],default=1.),index=g.index)
            valid=change.notna() & (g.available_at<g.ts.shift(-step))
        z['target']=y.where(valid&np.isfinite(y))
        z['label_end']=g.available_at.shift(-step).where(z.target.notna())
        z['outcome_at']=g.ts.shift(-step).where(z.target.notna())
        groups.append(z)
    return pd.concat(groups,ignore_index=True)

def audit(x,cols):
    a=x[cols]
    if len(a)<2: raise ValueError('审计至少需要两条记录')
    q=a.quantile([.01,.5,.99]).T
    q.columns=['p01','median','p99']
    q['valid']=a.count()
    q['coverage']=q.valid/len(a)
    q['unique']=a.nunique()
    q['status']=np.select([q.valid==0,q.unique<2,q.coverage<.5],['empty','constant','low_coverage'],default='review')
    corr=a.corr(min_periods=30)
    pairs=[]
    for i,j in zip(*np.where(np.triu(corr.abs().to_numpy()>=.98,1))):
        pairs.append([cols[i],cols[j],corr.iat[i,j],int(a[[cols[i],cols[j]]].notna().all(axis=1).sum())])
    return q.rename_axis('key').reset_index(),pd.DataFrame(pairs,columns=['a','b','pearson','paired_n'])
