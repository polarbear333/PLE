"""Offline-only information counterfactuals on the sealed synthetic archives."""
import argparse
from collections import Counter
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from tools import discover as d

ARMS = ("A0", "A1", "A2", "A3", "A4", "A5")


def paired(rows, base, cluster, keys, ratios=(), draws=2000):
    """Equal weight per row. Resample paired independent clusters, recomputing ratios."""
    if not rows or len(rows) != len(base) or len(rows) != len(cluster):
        raise ValueError("paired rows required")
    levels, ids = np.unique(cluster, return_inverse=True)
    weights = np.random.default_rng(260631).multinomial(
        len(levels), np.full(len(levels), 1/len(levels)), size=draws)
    weights = np.vstack((np.ones(len(levels)), weights))[:, ids]

    def series(group):
        cols = [np.ones(len(group))] + [[r[k] for r in group] for k in keys]
        for k in ratios:
            cols.extend(([r[k] if r[k] is not None else 0 for r in group],
                         [r[k] is not None for r in group]))
        summed = weights @ np.asarray(cols, dtype=float).T
        values = {k:summed[:, i+1]/summed[:, 0] for i,k in enumerate(keys)}
        for i,k in enumerate(ratios):
            j = 1+len(keys)+2*i
            with np.errstate(invalid="ignore"):
                values[k] = summed[:, j]/summed[:, j+1]
        return values

    now, old = series(rows), series(base)
    out = {}
    for k in now:
        diff = now[k]-old[k]
        valid = diff[1:][np.isfinite(diff[1:])]
        out[k] = dict(delta=float(diff[0]) if np.isfinite(diff[0]) else None,
                      ci95=np.quantile(valid,[.025,.975]).tolist() if len(valid) else None,
                      defined_resamples=len(valid))
    return out


def replay(n):
    # Observe the frozen generator's pre-mask readings without changing its RNG.
    bounds, readings = [], []
    class Trace(Random):
        def uniform(self, a, b):
            x = super().uniform(a,b)
            if (a,b) == (.8,1.45):
                bounds.append(x)
            return x

    families = list(d.FAMILIES)
    name, unit, fn = families[n//100]
    def measured(x,y):
        readings.append(fn(x,y))
        return readings[-1]
    families[n//100] = (name,unit,measured)
    with patch.object(d,"random",SimpleNamespace(Random=Trace)), patch.object(d,"FAMILIES",families):
        a = d.generate(n)
    size = len(bounds)
    if size != len(a.classes) or len(readings) != len(a.versions)*size:
        raise ValueError("unexpected synthetic readings")
    full = []
    for i, version in enumerate(a.versions):
        checks = []
        for j, old in enumerate(version.checks):
            value = bounds[j]*1.2 if n%11==0 and j==0 else readings[i*size+j]
            passed = value <= bounds[j]
            if passed != a.truth[i][j]:
                raise ValueError("reading mismatch")
            checks.append(old if old.state in ("pass","fail") else
                          d.Check("pass" if passed else "fail",max(0,value/bounds[j]-1),"offline"))
        full.append(replace(version,checks=tuple(checks)))
    return a, tuple(full)


def resolve(a, full, arm):
    if arm not in ARMS:
        raise ValueError("information arm")
    if arm in ("A4","A5"):
        reqs = tuple(replace(r,consequence=c,confidence="validated")
                     for r,c in zip(a.world.requirements,a.classes))
        a = replace(a,world=replace(a.world,requirements=reqs))
    return replace(a,versions=tuple(
        full[i] if arm in ("A3","A5") or arm == ("A1" if i==0 else "A2") else v
        for i,v in enumerate(a.versions)))


def evaluate(a, selectors):
    eligible = set(d.options(a,"G2")).intersection(a.kept)
    clean = {i for i in a.kept if a.clean(i)}
    obs = d.observe(a)
    rows = []
    for policy in selectors:
        pick = max((i for i in a.kept if i in eligible), key=lambda i:policy.score(obs[i]), default=None)
        regret = max(a.scores[i] for i in eligible)-a.scores[pick] if eligible else None
        rows.append(dict(pick=pick,regret=regret,abstain=pick is None,safe=pick in clean,
                         unsafe=pick is not None and pick not in clean,
                         excluded=len(clean-eligible),admitted=len(eligible-clean)))
    return rows, clean-eligible, eligible-clean


def compare(rows, before):
    keys = ("safe","unsafe","abstain","excluded","admitted")
    vals = [r["regret"] for r in rows if r["regret"] is not None]
    common = [r["regret"]-b["regret"] for r,b in zip(rows,before)
              if r["regret"] is not None and b["regret"] is not None]
    return dict(n=len(rows),eligible=len(vals),regret=sum(vals)/len(vals) if vals else None,
                common_n=len(common),common_regret_delta=sum(common)/len(common) if common else None,
                new_unsafe=sum(r["unsafe"] and not b["unsafe"] for r,b in zip(rows,before)),
                removed_unsafe=sum(b["unsafe"] and not r["unsafe"] for r,b in zip(rows,before)),
                changed=sum(r["pick"]!=b["pick"] for r,b in zip(rows,before)),
                **{k:sum(r[k] for r in rows) for k in keys},
                paired=paired(rows,before,range(len(rows)),keys,("regret",)))


def explain(a, results, counts):
    # Categorize each version once by the minimal intervention correcting the gate.
    for col,kind in ((1,"excluded"),(2,"admitted")):
        for i in results["A0"][col]:
            obs = i not in results["A3"][col]
            cls = i not in results["A4"][col]
            category = {(True,True):"either",(False,False):"both",
                        (True,False):"observation",(False,True):"classification"}[obs,cls]
            counts[kind+"_"+category] += 1
            for arm in ("A1","A2"):
                counts[kind+"_fixed_by_"+arm] += i not in results[arm][col]
        if results["A5"][col]:
            raise ValueError("fully observed gate disagrees with independent permission")
    p0,p1,_,_,p4 = results["A0"][0]
    if p4["unsafe"] and not p0["unsafe"]:
        i = p4["pick"]
        counts["new_unsafe_vs_p0"] += 1
        counts["new_unsafe_corrected_A1"] += i not in results["A1"][2]
        counts["new_unsafe_missing_C3_ref"] += any(
            c==3 and a.truth[0][j] and not a.truth[i][j] and a.ref.checks[j].state!="pass"
            for j,c in enumerate(a.classes))
    if p1["pick"] != p4["pick"]:
        i,j = p1["pick"],p4["pick"]
        counts["p1_p4_differ"] += 1
        counts["p1_wins"] += a.scores[i]>a.scores[j]
        counts["p4_wins"] += a.scores[j]>a.scores[i]
        obs = d.observe(a)
        for key in ("lost","major","p"):
            counts["p4_lower_"+key] += obs[j][key]<obs[i][key]
        counts["p4_lower_true_coverage"] += sum(a.truth[j]) < sum(a.truth[i])
        counts["p4_lower_objective"] += (a.scores[j]-40*sum(a.truth[j])/len(a.classes)
                                       < a.scores[i]-40*sum(a.truth[i])/len(a.classes)-1e-9)


def audit(folder):
    def read(name):
        return json.loads((folder/(name+".json")).read_text(encoding="utf-8"))
    lock = read("lock")
    for name,expected in lock["implementation"].items():
        path = d.ROOT/("tools" if name=="discover.py" else "entry")/name
        if sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError("different frozen implementation")
    selectors = [d.Controller(d.source(expr)) for expr in (*lock["controls"],lock["winner"]["formula"])]
    archives, choices = read("transfer-archives"),read("transfer-G2")
    if len(archives)!=200 or len(choices)!=5 or any(len(x)!=200 for x in choices):
        raise ValueError("incomplete sealed data")
    all_cases, families = [], {}
    for ix,stored in enumerate(archives):
        a, full = replay(800+ix)
        if json.loads(json.dumps(asdict(a))) != stored:
            raise ValueError("different archive")
        results = {arm:evaluate(resolve(a,full,arm),selectors) for arm in ARMS}
        if [r["pick"] for r in results["A0"][0]] != [c[ix] for c in choices]:
            raise ValueError("different observed selection")
        all_cases.append((a,results))
        families.setdefault(a.world.requirements[0].scope,[]).append((a,results))
    report = {}
    for family,cases in {**families,"all":all_cases}.items():
        counts = Counter()
        for a,result in cases:
            explain(a,result,counts)
        tables = {arm:[[result[arm][0][p] for _,result in cases] for p in range(5)]
                  for arm in ARMS}
        section = report[family] = dict(attribution=dict(counts))
        for arm, groups in tables.items():
            section[arm] = [compare(group,base) for group,base in zip(groups,tables["A0"])]
        section["P4_vs_P1"] = compare(tables["A0"][4],tables["A0"][1])
        section["A2_vs_A1"] = compare(tables["A2"][4],tables["A1"][4])
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    report = audit(args.archive)
    with args.output.open("x") as f:
        json.dump(report,f,allow_nan=False,indent=2)
