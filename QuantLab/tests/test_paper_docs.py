"""Read-only document checks and arithmetic on fixed examples. No feed, account or simulation."""
import csv
import json
import math
import re
import subprocess
import sys
import unittest
from fractions import Fraction as F
from pathlib import Path

Q = Path(__file__).resolve().parents[1]
if not (Q / 'plan.py').is_file():
    Q = Q.parent / 'lab'
sys.path.insert(0, str(Q))
import plan


class PaperDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = plan.load('paper')
        cls.records = [r for k in ('cards', 'common', 'tests', 'gates', 'examples') for r in cls.d[k]]
        cls.rows = {r['id']: r for r in cls.records}
        cls.cards = {r['id']: r for r in cls.d['cards']}
        cls.refs = {s['id']: s for s in cls.d['sources']}
        payload = (Q / 'methods.html').read_text('utf-8').split('const D=', 1)[1]
        cls.web = json.JSONDecoder().raw_decode(payload)[0]
        cls.cmd = [sys.executable, '-I', '-B', '-S', str(Q / 'plan.py'), 'paper']

    def check_number(self, key, value):
        # Compare signed numeric tokens, allowing comma grouping and Unicode minus signs.
        body = self.rows[key]['check'].replace('−', '-')
        body = re.sub(r'(?<=\d),(?=\d{3}(?![\d.]))', '', body)
        numbers = re.findall(r'[-+]?\d+(?:\.\d+)?', body)
        self.assertIn(F(str(value)), [F(n) for n in numbers], (key, numbers))

    def test_registry(self):
        self.assertEqual(len(self.records), 74)
        self.assertEqual(len(self.rows), 74)
        self.assertTrue(self.d['scope'].strip() and self.d['guidance'].strip())
        for section, prefix, count in (
            ('cards', 'WH', 18), ('cards', 'WM', 18), ('common', 'WC', 10),
            ('tests', 'WK', 10), ('gates', 'WG', 10), ('examples', 'WX', 8)
        ):
            keys = [r['id'] for r in self.d[section] if r['id'].startswith(prefix)]
            self.assertEqual(keys, [f'{prefix}{j:02d}' for j in range(1, count + 1)])
        for r in self.records:
            for key in 'name group question inputs formula logic output guard check refs'.split():
                self.assertTrue(r[key].strip(), (r['id'], key))

    def test_paths_and_filters(self):
        self.assertEqual(plan.paper()['count'], 36)
        self.assertEqual(len(self.d['paths']), 2)
        for mode, prefix, path in zip(('hf', 'mf'), ('WH', 'WM'), self.d['paths']):
            expected = [i for i in self.cards if i.startswith(prefix)]
            self.assertTrue(path['name'])
            self.assertCountEqual([i for _, ids in path['parts'] for i in ids.split()], expected)
            self.assertTrue(all(self.cards[k]['mode'] == mode for k in expected))
            out = plan.paper(mode)
            self.assertEqual(out['count'], 18)
            self.assertEqual([r['id'] for r in out['cards']], expected)

    def test_internal_links(self):
        for field, family in [('common', 'common'), ('tests', 'tests'), ('gates', 'gates'),
                              ('cases', 'examples'), ('bridge', 'cards')]:
            domain = {r['id'] for r in self.d[family]}
            for k, r in self.cards.items():
                ids = r[field].split()
                self.assertTrue(ids and len(ids) == len(set(ids)), (k, field))
                self.assertLessEqual(set(ids), domain)
                if field == 'bridge':
                    self.assertTrue(all(self.cards[i]['mode'] != r['mode'] for i in ids), k)

    def test_reverse_lookups(self):
        seen = set()
        for field in ('robust', 'backtest', 'execution', 'portfolio'):
            upstream = {r['id']: r for r in plan.load(field)['cards']}
            reverse = self.d['by_' + field]
            self.assertEqual(set(reverse), set(upstream))
            seen.update(reverse)
            for k, row in self.cards.items():
                ids = row[field].split()
                self.assertTrue(ids and len(ids) == len(set(ids)), (k, field))
                self.assertLessEqual(set(ids), set(upstream))
                self.assertTrue(all(upstream[i]['mode'] == row['mode'] for i in ids), (k, field))
            for key, ids in reverse.items():
                expected = [i for i, r in self.cards.items() if key in r[field].split()]
                self.assertTrue(expected, key)
                self.assertCountEqual(ids.split(), expected)
                self.assertEqual(plan.paper(key)['cards'], [self.cards[i] for i in ids.split()])
        self.assertEqual(len(seen), 149)
        self.assertFalse(seen.intersection(self.rows))

    def test_sources(self):
        shared = {s['id']: s for s in self.web['sources']}
        self.assertEqual(len(self.refs), len(self.d['sources']))
        self.assertEqual(set(self.refs), {k for r in self.records for k in r['refs'].split()})
        for key, r in self.refs.items():
            self.assertTrue(r['url'].startswith('https://') and r['name'] and r['evidence'], key)
            self.assertEqual(r['url'].rstrip('/'), shared[key]['url'].rstrip('/'))

    def test_card_queries(self):
        for key, record in self.rows.items():
            out = plan.paper(key)
            self.assertEqual(out['card'], record)
            self.assertCountEqual([s['id'] for s in out['sources']], record['refs'].split())
            self.assertEqual(plan.paper(key.lower())['card'], record)

    def test_web_payload(self):
        for key, web_key in [('cards', 'paper'), ('common', 'wcommon'), ('tests', 'wtests'),
                             ('gates', 'wgates'), ('examples', 'wcases')]:
            self.assertEqual(self.d[key], self.web[web_key])

    def test_csv_contents(self):
        with (Q / 'paper.csv').open(encoding='utf-8-sig', newline='') as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual([r['id'] for r in rows], list(self.cards))
        for row in rows:
            self.assertTrue({'id', 'name', 'mode', 'formula'} <= set(row))
            for key, value in row.items():
                self.assertEqual(value, self.cards[row['id']][key])
                self.assertFalse(value.lstrip().startswith(('=', '+', '-', '@')))

    def test_manual_index(self):
        manual = (Q / 'PAPER.md').read_text('utf-8')
        ids = set(re.findall(r'W[HMCKGX]\d{2}', manual))
        self.assertLessEqual(set(self.rows), ids)

    def test_cli(self):
        self.assertEqual(json.loads(subprocess.check_output(self.cmd)), plan.paper())
        for query in ('hf', 'mf', 'WH18', 'WM18', 'WC10', 'WK10', 'WG10', 'WX08',
                      'RH01', 'RM20', 'BH18', 'BM20', 'EH18', 'EM17', 'PH18', 'PM20'):
            self.assertEqual(json.loads(subprocess.check_output(self.cmd + [query])), plan.paper(query))

    def test_bad_queries(self):
        for bad in ('../private', 'WH19', 'WM00', 'WC11', 'WK11', 'WG11', 'WX09'):
            with self.assertRaises(KeyError):
                plan.paper(bad)
            self.assertEqual(subprocess.run(self.cmd + [bad], capture_output=True).returncode, 2)

    def test_clock_uncertainty_and_expiry(self):
        lo, hi = 480 - 40, 480 + 40
        self.assertTrue(lo <= 500 < hi)
        for bound in (lo, hi):
            self.check_number('WH02', bound)
        self.check_number('WH06', 900 - sum((180, 310, 110, 320)))

    def test_queue_and_depth(self):
        allocations = [min(40, max(0, 100 - ahead)) for ahead in (80, 120)]
        self.assertEqual(allocations, [20, 0])
        for quantity in allocations:
            self.check_number('WH09', quantity)
        vwap = (60 * 10 + 20 * F('10.1')) / 80
        self.check_number('WH10', vwap)
        self.check_number('WH10', 100 - 60 - 20)

    def test_paired_contributions(self):
        for key, quantity, price, terminal in [('WH14', 80, '10.1', 11), ('WC06', 60, '100.2', 101)]:
            old_price = terminal - 1
            initial = 100 * (terminal - old_price) - 2
            final = quantity * (terminal - F(price)) - 3
            delta_qty = (quantity - 100) * (terminal - old_price)
            delta_price = -quantity * (F(price) - old_price)
            self.assertEqual(final - initial, delta_qty + delta_price - 1)
            for term in (initial, final, delta_qty, delta_price):
                self.check_number(key, term)

    def test_gap_and_cash_entitlement(self):
        self.check_number('WM08', 300 * (94 - 100))
        receivable = 100 * 2
        self.check_number('WM09', receivable)
        self.assertEqual(100 * 50, 100 * 48 + receivable)
        opportunity = 100 * (52 - 50)
        self.check_number('WM12', opportunity)
        self.check_number('WM12', F(opportunity * 10_000, 100 * 50))

    def test_same_period_bridge(self):
        sequence = (100, 70, -10, -15, -17)
        steps = [b - a for a, b in zip(sequence, sequence[1:])]
        self.assertEqual(sum(steps), sequence[-1] - sequence[0])
        for value in steps + [sum(steps)]:
            self.check_number('WM11', value)

    def test_drift_geometry(self):
        p, q = (.5, .5), (.75, .25)
        psi = sum((a - b) * math.log(a / b) for a, b in zip(p, q))
        jsd = sum((a * math.log(2*a/(a+b)) + b * math.log(2*b/(a+b))) / 2 for a, b in zip(p, q))
        for value in (psi, jsd, math.sqrt(jsd)):
            self.check_number('WK02', round(value, 4))
        self.check_number('WK03', round(1 + math.exp(-1) - 2 * math.exp(-.5), 4))

    def test_maturity_and_probability_scores(self):
        loss = F('0.8')
        for value in (loss / 8, loss / 10, (loss + 2) / 10):
            self.check_number('WK05', value)
        preds = [F(1,5), F(1,5), F(4,5), F(4,5)]
        labels = [0, 0, 1, 0]
        self.check_number('WK06', sum((p-y)**2 for p, y in zip(preds, labels)) / 4)
        self.check_number('WK06', (abs(preds[0]) + abs(preds[2]-F(1,2))) / 2)

    def test_noninferiority_bounds(self):
        mean, half = F('-0.6'), F('1.645') * F('0.3')
        lower, upper = mean - half, mean + half
        self.assertTrue(F('-1.5') < lower < -1 < upper < F('1.5'))
        self.check_number('WC08', lower)
        self.check_number('WC08', upper)

    def test_minimum_evidence(self):
        n = math.ceil(((1.645 + .842) * 4) ** 2)
        self.check_number('WC09', n)
        self.check_number('WC09', round(100 * (1 - .05**.01), 2))


if __name__ == '__main__':
    unittest.main()
