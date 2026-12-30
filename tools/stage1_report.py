"""Private progress and efficiency report from official kit checkpoints.

Only read experiment metadata and results.json. An unmeasured zero is never
plotted or averaged. This process does not run a model, grader or submission.
"""
import argparse
import re
from pathlib import Path

if __package__:
    from .compare_trials import ROOT, checkpoint, compare, number
else:
    from compare_trials import ROOT, checkpoint, compare, number


def count(x):
    return f"{x:,}" if number(x) else "—"


def report(root, pair):
    if len(set(pair)) != 2 or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}", s) for s in pair):
        raise ValueError("Supply two distinct run labels")
    lines = ["# Serving loop pilot", "", "Local development measurements from the official kit.",
             "An em dash means no measurement was reported. Time covers the agent only.",
             "Input includes any cached tokens. The plot uses agent time as a compute proxy.", ""]
    points = []
    complete = True
    for label in pair:
        lines.extend([f"## {label}", ""])
        if not (root / "runs" / label / "results.json").is_file():
            lines.extend(["Awaiting a kit checkpoint.", ""])
            complete = False
            continue
        conditions, meta, result = checkpoint(root, label)
        rows = result["tasks"]
        done = sum(r["measured"] for r in rows)
        complete &= result.get("complete") is True and done == len(rows) and not result.get("unmeasured")
        lines.extend([f'{done}/{len(rows)} measured with {conditions["model"]} on {meta["policy"]}.',
                      f'Entry commit `{meta["entry_commit"]}`. Dataset `{conditions["dataset"]}`.', "",
                      "| Task | Outcome | Score | Minutes | Input | Cached | Output |",
                      "|---|---|---:|---:|---:|---:|---:|"])
        for row in rows:
            task = row["id"]
            usage = row.get("tokens") or {}
            seconds = row.get("seconds")
            measured = row["measured"]
            kind = row.get("kind", "")
            state = "measured" if measured else "unmeasured"
            if kind and kind != "ok" and re.fullmatch(r"[a-zA-Z -]{1,32}", kind):
                state += f" ({kind})"
            score = f'{row["score"]:.4%}' if measured else "—"
            minutes = f"{seconds/60:.2f}" if number(seconds) else "—"
            tokens = " | ".join(count(usage.get(k)) for k in ("input", "cache", "output"))
            lines.append(f"| {task} | {state} | {score} | {minutes} | {tokens} |")
            if measured and number(seconds):
                points.append((label, task, seconds/60, row["score"]*100))
        lines.append("")
    if complete:
        result = compare(root, [pair])
        lines.extend(["## Paired result", "",
                      f'Mean change across {result["coverage"]} development tasks was '
                      f'{result["mean_delta_pp"]:+.4f} percentage points.',
                      "One pair cannot establish repeatability.", ""])
        for task, row in result["tasks"].items():
            lines.append(f'- {task} changed by {row["delta_pp"]:+.4f} percentage points.')
    else:
        lines.append("Paired change withheld until both arms have complete measurements.")
    return "\n".join(lines) + "\n", points


def plot(points, path):
    from matplotlib.figure import Figure
    fig = Figure(figsize=(8, 4.8), layout="constrained")
    ax = fig.subplots()
    ax.set_title("PLE development score vs. agent time", loc="left", weight="bold", pad=16)
    ax.set_xlabel("Agent minutes per trial")
    ax.set_ylabel("Normalized score (%)")
    ax.set_ylim(-5, 105)
    ax.set_xlim(0, max(1, max(p[2] for p in points) * 1.25))
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#d7dfeb", linewidth=.8)
    ax.spines[["top", "right"]].set_visible(False)
    labels = list(dict.fromkeys(p[0] for p in points))
    for i, label in enumerate(labels):
        rows = [(t, x, y) for l, t, x, y in points if l == label]
        ax.scatter([x for _, x, _ in rows], [y for _, _, y in rows], s=65, label=label,
                   marker=("o", "D")[i], color=("#136d9d", "#b94d21")[i])
        if len(points) <= 8:
            for task, x, y in rows:
                ax.annotate(task, (x, y), xytext=(-6 if x > .55*ax.get_xlim()[1] else 6, 9 if not i else -14),
                            ha="right" if x > .55*ax.get_xlim()[1] else "left",
                            textcoords="offset points", fontsize=8, color="#20374a")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -.16), frameon=False, ncol=2)
    fig.savefig(path, dpi=160)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--pair", nargs=2, required=True, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--figure", action="store_true", help="Save a private PNG if timed scores exist")
    args = parser.parse_args()
    try:
        body, points = report(args.root, args.pair)
        if points and args.figure:
            path = args.root / "experiments" / ("-vs-".join(args.pair) + ".png")
            plot(points, path)
            body += f"\n![Measured score and agent time]({path.name})\n"
        print(body, end="")
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
