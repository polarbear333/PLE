import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from entry.output_pages import OutputPages, PAGE, CAPACITY, THRESHOLD
from tools import delivery_review_replay as sim, run
from tools.context_cost import replay


class Pages(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_lossless_readback(self):
        pages = OutputPages()
        raw = "α²\t" * 2100 + "REV B, 3.40 ± .02 kN" + "λ\n" * 3000
        shown = pages.preview("read_file", raw)
        self.assertIn("out1", shown[:400])
        self.assertNotIn("REV B", shown)
        self.assertIn("REV B, 3.40 ± .02 kN", pages.read("out1", 0, find="REV B"))
        self.assertIn("No exact match", pages.read("out1", 6500, find="REV B"))
        data = "".join(pages.read("out1", i).split("\n", 1)[1]
                       for i in range(0, len(raw), PAGE))
        self.assertEqual(data, raw)
        self.assertEqual(pages.used, len(raw.encode()))
        self.assertIn("outside", pages.read("out1", len(raw)))
        for offset in (-1, False, "x", 2.0):
            self.assertIn("invalid", pages.read("out1", offset))
        self.assertIn("Unknown", OutputPages().read("out1", 0))

    def test_bounds_and_failures(self):
        pages = OutputPages()
        for text in ("exit code 1\n", "exit code 0 (timed out)\n", "error: "):
            self.assertIsNone(pages.preview("bash", text + "x" * 20000))
        self.assertIsNone(pages.preview("write_file", "x" * 7000))
        self.assertIsNone(pages.preview("read_file", "x" * THRESHOLD))
        pages.preview("read_file", "first" + "x" * 7000)
        pages.used = CAPACITY - 8000
        self.assertIsNone(pages.preview("read_file", "界" * 7000))
        self.assertIn("first", pages.read("out1", 0))
        self.assertEqual(pages.counts["bypassed"], 1)
        self.assertEqual(pages.counts["paged"], 1)

    async def test_agent_control_and_paging(self):
        s = sim.Scratch(str(self.root), "missing")
        text = "exit code 0\n" + "x" * 6000 + "middle" + "y" * 4000
        env = dict(PLE_POLICY="base", PLE_CONTROLLER="0", PLE_METRICS="1")
        for enabled in (False, True):
            with patch.dict(os.environ, dict(env, PLE_OUTPUT_PAGES=str(int(enabled)))):
                agent = sim.serve.Agent(s)
            tools = [t["function"]["name"] for t in agent.tools]
            self.assertEqual(tools.count("read_output"), int(enabled))
            agent.bash = AsyncMock(return_value=text)
            result = await agent._run_tool("bash", {"command": "test"})
            if enabled:
                self.assertNotIn("middle", result)
                self.assertTrue(result.startswith("exit code 0\n"))
                found = await agent._run_tool("read_output", dict(ref="out1", offset=0, find="middle"))
                self.assertIn("middle", found)
                self.assertEqual(agent.general.stats["recalls"], 1)
                self.assertEqual(agent.general.stats["paged"], 1)
                agent.bash.assert_awaited_once()
            else:
                self.assertEqual(text, result)
        with patch.dict(os.environ, dict(env, PLE_OUTPUT_PAGES="1", PLE_CONTROLLER="1")):
            with self.assertRaises(ValueError):
                sim.serve.Agent(s)

    def test_matching_and_export_isolation(self):
        a,b = (run.plan_snapshot("fixture", arm, self.root / arm, context_study=True)
               for arm in ("Basic", "Paged"))
        self.assertEqual(set(a), set(b))
        self.assertEqual([k for k in a if a[k] != b[k]], ["submission.yaml"])
        self.assertIn("output_pages.py", a)
        self.assertNotIn("output_pages.py", run.snapshot("astra", "base", self.root/"export"))
        with self.assertRaises(ValueError):
            run.plan_snapshot("fixture", "Paged", self.root/"other")
        with self.assertRaises(ValueError):
            run.snapshot("qwen4", "verify", self.root/"mixed", output_pages="on")

    def test_character_replay(self):
        r = replay([10000, 80])
        self.assertEqual(r["basic_replayed_chars"], 20080)
        self.assertEqual(r["paged_replayed_chars"], 20080 - 2*r["omitted_chars"])
        with self.assertRaises(ValueError):
            replay([True])
