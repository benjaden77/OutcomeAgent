"""Read-only checks for the research handoffs and document registry. No market inputs."""
import csv
import json
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

Q = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Q))
import plan


def ids(rows):
    return [row['id'] for row in rows]


def steps(prefix, numbers):
    return [f'{prefix}{n:02d}' for n in numbers]


class PipelineDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = plan.load('pipeline')
        cls.cards = {r['id']: r for r in cls.d['stages']}
        cls.roles = {r['id']: r for r in cls.d['roles']}
        cls.tracks = {r['id']: r for r in cls.d['tracks']}
        cls.index = cls.d['index']
        payload = (Q / 'methods.html').read_text('utf-8').split('const D=', 1)[1]
        cls.web = json.JSONDecoder().raw_decode(payload)[0]
        cls.cmd = [sys.executable, '-I', '-B', '-S', str(Q / 'plan.py'), 'pipeline']

    def test_registry(self):
        self.assertIn('pipeline', plan.build('list'))
        self.assertTrue(self.d['scope'] and self.d['guide'])
        overview = plan.build('pipeline')
        self.assertEqual(overview['count'], 36)
        self.assertEqual(ids(overview['stages']), ids(self.d['stages']))
        self.assertEqual(ids(overview['stages']), list(self.cards))
        for field, size in [('roles', 6), ('tracks', 10), ('faults', 17)]:
            out = plan.build('pipeline', field)
            self.assertEqual(out['count'], size)
            self.assertEqual(out['items'], self.d[field])
            self.assertEqual(len(set(ids(out['items']))), size)
        for mode, prefix, routes in [('hf', 'QH', 4), ('mf', 'QM', 6)]:
            out = plan.build('pipeline', mode)
            self.assertEqual(out['count'], 18)
            self.assertEqual(ids(out['stages']), steps(prefix, range(1, 19)))
            self.assertEqual(out['routes'], steps(mode.upper(), range(1, routes+1)))
            self.assertEqual(out['roles'], list(self.roles))
            self.assertEqual(out['faults'], steps('QF', range(1, 18)))

    def test_contracts(self):
        for k, r in self.cards.items():
            for field in ('name topic group inputs goal logic output artifact fields gate '
                          'fail retry transition example refs lead review').split():
                self.assertTrue(r[field].strip(), (k, field))
            peer = self.cards[r['peer']]
            self.assertEqual(peer['peer'], k)
            self.assertNotEqual(peer['mode'], r['mode'])
            self.assertEqual(peer['id'][2:], k[2:])
            self.assertEqual(peer['artifact'], r['artifact'])
            self.assertEqual(peer['fields'], r['fields'])
            self.assertNotEqual(peer['logic'], r['logic'])
            out = plan.build('pipeline', k.lower())
            self.assertEqual(r, out['stage'])
            self.assertEqual(ids(out['requires']), r['pre'].split())
            self.assertEqual(ids(out['next_review']), r['next'].split())
            self.assertEqual(out['fallback']['id'], r['retry'])
            self.assertEqual(self.cards[r['retry']]['mode'], r['mode'])
            self.assertLessEqual(int(r['retry'][2:]), int(k[2:]))

    def test_forward_graph(self):
        # Requirements are an acyclic contract graph. Feedback is a separate version.
        for prefix, mode in [('QH', 'hf'), ('QM', 'mf')]:
            seen = set()
            for n in range(1, 19):
                k = f'{prefix}{n:02d}'
                r = self.cards[k]
                self.assertEqual(r['mode'], mode)
                pre = r['pre'].split()
                self.assertLessEqual(set(pre), seen)
                self.assertEqual(len(set(pre)), len(pre))
                self.assertEqual(bool(pre), n != 1)
                nxt = {3:[4, 5], 4:[6], 16:[17, 18], 17:[], 18:[]}.get(n, [n+1])
                self.assertEqual(r['next'].split(), steps(prefix, nxt))
                for child in r['next'].split():
                    self.assertIn(k, self.cards[child]['pre'].split())
                seen.add(k)
            self.assertNotIn(prefix+'04', self.cards[prefix+'05']['pre'].split())
            self.assertLessEqual(set(steps(prefix, (4, 5))), set(self.cards[prefix+'06']['pre'].split()))
            self.assertLessEqual(set(steps(prefix, (9, 10, 11))), set(self.cards[prefix+'12']['pre'].split()))
            self.assertNotIn(prefix+'17', self.cards[prefix+'18']['pre'].split())

    def test_invalidation_closure(self):
        direct = {k: {i for i, r in self.cards.items() if k in r['pre'].split()} for k in self.cards}
        for k, r in self.cards.items():
            self.assertCountEqual(r['uses'].split(), direct[k])
            todo = list(direct[k])
            downstream = set()
            while todo:
                key = todo.pop()
                if key not in downstream:
                    downstream.add(key)
                    todo.extend(direct[key])
            self.assertNotIn(k, downstream)
            self.assertCountEqual(r['affected'].split(), downstream, k)

    def test_roles_and_independence(self):
        self.assertEqual(set(self.roles), {'quant_' + name for name in
            ('data', 'selection', 'fundamentals', 'events', 'risk', 'attribution')})
        assignments = ('lead', 'review', 'consult', 'optional')
        for k, r in self.cards.items():
            people = [p for duty in assignments for p in r[duty].split()]
            self.assertLessEqual(set(people), set(self.roles))
            self.assertEqual(len(set(people)), len(people), k)
            self.assertEqual(r['owner_name'], self.roles[r['lead']]['name'])
            self.assertEqual(r['review_name'], self.roles[r['review']]['name'])
        for key, r in self.roles.items():
            for f in 'name mission inputs hf mf output check boundary example'.split():
                self.assertTrue(r[f].strip(), (key, f))
            out = plan.build('pipeline', key)
            self.assertEqual(out['role'], r)
            for field in assignments:
                expected = [k for k, s in self.cards.items() if key in s[field].split()]
                self.assertEqual(r[field].split(), expected)
                self.assertEqual(ids(out['work'][field]), expected)

    def test_fault_roles_and_evidence(self):
        for f in self.d['faults']:
            key = f['id']
            for field in 'name group inspect action accept refs'.split():
                self.assertTrue(f[field].strip(), (key, field))
            roots = [f"{p}{f['root']:02d}" for p in ('QH','QM')]
            self.assertEqual(f['route'].split(), roots)
            self.assertEqual(f['trigger'].split(), [f"{p}{f['stage']:02d}" for p in ('QH','QM')])
            self.assertEqual(set(f['owner'].split()), {self.cards[k]['lead'] for k in roots})
            self.assertEqual(set(f['review'].split()), {self.cards[k]['review'] for k in roots})
            got = plan.build('pipeline', key)
            self.assertEqual(got['fault'], f)
            self.assertEqual(ids(got['repair']), roots)
            self.assertEqual(got['methods'], [self.index[i] for i in f['refs'].split()])
        for k, r in self.cards.items():
            rel = [f['id'] for f in self.d['faults'] if k in (f['route']+' '+f['trigger']).split()]
            self.assertCountEqual(r['faults'].split(), rel, k)

    def test_diagnostic_routing(self):
        # Missing evidence, no opportunities, no intent, veto, rejection, no fill,
        # report mismatch, spent holdout, hard protection, exhausted budget.
        expected = {1:2, 2:3, 7:9, 8:10, 9:11, 10:11, 11:12, 13:13, 15:15, 17:17}
        for code, root in expected.items():
            out = plan.build('pipeline', f'QF{code:02d}')
            self.assertEqual(ids(out['repair']), [f'QH{root:02d}', f'QM{root:02d}'])
        self.assertEqual(len({f['action'] for f in self.d['faults']}), 17)

    def test_route_bridges(self):
        routes = {r['id']: r for r in plan.load('routes')}
        labels = {r['id']: r for r in plan.load('labels')['cards']}
        training = {r['id']: r for r in plan.load('training')['recipes']}
        decisions = {r['id']: r for r in plan.load('decision')['cards']}
        self.assertEqual(set(self.tracks), set(routes))
        for k, r in self.tracks.items():
            chain = r['chain'].split()
            self.assertEqual(chain, [k, r['label'], r['split'], r['model']] + r['flow'].split())
            self.assertEqual([self.index[i]['module'] for i in chain],
                'route label training model decision portfolio execution backtest robust paper production monitor'.split())
            self.assertEqual(routes[k]['mode'], r['mode'])
            for i in chain + r['columns'].split():
                self.assertIn(self.index[i]['mode'], (r['mode'], '双频'), (k, i))
            target, recipe = labels[r['label']], training[r['label']]
            self.assertIn(k, target['related_routes'].split())
            self.assertIn(r['model'], recipe['model_ids'].split())
            self.assertIn(r['label'], decisions[chain[4]]['labels'].split())
            self.assertEqual(r['split'], recipe['split'])
            self.assertEqual(r['first'], recipe['first'])
            self.assertEqual(r['clock'], target['clock'])
            self.assertEqual(r['known'], target['known'])
            self.assertEqual(r['stop'], routes[k]['stop'])
            out = plan.build('pipeline', k)
            self.assertEqual(out['track'], r)
            self.assertEqual(ids(out['methods']), chain)
            self.assertEqual(ids(out['skeleton']), [i for i, s in self.cards.items() if s['mode'] == r['mode']])
            self.assertEqual(ids(out['skeleton']), r['stages'].split())

    def test_primary_examples(self):
        self.assertEqual(self.tracks['HF02']['chain'].split()[1:4], ['LH21', 'HC', 'H09'])
        self.assertEqual(self.tracks['MF03']['chain'].split()[1:4], ['LM39', 'MD', 'M09'])
        self.assertEqual(self.tracks['MF03']['first'], 'B03')
        self.assertFalse(self.tracks['HF04']['columns'])

    def test_extra_recipe_links(self):
        for k, r in self.tracks.items():
            expected = set((r['first']+' '+r['columns']+' '+r['additional']+' FS01 FS02 FS03 FS04 FS05 FS06').split())
            self.assertCountEqual(r['related'].split(), expected)
            self.assertCountEqual(ids(plan.build('pipeline', k)['support']), expected)
            for code in expected:
                self.assertIn(k, self.index[code]['tracks'].split())
                self.assertIn(self.index[code]['mode'], (r['mode'], '双频'))
        self.assertIn('MF03', self.index['B03']['tracks'].split())
        self.assertIn('HF04', self.index['LH14']['tracks'].split())
        self.assertIn('MF03', self.index['M10']['tracks'].split())

    def test_method_coverage(self):
        self.assertEqual(len(self.index), 885)
        self.assertEqual(len({k.casefold() for k in self.index}), 885)
        self.assertEqual(Counter(i['module'] for i in self.index.values()), {
            'route':10, 'feature':184, 'label':66, 'model':37, 'screen':6, 'training':14,
            'decision':51, 'portfolio':66, 'execution':63, 'backtest':78, 'robust':78,
            'paper':74, 'production':78, 'monitor':80})
        for tab in {i['tab'] for i in self.index.values()}:
            expected = [r.get('id') or r['key'] for r in self.web[tab]]
            self.assertCountEqual([k for k, i in self.index.items() if i['tab'] == tab], expected)

    def test_reverse_links(self):
        for k, r in self.cards.items():
            self.assertCountEqual(r['index'].split(), [i for i, x in self.index.items() if k in x['steps'].split()])
        for k, item in self.index.items():
            self.assertTrue(item['steps'].strip(), k)
            self.assertEqual(item['id'], k)
            for s in item['steps'].split():
                self.assertIn(item['mode'], (self.cards[s]['mode'], '双频'))
            direct = [i for i, r in self.cards.items() if k in [p.split('/')[1] for p in r['refs'].split()]]
            related = [i for i, r in self.tracks.items() if k in (r['chain']+' '+r['related']).split()]
            self.assertCountEqual(item['direct'].split(), direct, k)
            self.assertCountEqual(item['tracks'].split(), related, k)

    def test_all_original_and_pipeline_queries(self):
        fields = {'route':'plan', 'model':'model', 'label':'label', 'feature':'feature', 'screen':'design'}
        for k, item in self.index.items():
            module = item['module']
            result = plan.build(module, k)
            field = 'split' if item['tab']=='schedule' else 'protocol' if item['tab']=='protocol' else fields.get(module,'card')
            row = result[field]
            self.assertEqual(row.get('id') or row['key'], k)
            entry = plan.build('pipeline', k)
            if k in self.tracks:
                self.assertEqual(entry['methods'][0], item)
            else:
                self.assertEqual(entry['method'], item)
                self.assertEqual(ids(entry['stages']), item['steps'].split())
                self.assertEqual(ids(entry['direct']), item['direct'].split())

    def test_stage_query_examples(self):
        for k, r in self.cards.items():
            out = plan.build('pipeline', k)
            expected = []
            for pair in r['refs'].split():
                module, method = pair.split('/')
                self.assertTrue(plan.build(module, method), (k, pair))
                self.assertIn(self.index[method]['mode'], (r['mode'], '双频'))
                expected.append(f'python3 -I -B plan.py {module} {method}')
            self.assertEqual(out['queries'], expected)

    def test_web_payload(self):
        for key, tab in [('stages','pipeline'), ('tracks','ipTracks'), ('roles','ipPeople'), ('faults','ipFaults')]:
            self.assertEqual(self.web[tab], self.d[key])
        self.assertEqual(self.web['ipIndex'], [dict(i, group=i['module']) for i in self.index.values()])

    def test_csv(self):
        with (Q / 'pipeline.csv').open(encoding='utf-8-sig', newline='') as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual(ids(rows), list(self.cards))
        for row in rows:
            self.assertLessEqual(set('id mode pre inputs output gate lead review next fail retry affected'.split()), set(row))
            for field, value in row.items():
                self.assertEqual(value, self.cards[row['id']][field])
                self.assertFalse(value.lstrip().startswith(('=', '+', '-', '@')))

    def test_cli(self):
        self.assertEqual(json.loads(subprocess.check_output(self.cmd)), plan.build('pipeline'))
        for query in ('hf', 'mf', 'QH12', 'QM04', 'HF02', 'MF03', 'quant_risk', 'QF10', 'LM39', 'hf_ofi_l1'):
            self.assertEqual(json.loads(subprocess.check_output(self.cmd + [query])), plan.build('pipeline', query))

    def test_invalid_queries(self):
        for key in ('QH19', 'QM00', 'QF18', 'quant_unknown', '../private', 'run-strategy'):
            with self.assertRaises(KeyError):
                plan.build('pipeline', key)
            self.assertEqual(subprocess.run(self.cmd + [key], capture_output=True).returncode, 2)


if __name__ == '__main__':
    unittest.main()
