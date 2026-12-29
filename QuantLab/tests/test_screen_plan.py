"""Read-only catalog and inference guard tests, all inputs are synthetic."""
import csv, json, subprocess, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import plan

class ScreeningCatalog(unittest.TestCase):
    def test_coverage(self):
        features=plan.load('features')
        data=plan.load('screening')
        cards=data['cards']
        self.assertEqual(len(cards),184)
        self.assertEqual([sum(r['mode']==m for r in cards) for m in ['hf','mf']],[78,106])
        self.assertEqual({r['state'] for r in cards},{'未验证'})
        with (ROOT/'screening_map.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(list(csv.DictReader(f)),cards)
        bykey={c['key']:c for c in cards}
        self.assertEqual(len(bykey),len(features))
        for r in features:
            c=bykey[r['key']]
            for key in ['mode','meaning','formula','group','requires','window']:
                self.assertEqual(r[key],c[key])
            for name in c['links'].split():
                self.assertIn(r['key'],bykey[name]['links'].split())
                self.assertEqual(r['mode'],bykey[name]['mode'])
    def test_method_only(self):
        output=subprocess.check_output([sys.executable,'-I','-B','-S',str(ROOT/'plan.py'),'screen','mf_return_1'])
        card=json.loads(output)
        self.assertEqual(len(card['checklist']),6)
        self.assertEqual(set(card['review']['links'].split()) & {'mf_body','mf_gap'},{'mf_gap','mf_body'})
        for step in plan.build('screen')['steps']:
            self.assertEqual({r['id'] for r in plan.build('screen',step['id'])['references']},set(step['refs'].split()))
    def test_demo(self):
        demo={a['key']:a for a in plan.build('screen')['synthetic_case']}
        self.assertLess(demo['x']['drop_gain'],demo['joint']['drop_gain'])
        self.assertAlmostEqual(demo['x']['drop_gain'],demo['copy']['drop_gain'])
        self.assertLess(demo['noise']['perm_gain'],.001)
