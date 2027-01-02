"""Offline tests. The transport is always replaced, including success cases."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import i7
import pilot

def result(obj,reason='stop'):
    return dict(usage={'prompt_tokens':8179,'completion_tokens':50},
                choices=[dict(finish_reason=reason,message=dict(content=json.dumps(obj)))])

class Checks(unittest.TestCase):
    def test_conditions(self):
        for seed in range(8):
            for pos in ('start','middle','end'):
                a,key=i7.material(seed,pos,8192,'intact')
                b,other=i7.material(seed,pos,8192,'lossy')
                c,again=i7.material(seed,pos,8192,'restore')
                self.assertEqual(key,other)
                self.assertEqual(key,again)
                self.assertIn(key['revision'],a)
                self.assertNotIn(key['revision'],b)
                self.assertIn(key['revision'],c)
                self.assertEqual(key['pass'],seed%2==0)
                demand=int(a.split(' is ')[1].split(' ')[0])
                self.assertEqual(key['margin_N'],key['limit_N']-demand)
                self.assertTrue(i7.judge(result(key),key)['passed'])

    def test_independent_failures(self):
        _,key=i7.material(1,'middle',8192,'intact')
        bad=i7.judge(result(dict(key,revision='F03')),key)
        self.assertTrue(bad['applied'])
        self.assertFalse(bad['retrieved'])
        bad=i7.judge(result(dict(key,margin_N=2000)),key)
        self.assertTrue(bad['retrieved'])
        self.assertFalse(bad['applied'])
        self.assertEqual(i7.judge(result(key,'length'),key)['status'],'length')
        self.assertTrue(i7.judge(result({'unknown':True}),key)['unknown'])
        self.assertEqual(i7.judge(result(dict(key,**{'pass':0})),key)['status'],'format')
        self.assertFalse(i7.judge(result(None),key)['passed'])
        self.assertEqual(i7.judge({},key)['status'],'format')

    def test_duplicate_fields(self):
        r=result({})
        r['choices'][0]['message']['content']='{"unknown":false,"unknown":true}'
        self.assertEqual(i7.judge(r,{})['status'],'format')

    def test_plan(self):
        q=i7.plan([8192,88000],2)
        self.assertEqual(q,i7.plan([8192,88000],2))
        self.assertEqual(len(set(q)),12)
        with self.assertRaises(SystemExit):
            i7.plan([1200000],1)

    def test_profile(self):
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            root=Path(tmp)
            for f in i7.files(root):
                f.parent.mkdir(parents=True)
                f.write_bytes(b'fixture')
            run=root/'pilot'
            i7.prepare(root,run)
            prof=json.loads((run/'pilot.json').read_text())
            self.assertEqual(prof['server']['host'],'127.0.0.1')
            self.assertEqual(prof['models'][0]['max-running'],1)
            self.assertEqual(prof['models'][0]['max-context'],131072)
            self.assertNotIn('key',json.dumps(prof))
            with self.assertRaises(FileExistsError):
                i7.prepare(root,run)

    def test_preview(self):
        with patch.object(i7,'request') as call,redirect_stdout(io.StringIO()):
            i7.probe(None,[8192],1,'intact','greedy',False,None)
            call.assert_not_called()

    def test_stub_roundtrip(self):
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            run=Path(tmp)
            key=run/'ephemeral'
            key.write_text('dummy-sentinel')
            with patch.object(i7,'request',return_value=result({'unknown':True})):
                i7.probe(run,[8192],1,'lossy','greedy',True,key)
            raw=(run/'probes.json').read_text()
            self.assertNotIn('dummy-sentinel',raw)
            self.assertNotIn('BAY-A',raw)
            self.assertEqual(sum(x['unknown'] for x in json.loads(raw)['rows']),3)
            with self.assertRaises(FileExistsError):
                i7.probe(run,[8192],1,'lossy','greedy',True,key)

    def test_interruption(self):
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            run=Path(tmp)
            key=run/'ephemeral'
            key.write_text('dummy-sentinel')
            with patch.object(i7,'request',side_effect=OSError),self.assertRaises(SystemExit):
                i7.probe(run,[8192],1,'intact','greedy',True,key)
            data=json.loads((run/'probes.json').read_text())
            self.assertEqual(data['planned'],3)
            self.assertEqual(len(data['rows']),1)
            self.assertEqual(data['rows'][0]['status'],'error')

    def test_sampler(self):
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            run=Path(tmp)
            (run/'server.out').write_bytes(b'[server] s1 done  pp=2/0c\n[server] s1 done  pp=3/0c')
            with patch.object(i7,'sensors',return_value=[10,1100,50,12,6,10,1]):
                i7.sample(run,2,1)
            row=json.loads((run/'host.json').read_text())['samples'][0]
            self.assertEqual(row[7],1)
            self.assertEqual(len(row),9)

    def test_meter(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'meter'
            self.assertIsNone(i7.meter(path))
            path.write_text('{"prompt":')
            self.assertIsNone(i7.meter(path))
            record=dict(since=12,requests=3,prompt_ms=2,decode_ms=3,prompt=5,reused=4,written=2,extra=22)
            path.write_text(json.dumps(record))
            self.assertNotIn('extra',i7.meter(path))
            self.assertEqual(i7.meter(path)['requests'],3)
            record['requests']=-1
            path.write_text(json.dumps(record))
            self.assertIsNone(i7.meter(path))

    def test_launch_guard(self):
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            root=Path(tmp)
            for f in i7.files(root):
                f.parent.mkdir(parents=True)
                f.write_bytes(b'fixture')
            run=root/'run'
            i7.prepare(root,run)
            ref=json.loads((run/'identity.json').read_text())
            self.assertIn('127.0.0.1',pilot.validate(run,root,ref))
            with self.assertRaises(ValueError):
                pilot.validate(run,root,dict(ref,weights='wrong'))
            (run/'server.out').touch()
            with self.assertRaises(ValueError):
                pilot.validate(run,root,ref)

if __name__=='__main__':
    unittest.main()
