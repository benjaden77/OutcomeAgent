"""Check only document structure and fixed numerical identities. No data, sampling or strategy."""
import csv
import json
import math
import subprocess
import sys
import unittest
from fractions import Fraction as F
from pathlib import Path
from statistics import NormalDist

Q = Path(__file__).resolve().parents[1]
if not (Q / 'plan.py').is_file():
    Q = Q.parent / 'lab'
sys.path.insert(0, str(Q))
import plan


class RobustDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = plan.load('robust')
        cls.all_rows = [r for k in ('cards', 'common', 'tests', 'gates', 'examples') for r in cls.d[k]]
        cls.rows = {r['id']: r for r in cls.all_rows}
        cls.cards = {r['id']: r for r in cls.d['cards']}
        cls.refs = {s['id']: s for s in cls.d['sources']}
        payload = (Q / 'methods.html').read_text('utf-8').split('const D=', 1)[1]
        cls.web = json.JSONDecoder().raw_decode(payload)[0]

    def test_registry(self):
        self.assertEqual(len(self.all_rows), len(self.rows))
        self.assertEqual(len(self.rows), 78)
        for section, prefix, n in [('cards', 'RH', 18), ('cards', 'RM', 20), ('common', 'RC', 8),
                                  ('tests', 'RK', 16), ('gates', 'RG', 8), ('examples', 'RX', 8)]:
            self.assertEqual([r['id'] for r in self.d[section] if r['id'].startswith(prefix)],
                             [f'{prefix}{j:02d}' for j in range(1, n + 1)])
        for r in self.all_rows:
            for k in 'name group question inputs formula logic output guard check refs'.split():
                self.assertTrue(r[k].strip(), (r['id'], k))

    def test_paths_and_filters(self):
        self.assertEqual(plan.robust()['count'], 38)
        self.assertEqual(len(self.d['paths']), 2)
        for mode, prefix, path, n in zip(('hf', 'mf'), ('RH', 'RM'), self.d['paths'], (18, 20)):
            expected = [k for k in self.cards if k.startswith(prefix)]
            self.assertTrue(path['name'])
            self.assertCountEqual([i for _, ids in path['parts'] for i in ids.split()], expected)
            self.assertTrue(all(self.cards[k]['mode'] == mode for k in expected))
            out = plan.robust(mode)
            self.assertEqual(out['count'], n)
            self.assertEqual([r['id'] for r in out['cards']], expected)

    def test_internal_links(self):
        for field, family in [('common','common'),('tests','tests'),('gates','gates'),('cases','examples'),('bridge','cards')]:
            domain = {r['id'] for r in self.d[family]}
            for k, r in self.cards.items():
                ids = r[field].split()
                self.assertTrue(ids and len(ids) == len(set(ids)), (k, field))
                self.assertLessEqual(set(ids),domain)
                if field == 'bridge':
                    self.assertTrue(all(self.cards[i]['mode'] != r['mode'] for i in ids))

    def test_reverse_links(self):
        for field, registry, section, n in [('backtest','backtest','cards',38),('portfolio','portfolio','cards',38),
                                          ('execution','execution','cards',35),('schedule','training','windows',8),
                                          ('protocol','training','protocol',6),('metric','backtest','metrics',16)]:
            upstream = {r['id']: r for r in plan.load(registry)[section]}
            reverse = self.d['by_' + field]
            self.assertEqual(len(upstream), n)
            self.assertEqual(set(reverse), set(upstream))
            for k,r in self.cards.items():
                keys = r[field].split()
                self.assertTrue(keys and len(keys) == len(set(keys)), (k, field))
                self.assertLessEqual(set(keys),set(upstream))
                if field in ('backtest','portfolio','execution','schedule'):
                    self.assertTrue(all(upstream[i]['mode'] == r['mode'] for i in keys), (k, field))
            for key, ids in reverse.items():
                expected = [r for r in self.cards.values() if key in r[field].split()]
                self.assertTrue(expected, key)
                self.assertCountEqual(ids.split(), [r['id'] for r in expected])
                self.assertEqual(plan.robust(key)['cards'], [self.cards[k] for k in ids.split()])

    def test_sources_and_lookup(self):
        shared = {r['id']: r for r in self.web['sources']}
        self.assertEqual(len(self.refs), len(self.d['sources']))
        self.assertEqual(set(self.refs), {k for r in self.all_rows for k in r['refs'].split()})
        for k, r in self.refs.items():
            self.assertTrue(r['url'].startswith('https://') and r['name'] and r['evidence'])
            self.assertEqual(r['url'].rstrip('/'), shared[k]['url'].rstrip('/'))
        for k, r in self.rows.items():
            out = plan.robust(k)
            self.assertEqual(out['card'], r)
            self.assertCountEqual([s['id'] for s in out['sources']], r['refs'].split())

    def test_web(self):
        for key, web in [('cards', 'robust'), ('common', 'rcommon'), ('tests', 'rtests'),
                         ('gates', 'rgates'), ('examples', 'rcases'), ('paths', 'r_paths')]:
            self.assertEqual(self.d[key], self.web[web])

    def test_csv(self):
        path = Q / 'robust.csv'
        self.assertTrue(path.read_bytes().startswith(bytes.fromhex('efbbbf')))
        with path.open(encoding='utf-8-sig', newline='') as fp:
            records = list(csv.DictReader(fp))
        self.assertEqual([r['id'] for r in records], list(self.cards))
        for r in records:
            for k, v in r.items():
                self.assertEqual(v, self.cards[r['id']][k])
                self.assertFalse(v.lstrip().startswith(('=', '+', '-', '@')))

    def test_cli(self):
        cmd = [sys.executable, '-I', '-B', '-S', str(Q / 'plan.py'), 'robust']
        self.assertEqual(json.loads(subprocess.check_output(cmd)), plan.robust())
        for k in ('hf', 'mf', 'RH01', 'RM20', 'RC05', 'RK16', 'RG06', 'RX01', 'BH01', 'BM20',
                  'EH18', 'EM17', 'PH04', 'PM20', 'HA', 'MD', 'T6', 'BK16'):
            self.assertEqual(json.loads(subprocess.check_output(cmd + [k])), plan.robust(k))
        for bad in ('../private', 'RH99', 'RX00', 'RG09', 'BK99', 'T9'):
            with self.assertRaises(KeyError):
                plan.robust(bad)
            self.assertEqual(subprocess.run(cmd + [bad], capture_output=True).returncode, 2)

    def test_hac_and_power(self):
        omega = 100+2*(1-.5)*44
        self.assertEqual(omega,144)
        self.assertIn(f'{math.sqrt(omega/100):.1f}',self.rows['RK01']['check'])
        self.assertIn(f'{2/math.sqrt(omega/100):.2f}',self.rows['RK01']['check'])
        n = math.ceil(((1.645+.842)*10/2)**2)
        self.assertIn(str(n),self.rows['RK02']['check'])

    def test_block_boundaries(self):
        self.assertEqual([(11-1+i)%12+1 for i in range(4)],[11,12,1,2])
        self.assertEqual((math.ceil(12/4),12-4+1),(3,9))
        rho = F(1,5)
        self.assertIn(f'{float((1-rho)**3):.3f}',self.rows['RK04']['check'])
        self.assertEqual(1+100*rho,21)

    def test_studentized_bounds(self):
        lo,hi=2-F('2.4'),2-F('-1.8')
        self.assertEqual((lo,hi),(F('-.4'),F('3.8')))
        self.assertIn('3.8',self.rows['RK05']['check'])

    def test_resolution_vs_probability(self):
        n = 999
        self.assertEqual(F(1,n+1),F('0.001'))
        self.assertIn(f'{1-.05**(1/n):.5f}',self.rows['RK07']['check'])
        self.assertEqual(math.ceil(1/F('.0005'))-1,1999)
        self.assertIn(f'{1-.05**(1/40):.2%}',self.rows['RH05']['check'])

    def test_holm_and_fdr(self):
        p = [F('.01'),F('.03'),F('.04')]
        adjusted = [max((3-j)*p[j] for j in range(i+1)) for i in range(3)]
        self.assertEqual(adjusted,[F('.03'),F('.06'),F('.06')])
        self.assertIn('0.06',self.rows['RK08']['check'])
        q=F('.05')
        a=[F('.01'),F('.03'),F('.08')]
        harmonic=sum(F(1,k) for k in range(1,4))
        for corr,expected in [(1,2),(harmonic,0)]:
            passed=[i for i,pval in enumerate(a,1) if pval<=i*q/(corr*3)]
            self.assertEqual(max(passed,default=0),expected)
        self.assertIn(f'{float(q/(3*harmonic)):.5f}',self.rows['RK09']['check'])

    def test_sharpe_screen(self):
        cdf=NormalDist()
        s=.25
        D=1+(3-1)/4*s*s
        self.assertIn(str(D),self.rows['RK12']['check'])
        n=math.ceil(1+D*(cdf.inv_cdf(.95)/s)**2)
        self.assertIn(str(n),self.rows['RK12']['check'])
        gamma=.5772156649015329
        a=(1-gamma)*cdf.inv_cdf(1-1/100)+gamma*cdf.inv_cdf(1-1/(math.e*100))
        self.assertIn(f'{a:.2f}',self.rows['RK13']['check'])
        self.assertIn(f'{.1*a:.3f}',self.rows['RK13']['check'])

    def test_rank_ties(self):
        n=math.comb(4,2)
        rho=[F(r,6) for r in (1,2,3,4,5,5)]
        self.assertEqual(n,len(rho))
        self.assertEqual(sum(x<F(1,2) for x in rho),2)
        self.assertEqual(sum(x<=F(1,2) for x in rho),3)
        self.assertIn('2/6',self.rows['RK14']['check'])
        self.assertIn('3/6',self.rows['RK14']['check'])


    def test_rx01_purge_and_splits(self):
        train_stops = (40,50,60,70)
        outer = [day for end in train_stops for day in range(end+1,end+11)]
        self.assertEqual(outer, list(range(41,81)))
        self.assertEqual(max(t for t in range(1,41) if t+2<41-1),37)
        self.assertEqual(max(t for t in range(41,51) if t+2<51),48)
        self.assertIn('81–100',self.rows['RX01']['formula'])

    def test_rx02_false_positive_probability(self):
        for m in (20,100):
            self.assertIn(f'{1-.95**m:.2%}', self.rows['RX02']['formula'])
        self.assertEqual(F('.05')/20,F('.0025'))
        self.assertEqual(F('.01')*20,F('.20'))

    def test_rx03_platform(self):
        for a,hit,med,curv in [([-4,-1,-3,0,10,1,-2,-1,-4],1,-1,-19),
                               ([5,6,5,7,8,7,5,6,5],9,6,-2)]:
            self.assertEqual(sum(x>2 for x in a),hit)
            self.assertEqual(sorted(a)[4],med)
            self.assertEqual(a[3]-2*a[4]+a[5],curv)
            self.assertIn(str(hit)+'/9',self.rows['RX03']['formula'])

    def test_rx04_one_sided_limit(self):
        se=math.sqrt((100+44)/100)
        lo=2-1.645*se
        self.assertIn(f'{lo:.3f}',self.rows['RX04']['formula'])
        self.assertTrue(0<lo<1)

    def test_rx05_finite_tail(self):
        self.assertIn(f'{1-.05**(1/999):.6f}',self.rows['RX05']['formula'])
        self.assertEqual(F(4+1,999+1),F('.005'))

    def test_rx06_given_paired_values(self):
        # Compare only the two hand-supplied lists, without drawing samples.
        before=(1,2,0,-1,2,1)
        after=(2,0,-1,-1,2,1)
        self.assertEqual(F(sum(after)-sum(before),6),-F(1,3))
        self.assertIn('−1/3',self.rows['RX06']['formula'])

    def test_rx07_given_complementary_ranks(self):
        # Fixed published rankings, without fitting or selecting any strategy.
        r=(1,2,3,3,2,1)
        self.assertEqual(math.comb(4,2),len(r))
        self.assertEqual(sum(k<2 for k in r),2)
        self.assertEqual(sum(k==2 for k in r),2)
        self.assertEqual(sum(k<=2 for k in r),4)
        self.assertIn('4/6',self.rows['RX07']['formula'])

    def test_rx08_simultaneous_bounds(self):
        self.assertEqual(F('2.8')+F('.7')-F('.5'),3)
        lo,slo=(2.8-NormalDist().inv_cdf(1-.05/m) for m in (1,3))
        self.assertTrue(lo>1>slo)
        for x in (lo,slo):
            self.assertIn(f'{x:.3f}',self.rows['RX08']['formula'])


if __name__ == '__main__':
    unittest.main()

