"""Research-only interventions against a frozen synthetic 2x2 control."""
import argparse
import asyncio
import json

from evidence import (CELLS, choose, inputs, lookup, matrix, summarize)
from offline import OUT, record


async def scoped(policy, scope):
    """Simulate one bounded query, without access to gold metadata or a model."""
    policy.calls["lookup"] += 1
    selected = {}
    for record_ in policy.facts.values():
        fact = json.loads(record_["fact"])
        if fact["scope"] == scope:
            selected[record_["source"]] = fact
            if len(selected) == 16:
                break
    return selected


def effective(visible, scope, month):
    eligible = {k: f for k, f in visible.items() if f["effective"] <= month}
    return choose(eligible, scope, month)


ARMS = {"control": (lookup, choose), "recall": (scoped, choose),
        "date": (lookup, effective), "both": (scoped, effective)}


def pair(before, after):
    changes = {}
    for cell in CELLS:
        a = {r["scope"]: r for r in before if r["cell"] == cell}
        b = {r["scope"]: r for r in after if r["cell"] == cell}
        if a.keys() != b.keys() or len(a) != 12:
            raise ValueError("Missing paired evidence")
        delta = dict(repairs=0, losses=0, new_wrong_pass=0, kept=0, both_unsupported=0,
                     verdict_gains=0, verdict_losses=0)
        for scope, x in a.items():
            y = b[scope]
            for key in ("pool", "truth", "target", "initial"):
                if x[key] != y[key]:
                    raise ValueError("Unmatched " + key)
            category = ("kept" if y["supported"] else "losses") if x["supported"] else (
                "repairs" if y["supported"] else "both_unsupported")
            delta[category] += 1
            delta["verdict_gains"] += int(y["correct"] and not x["correct"])
            delta["verdict_losses"] += int(x["correct"] and not y["correct"])
            delta["new_wrong_pass"] += int(y["wrong_source_pass"] and not x["wrong_source_pass"])
        changes[cell] = delta
    return changes


async def compare(label, baseline):
    prior = json.loads((OUT / baseline / "report.json").read_text(encoding="utf8"))
    if prior["phase"] != "compact-2x2" or prior["summary"]["inputs"] != inputs():
        raise ValueError("Expected original matrix and identical case definitions")
    rows, summary = [], {}
    for arm, (query, rule) in ARMS.items():
        result = await matrix(query, rule)
        if arm == "control" and result != prior["rows"]:
            raise ValueError("Control no longer reproduces")
        changes = pair(prior["rows"], result)
        summary[arm] = dict(cells=summarize(result), paired=changes,
                            protected=all(v["losses"] == v["new_wrong_pass"] == 0
                                          for v in changes.values()))
        rows.extend(dict(arm=arm, **r) for r in result)
    record(label, "compact-ablation", rows, dict(inputs=inputs(), control=baseline, arms=summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--control", required=True)
    args = parser.parse_args()
    asyncio.run(compare(args.label, args.control))
