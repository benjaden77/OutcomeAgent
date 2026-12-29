"""Offline, as-collected US company panel. JSON on stdout. No trades or price forecasts."""
import argparse
from collections import defaultdict
from datetime import date, datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def check(value, error):
    if not value:
        raise ValueError(error)


def stamp(value):
    check(isinstance(value, str) and 'T' in value, '须指定含日期、时间和时区的 ISO 8601 时点')
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    check(dt.tzinfo is not None, '时间缺少时区')
    return dt.astimezone(timezone.utc)


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def read_file(root, name, meta=None, decode=True):
    file = root/name
    check(not file.is_symlink() and file.is_file(), '输入文件缺失或为符号链接 ' + name)
    buf = file.read_bytes()
    if meta is not None:
        check(meta.get('path') == name and hashlib.sha256(buf).hexdigest() == meta['sha256'],
              '清单路径或校验值不符 ' + name)
    return json.loads(buf) if decode else None


def financial_rows(root, feeds, key, cut):
    meta = feeds.get(key, {})
    if meta.get('status') != 'ok':
        return []
    available = stamp(meta['available_at'])
    check(available <= cut, 'SEC 文件晚于截止时间 ' + key)
    for dep in meta.get('inputs', []):
        check(dep in (key[:-5]+'submissions', key[:-5]+'companyfacts'), '未知 SEC 文件依赖')
        parent = feeds[dep]
        check(parent['status'] == 'ok' and stamp(parent['available_at']) <= available,
              'SEC 上游状态或时点不符')
        read_file(root, dep+'.json', parent, decode=False)
    rows = read_file(root, key+'.json', meta)
    check(isinstance(rows, list) and rows, '缺少已标记完成的 SEC 数据')
    return rows


def select(records, cik, cut, eastern, issues):
    # Group by the actual start and end dates, never by the filing's fy/fp labels.
    by_range = defaultdict(list)
    for r in records:
        check(r['cik'] == cik, 'SEC 文件内公司与 CIK 不匹配')
        seen = stamp(r['available_at'])
        start, end = date.fromisoformat(r['start']), date.fromisoformat(r['end'])
        filed = date.fromisoformat(r['filed'])
        check(seen <= cut and start <= end <= filed <= cut.astimezone(eastern).date(),
              '财务记录的可见时间、披露日或期间不符')
        if r.get('accepted_at'):
            check(stamp(r['accepted_at']) <= cut, '披露接收时间超出截止时点')
        p = r['period']
        if p not in ('annual','quarter') or r['metric'] not in ('revenue','gross_profit','net_income'):
            continue
        days = (end-start).days+1
        low, high = (80,100) if p == 'quarter' else (350,380)
        check(low <= days <= high, '财务期间与天数不符')
        by_range[(p,start,end)].append(r)
    base = dict(period=None, start=None, end=None, unit=None, revenue=None, gross=None, net=None,
                prior_start=None, prior_end=None, prior_revenue=None, yoy=None, evidence={})
    if not by_range:
        issues.append('没有可核对的单季或年度财务数据')
        return base
    latest = max(by_range, key=lambda k: (k[2], k[0] == 'quarter'))
    p, s, e = latest
    base.update(period=p, start=str(s), end=str(e))
    if sum(k[2] == e and k[0] == p for k in by_range) > 1:
        issues.append('同一最近期末有多个起点')
        return base

    def get(key, metric, label):
        match = [r for r in by_range[key] if r['metric'] == metric]
        if not match:
            issues.append(label + ' 缺失')
            return None
        base['evidence'][label] = [
            {k: r.get(k) for k in ('taxonomy','tag','accn','form','filed','unit','value','source')}
            for r in match]
        variants = {(r['taxonomy'], r['tag'], r['unit'], r['value']) for r in match}
        if len(variants) != 1 or any(
               not r.get('unit_ok') or not re.fullmatch('[A-Z]{3}',r['unit'])
               or r.get('conflict') or not number(r['value']) for r in match):
            issues.append(label + ' 标签、单位或修订有歧义')
            return None
        return match[0]

    rev = get(latest,'revenue','revenue')
    if rev is None:
        return base
    total = rev['value']
    base.update(revenue=total,unit=rev['unit'])
    for metric, field in (('gross_profit','gross'),('net_income','net')):
        r = get(latest,metric,metric)
        if r is not None and r['unit'] == rev['unit'] and r['taxonomy'] == rev['taxonomy'] and total > 0:
            base[field] = round(100 * r['value']/total, 5)
        elif r is not None:
            issues.append(field+' 币种、口径不一致或收入非正')
    previous = [k for k in by_range if k[0] == p and 357 <= (s-k[1]).days <= 373
                and 357 <= (e-k[2]).days <= 373 and abs(((e-s)-(k[2]-k[1])).days) <= 8]
    if len(previous) != 1:
        issues.append('未找到唯一可比的上年同期')
        return base
    prior = previous[0]
    old = get(prior,'revenue','prior_revenue')
    if old is None:
        return base
    if not all(old[k] == rev[k] for k in ('unit','taxonomy','tag')) or old['value'] <= 0:
        issues.append('同比口径不一致或基期收入非正')
        return base
    base.update(prior_start=str(prior[1]), prior_end=str(prior[2]), prior_revenue=old['value'],
                yoy=round(100*(total/old['value']-1), 5))
    return base


def load_market(root, cut, eastern):
    m = read_file(root, 'manifest.json')
    check(m['status'] in ('ok','partial') and stamp(m['available_at']) <= cut, '行情状态异常或晚于截止时点')
    files = [item for item in m['files'] if item.get('path') == 'bars.json']
    check(len(files) == 1, '行情缺少唯一 bars 文件')
    f = files[0]
    check(f.get('status',m['status']) in ('ok','partial')
          and stamp(f.get('available_at',m['available_at'])) <= stamp(m['available_at']), '日线状态或时点异常')
    params = f.get('parameters',{})
    check(m['feed'] in ('iex','sip') and m['adjustment'] in ('raw','split','dividend','spin-off','all')
          and params.get('feed',m['feed']) == m['feed']
          and params.get('adjustment',m['adjustment']) == m['adjustment']
          and params.get('timeframe','1Day') == '1Day'
          and params.get('currency','USD') == 'USD', '行情口径异常')
    first, last = date.fromisoformat(m['start']),date.fromisoformat(m['end'])
    check(first <= last < cut.astimezone(eastern).date(), '行情区间不是截止时间前的完整历史日')
    bars = read_file(root,'bars.json', f)['bars']
    check(isinstance(bars,dict) and bars, '无日线')
    prices = {}
    for ticker, records in bars.items():
        check(ticker in m['symbols'], '清单没有此行情代码')
        points = {}
        for rec in records:
            t = stamp(rec['t'])
            d = t.astimezone(eastern).date()
            close = rec['c']
            check(first <= d <= last and d not in points and number(close) and close > 0, '日线日期或收盘价异常')
            points[d] = close
        prices[ticker] = points
    details = {k:m[k] for k in ('start','end','adjustment','feed','benchmark','available_at','status')}
    details.update(sha256=f['sha256'], currency='USD')
    return details, prices


def relative(code, details, prices, issues):
    base = dict(price=None, price_date=None, return_start=None, return_end=None, days_observed=None,
                return_pct=None, benchmark_return_pct=None, excess_pp=None)
    if not details:
        issues.append('未传入行情')
        return base
    asset = prices.get(code)
    ref = prices.get(details['benchmark'])
    if not asset:
        issues.append('无匹配个股行情')
        return base
    base.update(price_date=str(max(asset)),price=asset[max(asset)])
    if not ref or len(ref) < 2 or set(asset) != set(ref):
        issues.append('基准或个股日线不足、交易日期不一致')
        return base
    first,last = min(ref),max(ref)
    r = 100*(asset[last]/asset[first]-1)
    bench = 100*(ref[last]/ref[first]-1)
    base.update(return_start=str(first), return_end=str(last), days_observed=len(ref),
                return_pct=round(r,5), benchmark_return_pct=round(bench,5), excess_pp=round(r-bench,5))
    return base


def build(sec, market, as_of):
    cut = stamp(as_of)
    eastern = ZoneInfo('America/New_York')
    man = read_file(sec,'manifest.json')
    feeds = man['feeds']
    requested = man.get('requested')
    check(requested, '无已解析的发行人，请采集时指定 --symbols')
    mapping = financial_rows(sec,feeds,'US_tickers',cut)
    companies = defaultdict(dict)
    owners = defaultdict(set)
    for rec in mapping:
        if rec.get('ticker'):
            key = rec['ticker'].upper()
            owners[key].add(rec['cik'])
            companies[rec['cik']][key] = rec
    details, prices = load_market(market,cut,eastern) if market else (None,{})
    rows = []
    for cik, labels in requested.items():
        check(re.fullmatch('[0-9]{10}',cik), '无效 CIK')
        key = 'US_'+cik+'_facts'
        notes = []
        records = financial_rows(sec,feeds,key,cut)
        stats = select(records,cik,cut,eastern,notes)
        candidate = companies[cik]
        tickers = sorted({t.upper() for t in labels if t.upper() in candidate})
        if not tickers and len(candidate) == 1:
            tickers = list(candidate)
        for ticker in tickers or [None]:
            issues = notes.copy()
            rec = candidate.get(ticker,{})
            resolved = ticker is not None and len(owners[ticker]) == 1
            if not resolved:
                issues.append('证券映射缺失或多义，未关联价格')
            quote = relative(ticker if resolved else None,details,prices,issues)
            rows.append(dict(cik=cik, code=ticker, name=rec.get('name'), exchange=rec.get('exchange'),
                             issues=issues, **stats, **quote))
    sources = {k:{f:v.get(f) for f in ('available_at','sha256','path')} for k,v in feeds.items()
               if v.get('status') == 'ok' and stamp(v['available_at']) <= cut}
    return dict(as_of=as_of, market=details, feeds=sources, unresolved=man.get('unresolved',[]),
                missing_sources=[k for k,v in feeds.items() if v.get('status') != 'ok'],
                scope='已请求的 SEC 发行人。利润率和同比为百分数，超额为百分点。未核验证券历史连续性。', rows=rows)


def main():
    p = argparse.ArgumentParser(description='只读 SEC 及可选 Alpaca 快照，输出 JSON 美股公司研究表')
    p.add_argument('--sec',required=True,type=Path)
    p.add_argument('--market',type=Path)
    p.add_argument('--as-of',required=True)
    args = p.parse_args()
    try:
        data = build(args.sec.expanduser(),args.market.expanduser() if args.market else None,args.as_of)
        print(json.dumps(data,ensure_ascii=False,allow_nan=False))
    except (KeyError,TypeError,OverflowError,ValueError,AttributeError,ZoneInfoNotFoundError,OSError) as e:
        p.error(str(e))


if __name__ == '__main__':
    main()
