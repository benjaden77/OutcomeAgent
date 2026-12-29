import json
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import plan, run

class Methods(unittest.TestCase):
    def test_catalog_matches_source(self):
        tab=run.catalog()
        tab['group']=tab.group.str.replace('高频 · ','',regex=False)
        self.assertEqual(tab.to_dict('records'),plan.load('features'))
        self.assertEqual(plan.load('core'),run.CORE)
        self.assertEqual(len(tab.key.unique()),184)
        for key in tab.key:
            f=plan.build('feature',key)
            self.assertTrue(f['glossary'])
            self.assertTrue(all(f['feature'].values()))
    def test_card_links(self):
        self.assertEqual(plan.build('list')['models'],37)
        for m in plan.load('models'):
            self.assertTrue(plan.build('model',m['id'])['references'])
            self.assertIn(m['code'],['spec']+list(run.learn.MODELS))
    def test_routes_and_limits(self):
        for r in plan.load('routes'):
            p=plan.build('route',r['id'])
            for f in p['columns']:
                self.assertEqual(f['mode'],r['mode'])
            if r['label_code']=='spec':
                self.assertEqual(p['baselines_available_for_this_label'],[])
        with self.assertRaises(KeyError):plan.build('route','invalid')
    def test_only_bundled_json(self):
        import subprocess
        for args in [['route','MF04'],['model','H03'],['feature','hf_ofi_l1']]:
            out=subprocess.check_output([sys.executable,'-I','-S','-B',str(plan.BASE/'plan.py'),*args])
            self.assertEqual(json.loads(out),plan.build(*args))
