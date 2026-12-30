"""Protect outcomes, including the case that rejected cheaper cost weighting."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "entry"), str(ROOT / "tools")]
from harness import Policy
from offline import compare_exports, compare_edits
from probes import DEV, RESERVED, RULES, compare, select


class Retention(unittest.IsolatedAsyncioTestCase):
    async def test_second_layout_is_now_a_regression_suite(self):
        with TemporaryDirectory() as folder:
            rows = await compare_exports(Path(folder) / "result.json", Policy, True)
        self.assertEqual(len(rows), 6)
        for row in rows:
            self.assertEqual(row["saved"], row["expected"], row["name"])

    async def test_both_edits_need_a_new_comparison(self):
        with TemporaryDirectory() as folder:
            rows = await compare_edits(Path(folder) / "result.json", Policy)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertTrue(row["saved"]["review"])
            self.assertEqual(row["saved"]["final"], row["expected"])

    def test_reject_aggregate_gain_with_one_loss(self):
        _, dev = compare(DEV, RULES)
        challenger = select(dev)
        self.assertEqual(challenger, "w0.5")
        rows, held = compare(RESERVED, ("w1", challenger))
        self.assertLess(held[challenger]["residual"], held["w1"]["residual"])
        self.assertEqual(held[challenger]["worse"], 1)
        self.assertEqual(select(held), "w1")
        for row in rows:
            for out in row["results"].values():
                self.assertLessEqual(out["cost"], row["budget"])

    def test_retain_incumbent_on_ties(self):
        _, summary = compare({"tie": DEV["both fit"]}, RULES)
        self.assertEqual(select(summary), "w1")
