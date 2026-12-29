"""Auditable research queues. This is neither a trained model nor an order signal."""
from datetime import datetime
import math
import json
from pathlib import Path
import argparse


def require(ok, why):
    if not ok:
        raise ValueError(why)


def at(s):
    dt=datetime.fromisoformat(s.replace('Z','+00:00'))
    require(dt.tzinfo is not None,'必须指定时区')
    return dt


def valid(x):
    return type(x) in (int,float) and math.isfinite(x)


def assess(doc):
    cutoff=at(doc['as_of'])
    p=doc['policy']
    n=p['annual_periods']
    require(type(n) is int and n>=2,'至少需要两个完整财年')
    features=('quality_pct','theme_pct','attention_pct')
    require(all(valid(p[k]) and 0<=p[k]<=100 for k in features),'分位阈值无效')
    require(at(p['frozen_at'])<=cutoff,'规则冻结时间晚于研究时点')
    result=[]
    seen=set()
    for item in doc['cases']:
        name=item['case_id']
        require(name and name not in seen,'缺少或重复 case_id')
        seen.add(name)
        rec={'case_id':name,'group':'待补证','reasons':[]}
        result.append(rec)
        def flag(group, why):
            rec['group']=group
            rec['reasons'].append(why)
        if at(item['available_at'])>cutoff:
            flag('未可见','证据晚于截点')
            continue
        if not item.get('sources') or item.get('comparable') is not True:
            flag('待补证','缺来源或口径尚未核对')
            continue
        year=item['last_reported_fy']
        require(type(year) is int and year<=cutoff.year+1,'财年不合理')
        periods={}
        for obs in item.get('annual',[]):
            y=obs['fy']
            require(type(y) is int,'财年必须为整数')
            if at(obs['available_at'])>cutoff or y>year:
                continue
            require(y not in periods,'同一财年有多个版本，请先按时点选择')
            periods[y]=obs
        window=[periods.get(y,{}) for y in range(year-n+1,year+1)]
        rev=[r.get('revenue') for r in window]
        ni=[r.get('parent_profit') for r in window]
        if all(valid(v) for v in ni) and max(ni)<0:
            flag('筛除','连续完整财年归母亏损')
        if all(valid(v) for v in rev) and all(a>b for a,b in zip(rev,rev[1:])):
            flag('筛除','完整财年营收逐年下降')
        if item.get('miss') is True:
            flag('筛除' if rec['group']=='筛除' else '重评','实际披露低于冻结预期，复查原逻辑')
        if rec['reasons']:
            continue
        if not all(valid(v) for v in rev+ni):
            flag('待补证','多期历史不完整')
            continue
        if item.get('miss') is not False:
            flag('待补证','尚未核实与事前预期的差异')
            continue
        if item.get('coverage_ok') is not True or not all(
                valid(item.get(k)) and 0<=item[k]<=100 for k in features):
            flag('待补证','人数或口径不足，不能判定低关注')
            continue
        if item.get('crowded') is True or item.get('priced_in') is True:
            flag('反方复查','拥挤或已有定价证据')
        elif item.get('crowded') is not False or item.get('priced_in') is not False:
            flag('待补证','未核实共识与拥挤')
        elif item['quality_pct']>=p['quality_pct'] and item['theme_pct']>=p['theme_pct']:
            if item['attention_pct']<=p['attention_pct']:
                flag('优先深研','质量与题材兑现分位高、关注分位低。待独立反证')
            else:
                flag('对照池','质量与题材兑现分位高，关注分位不低')
        else:
            flag('观察','未同时满足质量和题材条件')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description='使用已审查的证据卡分流，仅作研究')
    p.add_argument('input',type=Path)
    args=p.parse_args()
    try:
        doc=json.loads(args.input.read_text(encoding='utf-8'))
        print(json.dumps(assess(doc),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,TypeError,AttributeError,OSError) as exc:
        p.error(str(exc))
