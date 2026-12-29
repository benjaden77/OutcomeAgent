"""Static contract checks and arithmetic counterexamples only. No strategy inputs or runs."""
import sys
import unittest
from fractions import Fraction
from pathlib import Path

Q = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Q))
import plan


# The pre-review topic paths are fixtures, not executable workflows.
BEFORE = {
    'HF01': 'DH01 PH09 EH03 BH08 RH06 WH05 ZH02 YH11',
    'HF02': 'DH05 PH04 EH13 BH15 RH08 WH09 ZH09 YH05',
    'HF03': 'DH07 PH11 EH17 BH10 RH08 WH14 ZH12 YH06',
    'HF04': 'DH04 PH12 EH07 BH14 RH14 WH04 ZH04 YH01',
    'MF01': 'DM02 PM08 EM01 BM08 RM08 WM04 ZM05 YM03',
    'MF02': 'DM06 PM17 EM12 BM16 RM17 WM04 ZM02 YM08',
    'MF03': 'DM05 PM17 EM01 BM18 RM02 WM02 ZM02 YM13',
    'MF04': 'DM07 PM19 EM03 BM15 RM13 WM11 ZM05 YM07',
    'MF05': 'DM08 PM19 EM12 BM19 RM12 WM15 ZM14 YM06',
    'MF06': 'DM04 PM07 EM14 BM12 RM14 WM15 ZM06 YM06',
}
MODULES = 'decision portfolio execution backtest robust paper production monitor'.split()


def index(rows):
    return {r['id']: r for r in rows}


class ReviewContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = plan.load('pipeline')
        cls.steps = index(p['stages'])
        cls.tracks = index(p['tracks'])
        cls.routes = index(plan.load('routes'))
        cls.recipes = index(plan.load('training')['recipes'])
        cls.cards = {}
        cls.modules = {}
        for module in ['labels'] + MODULES:
            data = plan.load(module)
            cls.modules[module] = index(data['cards'])
            for family in ('cards', 'common', 'gates', 'tests'):
                cls.cards.update(index(data.get(family, [])))

    def gaps(self, route, flow):
        nodes = flow.split()
        self.assertEqual(len(nodes), len(MODULES))
        rows = [self.modules[m][code] for m, code in zip(MODULES, nodes)]
        for row in rows:
            self.assertEqual(row['mode'], self.tracks[route]['mode'])
        # Portfolio enumerates both decision inputs and execution outputs.
        fields = 'decisions execution execution backtest robust paper production'.split()
        missing = []
        for j, (src, dst) in enumerate(zip(rows, rows[1:])):
            owner, referenced = (src, dst) if j == 1 else (dst, src)
            if referenced['id'] not in owner[fields[j]].split():
                missing.append(src['id'] + '→' + dst['id'])
        return missing

    def test_seventy_active_transitions(self):
        self.assertEqual(set(self.tracks), set(BEFORE))
        counts = {'hf': 0, 'mf': 0}
        for code, track in self.tracks.items():
            self.assertEqual(self.gaps(code, track['flow']), [], code)
            counts[track['mode']] += len(track['flow'].split()) - 1
        self.assertEqual(counts, {'hf': 28, 'mf': 42})

    def test_previous_gaps_remain_auditable(self):
        counts = {'hf': 0, 'mf': 0}
        for code, old_flow in BEFORE.items():
            track = self.tracks[code]
            missing = self.gaps(code, old_flow)
            self.assertEqual(track['old_links'], missing, code)
            counts[track['mode']] += len(missing)
            self.assertLessEqual(set(old_flow.split()), set((track['flow']+' '+track['related']).split()))
        self.assertEqual(counts, {'hf': 7, 'mf': 16})

    def test_route_model_target_joint_compatibility(self):
        for code, track in self.tracks.items():
            label, model = track['label'], track['model']
            dec = self.cards[track['flow'].split()[0]]
            self.assertIn(model, self.routes[code]['models'].split(), code)
            self.assertIn(model, self.cards[label]['models'].split(), code)
            self.assertIn(model, self.recipes[label]['model_ids'].split(), code)
            self.assertIn(code, self.recipes[label]['routes'].split(), code)
            self.assertIn(model, dec['models'].split(), code)
            self.assertIn(label, dec['labels'].split(), code)
            # Independent model and label membership alone is insufficient.
            compatible = [line for line in dec['model_links'].splitlines()
                          if line.split()[:1] == [model] and label in line.split()
                          and '机制对照' not in line]
            self.assertTrue(compatible, (code, model, label, dec['id']))

    def test_medium_specific_bridges(self):
        self.assertEqual(self.routes['MF02']['label_code'], 'spec')
        self.assertEqual(self.tracks['MF02']['label'], 'LM40')
        self.assertIn('失访', self.cards['LM40']['invalid'])
        self.assertEqual(self.tracks['MF04']['chain'].split()[1:5], ['LM01', 'MA', 'B03', 'DM07'])
        self.assertIn('DM07', plan.load('decision')['by_model']['B03'].split())
        self.assertIn('边际风险', self.cards['DM07']['inputs'])
        self.assertEqual(self.tracks['MF06']['model'], 'M01')
        self.assertEqual(self.tracks['MF06']['label'], 'LM21')
        self.assertIn('M07 · 机制对照', self.cards['DM04']['model_links'])
        self.assertIn('现金多头', self.steps['QM10']['logic'])

    def test_medium_point_in_time_and_target_scope(self):
        self.assertIn('不顺延', self.steps['QM02']['logic'])
        self.assertIn('LM38', self.steps['QM05']['gate'])
        self.assertIn('22', self.recipes['LM16']['external'])
        self.assertIn('排除 t 至 e', self.recipes['LM16']['fit'])
        self.assertIn('不增持', self.cards['PM17']['guard'])
        self.assertIn('不独自生成调仓量', self.cards['PM19']['guard'])

    def test_high_frequency_clocks_and_allocation(self):
        self.assertIn('B04', self.routes['HF04']['models'].split())
        self.assertEqual(self.tracks['HF04']['label'], 'LH13')
        self.assertIn('市场撮合总股数', self.cards['LH14']['meaning'])
        self.assertIn('本单分配', self.cards['DH04']['guard'])
        self.assertIn('t_effective', self.cards['LH27']['inputs'])
        self.assertIn('t_effective', self.cards['EH16']['inputs'])
        self.assertIn('t_accept', self.cards['YH05']['inputs'])
        self.assertIn('原版被替换', self.cards['YH05']['logic'])
        self.assertTrue({'label/LH22', 'label/LH23', 'label/LH30', 'label/LH34'}
                        <= set(self.steps['QH08']['refs'].split()))

    def test_high_frequency_denominators(self):
        self.assertIn('禁止按数字下标拼接', self.cards['WH12']['guard'])
        self.assertIn('部分成交也可闭合', self.steps['QH12']['logic'])
        self.assertIn('1/2', self.cards['YH05']['guard'])
        versions = [0, 30]
        self.assertEqual(Fraction(sum(v > 0 for v in versions), len(versions)), Fraction(1, 2))
        self.assertEqual(int(any(versions)), 1)
        self.assertEqual(Fraction(sum(versions), 100), Fraction(3, 10))
        self.assertNotEqual(sum(versions), 100)
        self.assertEqual(sum(versions) - 30, 0)

    def test_probability_score_and_sign(self):
        self.assertIn('BS₃', self.cards['BH08']['formula'])
        self.assertIn('上界为 2', self.cards['YH11']['inputs'])
        for k, formula in [('EH15', 'mean(yᵢ)−mean(pᵢ)'),
                           ('EM17', 'mean(yᵢ−pᵢ∣同箱)'), ('YM11', 'meanᵦ(y)−meanᵦ(p)')]:
            self.assertIn(formula, self.cards[k]['formula'])
            self.assertIn('负值表示高估', self.cards[k]['guard'])
        self.assertEqual(Fraction(1, 2)-Fraction(7, 10), Fraction(-1, 5))
        self.assertEqual(sum((p-y)**2 for p, y in zip((1,0,0), (0,0,1))), 2)

    def test_split_basis_bridge(self):
        for k in ('WM12', 'ZM17', 'YM05'):
            self.assertIn('旧单位价除 k', self.cards[k]['guard'])
        target, filled, initial, close, ratio = 100, 40, 100, 50, 2
        self.assertEqual((target-filled) * (close-initial), -3000)
        self.assertEqual((target-filled)*ratio, 120)
        self.assertEqual((target-filled)*ratio*(close-Fraction(initial, ratio)), 0)

    def test_flow_adjusted_wealth(self):
        self.assertIn('(Vₜ−Dₜ)/Vₜ₋₁', self.cards['WG06']['formula'])
        for k in ('WG06', 'WH17'):
            self.assertIn('Wₜ/maxᵤ≤ₜ Wᵤ', self.cards[k]['formula'])
            self.assertNotIn('Vₜ/maxᵤ≤ₜ Vᵤ', self.cards[k]['formula'])
        for end, flow, loss in [(60, -40, 0), (110, 20, Fraction(1, 10))]:
            wealth = Fraction(end-flow, 100)
            self.assertEqual(1-wealth/max(1, wealth), loss)

    def test_replacement_cost_gates(self):
        for prefix in ('QH', 'QM'):
            self.assertIn('扣后路径', self.steps[prefix+'13']['gate'])
            self.assertIn('YG07', self.steps[prefix+'17']['logic'])
        absolute, relative, cost = 4, 14, 6
        self.assertGreater(relative-cost, 0)
        self.assertLess(absolute-cost, 0)

    def test_exit_time_and_approval_are_distinct(self):
        f = self.cards['WH17']['formula']
        self.assertIn('模拟最终出口时刻∈I锁', f)
        self.assertIn('核准时刻∈I锁', f)
        self.assertIn('故障至隔离=t₂−t₀', self.cards['WG08']['formula'])
        lock, resume = 10, 20
        for approved, exited, violation in [(9,11,True), (9,9,False), (9,10,True), (20,20,False)]:
            self.assertEqual(lock <= exited < resume, violation)
            if approved == 9 and exited == 11:
                self.assertFalse(lock <= approved < resume)

    def test_authorization_interval_and_command_identity(self):
        self.assertIn('时钟下界≥有效起点', self.cards['ZC01']['formula'])
        self.assertIn('时钟上界<有效截止', self.cards['ZC01']['formula'])
        self.assertIn('逻辑子单,操作,指令修订号', self.cards['ZK05']['inputs'])
        self.assertIn('ZK05', self.cards['ZC03']['inputs'])
        start, end = 100, 200
        for low, high, allowed in [(99,101,False), (100,199,True), (198,200,False)]:
            self.assertEqual(start <= low and high < end, allowed)


    def test_review_queries(self):
        overview = plan.build('pipeline','review')
        self.assertEqual(overview['count'],24)
        for suffix,prefix in [('hf','AH'), ('mf','AM'), ('shared','AC')]:
            section = plan.build('pipeline','review-'+suffix)
            self.assertEqual(section['count'],8)
            for n,row in enumerate(section['items'],1):
                self.assertEqual(row['id'],prefix+str(n).zfill(2))
                self.assertTrue(all(row[k] for k in ('finding','rule','test','need','steps','refs')))
                query = plan.build('pipeline',row['id'].lower())
                self.assertEqual(query['review'],row)
                self.assertEqual([r['id'] for r in query['methods']],row['refs'].split())
                for key in row['steps'].split():
                    self.assertIn(row['id'],self.steps[key]['audit_ids'].split())

    def test_review_parity(self):
        import json
        audit = plan.build('pipeline','review')['items']
        text = (Q/'PIPELINE.md').read_text(encoding='utf-8')
        web = json.JSONDecoder().raw_decode((Q/'methods.html').read_text(encoding='utf-8').split('const D=',1)[1])[0]
        self.assertEqual(web['ipAudit'],audit)
        for item in audit:
            for col in ('finding','rule','test','need'):
                self.assertIn(item[col],text)
        self.assertTrue(all(r['audit_ids'] for r in self.steps.values()))
        self.assertIn('L(p^*)>h_p',text)
        self.assertNotIn('L(p)>h_p',text)

    def test_same_probability_and_return_sign(self):
        self.assertIn('mean(yᵢ)−mean(pᵢ)',self.cards['EH15']['formula'])
        self.assertIn('mean(yᵢ−pᵢ',self.cards['EM17']['formula'])
        self.assertIn('meanᵦ(y)−meanᵦ(p)',self.cards['YM11']['formula'])
        self.assertIn('r−μ',self.cards['YM11']['formula'])
        self.assertIn('r−μ',self.cards['WM14']['formula'])

    def test_counterexamples_for_metrics(self):
        self.assertEqual(sum(x*x for x in (2,3,-5)),38)
        self.assertEqual((10-5)**2,25)
        self.assertEqual((3-1,3-4),(2,-1))
        self.assertEqual((4-6,14-6),(-2,8))
        self.assertEqual(100*2-40*2,120)
        self.assertEqual((30-30,30==100),(0,False))


    def test_frequency_specific_fields(self):
        for num in ['02','08']:
            hf,mf=self.steps['QH'+num],self.steps['QM'+num]
            self.assertEqual(hf['fields'],mf['fields'])
            self.assertNotEqual(hf['extension'],mf['extension'])
            for r in (hf,mf):
                self.assertIn(r['extension'],r['output'])


if __name__ == '__main__':
    unittest.main()
