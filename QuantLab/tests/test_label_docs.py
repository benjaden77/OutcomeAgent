"""Offline checks on the design registry, without market data or training."""
import csv, json, math, sys, subprocess, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import plan

class TargetDesign(unittest.TestCase):
    def test_catalog_is_complete(self):
        data=plan.load('labels')
        self.assertEqual(len(data['cards']),66)
        self.assertEqual(len(set(r['id'] for r in data['cards'])),66)
        with (ROOT/'labels.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(list(csv.DictReader(f)),data['cards'])
        md=(ROOT/'LABELS.md').read_text()
        web=(ROOT/'methods.html').read_text()
        self.assertEqual({r['id'] for r in data['cards'] if r['status'].startswith('原接口')},{'LH01','LM01'})
        for r in data['cards']:
            self.assertIn('### '+r['id']+' · '+r['name'],md)
            self.assertIn(r['formula'],md)
            self.assertIn(r['name'],web)
            self.assertTrue(all(v.strip() for v in r.values()))
            self.assertTrue(r['id'].startswith('LH' if r['mode']=='hf' else 'LM'))
    def test_links(self):
        d=plan.load('labels')
        catalog={r['id']:r for r in d['sources']}
        self.assertEqual(set(catalog),{x for i in d['cards'] for x in i['refs'].split()})
        for r in d['cards']:
            result=plan.build('label',r['id'])
            self.assertEqual(result['label'],r)
            self.assertEqual([m['id'] for m in result['candidates']],r['models'].split())
            self.assertEqual([ref['id'] for ref in result['references']],r['refs'].split())
            for s in result['references']:
                self.assertTrue(s['url'].startswith('https://'))
            for m in result['candidates']:
                self.assertIn(m['mode'],['双频','高频' if r['mode']=='hf' else '中频'])
    def test_scope_and_query(self):
        self.assertEqual([plan.build('label',k)['count'] for k in ('hf','mf',None)],[28,38,66])
        for r in plan.load('routes'):
            labels=plan.build('label',r['id'])['labels']
            self.assertEqual(labels,plan.build('route',r['id'])['label_candidates'])
            self.assertTrue(labels and all(i['mode']==r['mode'] for i in labels))
        self.assertIn('LM39',[r['id'] for r in plan.build('model','M09')['label_candidates']])
        with self.assertRaises(KeyError):plan.build('label','../anything')
    def test_read_only(self):
        for k in ('hf','mf','HF02','lh01','LM39'):
            result=subprocess.check_output([sys.executable,'-I','-B','-S',str(ROOT/'plan.py'),'label',k])
            self.assertEqual(json.loads(result),plan.build('label',k))
    def test_two_paths(self):
        for p,dd,first in [([100,94,108,104],.06,-1),([100,108,94,104],1-94/108,1)]:
            self.assertAlmostEqual((p[-1]/p[0]-1)-(102/100-1),.02)
            self.assertAlmostEqual(max(1-x/max(p[:i+1]) for i,x in enumerate(p)),dd)
            self.assertAlmostEqual(max(p)/p[0]-1,.08)
            self.assertAlmostEqual(1-min(p)/p[0],.06)
            self.assertEqual(next(1 if x>=105 else -1 for x in p if x>=105 or x<=95),first)
    def test_signs(self):
        for s in (1,-1):
            mid=100.
            price=mid-.01*s
            end=mid-.04*s
            d=-s
            markout=1e4*s*(end-price)/mid
            drift=-1e4*s*(end-mid)/mid
            effective=2e4*d*(price-mid)/mid
            impact=2e4*d*(end-mid)/mid
            realized=2e4*d*(price-end)/mid
            for a,b in [(markout,-3),(drift,4),(realized,effective-impact),(impact,2*drift),(realized,2*markout)]:
                self.assertAlmostEqual(a,b)
    def test_coverage_example(self):
        for terminal,expected in [(True,(1,0,.4)),(False,(1,None,None))]:
            q,Q=40,100
            result=(int(q>0),int(q==Q) if terminal else None,q/Q if terminal else None)
            self.assertEqual(result,expected)
if __name__=='__main__':unittest.main()
