"""Synthetic checks only. Dictionary keys are stand-ins for exercising the interface."""
import unittest,sys,tempfile
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import screen,engine

def fake(mode='mf',n=300):
    nstocks=6 if mode=='mf' else 2
    g=np.random.default_rng(451)
    clock=pd.date_range('2025-01-02T15:00:00Z',periods=n,freq='s')
    ts=clock.repeat(nstocks)
    meta=pd.DataFrame(dict(market='TEST',symbol=np.tile([str(i) for i in range(nstocks)],n),session='toy',ts=ts,available_at=ts))
    x,y=meta.copy(),meta.copy()
    names=['mf_return_1','mf_return_5','mf_mom_20','mf_acceleration','mf_range'] if mode=='mf' else [
            'hf_imbalance_l1','hf_imbalance_l5','hf_spread_bp','hf_mid_speed_8','hf_bid_hhi']
    v=g.normal(size=len(meta))
    x[names[0]]=v;x[names[1]]=v;x[names[2]]=g.normal(size=len(meta));x[names[3]]=np.nan;x[names[4]]=3.
    y['target']=v+.4*g.normal(size=len(meta)) if mode=='mf' else np.digitize(v+.4*g.normal(size=len(meta)),[-.4,.4])
    y['outcome_at']=ts+pd.Timedelta(seconds=2)
    y['label_end']=ts+pd.Timedelta(seconds=3)
    return x,y,names,clock[-20]

def call(x,y,names,cut,mode='mf',**kw):
    return screen.diagnose(x,y,names,mode,cutoff=cut,block=6,draws=499,repeats=2,**kw)

class TestScreen(unittest.TestCase):
    def test_engine_and_pair_counts(self):
        import run
        for mode,n,chosen in [('mf',5565,['mf_return_1','mf_gap','mf_body']),
                              ('hf',3003,['hf_mid_ret_1','hf_mid_velocity','hf_imbalance_l1'])]:
            frame=run.sample(mode)
            x,registry=engine.feature_set(frame,mode)
            y=engine.labels(frame,mode,horizon=1)
            first=x[x.ts<x.ts.min()+pd.Timedelta(seconds=70 if mode=='hf' else 4200)]
            profile,pairs=screen.redundancy.analyze(first,registry.key.tolist(),mode)
            self.assertEqual(len(pairs),n)
            self.assertEqual(len(profile),len(registry))
            result=screen.diagnose(x,y,chosen,mode,cutoff=x.ts.max(),block=6,folds=2,
                                   draws=199,repeats=2,min_pairs=20)
            self.assertEqual(len(result['summary']),len(chosen))
            self.assertTrue(result['folds'].model_status.eq('scored').all())
    def test_stable_pair(self):
        x,y,keys,cut=fake()
        result=call(x,y,keys,cut)
        tab=result['summary'].set_index('key')
        self.assertEqual(len(tab),len(keys))
        self.assertEqual(tab.loc[keys[3],'quality'],'empty')
        self.assertEqual(tab.loc[keys[4],'quality'],'constant')
        self.assertEqual(tab.loc[keys[0],'cluster_size'],2)
        grp=result['contribution']
        g=grp[grp.kind=='group']
        self.assertGreater(g.drop_gain.max(),.3)
        self.assertGreater(tab.loc[keys[0],'effect'],.55)
        self.assertTrue((result['folds'].max_test_label < result['folds'].end_exclusive).all())
        self.assertTrue((result['folds'].max_train_label < result['folds'].start).all())
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'evidence'
            screen.save(result,p)
            self.assertTrue((p/'summary.csv').is_file())
            with self.assertRaises(FileExistsError):screen.save(result,p)
    def test_unseen_and_purge(self):
        x,y,keys,cut=fake()
        left=call(x,y,keys,cut)
        y.loc[y.label_end>=cut,'target']=123456789.
        x.loc[x.available_at>=cut,keys[0]]=np.inf
        right=call(x,y,keys,cut)
        for key in ('summary','contribution','pairs','folds'):
            pd.testing.assert_frame_equal(left[key],right[key])
        # Freeze groups from the first development training segment.
        x.loc[x.available_at>=left['folds'].start.iloc[0],keys[3]]=3.3
        self.assertEqual(call(x,y,keys,cut)['config']['active'],left['config']['active'])
    def test_hf(self):
        x,y,keys,cut=fake('hf')
        result=call(x,y,keys,cut,'hf')
        self.assertTrue(result['contribution'].rank_gain.isna().all())
        self.assertTrue((result['folds'].purged_train>0).all())
    def test_guard(self):
        x,y,k,cut=fake()
        for a,b,c,d in [(x,y,k+['outcome_at'],cut),(x,y,k,cut.tz_localize(None)),
         (x.iloc[1:],y,k,cut),(x.assign(target=y.target),y,k,cut),
         (x,y.assign(label_end=y.ts),k,cut),(x,y,['hf_mid_velocity'],cut),
         (x,y.assign(outcome_at=y.available_at),k,cut)]:
            with self.assertRaises(ValueError):call(a,b,c,d)
    def test_unavailable(self):
        x,y,k,cut=fake()
        r=call(x,y,k[3:],cut)
        self.assertFalse(r['config']['active'])
        self.assertTrue(r['contribution'].empty)
        self.assertTrue(r['summary'].q.eq(1).all())
    def test_margin(self):
        x,y,k,cut=fake()
        for bad in [0,-1,True,np.nan,np.inf]:
            with self.assertRaises(ValueError):call(x,y,k,cut,tolerance=bad)
        plain=call(x,y,k,cut)['contribution']
        self.assertFalse(plain.within_tolerance.any())
        self.assertTrue(plain.noninferiority_q.isna().all())
        result=call(x,y,k,cut,tolerance=.10)
        table=result['contribution'].set_index('key')
        self.assertTrue(table.loc[k[0],'within_tolerance'])
        self.assertFalse(table.loc[table.kind=='group','within_tolerance'].all())
        self.assertIn('单列移除在容差内',result['summary'].set_index('key').loc[k[0],'review'])
    def test_short_data(self):
        x,y,k,cut=fake(n=75)
        r=call(x,y,k,cut)
        self.assertFalse(r['summary'].single_signal.any())
        self.assertTrue(r['contribution'].direction.eq('inconclusive').all())

if __name__=='__main__':unittest.main()
