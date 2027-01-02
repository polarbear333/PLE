"""Offline tests. No provider, browser, server or user data required."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import plan_monitor as monitor


def run(arm, **values):
    row = dict(id=arm.lower(), task="Wind", arm=arm, status="complete",
               matched=True, grade_ok=True, score=0.50)
    row.update(values)
    return row


def pair(*rows):
    return monitor.public_state({"runs": list(rows)})["runs"]


class Snapshot(unittest.TestCase):
    def test_all_control_arms_distinct_and_measured_zero(self):
        rows = pair(run("Basic", score=0), run("Verify", score=0.125),
                    run("Controller", score=0.33), run("Guard", score=0.32),
                    run("Register", score=0.25))
        self.assertEqual([r["delta_pp"] for r in rows], [None, 12.5, 33.0, -1, 12.5])
        self.assertEqual(rows[0]["score"], 0)
        self.assertIsNone(rows[0]["model_s"])

    def test_reject_unmatched_invalid_ungraded_and_incomplete_pairs(self):
        for change in (dict(task="Heat"), dict(model="other"), dict(status="interrupted"),
                       dict(status="excluded"), dict(status="queued"), dict(grade_ok=False),
                       dict(grade_ok=None), dict(score=None), dict(score=1.2),
                       dict(matched=False), dict(matched=None), dict(id="basic"),
                       dict(id=""), dict(score=True), dict(match_id="unknown"),
                       dict(control_id="other")):
            with self.subTest(change=change):
                self.assertIsNone(pair(run("Basic"), run("Verify", **change))[-1]["delta_pp"])
        self.assertIsNone(pair(run("Basic", status="interrupted"), run("Verify"))[-1]["delta_pp"])
        self.assertIsNone(pair(run("Basic"), run("Basic", id="other"),
                               run("Verify"))[-1]["delta_pp"])

    def test_reference_disambiguation_and_matching_id(self):
        a, b = run("Controller", matched=None), run("Controller", id="retry")
        c = run("Guard", score=0.75, matched=None, control_id=a["id"])
        self.assertEqual(pair(a, b, c)[-1]["delta_pp"], 25)
        self.assertIsNone(pair({**a, "matched": False}, b, c)[-1]["delta_pp"])
        a.update(match_id="g1")
        c.update(match_id="g1", control_id="")
        self.assertEqual(pair(a, b, c)[-1]["delta_pp"], 25)
        self.assertIsNone(pair(a, b, {**c, "match_id": "g2"})[-1]["delta_pp"])

    def test_bad_or_missing_metrics_cannot_turn_into_zero(self):
        item = pair(run("Basic", score=0, model_s=float("inf"), wall_s=float("nan"),
                        client_s=-5, inputs=3, outputs=0, cached=4, tools="5",
                        checks=0.3, requests=False, silent_eligible=1, silent_failures=2))[0]
        for key in ("model_s", "wall_s", "client_s", "cached", "tools", "checks",
                    "requests", "silent_failures", "first_verified_s"):
            self.assertIsNone(item[key])
        self.assertEqual(item["inputs"], 3)
        self.assertEqual(item["outputs"], 0)
        self.assertEqual(item["score"], 0)
        self.assertIsNone(pair(run("Basic", status="queued", score=0))[0]["score"])
        self.assertIsNone(pair(run("Basic", grade_ok=False, score=0))[0]["score"])
        self.assertEqual(pair(run("Basic", status="interrupted", grade_ok=True, score=0))[0]["score"], 0)
        json.dumps(item, allow_nan=False)

    def test_redaction_and_no_executable_user_text(self):
        injection = '</script><script>alert("Unexpected")</script>'
        state = {"phase": "Tests", "message": injection, "private_key": "secret-value",
                 "runs": [run("Basic", model_output="secret-value")],
                 "tests": [{"name": "Access", "detail": "Bearer secret-value"}],
                 "events": [{"at": "now", "message": "access_token=secret-value"}]}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            monitor.write(p, state)
            html = (p / "index.html").read_text("utf8")
            feed = (p / "status.json").read_text("utf8")
            self.assertNotIn("secret-value", html + feed)
            self.assertNotIn(injection, html)
            self.assertNotIn("innerHTML", html)
            self.assertEqual(json.loads(feed)["message"], injection)
            self.assertIn("credentials:'omit'", html)
            self.assertIn("location.protocol==='http:'", html)
            self.assertEqual(html.count("fetch("), 1)
            self.assertIn("fetch('./status.json'", html)
            self.assertNotIn("https://", html)
            self.assertEqual(html.split('application/json">', 1)[1].split("</script>")[0], feed)
            self.assertEqual({f.name for f in p.iterdir()}, {"status.json", "index.html"})

    def test_replace_is_atomic_and_cleans_interrupted_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "monitor"
            monitor.write(p, {"phase": "Offline"})
            with patch.object(monitor.os, "replace", side_effect=OSError("offline")):
                with self.assertRaises(OSError):
                    monitor.write(p, {"phase": "Do not publish"})
            self.assertEqual(json.loads((p / "status.json").read_text())["phase"], "Offline")
            self.assertEqual(len(list(p.iterdir())), 2)
            monitor.write(p, {"phase": "Connected"})
            self.assertEqual(json.loads((p / "status.json").read_text())["phase"], "Connected")

    @unittest.skipUnless(shutil.which("node"), "optional browser script validation uses Node")
    def test_client_runs_offline_and_filters_rows(self):
        # Tiny DOM mock exercises the actual embedded client without serving a page.
        script = re.search(r"<script>\s*(.*?)</script>", monitor._PAGE, re.S)[1]
        state = monitor.public_state({
            "phase": "Ready", "updated": "2027-01-01T12:00:00Z",
            "runs": [run("Basic", score=0, requests=2, inputs=800, cached=120, silent_eligible=1, silent_failures=1),
                     run("Verify", score=0.15, requests=5),
                     run("Guard", task="Heat", status="queued", score=None)],
            "tests": [{"name": "Limit", "status": "passed"}],
            "events": [{"at": "now", "message": "Ready"}]})
        js = r"""
const assert = require('node:assert/strict');
global.fetch = () => { throw Error('Unexpected network operation'); };
const location={protocol:'file:',hostname:''};
class Element {
 constructor(){this.children=[];this.dataset={};this.style={};this.textContent=''}
 replaceChildren(...n){this.children=n}
 append(...n){this.children.push(...n)}
 setAttribute(k,v){this[k]=v}
 contains(){return false}
 querySelector(){return null}
}
const dom={};
const document = {
 createElement:()=>new Element(),
 getElementById:id=>dom[id]||(dom[id]=new Element())
};
document.getElementById('snapshot').textContent=JSON.stringify(STATE);
""".replace("STATE", json.dumps(state))
        js += script + r"""
assert.equal(dom.phase.textContent,'Ready');
assert.equal(dom.trials.children.length,3);
assert.equal(dom.trials.children[0].children[3].textContent,'0.00%');
assert.equal(dom.trials.children[1].children[4].textContent,'+15.00 pp');
assert.equal(dom.guard.children.at(-1).children[1].textContent,'100.00% (1 / 1)');
assert.equal(dom.nTests.textContent,'1 of 1 passed');
assert.equal(dom.inputs.children[0].children[2].textContent,'800');
assert.equal(dom.uncached.children[0].children[2].textContent,'680');
dom.scope.onclick({target:{tagName:'BUTTON',textContent:'Heat'}});
assert.equal(dom.trials.children.length,1);
assert.equal(dom.trials.children[0].children[3].textContent,'—');
assert.equal(dom.detail.hidden,true);
dom.trials.children[0].onclick();
assert.equal(dom.detail.hidden,false);
dom.timeScope.onclick({target:{tagName:'BUTTON',textContent:'Model'}});
assert.match(dom.times.children[0].textContent,/unproven/);
"""
        res = subprocess.run(["node", "-"], input=js, text=True, encoding="utf8",
                             capture_output=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == "__main__":
    unittest.main()
