"""Post-run decision support. Inputs are permitted development reports only.

Use verified kit pairs plus task-local measurement sidecars. A missing attestation
or timing never becomes a pass or a zero-cost run. No automatic deployment.
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from statistics import mean

from tools.compare_trials import checkpoint, compare, number
from tools.diagnose import serving_error, serving_log


def seconds(attempts, server_count):
    if not attempts or type(server_count) is not int or len(attempts)!=server_count:
        return None
    values=[a.get(k) for a in attempts for k in ("prompt_ms","predicted_ms")]
    if not all(map(number,values)):
        return None
    return sum(Fraction(str(v)) for v in values)/1000


def summarize(pairs):
    """One pair is a full repeated comparison. Each task gets one vote."""
    if not pairs or not pairs[0]:
        raise ValueError("empty comparison")
    tasks=set(pairs[0])
    if any(set(p)!=tasks for p in pairs):
        raise ValueError("incomplete matched block")
    deltas, savings, wall = [], [], []
    for task in sorted(tasks):
        a,b=zip(*(pair[task] for pair in pairs))
        def avg(rows,key):
            values = [r.get(key) for r in rows]
            if any(v is None for v in values):
                return None
            return mean(Fraction(str(v)) for v in values)
        def ratio(key):
            x,y = avg(a,key),avg(b,key)
            return y/x if x and y is not None and y>0 else None
        deltas.append(100*(avg(b,"score")-avg(a,"score")))
        savings.append(ratio("model"))
        wall.append(ratio("wall"))
    return dict(delta_pp=mean(deltas),saving=None if None in savings else 1-mean(savings),
                wall_increase=None if None in wall else mean(wall)-1)


def decision(pilot, transfer, guards):
    if not pilot or not transfer or set(pilot[0]) & set(transfer[0]):
        raise ValueError("need disjoint transfer tasks")
    stats=summarize(pilot)
    external=summarize(transfer)
    removals=[summarize(pilot[:i]+pilot[i+1:]) for i in range(len(pilot))] if len(pilot)>1 else []
    eligible = (bool(removals) and len(transfer)>=2 and guards is True)
    quality = (eligible and stats["delta_pp"]>=3 and external["delta_pp"]>0
               and min(x["delta_pp"] for x in removals)>0)
    valid = all(x["saving"] is not None and x["wall_increase"] is not None
                for x in (stats,external,*removals))
    efficiency = (eligible and valid and stats["delta_pp"]>=-1 and stats["wall_increase"]<=Fraction(1,20)
                  and min(x["saving"] for x in (stats,*removals))>=Fraction(1,10)
                  and external["saving"]>0)
    return dict(pilot=stats,transfer=external,leave_one_pair_out=removals,guards=guards,
                timing_complete=valid,performance=quality,efficiency=efficiency)


def audit(root, pilot, transfer):
    labels=[l for pair in pilot+transfer for l in pair]
    if len(set(labels))!=len(labels):
        raise ValueError("reused trials")
    # Enforce the existing kit, dataset, arm signature and completeness checks.
    compare(root,pilot)
    compare(root,transfer)
    conditions=set()
    signatures=[set(),set()]
    hardware=set()
    guards=[]
    def load(label,arm):
        match,meta,data=checkpoint(root,label)
        conditions.add(json.dumps(match,sort_keys=True))
        signatures[arm].add(json.dumps(meta["sha256"],sort_keys=True))
        aux=json.loads((root/"experiments"/(label+".audit.json")).read_text())
        if (aux["entry_commit"]!=meta["entry_commit"] or not aux.get("conditions")
                or set(aux["tasks"])!={t["id"] for t in data["tasks"]}):
            raise ValueError("audit record mismatch")
        hardware.add(json.dumps(aux["conditions"],sort_keys=True))
        by_task={}
        for t in data["tasks"]:
            info=aux["tasks"][t["id"]]
            guards.append(t.get("kind")=="ok" and info.get("isolation_passed") is True and
                serving_error(serving_log(root/"runs"/label,t)) is None and
                info.get("normal_completion") is True and info.get("protected_regressions")==0 and
                info.get("ineligible_deliveries")==0 and info.get("tool_cost_reviewed") is True)
            elapsed=seconds(info.get("attempts"),info.get("server_count"))
            by_task[t["id"]]=dict(score=t["score"],model=elapsed,
                wall=info["wall"] if number(info.get("wall")) else None,
                failures=info.get("execution_abstentions"))
        return by_task
    def block(pair):
        a,b=(load(l,i) for i,l in enumerate(pair))
        guards.extend(number(a[k]["failures"]) and number(b[k]["failures"]) and
                      b[k]["failures"]<=a[k]["failures"] for k in a)
        return {k:(a[k],b[k]) for k in a}
    trials,held=([block(p) for p in batch] for batch in (pilot,transfer))
    if any(len(s)!=1 for s in [hardware,conditions,*signatures]):
        raise ValueError("hardware, kit or frozen arm changed")
    return decision(trials,held,all(guards))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.cwd())
    for key in ("pilot","transfer"):
        parser.add_argument("--"+key,action="append",nargs=2,required=True)
    args=parser.parse_args()
    print(json.dumps(audit(args.root,args.pilot,args.transfer),default=float,indent=2))
