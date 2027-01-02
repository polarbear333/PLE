"""Private offline report for the 05/06 archives or new complete development pairs.

Run with python -m tools.eval_review. Never starts a model or changes a trial.
"""
import argparse
from collections import Counter
from hashlib import sha256
from html import escape
import json
from math import isclose
from pathlib import Path
import re
from statistics import mean

from tools.compare_trials import ROOT, checkpoint, compare, number
from tools.diagnose import serving_error, serving_log

# The commentary and operating conditions in the historical view belong to
# these 13 aggregate reports. A future comparison always goes through --pair.
ARCHIVE_DIGEST = "76460d528fdafbfed52030ab18c4f7c9bc4d46112d6d73aa957bfb3f9bd188a9"


def table(head, rows):
    def line(tag, values):
        def cell(v):
            style = {"Gained": ' class="gain"', "Lost": ' class="loss"'}.get(str(v), "")
            return f"<{tag}{style}>{escape(str(v))}</{tag}>"
        return "<tr>" + "".join(cell(v) for v in values) + "</tr>"
    return ('<div class="scroll"><table><thead>' + line("th", head) + "</thead><tbody>"
            + "".join(line("td", row) for row in rows) + "</tbody></table></div>")


def bar(parts):
    total = sum(x for _, x, _ in parts)
    if any(not number(x) for _, x, _ in parts) or not total:
        raise ValueError("invalid distribution")
    bands = "".join(f'<i class="{color}" style="width:{100*x/total:.6f}%"></i>'
                    for _, x, color in parts)
    key = "".join(f'<span><i class="{color}"></i>{escape(label)} <b>{x:,}</b></span>'
                  for label, x, color in parts)
    return f'<div class="band" aria-hidden="true">{bands}</div><div class="legend">{key}</div>'


def tabs(key, sections):
    controls, panels = [], []
    for i, (label, body) in enumerate(sections):
        k = f"{key}-{i}"
        controls.append(f'<input id="{k}" type="radio" name="{key}"'
                        f'{" checked" if not i else ""}><label for="{k}">{escape(label)}</label>')
        panels.append(f'<div class="panel">{body}</div>')
    return '<div class="tabs">' + "".join(controls + panels) + "</div>"


def document(tag, title, intro, body):
    css = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>PLE · {escape(title)}</title><style>{css}</style></head><body><main>
<header><strong>PLE &nbsp; / &nbsp; Research notebook</strong><span>{escape(tag)}</span></header>
<h1>{escape(title)}</h1><p class="intro">{escape(intro)}</p>{body}
<footer>Private development records &nbsp; · &nbsp; Offline review &nbsp; · &nbsp; No policy promotion</footer>
</main></body></html>"""


def transitions(data):
    """Marginalize Qwen out of the three-way table, comparing only adapter arms."""
    cells = Counter()
    for keys, n in data["by_status"].items():
        if not re.fullmatch("[PFU]{3}", keys) or type(n) is not int or n < 0:
            raise ValueError("invalid transition")
        cells[keys[1:]] += n
    if not data["total"] or sum(cells.values()) != data["total"]:
        raise ValueError("transition counts do not reconcile")
    return cells


def historical_flips(overlap):
    cells = transitions(overlap["transitions"])
    names = {"P": "Credited", "U": "Unregistered", "F": "Failed"}
    gains, losses = cells["UP"] + cells["FP"], cells["PU"] + cells["PF"]
    grid = table(["Base → Verify", *names.values()],
                 [[name, *(cells[i+j] for j in names)] for i, name in names.items()])
    _, before, after = overlap["scores"]
    total = overlap["transitions"]["total"]
    for score, count in [(before, cells["PP"] + losses), (after, cells["PP"] + gains)]:
        if not isclose(score, .4*count/total, abs_tol=1e-6):
            raise ValueError("historical scores do not match the closed-gate observations")
    return f"""<h2>Which wind checks changed?</h2>
<p>Historical Iteration 3 adapter · one matched pair on a different model.
The two Qwen4 attempts cannot supply this comparison. Each cell counts a requirement
in a scenario. The same design served all seven scenarios.</p>
<div class="flips">{grid}</div><p><b>{gains} gained · {losses} lost · {cells['PP']} kept.</b>
Of the {losses} lost credits, {cells['PU']} became unregistered and {cells['PF']} failed.
All 17 offered checks passed in the verification run. The kit score went from
{before:.2%} to {after:.2%}. Neither design cleared all hard checks in any scenario.</p>"""


def ranges(events):
    shown = {"exec": "Shell calls", "nonzero_exit_marker": "Error markers",
             "workbook_read_mention": "Workbook mentions", "write_file": "Explicit writes",
             "read_file": "Explicit reads", "workbook_register_mention": "Register mentions"}
    end = max(e["last"] for e in events.values())
    lines = []
    for kind, name in shown.items():
        if kind not in events:
            continue
        a, b, count = (events[kind][x] for x in ("first", "last", "n"))
        if not (all(type(n) is int for n in (a, b, count)) and 1 <= a <= b <= end and count > 0):
            raise ValueError("invalid event range")
        lines.append(f'<div class="range"><span>{name}</span><div><i style="left:{100*(a-1)/end:.4f}%;'
                     f'width:{100*(b-a+1)/end:.4f}%"></i></div><span>{a}–{b} · {count}×</span></div>')
    return "".join(lines)


def profile(base, counts, caption, insight):
    if sum(counts) != caption or not isclose(base["score"], .4*counts[0]/caption, abs_tol=1e-6):
        raise ValueError("coverage and measured score disagree")
    coverage = bar([("Credited", counts[0], "teal"), ("Registration gap", counts[1], "gold"),
                    ("Failed", counts[2], "red")])
    use = base["tokens"]
    usage = bar([("Cached input", use["cache"], "blue"),
                 ("Other input", use["input"] - use["cache"], "violet"),
                 ("Output", use["output"], "ink")])
    return f"""<h3>{caption:,} observations · {base['score']:.2%} official score</h3>
{coverage}<p>{insight}</p><h3>First and last observed step</h3>
{ranges(base['events'])}<p class="fine">Bars span the first and last marker. Counts appear at right.
The spans do not measure duration. A script write does not establish when a ZIP existed.</p>
<h3>Token counts</h3>{usage}<p class="fine">Input already includes cached tokens.
No reconciled server time or breakdown by prompt component is available.</p>"""


def pilots(load):
    baseline, delivery, repeats = map(load, ("baselines", "delivery-r4", "repeats-r4"))
    heat, = load("heat-baseline")["reports"]
    # This is a retrospective join of the four named, documented attempts only.
    records = [
        ("Wind", "Base", "i04-q4-base-r1c", "wind-diaphragm-shear", "Serving error after work"),
        ("Wind", "Verify", "i04-q4-verify-r1w", "wind-diaphragm-shear", "Host interrupted"),
        ("Heat", "Base", "i04-q4-base-r1d", "heat-rejection-life-cycle-cost", "No error marker"),
        ("Heat", "Verify", "i04-q4-verify-r1h", "heat-rejection-life-cycle-cost", "Stopped early"),
    ]
    rows, actions, bases = [], [], {}
    for task, arm, label, key, note in records:
        row, rep = delivery[label][key], repeats[label][key]
        if row is None or rep is None or not number(row["score"]) or row["score"] > 1:
            raise ValueError("missing or invalid pilot record")
        if arm == "Base":
            base = bases[task] = baseline["runs"][label]["tasks"][key]
            if (base["score"], base["seconds"], base["captured"]) != (row["score"], row["seconds"], 1):
                raise ValueError("mismatched pilot reports")
        if (row["no_submission"] != (arm == "Verify") or row["files"] != int(arm == "Base")
                or (row["no_submission"] and row["score"] != 0)
                or bool(row["serving_error"]) != (task != "Heat" or arm != "Base")):
            raise ValueError("unexpected pilot outcome")
        rows.append([task, arm, f'{row["score"]:.2%}', "None" if row["no_submission"] else "1 ZIP",
                     f'{row["seconds"]/3600:.2f}', row["tool_calls"], note])
        actions.append([label, row["serving_error"] or "None observed", rep["comparable"],
                        rep["same_request"], rep["changed_result"],
                        f'{rep["repeated_bytes"]/rep["result_bytes"]:.3%}'])
    wind = bases["Wind"]["coverage"]
    recurring = wind["unregistered_in_every_scenario"] * wind["scenarios"]
    if wind["scenarios"] != 7 or wind["inferred_total"] != 252 or bases["Wind"]["hard_rate"] != 0:
        raise ValueError("unexpected wind data")
    wind_view = profile(bases["Wind"], (wind["inferred_credited"], wind["unregistered"], wind["failed"]),
                        wind["inferred_total"],
                        f'{wind["unregistered_in_every_scenario"]:,} recurring omissions across '
                        f'{wind["scenarios"]:,} scenarios account for {recurring:,} of {wind["unregistered"]:,} registration gaps. '
                        'A missing citation might cover a design error. All seven hard gates stayed closed.')
    if heat["official"] != bases["Heat"]["score"] or any(x["gate"] for x in heat["by_item"]):
        raise ValueError("mismatched heat report")
    errors = " and ".join(f'{r["declared_vs_recomputed_pct"]:.2f}%' for r in heat["energy"])
    heat_view = profile(bases["Heat"], (heat["credited"], heat["withheld"], heat["failed"]),
                        heat["total"], f'Both hard gates stayed closed. Correcting the four known '
                        f'registration losses alone could add at most {heat["closed_gate_registration_pp"]:.2f} '
                        f'points. Annual totals agree with the tables but exceed independent estimates by {errors}.')
    avg = mean(row["score"] for row in bases.values())
    info = table(["Task", "Arm", "Kit score", "Capture", "Agent h", "Tool calls", "Run evidence"], rows)
    detail = table(["Run", "Serving marker", "Comparable shell calls", "Repeat requests",
                    "Changed results", "Repeated bytes / total"], actions)
    overlap = load("wind-overlap")
    if (overlap["dataset"] != baseline["conditions"]["dataset"]
            or overlap["scores"][0] != bases["Wind"]["score"]):
        raise ValueError("wrong wind comparison")
    return f"""<h2>What reached the evaluator?</h2>{info}
<p>The two baselines average <b>{avg:.2%}</b>. Neither verification attempt had any graded items.
Their measured zeros describe delivery failures. Wind time includes standby. The first heat
attempt was unmeasured and remains excluded. The retry is its own record.</p>
<details><summary>Serving health and repeated shell results</summary>{detail}
<p>All four sessions reported protocol completion. The serving log marked errors in three.
Repeated bytes include identical results of different requests. Neither this count nor a
repeated command proves wasted work.</p></details>
<h2>Where did the baseline lose credit?</h2>
{tabs("task", [("Wind", wind_view), ("Heat", heat_view)])}
{historical_flips(overlap)}"""


def policy_studies(load):
    ranks = load("matrix", "05")["transfer"]["G2"]["rankers"]
    modes = load("rollback", "05")
    picks = table(["Selection rule", "Eligible", "Mean regret ↓", "Unsafe choices", "New vs control"],
                  [[name, r["eligible"], f'{r["mean"]:.3f}', r["critical"], r["new_critical"]]
                   for name, r in zip(("Control", "Coverage", "Violation", "Risk", "Learned"), ranks, strict=True)])
    recovery = table(["Recovery", "Feasible", "Withheld", "Infeasible delivery", "Restores"],
                     [[name, r["feasible"], r["abstained"], r["n"]-r["feasible"]-r["abstained"],
                       r["actions"].get("restore", 0)] for name, r in modes.items()])
    families = load("acquisition-transfer")
    def strategy(key):
        items = families[key]
        rows = []
        for i, name in enumerate(("No checks", "Random", "Consequence", "Uncertainty",
                                  "Could change decision", "Value per cost")):
            r = items[f"V{i}"]
            change = r["paired"]["safe_feasible"]
            lo, hi = change["ci95"]
            rows.append([name, f'{r["safe_feasible"]} / {r["n"]}', f'{100*change["delta"]:+.1f}',
                         f'{lo*100:+.1f} to {hi*100:+.1f}', r["new_unsafe"], f'{r["repairs"]:.2f}'])
        return table(["Check strategy", "Safe & feasible", "Δ pp", "95% interval", "New unsafe", "Avg repairs"], rows)
    return f"""<h2>Did better ranking matter?</h2>
<p>Iteration 5 · 200 held-out synthetic archives. The same protection rule left
67 without a choice. Regret measures points lost against the best eligible retained draft.</p>
{picks}<p>The learned rule repaired one unsafe choice and introduced another.
The simple coverage rule had slightly lower average regret. All selectors fit in 92 bytes.</p>
<h2>Did restoring drafts help?</h2>
<p>Separate mechanism check · 300 simulated trajectories per mode, including 60 impossible cases.</p>
{recovery}<p>Partial recovery delivered more designs and completed fewer feasible ones.
The selected execution rule in the separate discovery experiment never restored a draft.</p>
<h2>Which unknowns were worth checking?</h2>
<p>Iteration 6 · 150 seeds per family, each tested at two budgets.
Differences and new unsafe cases use the no-check arm as reference.</p>
{tabs("family", [("Peak load", strategy("peak")), ("Coupled mismatch", strategy("mismatch"))])}
<p class="fine">Intervals resample whole seeds. The extra-budget exhaustive arm is excluded.
The decision-based rule introduced three new protection failures on two mismatch seeds.
These are synthetic outcomes, with no PLE score or inference-time interpretation.</p>"""


def mechanisms(load):
    states = load("review-signal-r1")
    old = load("early-review-r1")
    names = ("missing", "corrupt", "intact", "wrong_value", "ignores", "short", "two_steps")
    rows = []
    for name in names:
        before = old[name]["off"]["acceptable"]
        after = [states[s]["cases"][name]["acceptable"] for s in ("blind", "current", "charged")]
        if old[name]["on"]["acceptable"] != after[0]:
            raise ValueError("replay controls differ")
        def mark(x):
            return ("Kept" if x else "Miss") if x == before else ("Gained" if x else "Lost")
        rows.append([name.replace("_", " ").capitalize(), "Pass" if before else "Miss", *map(mark, after)])
    flips = table(["Scripted case", "No reminder", "Fixed reminder", "Signal in existing result",
                   "Extra call for signal"], rows)
    outages = []
    for arm in ("control", "candidate"):
        cases = list(load("outage-" + arm + "-r1").values())
        outages.append([arm, len(cases), *(sum(r[k] for r in cases) for k in
                         ("calls", "confirmed", "correct", "invalid", "unsupported"))])
    checks = table(["JSON prototype", "Cases", "Calls", "Confirmed", "Correct final state",
                    "Invalid", "Unsupported claims"], outages)
    context = load("context-r1")
    return f"""<h2>When is a delivery reminder useful?</h2>
<p>Scripted model · seven cases. With two actions left, an unfinished calculation and a missing package
looked identical. Checking the file first helped only when the calculation was ready.</p>
{flips}<p>The free signal came from an independently checked intermediate calculation in a tool result.
It was simulated. Neither Qwen4 pilot demonstrated that signal. A valid ZIP with the wrong value
escaped every version of the reminder.</p>
<h2>What survived an outage?</h2>{checks}
<p>A correct final state includes deliberately withholding invalid work.
These fixtures use a scripted model and a trusted numerical JSON verifier.
Neither workbook pilot used this path.</p>
<h2>What did the context retry trade away?</h2>
<p>On {len(context["short"]["pairs"])} scripted short replies, reducing the output allowance preserved
the old revision marker in {context["short"]["totals"]["retained_gained"]} additional cases.
On {len(context["long"]["pairs"])} replies needing the full allowance, it clipped
{context["long"]["totals"]["clipped_gained"]} additional answers. These are boundary tests on the same
context envelopes. Neither frequency nor causation in real tasks is known.</p>"""


def archive_report(root):
    sources, evidence = {}, {}
    def load(stem, iteration="06"):
        path = root / "experiments" / ("iteration-" + iteration) / (stem + ".json")
        raw = path.read_bytes()
        sources[path.name] = sha256(raw).hexdigest()
        evidence[path.name] = json.loads(raw)
        return evidence[path.name]

    body = tabs("view", [("Qwen4 pilots", pilots(load)), ("Synthetic policies", policy_studies(load)),
                         ("Scripted failures", mechanisms(load))])
    if sha256(json.dumps(evidence, sort_keys=True, allow_nan=False).encode()).hexdigest() != ARCHIVE_DIGEST:
        raise ValueError("the reports changed since the review, use --pair for new measurements")
    body += """<aside><b>Still unknown</b><p>First independently checked draft, silent failure rate,
verified repair time, server inference savings and cross-model transfer. None can be reconstructed
from a final score or a completed session alone.</p></aside>
<details><summary>Input reports and SHA-256 digests</summary>"""
    body += table(["Local aggregate", "Digest"], sources.items()) + "</details>"
    return document("Iterations 05–06", "Where did the work go?",
                    "Two engineering tasks, four measured attempts. Both baselines delivered a file. "
                    "Both verification runs stopped without one. The effect on design quality remains open.", body)


def pair_report(root, pairs):
    data = compare(root, pairs)
    tasks = []
    for name, row in data["tasks"].items():
        tasks.append([name, row["repeats"], f'{row["before"]:.2%}', f'{row["after"]:.2%}',
                      f'{row["delta_pp"]:+.3f}', " / ".join(f"{x:+.2f}" for x in row["pair_delta_pp"].values())])
    body = table(["Task", "Pairs", "Control", "Candidate", "Δ pp", "Each observed Δ pp"], tasks)
    runs = []
    for pair in data["pairs"]:
        for run in pair:
            label = run["label"]
            _, _, kit = checkpoint(root, label)
            errors = Counter()
            for row in kit["tasks"]:
                if row.get("kind") != "ok" or not row.get("trial"):
                    errors["unknown"] += 1
                else:
                    marker = serving_error(serving_log(root/"runs"/label, row))
                    errors["unknown" if marker == "missing_log" else "marked" if marker else "clear"] += 1
            def total(k, coverage):
                return f'{run[k]:,}' if run[coverage] == run["measured"] else "Unknown"
            runs.append([label, run["entry_commit"][:12], run["measured"], errors["marked"],
                         errors["unknown"], total("agent_seconds", "times_reported"), total("tokens", "tokens_reported")])
    body += "<h2>Execution evidence</h2>" + table(["Run", "Entry", "Tasks", "Error markers",
                                                  "Health unknown", "Agent s", "Tokens"], runs)
    body += """<p>Each task has equal weight after averaging its repeats. Agent seconds and input plus
output tokens are run totals. A missing measurement suppresses that total. Error markers come from
serving logs. A clear log alone does not prove task success. Review delivery, hard checks, actual
budgets and independent timing records before attributing a change.</p>"""
    return document("Development comparison", f'{data["mean_delta_pp"]:+.3f} points across {data["coverage"]} tasks',
                    f'{data["conditions"]["model"]} · {data["gains"]} improved, {data["ties"]} tied, '
                    f'{data["losses"]} declined. Descriptive paired scores only.', body)


def write_report(root, name, pairs=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,64}\.html", name):
        raise ValueError("use a fresh report filename ending in .html")
    folder = root / "experiments"
    if folder.resolve() != root.resolve() / "experiments":
        raise ValueError("expected a local experiments directory")
    content = pair_report(root, pairs) if pairs else archive_report(root)
    with (folder / name).open("x", encoding="utf-8") as stream:
        stream.write(content)
    return folder / name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--pair", action="append", nargs=2, metavar=("CONTROL", "CANDIDATE"))
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        print(write_report(args.root, args.out, args.pair))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
