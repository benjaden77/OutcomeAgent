"""Exercise collect_sec to us_panel with fabricated data, no external requests."""
import contextlib
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


TOOLS = Path(__file__).resolve().parents[1] / 'tools'
SPEC = importlib.util.spec_from_file_location('quant_sec_sample', TOOLS / 'collect_sec.py')
sec = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sec)


def sample(cik, conflict):
    def row(year, val, amended=False):
        return dict(start='%s-01-01'%year,end='%s-03-31'%year,filed='%s-04-30'%year,
                    accn=cik+'-24-00000'+('2' if amended else '1'),val=val,form='10-Q/A' if amended else '10-Q')
    revenue = [row(2023,100),row(2024,120)]
    if conflict:
        revenue.append(row(2023,110,True))
    return {'cik':cik,'facts':{'us-gaap':{
        'Revenues':{'units':{'USD':revenue}},
        'GrossProfit':{'units':{'USD':[row(2024,60)]}},
        'NetIncomeLoss':{'units':{'USD':[row(2024,-12)]}},
    }}}


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sec = Path(tmp.name)/'sec'
        self.market = Path(tmp.name)/'market'
        self.market.mkdir()
        self.bars = {'AAA':[{'t':'2024-01-02T05:00:00Z','c':100},{'t':'2024-01-03T05:00:00Z','c':105}],
                     'BM':[{'t':'2024-01-02T05:00:00Z','c':100},{'t':'2024-01-03T05:00:00Z','c':102}]}
        self.asof = '2090-01-01T00:00:00Z'

    def make(self, conflict=False):
        def fetch(url):
            if url == sec.TICKERS:
                out={'fields':['cik','name','ticker','exchange'],'data':[[11,'A','AAA','X'],[22,'B','BBB','Y']]}
            else:
                cik = '0000000022' if url.endswith('0022.json') else '0000000011'
                out = sample(cik,conflict)
                if 'submissions' in url:
                    out = {'cik':cik,'filings':{'recent':{'form':['10-Q'],'filingDate':['2024-04-30'],
                                                        'accessionNumber':[cik+'-24-000001']}}}
            return json.dumps(out).encode()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sec.collect(self.sec,['AAA','22'],fetch),0)
        raw = json.dumps({'bars':self.bars}).encode()
        (self.market/'bars.json').write_bytes(raw)
        meta = {'status':'ok','available_at':datetime.now(timezone.utc).isoformat(),
                'feed':'iex','benchmark':'BM','symbols':['AAA','BM'],'adjustment':'all',
                'start':'2024-01-02','end':'2024-01-03','files':[
                  {'path':'bars.json','sha256':hashlib.sha256(raw).hexdigest()}]}
        (self.market/'manifest.json').write_text(json.dumps(meta),encoding='utf8')

    def call(self, market=True, fail=False):
        cmd = [sys.executable,'-I','-B',str(TOOLS/'us_panel.py'),'--sec',str(self.sec),'--as-of',self.asof]
        if market:
            cmd += ['--market',str(self.market)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf8')
        if fail:
            self.assertNotEqual(p.returncode,0)
            self.assertFalse(p.stdout)
            return
        self.assertEqual(p.returncode,0,p.stderr)
        return json.loads(p.stdout)['rows']

    def test_link(self):
        self.make()
        a,b=self.call()
        self.assertEqual((a['period'],a['yoy'],a['gross'],a['net']), ('quarter',20,50,-10))
        self.assertEqual((a['price'],a['return_pct'],a['benchmark_return_pct'],a['excess_pp']), (105,5,2,3))
        self.assertEqual(b['code'],'BBB')
        self.assertIsNone(b['price'])
        self.assertIsNone(self.call(False)[0]['excess_pp'])

    def test_conflicting_revisions(self):
        self.make(True)
        row=self.call()[0]
        self.assertIsNone(row['yoy'])
        self.assertEqual(row['gross'],50)
        self.assertTrue(row['issues'])

    def test_missing_day(self):
        self.bars['BM'].pop()
        self.make()
        row=self.call()[0]
        self.assertIsNone(row['excess_pp'])
        self.assertEqual(row['price_date'],'2024-01-03')

    def test_cutoff(self):
        self.make()
        self.asof='2020-01-01T00:00:00Z'
        self.call(fail=True)
        self.asof='2090-01-01T00:00:00'
        self.call(fail=True)

    def test_tampered_files(self):
        self.make()
        (self.market/'bars.json').write_bytes(b'{}')
        self.call(fail=True)
        (self.sec/'US_0000000011_facts.json').write_bytes(b'[]')
        self.call(market=False,fail=True)


if __name__ == '__main__':
    unittest.main()
