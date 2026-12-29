"""Read-only checks of method registries, links and illustrative arithmetic."""
import csv
import json
import subprocess
import sys
import unittest
from fractions import Fraction as F
from math import sqrt
from pathlib import Path

Q = Path(__file__).resolve().parents[1]
if not (Q / 'portfolio.json').is_file():
    Q = Q.parent / 'lab'
sys.path.insert(0, str(Q))
import plan


class PortfolioDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = plan.load('portfolio')
        cls.cards = {r['id']: r for r in cls.d['cards']}
        cls.all_rows = [r for k in ('cards', 'common', 'stress', 'examples') for r in cls.d[k]]
        cls.rows = {r['id']: r for r in cls.all_rows}
        cls.refs = {s['id']: s for s in cls.d['sources']}
        payload = (Q / 'methods.html').read_text('utf-8').split('const D=', 1)[1]
        cls.web = json.JSONDecoder().raw_decode(payload)[0]

    def test_registry(self):
        self.assertEqual(len(self.rows), len(self.all_rows))
        for name,prefix,n in [('cards','PH',18), ('cards','PM',20), ('common','PC',8),
                              ('stress','PS',12), ('examples','PX',8)]:
            self.assertEqual([r['id'] for r in self.d[name] if r['id'].startswith(prefix)],
                             [f'{prefix}{j:02d}' for j in range(1,n+1)])
        self.assertEqual(len(self.rows),66)
        for r in self.all_rows:
            self.assertTrue(all(r[k].strip() for k in ['id','name','group','inputs','formula','guard','refs']))
            if r['id'].startswith('PS'):
                self.assertTrue(r['resume'] and r['check'] and r['logic'])
            if r['id'].startswith('PX'):
                self.assertTrue(r['steps'] and all(s['title'] and s['note'] and s['value'] for s in r['steps']))

    def test_paths_and_filters(self):
        self.assertEqual(plan.portfolio()['count'],38)
        for mode,path,n in zip(('hf','mf'),self.d['paths'],(18,20)):
            expected = [r['id'] for r in self.cards.values() if r['mode']==mode]
            self.assertCountEqual([i for _,ks in path['parts'] for i in ks.split()],expected)
            got = plan.portfolio(mode)
            self.assertEqual(got['count'],n)
            self.assertEqual(got['paths'],[path])
            for key in ['cards','common','stress','examples']:
                self.assertEqual([r['id'] for r in got[key]],
                    [r['id'] for r in self.d[key] if r.get('mode','双频') in (mode,'双频')])

    def test_card_links(self):
        for r in self.cards.values():
            for field in ('logic','output','check','question','decision_names','execution_names'):
                self.assertTrue(r[field].strip())
            for field,section in [('common','common'),('cases','examples'),('stress','stress'),('bridge','cards')]:
                ids = r[field].split()
                self.assertTrue(ids and set(ids)<={x['id'] for x in self.d[section]})
                self.assertEqual(len(ids),len(set(ids)))
            self.assertTrue(all(self.cards[k]['mode']!=r['mode'] for k in r['bridge'].split()))

    def test_reverse(self):
        for index,field,kind,scope,section in [('by_decision','decisions','decision','cards','cards'),
                                                ('by_execution','execution','execution','cards','cards'),
                                                ('by_venue','venues','execution','markets','stress')]:
            upstream = {r['id']:r for r in plan.load(kind)[scope]}
            self.assertEqual(set(self.d[index]),set(upstream))
            self.assertEqual({i for r in self.d[section] for i in r[field].split()},set(upstream))
            for i,ids in self.d[index].items():
                wanted = [r for r in self.d[section] if i in r[field].split()]
                self.assertEqual(ids.split(),[r['id'] for r in wanted])
                self.assertTrue(wanted)
                if section=='cards':
                    self.assertTrue(all(r['mode']==upstream[i]['mode'] for r in wanted))
                out = plan.portfolio(i.lower())
                self.assertEqual(out['cards'],wanted)
                self.assertEqual(out['count'],len(wanted))
                self.assertEqual({x['id'] for x in out['sources']},{k for r in wanted for k in r['refs'].split()})

    def test_sources_and_ids(self):
        linked = {r['id']:r for r in self.web['sources']}
        self.assertEqual(len(self.refs),len(self.d['sources']))
        self.assertEqual(set(self.refs),{k for r in self.all_rows for k in r['refs'].split()})
        for k,r in self.refs.items():
            self.assertEqual(r['url'].rstrip('/'),linked[k]['url'].rstrip('/'))
            self.assertTrue(r['url'].startswith('https://') and r['name'] and r['evidence'])
        for k,r in self.rows.items():
            result = plan.portfolio(k)
            self.assertEqual(result['card'],r)
            self.assertEqual(result['sources'],[self.refs[i] for i in r['refs'].split()])

    def test_web_and_csv(self):
        for k,key in [('cards','portfolio'),('common','pcommon'),('examples','pcases'),
                      ('stress','pstress'),('paths','p_paths')]:
            self.assertEqual(self.d[k],self.web[key])
        with (Q/'portfolio.csv').open(encoding='utf-8-sig',newline='') as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual([r['id'] for r in rows],list(self.cards))
        for row in rows:
            for field,val in row.items():
                self.assertEqual(val,self.cards[row['id']][field])
                self.assertFalse(val.lstrip().startswith(('=','+','-','@')))

    def test_cli(self):
        cmd = [sys.executable,'-I','-B','-S',str(Q/'plan.py'),'portfolio']
        for key in ('hf','mf','PH01','PM20','PC02','PX05','PS12','DH05','DM16','EH08','EM11','EV01'):
            self.assertEqual(json.loads(subprocess.check_output(cmd+[key])),plan.portfolio(key))
        for bad in ('../private','PH99','PX00'):
            with self.assertRaises(KeyError):
                plan.portfolio(bad)
            self.assertEqual(subprocess.run(cmd+[bad],capture_output=True).returncode,2)

    def test_px01_shared_budget(self):
        gross = 600000*F(3,10)+400000*F(1,4)
        self.assertEqual(gross-200000,80000)
        ratios = [round(float(q*F(20,28)),2) for q in (18,10)]
        self.assertEqual(ratios,[12.86,7.14])
        self.assertIn('280,000',self.rows['PX01']['formula'])

    def test_px02_risk_parity(self):
        for w,share in [(F(1,2),F(1,5)),(F(2,3),F(1,2)),(F(3,5),F(36,100))]:
            a,b=(w/10)**2,((1-w)/5)**2
            self.assertEqual(a/(a+b),share)
        self.assertIn('36%',self.rows['PX02']['steps'][2]['value'])

    def test_px03_comovement(self):
        vols=[.20*sqrt((1+r)/2) for r in (-.5,0,.8,1)]
        self.assertEqual([round(100*min(1,.12/v),2) for v in vols],[100,84.85,63.25,60])
        for vol,step in zip(vols,self.rows['PX03']['steps']):
            self.assertIn(f'{vol:.2%}',step['value'])

    def test_px04_growth_cap(self):
        g,l=F(1,10),F(1,10)
        opt=[max(0,min(1,(p*g-(1-p)*l)/(g*l))) for p in map(lambda x:F(x,100),(55,52,50,48))]
        self.assertEqual(opt,[1,F(2,5),0,0])
        self.assertEqual([min(x/2,F(2,100)/l) for x in opt],[F(1,5),F(1,5),0,0])
        self.assertIn('20%',self.rows['PX04']['formula'])

    def test_px05_pending(self):
        room=[500-h-b for h,b in [(300,100),(340,60),(340,0),(340,60)]]
        self.assertEqual(room,[100,100,160,100])
        for size,step in zip(room,self.rows['PX05']['steps']):
            self.assertIn(str(size),step['value'])

    def test_px06_frozen(self):
        full=[sqrt(12**2+2*r*12*8+8**2) for r in (-.8,.8)]
        self.assertEqual([round(x,2) for x in full],[7.38,19.02])
        self.assertEqual(max(0,min(1,.8*12/8)),1)
        self.assertGreater(12,10)
        self.assertIn('7.38%',self.rows['PX06']['steps'][1]['value'])

    def test_px07_release(self):
        dd=[1-F(v,100) for v in (91,94,96,96)]
        self.assertGreaterEqual(dd[0],F(8,100))
        self.assertGreater(dd[1],F(5,100))
        self.assertEqual(sum(d<=F(5,100) for d in dd[2:]),2)
        self.assertIn('归零',self.rows['PX07']['steps'][-1]['value'])

    def test_px08_discrete_tail(self):
        self.assertEqual(F(2*12+3*4,5),F(72,10))
        self.assertEqual(F(2*12+8*4,10),F(56,10))
        self.assertEqual(18-10,8)
        for value,step in zip(('7.2%','5.6%','8 个百分点'),self.rows['PX08']['steps']):
            self.assertIn(value,step['value'])


if __name__=='__main__':
    unittest.main()
