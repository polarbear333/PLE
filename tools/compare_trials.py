"""Read-only pstack measurement for matched PLE runs. No policy is promoted."""
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
DEADLINE = datetime(2027, 1, 5, 23, 59, tzinfo=timezone.utc)
DEV_COUNT = 29


def number(x):
    return type(x) in (float, int) and math.isfinite(x) and x >= 0


def checkpoint(root, label):
    """Validate the kit record before exposing even a partial task list."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}", label):
        raise ValueError("Invalid run label")
    meta = json.loads((root / "experiments" / f"{label}.json").read_text(encoding="utf-8"))
    data = json.loads((root / "runs" / label / "results.json").read_text(encoding="utf-8"))
    if not isinstance(meta, dict) or not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        raise ValueError(f"{label} requires lab metadata and kit results")
    if (meta["label"] != label or data["model"] != meta["model_api"] or data.get("artifacts")
            or Path(data.get("submission_dir", "")).name != label):
        raise ValueError(f"{label} requires a matching entry-directory run, excluding replays")
    revision = data.get("tasks_revision") or meta.get("tasks_revision")
    conditions = dict(model=data["model"], judge=data["judge_model"], dataset=revision,
                      kit=meta["kit_commit"], repo=data.get("tasks_repo", "local"))
    if (any(not isinstance(v, str) or not v or v == "?" for v in conditions.values())
            or meta.get("tasks_revision", revision) != revision):
        raise ValueError(f"{label} needs verified model, judge, dataset and kit revisions")
    conditions["limits"] = meta.get("limits")
    rows = data["tasks"]
    ids = {r["id"] for r in rows}
    if not ids or len(ids) != len(rows) or not all(re.fullmatch("[a-z0-9-]+", t) for t in ids):
        raise ValueError(f"{label} has empty, invalid or duplicate task IDs")
    requested = meta["tasks"]
    expected = DEV_COUNT if requested == "all" else len(requested.split(","))
    if (len(rows) != expected or requested != "all" and ids != set(requested.split(","))):
        raise ValueError(f"{label} mismatches requested tasks")
    if any(type(r.get("measured")) is not bool or
           (r["measured"] and (not number(r["score"]) or r["score"] > 1)) for r in rows):
        raise ValueError(f"{label} has invalid measurement flags or normalized scores")
    if not (meta["policy"] and meta["sha256"] and meta["entry_commit"]):
        raise ValueError(f"{label} lacks snapshot provenance")
    return conditions, meta, data


def read_run(root, label):
    conditions, meta, data = checkpoint(root, label)
    rows = data["tasks"]
    measured = sum(r.get("measured") is True for r in rows)
    if measured != len(rows) or data.get("complete") is not True or data.get("unmeasured"):
        raise ValueError(f"{label} incomplete, measured {measured}/{len(rows)} requested tasks")
    signature = (meta["policy"], meta["sha256"])
    seconds = [r["seconds"] for r in rows if number(r.get("seconds"))]
    usage = [r.get("tokens") or {} for r in rows]
    tokens = [u["input"] + u["output"] for u in usage if number(u.get("input")) and number(u.get("output"))]
    report = dict(label=label, policy=meta["policy"], entry_commit=meta["entry_commit"],
                  mean_score=mean(r["score"] for r in rows),
                  measured=measured, harness_errors=sum(r.get("kind") == "harness" for r in rows),
                  agent_seconds=sum(seconds) if seconds else None, times_reported=len(seconds),
                  tokens=sum(tokens) if tokens else None, tokens_reported=len(tokens))
    return conditions, signature, {r["id"]: Fraction(str(r["score"])) for r in rows}, report


def pp(x):
    return round(float(100 * x), 8)


def compare(root, pairs):
    labels = [label for pair in pairs for label in pair]
    if not labels or len(labels) != len(set(labels)):
        raise ValueError("Each pair needs fresh, distinct labels")
    runs, changes, controls, identities = [], defaultdict(dict), defaultdict(list), {}
    for i, pair in enumerate(pairs):
        scores, reports = [], []
        for arm, label in enumerate(pair):
            conditions, signature, values, report = read_run(root, label)
            if identities.setdefault("conditions", conditions) != conditions:
                raise ValueError(f"{label} mismatches model, judge, dataset, kit or recorded limits")
            if identities.setdefault(arm, signature) != signature:
                raise ValueError(f"{label} changes the frozen policy or files across repeats")
            scores.append(values)
            reports.append(report)
        a, b = scores
        if a.keys() != b.keys():
            raise ValueError(f"Different tasks in pair {i+1}")
        for task in a:
            controls[task].append(a[task])
            changes[task][i] = b[task] - a[task]
        runs.append(reports)

    # Each task receives one vote irrespective of its repeat count. A deletion
    # that loses a task cannot establish robustness on the original task set.
    averages = {t: mean(d.values()) for t, d in sorted(changes.items())}
    per_task = {t: dict(before=float(mean(controls[t])), after=float(mean(controls[t]) + v),
                        repeats=len(changes[t]), delta_pp=pp(v),
                        pair_delta_pp={str(i+1): pp(d) for i, d in changes[t].items()})
                for t, v in averages.items()}
    counts = Counter("gain" if v > 0 else "loss" if v < 0 else "tie" for v in averages.values())
    repeated = all(len(d) > 1 for d in changes.values())
    loo = [pp(mean(mean(v for j, v in d.items() if j != i) for d in changes.values()))
           for i in range(len(pairs))] if repeated else None
    return dict(conditions=conditions, pairs=runs, tasks=per_task, mean_delta_pp=pp(mean(averages.values())),
                gains=counts["gain"], losses=counts["loss"], ties=counts["tie"],
                coverage=f"{len(changes)}/{DEV_COUNT}", leave_pair_out_pp=loo,
                positive_after_each_removal=min(loo) > 0 if loo else None)


def forecast(hours, pairs=(), now=None):
    """Use submitted reserves and the slowest observed serial pair as a floor."""
    if len(hours) != 5 or not all(number(h) for h in hours) or not hours[-1]:
        raise ValueError("Use finite nonnegative hours and a positive next-pair estimate")
    remaining = (DEADLINE - (now or datetime.now(timezone.utc))).total_seconds() / 3600
    observed = max((sum(r["agent_seconds"] or 0 for r in pair) / 3600 for pair in pairs), default=0)
    reserve, next_pair = sum(hours[:-1]), max(hours[-1], observed)
    slack = remaining - reserve - next_pair
    return dict(hours_left=round(remaining, 3), reserved_hours=reserve, next_pair_hours=next_pair,
                slack_hours=round(slack, 3), freeze_before_next_pair=slack <= 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--pair", nargs=2, action="append", metavar=("BEFORE", "AFTER"),
                        help="Repeat for each matched comparison, always control first")
    parser.add_argument("--forecast", nargs=5, type=float, metavar=("SWEEPS", "JUDGE", "REPLAY", "WRITING", "PAIR"),
                        help="Hours remaining for each activity. Include checks and retries in sweeps, handoff in writing.")
    args = parser.parse_args()
    if not args.pair and not args.forecast:
        parser.error("Provide --pair or --forecast")
    try:
        result = compare(args.root, args.pair) if args.pair else {}
        if args.forecast:
            result["forecast"] = forecast(args.forecast, result.get("pairs", ()))
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
