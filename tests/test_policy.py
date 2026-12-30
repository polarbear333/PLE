"""Offline tests. All files and observations here are synthetic."""
import asyncio, json, os, shlex, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'entry'), str(ROOT/'tools')]
from harness import Policy, priority, check_limit, MODES
import run

class ControlTests(unittest.TestCase):
    def test_limit_boundaries(self):
        self.assertTrue(check_limit(2.5,'%', '<=',.025,'ratio')['pass'])
        self.assertFalse(check_limit(2.5,'%', '<',.025,'ratio')['pass'])
        self.assertTrue(check_limit(1,'ft','>=',304.8,'mm')['pass'])
        self.assertFalse(check_limit(.299,'m','>=',300,'mm')['pass'])
    def test_unknown(self):
        for u in ('A','yd'):
            with self.assertRaises(ValueError): check_limit(1,u,'<=',2,'m')
        for x in (True,float('nan'),float('inf')):
            with self.assertRaises(ValueError): check_limit(x,'m','<=',2,'m')
    def test_probability(self):
        self.assertEqual(priority(.5,1,1)['bits_if_resolved'],1)
        self.assertEqual(priority(1,9,2)['loss_avoided_per_cost'],0)
        for vals in ((1.2,3,1), (.5,-2,1), (.5,1,0)):
            with self.assertRaises(ValueError): priority(*vals)
    def test_modes(self):
        self.assertEqual([len(Policy(m).names) for m in MODES], [0,2,2,4,5])
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            for m in run.MODELS:
                root=Path(d)/m
                run.snapshot(m,'base',root)
                text=(root/'submission.yaml').read_text()
                self.assertIn(run.MODELS[m],text)
                self.assertIn('PLE_POLICY: "base"',text)
                self.assertFalse((root/'artifacts').exists())
    def test_final_model_guard(self):
        r=subprocess.run([sys.executable, str(ROOT/'tools/run.py'),'bad','--final','--tasks','all',
                          '--model','astra','--policy','base'],capture_output=True)
        self.assertEqual(r.returncode,2)

class PolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_controls(self):
        p=Policy('adaptive')
        async def bash(cmd,timeout_sec):
            result=subprocess.run(shlex.split(cmd),capture_output=True,text=True,timeout=timeout_sec)
            return f'exit code {result.returncode}\n{result.stdout}'
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"a test's.json"
            for contents,expected in [('',False),('broken',False),('{"ok":1}',True)]:
                f.write_text(contents)
                await p.call('check_file',dict(path=str(f)),bash)
                self.assertEqual(p.files[str(f)]=='ok',expected)
            self.assertFalse(p.review())
            p.invalidate()
            # Compare the exact path after decoding JSON, including Windows separators.
            self.assertEqual(json.loads(p.review().split("Data only: ", 1)[1]), [str(f)])
            bogus=f.with_suffix('.xlsx')
            bogus.write_text("not a workbook")
            await p.call('check_file',dict(path=str(bogus)),bash)
            self.assertEqual(p.files[str(bogus)],'unverified')
    async def test_repair(self):
        p=Policy('joint')
        p.files['report']='ok'
        kw=dict(key='width',unit='mm',op='>=',limit=1,limit_unit='m')
        await p.call('check_limit',dict(kw,value=999),None)
        self.assertIn('width',p.review())
        await p.call('check_limit',dict(kw,value=1000),None)
        self.assertFalse(p.review())
    async def test_memory_and_budget(self):
        p=Policy('adaptive')
        await p.call('remember_fact',dict(key='revision',source='test',fact='R1 or R2',state='conflict'),None)
        self.assertIn('R1 or R2',p.snapshot())
        self.assertNotIn('R1 or R2',Policy('adaptive').snapshot())
        self.assertEqual([bool(p.review()) for _ in range(3)],[True,True,False])
    async def test_probe_order(self):
        r=await Policy('adaptive').call('rank_probes',dict(probes=[
            dict(name='label',p=.5,loss=1,cost=1), dict(name='units',p=.2,loss=8,cost=2)]),None)
        self.assertEqual(json.loads(r)[0]['name'],'units')

class BridgeTest(unittest.IsolatedAsyncioTestCase):
    async def test_wire(self):
        import serve, taskbridge, base64
        from websockets.asyncio.server import serve as server
        from websockets.asyncio.client import connect
        commands = iter([('write_file',dict(path='hello.txt',content='hello')),
                         ('check_file',dict(path='hello.txt')), (None,{})])
        async def scripted(self,**kwargs):
            name,args=next(commands)
            r=serve.Reply()
            if name:
                r.calls[0]=dict(id='sample',name=name,arguments=json.dumps(args),extra={},function_extra={})
                r.finish='tool_calls'
            else:
                r.text='saved hello.txt'
                r.finish='stop'
            return r
        async def session(ws):
            await taskbridge._session(ws,serve.solve)
        seen=[]
        with patch.object(serve.Agent,'complete',scripted),patch.dict(os.environ,PLE_POLICY='adaptive'):
            async with server(session,'127.0.0.1',0) as s:
                port=s.sockets[0].getsockname()[1]
                async with connect(f'ws://127.0.0.1:{port}',proxy=None) as ws:
                    await ws.send(json.dumps(dict(type='task',protocol=1,instruction='test',workdir='/app')))
                    for i in range(3):
                        r=json.loads(await asyncio.wait_for(ws.recv(),5))
                        seen.append(r['type'])
                        if r['type']=='write_file':
                            self.assertEqual(r['path'],'/app/hello.txt')
                            self.assertEqual(base64.b64decode(r['content_b64']),b'hello')
                            data=dict(size=5)
                        elif r['type']=='exec':
                            self.assertIn('hello.txt',r['command'])
                            data=dict(exit_code=0,output='PLE_FILE_OK 5 size only')
                        else:
                            self.assertEqual(r.get('final_message'),'saved hello.txt')
                            break
                        await ws.send(json.dumps(dict(type='result',id=r['id'],ok=True,**data)))
        self.assertEqual(seen,['write_file','exec','done'])
