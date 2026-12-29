import unittest
from pathlib import Path
import tempfile
import contextlib
import io
import json
import importlib.util
import hashlib

BASE=Path(__file__).resolve().parents[1]

def load(name):
    spec=importlib.util.spec_from_file_location(name, BASE/'tools'/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

tw=load('collect_tw')
panel=load('tw_panel')
triage=load('triage')


class Taiwan(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dest=Path(temp.name)/'snap'
        self.fixtures={
          'L_identity':[{'公司代號':'A'+str(i),'產業別':'01','住址':'no'} for i in range(6)],
          'L_revenue':[{'公司代號':'A'+str(i),'資料年月':'11511','營業收入-當月營收':'300',
                        '營業收入-去年當月營收':'-20' if i==0 else '10',
                        '營業收入-去年同月增減(%)':str(i)} for i in range(6)],
          'O_identity':[{'SecuritiesCompanyCode':'A1','SecuritiesIndustryCode':'01'}],
          'O_day':[{'Date':'1151224','SecuritiesCompanyCode':'B','Close':'42'},
                   {'Date':'1151224','SecuritiesCompanyCode':'A1','Close':'10'}]}
        self.cut='2100-01-01T00:00:00Z'

    def get(self,k):
        src=json.dumps(self.fixtures[k]).encode()
        return tw.read_payload(k,src),hashlib.sha256(src).hexdigest()

    def snapshot(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tw.collect(self.dest, list(self.fixtures),self.get,0),0)

    def test_html_or_wrong_columns(self):
        for bad in (b'',b' <html>bad',b'[]',b'[{"test":1}]'):
            with self.assertRaises(ValueError):
                tw.read_payload('L_revenue',bad)

    def test_reject_wrong_response_shapes(self):
        with self.assertRaises(ValueError):
            tw.read_payload('T_holders',b'Header,Code\nH,test')

    def test_identity_and_redaction(self):
        self.snapshot()
        self.assertNotIn('住址',(self.dest/'L_identity.json').read_text())
        data=panel.build(self.dest,self.cut)
        self.assertEqual(len(data['rows']),7)
        self.assertEqual(data['rows'][-1]['price'],10)
        self.assertIsNone(data['rows'][1]['price'])
        self.assertIsNone(data['rows'][-1]['yoy'])
        self.assertEqual(data['rows'][-1]['price_date'],'2026-12-24')

    def test_ranking(self):
        self.snapshot()
        d=panel.build(self.dest,self.cut)['rows']
        self.assertEqual(d[3]['yoy_pct'],50)
        self.assertEqual(d[3]['month'],'2026-11')
        self.assertNotIn('yoy_pct',d[0])
        self.assertNotIn('yoy_pct',d[-1])
        self.assertEqual(d[1]['yoy_n'],5)

    def test_no_history(self):
        self.snapshot()
        with self.assertRaises(ValueError):
            panel.build(self.dest,'2000-01-01T00:00:00Z')

    def test_duplicate(self):
        self.fixtures['L_identity'].append(self.fixtures['L_identity'][0].copy())
        self.snapshot()
        with self.assertRaises(ValueError):
            panel.build(self.dest,self.cut)

    def test_tamper(self):
        self.snapshot()
        (self.dest/'O_day.json').write_text('[]')
        with self.assertRaises(ValueError):
            panel.build(self.dest,self.cut)

    def test_no_overwrite(self):
        self.snapshot()
        with self.assertRaises(FileExistsError):
            tw.collect(self.dest, [],self.get,0)

    def test_unknown_not_zero(self):
        self.fixtures['L_revenue']=[]
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tw.collect(self.dest, list(self.fixtures), self.get,0),1)
        self.assertIn('L_revenue',panel.build(self.dest,self.cut)['missing_sources'])

    def test_ratios(self):
        self.assertEqual(panel.ratio(-1,5),-20)
        self.assertIsNone(panel.ratio(0,0))
        self.assertIsNone(panel.number({'x':'N/A'},'x'))


class Triage(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((BASE/'examples'/'triage_demo.json').read_text(encoding='utf-8'))
        self.first=self.data['cases'][0]

    def test_all(self):
        self.assertEqual([r['group'] for r in triage.assess(self.data)],
                         ['优先深研','待补证','反方复查','重评','对照池','筛除','未可见'])

    def test_price(self):
        self.first['priced_in']=True
        self.assertEqual(triage.assess(self.data)[0]['group'],'反方复查')

    def test_origins(self):
        self.first['sources']=[]
        self.assertEqual(triage.assess(self.data)[0]['group'],'待补证')

    def test_annual_time(self):
        self.first['annual'][1]['available_at']='2027-06-01T08:00:00+08:00'
        self.assertEqual(triage.assess(self.data)[0]['group'],'待补证')

    def test_decline(self):
        for i,v in enumerate([25,17,10]):
            self.first['annual'][i]['revenue']=v
        self.assertEqual(triage.assess(self.data)[0]['group'],'筛除')

    def test_missing_missingness(self):
        self.first['attention_pct']=None
        self.assertEqual(triage.assess(self.data)[0]['group'],'待补证')

    def test_policy(self):
        self.data['policy']['frozen_at']='2027-08-01T08:00:00+08:00'
        with self.assertRaises(ValueError):
            triage.assess(self.data)

    def test_year_conflict(self):
        self.first['annual'].append(self.first['annual'][0])
        with self.assertRaises(ValueError):
            triage.assess(self.data)


if __name__=='__main__':
    unittest.main()
