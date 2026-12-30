"""Finite-budget sensitivity test. All loss units and outcomes are illustrative."""
import argparse
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
from math import sqrt

from offline import OUT, ROOT, record
from harness import priority


@dataclass(frozen=True)
class Probe:
    name: str
    p: float
    impact: float
    cost: int
    # Independent counterfactual loss if the issue is skipped in this scenario.
    missed: int


# Mandatory checks have already been paid for. The ranker sees only the first
# four fields. Outcomes are constructed, not sampled from p.
DEV = {
    "scale": (2, (Probe("units", .2, 8, 2, 8), Probe("caption", .45, 2, 1, 0),
                  Probe("format", .3, 1, 1, 0))),
    "revision": (3, (Probe("spec", .3, 9, 3, 5), Probe("edit", .5, 2, 1, 1),
                     Probe("tag", .4, 1, 1, 0))),
    "both fit": (3, (Probe("tag", .5, 2, 1, 2), Probe("scale", .4, 8, 2, 3))),
    "two defects": (3, (Probe("scope", .4, 5, 3, 0), Probe("unit", .45, 3, 1, 3),
                        Probe("field", .25, 4, 2, 4))),
    "uncertain distractor": (1, (Probe("limit", .15, 10, 1, 6), Probe("name", .5, 1, 1, 0))),
}
RESERVED = {
    "costly evidence": (4, (Probe("drawing", .3, 12, 4, 7), Probe("date", .4, 3, 1, 0),
                            Probe("label", .25, 1, 1, 0))),
    "two cheap repairs": (2, (Probe("annex", .25, 6, 2, 0), Probe("sign", .45, 2, 1, 2),
                              Probe("unit", .3, 2, 1, 2))),
    "fixed order": (2, (Probe("current", .5, 6, 2, 4), Probe("alias", .5, 1, 1, 0))),
    "out of reach": (1, (Probe("spec", .4, 8, 2, 6), Probe("label", .5, 1, 1, 1))),
}
RULES = ("w1", "w0", "w0.5", "w2", "cheap", "entropy")


def score(probe, rule):
    info = priority(probe.p, probe.impact, probe.cost)
    current = info["loss_avoided_per_cost"]
    return {"cheap": -probe.cost, "entropy": info["bits_if_resolved"],
            "w0": current * probe.cost, "w0.5": current * sqrt(probe.cost),
            "w1": current, "w2": current / probe.cost}[rule]


def trial(probes, budget, rule):
    remaining, taken = budget, []
    for q in sorted(probes, key=lambda q: -score(q, rule)):
        if q.cost <= remaining:
            taken.append(q.name)
            remaining -= q.cost
    return dict(taken=taken, cost=budget-remaining,
                residual=sum(q.missed for q in probes if q.name not in taken))


def compare(cases, rules):
    rows = []
    for name, (budget, probes) in cases.items():
        results = {k: trial(probes, budget, k) for k in rules}
        rows.append(dict(name=name, budget=budget, probes=[asdict(p) for p in probes], results=results))
    summary = {}
    for k in rules:
        outcomes = [r["results"][k] for r in rows]
        delta = [out["residual"] - row["results"]["w1"]["residual"]
                 for out, row in zip(outcomes, rows)]
        summary[k] = dict(residual=sum(o["residual"] for o in outcomes),
                          cost=sum(o["cost"] for o in outcomes),
                          lookups=sum(len(o["taken"]) for o in outcomes),
                          better=sum(x < 0 for x in delta), worse=sum(x > 0 for x in delta),
                          ties=delta.count(0))
    return rows, summary


def select(summary):
    # The incumbent appears first, so ties cannot trigger a change.
    eligible = [k for k in RULES if k in summary and not summary[k]["worse"]]
    return min(eligible, key=lambda k: summary[k]["residual"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--frozen", type=str, help="Development run label for a reserved comparison")
    args = parser.parse_args()
    if args.frozen:
        origin = json.loads((OUT / args.frozen / "report.json").read_text(encoding="utf8"))
        if origin["phase"] != "ranking-dev":
            parser.error("Expected a frozen development report")
        for name in ("tools/probes.py", "entry/harness.py"):
            if sha256((ROOT / name).read_bytes()).hexdigest() != origin["files"][name]:
                parser.error("The policy or cases changed after selection")
        challenger = origin["summary"]["choice"]
        rows, summary = compare(RESERVED, tuple(dict.fromkeys(("w1", challenger))))
        summary["choice"] = select(summary)
        summary["frozen"] = args.frozen
        record(args.label, "ranking-reserved", rows, summary)
    else:
        rows, summary = compare(DEV, RULES)
        summary["choice"] = select(summary)
        record(args.label, "ranking-dev", rows, summary)
