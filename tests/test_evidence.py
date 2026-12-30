"""Synthetic coverage and target selection regressions. No network or model."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "entry"), str(ROOT / "tools")]
from evidence import CASES, CELLS, MONTH, digest, facts, matrix, summarize
from evidence_ablation import ARMS, pair
from replay_previous import GOLDEN


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(CASES.read_text(encoding="utf8"))
        cls.runs = {arm: asyncio.run(matrix(*args)) for arm, args in ARMS.items()}

    def test_frozen_ground_truth_and_position_only(self):
        self.assertEqual(sha256(CASES.read_bytes()).hexdigest(),
                         "f20ce44c82f59b1d6e92ed8cf37808d8a322bf2686cbfbd32046d15502cd121e")
        self.assertEqual(len({c["scope"] for c in self.cases}), 12)
        for c in self.cases:
            valid = [r for r in c["sources"] if r[2] <= MONTH]
            authoritative = max(valid, key=lambda r: r[1])
            self.assertEqual(c["target"], authoritative[0])
            limits = authoritative[3]
            self.assertEqual(c["truth"], "unresolved" if len(set(limits)) > 1 else
                             "pass" if min(limits) >= 48 else "fail")
            left, right = facts(c, True), facts(c, False)
            self.assertEqual(left, right)
            self.assertEqual(list(left)[15], c["target"])
            self.assertEqual(list(right)[16], c["target"])
            self.assertEqual([i for i, (a,b) in enumerate(zip(left, right)) if a != b], [15,16])

    def test_original_matrix(self):
        rows = self.runs["control"]
        self.assertEqual(digest(rows), "6d4f3de0a35d5a36d3c9a467bc1e53d4708fb2789422fdb3c25593440bccd58b")
        cells = summarize(rows)
        for metric, expected in [
            ("coverage", [12,12,0,0]), ("supported", [12,8,0,0]),
            ("correct", [12,9,2,3]), ("wrong_source_pass", [0,3,0,7]),
            ("false_pass", [0,2,0,4]), ("unresolved", [2,2,12,0]),
        ]:
            self.assertEqual([cells[c][metric] for c in CELLS], expected)
        self.assertEqual(cells["outside/supplied"]["calls"]["exec"], 0)
        self.assertEqual(sum(n for n, _ in GOLDEN.values()), 38)

    def test_ablations_use_identical_inputs_and_lookup_budget(self):
        control = self.runs["control"]
        for arm, rows in self.runs.items():
            self.assertEqual(len(rows), 48)
            for row in rows:
                self.assertEqual(row["calls"]["lookup"], 1)
                self.assertEqual(row["calls"]["remember_fact"], 20)
                self.assertLessEqual(len(row["visible"]), 16)
            changes = pair(control, rows)
            self.assertTrue(all(not d["losses"] and not d["new_wrong_pass"] for d in changes.values()))
            self.assertEqual(sum(x["repairs"] for x in changes.values()),
                             {"control": 0, "recall": 20, "date": 4, "both": 28}[arm])
        self.assertEqual(pair(control, self.runs["date"])["outside/select"]["verdict_losses"], 1)

    def test_conflicts_are_not_missing_evidence(self):
        rows = self.runs["both"]
        self.assertTrue(all(x["coverage"] and x["picked"] and x["correct"] for x in rows))
        self.assertEqual(sum(r["reason"] == "conflict" for r in rows), 8)
        self.assertFalse(any(r["excess_unresolved"] for r in rows))
        self.assertFalse(any(r["wrong_source_pass"] for r in rows))
