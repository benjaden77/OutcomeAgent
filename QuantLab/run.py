#!/usr/bin/env python3
"""Offline factor and model workbench. No broker, network, scheduling or order API."""
import argparse, os, sys, hashlib, json, platform
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
for key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','LOKY_MAX_CPU_COUNT']:
    os.environ.setdefault(key,'1')
import numpy as np
import pandas as pd
import engine as e
import learn
CORE={
 'hf':['hf_spread_bp','hf_imbalance_l1','hf_imbalance_l5','hf_ofi_l1_norm','hf_ofi_l5_norm',
       'hf_mid_velocity','hf_mid_accel','hf_mid_ret_8','hf_trade_imb_8','hf_flow_pca_share'],
 'mf':['mf_return_1','mf_return_5','mf_mom_20','mf_acceleration','mf_fit_speed_7','mf_vol_20',
       'mf_volume_z','mf_vwap_gap','mf_relative_5','mf_residual','mf_range','mf_drawdown_20']}
TASKS={'sample':'构造合成格式样例，仅用于检查线路','check':'检查原始数据与可用时间','features':'输出 X 和逐项字典',
       'labels':'单独构建 y 和标签结束时点','audit':'特征覆盖与冗余诊断','train':'建模和按时间验证，不发送订单',
       'study':'同时输出 X、y、字典、质量和模型报告','catalog':'列出全部公式及模型研究卡'}
def jsondump(p,value):
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def sample(mode):
    rng=np.random.default_rng(735)
    out=[]
    n=160
    clock=pd.date_range('2025-02-03 10:00',tz='Asia/Taipei',freq='s' if mode=='hf' else 'min',periods=n)
    bm=100*np.exp(np.cumsum(rng.normal(0,.001,n)))
    for j in range(1 if mode=='hf' else 6):
        d=pd.DataFrame(dict(market='TW',symbol='DEMO'+str(j),session='demo',ts=clock,available_at=clock))
        c=(100+j)*np.exp(np.cumsum(rng.normal(0,.0004 if mode=='hf' else .002,n)))
        d['buy_qty']=rng.integers(1,100,n)
        d['sell_qty']=rng.integers(1,100,n)
        if mode=='hf':
            m=np.round(c,1)
            for k in range(1,6):
                d['bid'+str(k)]=m-k*.05
                d['ask'+str(k)]=m+k*.05
                for side in ['bq','aq']:d[side+str(k)]=rng.integers(50,500,n)
        else:
            o=np.r_[c[0],c[:-1]]
            d['close']=c;d['open']=o;d['high']=np.maximum(c,o)*1.0005;d['low']=np.minimum(c,o)*.9995
            d['volume']=d.buy_qty+d.sell_qty; d['turnover']=d.volume*(c+o)/2; d['benchmark']=bm
        out.append(d)
    return pd.concat(out,ignore_index=True)

def catalog():
    return pd.concat([e.feature_set(sample(mode),mode)[1].assign(mode=mode) for mode in ('hf','mf')],ignore_index=True)

def select(arg,mode,keys):
    if arg=='core':selected=CORE[mode]
    elif arg=='all': selected=keys
    else: selected=arg.split(',')
    if not selected or len(set(selected))!=len(selected) or set(selected)-set(keys):
        raise ValueError('特征不存在或重复 '+str(set(selected)-set(keys)))
    return selected

def main(args=None):
    parser=argparse.ArgumentParser(description=__doc__,epilog=' / '.join(k+' '+v for k,v in TASKS.items()))
    parser.add_argument('task',choices=list(TASKS)+['list'])
    parser.add_argument('--mode',choices=['hf','mf'])
    parser.add_argument('--input',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--horizon',default=5,type=int)
    parser.add_argument('--band-bp',type=float,default=0.)
    parser.add_argument('--models',default=','.join(learn.MODELS))
    parser.add_argument('--folds',type=int,default=3)
    parser.add_argument('--features',help='core、all 或用逗号分隔特征键。train、study 默认 core，其他任务默认 all')
    a=parser.parse_args(args)
    t,mode,p=a.task,a.mode,a.out
    if t=='list':
        print(json.dumps(dict(modules=TASKS,models=learn.MODELS,core=CORE),ensure_ascii=False,indent=2))
        return
    if not p or (not mode and t!='catalog'):parser.error('需要 --out 新目录，数据任务还需指定 --mode')
    if p.exists(): raise FileExistsError('保留旧结果，请使用未创建的输出目录 '+str(p))
    opts=dict(module=t,mode=mode,python=platform.python_version(),numpy=np.__version__,pandas=pd.__version__,
              scripts={f.name:digest(f) for f in sorted(BASE.glob('*.py'))})
    tables={}; objects={}
    if t=='catalog':
        tables['dictionary']=catalog()
        objects['models']=json.loads((BASE/'models.json').read_text(encoding='utf-8'))
    elif t=='sample':
        tables['synthetic']=sample(mode)
        opts['warning']='合成格式演示，不可用于市场推论'
    else:
        if not a.input:parser.error('需要 --input FILE.csv')
        raw=e.read(a.input)
        d=e.validate(raw,mode)
        opts.update(input_sha256=digest(a.input),rows=len(d),symbols=d.symbol.nunique(),
                    sessions=d.groupby(e.GROUP).ngroups,market=d.market.iat[0],
                    first=d.ts.min().isoformat(),last=d.ts.max().isoformat(),
                    missing={k:int(n) for k,n in d.isna().sum().items() if n})
        if t in ('train','study','labels'):
            y=e.labels(d,mode,a.horizon,a.band_bp)
            opts.update(horizon=a.horizon,band_bp=a.band_bp,valid_y=int(y.target.notna().sum()))
            if t!='train':tables['y']=y
        if t in ('features','audit','train','study'):
            x,registry=e.feature_set(d,mode)
            cols=select(a.features or ('core' if t in ('train','study') else 'all'),mode,registry.key.tolist())
            opts['features']=cols
            if t in ('study','features'):
                tables['X']=x[e.META+cols]
                tables['dictionary']=registry[registry.key.isin(cols)].set_index('key').loc[cols].reset_index()
            if t in ('audit','study'):tables['coverage'],tables['redundancy']=e.audit(x,cols)
            if t in ('train','study'):
                xy=x[e.META+cols].merge(y,on=e.META,how='left',validate='one_to_one')
                report,pred=learn.run(xy,cols,mode,a.models.split(','),a.folds)
                if pred.empty:raise ValueError('没有有效折外预测，请补充历史或核对类别与特征')
                objects['report']=report
                tables['predictions']=pred
                print(json.dumps(report['summary'],ensure_ascii=False,indent=2))
    p.mkdir(parents=True,exist_ok=False)
    for name,table in tables.items():table.to_csv(p/(name+'.csv'),index=False,encoding='utf-8-sig')
    for name,obj in objects.items():jsondump(p/(name+'.json'),obj)
    opts['outputs']={f.name:digest(f) for f in sorted(p.iterdir())}
    jsondump(p/'manifest.json',opts)
    print('完成',t,p.resolve())

if __name__=='__main__':
    main()
