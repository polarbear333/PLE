"""Replay the original nonlinear recovery study and isolate simulator effects."""
import argparse
import json
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from tools import trajectories as sim
from tools.info_audit import paired


def summarize(r):
    reached = r["first"] is not None
    lost = reached and not r["feasible"]
    if bool(r["final_passes"]) == r["withheld"] or r["withheld"] and r["feasible"]:
        raise ValueError("delivery categories overlap")
    coverage = 40*r["partial"]/3
    return dict(ever=reached, feasible=r["feasible"], lost=lost,
                invalidated=lost and r["first_valid_at_end"] is False and
                    r["first_epoch"]==1 and r["final_epoch"]==2,
                withheld=r["withheld"], partial_only=not r["feasible"] and not r["withheld"],
                utility=r["utility"], coverage=coverage, objective=r["utility"]-coverage,
                edits=r["edits"], cost=r["recovery_cost"])


def compare(group, base, seeds):
    if len(group)!=len(base):
        raise ValueError("unpaired trajectories")
    counts = ("ever","feasible","lost","invalidated","withheld","partial_only")
    metrics = ("coverage","objective","utility","edits","cost")
    return dict(n=len(group),**{k:sum(r[k] for r in group) for k in counts},
                **{k:mean(r[k] for r in group) for k in metrics},
                gained=sum(a["feasible"] and not b["feasible"] for a,b in zip(group,base)),
                dropped=sum(b["feasible"] and not a["feasible"] for a,b in zip(group,base)),
                paired=paired(group,base,seeds,counts+metrics))


def audit(folder):
    c = sim.Controller((folder/"candidate.policy").read_bytes())
    grid = [(i,h) for i in range(140,240) for h in (12,24,36)]
    seeds = [i for i,_ in grid]
    def run(mode,cost=1,revision=True,edit=False):
        with patch.dict(sim.COST,checkpoint=cost):
            return [sim.simulate(i,2,c,mode,h,late_change=revision,edit_draws=edit,audit=True)
                    for i,h in grid]
    original = {}
    for mode in sim.MODES:
        rows = run(mode)
        frozen = json.loads((folder/(mode+".json")).read_text())
        restored = [{k:v for k,v in x.items() if k not in
                     ("first_epoch","first_valid_at_end","final_epoch","edits")} for x in rows]
        if json.loads(json.dumps(restored)) != frozen:
            raise ValueError("original trajectory mismatch")
        original[mode] = list(map(summarize,rows))
    base = original["forward"]
    out = {m:compare(rows,base,seeds) for m,rows in original.items()}
    for edit in (False,True):
        for revision in (True,False):
            prefix = ("edit" if edit else "clock")+("_revision" if revision else "_fixed")
            def group(mode, cost=1):
                if not edit and revision and cost==1:
                    return original[mode]
                return list(map(summarize,run(mode,cost,revision,edit)))
            forward, paid, free = group("forward"),group("provisional"),group("provisional",0)
            out[prefix] = dict(forward=compare(forward,base,seeds),
                               charged_vs_forward=compare(paid,forward,seeds),
                               free_vs_paid=compare(free,paid,seeds))
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    result = audit(args.archive)
    with args.output.open("x") as f:
        json.dump(result,f,indent=2,allow_nan=False)
