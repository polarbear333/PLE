"""Synthetic controls for Iteration 5. No model or grader calls."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase, mock

from tools import run, discover
from guard import Requirement, Universe, Check, Version, digest
from decision import Controller, frozen
from recovery import Archive
from strict import bind, installation, run_strict
from compute import calculate
from harness import Policy


def rule(name="demand", level=3, **kw):
    return Requirement(name,True,"spec","100","design","kN",level,"governing","overload",("clause",),**kw)


def example(data, world):
    values = json.loads(data)
    return {r.key:Check("pass" if value<=int(r.revision) else "fail",
            max(0,value/int(r.revision)-1),r.source)
            for r,value in zip(world.requirements,values)}, -sum(values)


def version(*states):
    return Version(1,"x",1,tuple(Check(s,witness="test") for s in states))


class Protections(TestCase):
    def test_transition_table(self):
        for level in range(5):
            world = Universe((rule(level=level),))
            for state in ("unknown","fail","stale","conflict","pass"):
                self.assertEqual(world.eligible(version(state),version("pass"),world.gates()),
                                 state=="pass" or level in (1,2))
                self.assertEqual(world.eligible(version(state),version("fail"),world.gates()),
                                 state=="pass" or level!=4)
        self.assertFalse(world.feasible(version("pass")))
        self.assertFalse(world.eligible(version(),version("pass"),world.gates()))

    def test_corrob_and_dependencies(self):
        r = replace(rule(level=1,hazard=True),confidence="model")
        world = Universe((r,rule("b",4,depends=("demand",))))
        self.assertEqual(r.severity(),0)
        self.assertTrue(world.gates()[0].absolute)
        self.assertFalse(world.gates("G1")[0].absolute)
        self.assertTrue(world.gates("G0")[0].preserve)
        self.assertEqual(world.gates("G3")[0].severity,4)
        self.assertEqual(world.affected(["demand"]),{0,1})
        with self.assertRaises(ValueError):
            Universe((r,r))

    def test_replay_controls(self):
        for i in (0,23,701,889):
            a=discover.generate(i)
            self.assertEqual(a, discover.generate(i))
            for g in ("G0","G1","G2","G3"):
                cases=[(a,discover.observe(a),discover.options(a,g))]
                rows=[discover.measure(cases,Controller(discover.source(e))) for e in discover.CONTROLS]
                self.assertEqual(len({r["abstained"] for r in rows}),1)
                if rows[0]["abstained"]:
                    self.assertIsNone(rows[0]["mean"])
                else:
                    for r in rows:
                        self.assertAlmostEqual(r["mean"]+r["eviction"]+r["exclusion"],
                                               max(a.scores)-a.scores[r["selected"][0]])
        self.assertFalse(discover.options(discover.generate(0),"G2"))

    def test_policy_cap_and_authority(self):
        raw=b"rank=p\n"
        self.assertEqual(Controller(raw.ljust(4096)).score({"p":3}),3)
        for bad in [raw.ljust(4097), b"rank=official_score", b"rank=p.__class__",
                    b"rank=open('file')", b"rank=2**99", b"rank=1\npublish=1",b"rank=1\r\n"]:
            with self.assertRaises(ValueError):
                Controller(bad)
        self.assertEqual(calculate("4*3+1"),13)
        with self.assertRaises(ValueError):
            calculate("open('x')")
        self.assertLessEqual(len(frozen().raw),4096)

    def test_review_interventions(self):
        for feedback in ("original","priority","group","combined"):
            for count in (0,9,10,15):
                for valid in (False,True):
                    p=Policy("verify",register=True,feedback=feedback)
                    p.files["file"]="ok"
                    p.saved_checks["LIMIT_X"]="ok" if valid else "failed"
                    for j in range(count):
                        p.register.records[str(j)]=dict(document="spec",clause=str(j),revision="1",scope="a")
                        p.register.results[str(j)]="unverified fields: revision"
                    for _ in range(2):
                        self.assertEqual("LIMIT_X" in p.review(),
                            not valid and (feedback!="original" or count<10))
                    self.assertEqual(len(p.register.issues()),count)
                    self.assertFalse(p.review())

    def test_strict_snapshot_and_default(self):
        with tempfile.TemporaryDirectory() as d:
            dst=Path(d)
            control=run.snapshot("qwen4","base",dst/"control")
            trial=run.snapshot("qwen4","base",dst/"trial",strict=True,backend="E3")
            self.assertNotIn("worker.py",control)
            self.assertEqual(trial["controller.policy"],digest(frozen().raw))
            self.assertIn("scipy==",(dst/"trial"/"requirements.txt").read_text())
            self.assertFalse(any("experiments" in f for f in trial))


class Recovery(IsolatedAsyncioTestCase):
    def archive(self,mode="provisional"):
        return Archive(Universe((rule(),rule("b",2,depends=("demand",))),complete=True),
                       example,frozen(),mode)

    def test_incumbent_revalidation(self):
        a=self.archive()
        good=a.stage(b"[98,80]")
        a.stage(b"[104,30]")
        a.checkpoint()
        self.assertEqual(a.incumbent,good)
        self.assertEqual(a.restore().data,good.data)
        old=a.history[:]
        world=a.world
        a.revise(replace(world,epoch=2,requirements=(replace(rule(),revision="95"),
                                                   world.requirements[1])))
        self.assertIsNone(a.incumbent)
        self.assertEqual(a.history[:len(old)],old)
        self.assertEqual(a.current.version.checks[1].state,"stale")
        self.assertEqual(a.evidence[0],world)
        self.assertEqual(a.restore().version.checks[0].state,"fail")

    def test_recovery_modes_and_integrity(self):
        for mode in ("forward","verified","provisional"):
            a=self.archive(mode)
            a.stage(b"[99]")
            a.checkpoint()
            a.stage(b"[108]")
            if mode=="provisional":
                self.assertEqual(a.restore().data,b"[99]")
                a.partial=(replace(a.partial[0],data=b"[12]"),)
                with self.assertRaises(ValueError):
                    a.restore()
            else:
                with self.assertRaises(ValueError):
                    a.restore()
            b=self.archive(mode)
            self.assertFalse(b.history or b.choices())

    def test_pareto_capacity(self):
        a=self.archive()
        for j in range(10):
            a.stage(json.dumps([101+j,120-j]).encode())
            a.checkpoint()
        self.assertEqual(len(a.partial),5)
        a.stage(b"[101,101]")
        a.checkpoint()
        self.assertEqual(len(a.partial),1)

    async def test_delivery(self):
        a=self.archive()
        seen=[]
        async def put(data):
            seen.append(data)
            return data
        async def finish(t=20,cancel=False):
            return await a.deliver(put,lambda:t,lambda:cancel)
        a.stage(b"[98]")
        self.assertIn("Withheld",await finish(0))
        self.assertIn("Withheld",await finish(cancel=True))
        a.stage(b"[102]")
        self.assertIn("Withheld",await finish())
        self.assertFalse(seen)
        a.stage(b"[95]")
        self.assertIn("Provisional",await finish())
        a.stage(b"[94,80]")
        a.stage(b"[109,98]")
        self.assertIn("Verified",await finish())
        self.assertEqual(seen,[b"[95]",b"[94,80]"])
        async def stop(data):
            raise asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await a.deliver(stop,lambda:1,lambda:False)
        self.assertIn("unconfirmed",a.last)

    def test_atomic_install(self):
        if sys.platform!="linux":
            self.skipTest("Linux task container")
        with tempfile.TemporaryDirectory() as d:
            for name in ("../design","/abs","a/b",".."):
                with self.assertRaises(ValueError):
                    installation(name,b"ok")
            def install(blob):
                return subprocess.run(["bash","-c",installation("design",blob)],cwd=d,
                                      capture_output=True).returncode
            self.assertEqual(install(b"first"),0)
            self.assertNotEqual(install(b"second"),0)
            self.assertEqual((Path(d)/"design").read_bytes(),b"first")

    async def test_strict_route(self):
        import serve
        doc=json.dumps(dict(output="out.json",revision="a",limits={
            "load":dict(limit=100,op="<=",unit="kN")}))
        name,world,verify=bind(doc)
        self.assertFalse(world.feasible(version("unknown")))
        with self.assertRaises(ValueError):
            verify(b'{"load":90,"load":110}',world)
        with self.assertRaises(ValueError):
            bind("Use this text. "+doc)
        sess=SimpleNamespace(instruction=doc,workdir="/app",time_left=lambda:300,
            cancelled=asyncio.Event(),exec=mock.AsyncMock(return_value={"exit_code":0}),
            read_file=mock.AsyncMock(return_value=b'{"load":90}'))
        with mock.patch.dict(os.environ,PLE_STRICT="1",PLE_POLICY="base"):
            agent=serve.Agent(sess)
            for name in ("bash","mcp_call","write_file","edit_file"):
                self.assertIn("disabled",await agent.run_tool(name,{}))
            self.assertFalse(sess.exec.called)
            calls={0:dict(id="t",name="stage",arguments=json.dumps({"text":'{"load":90}'}))}
            agent.complete=mock.AsyncMock(side_effect=[SimpleNamespace(calls=calls,
                message=lambda:{"role":"assistant","content":"untrusted success"}),
                SimpleNamespace(calls={})])
            self.assertIn("confirmed",await run_strict(agent,serve.tool))
            self.assertNotIn("untrusted",sess.final_message)
            sess.instruction="Unstructured engineering task"
            self.assertIn("Withheld",await run_strict(agent,serve.tool))
            self.assertEqual(sess.exec.await_count,1)

    async def test_interrupted_acknowledgement_and_revision(self):
        a=self.archive()
        a.stage(b"[98,90]")
        started=asyncio.Event()
        async def publish(data):
            started.set()
            await asyncio.sleep(60)
        job=asyncio.create_task(a.deliver(publish,lambda:10,lambda:False))
        await started.wait()
        self.assertIn("unconfirmed",a.last)
        job.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await job
        self.assertIn("unconfirmed",a.last)
        async def bad_readback(data):
            return data+b"x"
        self.assertIn("unconfirmed",await a.deliver(bad_readback,lambda:10,lambda:False))

    def test_exact_decimals_and_missing_values(self):
        _,world,verify=bind('{"output":"a.json","limits":{"x":{"unit":"N","limit":1,"op":"<="}},"revision":"B"}')
        store=Archive(world,verify,frozen())
        for data in (b'{"x":1.00000000000000000001}',b'{}'):
            store.stage(data)
            self.assertIsNone(store.select())
        store.stage(b'{"x":1.0}')
        self.assertIsNotNone(store.select())
        with self.assertRaises(ValueError):
            store.stage(b'{"x":true}')
        self.assertIsNone(store.current)

    def test_unresolved_is_not_a_reference_pass(self):
        w=Universe((rule(),))
        self.assertTrue(w.eligible(version("fail"),version("unknown"),w.gates()))
        self.assertFalse(w.eligible(version("fail"),version("pass"),w.gates()))
        self.assertFalse(w.feasible(version("unknown")))
