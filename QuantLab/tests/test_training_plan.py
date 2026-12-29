"""Structural QA for the read-only guide. No market inputs or training."""
import csv
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
LAB=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LAB))
import plan

def index(rows,k='id'):
    m={x[k]:x for x in rows}
    assert len(m)==len(rows)
    return m

class TrainDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=plan.load('training')
        cls.rows=index(cls.data['recipes'])
        cls.feats=index(plan.load('features'),'key')
        cls.labels=index(plan.load('labels')['cards'])
        cls.models=index(cls.data['models'])
        cls.windows=index(cls.data['windows'])
    def test_same_registry(self):
        self.assertEqual((len(self.feats),len(self.rows),len(self.models)),(184,66,37))
        self.assertEqual(set(self.rows),set(self.labels))
        self.assertEqual(set(self.models),set(index(plan.load('models'))))
        self.assertEqual([plan.training(k)['count'] for k in ['hf','mf']],[28,38])
        for key,item in self.rows.items():
            self.assertEqual(item['mode'],self.labels[key]['mode'])
            self.assertEqual(item['mode'],self.windows[item['split']]['mode'])
            self.assertEqual(item['name'],self.labels[key]['name'])
            self.assertIn(item['first'],self.labels[key]['models'].split())
            self.assertTrue(set(item['challengers'].split())<=set(self.labels[key]['models'].split()))
            self.assertEqual(len(item['model_ids'].split()),len(set(item['model_ids'].split())))
            self.assertTrue(all(item[f] for f in ('score','base','fit','external','guard','split','first','usable')))
    def test_which_features(self):
        used=set()
        for item in self.rows.values():
            a=item['core'].split();b=item['extra'].split()
            self.assertEqual(len(a+b),len(set(a+b)))
            for k in a+b:self.assertEqual(self.feats[k]['mode'],item['mode'])
            if item['id'] in ['LH12','LH13','LH14']:self.assertFalse(a+b)
            else:self.assertTrue(a)
            used.update(a+b)
        self.assertEqual(set(self.feats),used)
        for r in self.data['by_feature']:
            for f in ('core','extra'):
                self.assertEqual(r[f].split(),[key for key,row in self.rows.items() if r['key'] in row[f].split()])
        self.assertNotIn('ctx_eps_surprise',self.rows['LM35']['features'].split())
        self.assertIn('ctx_eps_surprise',self.rows['LM39']['features'].split())
    def test_model_roles(self):
        links=index(self.data['by_model'])
        self.assertEqual(set(links),set(self.models))
        for k,m in links.items():
            self.assertTrue(m['first'] or m['challengers'] or m['aux'])
            for g in ('first','challengers','aux'):
                self.assertEqual(m[g].split(),[r['id'] for r in self.rows.values() if k in r[g].split()])
            if k in ['B01','H12','H13','H14','M06','M14','M16','M17','M18']:
                self.assertFalse(m['first'] or m['challengers'])
        self.assertEqual(self.rows['LH01']['first'],'B02')
        self.assertEqual(self.rows['LH21']['first'],'H09')
        self.assertEqual(self.rows['LM01']['first'],'B03')
        self.assertEqual(self.rows['LM06']['first'],'M03')
    def test_window_boundaries(self):
        self.assertEqual(len(self.windows),8)
        for w in self.windows.values():
            b=w['block']
            self.assertEqual(w['final'],[8*b+1,10*b])
            self.assertEqual(len(w['folds']),4)
            for j,f in enumerate(w['folds']):
                self.assertEqual(f['train'],[1,(4+j)*b])
                self.assertEqual(f['validate'],[f['train'][1]+1,(5+j)*b])
                self.assertLess(f['validate'][1],w['final'][0])
                self.assertEqual(len(f['inner']),3)
                for a in f['inner']:
                    self.assertGreaterEqual(a['train'][1],1)
                    self.assertEqual(a['train'][1]+1,a['validate'][0])
                    self.assertLessEqual(a['validate'][1],f['train'][1])
                self.assertEqual(f['inner'][-1]['validate'][-1],f['train'][1])
        self.assertEqual(self.windows['HA']['folds'][0]['inner'][0],dict(train=[1,25],validate=[26,30]))
    def test_read_only(self):
        self.assertEqual(len(plan.training('guide')['protocol']),6)
        for k in ['LH21','lm39','mf_beta_20','H12','M03','MC','T5','HF04','mf']:
            got=subprocess.check_output([sys.executable,'-I','-B','-S',str(LAB/'plan.py'),'training',k])
            self.assertEqual(json.loads(got),plan.build('training',k))
        with self.assertRaises(KeyError):plan.training('../secret')
    def test_all_sources(self):
        src=index(self.data['sources'])
        keys={k for group in ['models','protocol','recipes'] for r in self.data[group] for k in r['refs'].split()}
        self.assertEqual(keys,set(src))
        self.assertTrue(all(x['url'].startswith('https://') for x in src.values()))
    def test_markdown_and_indices(self):
        doc=(LAB/'TRAINING.md').read_text()
        ids=re.findall(r'<a id="(tr-[a-z0-9]+)"',doc)
        self.assertEqual(len(set(ids)),len(ids))
        self.assertEqual(len(ids),66+37+8+6)
        self.assertTrue(set(re.findall(r'\(#(tr-[a-z0-9]+)\)',doc))<=set(ids))
        for csvfile,n in [('training',66),('feature_training',184),('model_training',37)]:
            with (LAB/(csvfile+'.csv')).open(encoding='utf-8-sig') as f:
                table=list(csv.DictReader(f))
            self.assertEqual(len(table),n)
            for r in table:
                self.assertTrue(all(v is not None and not v.startswith(('=','+','-','@')) for v in r.values()))
                if csvfile=='training':self.assertTrue(all(self.rows[r['id']][k]==v for k,v in r.items()))
    def test_method_page(self):
        payload=(LAB/'methods.html').read_text().split('const D=',1)[1]
        web,_=json.JSONDecoder().raw_decode(payload)
        self.assertEqual(web['training'],self.data['recipes'])
        self.assertEqual(web['tuning'],self.data['models'])
        self.assertEqual(web['features'],list(self.feats.values()))
        self.assertEqual(web['labels'],list(self.labels.values()))
        self.assertEqual(web['protocol'],self.data['protocol'])
        self.assertEqual(web['tfindex'],self.data['by_feature'])
        self.assertEqual(web['tmindex'],self.data['by_model'])
        self.assertTrue(set(index(self.data['sources']))<=set(index(web['sources'])))
if __name__=='__main__':unittest.main()
