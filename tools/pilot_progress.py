"""Measure the recovered pilot without rebuilding, promoting or exporting anything."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from statistics import mean

from tools.compare_trials import DEADLINE, number
from tools.diagnose import pilot

WIND = "wind-diaphragm-shear"
HEAT = "heat-rejection-life-cycle-cost"
PILOT = (("i04-q4-base-r1c","base",WIND),("i04-q4-base-r1d","base",HEAT),
         ("i04-q4-verify-r1w","verify",WIND),("i04-q4-verify-r1h","verify",HEAT))


def report(root,completed,now):
    if completed not in range(1,len(PILOT)+1):
        raise ValueError("unexpected pilot stage")
    result = pilot(root,[label for label,_,_ in PILOT[:completed]])
    cond = result["conditions"]
    if (cond["dataset"]!="a10b6d1b56534e2b029615b9df903e13d0a20ad7" or
            cond["kit"]!="40357c967e22240509792623c54ffd4a61e044d3" or
            cond["model"]!="openai-compatible/qwen4" or cond["judge"]!="qwen4"):
        raise ValueError("changed trial conditions")
    lines = ["# Qwen4 pilot measurements","",f"Checked {now:%Y-%m-%d %H:%M UTC}. "
             "Blank scores are unmeasured. The heat retry has its own kit record.","",
             "| Label | Arm | Task | Kit score | Agent hours | File capture | Serving error marker |",
             "|---|---|---|---:|---:|---|---|"]
    hours = []
    empty = []
    for idx,(label,arm,task) in enumerate(PILOT):
        score = duration = capture = error = "—"
        if idx<completed:
            run = result["runs"][label]
            r = run["tasks"][task]
            if (run["policy"]!=arm or not r or not r.get("completed") or
                    r["capture_error"] or not number(r["seconds"]) or
                    not r["seconds"] or idx and (not run["complete"] or len(run["tasks"])!=1)):
                raise ValueError("pilot needs review")
            if r["captured"] > 0:
                capture = str(r["captured"])
            elif r.get("no_submission") and r["score"] == 0 and r["captured"] == 0:
                empty.append(label)
                capture = "No submission"
            else:
                raise ValueError("unexplained empty capture")
            elapsed = r["seconds"]/3600
            # The final label was stopped on request, well before its task limit.
            if label != "i04-q4-verify-r1h":
                hours.append(elapsed)
            error = r.get("serving_error","unknown") or "None observed"
            score,duration = f'{r["score"]:.3%}',f"{elapsed:.2f}"
        lines.append(f"| {label} | {arm} | {task} | {score} | {duration} | {capture} | {error} |")
    if empty:
        lines.extend(["","The kit graded "+", ".join(empty)+" at zero with no submitted file. "
                      "These scores count in the comparison. The empty packages cannot be exported. "
                      "Host standby interrupted the wind verification run. Its duration includes downtime."])
    if completed == len(PILOT):
        lines.extend(["","**Shortened heat verification.** Inference stopped on request "
                      "at 01:54:38 UTC on January 1, 2027. The kit retained its original limit. "
                      "The score describes the stopped attempt only. Exclude this run from "
                      "the time forecast and any equal-budget inference about verification."])
    left = (DEADLINE-now).total_seconds()/3600
    reserve = max(29.,29*mean(hours)+8.5+12)
    lines.extend(["",f"{left:.1f} hours remain before the research cutoff. At the observed "
                  f"mean including interruptions, a fresh 29-task export plus judging and handoff would need "
                  f"{reserve:.1f} hours. The export would need a mean below "
                  f"{max(0,(left-20.5)/29):.2f} agent hours per task if started now. "
                  "This small sample cannot predict the full task mix.",""])
    for task,delta in result["descriptive_delta_pp"].items():
        lines.append(f"- {task} changed by {delta:+.3f} percentage points.")
    if result["mean_delta_pp"] is not None:
        lines.append(f'- Descriptive mean change was {result["mean_delta_pp"]:+.3f} points.')
    lines.extend(["","Different task sessions and dynamic memory placement limit comparability. "
                  "No promotion, efficiency claim, automatic export or submission.",""])
    return "\n".join(lines)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("completed",type=int)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    body = report(args.root,args.completed,datetime.now(timezone.utc))
    args.output.parent.mkdir(exist_ok=True,parents=True)
    temp = args.output.with_suffix(".tmp")
    temp.write_text(body,encoding="utf-8")
    temp.replace(args.output)
