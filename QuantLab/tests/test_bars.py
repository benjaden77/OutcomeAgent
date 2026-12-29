import unittest
from pathlib import Path
import sys
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bars

def panel(n=80):
    rng=np.random.default_rng(12)
    c=30*np.exp(np.cumsum(rng.normal(0,.01,n)))
    o=c*np.exp(rng.normal(0,.005,n))
    v=rng.integers(10,500,n)
    b=rng.integers(0,v+1)
    return pd.DataFrame(dict(ts=pd.date_range('2020-01-01',periods=n,tz='UTC'),
        open=o, high=np.maximum(o,c)+.1, low=np.minimum(o,c)-.1,
        close=c, volume=v, turnover=v*c, buy_qty=b,sell_qty=v-b,
        benchmark=500*np.exp(np.cumsum(rng.normal(0,.01,n)))))

def extract(g):
    out={}
    def add(key,val,*meta):
        assert key.startswith('mf_') and key not in out
        assert len(meta)==7 and all(isinstance(a,str) and a for a in meta)
        assert isinstance(val,pd.Series) and val.index.equals(g.index)
        out[key]=val
    bars.compute(g,add)
    return pd.DataFrame(out,index=g.index)

class BarsTests(unittest.TestCase):
    def test_prefix(self):
        base=panel()
        full=extract(base)
        self.assertEqual(len(full.columns),76)
        self.assertFalse(np.isinf(full.to_numpy()).any())
        self.assertTrue(full.iloc[-1].notna().all())
        for t in [1,20,21,38]:
            pd.testing.assert_frame_equal(extract(base.iloc[:t]),full.iloc[:t],atol=1e-10,rtol=1e-10)

    def test_price_kinematics(self):
        base=panel()
        j=np.arange(len(base))
        base['close']=np.exp(.001*j**2+.002*j+1)
        out=extract(base)
        np.testing.assert_allclose(out.mf_acceleration[2:],.002,atol=1e-12)
        np.testing.assert_allclose(out.mf_jerk[3:],0,atol=1e-12)
        np.testing.assert_allclose(out.mf_fit_speed_7[6:],.002*j[6:]+.002,atol=1e-12)
        np.testing.assert_allclose(out.mf_fit_accel_7[6:],.002,atol=1e-12)

    def test_flat_and_unavailable(self):
        base=panel()
        base[['open','high','low','close']]=10.
        base[['benchmark','buy_qty','sell_qty']]=np.nan
        base[['volume','turnover']]=0.
        out=extract(base)
        self.assertFalse(np.isinf(out.to_numpy()).any())
        for name in ['pc1_share','effective_dim','joint_shock','beta_20','return_ac1',
                     'flow_imbalance','flow_change','volume_z','close_location','vwap_gap','relative_5']:
            self.assertTrue(out['mf_'+name].isna().all(),name)
        self.assertEqual(out.mf_sign_entropy.iloc[-1],0)
        self.assertEqual(out.mf_vol_20.iloc[-1],0)

    def test_joint_and_flow(self):
        base=panel()
        out=extract(base)
        self.assertTrue(out.mf_pc1_share.dropna().between(1/3,1).all())
        self.assertTrue(out.mf_effective_dim.dropna().between(1,3).all())
        x=np.column_stack((np.log(base.close).diff(),np.log1p(base.volume).diff(),
            (base.buy_qty-base.sell_qty)/base.volume))
        fit=x[-21:-1]
        z=(x[-1]-fit.mean(0))/fit.std(0)
        expected=np.sqrt(z @ np.linalg.inv(np.corrcoef(fit.T)+.05*np.eye(3)) @ z)
        self.assertAlmostEqual(out.mf_joint_shock.iloc[-1],expected)
        base.loc[40,['buy_qty','sell_qty']]=np.nan
        out=extract(base)
        self.assertTrue(out.mf_pc1_share.loc[40:59].isna().all())
        self.assertTrue(out.mf_joint_shock.loc[40:60].isna().all())
        self.assertTrue(out.mf_return_1.loc[40:59].notna().all())

    def test_price_scale(self):
        base=panel()
        x=extract(base)
        base[['open','close','high','low','turnover']]*=2
        y=extract(base)
        for name in ['return_1','vol_20','range','vwap_gap','channel_position','fit_speed_7']:
            np.testing.assert_allclose(x['mf_'+name],y['mf_'+name],atol=1e-10,equal_nan=True)
        np.testing.assert_allclose(x.mf_illiquidity_20,2*y.mf_illiquidity_20,atol=1e-12,equal_nan=True)

    def test_market_and_volume(self):
        base=panel()
        base['benchmark']=base.close
        x=extract(base)
        self.assertAlmostEqual(x.mf_beta_20.iloc[-1],1.)
        self.assertAlmostEqual(x.mf_relative_20.iloc[-1],0.)
        self.assertAlmostEqual(x.mf_vwap_gap.iloc[-1],0.)
        self.assertAlmostEqual(x.mf_volume_speed.iloc[-1],np.log1p(base.volume).diff().iloc[-1])
        self.assertEqual(x.mf_rv_20.first_valid_index(),20)

if __name__=='__main__':
    unittest.main()
