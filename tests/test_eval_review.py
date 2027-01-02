"""Synthetic reporting checks. No model, benchmark, browser or network required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools import eval_review as report


class Review(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "experiments").mkdir()

    def sample(self, label, value, *, measured=True, judge="fixed", time=60, error=False):
        s = {"id": "design", "kind": "ok", "score": value, "measured": measured,
             "seconds": time, "tokens": {"input": 100, "cache": 80, "output": 10},
             "trial": "fixture/jobs/dev/design__test"}
        meta = dict(label=label, model_api="A<B", policy=label[0], entry_commit="frozen",
                    sha256={"serve.py": label[0]}, kit_commit="kit", tasks="design")
        data = dict(model="A<B", judge_model=judge, tasks_revision="r1", complete=measured,
                    tasks=[s], unmeasured=[] if measured else ["design"], submission_dir=label)
        (self.root / "experiments" / (label + ".json")).write_text(json.dumps(meta))
        run = self.root / "runs" / label
        run.mkdir(parents=True, exist_ok=True)
        (run / "results.json").write_text(json.dumps(data))
        if error:
            folder = run / s["trial"] / "agent"
            folder.mkdir(parents=True)
            (folder / "serve.log").write_text("private text\nharness error: RuntimeError: BadRequestError\n")

    def test_missing_is_not_zero(self):
        self.sample("a", .25)
        self.sample("b", 0, measured=False)
        with self.assertRaises(ValueError):
            report.write_report(self.root, "missing.html", [("a", "b")])
        self.assertFalse((self.root / "experiments" / "missing.html").exists())
        self.sample("b", 0, time=None, error=True)
        html = report.pair_report(self.root, [("a", "b")])
        self.assertIn("-25.000 points", html)
        self.assertIn("0.00%", html)
        self.assertIn("A&lt;B", html)
        self.assertNotIn("private text", html)
        self.assertIn("<td>1</td><td>0</td><td>Unknown</td><td>110</td>", html)
        self.assertIn("<td>0</td><td>1</td><td>60</td><td>110</td>", html)

    def test_repeats_and_conflicting_conditions(self):
        self.sample("a1", .25)
        self.sample("b1", .50)
        self.sample("a2", .75)
        self.sample("b2", .25)
        pairs = [("a1", "b1"), ("a2", "b2")]
        html = report.pair_report(self.root, pairs)
        self.assertIn("-12.500 points", html)
        self.assertIn("+25.00 / -50.00", html)
        self.sample("b2", .25, judge="changed")
        with self.assertRaises(ValueError):
            report.pair_report(self.root, pairs)

    def test_create_only_in_experiments(self):
        self.sample("a", .25)
        self.sample("b", .5)
        pairs = [("a", "b")]
        out = report.write_report(self.root, "review.html", pairs)
        self.assertEqual(out.parent, self.root / "experiments")
        self.assertNotIn("<script", out.read_text(encoding="utf-8"))
        with self.assertRaises(FileExistsError):
            report.write_report(self.root, "review.html", pairs)
        for name in ("../entry/out.html", "x.png", "runs/x.html"):
            with self.assertRaises(ValueError):
                report.write_report(self.root, name, pairs)

    def test_only_the_last_two_arms_are_paired(self):
        data = dict(total=10, by_status={"FPP": 1, "UPP": 2, "PPU": 3, "PFP": 4})
        result = report.transitions(data)
        self.assertEqual(result, {"PP": 3, "PU": 3, "FP": 4})
        case = dict(transitions=data, scores=[.3, .24, .28])
        self.assertIn("4 gained · 3 lost · 3 kept", report.historical_flips(case))
        with self.assertRaises(ValueError):
            report.historical_flips(dict(case, scores=[.3, .24, .1]))
        for bad in ({"PP": 10}, {"XYZ": 10}, {"FPP": 9}, {"PPP": -1}, {"PPP": True}):
            with self.assertRaises(ValueError):
                report.transitions(dict(data, by_status=bad))

    def test_no_invented_coverage_or_tokens(self):
        with self.assertRaises(ValueError):
            report.profile({"score": .2}, (5, 3, 3), 10, "")
        with self.assertRaises(ValueError):
            report.profile({"score": .3}, (5, 2, 3), 10, "")
        with self.assertRaises(ValueError):
            report.bar([("cached", 25, "teal"), ("other", -5, "gold")])
