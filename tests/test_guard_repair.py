import asyncio, json, os, sys, tempfile, zipfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase, skipIf
from unittest.mock import AsyncMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"entry"))
import guard_repair as gr
from plan_response import InvalidTurn, accounting, payload, request
from general import General
from tools import run

def turn(n=4096,**kwargs):
    args=dict(member="basis.md",source="",text="The selected span uses the documented input revision.")
    args.update(kwargs)
    return dict(accounting=NS(completion_tokens=n),
                output=[dict(type="function_call",name="repair_package",arguments=json.dumps(args))])

class SimStream:
    def __init__(self,event="response.completed",count=4096):
        self.event,self.count,self.closed=event,count,False
    async def __aiter__(self):
        yield NS(type="response.function_call_arguments.delta")
        if self.event:
            output=dict(type="function_call",name="repair_package",call_id="c1",arguments="{}",namespace="ple")
            usage=dict(input_tokens=83,output_tokens=self.count)
            yield NS(type=self.event,response=NS(model_dump=lambda **kw:dict(output=[output],usage=usage,status="completed")))
    async def close(self):
        self.closed=True

class Interface(IsolatedAsyncioTestCase):
    def test_token_boundary(self):
        spec={"files":["basis.md"]}
        before={"issues":["Missing member basis.md"]}
        for n in [4095,4096,4097,None,0,False,1.0]:
            self.assertEqual(bool(gr.validate_edit(turn(n),spec,before)),type(n)==int and n in (4095,4096))
        bad=turn()
        bad["output"]*=2
        self.assertIsNone(gr.validate_edit(bad,spec,before))
        self.assertIsNone(gr.validate_edit(turn(member="notes.md"),spec,before))

    def test_usage(self):
        v=accounting(dict(input_tokens=34,output_tokens=4097,output_tokens_details={"reasoning_tokens":4000}))
        self.assertEqual(v.completion_tokens,4097)
        for u in [None,{},dict(input_tokens=80),dict(input_tokens=20,output_tokens=False),
                  dict(input_tokens=50,output_tokens=1,total_tokens=53)]:
            with self.assertRaises(InvalidTurn):
                accounting(u)

    async def test_terminal_event(self):
        for evt in ["response.incomplete","error",None,"response.failed","response.completed"]:
            s=SimStream(evt)
            client=NS(responses=NS(create=AsyncMock(return_value=s)))
            if evt=="response.completed":
                self.assertEqual((await request(client,"example",[],[gr.PROPOSAL]))["accounting"].completion_tokens,4096)
            else:
                with self.assertRaises(InvalidTurn):
                    await request(client,"example",[],[gr.PROPOSAL])
            self.assertTrue(s.closed)
            client.responses.create.assert_awaited_once()

    def test_shape(self):
        d=payload("example",[{"role":"system","content":"task"}],[gr.PROPOSAL])
        self.assertEqual(d["input"][0]["role"],"developer")
        self.assertEqual(d["tools"][0]["type"],"namespace")
        self.assertTrue(d["stream"])
        self.assertFalse(d["store"])
        self.assertNotIn("max_output_tokens",d)

    def test_isolated_development_variants(self):
        with tempfile.TemporaryDirectory() as t:
            common=[]
            for arm in ("Basic","Verify","Controller","Register","Guard"):
                dest=Path(t)/arm
                hashes=run.plan_snapshot("study-model",arm,dest)
                yaml=(dest/"submission.yaml").read_text()
                self.assertIn("model_api: openai-compatible/study-model",yaml)
                self.assertIn('PLE_COMPLETION_GUARD: "'+str(int(arm=="Guard"))+'"',yaml)
                self.assertFalse(any("login" in file or ".env" in file for file in hashes))
                self.assertLessEqual(sum((dest/file).stat().st_size for file in ("controller.policy","general.py")),4096)
                hashes.pop("submission.yaml")
                common.append(hashes)
            self.assertTrue(all(a==common[0] for a in common))
            with self.assertRaises(ValueError):
                run.plan_snapshot("x\nbad: test","Basic",Path(t)/"injection")


@skipIf(os.name=="nt","Task-side operations use Linux directory descriptors")
class Repair(IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.dst=self.root/"package.zip"
        self.src=self.root/"draft.md"
        self.src.write_text("Verified design basis")
        with zipfile.ZipFile(self.dst,"w") as z:
            z.writestr("summary.md","keep this")
        self.original=self.dst.read_bytes()
        self.left=21600
        s=NS(instruction=f"Write \x60{self.dst}\x60 containing exactly these two files:\n1. \x60summary.md\x60\n2. \x60basis.md\x60\n",
             workdir=str(self.root),time_left=lambda:self.left,cancelled=asyncio.Event())
        self.g=General(s,NS(),True,False)
        self.a=NS(general=self.g,bash=self.bash,session=s,finish_margin=180)
        self.guard=self.a.guard=gr.Guard(self.a)
        self.assertEqual(self.guard.spec['files'],["summary.md","basis.md"])
        self.guard.propose=AsyncMock(return_value=turn())
        self.left=600
        self.tools=0

    async def bash(self,command,timeout_sec):
        self.tools+=1
        p=await asyncio.create_subprocess_exec("bash","-c",command,cwd=self.root,
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        stdout,_=await asyncio.wait_for(p.communicate(),timeout_sec)
        return f"exit code {p.returncode}\n"+stdout.decode()

    async def test_repair_and_reinspection(self):
        self.left=6481
        await self.g.schedule(self.a,False)
        self.assertFalse(self.tools)
        self.left=6480
        await self.g.schedule(self.a,False)
        self.assertEqual(self.g.stats["guard_status"],"ok",self.g.stats)
        with zipfile.ZipFile(self.dst) as z:
            self.assertEqual(z.read("summary.md"),b"keep this")
            self.assertIn("basis.md",z.namelist())
        self.dst.write_bytes(self.original)
        self.g.dirty=True
        await self.g.schedule(self.a,True)
        self.guard.propose.assert_awaited_once()
        self.assertEqual(self.g.stats["guard_status"],"incomplete")

    async def test_oversize(self):
        self.guard.propose.return_value=turn(4097)
        await self.g.schedule(self.a,True)
        self.assertEqual(self.g.stats["repair_result"],"Over token limit")
        self.assertEqual(self.tools,1)
        self.assertEqual(self.g.stats['rejected'],1)
        self.assertEqual(self.original,self.dst.read_bytes())

    async def test_reject_empty_recheck(self):
        self.guard.propose.return_value=turn(text="  ")
        await self.g.schedule(self.a,True)
        self.assertEqual(self.g.stats["rechecked"],1)
        self.assertEqual(self.original,self.dst.read_bytes())
        self.assertFalse(list(self.root.glob(".review-*")))

    async def test_no_new_loss(self):
        with zipfile.ZipFile(self.root/"other.zip","w") as z:
            z.writestr("basis.md","covered")
            z.writestr("summary.md","different")
        self.guard.propose.return_value=turn(member="",source="other.zip",text="")
        await self.g.schedule(self.a,True)
        self.assertEqual(self.original,self.dst.read_bytes())

    async def test_cancel_and_reserve(self):
        self.left=539
        await self.g.schedule(self.a,False)
        self.guard.propose.assert_not_awaited()
        self.assertEqual(self.tools,1)
        self.g.s.cancelled.set()
        await self.g.schedule(self.a,True)
        self.assertEqual(self.tools,1)

    async def test_boundary_and_source(self):
        self.left=540
        self.guard.propose.return_value=turn(source="draft.md",text="")
        await self.g.schedule(self.a,True)
        self.assertEqual(self.g.stats["guard_status"],"ok")
        self.assertEqual(self.g.stats["repairs"],1)
        self.assertEqual(self.g.stats["rechecked"],1)

    async def test_changed_destination(self):
        async def moved():
            self.dst.write_bytes(b"concurrent change")
            return turn()
        self.guard.propose.side_effect=moved
        await self.g.schedule(self.a,True)
        self.assertEqual(self.dst.read_bytes(),b"concurrent change")

    async def test_valid_unchanged(self):
        with zipfile.ZipFile(self.dst,"a") as z:
            z.writestr("basis.md","existing")
        original=self.dst.read_bytes()
        await self.g.schedule(self.a,True)
        self.guard.propose.assert_not_awaited()
        self.assertEqual(original,self.dst.read_bytes())

    async def test_unknown_no_attempt(self):
        self.a.bash=AsyncMock(return_value="exit code 127\nunavailable")
        await self.g.schedule(self.a,True)
        self.guard.propose.assert_not_awaited()
        self.assertEqual(self.g.stats["guard_status"],"unknown")

    async def test_restore_missing_path(self):
        with zipfile.ZipFile(self.dst,"a") as z:
            z.writestr("basis.md","existing")
        target=self.root/"output"/"package.zip"
        self.g.path=self.guard.spec["path"]=str(target)
        self.guard.propose.return_value=turn(member="",source=str(self.dst),text="")
        await self.g.schedule(self.a,True)
        self.assertEqual(target.read_bytes(),self.dst.read_bytes())
        self.assertEqual(self.g.stats["repair_result"],"Verified and saved")

    async def test_unrelated_assignment(self):
        self.g.active=False
        self.assertEqual(self.guard.summary("done"),"done")
