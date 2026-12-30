"""Synthetic kit records only. Nothing here is a PLE measurement."""
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from tools.compare_trials import DEADLINE, compare, forecast
from tools.stage1_report import report, plot


class Comparison(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "experiments").mkdir()

    def put(self, label, scores, *, meta=None, run=None, row=None):
        rows = [dict(id=t, measured=True, score=v, kind="ok", seconds=1800,
                     tokens=dict(input=10, cache=9, output=2)) for t, v in scores.items()]
        rows[0].update(row or {})
        data = dict(tasks=rows, model="engine", judge_model="fixed", tasks_revision="frozen",
                    complete=True, unmeasured=[], submission_dir=str(self.root / "work" / label))
        data.update(run or {})
        exp = dict(label=label, model_api="engine", policy=label[0], entry_commit=label,
                   sha256={"harness.py": label[0]}, kit_commit="kit", tasks=",".join(scores))
        exp.update(meta or {})
        (self.root / "experiments" / f"{label}.json").write_text(json.dumps(exp))
        path = self.root / "runs" / label
        path.mkdir(exist_ok=True, parents=True)
        (path / "results.json").write_text(json.dumps(data))

    def test_score_usage_and_coverage(self):
        self.put("a", {"a": 0, "b": .4, "c": .2})
        self.put("b", {"c": .2, "b": .2, "a": .5}, row=dict(seconds=None, tokens=None, kind="harness"))
        result = compare(self.root, [("a", "b")])
        self.assertEqual(result["coverage"], "3/29")
        self.assertEqual(result["mean_delta_pp"], 10)
        self.assertEqual([result[k] for k in ("gains", "ties", "losses")], [1, 1, 1])
        self.assertIsNone(result["positive_after_each_removal"])
        a, b = result["pairs"][0]
        self.assertEqual(a["tokens"], 36)
        self.assertEqual((b["tokens_reported"], b["agent_seconds"], b["harness_errors"]), (2, 3600, 1))

    def test_repeat_weighting_and_sensitivity(self):
        pairs = [("a1", "b1"), ("a2", "b2"), ("a3", "b3")]
        for (a, b), values in zip(pairs, [{"x": .7, "y": .4}, {"x": .1, "y": .4}, {"y": .4}]):
            self.put(a, dict.fromkeys(values, .3))
            self.put(b, values)
        result = compare(self.root, pairs)
        self.assertEqual(result["mean_delta_pp"], 10)
        self.assertEqual(result["leave_pair_out_pp"], [-5, 25, 10])
        self.assertFalse(result["positive_after_each_removal"])
        self.assertEqual(result["tasks"]["x"]["pair_delta_pp"], {"1": 40, "2": -20})
        self.assertEqual(result["tasks"]["y"]["repeats"], 3)

    def test_reject_invalid_pairs(self):
        self.put("a", {"x": .2})
        for case in [dict(run={"judge_model": "other"}), dict(run={"tasks_revision": "other"}),
                     dict(meta={"kit_commit": "other"}), dict(meta={"limits": {"seconds": 10}}),
                     dict(meta={"model_api": "other"}, run={"model": "other"}),
                     dict(row={"measured": False}), dict(run={"complete": False}),
                     dict(meta={"tasks": "all"}), dict(meta={"tasks": "y"}),
                     dict(row={"score": True}), dict(row={"score": float("nan")}),
                     dict(run={"artifacts": True}), dict(run={"submission_dir": ""}),
                     dict(run={"tasks_revision": None})]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.put("b", {"x": 0}, **case)
                compare(self.root, [("a", "b")])
        self.put("b", {"y": .2})
        for pair in [("a", "b"), ("a", "a"), ("a", "../other")]:
            with self.assertRaises(ValueError):
                compare(self.root, [pair])

    def test_frozen_repeats(self):
        for label in ["a1", "a2", "b1", "b2"]:
            self.put(label, {"x": .3 if label.startswith("a") else .6})
        pairs = [("a1", "b1"), ("a2", "b2")]
        self.assertTrue(compare(self.root, pairs)["positive_after_each_removal"])
        self.put("b2", {"x": .6}, meta={"sha256": {"harness.py": "changed"}})
        with self.assertRaises(ValueError):
            compare(self.root, pairs)

    def test_forecast(self):
        now = DEADLINE - timedelta(hours=10)
        reserve = [4, 1, 1, 2, 1]
        self.assertFalse(forecast(reserve, now=now)["freeze_before_next_pair"])
        observed = [[{"agent_seconds": 3600}, {"agent_seconds": 3600}]]
        self.assertTrue(forecast(reserve, observed, now)["freeze_before_next_pair"])
        for bad in (-1, 0, float("inf")):
            with self.assertRaises(ValueError):
                forecast([4, 1, 1, 2, bad], now=now)

    def test_partial_report_distinguishes_missing_from_zero(self):
        pair = ("a", "b")
        self.put("a", {"x": 0, "y": 0}, row={"measured": False, "kind": "not run"},
                 run={"complete": False, "unmeasured": ["x"]})
        body, points = report(self.root, pair)
        self.assertEqual(points, [("a", "y", 30, 0)])
        self.assertIn("unmeasured (not run) | —", body)
        self.assertEqual(body.count("0.0000%"), 1)
        self.assertIn("Awaiting a kit checkpoint", body)
        self.assertIn("withheld", body)
        with self.assertRaises(ValueError):
            report(self.root, ("x", "../unsafe"))

    def test_progress_complete_pair_and_figure(self):
        self.put("a", {"x": .5})
        self.put("b", {"x": .25})
        body, points = report(self.root, ("a", "b"))
        self.assertIn("-25.0000 percentage points", body)
        path = self.root / "chart.png"
        plot(points, path)
        self.assertTrue(path.read_bytes().startswith(b"\x89PNG"))
        self.put("b", {"x": .25}, run={"judge_model": "another"})
        with self.assertRaises(ValueError):
            report(self.root, ("a", "b"))
