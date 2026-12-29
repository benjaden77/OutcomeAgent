"""Registry, cross-reference, export, CLI and fixed arithmetic checks. No strategy or feed."""
import csv
import json
import re
import subprocess
import sys
import unittest
from fractions import Fraction as F
from itertools import permutations
from math import log1p
from pathlib import Path

Q = Path(__file__).resolve().parents[1]
if not (Q / 'plan.py').is_file():
    Q = Q.parent / 'lab'
sys.path.insert(0, str(Q))
import plan


class BacktestDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = plan.load('backtest')
        cls.all_rows = [r for k in ('cards', 'common', 'metrics', 'zero', 'examples') for r in cls.d[k]]
        cls.rows = {r['id']: r for r in cls.all_rows}
        cls.cards = {r['id']: r for r in cls.d['cards']}
        cls.refs = {s['id']: s for s in cls.d['sources']}
        payload = (Q / 'methods.html').read_text('utf-8').split('const D=', 1)[1]
        cls.web = json.JSONDecoder().raw_decode(payload)[0]

    def test_registry(self):
        self.assertEqual(len(self.all_rows), len(self.rows))
        self.assertEqual(len(self.rows), 78)
        for section, prefix, n in [('cards', 'BH', 18), ('cards', 'BM', 20), ('common', 'BC', 8),
                                  ('metrics', 'BK', 16), ('zero', 'BZ', 8), ('examples', 'BX', 8)]:
            self.assertEqual([r['id'] for r in self.d[section] if r['id'].startswith(prefix)],
                             [f'{prefix}{j:02d}' for j in range(1, n + 1)])
        for r in self.all_rows:
            for k in 'name group question inputs formula logic output guard check refs'.split():
                self.assertTrue(r[k].strip(), (r['id'], k))

    def test_paths_and_filters(self):
        self.assertEqual(plan.backtest()['count'], 38)
        self.assertEqual(len(self.d['paths']), 2)
        for mode, prefix, path, n in zip(('hf', 'mf'), ('BH', 'BM'), self.d['paths'], (18, 20)):
            expected = [k for k in self.cards if k.startswith(prefix)]
            self.assertTrue(path['name'])
            self.assertCountEqual([i for _, ids in path['parts'] for i in ids.split()], expected)
            self.assertTrue(all(self.cards[k]['mode'] == mode for k in expected))
            out = plan.backtest(mode)
            self.assertEqual(out['count'], n)
            self.assertEqual([r['id'] for r in out['cards']], expected)

    def test_reverse_links(self):
        for kind, field, n in [('decision', 'decisions', 29), ('execution', 'execution', 35),
                               ('portfolio', 'portfolio', 38)]:
            upstream = {r['id']: r for r in plan.load(kind)['cards']}
            reverse = self.d['by_' + kind]
            self.assertEqual(len(upstream), n)
            self.assertEqual(set(reverse), set(upstream))
            for r in self.cards.values():
                keys = r[field].split()
                self.assertTrue(keys and len(keys) == len(set(keys)))
                self.assertTrue(all(upstream[k]['mode'] == r['mode'] for k in keys))
            for key, ids in reverse.items():
                expected = [r for r in self.cards.values() if key in r[field].split()]
                self.assertTrue(expected, key)
                self.assertCountEqual(ids.split(), [r['id'] for r in expected])
                self.assertEqual(plan.backtest(key)['cards'], [self.cards[k] for k in ids.split()])

    def test_sources_and_lookup(self):
        shared = {r['id']: r for r in self.web['sources']}
        self.assertEqual(len(self.refs), len(self.d['sources']))
        self.assertEqual(set(self.refs), {k for r in self.all_rows for k in r['refs'].split()})
        for k, r in self.refs.items():
            self.assertTrue(r['url'].startswith('https://') and r['name'] and r['evidence'])
            self.assertEqual(r['url'].rstrip('/'), shared[k]['url'].rstrip('/'))
        for k, r in self.rows.items():
            out = plan.backtest(k)
            self.assertEqual(out['card'], r)
            self.assertCountEqual([s['id'] for s in out['sources']], r['refs'].split())

    def test_web(self):
        for key, web in [('cards', 'backtest'), ('common', 'bcommon'), ('metrics', 'bmetrics'),
                         ('zero', 'bzero'), ('examples', 'bcases'), ('paths', 'b_paths')]:
            self.assertEqual(self.d[key], self.web[web])

    def test_csv(self):
        path = Q / 'backtest.csv'
        self.assertTrue(path.read_bytes().startswith(bytes.fromhex('efbbbf')))
        with path.open(encoding='utf-8-sig', newline='') as fp:
            records = list(csv.DictReader(fp))
        self.assertEqual([r['id'] for r in records], list(self.cards))
        for r in records:
            for k, v in r.items():
                self.assertEqual(v, self.cards[r['id']][k])
                self.assertFalse(v.lstrip().startswith(('=', '+', '-', '@')))

    def test_cli(self):
        cmd = [sys.executable, '-I', '-B', '-S', str(Q / 'plan.py'), 'backtest']
        self.assertEqual(json.loads(subprocess.check_output(cmd)), plan.backtest())
        for k in ('hf', 'mf', 'BH01', 'BM20', 'BC05', 'BK16', 'BZ06', 'BX01',
                  'DH01', 'DM16', 'EH18', 'EM17', 'PH04', 'PM20'):
            self.assertEqual(json.loads(subprocess.check_output(cmd + [k])), plan.backtest(k))
        for bad in ('../private', 'BH99', 'BX00', 'BZ09'):
            with self.assertRaises(KeyError):
                plan.backtest(bad)
            self.assertEqual(subprocess.run(cmd + [bad], capture_output=True).returncode, 2)

    def test_bx01_all_orders_and_reconciliation(self):
        sample = self.rows['BX01']
        vals = {int(k, 2): int(v) for k, v in re.findall(r'([01]{3})=([0-9]+)', sample['formula'])}
        self.assertEqual(len(vals), 8)
        deltas = {bit: [] for bit in (4, 2, 1)}
        for order in permutations(deltas):
            mask = 0
            for bit in order:
                deltas[bit].append(vals[mask | bit] - vals[mask])
                mask |= bit
        parts = [F(sum(xs), 6) for xs in deltas.values()]
        self.assertEqual(parts, [85, F(65, 2), -F(55, 2)])
        self.assertEqual(sum(parts), vals[7] - vals[0])
        self.assertIn('32.5', sample['output'])
        self.assertIn('27.5', sample['output'])
        self.assertEqual(vals[7]-vals[6]-vals[5]-vals[3]+vals[4]+vals[2]+vals[1]-vals[0], 0)

    def test_bx02_first_break_and_censoring(self):
        sample = self.rows['BX02']
        rows = [list(map(int, s.split('→'))) for s in re.findall(r'[0-9]+(?:→[0-9]+){7}', sample['formula'])]
        self.assertEqual([x.index(0) for x in rows], [3, 4, 7])
        self.assertTrue(all(x == sorted(x, reverse=True) for x in rows))
        self.assertEqual(F(3, rows[-1][-2]), F(1, 4))
        self.assertIn('25%', sample['output'])
        self.assertIn('NA', sample['output'])

    def test_bx03_cost_partition(self):
        p0, pa, pf, pt = map(F, ('100', '100.2', '100.5', '100.4'))
        for f, net, shortfall in [(0, 0, 40), (60, -9, 49), (100, -15, 55)]:
            fees = f * F('0.05')
            self.assertEqual(f * (pt - pf) - fees, net)
            self.assertEqual(100 * (pt - p0) - net, shortfall)
            self.assertEqual(f * (pa - p0) + f * (pf - pa) + (100 - f) * (pt - p0) + fees, shortfall)
            self.assertEqual(100 * (pa - p0) + f * (pf - pa) + (100 - f) * (pt - pa) + fees, shortfall)
        self.assertIn('49', self.rows['BX03']['output'])

    def test_bx04_inventory(self):
        for buys in ([40], [10, 30]):
            cash = 5000 - sum(buys) * F('50.2') + 20 * F('50.8') - 4
            units = 100 + sum(buys) - 20
            self.assertEqual((cash, units), (4004, 120))
            self.assertEqual(cash + units * 51 - 10000, 124)
        self.assertIn('1.24%', self.rows['BX04']['output'])

    def test_bx05_brinson_and_link(self):
        a = F(1, 10) * (4 - 2) - F(1, 10) * (0 - 2)
        s = F(1, 2) * (6 - 4) + F(1, 2) * (-2 - 0)
        i = F(1, 10) * 2 - F(1, 10) * (-2)
        self.assertEqual((a, s, i), (F('.4'), 0, F('.4')))
        def link(x, y):
            return (log1p(x) - log1p(y)) / (x - y) if x != y else 1 / (1 + x)
        factor = link(.028, .02) / link(1.028 * 1.01 - 1, 1.02 * 1.01 - 1)
        self.assertAlmostEqual(factor, 1 / link(.01, .01))
        self.assertAlmostEqual(float(a + s + i) * factor, .808)
        self.assertIn('0.404', self.rows['BX05']['output'])

    def test_bx06_fx_dividend_flow(self):
        before = (100 * F('9.8') + 100 * F('0.2')) * 31
        after = before + 3100
        self.assertEqual((before, after), (31000, 34100))
        self.assertEqual(after - 30000 - 3100, 1000)
        self.assertEqual(before / 30000 - 1, F(1, 30))
        self.assertIn('3.33%', self.rows['BX06']['output'])

    def test_bx07_gap(self):
        prices = [50, 48, 45, F('44.8')]
        parts = [(b - a) * 100 for a, b in zip(prices, prices[1:])]
        self.assertEqual(parts, [-200, -300, -20])
        self.assertEqual(sum(parts) - 5, -525)
        self.assertIn('525', self.rows['BX07']['formula'])

    def test_bx08_vs_reference(self):
        gross, costs, reference = 150 - 30, 20 + 40, 100 - 20
        self.assertEqual(gross - costs, 60)
        self.assertEqual(gross - costs - reference, -20)
        self.assertEqual(F(gross, costs), 2)
        self.assertEqual(F(gross - reference, costs), F(2, 3))
        self.assertIn('2/3', self.rows['BX08']['formula'])

    def test_bz08_zero_event_upper_bound(self):
        for x in (1 - .05 ** (1 / 12), .9 ** 12):
            self.assertIn(f'{x:.2%}', self.rows['BZ08']['check'])


if __name__ == '__main__':
    unittest.main()
