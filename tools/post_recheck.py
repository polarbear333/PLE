"""Offline post-repair diagnostic. Keep the pre-repair study and serving path frozen."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from tools import acquisition as q, acquisition_study as s
from tools.info_audit import paired

FAMILIES = (("geometric_mean",lambda x,y:(x*y)**.5),
            ("offset",lambda x,y:.85+abs(x-1)+(y-1)**2))
FIXTURES = ((613018,6),(613018,12),(613091,12))
ARMS = ("R0","R1","R2")


def propose(world,versions,pick):
    if not pick:
        return None
    options = []
    for j,(gate,ref,c) in enumerate(zip(world.gates(),versions[0].checks,versions[pick].checks)):
        if gate.preserve and ref.state in q.UNRESOLVED and c.state!="pass":
            key = (c.state=="stale",ref.state=="stale",q.level(world.requirements[j]),-q.cost(0,j))
            options.append((j,key))
    return max(options,key=lambda x:x[1])[0] if options else None


def prepare(case,seed,h):
    v = case.versions
    spent = 0
    n = 0
    while spent<h//2:
        candidates,_ = q.representation(case.world,v,"C0")
        action = q.propose(case.world,v,"V4",candidates,h//2-spent,seed*100+n)
        if action is None:
            break
        i,j = action
        v = q.change(v,i,j,s.read(case.actual[i][j]))
        spent += q.cost(i,j)
        n += 1
    return v,spent


def run(case,seed,h,arm,prepared):
    if arm not in ARMS:
        raise ValueError("unknown recheck")
    v,spent = prepared
    # Capture the delivery state of the original repair implementation. Its
    # outcome is never passed to propose or decide.
    saved = {}
    decide, score = q.decide, s.independent
    def final(world,versions):
        saved["versions"] = versions
        return decide(world,versions)
    def evaluate(case,values,pick):
        saved["values"] = values
        return score(case,values,pick)
    reserve = 2 if arm=="R2" else 0
    with patch.object(q,"decide",final),patch.object(s,"independent",evaluate):
        original = s.finish(case,v,h-spent-reserve)
    versions = saved["versions"]
    left = h-spent-3*original["repairs"]
    j = propose(case.world,versions,original["pick"])
    price = 0
    if arm!="R0" and j is not None and q.cost(0,j)<= (reserve or left):
        price = q.cost(0,j)
        versions = q.change(versions,0,j,s.read(case.actual[0][j]))
    if price>left or left<0:
        raise ValueError("over budget")
    pick,_ = q.decide(case.world,versions)
    outcome = s.independent(case,saved["values"],pick)
    return dict(outcome,seed=seed,budget=h,spent=spent+price,repairs=original["repairs"],
                rechecked=bool(price),trigger=j is not None,changed_after=pick!=original["pick"],
                pick=pick,safe_feasible=outcome["safe"] and outcome["feasible"])


def group(grid):
    rows = {arm:[] for arm in ARMS}
    for case,seed,h in grid:
        prepared = prepare(case,seed,h)
        for arm in ARMS:
            rows[arm].append(run(case,seed,h,arm,prepared))
        old = s.trial(case,seed,h,"V4")
        if any(k in old and old[k]!=v for k,v in rows["R0"][-1].items()):
            raise ValueError("different V4 replay")
    result = {}
    base = rows["R0"]
    keys = ("safe_feasible","unsafe","withheld","spent","repairs","utility")
    for arm,items in rows.items():
        result[arm] = dict(n=len(items),
            **{k:sum(r[k] for r in items) for k in
               ("safe_feasible","unsafe","withheld","trigger","rechecked","changed_after")},
            **{k:mean(r[k] for r in items) for k in ("repairs","spent","utility")},
            fixed=sum(b["unsafe"] and not r["unsafe"] for r,b in zip(items,base)),
            new=sum(r["unsafe"] and not b["unsafe"] for r,b in zip(items,base)),
            lost=sum(b["safe_feasible"] and not r["safe_feasible"] for r,b in zip(items,base)),
            paired=paired(items,base,[r["seed"] for r in items],keys))
    return rows,result


def fresh(f):
    for n in range(150):
        seed = 620000+1000*f+n
        with patch.object(s,"FAMILIES",FAMILIES):
            case = s.generate(f,seed)
        for h in s.HORIZONS:
            yield case,seed,h


def execute(out,phase):
    files = ("tools/post_recheck.py","research/iteration-06-recheck.md")
    lock = {**s.lock(),**{k:sha256((s.ROOT/k).read_bytes()).hexdigest() for k in files}}
    manifest = out/"lock.json"
    if phase=="lock":
        out.mkdir(parents=True,exist_ok=False)
        s.save(manifest,lock)
        return
    if json.loads(manifest.read_text()) != lock:
        raise ValueError("recheck source changed")
    rows,results = group((s.generate(3,seed),seed,h) for seed,h in FIXTURES)
    s.save(out/"regression.json",rows)
    report = {"fixtures":results}
    for f,(name,_) in enumerate(FAMILIES):
        rows,report[name] = group(fresh(f))
        s.save(out/(name+".json"),rows)
    s.save(out/"summary.json",report)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("phase",choices=("lock","run"))
    args = p.parse_args()
    execute(args.folder,args.phase)
