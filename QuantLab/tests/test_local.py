from pathlib import Path
import sys, unittest
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import contribution as c, learn

class LocalOnly(unittest.TestCase):
    def test_local_identity(self):
        rng=np.random.default_rng(115)
        x=rng.normal(size=(300,4))
        valid=rng.normal(size=(40,4))
        valid[3:7,2]=np.nan
        names=['x0','x1','x2','x3']
        for mode in ('hf','mf'):
            y=x[:,0]+rng.normal(size=300)
            if mode=='hf':y=np.digitize(y,[-.5,.5])
            f=learn._predict('linear',mode,x,y,valid,return_model=True)
            local=c.explain_linear(f,pd.DataFrame(valid,columns=names),names,mode)
            if mode=='mf':
                np.testing.assert_allclose(local['sum'],f.predict(valid),atol=1e-12)
            else:
                logits=local.pivot(index='index',columns='class_id',values='sum').to_numpy()
                np.testing.assert_allclose(logits,f.decision_function(valid),atol=1e-12)
                exp=np.exp(logits)
                np.testing.assert_allclose(exp/exp.sum(axis=1,keepdims=True),f.predict_proba(valid))
