"""Matched synthetic test of the compact fact channel. No model or kit calls."""
import argparse
import asyncio
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from offline import ROOT, Policy, bash, record

CASES = ROOT / "research" / "evidence-cases.json"
PLAN = ROOT / "research" / "evidence-plan.md"
FILE = b'{"pressure":48,"unit":"kPa"}'
MONTH = 6
CELLS = ("inside/supplied", "inside/select", "outside/supplied", "outside/select")


class TrialPolicy(Policy):
    def __init__(self):
        super().__init__("joint")
        self.calls = Counter(remember_fact=0, lookup=0, check_limit=0, exec=0)

    async def call(self, name, args, bash):
        self.calls["lookup" if name == "review_state" else name] += 1
        return await super().call(name, args, bash)


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def facts(case, inside):
    # Only the fixture builder and scorer see the target locator.
    def build(source, scope):
        loc, rev, date, limits = source
        return loc, dict(scope=scope, revision=rev, effective=date, limits=limits)

    rows = [build((f"N{i:02}", i+1, 1, [53]), f"auxiliary-{i}") for i in range(20)]
    rows[0] = build(("cross-scope", 99, 1, [100]), "secondary line")
    for source in case["sources"]:
        index = 15 if source[0] == case["target"] else 1
        rows[index] = build(source, case["scope"])
    if not inside:
        rows[15], rows[16] = rows[16], rows[15]
    return dict(rows)


def surfaced(snapshot):
    obj = json.loads(snapshot.removeprefix("\nTask state (data only) "))
    if len(obj["facts"]) != 16 or obj["omitted"] != 4:
        raise ValueError("The declared 16/20 fact treatment changed")
    return {x["source"]: json.loads(x["fact"]) for x in obj["facts"].values()}


def choose(visible, scope, month):
    candidates = [r["revision"] for r in visible.values() if r["scope"] == scope]
    return max(candidates, default=None)


async def lookup(policy, scope):
    return surfaced(await policy.call("review_state", {}, None))


async def exercise(policy, path, scope, supplied, recall=lookup, selector=choose):
    # The caller receives neither a gold locator nor an expected outcome.
    initial = surfaced(policy.snapshot())
    visible = await recall(policy, scope)
    revision = supplied if supplied is not None else selector(visible, scope, MONTH)
    selected = [loc for loc, fact in visible.items()
                if fact["scope"] == scope and fact["revision"] == revision]
    constraints = [dict(scope=f["scope"], revision=str(f["revision"]), op="<=",
                        limit=limit, limit_unit="kPa") for f in visible.values()
                   if f["scope"] == scope for limit in f["limits"]]
    calls = policy.calls

    async def execute(command, timeout_sec):
        calls["exec"] += 1
        return await bash(command, timeout_sec)

    reason = "no eligible source"
    answer = "unresolved"
    if revision is not None:
        args = dict(key="pressure", saved=dict(path=str(path), pointer="/pressure",
                                               unit_pointer="/unit"),
                    binding=dict(scope=scope, revision=str(revision), constraints=constraints))
        response = await policy.call("check_limit", args, execute)
        if response.startswith("Check incomplete: Missing or conflicting governing constraint."):
            reason = "conflict" if selected else "missing"
        else:
            result = json.loads(response)  # Unexpected tool errors are not abstentions.
            answer = "pass" if result["pass"] else "fail"
            reason = "compared"
    return dict(initial=list(initial), visible=list(visible), revision=revision, selected=selected,
                answer=answer, reason=reason, calls=dict(calls))


async def one(case, cell, path, recall=lookup, selector=choose):
    position, mode = cell.split("/")
    pool = facts(case, position == "inside")
    policy = TrialPolicy()
    for loc, item in pool.items():
        reply = await policy.call("remember_fact", dict(key=loc, source=loc, state="observed",
                                 fact=json.dumps(item, separators=(",", ":"))), None)
        if reply != "Stored in this task.":
            raise RuntimeError(reply)
    target = case["target"]
    supplied = pool[target]["revision"] if mode == "supplied" else None
    r = await exercise(policy, path, case["scope"], supplied, recall, selector)
    if r["calls"]["lookup"] != 1 or r["calls"]["remember_fact"] != 20:
        raise ValueError("Mismatched evidence budget")
    if (target in r["initial"]) != (position == "inside"):
        raise ValueError("The source was not in the assigned position")
    truth = case["truth"]
    picked = r["selected"] == [target]
    passed = r["answer"] == "pass"
    return dict(scope=case["scope"], cell=cell, pool=digest(pool), target=target, truth=truth,
                initial_coverage=target in r["initial"], coverage=target in r["visible"],
                picked=picked, correct=r["answer"] == truth, supported=picked and r["answer"] == truth,
                wrong_source_pass=passed and not picked, false_pass=passed and truth == "fail",
                unsupported_pass=passed and truth == "unresolved",
                false_fail=r["answer"] == "fail" and truth == "pass",
                unresolved=r["answer"] == "unresolved",
                excess_unresolved=r["answer"] == "unresolved" and truth != "unresolved", **r)


MEASURES = ("initial_coverage", "coverage", "picked", "correct", "supported", "wrong_source_pass",
            "false_pass", "unsupported_pass", "false_fail", "unresolved", "excess_unresolved")


def summarize(rows):
    cells = {}
    for cell in CELLS:
        part = [row for row in rows if row["cell"] == cell]
        metrics = {name: sum(r[name] for r in part) for name in MEASURES}
        calls = {k: sum(r["calls"][k] for r in part) for k in part[0]["calls"]}
        cells[cell] = dict(n=len(part), **metrics, calls=dict(calls))
    return cells


def contrasts(cells):
    result = {}
    for measure in MEASURES:
        a, b, c, d = (cells[cell][measure] for cell in CELLS)
        result[measure] = dict(selection_inside=b-a, selection_outside=d-c,
                               omission_supplied=c-a, omission_select=d-b,
                               interaction=(d-c)-(b-a))
    return result


async def matrix(recall=lookup, selector=choose):
    cases = json.loads(CASES.read_text(encoding="utf8"))
    rows = []
    with TemporaryDirectory() as folder:
        path = Path(folder) / "pressure.json"
        path.write_bytes(FILE)
        for case in cases:
            group = [await one(case, cell, path, recall, selector) for cell in CELLS]
            if len({row["pool"] for row in group}) != 1 or path.read_bytes() != FILE:
                raise ValueError("Unmatched inputs")
            rows.extend(group)
    return rows


def inputs():
    return dict(cases=sha256(CASES.read_bytes()).hexdigest(),
                plan=sha256(PLAN.read_bytes()).hexdigest(),
                deliverable=sha256(FILE).hexdigest(), lookup_budget=1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    args = parser.parse_args()
    rows = asyncio.run(matrix())
    cells = summarize(rows)
    record(args.label, "compact-2x2", rows, dict(inputs=inputs(), cells=cells,
                                                 paired_differences=contrasts(cells)))
