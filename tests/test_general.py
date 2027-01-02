import asyncio
import contextlib
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, AsyncMock
from tools import delivery_review_replay as sim, run
from general import CHECK, REPAIR


class ControllerTests(IsolatedAsyncioTestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.s = sim.Scratch(d.name, "missing")
        self.tmp = Path(d.name)

    def agent(self, on=True, **extra):
        values = dict(PLE_POLICY="base", PLE_CONTROLLER=str(int(on)), PLE_STRICT="0",
                      PLE_REGISTER="0", PLE_SOURCE_INDEX="off", PLE_CONTEXT_FIT="0",
                      PLE_FEEDBACK="original", PLE_METRICS="0")
        with patch.dict(os.environ, {**values, **extra}):
            a = sim.serve.Agent(self.s)
            a.finish_margin = 90
            return a

    def test_isolation(self):
        a,b = (run.snapshot('qwen4','base',self.tmp/k,controller=k,metrics=True) for k in ('on','off'))
        self.assertEqual(set(a),set(b))
        self.assertEqual([k for k in a if a[k]!=b[k]],['submission.yaml'])
        self.assertNotIn("general.py",run.snapshot("qwen4","base",self.tmp/"normal"))
        self.assertEqual(self.agent().tools,self.agent(False).tools)
        self.assertLessEqual(len(self.agent().general.ctrl.raw)+(self.tmp/"on"/"general.py").stat().st_size,4096)
        with self.assertRaises(ValueError):self.agent(PLE_POLICY="verify")
        with self.assertRaises(ValueError):self.agent(PLE_STRICT="1")
        for mode in (dict(register=True),dict(strict=True),dict(source_index="off"),dict(delivery_review="on")):
            with self.assertRaises(ValueError):run.snapshot("qwen4","base",self.tmp/"bad",controller="on",**mode)

    async def test_real_check_repair_and_distance(self):
        a = self.agent()
        g = a.general
        self.assertFalse(await g.schedule(a,False))
        self.s.remaining = 1000
        self.assertIn(REPAIR,await g.schedule(a,False))
        self.assertEqual(g.stats["failures"],1)
        self.assertFalse(await g.schedule(a,False))
        self.s.package()
        g.observe("bash",{},"",{})
        self.assertFalse(await g.schedule(a,True))
        self.assertEqual(g.stats["checks"],2)
        self.assertEqual(g.stats["rechecks"],1)
        self.assertEqual(g.stats["repair_steps"],1)
        self.assertEqual(g.stats["first_ok"],1)
        self.assertFalse(await g.schedule(a,True))

    async def test_wrong_answer_is_still_readable(self):
        a = self.agent()
        self.s.package(wrong=True)
        before = self.s.path.read_bytes()
        self.assertIn(CHECK,await a.general.schedule(a,True))
        self.assertEqual(before,self.s.path.read_bytes())
        self.assertFalse(sim.acceptable(self.s.path))
        self.assertEqual(a.general.stats["misses"],0)
        self.assertEqual(a.general.stats["passed"],0)

    async def test_no_guess_no_leakage(self):
        self.s.instruction += " Also check /outside/another.zip."
        a = self.agent(PLE_METRICS="1")
        log = io.StringIO()
        with contextlib.redirect_stderr(log):
            self.assertIn(CHECK,await a.general.schedule(a,True))
        self.assertEqual(self.s.calls,0)
        self.assertNotIn(".zip",log.getvalue())

    async def test_reserve_cancel_and_nonfile_task(self):
        a = self.agent()
        self.s.remaining = 160
        self.assertFalse(await a.general.schedule(a,True))
        self.s.remaining = 1000
        self.s.cancelled.set()
        self.assertFalse(await a.general.schedule(a,True))
        self.s.cancelled.clear()
        self.s.instruction = "Give a short answer."
        a = self.agent()
        self.assertFalse(await a.general.schedule(a,True))
        self.assertEqual(self.s.calls,0)

    async def test_normal_agent_on_off(self):
        for enabled in (False,True):
            a = self.agent(enabled)
            reply = sim.serve.Reply()
            reply.text = "Finished."
            reply.finish = "stop"
            a.complete = AsyncMock(return_value=reply)
            self.assertEqual(await a.run(),"Finished.")
            self.assertEqual(a.complete.await_count,1+int(enabled))
            self.assertEqual(a.general.stats["cues"],int(enabled))
            self.assertEqual(a.general.stats["checks"],int(enabled))

    async def test_policy_controls_action(self):
        a = self.agent()
        with patch.object(a.general.ctrl,"action",return_value="finish") as action:
            self.assertFalse(await a.general.schedule(a,True))
            action.assert_called_once()
            self.assertEqual(self.s.calls,0)

    async def test_transport_cancel_is_not_a_failed_check(self):
        a = self.agent()
        a.bash = AsyncMock(side_effect=sim.serve.taskbridge.Cancelled())
        with self.assertRaises(sim.serve.taskbridge.Cancelled):
            await a.general.schedule(a,True)
        self.assertEqual(a.general.stats["cues"],0)

    def test_conservative_claim_excludes_qualifiers(self):
        g = self.agent().general
        for text in ["", "Some checks passed.", "All checks pass except load 5.",
                     "All requirements met. My design has unresolved issues."]:
            g.claim(text)
            self.assertNotIn("claim",g.stats)
        g.claim("All hard constraints have been satisfied.")
        self.assertEqual(g.stats["claim"],1)
