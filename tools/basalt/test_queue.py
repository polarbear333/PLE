"""Exercise the prebuild handoff and both sides of the reserve gate without a model."""
from contextlib import ExitStack
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import pilots as p
class Handoff(unittest.TestCase):
    def exercise(self,warn):
        with ExitStack() as st:
            d=Path(st.enter_context(tempfile.TemporaryDirectory()))
            folder=d/'load30'
            prep=d/'prep-sample'
            timeline=[]
            row=dict(task='Wind',arm='Base',load=30,label='sample')
            class Child:
                def poll(self):
                    if (folder/'hold').exists():return 1
                    if (folder/'release').exists():
                        p.put(folder/'trial.json',dict(status='Graded',score=0.0,failed=False,comparable=True))
                        return 0
                    return None
            def spawn(*args,**kw):
                self.assertIn('--build-first',args[0])
                timeline.append('build')
                prep.mkdir()
                p.put(prep/'trial.json',dict(status='Image ready'))
                return Child()
            def launch(n):
                timeline.append('server')
                self.assertTrue(prep.exists())
                folder.mkdir()
                p.put(folder/'trial.json',dict(status='Checking host reserve',setup_relay=0,relay=0,http_errors=0))
                return Mock(poll=lambda:None)
            def guard(*args):
                return ['low'] if warn and (prep/'warmed').exists() else []
            def replace(obj,name,value):st.enter_context(patch.object(obj,name,value,create=True))
            replace(p,'root',d)
            replace(p,'start',launch)
            replace(p,'guard',guard)
            replace(p,'render',lambda *a,**k:None)
            replace(p,'reconcile',lambda r:r.update(matched=True))
            replace(p,'rstart',0)
            replace(p.study,'stop',lambda:timeline.append('shutdown'))
            replace(p.steady,'prepare',lambda:timeline.append('warm'))
            replace(p.b,'setup',lambda:None)
            replace(p.b,'owner',lambda:True)
            replace(p.subprocess,'Popen',spawn)
            replace(p.time,'sleep',lambda x:None)
            replace(p.i7,'sensors',lambda:[17,1])
            if warn:
                with self.assertRaises(RuntimeError):p.execute(row)
                self.assertTrue((folder/'hold').exists())
                self.assertFalse((folder/'release').exists())
            else:
                p.execute(row)
                self.assertTrue((folder/'release').exists())
                self.assertTrue(row['clean'])
                self.assertEqual(row['score'],0)
            self.assertEqual(timeline,['build','server','warm','shutdown'])
    def test_prebuild_and_gate(self):self.exercise(False)
    def test_hold_on_memory_warning(self):self.exercise(True)
    def test_overflow_continuation_requires_normal_end(self):
        log='[server] error: engine reported request exceeds the context window: prompt\n[server] s1 done pp=12/0c tg=0 end=error\n'
        r=dict(http_errors=1,protocol=True,failed=False,comparable=True,alerts=['end=error','exceeds the context'])
        self.assertFalse(p.recovered_context(r,log))
        log+='[server] s1 done pp=10/0c tg=4 end=stop\n'
        self.assertTrue(p.recovered_context(r,log))
        self.assertFalse(p.recovered_context({**r,'failed':True},log))
        r['alerts'].append('Host memory')
        self.assertFalse(p.recovered_context(r,log))
if __name__=='__main__':unittest.main()
