"""Public snapshots: python3 -I -B collect_tw.py --list. Never sends credentials."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import time
from urllib import request


TW = 'https://openapi.twse.com.tw/v1/'
OT = 'https://www.tpex.org.tw/openapi/v1/'
FEEDS = {}
for board, root, folder, suffix in [('L', TW, 'opendata/', 'L'), ('O', OT, 'mopsfin_', 'O')]:
    for code, key, ending in [('03','identity',''), ('05','revenue',''), ('06','income','_ci'),
                              ('07','balance','_ci'), ('14','eps',''), ('04','news','')]:
        FEEDS[board+'_'+key] = root+folder+'t187ap'+code+'_'+suffix+ending
FEEDS.update({
    'L_day': TW+'exchangeReport/STOCK_DAY_ALL', 'O_day': OT+'tpex_mainboard_daily_close_quotes',
    'L_pe': TW+'exchangeReport/BWIBBU_ALL', 'O_pe': OT+'tpex_mainboard_peratio_analysis',
    'L_index': TW+'indicesReport/MFI94U', 'O_index': OT+'tpex_reward_index',
    'T_holders': 'https://opendata.tdcc.com.tw/getOD.ashx?id=1-5',
})
LIMIT = 30 * 1024 * 1024
ID = ('公司代號', 'SecuritiesCompanyCode', 'Code', '證券代號')
PERIOD = ('資料年月','年度','Year')
REQUIRED = {
 'identity': [('產業別','SecuritiesIndustryCode')], 'revenue':[('資料年月',),('營業收入-當月營收',)],
 'income':[PERIOD,('營業收入',),('營業毛利（毛損）','營業毛利(毛損)')],
 'balance':[PERIOD,('資產總計',),('負債總計',)],
 'eps':[PERIOD,('基本每股盈餘(元)','基本每股盈餘（元）','基本每股盈餘')],
 'news':[('發言日期',),('發言時間',),('主旨',)],
 'day':[('Date',),('ClosingPrice','Close')], 'pe':[('Date',),('PEratio','PriceEarningRatio')],
 'index':[('Date',),('TAIEXTotalReturnIndex','TPExTotalReturnIndex')],
 'holders':[('資料日期',),('持股分級',),('人數',)]
}


class RefuseRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("请求发生跳转，请核对官网目录")


def read_payload(feed, payload):
    text = payload.decode('utf-8-sig').strip()
    if not text or text.startswith('<'):
        raise ValueError('空文件或网页，未当作数据保存')
    kind = feed.split('_')[1]
    data = list(csv.DictReader(io.StringIO(text))) if kind == 'holders' else json.loads(text)
    if not isinstance(data, list) or not data:
        raise ValueError('无记录，可能是空快照，不能据此断言没有事件')
    groups = REQUIRED[kind] + ([] if kind == 'index' else [ID])
    rows = []
    for row in data:
        if not isinstance(row, dict) or None in row:
            raise ValueError('存在非表格记录')
        row = {k.strip():v for k,v in row.items()}
        for fields in groups:
            if not any(field in row for field in fields):
                raise ValueError('缺列 '+ '/'.join(fields))
        if kind == 'identity':
            # Keep issuer and industry fields only, not the contact directory.
            allowed = ID + ('出表日期','Date','公司名稱','CompanyName','產業別','SecuritiesIndustryCode',
                            '上市日期','上櫃日期','DateOfListing')
            row = {k:v for k,v in row.items() if k in allowed}
        rows.append(row)
    return rows


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def download(feed):
    req = request.Request(FEEDS[feed], headers={'User-Agent':'QuantRolesResearch/1.0',
                                               'Accept':'text/csv' if feed=='T_holders' else 'application/json'})
    with request.build_opener(RefuseRedirect()).open(req,timeout=32) as res:
        if res.status != 200:
            raise ValueError('HTTP '+str(res.status))
        raw = res.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError('超过单文件大小限制')
    rows = read_payload(feed,raw)
    return rows, hashlib.sha256(raw).hexdigest()


def collect(folder, feeds, downloader=download, interval=1.2):
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True,exist_ok=False,mode=0o700)
    manifest = {'schema':1,'started_at':now(),'feeds':{},'use':'snapshot, not historical availability'}
    errors = 0
    for i, feed in enumerate(feeds):
        if i and interval:
            time.sleep(interval)
        entry = manifest['feeds'][feed] = {'url': FEEDS[feed], 'requested_at':now()}
        try:
            rows, digest = downloader(feed)
            raw = (json.dumps(rows,ensure_ascii=False,allow_nan=False)+'\n').encode()
            with (folder/(feed+'.json')).open('xb') as fp:
                fp.write(raw)
            entry.update(status='ok',available_at=now(),rows=len(rows),source_sha256=digest,
                         sha256=hashlib.sha256(raw).hexdigest(), fields=sorted(rows[0]))
            print(feed, len(rows), 'records', flush=True)
        except (OSError,ValueError,csv.Error) as error:
            errors += 1
            entry.update(status='unverified',reason=str(error)[:180])
            print(feed, entry['reason'],file=sys.stderr,flush=True)
        temp = folder/'manifest.part'
        temp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        temp.replace(folder/'manifest.json')
    return 1 if errors else 0


def main():
    p = argparse.ArgumentParser(description='台股公开快照。指定 --out 新目录和 --feeds 才联网。')
    p.add_argument('--list',action='store_true')
    p.add_argument('--out',type=Path)
    p.add_argument('--feeds',nargs='+',choices=list(FEEDS)+['all'])
    args = p.parse_args()
    if args.list:
        for k,v in FEEDS.items():
            print(k,v)
        return 0
    if not args.out or not args.feeds:
        p.error('请提供 --out 新目录 和 --feeds 名称，或使用 --list')
    if args.out.expanduser().exists() or args.out.expanduser().is_symlink():
        p.error('目录已存在，不会覆盖历史快照')
    return collect(args.out, list(FEEDS) if 'all' in args.feeds else list(dict.fromkeys(args.feeds)))


if __name__=='__main__':
    sys.exit(main())
