"""Build an as-collected, non-historical company panel. No trade ranking."""
from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path
from collections import defaultdict, Counter
import hashlib
import json
import math


def stamp(value):
    t = datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.tzinfo is None:
        raise ValueError('时间需要时区')
    return t


def field(row, *names):
    for k in names:
        if k in row and row[k] is not None:
            return str(row[k]).strip()
    return ''


def number(r, *keys, positive=False):
    try:
        v = float(field(r,*keys).replace(',',''))
        return v if math.isfinite(v) and (not positive or v>0) else None
    except ValueError:
        return None


def ratio(v, total):
    if total is None or total<=0 or v is None:
        return None
    return round(100*v/total, 5)


def rocdate(d):
    d = str(d).strip().replace('/','').replace('-','')
    if not d.isdigit() or len(d) not in (5,6,7,8):
        return None
    if len(d) in (5,7):
        d = str(int(d[:3])+1911)+d[3:]
    fmt = '%Y%m' if len(d)==6 else '%Y%m%d'
    try:
        dt = datetime.strptime(d,fmt)
    except ValueError:
        return None
    return dt.strftime('%Y-%m' if len(d)==6 else '%Y-%m-%d')


def fperiod(row):
    y,q=field(row,'年度','Year'),field(row,'季別','Season')
    if not y.isdigit() or q not in ('1','2','3','4'):
        return None
    return str(int(y)+(1911 if len(y)<4 else 0))+'Q'+q


def load_source(root, m, key, cut, missing):
    f=m.get(key,{})
    if f.get('status')!='ok' or not f.get('available_at') or stamp(f['available_at'])>cut:
        missing.append(key)
        return {}
    b=(root/(key+'.json')).read_bytes()
    if hashlib.sha256(b).hexdigest()!=f['sha256']:
        raise ValueError('快照校验不符 '+key)
    d={}
    for row in json.loads(b):
        code=field(row,'公司代號','Code','SecuritiesCompanyCode')
        if not code or code in d:
            raise ValueError('缺标识或重复 '+key+' '+code)
        d[code]=row
    return d


def rank(rows, value, when):
    groups=defaultdict(list)
    for r in rows:
        if value=='yoy' and not (r.get('revenue_base') is not None and r['revenue_base']>0):
            continue
        if r[value] is not None and r[when] and r['industry_code']:
            groups[r['board'],r['industry_code'],r[when]].append(r)
    for group in groups.values():
        counts=Counter(r[value] for r in group)
        below=0
        pct={}
        for k,c in sorted(counts.items()):
            pct[k]=round((below+0.5*c)*100/len(group),2)
            below+=c
        for r in group:
            r[value+'_n']=len(group)
            if len(group)>=5:
                r[value+'_pct']=pct[r[value]]


def build(root, as_of):
    cut=stamp(as_of)
    m=json.loads((root/'manifest.json').read_text(encoding='utf-8'))['feeds']
    missing=[]
    rows=[]
    matched={}
    for b in ('L','O'):
        src={k:load_source(root,m,b+'_'+k,cut,missing)
             for k in ('identity','revenue','income','balance','eps','day','pe')}
        matched[b]={k:len(set(src['identity']) & set(s)) for k,s in src.items()}
        for code, company in src['identity'].items():
            rev,inc,bs,eps,day,pe=(src[x].get(code,{}) for x in ('revenue','income','balance','eps','day','pe'))
            total=number(inc,'營業收入',positive=True)
            row={
                'board':b,'code':code, 'name':field(day,'Name','CompanyName') or field(company,'公司名稱','CompanyName'),
                'industry_code':field(company,'產業別','SecuritiesIndustryCode'),
                'industry':field(rev,'產業別') or field(eps,'產業別') or '待核对',
                'revenue_base':number(rev,'營業收入-去年當月營收'),'revenue_current':number(rev,'營業收入-當月營收'),
                'month':rocdate(field(rev,'資料年月')), 'yoy':number(rev,'營業收入-去年同月增減(%)'),
                'period':fperiod(inc), 'gross':ratio(number(inc,'營業毛利（毛損）','營業毛利(毛損)'),total),
                'op':ratio(number(inc,'營業利益（損失）'),total),
                'net':ratio(number(inc,'本期淨利（淨損）'),total),
                'bs_period':fperiod(bs),'debt':ratio(number(bs,'負債總計'),number(bs,'資產總計')),
                'eps_period':fperiod(eps),'eps':number(eps,'基本每股盈餘(元)','基本每股盈餘（元）','基本每股盈餘'),
                'price_date':rocdate(field(day,'Date')), 'price':number(day,'ClosingPrice','Close',positive=True),
                'pe_date':rocdate(field(pe,'Date')), 'pe':number(pe,'PEratio','PriceEarningRatio',positive=True),
            }
            row['missing']=[n for n in ('yoy','gross','op','net','debt','eps','price','pe') if row[n] is None]
            notes=[]
            if rev and (row['revenue_base'] is None or row['revenue_base']<=0):
                notes.append('去年同月基数缺失或非正，保留公告值，年增不参与同业分位')
            if row['yoy'] is not None and abs(row['yoy'])>=1000:
                notes.append('年增绝对值达到 1,000%，核查基期与一次性因素')
            if row['net'] is not None and row['eps'] is not None and row['net']*row['eps']<0:
                notes.append('合并净利率与 EPS 异号，请复核归属口径及期间')
            if row['price'] is None and row['pe'] is not None:
                notes.append('本益比有值但缺有效收盘价，请核对定价口径')
            if not inc:
                notes.append('一般业损益表未匹配，需核实是否适用专属行业报表')
            if row['price_date'] and row['pe_date'] and row['price_date']!=row['pe_date']:
                notes.append('收盘与估值日期不一致')
            if row['period'] and row['eps_period'] and row['period']!=row['eps_period']:
                notes.append('损益表与 EPS 期间不一致')
            row['notes']=notes
            rows.append(row)
    if not rows:
        raise ValueError('截点内没有可用的公司主档')
    for k,w in [('yoy','month'),('gross','period'),('op','period'),('net','period'),('debt','bs_period'),
                ('eps','eps_period'),('pe','pe_date')]:
        rank(rows,k,w)
    return {'as_of':as_of,'missing_sources':missing,'matches':matched,'rows':rows,
            'scope':'公司主档探索，同板同业同期。当前快照不可回填历史，不作交易信号。',
            'feeds':{k:{f:v[f] for f in ('url','rows','sha256','available_at') if f in v} for k,v in m.items()
                     if v.get('status')=='ok' and stamp(v['available_at'])<=cut}}


def main():
    p=ArgumentParser(description='从台股快照生成财务研究底表与可选离线浏览器页面')
    p.add_argument('snapshot',type=Path)
    p.add_argument('--as-of',required=True)
    p.add_argument('--html',type=Path)
    p.add_argument('--json',type=Path)
    args=p.parse_args()
    if args.html and args.json and args.html.resolve()==args.json.resolve():
        p.error('请使用不同输出文件')
    for dest in [args.html,args.json]:
        if dest and (dest.exists() or dest.is_symlink()):
            p.error('不会覆盖已有文件 '+str(dest))
    try:
        data=build(args.snapshot,args.as_of)
        encoded=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        if args.html:
            template=(Path(__file__).resolve().parents[1]/'handbook'/'panel.html').read_text(encoding='utf-8')
            page=template.replace('/*PAYLOAD*/null',encoded.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026'))
            with args.html.open('x',encoding='utf-8') as out:
                out.write(page)
        if args.json:
            with args.json.open('x',encoding='utf-8') as out:
                out.write(encoded+'\n')
        if args.html or args.json:
            print('主档行数',len(data['rows']), '匹配记录',data['matches'],'缺源',data['missing_sources'])
        else:
            print(encoded)
    except (KeyError, ValueError, OSError, TypeError) as e:
        p.error(str(e))


if __name__=='__main__':
    main()
