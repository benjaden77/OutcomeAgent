"""Read-only document checks and arithmetic on fixed examples. No feed, account or simulation."""
import csv
import json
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


class ProductionDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = plan.load('production')
        cls.records = [r for k in ('cards', 'common', 'tests', 'gates', 'examples', 'brokers') for r in cls.d[k]]
        cls.rows = {r['id']: r for r in cls.records}
        cls.cards = {r['id']: r for r in cls.d['cards']}
        cls.refs = {s['id']: s for s in cls.d['sources']}
        payload = (Q / 'methods.html').read_text('utf-8').split('const D=', 1)[1]
        cls.web = json.JSONDecoder().raw_decode(payload)[0]
        cls.cmd = [sys.executable, '-I', '-B', '-S', str(Q / 'plan.py'), 'production']

    def check_number(self, key, value):
        # Compare signed numeric tokens, allowing comma grouping and Unicode minus signs.
        body = self.rows[key]['check'].replace('−', '-')
        body = re.sub(r'(?<=\d),(?=\d{3}(?![\d.]))', '', body)
        numbers = re.findall(r'[-+]?\d+(?:\.\d+)?', body)
        self.assertIn(F(str(value)), [F(n) for n in numbers], (key, numbers))

    def test_registry(self):
        self.assertEqual(len(self.records), 78)
        self.assertEqual(len(self.rows), 78)
        self.assertTrue(self.d['scope'].strip() and self.d['guidance'].strip())
        for section, prefix, count in (
            ('cards', 'ZH', 18), ('cards', 'ZM', 18), ('common', 'ZC', 10),
            ('tests', 'ZK', 10), ('gates', 'ZG', 10), ('examples', 'ZX', 8),
            ('brokers', 'ZV', 4)
        ):
            keys = [r['id'] for r in self.d[section] if r['id'].startswith(prefix)]
            self.assertEqual(keys, [f'{prefix}{j:02d}' for j in range(1, count + 1)])
        for r in self.records:
            for key in 'name group question inputs formula logic output guard check refs'.split():
                self.assertTrue(r[key].strip(), (r['id'], key))

    def test_paths_and_filters(self):
        self.assertEqual(plan.production()['count'], 36)
        self.assertEqual(len(self.d['paths']), 2)
        for mode, prefix, path in zip(('hf', 'mf'), ('ZH', 'ZM'), self.d['paths']):
            expected = [i for i in self.cards if i.startswith(prefix)]
            self.assertTrue(path['name'])
            self.assertCountEqual([i for _, ids in path['parts'] for i in ids.split()], expected)
            self.assertTrue(all(self.cards[k]['mode'] == mode for k in expected))
            out = plan.production(mode)
            self.assertEqual(out['count'], 18)
            self.assertEqual([r['id'] for r in out['cards']], expected)

    def test_internal_links(self):
        for field, family in [('common', 'common'), ('tests', 'tests'), ('gates', 'gates'),
                              ('cases', 'examples'), ('brokers', 'brokers'), ('bridge', 'cards')]:
            domain = {r['id'] for r in self.d[family]}
            for k, r in self.cards.items():
                ids = r[field].split()
                self.assertTrue(ids and len(ids) == len(set(ids)), (k, field))
                self.assertLessEqual(set(ids), domain)
                if field == 'bridge':
                    self.assertTrue(all(self.cards[i]['mode'] != r['mode'] for i in ids), k)

    def test_reverse_lookups(self):
        seen = set()
        for field in ('paper', 'backtest', 'execution', 'portfolio'):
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
                self.assertEqual(plan.production(key)['cards'], [self.cards[i] for i in ids.split()])
        self.assertEqual(len(seen), 147)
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
            out = plan.production(key)
            self.assertEqual(out['card'], record)
            self.assertCountEqual([s['id'] for s in out['sources']], record['refs'].split())
            self.assertEqual(plan.production(key.lower())['card'], record)

    def test_web_payload(self):
        for key, web_key in [('cards', 'production'), ('common', 'zcommon'), ('tests', 'ztests'),
                             ('gates', 'zgates'), ('examples', 'zcases'), ('brokers', 'zbrokers')]:
            self.assertEqual(self.d[key], self.web[web_key])

    def test_csv_contents(self):
        with (Q / 'production.csv').open(encoding='utf-8-sig', newline='') as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual([r['id'] for r in rows], list(self.cards))
        for row in rows:
            self.assertTrue({'id', 'name', 'mode', 'formula'} <= set(row))
            for key, value in row.items():
                self.assertEqual(value, self.cards[row['id']][key])
                self.assertFalse(value.lstrip().startswith(('=', '+', '-', '@')))

    def test_manual_index(self):
        manual = (Q / 'PRODUCTION.md').read_text('utf-8')
        ids = set(re.findall(r'Z[HMCKGXV]\d{2}', manual))
        self.assertLessEqual(set(self.rows), ids)
        for key, record in self.rows.items():
            self.assertIn(record['name'], manual, key)
            self.assertIn(record['formula'], manual, key)
        for key, source in self.refs.items():
            self.assertIn(source['url'], manual, key)

    def test_cli(self):
        self.assertEqual(json.loads(subprocess.check_output(self.cmd)), plan.production())
        for query in ('hf', 'mf', 'ZH18', 'ZM18', 'ZC10', 'ZK10', 'ZG10', 'ZX08',
                      'ZV01', 'ZV04', 'WH01', 'WM18', 'BH18', 'BM20', 'EH18', 'EM17', 'PH18', 'PM20'):
            self.assertEqual(json.loads(subprocess.check_output(self.cmd + [query])), plan.production(query))

    def test_bad_queries(self):
        for bad in ('../private', 'ZH19', 'ZM00', 'ZC11', 'ZK11', 'ZG11', 'ZX09', 'ZV00', 'ZV05'):
            with self.assertRaises(KeyError):
                plan.production(bad)
            self.assertEqual(subprocess.run(self.cmd + [bad], capture_output=True).returncode, 2)


    def test_hf_latency_and_backlog(self):
        self.check_number('ZH01', F(42 * 100, 50))
        remaining = 800 - 500 - 60 - 250
        self.assertLess(remaining, 0)
        self.check_number('ZH02', remaining)
        delay = F(1200, 5000 - 4400)
        self.assertGreater(delay, F('0.5'))
        self.check_number('ZH03', delay)
        budget = 12 - 1 - 1 - 2
        self.assertFalse(budget > sum((2, 3, 3)))
        self.check_number('ZK01', budget)
        self.check_number('ZK01', 3 * F('0.1'))

    def test_hf_commitment_and_cash(self):
        spare = 500 - 180 - 220 - 20
        for x in (spare, spare // 50 * 50):
            self.check_number('ZH05', x)
        free = 10_000 - 500 - 60 * 100 - 20
        self.assertLess(free, 35 * 100)
        self.check_number('ZH06', free)
        self.check_number('ZH08', 100 - 30)
        for original in (80, 100):
            self.check_number('ZH09', original - 30 - 20)

    def test_hf_correction_and_equity(self):
        original = 40 * 100 + 2
        corrected = 30 * 101 + 2
        for x in (30 - 40, original - corrected, corrected):
            self.check_number('ZH10', x)
        equity = 100 * (49 - 50) + 30 * (F('49.5') - 49) - 1
        self.check_number('ZH11', equity)
        self.check_number('ZH14', round(100 * (1 - 98500 / 102000), 2))

    def test_implementation_shortfall(self):
        for key, price, fill, mark in [('ZH12', 50, '50.1', '50.5'),
                                       ('ZM17', 20, '20.1', '21')]:
            realized = 60 * (F(mark) - F(fill)) - 2
            missed = 40 * (F(mark) - price)
            shortfall = 60 * (F(fill) - price) + missed + 2
            self.assertEqual(realized + shortfall, 100 * (F(mark) - price))
            self.check_number(key, shortfall)
            if key == 'ZH12':
                self.check_number(key, shortfall * 10_000 / (100 * price))
            else:
                self.check_number(key, realized)

    def test_lot_conversion_and_shared_capital(self):
        self.check_number('ZV02', 2 * 1000 - 600)
        spendable = min(100_000 - 30_000 - 5_000, 70_000)
        self.assertLess(spendable, 2 * 40_000)
        self.check_number('ZC05', spendable)
        self.check_number('ZC05', spendable - 40_000)
        raw = 1350 - 100 - 200
        self.check_number('ZM05', raw % 1000)
        shares = [F(31 * w, 100) for w in (60, 40)]
        allocated = [int(x) for x in shares]
        self.assertEqual(31 - sum(allocated), 1)
        allocated[max(range(2), key=lambda i: shares[i] - allocated[i])] += 1
        self.assertEqual(sum(allocated), 31)
        for q in allocated:
            self.check_number('ZM06', q)

    def test_mf_partial_and_cross_day(self):
        plan_gap = 1000 * F('0.6') - 350 - 100
        capacity = 500 - 350 - 100
        self.assertEqual(min(plan_gap, capacity) // 100 * 100, 0)
        for x in (plan_gap, capacity):
            self.check_number('ZM07', x)
        self.check_number('ZM09', 500 - 200 - 70)
        self.check_number('ZM10', 800 - 600 - 100)
        self.check_number('ZM16', 150 + 20)

    def test_mf_book_and_exposure(self):
        original, adjusted = 200 * 60, (200 * 2) * (60 // 2)
        self.assertEqual(original, adjusted)
        self.check_number('ZM11', adjusted)
        self.check_number('ZM12', 8000 - 6000)
        self.check_number('ZM13', 600 - 650)
        peak, end = 28 + 5, 28 + 5 - 4
        self.assertTrue(end < 30 < peak)
        self.check_number('ZM14', peak)
        self.check_number('ZM14', end)
        self.check_number('ZM15', 100 * (1 - F('0.99') / F('1.10')))

    def test_retry_budget_and_resume_boundary(self):
        ceiling = min(4, F('0.5') * 2**2)
        jitter = F('1.2')
        self.assertLessEqual(jitter, ceiling)
        wait = 3 + jitter
        elapsed = 5 + wait + 2
        self.assertGreater(elapsed, 10)
        for x in (wait, elapsed, (1 + 2)**3):
            self.check_number('ZK03', x)
        missing = set(range(101, 105)) - set((101, 103, 104, 103))
        self.assertEqual(missing, {102})
        self.check_number('ZK04', missing.pop())

    def test_recovery_and_burn_rates(self):
        outage, restore, read, reconciled, approved = 100, 97, 118, 150, 160
        for x in (outage - restore, read - outage, reconciled - outage, approved - outage):
            self.check_number('ZK07', x)
        self.assertTrue(outage - restore <= 5 and approved - outage > 45)
        for errors, total in [(6, 1000), (20, 10000)]:
            self.check_number('ZK08', F(errors, total) / (1 - F('0.999')))

    def test_deployment_risk_and_evidence(self):
        exposure = 55 + 25 + 30
        self.assertGreater(exposure, 100)
        self.check_number('ZK09', exposure)
        self.check_number('ZK10', 100 * F(5 + 3, 5 + 3 + 2))
        self.check_number('ZK10', round(100 * (1 - .05**(1/50)), 2))


if __name__ == '__main__':
    unittest.main()
