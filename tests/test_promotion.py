import asyncio
from fractions import Fraction
import os
from pathlib import Path
import sys
from types import SimpleNamespace as Obj
from unittest import IsolatedAsyncioTestCase, mock
from tools.promotion import decision, seconds
from tools.next_trials import schedule
from tools.live_status import render
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"entry"))


class Audit(IsolatedAsyncioTestCase):
    def test_pending_is_not_zero(self):
        with tempfile.TemporaryDirectory() as d:
            page=render(Path(d),Path(d),True)
            self.assertIn("0/2 | — | Pending",page)
            self.assertNotIn("0.00%",page)
            self.assertNotIn("changed mean",page)

    def test_forecast(self):
        def report(h):
            return {"pairs":[[{"measured":2,"times_reported":2,"agent_seconds":h*7200,
                                "harness_errors":0}]*2]}
        self.assertEqual(schedule([report(2)],120)["next_step"],"register")
        self.assertEqual(schedule([report(2)],85)["next_step"],"export")
        self.assertEqual(schedule([report(2),report(5)],145)["next_step"],"preserve_partial")
        with self.assertRaises(ValueError):
            schedule([report(0)],145)

    def test_matched_thresholds(self):
        def pair(name,score=.49,time=90):
            return {name:({"score":.50,"model":100,"wall":200},
                          {"score":score,"model":time,"wall":210})}
        held=[pair("held",.51,99)]*2
        self.assertTrue(decision([pair("x")]*2,held,True)["efficiency"])
        self.assertFalse(decision([pair("x",time=89),pair("x",time=91)],held,True)["efficiency"])
        self.assertTrue(decision([pair("x",.53,None)]*2,held,True)["performance"])
        self.assertFalse(decision([pair("x",.53,None)]*2,held,True)["efficiency"])
        self.assertFalse(decision([pair("x",.53)]*2,held,False)["performance"])
        self.assertFalse(decision([pair("x",.53)],held,True)["performance"])
        with self.assertRaises(ValueError):
            decision(held,held,True)
        combined=pair("x",time=80)|pair("y",time=100)
        self.assertEqual(decision([combined]*2,held,True)["pilot"]["saving"],Fraction(1,10))

    def test_interrupted_attempt(self):
        record={"prompt_ms":140,"predicted_ms":60,"client_seconds":8}
        self.assertEqual(seconds([record],1),Fraction(1,5))
        self.assertIsNone(seconds([record,{"client_seconds":1}],2))
        self.assertIsNone(seconds([record],2))

    async def test_chunk_before_usage(self):
        import serve
        async def chunks():
            yield Obj(usage=None,choices=[],timings={"prompt_ms":300,"predicted_ms":700})
            yield Obj(usage=Obj(prompt_tokens=6),choices=[])
        session=Obj(time_left=lambda:10, final_message="withheld")
        with mock.patch.dict(os.environ,PLE_METRICS="1",PLE_STRICT="1"), \
                mock.patch.object(serve.client.chat.completions,"create",
                                  mock.AsyncMock(return_value=chunks())):
            agent=serve.Agent(session)
            agent.responses=False
            await agent.stream([], "auto", 0, "")
            self.assertEqual(seconds(agent.timings,1),1)
            self.assertEqual(session.final_message,"withheld")
            async def cancelled():
                yield Obj(usage=None,choices=[])
                raise asyncio.CancelledError()
            serve.client.chat.completions.create.return_value=cancelled()
            with self.assertRaises(asyncio.CancelledError):
                await agent.stream([], "auto", 0, "model claim")
            self.assertEqual(session.final_message,"withheld")
            self.assertIsNone(seconds(agent.timings,2))
