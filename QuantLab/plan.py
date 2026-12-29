"""Read-only design registry. Python standard library only. No data access beyond bundled method definitions."""
import argparse,json,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent
def load(name):return json.loads((BASE/(name+'.json')).read_text('utf-8'))
def training(key=None):
    """Only read method definitions. No fit, evaluation, market access, or writes."""
    data=load('training')
    pairs={r['id']:r for r in data['recipes']}
    tuning={r['id']:r for r in data['models']}
    windows={r['id']:r for r in data['windows']}
    sections={r['id']:r for r in data['protocol']}
    sources={r['id']:r for r in data['sources']}
    features={r['key']:r for r in load('features')}
    index={r['key']:r for r in data['by_feature']}
    model_index={r['id']:r for r in data['by_model']}
    labels={r['id']:r for r in load('labels')['cards']}
    query=(key or '').strip()
    q=query.upper()
    result=dict(scope=data['scope'])
    def brief(row):
        return {k:row[k] for k in ('id','name','mode','split','first','first_name','usable')}
    def subset(keys):
        return [brief(pairs[k]) for k in keys.split()]
    def refs(row):
        return [sources[k] for k in row['refs'].split()]
    if q in ('','HF','MF') or q in {r['id'] for r in load('routes')}:
        rows=[brief(r) for r in pairs.values() if not q or q==r['mode'].upper() or q in r['routes'].split()]
        return dict(result,count=len(rows),targets=rows,guide='T1 至 T6 查方法，HA 至 HD、MA 至 MD 查时间窗，支持标签、模型或特征键反查。')
    if q in pairs:
        r=pairs[q]
        return dict(result,recipe=r,label=labels[q],core=[features[k] for k in r['core'].split()],
                    extra=[features[k] for k in r['extra'].split()],split=windows[r['split']],
                    first=tuning[r['first']],alternatives=[tuning[k] for k in r['challengers'].split()],
                    support=[tuning[k] for k in r['aux'].split()],references=refs(r),
                    checklist=[v['id']+' '+v['name'] for v in sections.values()])
    if q in tuning:
        m=tuning[q]
        return dict(result,model=m,links={k:subset(model_index[q][k]) for k in ['first','challengers','aux']},
                    references=refs(m))
    if query.lower() in index:
        k=query.lower()
        return dict(result,feature=features[k],core= subset(index[k]['core']),extra=subset(index[k]['extra']))
    if q in windows:
        return dict(result,split=windows[q],labels=[brief(r) for r in pairs.values() if r['split']==q],
                    protocol=sections['T2'])
    if q in sections:
        return dict(result,protocol=sections[q],references=refs(sections[q]))
    if q=='GUIDE':
        return dict(result,protocol=list(sections.values()),windows=list(windows.values()))
    raise KeyError(query)


def decision(key=None):
    """Read decision reference cards. This never processes predictions or orders."""
    d=load('decision')
    cards={r['id']:r for r in d['cards']}
    records={r['id']:r for t in ('cards','common','examples','markets') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(ids):
        return [{k:records[i][k] for k in ('id','group','name')} for i in ids]
    if q in ('','HF','MF'):
        hits=[i for i,r in cards.items() if not q or r['mode']==q.lower()]
        return dict(out,count=len(hits),cards=summaries(hits),
                    common=summaries(r['id'] for r in d['common']),
                    examples=summaries(r['id'] for r in d['examples'] if not q or r['mode']==q.lower()),
                    markets=summaries(r['id'] for r in d['markets']),
                    lookup='DH01–DH13、DM01–DM16、K01–K07、X01–X06、G01–G09，或用原标签与模型编号反查。')
    if q in records:
        r=records[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    for kind in ('by_label','by_model'):
        if q in d[kind]:
            hits=d[kind][q].split()
            return dict(out,query=q,count=len(hits),cards=[cards[i] for i in hits],
                        sources=[sources[k] for k in dict.fromkeys(k for i in hits for k in cards[i]['refs'].split())])
    raise KeyError(q)

def execution(key=None):
    """Read-only execution method registry. No simulation inputs or order interface."""
    d=load('execution')
    cards={r['id']:r for r in d['cards']}
    rows={r['id']:r for t in ('cards','common','examples','markets') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(ids):
        return [{k:rows[i][k] for k in ('id','group','name')} for i in ids]
    if q in ('','HF','MF'):
        hits=[i for i,r in cards.items() if not q or r['mode']==q.lower()]
        return dict(out,count=len(hits),cards=summaries(hits),
                    paths=d['paths'] if not q else [d['paths'][int(q=='MF')]],
                    common=summaries(r['id'] for r in d['common']),
                    examples=summaries(r['id'] for r in d['examples'] if not q or r['mode']==q.lower()),
                    markets=summaries(r['id'] for r in d['markets']),
                    lookup='EH01–EH18、EM01–EM17、EC01–EC08、EX01–EX08、EV01–EV12。可按原有决策、相关标签、交易条件或 TW、US 反查。')
    if q in rows:
        r=rows[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    hits=[]
    if q in ('TW','US') or q in {r['id'] for r in load('decision')['markets']}:
        hits=[r for r in d['markets'] if q==r['market'] or q in r['prior'].split()]
    for col in ('by_decision','by_label'):
        if q in d[col]:
            hits=[cards[i] for i in d[col][q].split()]
            break
    if hits:
        return dict(out,query=q,count=len(hits),cards=hits,
                    sources=[sources[k] for k in dict.fromkeys(k for r in hits for k in r['refs'].split())])
    if q in {r['id'] for r in load('labels')['cards']}:
        return dict(out,query=q,count=0,cards=[],reason='该标签没有直接撮合任务。请先按 decision 查预测如何形成意向，再用相关 DH 或 DM 编号查执行条件。')
    raise KeyError(q)

def portfolio(key=None):
    """Read method definitions and synthetic examples only. No portfolio inputs."""
    d=load('portfolio')
    rows={r['id']:r for t in ('cards','common','examples','stress') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(items):
        return [{k:r[k] for k in ('id','group','name')} for r in items if not q or r.get('mode','双频') in (q.lower(),'双频')]
    if q in ('','HF','MF'):
        hits=summaries(d['cards'])
        return dict(out,count=len(hits),cards=hits,paths=d['paths'] if not q else [d['paths'][int(q=='MF')]],
                    common=summaries(d['common']),examples=summaries(d['examples']),stress=summaries(d['stress']),
                    lookup='PH01–PH18、PM01–PM20、PC01–PC08、PX01–PX08、PS01–PS12。可按决策、执行或交易场所规则编号反查。')
    if q in rows:
        r=rows[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    for col in ('by_decision','by_execution','by_venue'):
        if q in d[col]:
            hits=[rows[i] for i in d[col][q].split()]
            return dict(out,query=q,count=len(hits),cards=hits,
                        sources=[sources[i] for i in dict.fromkeys(i for r in hits for i in r['refs'].split())])
    raise KeyError(q)

def backtest(key=None):
    """Read method definitions and synthetic examples only. No backtest inputs."""
    d=load('backtest')
    rows={r['id']:r for t in ('cards','common','examples','metrics','zero') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(items):
        return [{k:r[k] for k in ('id','group','name')} for r in items if not q or r.get('mode','双频') in (q.lower(),'双频')]
    if q in ('','HF','MF'):
        hits=summaries(d['cards'])
        return dict(out,count=len(hits),cards=hits,paths=d['paths'] if not q else [d['paths'][int(q=='MF')]],
                    common=summaries(d['common']),examples=summaries(d['examples']),metrics=summaries(d['metrics']),zero=summaries(d['zero']),
                    lookup='BH01–BH18、BM01–BM20、BC01–BC08、BK01–BK16、BZ01–BZ08、BX01–BX08。可按决策、执行或组合风控编号反查。')
    if q in rows:
        r=rows[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    for col in ('by_decision','by_execution','by_portfolio'):
        if q in d[col]:
            hits=[rows[i] for i in d[col][q].split()]
            return dict(out,query=q,count=len(hits),cards=hits,
                        sources=[sources[i] for i in dict.fromkeys(i for r in hits for i in r['refs'].split())])
    raise KeyError(q)

def robust(key=None):
    """Read method definitions and synthetic examples only. No robust inputs."""
    d=load('robust')
    rows={r['id']:r for t in ('cards','common','examples','tests','gates') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(items):
        return [{k:r[k] for k in ('id','group','name')} for r in items if not q or r.get('mode','双频') in (q.lower(),'双频')]
    if q in ('','HF','MF'):
        hits=summaries(d['cards'])
        return dict(out,count=len(hits),cards=hits,paths=d['paths'] if not q else [d['paths'][int(q=='MF')]],
                    common=summaries(d['common']),examples=summaries(d['examples']),tests=summaries(d['tests']),gates=summaries(d['gates']),
                    lookup='RH01–RH18、RM01–RM20、RC01–RC08、RK01–RK16、RG01–RG08、RX01–RX08。可按切分、训练流程、回测、绩效、执行或组合风控编号反查。')
    if q in rows:
        r=rows[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    for col in ('by_backtest','by_portfolio','by_execution','by_schedule','by_protocol','by_metric'):
        if q in d[col]:
            hits=[rows[i] for i in d[col][q].split()]
            return dict(out,query=q,count=len(hits),cards=hits,
                        sources=[sources[i] for i in dict.fromkeys(i for r in hits for i in r['refs'].split())])
    raise KeyError(q)

def paper(key=None):
    """Read method definitions and synthetic examples only. No paper inputs."""
    d=load('paper')
    rows={r['id']:r for t in ('cards','common','examples','tests','gates') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(items):
        return [{k:r[k] for k in ('id','group','name')} for r in items if not q or r.get('mode','双频') in (q.lower(),'双频')]
    if q in ('','HF','MF'):
        hits=summaries(d['cards'])
        return dict(out,count=len(hits),cards=hits,paths=d['paths'] if not q else [d['paths'][int(q=='MF')]],
                    common=summaries(d['common']),examples=summaries(d['examples']),tests=summaries(d['tests']),gates=summaries(d['gates']),
                    lookup='WH01–WH18、WM01–WM18、WC01–WC10、WK01–WK10、WG01–WG10、WX01–WX08。按稳健性、回测、撮合或组合风控编号反查。')
    if q in rows:
        r=rows[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    for col in ('by_backtest','by_portfolio','by_execution','by_robust'):
        if q in d[col]:
            hits=[rows[i] for i in d[col][q].split()]
            return dict(out,query=q,count=len(hits),cards=hits,
                        sources=[sources[i] for i in dict.fromkeys(i for r in hits for i in r['refs'].split())])
    raise KeyError(q)

def production(key=None):
    """Read method definitions and synthetic examples only. No production inputs."""
    d=load('production')
    rows={r['id']:r for t in ('cards','common','examples','tests','gates','brokers') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(items):
        return [{k:r[k] for k in ('id','group','name')} for r in items if not q or r.get('mode','双频') in (q.lower(),'双频')]
    if q in ('','HF','MF'):
        hits=summaries(d['cards'])
        return dict(out,count=len(hits),cards=hits,paths=d['paths'] if not q else [d['paths'][int(q=='MF')]],
                    brokers=summaries(d['brokers']),common=summaries(d['common']),examples=summaries(d['examples']),tests=summaries(d['tests']),gates=summaries(d['gates']),
                    lookup='ZH01–ZH18、ZM01–ZM18、ZC01–ZC10、ZV01–ZV04、ZK01–ZK10、ZG01–ZG10、ZX01–ZX08。按模拟、回测、执行或组合编号反查。')
    if q in rows:
        r=rows[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    for col in ('by_backtest','by_portfolio','by_execution','by_paper'):
        if q in d[col]:
            hits=[rows[i] for i in d[col][q].split()]
            return dict(out,query=q,count=len(hits),cards=hits,
                        sources=[sources[i] for i in dict.fromkeys(i for r in hits for i in r['refs'].split())])
    raise KeyError(q)

def monitor(key=None):
    """Lookup monitoring methods and synthetic examples only. No connection or training."""
    d=load('monitor')
    rows={r['id']:r for t in ('cards','common','examples','tests','gates') for r in d[t]}
    sources={r['id']:r for r in d['sources']}
    q=(key or '').strip().upper()
    out=dict(scope=d['scope'],guide=d['guidance'])
    def summaries(items):
        return [{k:r[k] for k in ('id','group','name')} for r in items if not q or r.get('mode','双频') in (q.lower(),'双频')]
    if q in ('','HF','MF'):
        hits=summaries(d['cards'])
        return dict(out,count=len(hits),cards=hits,paths=d['paths'] if not q else [d['paths'][int(q=='MF')]],
                    common=summaries(d['common']),examples=summaries(d['examples']),tests=summaries(d['tests']),gates=summaries(d['gates']),
                    lookup='YH01–18、YM01–18、YC01–10、YK01–12、YG01–12、YX01–10。可用原特征名、标签、模型、生产、模拟或稳健性方法卡编号反查。')
    if q in rows:
        r=rows[q]
        return dict(out,card=r,sources=[sources[i] for i in r['refs'].split()])
    for profile in d['profiles']:
        if q==profile['id'].upper():
            out['profile']=profile
            break
    refs=out['profile']['links'] if 'profile' in out else next((d[k][q] for k in ('by_production','by_paper','by_robust') if q in d[k]),None)
    if refs:
        hits=[rows[i] for i in refs.split()]
        return dict(out,query=key.strip(),count=len(hits),cards=hits,
                    sources=[sources[i] for i in dict.fromkeys(i for r in hits for i in r['refs'].split())])
    raise KeyError(q)

def pipeline(key=None):
    """Look up research contracts. Never interpret key as code, path or a live instruction."""
    d=load('pipeline')
    result=dict(scope=d['scope'],guide=d['guide'])
    text=(key or '').strip()
    q=text.casefold()
    cards=d['stages']
    byid={r['id']:r for r in cards}
    def brief(r):
        return {k:r[k] for k in ('id','name','mode','artifact','pre','lead','review','next','retry')}
    def brief_list(keys):
        return [brief(byid[s]) for s in keys.split()]
    def find(name):
        return next((r for r in d[name] if r['id'].casefold()==q),None)
    def refs(ids):
        return [d['index'][k] for k in ids.split()]
    if q in ('','hf','mf'):
        hits=[brief(r) for r in cards if not q or r['mode']==q]
        return dict(result,count=len(hits),stages=hits,
            routes=[r['id'] for r in d['tracks'] if not q or r['mode']==q],
            roles=[r['id'] for r in d['roles']],faults=[r['id'] for r in d['faults']],
            lookup='按 QH、QM 阶段，QF 问题，quant_ 角色全名或原模块编号查阅。仅返回方法。')
    if q in ('review','review-hf','review-mf','review-shared'):
        mode={'review-hf':'hf','review-mf':'mf','review-shared':'双频'}.get(q)
        rows=[x for x in d['review'] if not mode or x['mode']==mode]
        return dict(result,count=len(rows),items=rows,scope_note='按专属频率分列。两条路线均另查 review-shared。仅核对方法，不证明可用或盈利。')
    r=find('review')
    if r:
        return dict(result,review=r,stages=brief_list(r['steps']),methods=refs(r['refs']))
    if q in ('roles','tracks','faults'):
        return dict(result,count=len(d[q]),items=d[q])
    r=find('stages')
    if r:
        return dict(result,stage=r,requires=brief_list(r['pre']),next_review=brief_list(r['next']),
            fallback=brief(byid[r['retry']]),queries=['python3 -I -B plan.py '+v.replace('/',' ') for v in r['refs'].split()])
    r=find('roles')
    if r:
        return dict(result,role=r,work={f:brief_list(r[f]) for f in ('lead','review','consult','optional')})
    r=find('faults')
    if r:
        return dict(result,fault=r,repair=brief_list(r['route']),methods=refs(r['refs']))
    r=find('tracks')
    if r:
        return dict(result,track=r,methods=refs(r['chain']),support=refs(r['related']),skeleton=brief_list(r['stages']))
    item=next((v for k,v in d['index'].items() if k.casefold()==q),None)
    if item:
        return dict(result,method=item,review_ids=[r['id'] for r in d['review'] if item['id'] in r['refs'].split()],stages=brief_list(item['steps']),direct=brief_list(item['direct']))
    raise KeyError(text)

def build(kind,key=None):
    if kind=='pipeline':return pipeline(key)
    if kind=='monitor':return monitor(key)
    if kind=='production':return production(key)
    if kind=='paper':return paper(key)
    if kind=='robust':return robust(key)
    if kind=='backtest':return backtest(key)
    if kind=='portfolio':return portfolio(key)
    if kind=='execution':return execution(key)
    if kind=='decision':return decision(key)
    if kind=='training':return training(key)
    F={r['key']:r for r in load('features')}
    M={r['id']:r for r in load('models')}
    P={r['id']:r for r in load('routes')}
    S={r['id']:r for r in load('sources')}
    if kind in ('label','model','route','list'):
        target=load('labels')
        rows=target['cards']
        def brief(r):
            return {k:r[k] for k in ['id','name','mode','task','group','unit','related_routes','status']}
        def by_route(code):
            return [brief(r) for r in rows if code in r['related_routes'].split()]
    if kind=='label':
        key=key.strip().upper() if key else ''
        if not key or key in ('HF','MF') or key in P:
            if key in P:
                subset=by_route(key)
            else:
                subset=[brief(r) for r in rows if not key or key==r['mode'].upper()]
            return dict(scope=target['scope'],count=len(subset),labels=subset)
        label={r['id']:r for r in rows}[key]
        refs={s['id']:s for s in target['sources']}
        return dict(scope=target['scope'],label=label,notation=target['convention'][label['mode']],
                    routes=[P[b]['name'] for b in label['related_routes'].split()],
                    candidates=[M[m] for m in label['models'].split()],
                    references=[refs[v] for v in label['refs'].split()])
    if kind=='screen':
        spec=load('screening')
        steps={k['id']:k for k in spec['steps']}
        if not key:
            return dict(scope='方法查询，不加载行情或模型。184 项未做市场判定。',steps=spec['steps'],
                        synthetic_case=spec['examples'],references=spec['sources'])
        if key in steps:
            return dict(design=steps[key],references=[v for v in spec['sources'] if v['id'] in steps[key]['refs'].split()])
        row={v['key']:v for v in spec['cards']}[key]
        return dict(review=row,checklist=list(steps),formula_neighbors=[F[n] for n in row['links'].split()])
    if kind=='list':
        return dict(mode='仅方法',features=len(F),models=len(M),pipeline='pipeline 只查双频流程、角色、验收、返工和原编号。review 返回复核记录，不启动研发或交易',monitor='monitor 只查监控、衰退、重训与退场方法，不接入服务',production='production 仅查生产部署、订单管理及风险方法，不运行交易程序',paper='paper 只查模拟、影子、漂移、对账与实盘前评审，无交易权限',robust='robust 按频率、验证方法、检验、稳健性、验收和上游编号查文档',backtest='backtest 按频率、回测方法、指标、归因、零成交或上游编号查文档',portfolio='portfolio 按频率、组合方法、决策、执行或极端风险查文档',execution='execution 按频率、决策、标签、市场、撮合方法或分步算例查文档',decision='decision 按频率、决策卡、共用规则、算例、市场规则、标签或模型查方法',training='training 可查标签、特征、模型、时间窗及 T1–T6',label_count=len(rows),screen='FS01 … FS06 或特征键',routes={k:v['name'] for k,v in P.items()})
    if kind=='feature':
        f=F[key]
        return dict(feature=f,glossary=load('glossary')[key.split('_')[0]])
    if kind=='model':
        m=M[key]
        return dict(model=m,label_candidates=[brief(r) for r in rows if key in r['models'].split()],references=[S[k] for k in m['refs'].split()],status='仅输出说明，未执行模型')
    if kind=='route':
        p=P[key];keys=p['keys'].split(); models=p['models'].split()
        return dict(mode='方法设计。未读取行情、未运行模型。',plan=p,label_candidates=by_route(key),columns=[F[f] for f in keys],
            candidates=[M[k] for k in models],baselines_available_for_this_label=[
            m for m in models if M[m]['code']!='spec' and p['label_code']!='spec'],
            validation=['事前固定股票池、交易时段、口径和标签期限','按可见时间分折，净化跨界标签',
                        '全程保留简单对照和失败记录','留出一次未触碰的最终验收段，任何筛选只用过去数据'],
            caveat='有标签函数也不表示具备原始数据、匹配对照或完整策略。MF02 的 LM40 无通用标签实现，LM01 仅作价格对照。')
    raise KeyError(kind)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=['list','feature','model','route','screen','label','training','decision','execution','portfolio','backtest','robust','paper','production','monitor','pipeline'],nargs='?',default='list')
    p.add_argument('key',nargs='?',help='pipeline 可查 review、review-hf、review-mf、review-shared、AH、AM、AC、hf、mf、QH、QM、QF、roles、tracks、faults、角色全名或原编号。monitor 可查 hf、mf、YH、YM、YC、YK、YG、YX、特征名、标签、模型或生产、模拟、稳健性方法卡编号。production 可查 hf、mf、ZH、ZM、ZC、ZV、ZK、ZG、ZX 或模拟、回测、组合、执行编号。paper 可查 hf、mf、WH、WM、WC、WK、WG、WX、稳健性、回测、组合或执行编号。robust 可查 hf、mf、RH、RM、RC、RK、RG、RX、训练窗口与流程、回测、绩效、执行或组合编号。backtest 可查 hf、mf、BH、BM、BC、BK、BZ、BX 及决策、执行、组合编号。portfolio 可查 hf、mf、组合与风险编号、决策、执行、市场规则。execution 可查 hf、mf、执行卡、市场、决策与相关标签。decision 可查决策卡、hf、mf、标签、模型、共用规则、算例与市场编号。label 或 training 可查 hf、mf、方案号或标签号。training 还可查特征键、模型、切分代码及 T1–T6。')
    a=p.parse_args()
    try: print(json.dumps(build(a.kind,a.key),ensure_ascii=False,indent=2))
    except KeyError as exc:p.error('请从方法目录指定正确的标识 '+str(exc))
