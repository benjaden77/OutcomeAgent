"""Offline by default. SEC EDGAR snapshots. Python 3.9+ standard library."""
import argparse
from datetime import date, datetime, timezone
import email.utils
import hashlib
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from urllib import request, error


TICKERS = 'https://www.sec.gov/files/company_tickers_exchange.json'
SUBMISSIONS = 'https://data.sec.gov/submissions/CIK{cik}.json'
COMPANYFACTS = 'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json'
MAX_BYTES = 96 * 1024 * 1024
TAGS = {
    'us-gaap': {
        'RevenueFromContractWithCustomerExcludingAssessedTax': 'revenue',
        'RevenueFromContractWithCustomerIncludingAssessedTax': 'revenue',
        'Revenues': 'revenue', 'SalesRevenueNet': 'revenue',
        'GrossProfit': 'gross_profit', 'NetIncomeLoss': 'net_income',
        'EarningsPerShareBasic': 'eps_basic', 'EarningsPerShareDiluted': 'eps_diluted',
    },
    'ifrs-full': {
        'Revenue': 'revenue', 'GrossProfit': 'gross_profit', 'ProfitLoss': 'net_income',
        'BasicEarningsLossPerShare': 'eps_basic',
        'DilutedEarningsLossPerShare': 'eps_diluted',
    },
}
ACCESSION = re.compile(r'[0-9]{10}-[0-9]{2}-[0-9]{6}')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cik10(raw):
    raw = str(raw).strip()
    require(re.fullmatch('[0-9]{1,10}', raw) and int(raw), '无效 CIK')
    return raw.zfill(10)


def contact():
    ua = os.environ.get('SEC_USER_AGENT', '').strip()
    # Only the server needs the contact. Never include it in a log, file or error.
    require(len(ua) <= 220 and ua.isascii() and ua.isprintable() and
            re.fullmatch(r'.+\s[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+', ua),
            '请在本机环境设置 SEC_USER_AGENT，含英文名称、空格和真实联系邮箱')
    return ua


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('SEC 请求跳转，已拒绝')


def network(user_agent):
    opener = request.build_opener(NoRedirect())
    cooldown = False

    def fetch(url):
        nonlocal cooldown
        require(not cooldown, 'SEC 限流或拒绝访问，本批已停止请求')
        req = request.Request(url, headers={'User-Agent': user_agent,
                                           'Accept': 'application/json',
                                           'Accept-Encoding': 'identity'})
        for attempt in range(3):
            time.sleep(1.2)
            try:
                with opener.open(req, timeout=40) as response:
                    require(response.status == 200 and response.geturl() == url, '非预期状态或跳转')
                    raw = response.read(MAX_BYTES + 1)
                    require(0 < len(raw) <= MAX_BYTES, '下载为空或超过 96 MiB')
                    return raw
            except error.HTTPError as exc:
                code = exc.code
                retry = (exc.headers or {}).get('Retry-After', '')
                exc.close()
                if code == 429 and attempt < 2:
                    delay = (15, 60)[attempt]
                    if retry:
                        try:
                            pause = int(retry)
                        except ValueError:
                            try:
                                pause = email.utils.parsedate_to_datetime(retry).timestamp() - time.time()
                            except (TypeError, ValueError, OverflowError, OSError):
                                pause = delay
                        delay = max(delay, pause)
                    if delay <= 120:
                        time.sleep(delay)
                        continue
                if code in (429, 403):
                    cooldown = True
                raise ValueError('SEC HTTP ' + str(code)) from None
    return fetch


def ticker_rows(doc):
    fields = doc.get('fields')
    wanted = ('cik', 'name', 'ticker', 'exchange')
    require(isinstance(fields, list) and all(fields.count(k) == 1 for k in wanted)
            and isinstance(doc.get('data'), list) and doc['data'], '证券映射为空或缺列')
    rows = []
    for row in doc['data']:
        require(isinstance(row, list) and len(fields) == len(row), '证券映射行长度异常')
        rec = dict(zip(fields, row))
        rec['cik'] = cik10(rec['cik'])
        for k in wanted[1:]:
            require(rec[k] is None or isinstance(rec[k], str), '证券映射字段类型异常')
        rows.append({key: rec[key] for key in wanted})
    require(any(r['ticker'] for r in rows), '映射没有有效 ticker')
    return rows


def accepted_utc(raw):
    if not isinstance(raw, str):
        return None
    try:
        ts = datetime.fromisoformat(raw.replace('Z', '+00:00'))
        return ts.astimezone(timezone.utc).isoformat() if ts.tzinfo else None
    except ValueError:
        return None


def iso_date(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), '无效日期')
    return date.fromisoformat(value)


def submissions(doc, cik):
    require(cik10(doc.get('cik')) == cik, '披露 CIK 不符')
    filings = doc.get('filings')
    require(isinstance(filings, dict), '披露数据缺失')
    data = filings.get('recent')
    require(isinstance(data, dict) and data.get('accessionNumber'), '近期披露为空')
    n = len(data['accessionNumber'])
    for col in ('accessionNumber', 'form', 'filingDate', 'acceptanceDateTime',
                'reportDate', 'primaryDocument', 'items'):
        if col in ('accessionNumber', 'form', 'filingDate') or col in data:
            require(isinstance(data.get(col), list) and len(data[col]) == n, '披露列缺失或长度不齐')
    rows = []
    for i in range(n):
        row = {key: data[key][i] if key in data else None for key in
               ('form', 'filingDate', 'reportDate', 'acceptanceDateTime', 'primaryDocument', 'items')}
        accn = data['accessionNumber'][i]
        require(isinstance(accn, str) and ACCESSION.fullmatch(accn)
                and isinstance(row['form'], str) and row['form'].strip(), '披露编号或类型无效')
        iso_date(row['filingDate'])
        row.update(cik=cik, accn=accn, accepted_at=accepted_utc(row['acceptanceDateTime']))
        rows.append(row)
    return rows


def duration(days):
    # Conservative screening bins only. Avoid misclassifying a nine-month YTD as Q3.
    for low, high, period in [(80, 100, 'quarter'), (170, 196, 'ytd_6m'),
                               (255, 290, 'ytd_9m'), (350, 380, 'annual')]:
        if low <= days <= high:
            return period
    return 'other'


def companyfacts(doc, cik):
    require(cik10(doc.get('cik')) == cik and isinstance(doc.get('facts'), dict) and doc['facts'],
            '公司事实为空或 CIK 不符')
    require(any(isinstance(t, dict) and any(isinstance(tag, dict) and
                isinstance(tag.get('units'), dict) and any(isinstance(rows, list) and rows
                for rows in tag['units'].values()) for tag in t.values())
                for t in doc['facts'].values()), '无事实记录')
    return doc


def extract(doc, cik, filings, at):
    accepted = {f['accn']: f['accepted_at'] for f in filings}
    rows, seen, variants = [], set(), {}
    for taxonomy, tags in TAGS.items():
        payload = doc['facts'].get(taxonomy, {})
        require(isinstance(payload, dict), '分类结构错误')
        for tag, metric in tags.items():
            if tag not in payload:
                continue
            obj = payload[tag]
            require(isinstance(obj, dict) and isinstance(obj.get('units'), dict), '财务标签缺单位')
            for unit, group in obj['units'].items():
                require(isinstance(group, list), '财务事实不是数组')
                for row in group:
                    require(isinstance(row, dict), '事实行结构错误')
                    start, end, filed = (iso_date(row.get(k)) for k in ('start', 'end', 'filed'))
                    value, accn, form = (row.get(k) for k in ('val', 'accn', 'form'))
                    require(type(value) in (int, float) and math.isfinite(value) and
                            isinstance(accn, str) and ACCESSION.fullmatch(accn) and
                            isinstance(form, str) and form and start <= end, '无效财务记录')
                    # Preserve amendments, comparative periods, multiple concepts and units.
                    key = (taxonomy, tag, unit, start, end, accn, filed, form)
                    if (key, value) in seen:
                        continue
                    seen.add((key, value))
                    variants.setdefault(key, set()).add(value)
                    days = (end - start).days + 1
                    unit_pattern = '[A-Z]{3}/shares' if metric.startswith('eps_') else '[A-Z]{3}'
                    rows.append((key, dict(cik=cik, metric=metric, taxonomy=taxonomy, tag=tag,
                        unit=unit, unit_ok=bool(re.fullmatch(unit_pattern, unit)),
                        value=value, start=str(start), end=str(end), days=days, period=duration(days),
                        filed=str(filed), form=form, amendment=form.endswith('/A'), accn=accn,
                        fiscal_year=row.get('fy'), fiscal_period=row.get('fp'),
                        accepted_at=accepted.get(accn), available_at=at,
                        source='US_'+cik+'_companyfacts.json')))
    require(rows, '未找到支持的财务标签。核对原报表、自定义标签及币种')
    result = []
    for key, row in rows:
        row['conflict'] = len(variants[key]) > 1
        result.append(row)
    return result


def symbol_to_cik(symbol, mapping):
    if re.fullmatch('(?:CIK)?[0-9]{1,10}', symbol):
        return cik10(symbol.removeprefix('CIK'))
    hits = {r['cik'] for r in mapping if (r['ticker'] or '').upper() == symbol}
    require(len(hits) == 1, 'ticker 在当前映射中缺失或不唯一，请改用 CIK')
    return hits.pop()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def collect(folder, symbols, fetch):
    folder = Path(folder).expanduser()
    folder.mkdir(mode=0o700, exist_ok=False, parents=True)
    man = {'schema': 1, 'started_at': now(), 'feeds': {},
           'use': 'Current SEC snapshots only. available_at is not historical publication time.'}

    def save():
        temp = folder/'manifest.part'
        temp.write_text(json.dumps(man, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temp.replace(folder/'manifest.json')

    def record(name, url, parse, deps=None):
        entry = man['feeds'][name] = dict(url=url, requested_at=now(), status='unverified',
                                         available_at=None, sha256=None, path=None)
        if deps:
            entry['inputs'] = deps
        try:
            if url:
                raw = fetch(url)
                entry['source_sha256'] = digest(raw)
                doc = json.loads(raw.decode('utf-8-sig'))
                require(isinstance(doc, dict), '非 JSON 对象')
                obj = parse(doc)
            else:
                obj = parse(None)
            require(obj, '无记录')
            cooked = (json.dumps(obj, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
            path = name + '.json'
            with (folder/path).open('xb') as fp:
                fp.write(cooked)
            entry.update(status='ok', available_at=now(), sha256=digest(cooked), path=path)
            if isinstance(obj, list):
                entry.update(rows=len(obj), fields=sorted(obj[0]))
            else:
                entry['taxonomies'] = sorted(obj['facts'])
            print(name, 'ok', flush=True)
            return obj
        except (OSError, HTTPException, ValueError, TypeError, OverflowError,
                RecursionError, KeyError, IndexError) as exc:
            # Do not reflect server contents, arbitrary exception text or request headers.
            reason = '请求失败或资料结构异常（' + type(exc).__name__ + '）'
            if type(exc) is ValueError and str(exc).startswith(('SEC HTTP ', 'SEC 请求跳转',
                            'SEC 限流', 'ticker 在当前映射', '未找到支持的财务标签')):
                reason = str(exc)[:80]
            entry['reason'] = reason
            print(name, reason, file=sys.stderr, flush=True)
            return None
        finally:
            save()

    mapping = record('US_tickers', TICKERS, ticker_rows)
    ciks = {}
    for symbol in symbols:
        try:
            cik = symbol_to_cik(symbol.upper(), mapping or [])
        except ValueError:
            man.setdefault('unresolved', []).append(symbol)
            print('代码缺失、不唯一或格式错误，请核对 SEC 映射后改用 CIK', file=sys.stderr)
            continue
        ciks.setdefault(cik, []).append(symbol)
    man['requested'] = ciks
    save()
    for cik in ciks:
        base = 'US_' + cik + '_'
        sub = base + 'submissions'
        fact = base + 'companyfacts'
        disclosure = record(sub, SUBMISSIONS.format(cik=cik), lambda doc: submissions(doc, cik))
        source = record(fact, COMPANYFACTS.format(cik=cik), lambda doc: companyfacts(doc, cik))
        if source:
            known = [fact] + ([sub] if disclosure else [])
            at = max(man['feeds'][key]['available_at'] for key in known)
            record(base+'facts', None, lambda _: extract(source, cik, disclosure or [], at), known)
    return int(bool(man.get('unresolved')) or any(rec['status'] != 'ok' for rec in man['feeds'].values()))


def main(argv=None):
    parser = argparse.ArgumentParser(description='SEC 公开快照。默认只列来源，--network 才联网。')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--list', action='store_true', help='打印三项来源，不联网')
    mode.add_argument('--network', action='store_true', help='允许向 SEC 发出只读请求')
    parser.add_argument('--out', type=Path, help='必须使用新目录')
    parser.add_argument('--symbols', nargs='+', default=[], help='ticker 或 CIK，省略则仅采集当前市场映射')
    args = parser.parse_args(argv)
    if not args.network:
        if args.out or args.symbols:
            parser.error('未授权联网。加入 --network 才执行采集')
        print(TICKERS, SUBMISSIONS, COMPANYFACTS, sep='\n')
        return 0
    if args.out is None or args.out.expanduser().exists() or args.out.expanduser().is_symlink():
        parser.error('请用 --out 指定尚不存在的新目录')
    if any(not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9.-]{0,20}', s) for s in args.symbols):
        parser.error('请仅传入 ticker 或 CIK')
    try:
        return collect(args.out, args.symbols, network(contact()))
    except ValueError as exc:
        parser.error(str(exc))
    except OSError:
        parser.error('快照目录不可用，请检查位置或磁盘容量')


if __name__ == '__main__':
    sys.exit(main())
