"""Development-only feature review. No order or trading routines.

Run plan.py screen for the read-only, dependency-free guide. This module accepts
in-memory X/y from engine, never loads a market file, and never retrains a
production model. Use a separate unobserved final test after freezing decisions.
"""
from pathlib import Path
import json, sys
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parent))
import engine, redundancy, relevance, contribution, uncertainty

BASE=Path(__file__).resolve().parent
def _registry():
    return json.loads((BASE/'features.json').read_text(encoding='utf-8'))

def _eligible(x,y,keys,mode,cut):
    """Filter each input by time before using outcomes. Labels must match the same observations."""
    meta=engine.META
    valid={r['key'] for r in _registry() if r['mode']==mode}
    if not keys or len(keys)!=len(set(keys)) or not set(keys)<=valid:
        raise ValueError('特征重复、跨频率或未在字典登记')
    if not x.columns.is_unique or set(x)-set(meta)-valid or set(keys+meta)-set(x):
        raise ValueError('X 必须只含本频率白名单、时钟与主键，且包含所选特征')
    if not y.columns.is_unique or set(meta+['target','label_end','outcome_at'])!=set(y):
        raise ValueError('请使用 engine.labels 的原始规格')
    def trim(raw):
        if not isinstance(raw.available_at.dtype,pd.DatetimeTZDtype) or raw.available_at.isna().any():
            raise ValueError('需要带时区的可见时刻')
        d=raw.loc[raw.available_at<cut].copy()
        for k in ['ts','available_at']:
            d[k]=engine.parse_clock(d[k],k)
        if (d[meta].isna().any().any() or (d.available_at<d.ts).any()
            or d.duplicated(['market','symbol','ts']).any() or d.market.nunique()!=1):
            raise ValueError('单市场完整唯一的历史主键与合法时间是必要条件')
        return d
    a,b=trim(x[meta+keys]),trim(y)
    data=a.merge(b,on=meta,how='outer',validate='one_to_one',indicator=True)
    if not (data['_merge']=='both').all(): raise ValueError('X 与 y 的主键不匹配')
    data=data.drop(columns='_merge')
    for key in ['outcome_at','label_end']:
        if not isinstance(data[key].dtype,pd.DatetimeTZDtype):
            raise ValueError('需要带时区的标签时钟')
        data[key]=data[key].dt.tz_convert('UTC')
    has=data.target.notna()
    if ((data.label_end.notna()!=has)|(data.outcome_at.notna()!=has)).any():
        raise ValueError('标签与目标时钟须成组缺失')
    if (has&((data.outcome_at<=data.available_at)|(data.outcome_at>data.label_end))).any():
        raise ValueError('目标必须在决策后发生，标签只能其后或同时可见')
    data=data.loc[has & (data.label_end<cut)].copy()
    if data.empty: raise ValueError('没有可用的开发样本')
    data=data.sort_values(['ts','symbol']).reset_index(drop=True)
    if data.groupby('ts').available_at.nunique().gt(1).any() or not data.available_at.is_monotonic_increasing:
        raise ValueError('请先按决策时钟同步面板，禁止按未来时刻回填')
    if data.groupby('available_at').ts.nunique().gt(1).any():
        raise ValueError('同一次到达的多帧应先按市场规则归并')
    if mode=='hf':
        zone={'US':'America/New_York','TW':'Asia/Taipei'}.get(data.market.iat[0],'UTC')
        dates=data.ts.dt.tz_convert(zone).dt.date
        if (dates.groupby([data.symbol,data.session]).nunique()>1).any() or (dates!=data.outcome_at.dt.tz_convert(zone).dt.date).any():
            raise ValueError('高频段及目标不能跨当地交易日')
    data[keys+['target']]=data[keys+['target']].apply(pd.to_numeric,errors='raise').astype(float)
    if np.isinf(data[keys+['target']].to_numpy()).any() or (mode=='hf' and not data.target.isin([0.,1.,2.]).all()):
        raise ValueError('数据无穷或类别错误')
    return data

def _split(d,folds,cut,gap):
    clock=pd.Index(d.available_at.unique())
    if len(clock)<2*(folds+1):raise ValueError('可用时点不足，无法建立开发折')
    chunks=np.array_split(np.arange(len(clock)),folds+1)
    for n,period in enumerate(chunks[1:],1):
        start=clock[period[0]]
        end=clock[period[-1]+1] if n<folds else cut
        left=d.available_at<start
        train=d[left & (d.label_end<start-gap)]
        right=(~left) & (d.available_at<end)
        test=d[right & (d.label_end<end)]
        if train.empty or test.empty:raise ValueError('净化后有空的训练或验证段')
        info=dict(fold=n,start=start,end_exclusive=end,n_train=len(train),n_test=len(test),
                  purged_train=int(left.sum()-len(train)),purged_test=int(right.sum()-len(test)),
                  max_train_label=train.label_end.max(),max_test_label=test.label_end.max())
        yield train.reset_index(drop=True),test.reset_index(drop=True),info

def _paired_ci(paired, nfold, block, draws, seed, tolerance=None):
    """Paired gain conditional on the fitted models. One row per timestamp."""
    p=paired.sort_values(['fold','ts'])
    if p.duplicated(['fold','ts']).any():raise ValueError('贡献应由同一时刻所有标的合并计算')
    d=p.drop_gain.to_numpy(dtype=float)
    by=p.groupby('fold').drop_gain
    sizes=by.count()
    out=dict(noninferiority_p=1. if tolerance is not None else np.nan,gain_lo=np.nan,gain_hi=np.nan,gain_p=1.,oos_times=len(d),
             positive_folds=int((by.mean()>0).sum()),negative_folds=int((by.mean()<0).sum()),
             inference='insufficient')
    if len(sizes)!=nfold or not np.isfinite(d).all() or sizes.min()<2*block or (sizes//block).sum()<8 or draws<199:
        return out
    if np.ptp(d)<1e-14:
        out['inference']='degenerate'
        return out
    # Same seed, grid and fold order for all feature comparisons.
    v=uncertainty._draw(d[:,None],p.fold.to_numpy(),block,draws,seed)[:,0]/len(d)
    if not np.isfinite(v).all() or np.ptp(v[1:])<1e-14:
        out['inference']='degenerate'
        return out
    out['gain_lo'],out['gain_hi']=np.quantile(v[1:],[.025,.975])
    out['gain_p']=(1+np.count_nonzero(abs(v[1:]-v[0])>=abs(v[0])-1e-14))/(draws+1)
    if tolerance is not None:
        # One-sided H0: removing this set increases loss by at least tolerance.
        out['noninferiority_p']=(1+np.count_nonzero(v[1:]-v[0]<=v[0]-tolerance+1e-14))/(draws+1)
    out['inference']='ok'
    return out

def _groups(profile,keys,registry):
    """Declare cluster, formula and family blocks prior to inspecting validation labels."""
    groups={}; seen=set()
    def add(name,ns):
        cols=tuple(sorted(set(ns) & set(keys)))
        if len(cols)>1 and cols not in seen:
            groups[name]=list(cols)
            seen.add(cols)
    for cluster,rows in profile[profile.quality=='ok'].groupby('cluster'):
        add('corr_'+rows.representative.iat[0],rows.key)
    for n,(members,_) in enumerate(redundancy._RULES,1):
        if set(members)<=set(keys): add('identity_'+str(n),members)
    for k in keys:
        if k.startswith('xs_'):add('rank_'+k[3:],[k,'mf_'+k[3:]])
    family={}
    for item in registry:
        if item['key'] in keys: family.setdefault(item['group'],[]).append(item['key'])
    for n,g in enumerate(sorted(family),1):add(f'family_{n:02}',family[g])
    return groups

def _combine(paired,folds,block,draws,seed,active,groups,declared,alpha,floor,tolerance=None):
    lines=[]
    for key in list(active)+list(groups):
        gr=paired[paired.key.eq(key)]
        members=groups.get(key,[key])
        stats=dict(key=key,kind=('group' if key in groups else 'single'),
                   members=','.join(members),drop_gain=np.nan,perm_gain=np.nan,rank_gain=np.nan,
                   full_loss=np.nan,inference='not_estimable',gain_p=1.,gain_lo=np.nan,gain_hi=np.nan,
                   positive_folds=0,negative_folds=0,oos_times=0,noninferiority_p=1. if tolerance is not None else np.nan)
        if not gr.empty and gr.fold.nunique()==folds and gr.drop_gain.notna().all():
            for name in ['drop_gain','perm_gain','rank_gain','full_loss']:
                if name in gr and gr[name].notna().any():stats[name]=gr[name].mean()
            stats.update(_paired_ci(gr,folds,block,draws,seed,tolerance))
        lines.append(stats)
    df=pd.DataFrame(lines)
    # Missing/unsupported candidates still count in the original test family.
    df['gain_q']=relevance.adjust_by(list(df.gain_p)+[1.]*(declared-len(active)))[:len(df)]
    df['noninferiority_q']=np.nan
    df['within_tolerance']=False
    if tolerance is not None:
        df['noninferiority_q']=relevance.adjust_by(list(df.noninferiority_p)+[1.]*(declared-len(active)))[:len(df)]
        df['within_tolerance']=(df.inference=='ok') & (df.gain_hi<tolerance) & (df.noninferiority_q<=alpha)
    df['direction']='inconclusive'
    ok=(df.inference=='ok') & (df.gain_q<=alpha)
    df.loc[ok&(df.gain_lo>floor)&(df.positive_folds*3>=folds*2),'direction']='supports'
    df.loc[ok&(df.gain_hi< -floor)&(df.negative_folds*3>=folds*2),'direction']='hurts'
    return df

def _explain(row):
    if row.quality!='ok':return '暂缓，检查原始数据'
    if row.get('coverage_alert',False):return '暂缓，检查验证段缺失'
    if row.get('within_tolerance',False) and row.get('model_beats_prior',False) and row.get('cluster_support',False):
        return '单列移除在容差内，整组有贡献，复核替代方案'
    if row.get('direction')=='supports':
        if not row.get('model_beats_prior',False):return '局部增量，整体未优于朴素对照'
        return '增量候选，待独立确认'
    if row.get('direction')=='hurts':return '移除候选，需跨阶段复核'
    if row.get('cluster_support',False):return '相关组有贡献，单列能否替代待确认'
    if row.get('group_support',False):return '组内复核，检查交互'
    if row.get('cluster_size',0)>1:return '可能冗余，单项与整组对照'
    if row.get('single_signal',False):return '单项有关联，增量未确认'
    return '未决，保留证据'

def diagnose(x,y,keys,mode,*,cutoff,block,folds=3,model='linear',draws=20000,seed=42,
             repeats=5,min_coverage=.60,min_pairs=40,rho=.90,alpha=.10,floor=0.,
             gap='0s',min_cross=5,tolerance=None):
    """Return DataFrames, never trades. cutoff is the exclusive final holdout boundary.
    Caller supplies precomputed, synchronized engine.feature_set and labels.
    The first purged training window fixes the candidate pool and groups for all folds.
    """
    cut=pd.Timestamp(cutoff)
    gap=pd.Timedelta(gap)
    if cut.tzinfo is None or pd.isna(gap) or gap<pd.Timedelta(0):
        raise ValueError('必须显式给出带时区的最终留出边界与非负安全间隔')
    cut=cut.tz_convert('UTC')
    if mode not in ('hf','mf') or model not in ('linear','hist','extra'):raise ValueError('未支持的任务或模型')
    for a,low in [(block,5 if mode=='hf' else 1),(folds,2),(repeats,1),(draws,199),(seed,0),(min_cross,3)]:
        if not isinstance(a,int) or isinstance(a,bool) or a<low:raise ValueError('无效样本设置或块长度')
    if not (0<alpha<1 and np.isfinite(floor) and floor>=0):raise ValueError('错误的统计或实质门槛')
    if tolerance is not None and (isinstance(tolerance,bool) or not np.isfinite(tolerance) or tolerance<=0):
        raise ValueError('非劣容差须为事先声明的正数，留空则不作非劣判断')
    keys=list(keys)
    d=_eligible(x,y,keys,mode,cut)
    windows=_split(d,folds,cut,gap)
    profile=pairs=discovery=groups=None
    reports=[]; folds_info=[]; scorelist=[]; pairedlist=[]
    for train,test,meta in windows:
        f=meta['fold']
        if f==1:
            profile,pairs=redundancy.analyze(train,keys,mode,min_coverage,min_pairs,rho)
            discovery=relevance.evaluate(train,keys,mode,block,draws,seed,min_cross)
            active=sorted(profile.key[profile.quality=='ok'].tolist())
            groups=_groups(profile,active,_registry())
        fold=relevance.evaluate(test,keys,mode,block,1,seed,min_cross)[['key','effect','n_units','move_effect']]
        fold['coverage']=fold.key.map(test[keys].notna().mean())
        fold['fold']=f
        reports.append(fold)
        meta['model_status']='no_eligible_columns'
        if active and mode=='hf' and train.target.nunique()<3:
            meta['model_status']='missing_train_class'
        elif active:
            scores,paired=contribution.compare(train,test,active,mode,model=model,groups=groups,
                                                block=block,repeats=repeats,seed=seed+f)
            meta['model_status']='scored' if scores.status.eq('ok').any() else 'not_estimable'
            scorelist.append(scores.assign(fold=f));pairedlist.append(paired.assign(fold=f))
        folds_info.append(meta)
    per_fold=pd.concat(reports,ignore_index=True)
    g=per_fold.groupby('key')
    summary=profile.merge(discovery,on='key',validate='one_to_one')
    summary['min_test_coverage']=summary.key.map(g.coverage.min())
    summary['coverage_alert']=summary.min_test_coverage<min_coverage
    summary['validation_ic_median']=summary.key.map(g.effect.median())
    share=per_fold.effect*np.sign(per_fold.key.map(discovery.set_index('key').effect))
    same=(share>0).groupby(per_fold.key).sum()
    summary['same_direction_folds']=summary.key.map(same)
    summary['single_signal']=(summary.status=='ok')&(summary.q<=alpha)&((summary.ci_lo>0)|(summary.ci_hi<0))&(summary.same_direction_folds*3>=folds*2)
    contrib=pd.DataFrame()
    scoretab=pd.concat(scorelist,ignore_index=True) if scorelist else pd.DataFrame()
    if active:
        raw=pd.concat([p for p in pairedlist if len(p)],ignore_index=True) if any(len(p) for p in pairedlist) else pd.DataFrame(columns=['key','fold'])
        contrib=_combine(raw,folds,block,draws,seed,active,groups,len(keys),alpha,floor,tolerance)
        contrib['prior_loss']=np.nan
        contrib['mean_abs_term']=np.nan
        if not scoretab.empty:
            stats=scoretab.groupby('key')[['prior_loss','mean_abs_term']].mean()
            contrib['prior_loss']=contrib.key.map(stats.prior_loss)
            contrib['mean_abs_term']=contrib.key.map(stats.mean_abs_term)
            # Equal-time loss comparison uses the same model and prior forecasts per fold.
            prior=scoretab.drop_duplicates('fold')
            if len(prior)==folds and prior.prior_loss.notna().all() and prior.n_times.sum()>0:
                contrib['prior_loss']=np.average(prior.prior_loss,weights=prior.n_times)
            else:
                contrib['prior_loss']=np.nan
        contrib['model_beats_prior']=contrib['full_loss']<contrib['prior_loss']
        single=contrib[contrib.kind=='single'].drop(columns=['kind','members'])
        summary=summary.merge(single,on='key',how='left',validate='one_to_one')
        lookup={k:[] for k in keys}
        for name in contrib.key[(contrib.kind=='group')&(contrib.direction=='supports')]:
            for k in groups[name]: lookup[k].append(name)
        summary['supported_groups']=summary.key.map(lambda k: ','.join(lookup[k]))
        summary['group_support']=summary.supported_groups.str.len()>0
        summary['cluster_support']=summary.key.map(lambda k:any(n.startswith('corr_') for n in lookup[k]))
    summary['review']=summary.apply(_explain,axis=1)
    config=dict(mode=mode,model=model,declared_keys=keys,cutoff_exclusive=str(cut),
                folds=folds,block=block,seed=seed,repeats=repeats,draws=draws,alpha=alpha,floor=floor,tolerance=tolerance,
                min_coverage=min_coverage,min_pairs=min_pairs,rho=rho,gap=str(gap),min_cross=min_cross,
                groups=groups,active=active,logical_test_count=len(keys)+len(groups),
                scope='研究开发段，候选与组在首个训练段冻结。未评估最终封存段，不输出策略。')
    return dict(summary=summary,contribution=contrib,folds=pd.DataFrame(folds_info),
                pairs=pairs,stability=per_fold,fold_contribution=scoretab,
                config=config)

def save(result,out):
    """Write aggregate evidence only; never overwrite an earlier review."""
    p=Path(out)
    p.mkdir(parents=True,exist_ok=False)
    for k,v in result.items():
        if isinstance(v,pd.DataFrame):v.to_csv(p/(k+'.csv'),index=False,encoding='utf-8-sig')
        else:(p/(k+'.json')).write_text(json.dumps(v,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    print('仅提供方法接口。查阅说明请用 python3 -I -B plan.py screen。')
