import json
import sys
from pathlib import Path
import unittest
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from uncertainty import _draw, estimate


class Uncertainty(unittest.TestCase):
    def test_block_stratification(self):
        folds = np.repeat([1, 2], [7, 8])
        x = np.column_stack([folds == 1, folds == 2]).astype(float)
        out = _draw(x, folds, 3, 100, 42)
        np.testing.assert_array_equal(out, np.tile([7, 8], (101, 1)))

    def test_tied_cross_section_and_reproducibility(self):
        ts = pd.date_range("2024-01-01", periods=20, freq="D", tz="UTC")
        rows = pd.DataFrame(dict(ts=ts.repeat(3), symbol=np.tile(["A", "B", "C"], 20),
                                 market="TW", fold=np.repeat([1, 2], 30),
                                 model="linear", target=np.tile([1, 3, 3], 20),
                                 prediction=np.tile([2, 1, 1], 20)))
        allrows = pd.concat([rows, rows.assign(prediction=.1, model="naive")])
        results = estimate(allrows, "mf", 3, draws=100)
        json.dumps(results, allow_nan=False)
        self.assertEqual(results, estimate(allrows.sample(frac=1, random_state=55), "mf", 3, draws=100))
        self.assertEqual(results["summary"]["linear"]["rank_ic"]["hi"], -1.)
        self.assertIsNone(results["summary"]["naive"]["rank_ic"]["point"])
        with self.assertRaises(ValueError):
            estimate(allrows.iloc[:-1], "mf", 3)
        with self.assertRaises(ValueError):
            estimate(rows, "mf", 6)

    def test_hf_paired(self):
        ts = pd.date_range("2024-01-01", periods=24, freq="s", tz="UTC")
        y = np.arange(24) % 3
        d = pd.DataFrame(dict(ts=ts, market="US", symbol="A", fold=np.repeat([1, 2], 12),
                              model="linear", target=y, prediction=y,
                              p_down=(y==0)*1., p_flat=(y==1)*1., p_up=(y==2)*1.))
        baseline = d.assign(model="naive", prediction=0, p_down=1/3, p_flat=1/3, p_up=1/3)
        report = estimate(pd.concat([d, baseline]), "hf", 3, draws=100)["summary"]
        self.assertEqual(report["linear"]["balanced_accuracy"]["lo"], 1.)
        self.assertAlmostEqual(report["linear"]["delta_log_loss_vs_naive"]["hi"], -np.log(3))
        self.assertAlmostEqual(report["naive"]["balanced_accuracy"]["point"], 1/3)
        with self.assertRaises(ValueError):
            estimate(d.assign(p_down=-1.), "hf", 3)


if __name__ == "__main__":
    unittest.main()
