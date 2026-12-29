"""Independent hand calculations and causality checks for book.py."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import book


def snapshots(n=48):
    g = pd.DataFrame({"ts": pd.date_range("2025-01-01", periods=n, freq="s", tz="UTC")})
    for i in range(1, 6):
        g[f"bid{i}"] = 100. - i
        g[f"ask{i}"] = 100. + i
        g[f"bq{i}"] = 20.
        g[f"aq{i}"] = 20.
    g["buy_qty"] = g["sell_qty"] = 0.
    return g


def calculate(g):
    features = {}
    def add(key, val, *meta):
        assert key.startswith("hf_") and key not in features and val.index.equals(g.index)
        assert len(meta) == 7 and all(isinstance(m, str) and m for m in meta)
        assert not np.isinf(val.to_numpy()).any()
        features[key] = val
    book.compute(g, add)
    return pd.DataFrame(features)


class BookTests(unittest.TestCase):
    def test_flat_and_missing(self):
        x = calculate(snapshots())
        self.assertEqual(len(x.columns), 78)
        self.assertAlmostEqual(x.hf_spread_bp.iat[0], 200.)
        self.assertTrue((x.hf_imbalance_l5 == 0).all())
        self.assertTrue((x.hf_trade_speed.iloc[1:] == 0).all())
        self.assertTrue(x.hf_trade_imb.isna().all())
        self.assertTrue(x.hf_spread_z.isna().all())
        self.assertTrue(x.hf_flow_pca_share.isna().all())
        self.assertTrue(x.hf_trade_return_corr.isna().all())
        g = snapshots().drop(columns=["buy_qty", "sell_qty"])
        self.assertTrue(calculate(g).filter(regex="^hf_trade_").isna().all().all())

    def test_ofi_and_weighted_mid(self):
        g = snapshots(4)
        g["bq1"] = [20, 60, 10, 30]
        g["aq1"] = [20, 20, 15, 10]
        g["bid1"] = [99, 99, 99.5, 99]
        g["ask1"] = [101, 101, 101.5, 101]
        x = calculate(g)
        self.assertTrue(np.isnan(x.hf_ofi_l1.iat[0]))
        np.testing.assert_allclose(x.hf_ofi_l1.iloc[1:], [40, 30, -20])
        self.assertAlmostEqual(x.hf_imbalance_l1.iat[1], .5)
        self.assertAlmostEqual(x.hf_weighted_mid_gap.iat[1], 50.)
        self.assertTrue(np.isnan(x.hf_bid_queue_speed.iat[2]))

    def test_irregular_seconds(self):
        g = snapshots(3)
        g.loc[2, "ts"] += pd.Timedelta(seconds=2)
        for c in [f"{side}{k}" for side in ("bid", "ask") for k in range(1, 6)]:
            g[c] += [0., 1., 2.]
        g["buy_qty"] = [0, 3, 18]
        x = calculate(g)
        v1, v2 = 1e4*np.log(101/100), 1e4*np.log(102/101)/3
        self.assertAlmostEqual(x.hf_mid_velocity.iat[2], v2)
        self.assertAlmostEqual(x.hf_mid_accel.iat[2], (v2-v1)/2)
        self.assertEqual(x.hf_trade_net_accel.iat[2], 1.5)
        self.assertTrue(x.hf_mid_accel.iloc[:2].isna().all())

    def test_walk_partial_last_level_and_shortfall(self):
        g = snapshots(3)
        g.loc[1, "aq1"] = 4.
        g.loc[2, [f"aq{i}" for i in range(1, 6)]] = 1.
        x = calculate(g)
        self.assertTrue(pd.isna(x.hf_walk_buy.iat[0]))
        self.assertAlmostEqual(x.hf_walk_buy.iat[1], 160.)
        self.assertTrue(pd.isna(x.hf_walk_buy.iat[2]))
        self.assertAlmostEqual(x.hf_walk_sell.iat[1], 100.)

    def test_spectrum_and_warmup(self):
        g = snapshots()
        for i in range(1, 6):
            g[f"bq{i}"] += np.arange(len(g))
        x = calculate(g)
        self.assertTrue(x.hf_flow_pca_share.iloc[:16].isna().all())
        np.testing.assert_allclose(x.hf_flow_pca_share.iloc[16:], 1.)
        np.testing.assert_allclose(x.hf_flow_effective_dim.iloc[16:], 1.)
        self.assertEqual(x.hf_mid_ret_32.first_valid_index(), 32)
        self.assertEqual(x.hf_trade_coverage.first_valid_index(), 16)

    def test_prefix_invariance_and_covariance(self):
        rng = np.random.default_rng(444)
        g = snapshots(100)
        m = rng.normal(size=len(g))*.5
        mat = []
        for i in range(1, 6):
            g[f"bid{i}"] += m
            g[f"ask{i}"] += m
            g[f"bq{i}"] = rng.integers(5, 101, size=len(g))
            g[f"aq{i}"] = rng.integers(5, 101, size=len(g))
        g["buy_qty"] = rng.integers(0, 60, len(g))
        g["sell_qty"] = rng.integers(0, 60, len(g))
        g.loc[29, ["buy_qty", "sell_qty"]] = np.nan
        x = calculate(g)
        for i in range(1, 6):
            d = g[f"bq{i}"] + g[f"aq{i}"]
            mat.append(2*x[f"hf_ofi_l{i}"]/(d+d.shift()))
        vals = np.linalg.eigvalsh(np.cov(np.asarray(mat)[:, -16:]))
        self.assertAlmostEqual(x.hf_flow_pca_share.iat[-1], vals.max()/vals.sum())
        self.assertAlmostEqual(x.hf_flow_effective_dim.iat[-1], vals.sum()**2/(vals@vals))
        self.assertTrue(x.hf_trade_imb_8.iloc[29:37].isna().all())
        self.assertTrue(pd.notna(x.hf_trade_imb_8.iat[37]))
        pd.testing.assert_frame_equal(x.iloc[:54], calculate(g.iloc[:54]))
        pd.testing.assert_frame_equal(x.iloc[:1], calculate(g.iloc[:1]))

    def test_reject_duplicate_timestamp_and_corrupt_quotes(self):
        for col, val in [("bid1", 101.), ("bq5", 0.), ("aq2", np.nan), ("buy_qty", -2.),
                         ("ask4", 103.), ("ts", snapshots(1).ts.iat[0])]:
            g = snapshots(4)
            g.loc[1, col] = val
            with self.assertRaises(ValueError):
                calculate(g)


if __name__ == "__main__":
    unittest.main()
