"""Exercise the paired analytics cells on temporary records, never persisted as observations."""
from pathlib import Path
import tempfile, json, unittest
import pandas as pd
import numpy as np

class Experiments(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root=Path(self.folder.name)
        book=Path(__file__).resolve().parents[1]/"notebooks"/"PLE_Experiments.ipynb"
        cells=json.loads(book.read_text())["cells"]
        helpers=next("".join(c["source"]) for c in cells if "".join(c["source"]).startswith("def read_run"))
        self.ns=dict(ROOT=root,pd=pd,np=np,json=json)
        exec(compile(helpers,"notebook_analytics","exec"),self.ns)
        (root/'experiments').mkdir()
        self.parts=[]
        for name,score in [('a',0),('b',.3)]:
            doc=dict(model='test-engine',judge_model='fixed',tasks_revision='fixed',
                     tasks=[dict(id='example',measured=True,score=score,reward=40,
                                 kind='ok',tokens=dict(input=30,cache=12,output=1),seconds=2)])
            path=root/'runs'/name/'results.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(doc))
            (root/'experiments'/(name+'.json')).write_text(json.dumps(dict(kit_commit='fixed',policy=name)))
            self.parts.append(self.ns['read_run'](path))
        self.df=pd.concat(self.parts,ignore_index=True)
    def test_cache_not_counted_twice(self):
        z=self.ns['pair'](self.df,'a','b')
        self.assertEqual(z.loc['example','tokens_a'],31)
        self.assertAlmostEqual(z.loc['example','delta_pp'],30)
        self.assertEqual(self.ns['summary'](self.df).zeros.sum(),1)
    def test_mismatched(self):
        for col in ['task','judge','model','dataset','kit','measured']:
            df=self.df.copy()
            df.loc[1,col]=False if col=='measured' else 'different'
            with self.assertRaises(ValueError): self.ns['pair'](df,'a','b')
