import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, IsolatedAsyncioTestCase
from unittest.mock import patch, AsyncMock

from tools import delivery_review_replay as sim, run
from delivery_review import DeliveryReview, REMINDER
from harness import Policy


class Trigger(TestCase):
    def setUp(self):
        self.left = 1200
        self.session = SimpleNamespace(time_left=lambda:self.left,
            workdir="/task",instruction="Submit /task/out/design.zip.",cancelled=asyncio.Event())
        self.policy = Policy("verify")
        self.review = DeliveryReview(self.session,self.policy,True)

    def issue(self):
        return self.review.reminder(self.session,180)

    def test_wait_for_elapsed_or_action_threshold_once(self):
        for _ in range(15):
            self.review.observe("bash",{},self.left)
            self.assertFalse(self.issue())
        self.review.observe("read_file",{},self.left)
        self.assertEqual(self.issue(),REMINDER)
        self.assertFalse(self.issue())
        self.assertEqual(self.policy.reviews,0)
        self.assertLess(len(REMINDER.encode()),256)
        self.assertNotIn("/task",REMINDER)

    def test_time_only_current_edit_and_invalidation(self):
        path = "/task/out/design.zip"
        self.policy.files[path] = "ok"
        self.left = 900
        self.review.observe("check_file",{"path":path}, self.left)
        self.assertFalse(self.issue())
        self.policy.invalidate()
        self.review.observe("bash",{},self.left)
        self.assertEqual(self.issue(),REMINDER)
        metrics = self.policy.metrics()
        self.assertEqual(metrics["archive_first_ok_seconds"],300)
        self.assertEqual(metrics["archive_stale"],1)
        self.assertNotIn(path,json.dumps(metrics))

    def test_no_confirmation_from_basename(self):
        self.policy.files["design.zip"] = "ok"
        self.left = 900
        self.review.observe("check_file",{"path":"design.zip"},self.left)
        self.assertEqual(self.issue(),REMINDER)
        self.assertNotIn("archive_first_ok_seconds", self.policy.metrics())

    def test_no_hint_in_reserve_on_cancellation_or_without_zip(self):
        self.review.observe("bash",{},900)
        self.left = 225
        self.assertFalse(self.issue())
        self.session.cancelled.set()
        self.left = 899
        self.assertFalse(self.issue())
        self.session.cancelled.clear()
        self.session.instruction = "Save output.xlsx"
        self.policy = Policy("verify")
        self.review = DeliveryReview(self.session,self.policy,True)
        for _ in range(16):
            self.review.observe("bash",{},self.left)
        self.assertFalse(self.issue())
        self.assertFalse(self.policy.metrics())

    def test_observer_does_not_share_decisions(self):
        self.left = 600
        self.review.observe("bash",{},600)
        self.assertTrue(self.issue())
        self.left = 1200
        other = DeliveryReview(self.session,Policy("verify"),True)
        self.assertFalse(other.sent)
        self.assertEqual(other.actions,0)

    def test_package_and_exclusions(self):
        with TemporaryDirectory() as root:
            def snapshot(name,**opts):
                return run.snapshot("qwen4","verify",Path(root)/name,**opts)
            self.assertNotIn("delivery_review.py",snapshot("default"))
            a,b = [snapshot(arm,delivery_review=arm) for arm in ("off","on")]
            self.assertIn("delivery_review.py",a)
            self.assertEqual([key for key in a if a[key]!=b[key]],["submission.yaml"])
            for opts in ({"register":True},{"strict":True},{"context_fit":"off"},
                         {"source_index":"off"},{"feedback":"combined"}):
                with self.assertRaises(ValueError):
                    snapshot("other",delivery_review="on",**opts)
            for model,policy in (("qwen4","base"), ("opus","verify")):
                with self.assertRaises(ValueError):
                    run.snapshot(model,policy,Path(root)/"unused",delivery_review="on")


class Scripted(IsolatedAsyncioTestCase):
    def test_reusable_computation_requires_independent_current_evidence(self):
        evidence = dict(unit="N", revision="B", force=13000)
        self.assertTrue(sim.reusable(evidence))
        self.assertFalse(sim.reusable(evidence, loads_kn=(5,9)))
        self.assertFalse(sim.reusable(None))
        for bad in (dict(unit="kN"),dict(revision="A"),dict(force=13),
                    dict(force=float("nan")),dict(force=True),dict(approved=True)):
            self.assertFalse(sim.reusable({**evidence,**bad}))

    async def test_blind_prefix_and_action_cost(self):
        original = await sim.study()
        rows = await sim.signal_study(original)
        self.assertTrue(rows["blind"]["same_prefix"])
        self.assertFalse(rows["current"]["same_prefix"])
        self.assertTrue(rows["charged"]["same_prefix"])
        self.assertEqual(rows["current"]["gains"],["missing","corrupt"])
        self.assertEqual(rows["current"]["losses"],[])
        self.assertEqual(rows["charged"]["gains"],[])
        self.assertEqual(rows["charged"]["losses"],["two_steps"])
        for name in ("missing","false_negative"):
            self.assertEqual(rows[name]["gains"],[])
        self.assertEqual(rows["false_positive"]["losses"],["two_steps"])
        self.assertEqual({r["operations"] for r in rows.values()},{120})
        self.assertFalse(any(r["cases"]["wrong_value"]["acceptable"] for r in rows.values()))

    async def test_action_cost_and_failure_controls(self):
        r = await sim.study()
        self.assertEqual({name for name,row in r.items() if row["change"]>0},{"missing","corrupt"})
        self.assertEqual({name for name,row in r.items() if row["change"]<0},{"two_steps"})
        for name, row in r.items():
            self.assertEqual(row["off"]["decisions"],row["on"]["decisions"])
            self.assertNotIn("archive_reminders",row["off"]["metrics"])
            self.assertEqual(row["on"]["metrics"].get("archive_reminders",0),int(name!="short"))
        wrong = r["wrong_value"]["on"]
        self.assertFalse(wrong["acceptable"])
        self.assertEqual(wrong["metrics"]["archive_first_ok_action"],17)
        self.assertEqual(wrong["metrics"]["archive_stale"],1)
        self.assertFalse(r["ignores"]["on"]["exists"])

    async def test_normal_finish_and_compaction_keep_both_reviews(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, PLE_POLICY="verify",
                PLE_STRICT="0", PLE_REGISTER="0", PLE_DELIVERY_REVIEW="1",
                PLE_SOURCE_INDEX="off", PLE_CONTEXT_FIT="0", PLE_FEEDBACK="original"):
            session = sim.Scratch(tmp,"missing")
            agent = sim.serve.Agent(session)
            reply = sim.serve.Reply()
            reply.calls = {i:dict(id=str(i),name="bash",arguments='{"command":"work"}',
                                  extra={},function_extra={}) for i in range(16)}
            reply.finish = "tool_calls"
            answer = sim.serve.Reply()
            answer.finish = "stop"
            answer.text = "Unresolved."
            agent.prompt_tokens = agent.compact_at()+1
            async def compact():
                agent.messages[-1]["content"] = "summary"
            agent.compact = AsyncMock(side_effect=compact)
            agent.complete = AsyncMock(side_effect=[reply,answer,answer])
            self.assertEqual(await agent.run(),"Unresolved.")
            self.assertEqual(agent.complete.await_count,3)
            agent.compact.assert_awaited_once()
            self.assertEqual(agent.messages[-4]["content"],"summary"+REMINDER)
            self.assertEqual(agent.policy.reviews,1)
            agent.policy.files["missing"] = "unverified"
            self.assertTrue(agent.policy.review())
            self.assertFalse(agent.policy.review())
