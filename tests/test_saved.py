"""Protected synthetic comparisons for the task-local verifier."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"entry"), str(ROOT/"tools")]
from controls import bash
from harness import Policy
from offline import FIELD, LIMIT, compare_sources, verdict
import replays as cases


class SavedChecks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "a user's $(echo) result.json"
        self.saved = dict(path=str(self.path), **FIELD)
        self.p = Policy("joint")

    async def check(self, body, **kwargs):
        self.path.write_text(body, encoding="utf8")
        return await verdict(self.p, saved=self.saved, **LIMIT, **kwargs)

    async def test_export_regressions(self):
        for name, body, expected in cases.EXPORTS:
            with self.subTest(name=name):
                self.assertEqual(await self.check(body), expected)

    async def test_repair_and_manual_value_cannot_erase_failure(self):
        self.assertEqual(await self.check(cases.EXPORTS[2][1]), "fail")
        self.assertEqual(await verdict(self.p, value=1, unit="ratio", **LIMIT), "pass")
        self.assertIn("saved: failed", self.p.snapshot())
        self.assertIn("criterion", self.p.review())
        self.assertEqual(await self.check(cases.EXPORTS[1][1]), "pass")
        self.assertNotIn("criterion", self.p.snapshot())
        self.p.invalidate()
        self.assertIn("saved: stale", self.p.snapshot())
        self.assertNotIn("criterion", Policy("joint").snapshot())

    async def test_binding_cases_and_ablation(self):
        rows = await compare_sources(self.path, True)
        for row in rows:
            self.assertEqual(row["matched"], row["expected"], row["name"])
            self.assertEqual(row["removed"], row["first"])

    async def test_equivalent_limits_and_unresolved_binding(self):
        self.path.write_text(cases.EXPORTS[0][1], encoding="utf8")
        row = cases.A2_OTHER
        binding = dict(**cases.TARGET, constraints=[row, dict(row, limit=.25, limit_unit="ratio")])
        self.assertEqual(await verdict(self.p, saved=self.saved, binding=binding), "pass")
        binding["constraints"].append(cases.A2)
        self.assertEqual(await verdict(self.p, saved=self.saved, binding=binding), "unknown")
        self.assertEqual(await verdict(self.p, saved=self.saved, **LIMIT), "unknown")
        self.assertIn("unverified", self.p.snapshot())
        binding["constraints"] = [row]
        self.assertEqual(await verdict(self.p, saved=self.saved, binding=binding), "pass")
        self.assertNotIn("criterion", self.p.snapshot())

    async def test_exact_path_tokens_and_external_unit(self):
        self.path.write_text('{"x/y":{"~z ":[0.25]}}', encoding="utf8")
        locator = dict(path=str(self.path), pointer="/x~1y/~0z /0")
        self.assertEqual(await verdict(self.p, saved=locator, unit="ratio", **LIMIT), "pass")
        for pointer in ("/x~1y/~0z /-1", "/x~1y/~0z /00", "/x~1y/~0z /1", "/x~2y", "x"):
            with self.subTest(pointer=pointer):
                self.assertEqual(await verdict(self.p, saved=dict(locator, pointer=pointer),
                                               unit="ratio", **LIMIT), "unknown")

    async def test_bad_input_and_size_are_recoverable(self):
        for body in ('{"yield":25,"unit":"%","x":NaN}', '{"yield":1e900,"unit":"%"}',
                     cases.EXPORTS[0][1] + " " * 1048576):
            self.assertEqual(await self.check(body), "unknown")
        for args in (dict(value=25), dict(unit="%"), dict(binding={})):
            self.assertEqual(await self.check(cases.EXPORTS[0][1], **args), "unknown")
        self.assertEqual(await self.check(cases.EXPORTS[0][1]), "pass")

    async def test_protocol_dispatch_and_freshness(self):
        import serve
        session = SimpleNamespace(limits={}, time_left=lambda: None,
                                  exec=AsyncMock(), workdir="/app")
        with patch.dict(os.environ, PLE_POLICY="verify"):
            agent = serve.Agent(session)
        # No such local file. Only the simulated task response supplies the number.
        args = dict(key="pressure", saved=dict(path="/app/out.json", pointer="/pressure"),
                    unit="kPa", op="<=", limit=1, limit_unit="MPa")
        session.exec.return_value = dict(exit_code=0, output='["1000", ""]')
        self.assertTrue(json.loads(await agent.run_tool("check_limit", args))["pass"])
        self.assertIn("/app/out.json", session.exec.await_args.args[0])
        self.assertIn("/pressure", session.exec.await_args.args[0])
        await agent.run_tool("bash", {"command": "true"})
        self.assertIn("saved: stale", agent.policy.review())
        session.exec.return_value = dict(exit_code=0, output='["1001", ""]')
        self.assertFalse(json.loads(await agent.run_tool("check_limit", args))["pass"])
        session.exec.return_value = dict(exit_code=0, timed_out=True, output='["1", ""]')
        self.assertIn("incomplete", await agent.run_tool("check_limit", args))
        self.assertEqual(agent.policy.saved_checks["pressure"], "unverified")

    async def test_scalar_close_to_boundary_retains_digits(self):
        self.path.write_text(cases.EXPORTS[6][1], encoding="utf8")
        result = await self.p.call("check_limit", dict(key="exact", saved=self.saved, **LIMIT), bash)
        answer = json.loads(result)
        self.assertFalse(answer["pass"])
        self.assertEqual(answer["observed"], "24.99999999999999999")
