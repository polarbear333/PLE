"""Paired synthetic checks of the experimental register profile."""
import json
import os
import asyncio
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

from test_workbook import archive, package, task

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "entry"))
from harness import Policy


REQ = dict(key="load", source="manual p.4", document="Manual", clause="C3", scope="north",
           revision="R2", value="1.5", unit="kN", op="<=", state="confirmed")
COLS = dict(document="A", clause="B", scope="C", revision="D", value="E", unit="F", op="G")


def row(index=4, **changes):
    fields = dict(REQ, value="1500", unit="N")
    fields.update(changes)
    cells = "".join(f'<c r="{col}{index}" t="inlineStr"><is><t>{escape(fields[k])}</t></is></c>'
                    for k, col in COLS.items())
    return f'<row r="{index}">{cells}</row>'


class RegisterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "delivery.zip"
        self.loc = dict(path=str(self.path), sheet="Register", member="out/delivered.xlsx")
        self.policy = Policy("verify", register=True)
        self.assertIn("Recorded", await self.record(REQ))

    async def record(self, *records):
        return await self.policy.call("record_requirements", dict(records=list(records)), task)

    def write(self, rows):
        self.path.write_bytes(archive({self.loc["member"]: package(rows),
                                       "work/draft.xlsx": package(row())}))

    async def check(self, rows, columns=COLS):
        self.write(rows)
        return json.loads(await self.policy.call("check_register", dict(self.loc, columns=columns), task))

    async def test_presence_is_not_coverage(self):
        narrow = dict(document="A", clause="B")
        for rows, status, selected in [(row(), "unverified fields", {"load":4}),
                                       (row(document="Other"), "missing document/clause", {})]:
            result = await self.check(rows, narrow)
            self.assertFalse(result["coverage_complete"])
            self.assertEqual(result["located_rows"], selected)
            self.assertIn(status, result["unresolved"][0])

    async def test_late_omission_visible_before_partial_matches(self):
        records = [dict(REQ, key=f"k{i}", clause=f"S{i}") for i in range(1, 16)]
        await self.record(*records)
        narrow = dict(document="A", clause="B")
        rows = row() + "".join(row(i + 4, clause=f"S{i}") for i in range(1, 15))
        result = await self.check(rows, narrow)
        self.assertEqual(result["unresolved_count"], 16)
        self.assertIn("missing document/clause", result["unresolved"][0])
        self.assertIn("S15", self.policy.review())
        self.assertIn("S15", self.policy.snapshot())
        second = dict(self.loc, columns=narrow, issue_offset=result["next_issue_offset"])
        next_page = json.loads(await self.policy.call("check_register", second, task))
        self.assertIsNone(next_page["next_issue_offset"])
        self.assertEqual(len(set(result["unresolved"] + next_page["unresolved"])), 16)
        self.assertEqual(self.policy.metrics()["missing_rows"], 1)
        self.policy.invalidate()
        self.assertIsNone(self.policy.metrics()["missing_rows"])
        fixed = await self.check(rows + row(19, clause="S15"), narrow)
        self.assertFalse(fixed["coverage_complete"])
        self.assertEqual(fixed["matched_count"], 0)
        self.assertEqual(self.policy.metrics()["omissions_repaired"], 1)
        await self.check(rows, narrow)
        self.assertEqual(self.policy.metrics()["omissions_introduced"], 1)
        await self.check(rows + row(19, clause="S15"), COLS)
        self.assertEqual(self.policy.metrics()["omissions_repaired"], 1)
        self.assertEqual(self.policy.metrics()["matched_rows"], 16)

    async def test_separate_counterexamples_and_repair(self):
        for rows, why in [
            ("", "missing"), (row(scope="south"), "scope mismatch"),
            (row(revision="R1"), "revision mismatch"), (row(op=">="), "operator"),
            (row(value="1500.00000000000000001"), "value or unit"),
            (row(unit="mm"), "value or unit"), (row(unit="yd"), "value or unit"),
            (row()+row(5), "duplicate")]:
            with self.subTest(why=why):
                result = await self.check(rows)
                self.assertFalse(result["coverage_complete"])
                self.assertIn(why, result["unresolved"][0])
        self.assertIn("Manual C3", self.policy.review())
        result = await self.check(row())
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["matched_rows"], {"load":4})
        self.assertEqual([], self.policy.register.issues())
        self.policy.invalidate()
        self.assertIn("needs register check", self.policy.snapshot())
        self.assertFalse((await self.check(""))["coverage_complete"])
        other = await self.policy.call("check_register", dict(self.loc, member="work/draft.xlsx", columns=COLS), task)
        self.assertIn("same final path", other)
        self.assertTrue(self.policy.register.issues())

    async def test_unresolved_sources_atomic_batches_and_isolation(self):
        self.assertIn("incomplete", await self.record(dict(REQ,key="second"), dict(REQ, unit="unknown")))
        self.assertEqual(list(self.policy.register.records), ["load"])
        for state in ("uncertain", "conflict"):
            await self.record(dict(REQ, state=state))
            self.assertIn(state, (await self.check(row()))["unresolved"][0])
        await self.record(REQ, dict(REQ, key="older", revision="R1"))
        self.assertIn("competing", (await self.check(row()))["unresolved"][0])
        fresh = Policy("verify",register=True)
        self.assertFalse(fresh.register.records)
        self.assertNotIn("Manual",fresh.snapshot())
        self.assertIn("incomplete", await fresh.call("check_register", dict(self.loc,columns=COLS), task))

    async def test_malformed_recheck_never_retains_success(self):
        await self.check(row())
        self.path.write_bytes(b"broken")
        for cols in [COLS, dict(COLS,unit="A"), {},dict(COLS,value="bad")]:
            self.assertIn("incomplete",await self.policy.call("check_register",dict(self.loc,columns=cols),task))
            self.assertTrue(self.policy.register.issues())

    async def test_xlsx_limit_and_ablation(self):
        self.write(row())
        limit = dict(key="test", saved=dict(self.loc, cell="E4",unit_cell="F4"),
                     op="<=",limit=1.5,limit_unit="kN")
        baseline = Policy("verify")
        self.assertIn("incomplete", await baseline.call("check_limit",limit,task))
        self.assertNotIn("check_register", baseline.names)
        self.assertTrue(json.loads(await self.policy.call("check_limit",limit,task))["pass"])
        self.write(row(value="1501"))
        self.assertFalse(json.loads(await self.policy.call("check_limit",limit,task))["pass"])
        self.assertIn("incomplete", await self.policy.call("check_limit",dict(limit, unit="N"),task))
        self.assertIn("incomplete", await self.policy.call("check_limit",dict(limit,saved=dict(self.loc,cell="Z7"),unit="N"),task))

    async def test_literal_isolated_from_other_rows(self):
        formula = '<row r="5"><c r="E5"><f>E4+1</f><v>1500</v></c></row>'
        self.write(row() + formula)
        args = dict(key="saved", saved=dict(self.loc, cell="E4", unit_cell="F4"),
                    op="<=", limit=1.5, limit_unit="kN")
        literal = await self.policy.call("check_limit", args, task)
        cached = await self.policy.call("check_limit", dict(args, saved=dict(args["saved"], cell="E5")), task)
        register = await self.policy.call("check_register", dict(self.loc,columns=COLS), task)
        self.write(row() + formula.replace("<f>", '<f t="array" ref="E4:E5">'))
        spill = await self.policy.call("check_limit", args, task)
        for result in (cached, register, spill):
            self.assertIn("formula", result)
        self.assertIn('"pass": true', literal)

    async def test_real_agent_dispatch_and_invalidations(self):
        import serve
        with patch.dict(os.environ, PLE_POLICY="verify", PLE_REGISTER="1"):
            agent = serve.Agent(SimpleNamespace(time_left=lambda:None, limits={}, workdir="/app"))
        agent.bash = task
        self.write(row())
        await agent.run_tool("record_requirements", dict(records=[REQ]))
        check = await agent.run_tool("check_register",dict(self.loc,columns=COLS))
        self.assertTrue(json.loads(check)["coverage_complete"])
        counts = agent.policy.metrics()
        self.assertEqual(counts["fresh_register_reads"], 1)
        self.assertNotIn("Manual", json.dumps(counts))
        self.assertNotIn(str(self.path), json.dumps(counts))
        await agent.run_tool("bash", dict(command="python3 -I -c pass", timeout_sec=3))
        self.assertEqual(agent.policy.metrics()["fresh_register_reads"], 0)
        self.assertIn("needs register check", agent.policy.review())
        self.assertNotIn("check_register", Policy("base", register=True).names)

    async def test_scripted_stream_review_repair_and_recheck(self):
        """Exercise the SDK decoder and serve.solve over a synthetic local WebSocket."""
        import httpx2 as httpx
        import openai
        import serve
        import taskbridge
        from websockets.asyncio.server import serve as server
        from websockets.asyncio.client import connect

        self.write("")
        check = ("check_register",dict(self.loc,columns=COLS))
        inspect = ("check_file",dict(path=str(self.path)))
        turns = [("record_requirements",{"records":[REQ]}), inspect, check, "First attempt",
                 ("bash",{"command":"synthetic-repair"}), inspect, check, "Rechecked"]
        requests = []

        def scripted(request):
            payload = json.loads(request.content)
            requests.append(payload)
            step = turns[len(requests)-1]
            if isinstance(step,str):
                delta, finish = {"content":step}, "stop"
            else:
                name, args = step
                call = dict(index=0, id=f"call_{len(requests)}", type="function",
                            function=dict(name=name,arguments=json.dumps(args)))
                delta, finish = {"tool_calls":[call]}, "tool_calls"
            chunk = dict(id="offline",object="chat.completion.chunk",created=1,model="offline",
                         choices=[dict(index=0,delta=delta,finish_reason=finish)])
            return httpx.Response(200, headers={"content-type":"text/event-stream"},
                                  content=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())

        async def evaluate(ws):
            await ws.send(json.dumps(dict(type="task",protocol=1,instruction="Check the register",workdir="/app")))
            for _ in range(7):
                message = json.loads(await asyncio.wait_for(ws.recv(),10))
                if message["type"]=="done":
                    return message["final_message"]
                self.assertEqual(message["type"],"exec")
                if message["command"]=="synthetic-repair":
                    self.write(row())
                    output="saved"
                else:
                    result = await task(message["command"],30)
                    self.assertTrue(result.startswith("exit code 0\n"))
                    output=result.split("\n",1)[1]
                await ws.send(json.dumps(dict(type="result",id=message["id"],ok=True,
                                              exit_code=0,output=output)))

        log = StringIO()
        client = openai.AsyncOpenAI(api_key="offline",base_url="http://offline.invalid/v1",
                                   http_client=httpx.AsyncClient(transport=httpx.MockTransport(scripted)))
        async def handler(ws):
            await taskbridge._session(ws,serve.solve)
        async with client, server(handler,"127.0.0.1",0) as socket:
            with patch.dict(os.environ,PLE_POLICY="verify",PLE_REGISTER="1",PLE_METRICS="1"), \
                    patch.object(serve,"client",client), patch.object(serve,"MODEL","offline"), redirect_stderr(log):
                port = socket.sockets[0].getsockname()[1]
                async with connect(f"ws://127.0.0.1:{port}",proxy=None) as ws:
                    self.assertEqual(await evaluate(ws),"Rechecked")
        self.assertIn("missing document/clause",requests[4]["messages"][-1]["content"])
        self.assertTrue(json.loads(requests[-1]["messages"][-1]["content"])["coverage_complete"])
        counts=json.loads(log.getvalue().split("PLE_COUNTS ")[-1].splitlines()[0])
        self.assertEqual((counts["review_prompts"], counts["register_reads"], counts["fresh_register_reads"],
                          counts["unresolved"]), (1,2,1,0))
        self.assertNotIn("Manual",log.getvalue())
