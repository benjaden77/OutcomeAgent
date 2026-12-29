"""Artificial panels only, including deliberately substitutable signals."""
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contribution import compare, _mappings


def toy(mode="mf", count=6):
    base = pd.date_range('2025-01-02T09:00:00Z', periods=90, freq='s').repeat(count)
    rng = np.random.default_rng(491)
    signal = rng.standard_normal(len(base))
    target = signal if mode == 'mf' else np.digitize(signal, [-.4, .4])
    data = pd.DataFrame(dict(market='TEST', symbol=np.tile(np.arange(count), 90),
                             ts=base, available_at=base, label_end=base+pd.Timedelta(seconds=2),
                             target=target, session='A', x=signal, copy=signal,
                             noise=rng.normal(size=len(base))))
    return data.iloc[:55*count].copy(), data.iloc[60*count:].copy()


class Contribution(unittest.TestCase):
    def test_substitutes_and_pairing(self):
        train, test = toy()
        scores, paired = compare(train, test, ['x', 'copy', 'noise'], 'mf',
                                 groups={'joint': ['x', 'copy']})
        frame = scores.set_index('key')
        self.assertLess(abs(frame.loc['x','drop_gain']), .05)
        self.assertGreater(frame.loc['joint','drop_gain'], .5)
        self.assertGreater(frame.loc['joint','rank_gain'], .5)
        self.assertGreater(frame.loc['joint','perm_gain'], .6)
        self.assertLess(abs(frame.loc['noise','perm_gain']), .02)
        self.assertEqual(frame.loc['joint','kind'], 'group')
        self.assertEqual(len(paired), 4*30)
        self.assertFalse(paired.duplicated(['key', 'ts']).any())
        for key, members in paired.groupby('key'):
            for metric in ['drop_gain','perm_gain','rank_gain']:
                self.assertAlmostEqual(frame.loc[key,metric], members[metric].mean())

    def test_mapping_constraints(self):
        _,te = toy('hf',count=2)
        te.loc[te.index[30:],'session'] = 'B'
        te=te.reset_index(drop=True)
        ok, picks = _mappings(te,'hf',4,5,12)
        self.assertEqual(ok.sum(), 4*12)
        for ix in picks:
            self.assertEqual(sorted(ix.tolist()),list(range(len(te))))
            np.testing.assert_array_equal(te.symbol,te.symbol.to_numpy()[ix])
            np.testing.assert_array_equal(te.session,te.session.to_numpy()[ix])
            np.testing.assert_array_equal(np.flatnonzero(~ok),ix[~ok])
            for idx in te.groupby(['symbol','session']).indices.values():
                by_block=ix[idx[:12]].reshape(3,4)
                np.testing.assert_array_equal(np.diff(by_block), np.full((3,3),2))
        te.loc[0,'available_at'] += pd.Timedelta(milliseconds=10)
        ok, picks = _mappings(te,'mf',4,5,12)
        self.assertFalse(ok[0])
        self.assertFalse(ok[1])
        for ix in picks:
            np.testing.assert_array_equal(te.ts,te.ts.to_numpy()[ix])
            np.testing.assert_array_equal(te.available_at,te.available_at.to_numpy()[ix])

    def test_no_permutation_does_not_imply_zero(self):
        tr,te=toy('mf',count=1)
        score,pairs=compare(tr,te,['x'],'mf')
        self.assertEqual(score.reference.iloc[0],'prior')
        self.assertGreater(score.drop_gain.iloc[0],0.)
        self.assertTrue(pairs.rank_gain.isna().all() and pairs.perm_gain.isna().all())
        self.assertEqual(score.perm_status.iloc[0],'no_exchangeable_rows')
        tr,te=toy('hf')
        score,pairs=compare(tr,te,['x'],'hf',block=16)
        self.assertTrue(pairs.perm_gain.isna().all())
        self.assertGreater(score.drop_gain.iloc[0],0.)

    def test_missing_and_invalid(self):
        tr,te=toy('hf')
        score,pairs = compare(tr.assign(target=0),te,['x'],'hf')
        self.assertEqual(score.status.iloc[0],'missing_train_class')
        self.assertTrue(pairs.drop_gain.isna().all())
        score,_=compare(tr.assign(copy=np.nan),te,['x','copy'],'hf')
        self.assertEqual(score.status.iloc[1],'unavailable_in_train')
        score,_=compare(tr,te.assign(copy=np.nan),['x','copy'],'hf')
        self.assertEqual(score.status.iloc[1],'unavailable_in_test')
        with self.assertRaises(ValueError):
            compare(tr.assign(label_end=te.available_at.min()),te,['x'],'hf')
        with self.assertRaises(ValueError):
            compare(tr,te.assign(market='ANOTHER'),['x'],'hf')
        with self.assertRaises(ValueError):
            compare(tr,te,['x'],'hf', groups={'x':['x']})
        with self.assertRaises(ValueError):
            compare(tr,te,['target'],'hf')
        with self.assertRaises(ValueError):
            compare(tr,te,['x'],'hf', repeats=0)
        with self.assertRaises(ValueError):
            compare(tr.assign(ts=tr.ts.dt.tz_localize(None)),te,['x'],'hf')

    def test_deterministic_and_models(self):
        tr,te=toy('hf')
        args=dict(keys=['x','noise'], mode='hf', repeats=2,seed=10,block=4)
        scores,pairs=compare(tr,te,**args)
        other,rows=compare(tr.sample(frac=1,random_state=7),
                           te.sample(frac=1,random_state=1),**args)
        pd.testing.assert_frame_equal(scores,other)
        pd.testing.assert_frame_equal(pairs,rows)
        self.assertGreater(scores.perm_gain.iloc[0],.5)
        self.assertTrue(pairs['perm_gain'].tail(2).isna().all())
        for model in ['hist','extra']:
            scores,_=compare(tr,te,model=model,**args)
            self.assertTrue(np.isfinite(scores.drop_gain).all())
            self.assertGreater(scores.drop_gain.iloc[0],0.)
            self.assertTrue(scores.rank_gain.isna().all())


if __name__ == '__main__':
    unittest.main()
