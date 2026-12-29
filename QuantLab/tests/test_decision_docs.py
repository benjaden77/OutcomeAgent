"""Offline documentation checks and closed-form examples only."""
from pathlib import Path
from fractions import Fraction as F
import csv,json,sys,unittest,subprocess,re
Q=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Q))
import plan

class DecisionDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=plan.load('decision')
        cls.cards={r['id']:r for r in cls.d['cards']}
        cls.allrows=[r for k in ['cards','common','examples','markets'] for r in cls.d[k]]
        cls.rows={r['id']:r for r in cls.allrows}
        cls.web=json.JSONDecoder().raw_decode((Q/'methods.html').read_text().split('const D=',1)[1])[0]
    def test_shape(self):
        self.assertEqual(len(self.rows),len(self.allrows))
        self.assertEqual([len(self.d[k]) for k in ['cards','common','examples','markets']],[29,7,6,9])
        self.assertEqual([plan.decision(k)['count'] for k in (None,'hf','mf')],[29,13,16])
        self.assertEqual(set(self.d['by_label']),{r['id'] for r in plan.load('labels')['cards']})
        self.assertEqual(set(self.d['by_model']),{r['id'] for r in plan.load('models')})
        self.assertEqual([len(self.d[k]) for k in ('by_label','by_model')],[66,37])
    def test_chain(self):
        t={r['id']:r for r in plan.load('training')['recipes']}
        for row in self.cards.values():
            keys=row['labels'].split()
            self.assertTrue(all(t[i]['mode']==row['mode'] for i in keys))
            self.assertTrue(set(row['models'].split())<={q for i in keys for q in t[i]['model_ids'].split()})
            for k in ['cases','related','bridge']:
                self.assertTrue(set(row.get(k,'').split())<=self.rows.keys())
            for key in ['name','formula','inputs','logic','guard','output','check','model_links']:
                self.assertTrue(row[key].strip())
    def test_reverse(self):
        for name,col in [('by_label','labels'),('by_model','models')]:
            for i,ids in self.d[name].items():
                self.assertTrue(ids)
                expected=[r for r in self.cards.values() if i in r[col].split()]
                self.assertEqual(plan.decision(i)['cards'],expected)
                self.assertEqual(ids.split(),[r['id'] for r in expected])
    def test_sources(self):
        src={r['id']:r for r in self.d['sources']}
        page={r['id']:r for r in self.web['sources']}
        self.assertEqual(len(src),len(self.d['sources']))
        for i,r in src.items():
            self.assertEqual(r['url'].rstrip('/'),page[i]['url'].rstrip('/'))
            self.assertTrue(r['url'].startswith('https://') and r['evidence'])
        for r in self.allrows:
            self.assertTrue(r['refs'])
            self.assertTrue(set(r['refs'].split())<=src.keys())
    def test_copies(self):
        for src,dest in [('cards','decision'),('examples','dexamples'),('common','dcommon'),('markets','dmarket')]:
            self.assertEqual(self.d[src],self.web[dest])
        md=(Q/'DECISION.md').read_text()
        for r in self.allrows:
            self.assertIn('### '+r['id']+'　'+r['name'],md)
            self.assertIn(r.get('formula',r.get('rule')),md)
        for href in re.findall(r'\]\(#([a-z0-9]+)\)',md):
            self.assertIn('<a id="'+href+'"></a>',md)
        with (Q/'decision.csv').open(encoding='utf-8-sig',newline='') as fp:
            rows=list(csv.DictReader(fp))
        self.assertEqual(len(rows),29)
        for row in rows:
            self.assertTrue(all(self.cards[row['id']].get(k,'')==v for k,v in row.items()))
    def test_cli(self):
        for key in ['DH06','DM13','G03','K05','X05','LH21','LM01','H09','M03','hf','mf']:
            ans=subprocess.check_output([sys.executable,'-I','-B','-S',str(Q/'plan.py'),'decision',key])
            self.assertEqual(json.loads(ans),plan.decision(key))
        with self.assertRaises(KeyError):plan.decision('../other')
    def test_payoffs(self):
        self.assertEqual(F(41,10)/6,F(41,60))
        self.assertEqual(F(6,10)*2-F(4,10)*4-F(1,10),F(-1,2))
        fill=F(3,10)*F(2,5)+F(1,5)
        gross=F(3,10)*F(2,5)*5-F(1,5)*2
        self.assertEqual((fill,gross-fill,gross/fill),(F(32,100),F(-12,100),F(625,1000)))
        self.assertEqual(F(4,10)*1+F(2,10)*F(1,2)*3-F(2,10),F(1,2))
        self.assertEqual(F(4,10)*30+F(4,10)*F(1,2)*20-12,4)
    def test_inventory_and_cost(self):
        for d,q in [(1,830),(3,620)]:
            self.assertEqual(10*(min(5000//(5+d),1000,1200)//10),q)
            self.assertEqual(q-300-100,q-340-60)
        for price in [98,100,103]:
            self.assertEqual(100*(price-100)-(40+60*(price-100)+2),40*(price-101)-2)
        self.assertEqual((112*F(94,100)-100)*75,396)
if __name__=='__main__':unittest.main()
