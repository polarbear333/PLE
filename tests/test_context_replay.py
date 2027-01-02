"""Development-only request fitting. Simulated endpoint, no model calls."""
import asyncio
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
from unittest import IsolatedAsyncioTestCase, mock

from tools import context_replay as sim, run

serve = sim.serve


class Retry(IsolatedAsyncioTestCase):
    def test_numeric_contract(self):
        good = sim.refusal(26000,6000,30000)
        self.assertEqual(serve.fit_retry(good,6000),2976)
        for error in (good+good,sim.refusal(26000,2500,30000),
                      sim.refusal(29000,6000,30000),sim.refusal(25000,8000,30000),
                      "maximum context length is 30000", "HTTP 500", good[:-1]):
            self.assertIsNone(serve.fit_retry(error,6000))

    async def test_compaction_vs_shorter_answer(self):
        case = (21000,15000,30000)
        for mode in ("stream","http"):
            a,b = [await sim.replay(case,fit,mode=mode) for fit in (False,True)]
            self.assertFalse(a["retained"])
            self.assertTrue(b["retained"])
            self.assertEqual(b["caps"],[32000,7976])
            self.assertEqual(b["timed"],a["requests"])
            self.assertEqual(b["fit"],1)
            self.assertEqual(b["next_cap"],32000)
            self.assertFalse(b["clipped"])
            long = await sim.replay(case,True,answer=9000,mode=mode)
            self.assertTrue(long["clipped"])
            self.assertFalse((await sim.replay(case,False,answer=9000,mode=mode))["clipped"])

    async def test_one_retry_then_fallback(self):
        data = await sim.replay((21000,15000,30000),True,repeated=True)
        self.assertEqual(data["caps"],[32000,7976,32000])
        self.assertFalse(data["retained"])
        self.assertEqual(data["fit"],1)

    async def test_deadline_cancel_and_ordinary_bad_request(self):
        err = serve.StreamBadRequest(sim.refusal(21000,15000,30000))
        with mock.patch.dict(os.environ,PLE_CONTEXT_FIT="1"):
            for error,expected,left in ((err,serve.OutOfTime,10),
                    (asyncio.CancelledError(),asyncio.CancelledError,600),
                    (serve.StreamBadRequest("malformed"),serve.StreamBadRequest,600)):
                agent = serve.Agent(Obj(time_left=lambda:left))
                agent.stream = mock.AsyncMock(side_effect=error)
                with self.assertRaises(expected):
                    await agent.complete(reserve=20)
                self.assertEqual(agent.stream.await_count,1)
                self.assertEqual(agent.policy.counts["context_fit_retries"],0)

    async def test_no_recovery_from_auth_or_server_status_as_size(self):
        import httpx2
        with mock.patch.dict(os.environ,PLE_CONTEXT_FIT="1"), mock.patch.object(serve,"RETRY_WAITS",()):
            for code in (401,500):
                agent = serve.Agent(Obj(time_left=lambda:600))
                response = httpx2.Response(code,request=httpx2.Request("POST","https://local.invalid"))
                exc = serve.openai.APIStatusError(sim.refusal(21000,15000,30000),
                                                   response=response,body=None)
                agent.stream = mock.AsyncMock(side_effect=exc)
                with self.assertRaises(serve.openai.APIStatusError):
                    await agent.complete()
                self.assertEqual(agent.policy.counts["context_fit_retries"],0)

    def test_dry_snapshots_are_equivalent_outside_switch(self):
        with TemporaryDirectory() as tmp:
            a,b = [run.snapshot("qwen4","base",Path(tmp)/arm,context_fit=arm)
                   for arm in ("off","on")]
            self.assertEqual([k for k in a if a[k]!=b[k]],["submission.yaml"])
            with self.assertRaises(ValueError):
                run.snapshot("opus","base",Path(tmp)/"third",context_fit="on")
