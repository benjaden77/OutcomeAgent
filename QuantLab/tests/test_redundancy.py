"""Synthetic fixtures only. No historical inputs."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from redundancy import analyze


class RedundancyTest(unittest.TestCase):
    def setUp(self):
        self.x = np.arange(120,dtype=float)-50
        self.df = pd.DataFrame({'market':'SIM','symbol':np.tile(list('ABCDEF'),20),
                                'ts':np.repeat(np.arange(20),6), 'session':'a',
                                'target':np.sin(self.x),'x':self.x})
        self.df['available_at'] = self.df.ts

    def test_quality_no_deletion(self):
        d = self.df.assign(flat=1., sparse=self.df.x.where(self.df.x>38),
                           low=self.df.x.where(self.df.x>14), blank=np.nan)
        profile,pairs = analyze(d,['blank','flat','sparse','low','x'],'mf')
        self.assertEqual(profile.set_index('key').quality.to_dict(),
            {'blank':'empty','flat':'constant','sparse':'insufficient',
             'low':'low_coverage','x':'ok'})
        self.assertEqual(len(pairs),10)
        self.assertFalse(pairs.candidate.any())
        self.assertTrue((profile.key==profile.representative).all())

    def test_nonlinear_and_reversal(self):
        d = self.df.assign(copy=self.x,mirror=-self.x,inverse=1/(self.x+51))
        names=['x','copy','mirror','inverse']
        profile,pairs=analyze(d,names,'hf',rho=1)
        rel=pairs.set_index(['left','right']).relation.to_dict()
        self.assertEqual(rel['copy','x'],'identical')
        self.assertEqual(rel['mirror','x'],'negated')
        self.assertEqual(rel['inverse','x'],'monotone_decreasing')
        self.assertFalse(abs(pairs.query("left=='inverse' and right=='x'").pearson.iat[0])>.9)
        self.assertEqual(profile.representative.unique().tolist(),['copy'])
        self.assertTrue(pairs.same_cluster.all())

    def test_support_overlap_and_representative(self):
        d=self.df.assign(aa=self.df.x.where(self.df.x<60),
                         b=self.df.x.where(self.df.x<25),
                         c=self.df.x.where(self.df.x>=-10))
        p,links=analyze(d,['aa','x','b','c'],'mf')
        sel=links.set_index(['left','right'])
        self.assertEqual(sel.loc[('b','c'),'reason'],'few_pairs')
        self.assertEqual(sel.loc[('b','x'),'reason'],'different_support')
        self.assertEqual(sel.loc[('aa','x'),'relation'],'identical_on_overlap')
        self.assertEqual(p.set_index('key').representative.to_dict(),
                         dict(aa='x',x='x',b='b',c='c'))

    def test_complete_link_breaks_chain(self):
        t=np.arange(120)*np.pi/60
        d=self.df.assign(a=np.cos(t-.31),b=np.cos(t),c=np.cos(t+.39))
        p,l=analyze(d,['a','b','c'],'mf',rho=.9)
        self.assertEqual(l.candidate.sum(),2)
        self.assertEqual(l.same_cluster.sum(),1)
        self.assertIn('complete_link_split',l.reason.tolist())
        self.assertEqual(p.set_index('key').representative.to_dict(),
                         {'a':'a','b':'a','c':'c'})

    def test_label_independence_and_key_order(self):
        a=self.df.assign(z=self.x**3)
        for mode in ['mf','hf']:
            p,l=analyze(a,['x','z'],mode)
            p2,l2=analyze(a.assign(target='IGNORE'),['z','x'],mode)
            pd.testing.assert_frame_equal(p,p2)
            pd.testing.assert_frame_equal(l,l2)
            self.assertEqual(l.scope_rank_corr.iat[0],1)
            p,l=analyze(a,['x'],mode)
            self.assertEqual(len(p),1)
            self.assertTrue(l.empty)
            self.assertIn('candidate', l.columns)

    def test_scoped_correlation_not_pooled(self):
        d = self.df.assign(level=100*self.df.ts+self.x%6,
                           rev=100*self.df.ts-self.x%6)
        _,l=analyze(d,['level','rev'],'mf')
        self.assertGreater(l.pearson.iat[0],.99)
        self.assertAlmostEqual(l.scope_rank_corr.iat[0],-1.)
        self.assertEqual(l.scope_n.iat[0],len(d))
        # Technical grouping never asserts interchangeability.
        self.assertTrue(l.candidate.iat[0])

    def test_formula_warning_even_if_pairwise_correlations_are_small(self):
        rng=np.random.default_rng(245)
        gap,body=rng.normal(size=(2,len(self.df)))
        names=['mf_gap','mf_body','mf_return_1']
        d=self.df.assign(mf_gap=gap,mf_body=body,mf_return_1=gap+body)
        p,l=analyze(d,names,'mf')
        self.assertFalse(l.candidate.any())
        self.assertTrue(p.formula_notes.str.contains('线性依赖').all())

    def test_invalid(self):
        for names in [[],['x','x'],['target'],['ts'],['unknown']]:
            with self.assertRaises(ValueError):
                analyze(self.df,names,'mf')
        for kwargs in [dict(min_pairs=2),dict(rho=0),dict(min_coverage=1.1)]:
            with self.assertRaises(ValueError):
                analyze(self.df,['x'],'mf',**kwargs)
        with self.assertRaises(ValueError):analyze(self.df.assign(x=np.inf),['x'],'hf')


if __name__=='__main__':unittest.main()
