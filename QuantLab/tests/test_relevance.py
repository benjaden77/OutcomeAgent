"""All input rows and labels are generated in memory."""
from pathlib import Path
import sys
import unittest
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import relevance as rel


def panel(n=160, width=8):
    rng = np.random.default_rng(69)
    t = pd.date_range('2021-02-01 09:10', periods=n, freq='s', tz='Asia/Taipei').repeat(width)
    z = rng.normal(size=len(t))
    return pd.DataFrame(dict(market='TW', symbol=np.tile([f'X{i}' for i in range(width)], n),
        session='a', ts=t, available_at=t + pd.Timedelta('1ms'),
        target=z, x=-z+.4*rng.normal(size=len(z)), empty=np.nan,
        constant=1., noise=rng.normal(size=len(z))))


class TestRelevance(unittest.TestCase):
    def test_by_family(self):
        p = [0.05, np.nan, .001, .05]
        h = 1+1/2+1/3+1/4
        np.testing.assert_allclose(rel.adjust_by(p), [h*4*.05/3, 1, h*4*.001, h*4*.05/3])
        with self.assertRaises(ValueError):
            rel.adjust_by([-.1,1])

    def test_pairwise_ties_and_group_clock(self):
        d = panel(2, 12)
        d['x'] = np.tile([1,2,2,4,4,np.nan,8,8,8,6,6,6],2)
        d.loc[d.symbol.isin(['X6','X7','X8','X9','X10','X11']), 'available_at'] += pd.Timedelta('1ms')
        d.loc[1, 'target'] = np.nan
        r = rel.evaluate(d,['x'],'mf',1,499,0).iloc[0]
        explicit = []
        for _, g in d.groupby('ts'):
            parts=[]
            for _, sub in g.groupby('available_at'):
                sub = sub[['x','target']].dropna()
                if len(sub)>=5:
                    parts.append(sub.x.rank().corr(sub.target.rank()))
            explicit.append(np.mean(parts))
        self.assertAlmostEqual(r.effect, np.mean(explicit))
        self.assertEqual(r.status, 'insufficient_blocks')
        self.assertEqual(r.p,1.)
        self.assertTrue(pd.isna(r.ci_lo))

    def test_negative_and_common_draws(self):
        d = panel()
        d['copy_of_x'] = d.x
        keys=['x','copy_of_x','constant','empty','noise']
        result = rel.evaluate(d,keys,'mf',10,499,9)
        pd.testing.assert_frame_equal(result,rel.evaluate(d.sample(frac=1,random_state=123),keys,'mf',10,499,9))
        r = result.set_index('key')
        pd.testing.assert_series_equal(r.loc['x'],r.loc['copy_of_x'],check_names=False)
        self.assertEqual(r.loc['x','status'],'ok')
        self.assertEqual(r.loc['x','n_eff'],16)
        self.assertLess(r.loc['x','ci_hi'],0)
        self.assertLess(r.loc['x','q'],.05)
        self.assertEqual(r.loc['empty','status'],'no_pairs')
        self.assertEqual(r.loc['constant','status'],'constant')
        self.assertEqual(r.loc['empty','q'],1.)
        self.assertEqual(r.loc['constant','p'],1.)

    def test_invalid_and_degenerate(self):
        d=panel()
        d['perfect']=d.target
        self.assertEqual(rel.evaluate(d,['perfect'],'mf',10,499,3).status.iat[0],'degenerate')
        for keys, frame in ((['x','x'],d),(['target'],d),(['x'],pd.concat([d,d])),
                            (['x'],d.assign(available_at=d.ts-pd.Timedelta(seconds=1))),
                            (['x'],d.assign(x=np.inf)),(['x'],d.assign(ts=d.ts.dt.tz_localize(None)))):
            with self.assertRaises(ValueError): rel.evaluate(frame,keys,'mf',10,499,0)
        self.assertEqual(rel.evaluate(d,['x'],'mf',10,100,1).status.iat[0],'few_draws')

    def test_hf_rows_share_one_grid_and_no_day_crossing(self):
        d=panel(36,2)
        d['target']=(np.arange(len(d)) // 2)%3
        d['x']=d.target
        d.loc[d.symbol=='X1','x'] *= -1.
        d.loc[36:, ['ts','available_at']] += pd.Timedelta('1d')
        # Two distinct dates with 18 unique timestamps each. Block length 10
        # yields two full + two short blocks. Each symbol has opposite IC.
        r=rel.evaluate(d,['x'],'hf',10,499,0).iloc[0]
        self.assertEqual(r.n_eff,2)
        self.assertEqual(r.n_units,4)
        self.assertAlmostEqual(r.effect,0.)
        d['session'] = (np.arange(len(d)) // 8).astype(str)
        self.assertEqual(rel.evaluate(d,['x'],'hf',10,499,0).status.iat[0], 'no_valid_groups')
        with self.assertRaises(ValueError): rel.evaluate(d.assign(target=4),['x'],'hf',10,499,0)

    def test_hf_move_and_bootstrap(self):
        d=panel(256,1)
        d['target']=np.digitize(d.target,[-.5,.5])
        d['movement']=(d.target!=1).astype(float)
        r=rel.evaluate(d,['x','movement','empty'],'hf',16,499,2).set_index('key')
        self.assertLess(r.loc['x','effect'], -.55)
        self.assertEqual(r.loc['x','status'],'ok')
        self.assertAlmostEqual(r.loc['movement','move_effect'], 1.)
        self.assertEqual(r.loc['empty','status'],'no_pairs')

if __name__=='__main__':unittest.main()
