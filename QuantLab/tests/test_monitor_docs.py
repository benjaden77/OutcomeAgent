"""Read-only document checks and arithmetic on fixed examples. No feed, account or simulation."""
import math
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


class MonitorDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = plan.load('monitor')
        cls.records = [r for k in ('cards', 'common', 'tests', 'gates', 'examples') for r in cls.d[k]]
        cls.rows = {r['id']: r for r in cls.records}
        cls.cards = {r['id']: r for r in cls.d['cards']}
        cls.refs = {s['id']: s for s in cls.d['sources']}
        payload = (Q / 'methods.html').read_text('utf-8').split('const D=', 1)[1]
        cls.web = json.JSONDecoder().raw_decode(payload)[0]
        cls.cmd = [sys.executable, '-I', '-B', '-S', str(Q / 'plan.py'), 'monitor']

    def check_number(self, key, value):
        # Compare signed numeric tokens, allowing comma grouping and Unicode minus signs.
        body = self.rows[key]['check'].replace('−', '-')
        body = re.sub(r'(?<=\d),(?=\d{3}(?![\d.]))', '', body)
        numbers = re.findall(r'[-+]?\d+(?:\.\d+)?', body)
        self.assertIn(F(str(value)), [F(n) for n in numbers], (key, numbers))

    def test_registry(self):
        self.assertEqual(len(self.records), 80)
        self.assertEqual(len(self.rows), 80)
        self.assertTrue(self.d['scope'].strip() and self.d['guidance'].strip())
        for section, prefix, count in (
            ('cards', 'YH', 18), ('cards', 'YM', 18), ('common', 'YC', 10),
            ('tests', 'YK', 12), ('gates', 'YG', 12), ('examples', 'YX', 10),
        ):
            keys = [r['id'] for r in self.d[section] if r['id'].startswith(prefix)]
            self.assertEqual(keys, [f'{prefix}{j:02d}' for j in range(1, count + 1)])
        for r in self.records:
            for key in 'name group question inputs formula logic output guard check refs'.split():
                self.assertTrue(r[key].strip(), (r['id'], key))

    def test_paths_and_filters(self):
        self.assertEqual(plan.monitor()['count'], 36)
        self.assertEqual(len(self.d['paths']), 2)
        for mode, prefix, path in zip(('hf', 'mf'), ('YH', 'YM'), self.d['paths']):
            expected = [i for i in self.cards if i.startswith(prefix)]
            self.assertTrue(path['name'])
            self.assertCountEqual([i for _, ids in path['parts'] for i in ids.split()], expected)
            self.assertTrue(all(self.cards[k]['mode'] == mode for k in expected))
            out = plan.monitor(mode)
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
        for field in ('paper', 'production', 'robust'):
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
                self.assertEqual(plan.monitor(key)['cards'], [self.cards[i] for i in ids.split()])
        self.assertEqual(len(seen), 110)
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
            out = plan.monitor(key)
            self.assertEqual(out['card'], record)
            self.assertCountEqual([s['id'] for s in out['sources']], record['refs'].split())
            self.assertEqual(plan.monitor(key.lower())['card'], record)

    def test_web_payload(self):
        for key, web_key in [('cards', 'monitor'), ('common', 'ycommon'), ('tests', 'ytests'),
                             ('gates', 'ygates'), ('examples', 'ycases'), ('profiles', 'yprofiles')]:
            self.assertEqual(self.d[key], self.web[web_key])

    def test_csv_contents(self):
        with (Q / 'monitor.csv').open(encoding='utf-8-sig', newline='') as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual([r['id'] for r in rows], list(self.cards))
        for row in rows:
            self.assertTrue({'id', 'name', 'mode', 'formula'} <= set(row))
            for key, value in row.items():
                self.assertEqual(value, self.cards[row['id']][key])
                self.assertFalse(value.lstrip().startswith(('=', '+', '-', '@')))

    def test_manual_index(self):
        manual = (Q / 'MONITOR.md').read_text('utf-8')
        ids = set(re.findall(r'Y[HMCKGX]\d{2}', manual))
        self.assertLessEqual(set(self.rows), ids)
        for key, record in self.rows.items():
            self.assertIn(record['name'], manual, key)
            self.assertIn(record['formula'], manual, key)
        for key, source in self.refs.items():
            self.assertIn(source['url'], manual, key)

    def test_cli(self):
        self.assertEqual(json.loads(subprocess.check_output(self.cmd)), plan.monitor())
        for query in ('hf', 'mf', 'YH18', 'YM18', 'YC10', 'YK10', 'YG10', 'YX08',
                      'WH01', 'WM18', 'RH18', 'RM20', 'hf_ofi_l1', 'H09', 'LM39', 'YK12', 'YG12', 'YX10'):
            self.assertEqual(json.loads(subprocess.check_output(self.cmd + [query])), plan.monitor(query))

    def test_bad_queries(self):
        for bad in ('../private', 'YH19', 'YM00', 'YC11', 'YK13', 'YG13', 'YX11', 'YC00', 'YV05'):
            with self.assertRaises(KeyError):
                plan.monitor(bad)
            self.assertEqual(subprocess.run(self.cmd + [bad], capture_output=True).returncode, 2)


    def test_profiles(self):
        all_ids = set()
        for family, key, raw in [('features','key',plan.load('features')),('models','id',plan.load('models')),('labels','id',plan.load('labels')['cards'])]:
            expected={r[key] for r in raw}
            self.assertEqual(expected,{v['id'] for v in self.d['profiles'] if v['kind']==family})
            all_ids |= expected
        self.assertEqual(len(all_ids),287)
        self.assertEqual(len(self.d['profiles']),287)
        for r in self.d['profiles']:
            self.assertTrue(all(r[k].strip() for k in ('name','watch','metric','guard','links')))
            got=plan.monitor(r['id'])
            self.assertEqual(got['profile'],r)
            self.assertEqual(got['count'],len(r['links'].split()))
            for c in got['cards']:
                self.assertIn(r['mode'],[c['mode'],'双频'])
                self.assertIn(r['id'],c['profiles'].split())
        for f in ('production','paper','robust'):
            for i in self.d['by_'+f]:self.assertNotIn(i,all_ids)

    def test_coverage(self):
        for t,field in [('common','common'),('tests','tests'),('gates','gates'),('examples','cases')]:
            self.assertEqual({r['id'] for r in self.d[t]}, {k for r in self.cards.values() for k in r[field].split()})
        self.assertEqual(len(self.d['paths']),2)
        self.assertEqual(len({e['url'].rstrip('/') for e in self.refs.values()}),len(self.refs))

    def test_opportunity(self):
        self.check_number('YX01',8-10)
        self.check_number('YX01',(8-10)-(8-3))
        self.check_number('YX02',0/10)
        self.assertIn('未定义',self.rows['YX02']['check'])
        for err in [8*100/80,8,8+100-80]:self.check_number('YX03',err)

    def test_composition(self):
        mix=(F('0.5')-F('0.2'))*(5-1)
        self.check_number('YX04',mix)
        self.check_number('YX04',mix+1+F('1.8'))
        for n in (201,240):self.check_number('YX05',F(n-200,1000))
        v=0
        for j,z in enumerate((1,-1,1.5,2,1),1):
            v=max(0,v+z-0.5)
            self.check_number('YX06',v)
            self.assertEqual(v>=3,j==5)

    def test_decisions(self):
        self.check_number('YX07',184*12)
        self.check_number('YX07',round(0.05/(184*12),9))
        self.check_number('YX08',20-14-4)
        self.check_number('YX09',2-1)
        self.assertIn('不支持替换',self.rows['YX09']['check'])
        self.assertFalse(max(-0.3,0.1)<0)
        self.assertTrue(max(-0.3,-0.1)<0)
        self.check_number('YX10',-0.1)
        self.assertIn('U(θ)<a ∧ U(d)<b',self.rows['YG11']['formula'])
        self.assertIn('YG11',self.rows['YM18']['formula'])
        self.assertIn('YG11',self.rows['YH18']['formula'])

    def test_shared(self):
        self.check_number('YC05',108-100-10)
        self.check_number('YC06',3-12)
        self.check_number('YC07',(101-100)/(0.1+0.001*100))
        self.check_number('YG01',6-0.1*20-1)
        self.check_number('YG03',14+4+3)
        self.check_number('YG06',F('0.24')-F('0.21'))
        self.check_number('YG07',-2-(-6))
        self.assertIn('未决',self.rows['YG12']['formula'])

    def test_yk01_psi_missing_bucket(self):
        note = self.rows['YK01']['check']
        baseline, current = (7, 1, 0), (1, 7, 0)
        def smooth(counts):
            return [F(c + 1, sum(counts) + len(counts)) for c in counts]
        p, q = smooth(baseline), smooth(current)
        self.assertEqual(sum(p), sum(q))
        self.assertEqual(p[-1], q[-1])
        psi = sum((y - x) * math.log(y / x) for x, y in zip(p, q))
        self.assertAlmostEqual(psi, 12 * math.log(4) / 11)
        self.assertIn(f'{p[0]} 与 {p[1]}', note)
        self.assertIn(f'≈{psi:.4f}', note)

    def test_yk02_cdf_distance(self):
        note = self.rows['YK02']['check']
        x, y = (1, 2, 3), (1, 2, 6)
        knots = sorted(set(x + y))
        def cdf(v, t):
            return F(sum(a <= t for a in v), len(v))
        gaps = [abs(cdf(x, t) - cdf(y, t)) for t in knots]
        area = sum(g * (b - a) for g, a, b in zip(gaps, knots, knots[1:]))
        self.assertEqual(max(gaps), F(1, 3))
        self.assertEqual(area, F(sum(abs(a - b) for a, b in zip(x, y)), len(x)))
        self.assertIn(f'D={max(gaps)}', note)
        self.assertIn(f'W₁={knots[-1]-knots[-2]}×{gaps[-2]}={area} 毫秒', note)

    def test_yk03_mmd_joint_shift(self):
        note = self.rows['YK03']['check']
        x, y = ((1, 1), (-1, -1)), ((1, -1), (-1, 1))
        self.assertEqual(list(map(sorted, zip(*x))), list(map(sorted, zip(*y))))
        def kernel_mean(u, v):
            return sum(math.exp(-sum((a - b)**2 for a, b in zip(i, j)) / 2)
                       for i in u for j in v) / (len(u) * len(v))
        mmd2 = kernel_mean(x, x) + kernel_mean(y, y) - 2 * kernel_mean(x, y)
        self.assertAlmostEqual(mmd2, (1 - math.exp(-2))**2)
        self.assertIn(f'MMD²=(1−e⁻²)²≈{mmd2:.4f}', note)

    def test_yk04_brier_grouping_error(self):
        note = self.rows['YK04']['check']
        p, y = [F(i, 10) for i in (1, 3, 7, 9)], [0, 1, 1, 1]
        freq = F(sum(y), len(y))
        rel = res = grouped = F(0)
        for high in (False, True):
            idx = [i for i, v in enumerate(p) if (v >= F(1, 2)) == high]
            w = F(len(idx), len(y))
            mean_p = sum(p[i] for i in idx) / len(idx)
            mean_y = F(sum(y[i] for i in idx), len(idx))
            rel += w * (mean_p - mean_y)**2
            res += w * (mean_y - freq)**2
            grouped += sum((mean_p - y[i])**2 for i in idx) / len(y)
        unc = freq * (1 - freq)
        raw = sum((a - b)**2 for a, b in zip(p, y)) / len(y)
        self.assertEqual(grouped, rel - res + unc)
        self.assertEqual(raw - grouped, F(-1, 25))
        for key, value in [('REL', rel), ('RES', res), ('UNC', unc),
                           ('BS组', grouped), ('BS原', raw)]:
            self.assertIn(f'{key}={float(value)}', note)
        self.assertIn(f'残差为 −{float(grouped - raw)}', note)

    def test_yk05_kitagawa_terms(self):
        note = self.rows['YK05']['check']
        groups = [(F(4, 5), F(1, 2), 1, 2), (F(1, 5), F(1, 2), 5, 6)]
        old = sum(a * x for a, b, x, y in groups)
        new = sum(b * y for a, b, x, y in groups)
        mix = sum((b - a) * (x + y) / 2 for a, b, x, y in groups)
        within = sum((a + b) * (y - x) / 2 for a, b, x, y in groups)
        self.assertEqual(new - old, mix + within)
        self.assertIn(f'{float(old)}→{float(new)}，增加 {float(new - old)}', note)
        self.assertIn(f'M={float(mix)}，W={float(within)}', note)

    def test_yk06_ewma_startup_variance(self):
        note = self.rows['YK06']['check']
        weight = F(1, 5)
        level = variance = F(0)
        levels = []
        for x in (1, 2):
            level = (1 - weight) * level + weight * x
            levels.append(level)
            variance = (1 - weight)**2 * variance + weight**2
        self.assertEqual(variance, weight * (1 - (1 - weight)**4) / (2 - weight))
        self.assertIn(f'Z₁={float(levels[0])}，Z₂={float(levels[1])}', note)
        self.assertIn(f'方差为 {float(variance)}，标准差约 {math.sqrt(variance):.4f}', note)

    def test_yk07_cusum_first_hit(self):
        note = self.rows['YK07']['check']
        path = [0]
        for z in (1, -1, 1.5, 2, 1):
            path.append(max(0, path[-1] + z - 0.5))
        first = next(i for i, c in enumerate(path) if c >= 3)
        reset = max(i for i in range(first) if path[i] == 0)
        self.assertEqual((first, reset), (5, 2))
        self.assertIn('C=(' + ','.join(f'{v:g}' for v in path[1:]) + ')', note)
        self.assertIn(f'第 {first} 期首次报警，最后一次零点在第 {reset} 期', note)

    def test_yk08_prespecified_window_scan(self):
        note = self.rows['YK08']['check']
        alpha, count = F(1, 20), 5
        cutoff = math.sqrt((1/100 + 1/100) * math.log(2 * count / alpha) / 2)
        delta = F(1, 2) - F(1, 5)
        self.assertGreater(delta, cutoff)
        self.assertAlmostEqual(2 * count * math.exp(-2 * cutoff**2 / 0.02), float(alpha))
        self.assertIn(f'ln{2 * count / alpha})≈{cutoff:.4f}', note)
        self.assertIn(f'差 {float(delta)} 越线', note)

    def test_yk09_hac_bartlett(self):
        note = self.rows['YK09']['check']
        d = (1, 1, -1, -1)
        n = len(d)
        mean = F(sum(d), n)
        def gamma(j):
            return sum((a - mean) * (b - mean) for a, b in zip(d[j:], d)) / n
        omega = gamma(0) + 2 * (1 - F(1, 2)) * gamma(1)
        self.assertEqual(omega, F(5, 4))
        self.assertIn(f'γ̂₀={gamma(0)}，γ̂₁={float(gamma(1))}', note)
        self.assertIn(f'Ω̂={float(omega)}，SE=√({float(omega)}/{n})≈{math.sqrt(omega/n):.4f}', note)

    def test_yk10_holm_stage_budget(self):
        note = self.rows['YK10']['check']
        stages = [F(2, 100), F(3, 100)]
        self.assertEqual(sum(stages), F(5, 100))
        p = sorted(F(i, 1000) for i in (4, 11, 15))
        cuts = [stages[0] / (len(p) - i) for i in range(len(p))]
        rejected = []
        for x, cutoff in zip(p, cuts):
            if x > cutoff:
                break
            rejected.append(x)
        self.assertEqual(rejected, [p[0]])
        self.assertLess(p[2], cuts[2])
        self.assertIn(f'第一项小于 {float(cuts[0]):.5f}，第二项大于 {float(cuts[1])}', note)
        self.assertIn('只拒绝第一项', note)

    def test_yk11_e_process_first_crossing(self):
        note = self.rows['YK11']['check']
        threshold = 1 / F(1, 20)
        wealth = [F(1)]
        for x in (1,) * 8:
            wealth.append(wealth[-1] * (1 + x - F(1, 2)))
        first = next(i for i, e in enumerate(wealth) if e >= threshold)
        self.assertEqual(first, 8)
        self.assertIn(f'第 {first - 1} 次约 {float(wealth[first-1]):.2f}', note)
        self.assertIn(f'第 {first} 次约 {float(wealth[first]):.2f}，首次越过 {threshold}', note)

    def test_yk12_power_and_decision_band(self):
        note = self.rows['YK12']['check']
        planned = ((F(1960, 1000) + F(842, 1000)) * 4 / 1)**2
        self.assertEqual(math.ceil(planned), 126)
        self.assertIn(f'≈{float(planned):.2f}，向上取 {math.ceil(planned)} 个独立单位', note)
        lower, upper, a, b = F(-1, 5), F(4, 5), 1, F(1, 2)
        self.assertTrue(-b < lower < upper < a)
        self.assertIn(f'[−{float(-lower)},{float(upper)}] 基点支持非劣，但达不到改善门槛', note)


    def test_hf_coverage_and_inventory_reconciliation(self):
        slots, blind = 4 * 60, 6
        self.check_number('YH01', 100 * F(slots - blind, slots))
        self.check_number('YH01', 100 * F(6 - blind, 6))
        inventory, buy, fee, inflow = 10, 5, 1, 500
        start, execution, end = 100, 101, 102
        net = inventory * (end - start) + buy * (end - execution) - fee
        change = (inventory + buy) * end - inventory * start - buy * execution - fee + inflow
        self.assertEqual(change - inflow, net)
        for value in (net, change, 23 - net):
            self.check_number('YH02', value)

    def test_hf_funnel_and_missing_responses(self):
        counts = (200, 80, 40, 30, 28, 0)
        ratios = [F(after, before) for before, after in zip(counts, counts[1:])]
        self.assertEqual(math.prod(ratios), F(counts[-1], counts[0]))
        for hits in (counts[-1], counts[-1] + 2):
            self.check_number('YH03', 100 * F(hits, counts[0]))
        on_time, late, unknown = 980, 10, 10
        missed = F(late + unknown, on_time + late + unknown)
        self.check_number('YH04', 100 * missed)
        self.check_number('YH04', missed / (1 - F('0.995')))

    def test_hf_competing_events_and_signed_markout(self):
        at_risk = 100
        survival, cumulative = F(1), F(0)
        for first, cancelled in ((20, 30), (10, 0)):
            cumulative += survival * F(first, at_risk)
            survival *= 1 - F(first + cancelled, at_risk)
            at_risk -= first + cancelled
        self.check_number('YH05', cumulative * 100)
        self.check_number('YH05', (cumulative - F('0.4')) * 100)
        pre, fill, post, fee = 100, F('99.98'), F('99.95'), F('0.01')
        advantage, adverse = pre - fill, pre - post
        markout = advantage - adverse - fee
        self.assertEqual(markout, post - fill - fee)
        for value in (advantage, adverse, markout, 100 * markout):
            self.check_number('YH06', value)

    def test_hf_execution_bridge_and_pending_exposure(self):
        planned, filled, mid = 100, 60, 50
        mark, price, fee = F('50.10'), F('50.03'), F('0.6')
        gross = planned * (mark - mid)
        missed = (planned - filled) * (mark - mid)
        slippage = filled * (price - mid)
        net = gross - missed - slippage - fee
        self.assertEqual(net, filled * (mark - price) - fee)
        for value in (gross, missed, slippage, net):
            self.check_number('YH07', value)
        lo, hi, cap = 80 - 20, 80 + 30, 100
        self.assertTrue(lo < cap < hi)
        for value in (lo, hi, 100 * F(max(abs(lo), abs(hi)), cap),
                      100 * (1 - F('1.008') / F('1.05'))):
            self.check_number('YH08', value)

    def test_hf_feature_diagnostics_and_delayed_labels(self):
        self.check_number('YH09', F(60 - 40, 60 + 40))
        p, q = (1, 0), (0, 1)
        middle = [(a + b) / 2 for a, b in zip(p, q)]
        js = sum(a * math.log2(a / b) for row in (p, q)
                 for a, b in zip(row, middle) if a) / 2
        self.assertEqual(js, 1)
        self.check_number('YH09', math.sqrt(js))
        for loss in (F('0.28'), F('0.23')):
            self.check_number('YH10', loss - F('0.22'))
        outcomes, p, due = (1, 1, 1, 0), F('0.75'), 5
        n = len(outcomes)
        squared = sum((p - y) ** 2 for y in outcomes)
        for value in (100 * F(n, due), squared / n, abs(p - F(sum(outcomes), n)),
                      squared / due, (squared + due - n) / due):
            self.check_number('YH11', value)

    def test_hf_regime_mix_and_cumulative_decline(self):
        weights = (F('0.8'), F('0.2'))
        losses = (F('0.1'), F('0.3'))
        new = (F('0.12'), F('0.32'))
        old_total = sum(w * v for w, v in zip(weights, losses))
        new_total = sum(new) / 2
        mix = sum((F(1, 2) - w) * v for w, v in zip(weights, losses))
        within = sum(b - a for a, b in zip(losses, new)) / 2
        self.assertEqual(new_total - old_total, mix + within)
        for value in (old_total, new_total, mix, within):
            self.check_number('YH12', value)
        alarm = F(0)
        crossings = []
        for t, z in enumerate(('0.2', '1.4', '1.8'), 1):
            alarm = max(F(0), alarm + F(z) - F('0.5'))
            self.check_number('YH13', alarm)
            if alarm >= 2:
                crossings.append(t)
        self.assertEqual(crossings, [3])

    def test_hf_eligibility_decay_cost_and_retirement(self):
        self.check_number('YH14', 100 * F(5, 12 + 5 + 3 + 80))
        self.assertGreaterEqual(24, 20)
        self.check_number('YH15', max(0, 5 - 3))
        weights = [F(1, 2) ** age for age in (2, 1, 0)]
        effective = sum(weights) ** 2 / sum(w ** 2 for w in weights)
        self.assertEqual(effective, F(7, 3))
        self.check_number('YH16', round(effective, 2))
        delta = F('1.5') - F('1.0') - F('0.2')
        self.check_number('YH17', delta)
        hurdle = F('0.1')
        self.assertTrue(-hurdle < hurdle < delta)
        run = 0
        for upper in (F('0.2'), F('0.06'), F('0.04')):
            self.check_number('YH18', upper)
            run = run + 1 if upper < hurdle else 0
        self.assertEqual(run, 2)
        self.assertIn('1 笔未解委托', self.rows['YH18']['check'])



    def test_ym_availability_flows_and_relative_return(self):
        ready = max(19, 21, 22)
        self.assertGreater(ready, 20)
        self.assertIn('13:' + str(ready), self.rows['YM01']['check'])
        self.check_number('YM01', 100 * (1 - F(92, 100)))
        start, pre, inflow, end = 100, 98, 20, F('123.9')
        self.check_number('YM02', end - start - inflow)
        self.check_number('YM02', (F(pre, start) * end / (pre + inflow) - 1) * 100)
        self.check_number('YM02', 100 * (1 - F(pre, start)))
        active = [-1, 0, -2]
        mean = F(sum(active), len(active))
        te = math.sqrt(sum((a - mean)**2 for a in active) / (len(active)-1))
        self.assertEqual(te, 1)
        self.check_number('YM03', mean / te)
        self.check_number('YM03', round((F(103, 105) - 1) * 100, 2))

    def test_ym_sector_shortfall_and_concentration(self):
        alloc, selection, interaction = (30-20)*(5-3), 20*(2-5), (30-20)*(2-5)
        for value in (alloc, selection, interaction, -(alloc+selection+interaction)):
            self.check_number('YM04', value)
        self.assertEqual(alloc + selection + interaction, -70)
        fill, unfilled = 60 * (F('50.2')-50), (100-60)*(51-50)
        cost = fill + unfilled + 3
        for value in (fill, unfilled, cost, cost*10000/(100*50)):
            self.check_number('YM05', value)
        weights = [F(n, 100) for n in (50, 30, 20)]
        hhi = sum(w*w for w in weights)
        self.check_number('YM06', hhi)
        self.check_number('YM06', round(1/hhi, 2))
        self.check_number('YM06', sum(weights[:2])*100)

    def test_ym_ic_turnover_impact_and_group_increment(self):
        x, y = (1, 2, 3, 4), (1, 3, 2, 4)
        n = len(x)
        ic = 1 - F(6*sum((a-b)**2 for a, b in zip(x, y)), n*(n*n-1))
        self.check_number('YM07', ic)
        gross, net = 100-50, (100-70)-(50-10)
        self.assertGreater(gross, 0)
        self.assertLess(net, 0)
        days = math.ceil(12000/(F(1, 10)*F(1, 2)*60000))
        for value in (gross, net, days):
            self.check_number('YM08', value)
        low, delta, high = -1, 2, 4
        self.assertTrue(low <= delta <= high)
        for value in (low, delta, high):
            self.check_number('YM09', value)

    def test_ym_mix_and_mature_brier(self):
        g = [(F('.7'), F('.4'), F('.10'), F('.14')),
             (F('.3'), F('.6'), F('.30'), F('.35'))]
        before = sum(a*x for a,b,x,y in g)
        after = sum(b*y for a,b,x,y in g)
        mix = sum((b-a)*x for a,b,x,y in g)
        within = sum(b*(y-x) for a,b,x,y in g)
        self.assertEqual(mix + within, after - before)
        for value in (before, after, mix, within, after - before):
            self.check_number('YM10', value)
        brier = ((F('0.8')-1)**2 + F('0.3')**2)/2
        for value in (100*F(72, 80), 80-72, 100-80, brier):
            self.check_number('YM11', value)

    def test_ym_deterioration_catalyst_and_reconciliation(self):
        score, trace = F(0), []
        for z in ('0.6','1.1','-0.2','1'):
            score = max(0, score + F(z) - F('0.2'))
            trace.append(score)
            self.check_number('YM12', score)
        crossing = next(i for i,v in enumerate(trace, 1) if v >= F('1.5'))
        self.assertEqual(crossing, 4)
        self.assertIn('第四期', self.rows['YM12']['check'])
        for value in (100*(F(110,100)-1), F(110-120,5), 29-32):
            self.check_number('YM13', value)
        modeled = 50 + sum([0,-2,-5,-30,-12])
        self.check_number('YM14', modeled)
        self.check_number('YM14', -1 - modeled)

    def test_ym_retraining_eligibility_and_weighting(self):
        self.assertTrue(7 >= 6 and 95 >= 90 and 12 < 20)
        self.check_number('YM15', 20-12)
        cutoff, gap = 100, 2
        allowed = [(end, known) for end, known in [(98,99),(97,99),(97,100)]
                   if end < cutoff-gap and known < cutoff]
        self.assertEqual(allowed, [(97,99)])
        self.check_number('YM16', cutoff-gap)
        weights = [F(1, 2**n) for n in range(3)]
        effective = sum(weights)**2/sum(w*w for w in weights)
        self.assertEqual(effective, F(7, 3))
        self.check_number('YM16', round(effective, 2))

    def test_ym_upgrade_and_retirement_bounds(self):
        d = 32-20-4
        self.check_number('YM17', d)
        self.assertTrue(-1 < 3 < d < 17)
        for v in (-1, 3, 17):
            self.check_number('YM17', v)
        cutoff, upper_first, upper_later = 1, 2, F('0.4')
        self.assertFalse(upper_first < cutoff)
        self.assertTrue(upper_later < cutoff)
        for v in (cutoff, upper_first, upper_later):
            self.check_number('YM18', v)



if __name__=='__main__':
    unittest.main()
