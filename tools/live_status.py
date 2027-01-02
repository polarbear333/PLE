"""Publish only local, aggregate progress from the pinned kit's post-run records."""
from datetime import datetime,timezone
import argparse
import json
import os
from pathlib import Path
from statistics import mean
import time

from tools.compare_trials import compare, DEADLINE, number


def render(root, decisions, running):
    now=datetime.now(timezone.utc)
    body=["# Iteration 05 · Qwen4 development trials","",
          f"State recorded {now:%Y-%m-%d %H:%M UTC}. "+
          ("Local supervisor active." if running else "Local supervision ended."),"",
          "Only completed kit measurements enter the table. Partial task coverage is explicit. "
          "Blank scores are unmeasured. The comparison below requires both complete arms.","",
          "| Frozen arm | Measured | Score on measured tasks | State |",
          "|---|---:|---:|---|"]
    candidate=root/"candidate"
    trials=[(root,"i04-q4-base-r1c","Base",2),(root,"i04-q4-verify-r1","Verify",2)]
    for n in (1,2):
        for arm in (("control","register") if n==1 else ("register","control")):
            trials.append((candidate,f"i04-q4-{arm}-r{n}",f"Register {'off' if arm=='control' else 'on'} · {n}",2))
    trials.append((root,"i05-q4-reference-export-r1","Frozen development export",29))
    complete=set()
    for where,label,title,count in trials:
        path=where/"runs"/label/"results.json"
        values=[]
        status="Pending" if running else "No trial"
        if path.parent.is_dir() or (where/"experiments"/(label+".json")).exists():
            status="Awaiting kit result" if running else "Incomplete"
        if path.is_file():
            try:
                data=json.loads(path.read_text(encoding="utf8"))
                if data["model"]!="openai-compatible/qwen4" or len(data["tasks"])!=count:
                    raise ValueError("unexpected report")
                values=[row["score"] for row in data["tasks"] if row.get("measured") is True]
                if any(not number(s) or s>1 for s in values):
                    raise ValueError("invalid score")
                if data.get("complete") and len(values)==count and not data.get("unmeasured"):
                    status="Complete"
                    complete.add(label)
                else:
                    status="Partial or interrupted"
            except (ValueError,OSError,TypeError,KeyError):
                status="Report pending validation"
                values=[]
        score=f"{mean(values):.2%}" if values else "—"
        body.append(f"| {title} | {len(values)}/{count} | {score} | {status} |")
    for title,where,pairs in (
        ("Verification",root,[("i04-q4-base-r1c","i04-q4-verify-r1")]),
        ("Register",candidate,[(f"i04-q4-control-r{n}",f"i04-q4-register-r{n}") for n in (1,2)])):
        if all(l in complete for pair in pairs for l in pair):
            try:
                result=compare(where,pairs)
                body.extend(["",f"**{title}** changed mean score by {result['mean_delta_pp']:+.3f} points. "
                                 f"Matched repeats per task = {len(pairs)}."])
            except (ValueError,KeyError,OSError,TypeError):
                body.extend(["",f"{title} comparison withheld due to a metadata mismatch."])
    forecasts=sorted(decisions.glob("forecast-*.json"))
    if forecasts:
        try:
            plan=json.loads(forecasts[-1].read_text())
            body.extend(["",f"Last estimate reserved {plan['export_reserve']:.1f} hours for export and checks. "
                          f"Recorded next step was {plan['next_step']}."])
        except (KeyError,OSError,ValueError,TypeError):
            pass
    body.extend(["","These are development runs. No policy promotion or competition submission is automatic.",
                 "The original interrupted attempt remains unmeasured and is excluded.",""])
    return "\n".join(body)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("decisions",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--until",type=Path,help="stop after this local sentinel appears")
    args=parser.parse_args()
    args.dest.parent.mkdir(parents=True,exist_ok=True)
    previous=None
    while True:
        running=bool(args.until and not args.until.exists() and datetime.now(timezone.utc)<DEADLINE)
        report=render(args.root,args.decisions,running)
        current=(running,report.splitlines()[3:])
        if current!=previous:
            tmp=args.dest.with_suffix(".tmp")
            tmp.write_text(report,encoding="utf-8")
            os.replace(tmp,args.dest)
            previous=current
        if not running:
            return
        time.sleep(120)


if __name__=="__main__":
    main()
