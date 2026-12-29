import unittest
from pathlib import Path
import sys
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import contextual

def make():
    return dict(close=10.,available_at='2024-03-04T09:00:00+08:00',
        fund_at='2024-03-03T01:00:00Z',revenue=150,revenue_py=100,
        gross_profit=70,operating_income=50,net_income=40,cfo=30,
        avg_assets=200,total_debt=80,total_assets=210,eps_ttm=1.,
        forecast_at='2024-03-01T00:00:00Z',eps_ntm=1.2,
        reported_at='2024-03-01T00:00:00Z',eps_actual=.35,
        consensus_at='2024-02-29T08:00:00+08:00',eps_consensus=.25,
        news_at='2024-03-04T01:00:00Z',actors=50,actors_prev=20,stories=10,
        channels=3,channels_total=10,theme_confirmed=4,theme_eligible=5,
        positive=5,negative=1,neutral=4,first_seen_at='2024-03-03T16:00:00Z')

def extract(*rows):
    out={}
    def add(k,v,*meta):
        assert k.startswith("ctx_") and k not in out
        assert len(meta)==7 and all(isinstance(m,str) and m for m in meta)
        out[k]=v
    contextual.compute(pd.DataFrame(rows),add)
    return pd.DataFrame(out)

class ContextTests(unittest.TestCase):
    def test_full(self):
        out=extract(make())
        self.assertEqual(out.shape,(1,22))
        self.assertTrue(np.isfinite(out.values).all())
        for k,v in dict(sales_yoy=.5,accrual_proxy=.05,trailing_pe=10,eps_surprise=.4,
                        diffusion=.3,theme_breadth=.8,sentiment=.4,fund_age=1,event_age=9).items():
            self.assertAlmostEqual(out['ctx_'+k][0],v)

    def test_sparse_and_zero(self):
        x=make()
        y={k:x[k] for k in ('available_at','close')}
        self.assertTrue(extract(y).isna().all().all())
        out=extract(x,y)
        self.assertTrue(out.iloc[1].isna().all())
        x.update(eps_ttm=-1.,eps_ntm=0.,eps_consensus=0.,revenue_py=0.,
                 actors=np.nan,positive=0,negative=0,neutral=0,stories=0)
        mask=extract(x).iloc[0]
        self.assertEqual(mask.ctx_trailing_yield,-.1)
        self.assertTrue(mask[['ctx_eps_surprise','ctx_sales_yoy','ctx_trailing_pe',
            'ctx_forward_pe','ctx_theme_attention','ctx_sentiment']].isna().all())

    def test_time_travel(self):
        for k in contextual.CLOCKS:
            for bad in ['2024-03-04T01:00:00.000001Z','2024-03-03T15:30:00']:
                with self.subTest(k=k,bad=bad),self.assertRaises(ValueError):
                    extract({**make(),k:bad})
        for k in set(contextual.CLOCKS)-{'first_seen_at'}:
            x=make()
            del x[k]
            with self.subTest(k=k),self.assertRaises(ValueError):
                extract(x)
        with self.assertRaises(ValueError):
            extract({**make(),'consensus_at':make()['reported_at']})

    def test_bad_counts(self):
        for k,bad in [('channels',11),('actors',1.5),('positive',2),('negative',-1),
                      ('theme_confirmed',6),('eps_ttm',np.inf)]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                extract({**make(),k:bad})

if __name__=='__main__':
    unittest.main()
