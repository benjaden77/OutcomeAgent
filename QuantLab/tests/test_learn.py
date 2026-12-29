import json
from pathlib import Path
import sys
import unittest
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from learn import run, MODELS, PROBS


def sample(mode, n=80, count=5):
    clock = pd.date_range("2022-01-01", periods=n, tz="UTC", freq="h").repeat(count)
    index = np.arange(len(clock))
    symbols = index % count
    x = symbols + np.sin(index / 13)
    return pd.DataFrame(dict(market="TW", symbol=symbols.astype(str), session="A",
                             ts=clock, available_at=clock + pd.Timedelta(seconds=10),
                             label_end=clock + pd.Timedelta(seconds=10, hours=2),
                             target=(index % 3 if mode == "hf" else x / 100),
                             a=x, b=np.where(index % 7 == 0, np.nan, symbols)))


class Learning(unittest.TestCase):
    def test_folds(self):
        frame = sample("hf")
        frame.loc[35:100, "target"] = np.nan
        report, pred = run(frame, ["a", "b"], "hf")
        json.dumps(report, allow_nan=False)
        self.assertEqual(set(pred.model), set(MODELS))
        self.assertEqual(report['audit']['missing_label_or_end'], 66)
        np.testing.assert_allclose(pred[PROBS].sum(axis=1), 1.)
        self.assertEqual(pred.groupby("available_at").fold.nunique().max(), 1)
        for r in report['folds']:
            self.assertLess(pd.Timestamp(r['train_max_label_end']), pd.Timestamp(r['test_start']))
            self.assertEqual(r['purged_n'], 10)
        self.assertAlmostEqual(report['summary']['naive']['balanced_accuracy'], 1/3, places=2)
        self.assertTrue((pred.prediction.isin([0, 1, 2])).all())

    def test_no_test_fit(self):
        frame = sample("mf")
        a, pred = run(frame, ["a", "b"], "mf", ["linear", "naive"])
        modified = frame.copy()
        modified.loc[modified.index[-100:], ["a", "target"]] = -9000
        modified["future"] = np.where(modified.index >= 99, 1., np.nan)
        b, changed = run(modified, ["a", "b", "future"], "mf", ["linear", "naive"])
        self.assertEqual(b["folds"][0]["unused_features"], ["future"])
        self.assertEqual(a["folds"][0]["metrics"], b["folds"][0]["metrics"])
        pd.testing.assert_frame_equal(pred[pred.fold == 1], changed[changed.fold == 1])
        self.assertAlmostEqual(a['summary']['linear']['rank_ic'], 1.)
        self.assertIsNone(a['summary']['naive']['rank_ic'])
        self.assertEqual(a['summary']['linear']['rank_ic_groups'], 60)

    def test_all_mf(self):
        frame = sample("mf", count=1)
        report, pred = run(frame, ["a", "b"], "mf", folds=2)
        json.dumps(report, allow_nan=False)
        for name in MODELS:
            self.assertIsNone(report["summary"][name]["rank_ic"])
            self.assertTrue(np.isfinite(report["summary"][name]["rmse"]))
        self.assertFalse(pred.duplicated(["model", "symbol", "ts"]).any())

    def test_one_and_two_classes(self):
        frame = sample("hf")
        frame["target"] = 0
        frame.loc[110:, "target"] = 2
        report, pred = run(frame, ["a"], "hf")
        json.dumps(report, allow_nan=False)
        self.assertEqual(report['folds'][0]['metrics']['linear']['status'], 'single_train_class')
        self.assertEqual(pred.p_flat.abs().max(), 0.)
        frame["target"] = 0
        report, pred = run(frame, ["a"], "hf", models="hist")
        self.assertEqual(report['status'], 'no_predictions')
        self.assertTrue(pred.empty)

    def test_validation(self):
        frame = sample("hf")
        for features in [["target"], [], ["a", "a"], ["gone"]]:
            with self.assertRaises(ValueError):
                run(frame, features, "hf")
        with self.assertRaises(ValueError):
            run(frame, ["a"], "hf", ["bad"])
        expired = frame.assign(label_end=frame.available_at)
        with self.assertRaises(ValueError):
            run(expired, ["a"], "hf")
        gap = frame.assign(label_end=frame.label_end.max())
        report, pred = run(gap, ["a"], "hf")
        self.assertTrue(pred.empty)
        self.assertEqual(report['folds'][0]['status'], 'no_train_after_purge')
        with self.assertRaises(ValueError):
            run(pd.concat([frame, frame]), ["a"], "hf")
        with self.assertRaises(ValueError):
            run(frame.assign(target=3), ["a"], "hf")


if __name__ == "__main__":
    unittest.main()
