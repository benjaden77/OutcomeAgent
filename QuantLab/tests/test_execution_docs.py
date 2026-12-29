"""Read-only registry QA and arithmetic identities, without market data or simulated orders."""
import csv,json,re,subprocess,sys,unittest
from fractions import Fraction as F
from pathlib import Path
Q=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Q))
import plan

class ExecutionDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=plan.load('execution')
        cls.cards={r['id']:r for r in cls.d['cards']}
        cls.every=[r for k in ['cards','common','examples','markets'] for r in cls.d[k]]
        cls.rows={r['id']:r for r in cls.every}
        cls.web=json.JSONDecoder().raw_decode((Q/'methods.html').read_text().split('const D=',1)[1])[0]
    def test_registry(self):
        self.assertEqual(len(self.rows),len(self.every))
        self.assertEqual([len(self.d[k]) for k in ['cards','common','examples','markets']],[35,8,8,12])
        self.assertEqual([plan.execution(x)['count'] for x in ('hf','mf','TW','US')],[18,17,5,7])
        self.assertEqual(set(self.d['by_decision']),{r['id'] for r in plan.load('decision')['cards']})
        self.assertEqual(len(self.d['by_label']),46)
        keys=[k for d in self.d['paths'] for r in d['parts'] for k in r[1].split()]
        self.assertCountEqual(keys,self.cards.keys())
    def test_links(self):
        prior={r['id']:r for r in plan.load('decision')['cards']}
        labels={r['id'] for r in plan.load('labels')['cards']}
        self.assertTrue(self.d['by_label'].keys()<=labels)
        for r in self.cards.values():
            self.assertTrue(all(prior[i]['mode']==r['mode'] for i in r['decisions'].split()))
            for key in ['common','cases','venues','bridge']:
                self.assertTrue(r[key] and set(r[key].split())<=self.rows.keys())
            self.assertTrue(all(self.cards[k]['mode']!=r['mode'] for k in r['bridge'].split()))
            self.assertTrue(all(r[k].strip() for k in ('name','question','formula','inputs','logic','guard','output','check')))
        for r in plan.load('decision')['markets']:
            self.assertTrue(plan.execution(r['id'])['count']>0)
    def test_reverse(self):
        for name,col in [('by_decision','decisions'),('by_label','labels')]:
            for key,ids in self.d[name].items():
                expected=[r for r in self.cards.values() if key in r[col].split()]
                self.assertEqual(plan.execution(key)['cards'],expected)
                self.assertEqual(ids.split(),[r['id'] for r in expected])
        for r in plan.load('labels')['cards']:
            if r['id'] not in self.d['by_label']:
                self.assertEqual(plan.execution(r['id'])['count'],0)
    def test_sources(self):
        refs={r['id']:r for r in self.d['sources']}
        web={r['id']:r for r in self.web['sources']}
        self.assertEqual(len(refs),len(self.d['sources']))
        self.assertEqual(set(refs),{k for r in self.every for k in r['refs'].split()})
        for k,r in refs.items():
            self.assertEqual(r['url'].rstrip('/'),web[k]['url'].rstrip('/'))
            self.assertTrue(r['url'].startswith('https://') and r['evidence'])
    def test_copies(self):
        for src,dest in [('cards','execution'),('examples','ecases'),('common','ecommon'),('markets','evenue'),('paths','ex_paths')]:
            self.assertEqual(self.d[src],self.web[dest])
        md=(Q/'EXECUTION.md').read_text()
        for r in self.every:
            self.assertIn('### '+r['id']+'　'+r['name'],md)
            self.assertIn(r.get('formula',r.get('rule')),md)
        for href in re.findall(r'\]\(#([a-z0-9]+)\)',md):
            self.assertIn('<a id="'+href+'"></a>',md)
        with (Q/'execution.csv').open(encoding='utf-8-sig',newline='') as fp:
            rows=list(csv.DictReader(fp))
        self.assertEqual(len(rows),35)
        for row in rows:
            self.assertTrue(all(self.cards[row['id']].get(k,'')==v for k,v in row.items()))
    def test_cli(self):
        for k in ['EH08','EM12','EC07','EX01','EV07','DH05','DM16','G01','LH21','LM24','TW','US','hf','mf']:
            res=subprocess.check_output([sys.executable,'-I','-B','-S',str(Q/'plan.py'),'execution',k])
            self.assertEqual(json.loads(res),plan.execution(k))
        with self.assertRaises(KeyError):plan.execution('../other')
    def test_queue_example(self):
        r=self.rows['EX01']
        self.assertEqual(len(r['timeline']),len(r['steps']))
        for a,b,c,d in r['timeline']:
            self.assertEqual(b+c+d,50)
            self.assertGreaterEqual(min(a,b,c,d),0)
        self.assertEqual(r['timeline'][-1],[0,0,35,15])
        self.assertEqual(60+45+10-(100-20),35)
        self.assertEqual([max(0,90-x) for x in (100,60)],[0,30])
    def test_price_and_quantity(self):
        self.assertEqual(30*10000+50*10002,800100)
        self.assertEqual(800100+20*10005,1000200)
        self.assertEqual(F(3900,6000),F(65,100))
        self.assertEqual(F(3900,10000),F(39,100))
        self.assertEqual(F(3900,12000),F(325,1000))
        self.assertEqual(100+300+500,900)
        self.assertEqual(100+300+300,700)
    def test_cost_examples(self):
        self.assertEqual(8+8+4+20+3,43)
        self.assertEqual(40*(10100-10020)+40*(10100-10030)-300,5700)
        self.assertEqual(40*(9900-10020)+40*(9900-10030)-300,-10300)
        self.assertEqual(100*(92-100),-800)
        self.assertEqual(20000*F(7,10000)+2*2,18)
        self.assertEqual(20000*F(7,10000)+2,16)
if __name__=='__main__':unittest.main()
