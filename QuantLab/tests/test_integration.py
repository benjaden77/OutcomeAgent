"""End-to-end research invariants on deterministic, generated fixtures only."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
import engine
import learn
import numpy as np
import pandas as pd


def example(mode, n=40, symbols=1):
    d = run.sample(mode)
    return d[d.symbol.isin(d.symbol.unique()[:symbols])].groupby(
        'symbol', sort=False).head(n).reset_index(drop=True)


def quotes(mids):
    d = example("hf", len(mids))
    for i in range(1, 6):
        d[f'ask{i}'] = np.asarray(mids) + i * .05
        d[f'bid{i}'] = np.asarray(mids) - i * .05
    return d


class LabIntegration(unittest.TestCase):
    def test_mf_exact_excess_and_label_clocks(self):
        d = example("mf", 15, 3)
        d["available_at"] += pd.Timedelta(seconds=3)
        # Inputs may arrive as shuffled CSV rows.
        y = engine.labels(d.sample(frac=1, random_state=77), 'mf', horizon=3)
        for symbol, rows in d.groupby('symbol'):
            rows = rows.reset_index(drop=True)
            labels = y[y.symbol == symbol].reset_index(drop=True)
            self.assertEqual(labels.target.isna().sum(), 4)
            for t in range(len(labels) - 4):
                start, finish = rows.iloc[t+1], rows.iloc[t+4]
                expected = finish.close/start.close - finish.benchmark/start.benchmark
                self.assertAlmostEqual(labels.target[t], expected)
                self.assertEqual(labels.label_end[t], finish.available_at)
                self.assertEqual(labels.outcome_at[t], finish.ts)
            self.assertTrue(labels.tail(4)[['label_end','outcome_at']].isna().all().all())

    def test_hf_exact_three_classes_and_label_clocks(self):
        d = quotes([100, 100, 100.02, 99.98, 100.02, 99.975])
        d['available_at'] += pd.Timedelta(milliseconds=20)
        y = engine.labels(d,'hf',horizon=2,band_bp=1)
        np.testing.assert_equal(y.target.to_numpy(), np.array([2.,0.,1.,1.,np.nan,np.nan]))
        self.assertEqual(y.outcome_at.iat[2], d.ts.iat[4])
        self.assertEqual(y.label_end.iat[2], d.available_at.iat[4])

    def test_exact_deadband_endpoints_are_neutral(self):
        for move in [-.01,.01]:
            y = engine.labels(quotes([100,100+move]),'hf',horizon=1,band_bp=1)
            self.assertEqual(y.target.iat[0], 1.)
        for move, expected in [(-.01000001,0.),(.01000001,2.)]:
            y = engine.labels(quotes([100,100+move]),'hf',horizon=1,band_bp=1)
            self.assertEqual(y.target.iat[0], expected)

    def test_expired_before_prediction_or_entry(self):
        for mode, wait in [('mf','1min'),('hf','2s')]:
            with self.subTest(mode=mode):
                d = example(mode,10)
                d['available_at'] += pd.Timedelta(wait)
                y = engine.labels(d,mode,horizon=2)
                self.assertTrue(y[['target','label_end','outcome_at']].isna().all().all())
                d['available_at'] -= pd.Timedelta(microseconds=1)
                self.assertTrue(engine.labels(d,mode,2).target.iloc[:5].notna().all())

    def test_group_boundaries_features_and_labels(self):
        for mode, lag, key in [('mf',4,'mf_return_1'),('hf',3,'hf_mid_velocity')]:
            with self.subTest(mode=mode):
                d = example(mode, 32)
                d.loc[16:,'session'] = 'B'
                other = d.assign(symbol='OTHER')
                raw = pd.concat([d,other],ignore_index=True).sample(frac=1,random_state=9)
                x, _ = engine.feature_set(raw,mode)
                y = engine.labels(raw,mode,3)
                pd.testing.assert_frame_equal(x[engine.META],y[engine.META])
                self.assertTrue(x.groupby(engine.GROUP).head(1)[key].isna().all())
                self.assertTrue(x.groupby(engine.GROUP).nth(1)[key].notna().all())
                self.assertTrue(y.groupby(engine.GROUP).tail(lag).target.isna().all())
                self.assertEqual(y.target.notna().sum(), 4*(16-lag))
                d.loc[24:,'session'] = 'demo'
                with self.assertRaises(ValueError):
                    engine.validate(d,mode)

    def test_no_future_dependence_and_metadata_contract(self):
        for mode in ['mf','hf']:
            with self.subTest(mode=mode):
                raw = example(mode,43)
                x, registry = engine.feature_set(raw,mode)
                self.assertEqual(list(registry.columns),engine.CAT)
                self.assertTrue(registry.key.is_unique)
                self.assertFalse(registry.isna().any().any())
                self.assertEqual(engine.META + registry.key.tolist(),list(x.columns))
                self.assertTrue(set(run.CORE[mode]) <= set(registry.key))
                self.assertFalse(set(x) & {'target','label_end','outcome_at'})
                short, info = engine.feature_set(raw.iloc[:28],mode)
                pd.testing.assert_frame_equal(info,registry)
                pd.testing.assert_frame_equal(x.iloc[:28],short,check_exact=False,atol=1e-11,rtol=1e-10)
                if mode=='mf':
                    self.assertTrue(x.filter(regex='^ctx_').isna().all().all())
                with self.assertRaises(ValueError):
                    run.select('target',mode,registry.key.tolist())
                with self.assertRaises(ValueError):
                    run.select(','.join([registry.key.iloc[0]]*2),mode,registry.key.tolist())

    def test_cross_section_ties_and_stale_quotes(self):
        one = example('mf',5)
        d = pd.concat([one.assign(symbol=f'X{i}') for i in range(6)],ignore_index=True)
        # One lagging instrument at index 2, two at index 3.
        lag = (d.symbol.eq('X5') & d.ts.eq(one.ts.iat[2])) | (
            d.symbol.isin(['X4','X5']) & d.ts.eq(one.ts.iat[3]))
        d.loc[lag,'available_at'] += pd.Timedelta(seconds=2)
        x, _ = engine.feature_set(d,'mf')
        self.assertTrue(x.loc[x.ts.eq(one.ts.iat[1]),'xs_return_1'].eq(.5).all())
        this = x[x.ts.eq(one.ts.iat[2])].xs_return_1
        self.assertEqual(this.isna().sum(),1)
        self.assertTrue(this.dropna().eq(.5).all())
        self.assertTrue(x.loc[x.ts.eq(one.ts.iat[3]),'xs_return_1'].isna().all())

    def test_reject_unavailable_context_before_modeling(self):
        d = example('mf', 10)
        d['revenue'] = 100
        with self.assertRaises(ValueError):
            engine.validate(d,'mf')
        d['fund_at'] = d.available_at + pd.Timedelta(seconds=1)
        with self.assertRaises(ValueError):
            engine.validate(d,'mf')
        with self.assertRaises(ValueError):
            engine.feature_set(d,'mf')

    def test_invalid_inputs(self):
        d = example('mf', 10)
        for bad in [d.assign(ts='2020-01-01 00:00:00'),
                    d.assign(available_at=d.ts-pd.Timedelta(seconds=1)),
                    d.assign(target=0.), d.assign(label_end=d.ts),
                    d.assign(high=d.low*.9),d.assign(buy_qty=d.volume+1000),
                    d.assign(turnover=d.high*d.volume*2),pd.concat([d,d])]:
            with self.assertRaises(ValueError):
                engine.validate(bad,'mf')
        with self.assertRaises(ValueError):
            engine.labels(d.drop(columns=['benchmark']),'mf')
        h=example('hf', 10)
        with self.assertRaises(ValueError):
            engine.validate(h.assign(bid1=h.ask1),'hf')
        h.loc[5:,'ts'] += pd.Timedelta(days=1)
        with self.assertRaises(ValueError):
            engine.validate(h.assign(available_at=h.ts),'hf')

    def test_model_clock_purges_correlated_panel(self):
        raw=example('mf',60,3)
        x,_=engine.feature_set(raw,'mf')
        y=engine.labels(raw,'mf',horizon=2)
        xy=x.merge(y,on=engine.META,validate='one_to_one')
        with self.assertRaises(ValueError):
            learn.run(xy,['outcome_at'],'mf',models=['naive'],folds=2)
        report,pred=learn.run(xy,['mf_return_1'],'mf',models=['naive'],folds=2)
        self.assertFalse(pred.empty)
        self.assertTrue(pred.groupby('available_at').size().eq(3).all())
        self.assertEqual(pred.groupby('available_at').fold.nunique().max(),1)
        for row in report['folds']:
            start=pd.Timestamp(row['test_start'])
            self.assertLess(pd.Timestamp(row['train_max_label_end']),start)
            self.assertEqual(row['purged_n'],3*3)
            train=xy[(xy.label_end<start)&xy.mf_return_1.notna()]
            test=pred[pred.fold==row['fold']]
            np.testing.assert_allclose(test.prediction,train.target.mean(),atol=1e-14)


if __name__ == '__main__':
    unittest.main()
