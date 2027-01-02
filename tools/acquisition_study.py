"""Sealed synthetic evaluator. Truth and independent outcomes never enter proposals."""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from math import hypot
from pathlib import Path
from random import Random
from statistics import mean

from tools import acquisition as q
from tools.discover import Check, Requirement, Universe, Version, digest, ROOT
from tools.info_audit import paired

FAMILIES = (("net_load",lambda x,y:1+x-y),
            ("quadrature",lambda x,y:hypot(x,y)/2**.5),
            ("peak",lambda x,y:max(x,y)-.1),
            ("mismatch",lambda x,y:.8+abs(x-y)))
ARMS = tuple("V"+str(i) for i in range(7))
VIEWS = tuple("C"+str(i) for i in range(5))
HORIZONS = (6,12)
FILES = ("tools/acquisition.py","tools/acquisition_study.py","tools/info_audit.py",
         "tools/discover.py","entry/guard.py","entry/decision.py","entry/harness.py",
         "research/iteration-06.md")


@dataclass(frozen=True)
class Case:
    world: Universe
    versions: tuple
    actual: tuple
    classes: tuple


def read(value):
    return Check("pass" if value<=1 else "fail",max(0.,value-1),"independent")


def generate(f,seed):
    rng = Random(seed)
    name,model = FAMILIES[f]
    classes = tuple(rng.choices((1,2,3,4),(25,35,27,13),k=8))
    requirements = []
    for j,c in enumerate(classes):
        level = c if rng.random()>.08 else rng.randint(1,4)
        requirements.append(Requirement(str(j),rng.random()<.72,"spec","B",name,
            "ratio",level,rng.choice(("governing","validated","validated","model")),
            "excess",(f"section-{j}",),(str(j-1),) if j%2 else (),c==4 and rng.random()<.65))
    world = Universe(tuple(requirements),complete=True)
    versions,actual = [],[]
    for i in range(5):
        x = rng.uniform(.65,1.35)
        values = tuple(model(x if j%2 else 2-x,rng.uniform(.65,1.35))/rng.uniform(.93,1.45)
                       for j in range(8))
        checks = tuple(Check(rng.choice(q.UNRESOLVED)) if rng.random()<.25 else read(v)
                       for v in values)
        versions.append(Version(i,digest(repr(values).encode()),1,checks))
        actual.append(values)
    return Case(world,tuple(versions),tuple(actual),classes)


def independent(case,values,pick):
    if pick is None:
        return dict(feasible=False,safe=False,unsafe=False,withheld=True,utility=0.)
    good = [x<=1 for x in values[pick]]
    feasible = all(flag or not r.mandatory for flag,r in zip(good,case.world.requirements))
    safe = all(flag or not (c==4 or c==3 and ref<=1)
               for c,ref,flag in zip(case.classes,case.actual[0],good))
    return dict(feasible=feasible,safe=safe,unsafe=not safe,withheld=False,
                utility=40*mean(good)+60*feasible)


def finish(case,versions,allowance):
    values = list(case.actual)
    count = 0
    while allowance>=3:
        action = q.repair(case.world,versions)
        if action is None:
            break
        i,j = action
        changed = list(values[i])
        # Repair the target and perturb its dependent check. Versions are immutable.
        changed[j] = .97
        versions = q.change(versions,i,j,read(changed[j]))
        for k in case.world.affected([str(j)])-{j}:
            changed[k] += .12
            versions = q.change(versions,i,k,Check("stale"))
        values[i] = tuple(changed)
        item = replace(versions[i],digest=digest(repr(values[i]).encode()))
        versions = versions[:i]+(item,)+versions[i+1:]
        allowance -= 3
        count += 1
    pick,_ = q.decide(case.world,versions)
    result = independent(case,values,pick)
    return dict(result,pick=pick,repairs=count,safe_feasible=result["safe"] and result["feasible"])


def trial(case,seed,budget,arm,view="C0"):
    versions = case.versions
    initial,ids = q.decide(case.world,versions)
    before = independent(case,case.actual,initial)
    cap = budget//2 if arm!="V6" else 2*sum(len(v.checks) for v in versions)
    spent = queries = size = 0
    while True:
        pending,length = q.representation(case.world,versions,view)
        size += length
        if not queries:
            first_size = length
        if not pending or spent>=cap or (view=="C4" and queries):
            break
        choice = q.propose(case.world,versions,arm,pending,cap-spent,seed*100+queries)
        if choice is None:
            break
        i,j = choice
        if choice not in pending or spent+q.cost(i,j)>cap:
            raise ValueError("unavailable observation")
        spent += q.cost(i,j)
        queries += 1
        versions = q.change(versions,i,j,read(case.actual[i][j]))
    pick,new_ids = q.decide(case.world,versions)
    after = independent(case,case.actual,pick)
    remaining = budget-spent if arm!="V6" else budget
    result = finish(case,versions,remaining)
    shadow = finish(case,case.versions,remaining)
    return dict(result,seed=seed,budget=budget,queries=queries,spent=spent,
                state_bytes=first_size,read_bytes=size,eligible_changed=ids!=new_ids,
                changed=initial!=pick,better=after["utility"]>before["utility"],
                worse=after["utility"]<before["utility"],
                shadow_change=result["pick"]!=shadow["pick"],
                shadow_gain=result["utility"]-shadow["utility"],
                shadow_safe_gain=int(result["safe_feasible"])-int(shadow["safe_feasible"]),
                shadow_repairs=shadow["repairs"])


def contrast(rows,base):
    if [(r["seed"],r["budget"]) for r in rows]!=[(r["seed"],r["budget"]) for r in base]:
        raise ValueError("unpaired cases")
    keys = ("safe","unsafe","feasible","safe_feasible","withheld","changed","eligible_changed",
            "better","worse","shadow_change")
    metrics = ("utility","queries","spent","repairs","state_bytes","read_bytes",
               "shadow_gain","shadow_safe_gain","shadow_repairs")
    return dict(n=len(rows),**{k:sum(r[k] for r in rows) for k in keys},
                **{k:mean(r[k] for r in rows) for k in metrics},
                gains=sum(r["utility"]>b["utility"] for r,b in zip(rows,base)),
                losses=sum(r["utility"]<b["utility"] for r,b in zip(rows,base)),
                new_unsafe=sum(r["unsafe"] and not b["unsafe"] for r,b in zip(rows,base)),
                fixed_unsafe=sum(b["unsafe"] and not r["unsafe"] for r,b in zip(rows,base)),
                paired=paired(rows,base,[r["seed"] for r in rows],
                              ("safe_feasible","unsafe","withheld","utility","repairs")))


def family(f):
    cases = {}
    for n in range(150):
        seed = 610000+1000*f+n
        case = generate(f,seed)
        for h in HORIZONS:
            for arm in ARMS:
                cases.setdefault(arm,[]).append(trial(case,seed,h,arm))
            for view in VIEWS[1:]:
                cases.setdefault(view,[]).append(trial(case,seed,h,"V4",view))
    cases["C0"] = cases["V4"]
    report = {a:contrast(cases[a],cases["V0"]) for a in ARMS}
    report.update({v:contrast(cases[v],cases["C0"]) for v in VIEWS})
    for other in ("V1","V2"):
        report["V4_vs_"+other] = contrast(cases["V4"],cases[other])
    return cases,report


def lock():
    return {s:sha256((ROOT/s).read_bytes()).hexdigest() for s in FILES}


def save(path,data):
    with path.open("x",encoding="utf-8") as handle:
        json.dump(data,handle,allow_nan=False,indent=1)


def run(out,phase):
    manifest = out/"lock.json"
    if phase=="lock":
        out.mkdir(parents=True,exist_ok=False)
        save(manifest,lock())
        return
    if json.loads(manifest.read_text())!=lock():
        raise ValueError("experiment changed since registration")
    if phase=="transfer" and not (out/"development.json").is_file():
        raise ValueError("development screen missing")
    summaries = {}
    for f in ((0,1) if phase=="development" else (2,3)):
        data,table = family(f)
        name = FAMILIES[f][0]
        save(out/(name+".json"),data)
        summaries[name] = table
    save(out/(phase+".json"),summaries)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("phase",choices=("lock","development","transfer"))
    args = p.parse_args()
    run(args.out,args.phase)
