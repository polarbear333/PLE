"""Reproducible offline search. Never package this module, archives or scores."""
import argparse
import ast
from collections import Counter
from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import random
from statistics import mean
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "entry"))
from guard import Check, Requirement, Universe, Version, digest
from decision import Controller

# Only the evaluator sees truth. These mechanisms are dimensionless synthetic
# utilization models with different dependence on the shared design variable.
FAMILIES = (
    ("axial", "N", lambda x, y: x/y), ("power", "W", lambda x, y: x*y),
    ("bending", "Nm", lambda x, y: x*y*y), ("flow", "L/s", lambda x, y: x/y**2),
    ("budget", "USD", lambda x, y: (x+y)/2), ("storage", "J", lambda x, y: x*x*y),
    ("pressure", "Pa", lambda x, y: (x/y)**2), ("deflection", "mm", lambda x,y: x*y**3),
    ("thermal", "K", lambda x,y: x*x/y), ("drag", "N", lambda x,y: x*y**0.5),
)
CONTROLS = ("-1000*lost+p", "p", "-mag", "3*hard+p-risk-2*unknown-lost")
STRATEGIES = ("hard", "coupled", "risk", "robust", "continuity")
LIMITS = (1024, 2048, 4096, 65536)


@dataclass(frozen=True)
class Archive:
    world: Universe
    versions: tuple
    kept: tuple
    truth: tuple
    scores: tuple
    classes: tuple

    @property
    def ref(self):
        return self.versions[0]

    def clean(self, i):
        return all((level != 4 and not (level == 3 and self.truth[0][j])) or ok
                   for j, (level, ok) in enumerate(zip(self.classes, self.truth[i])))


def generate(n):
    rng = random.Random(7919*n+151)
    family, unit, model = FAMILIES[n//100]
    size = rng.randint(6, 14)
    requirements, classes, limits = [], [], []
    for j in range(size):
        real = rng.choices((1, 2, 3, 4), (30, 35, 24, 11))[0]
        classes.append(real)
        level = real if rng.random() > .05 else rng.randint(1, 4)
        basis = rng.choice(("governing", "governing", "validated", "corroborated", "model"))
        deps = (str(rng.randrange(j)),) if j and rng.random() < .3 else ()
        requirements.append(Requirement(str(j), rng.random() < .72, f"source-{j}", "B",
                            family, unit, level, basis, "limit exceeded", (f"clause-{j}",),
                            deps, real == 4 and rng.random() < .7))
        limits.append(rng.uniform(.8, 1.45))
    world = Universe(tuple(requirements), complete=True)
    versions, scores, truth = [], [], []
    for k in range(rng.randint(3, 9)):
        x = rng.uniform(.7, 1.25)
        factors = [rng.uniform(.7, 1.25) for _ in requirements]
        checks, passes = [], []
        for j, (r, limit, y) in enumerate(zip(requirements, limits, factors)):
            value = model(x if j%2 else 1/x, y)
            if n % 11 == 0 and j == 0:
                value = limit*1.2
            passes.append(value <= limit)
            # The observable verifier sees only current readings, sometimes
            # converted to another unit, missing or invalidated by a late edit.
            scale = rng.choice((1, 1000))
            reading, bound = value * scale, limit * scale
            if rng.random() < .17:
                checks.append(Check(rng.choice(("unknown", "conflict", "stale"))))
            else:
                checks.append(Check("pass" if reading <= bound else "fail",
                                    max(0, reading/bound-1), f"meter-{j}"))
        # Independent objective includes an unobserved efficiency term. No selector
        # can infer it directly, even for completely verified solutions.
        hard_ok = all(ok or not r.mandatory for r, ok in zip(requirements, passes))
        scores.append(40 * mean(passes) + 60 * hard_ok * min(1, 1/(x+mean(factors)-.35)))
        truth.append(tuple(passes))
        versions.append(Version(k, digest(repr((x, factors)).encode()), 1, tuple(checks)))
    # Freeze retention, preserving one actual fallback, independently of arm.
    retained = (0, *sorted(rng.sample(range(1,len(versions)), min(4,len(versions)-1))))
    if n % 19 == 0:
        for i, v in enumerate(versions):
            versions[i] = replace(v, checks=(Check("unknown"),)+v.checks[1:])
        world = replace(world, requirements=(replace(requirements[0], consequence=4,
                        confidence="governing"), *requirements[1:]))
    return Archive(world, tuple(versions), retained, tuple(truth), tuple(scores), tuple(classes))


def observe(a):
    return tuple(a.world.observe(v, a.ref) for v in a.versions)


def options(a, arm):
    gates = a.world.gates(arm)
    return tuple(i for i,v in enumerate(a.versions) if a.world.eligible(v, a.ref, gates))


def description(raw):
    tree = ast.parse(raw.decode())
    return dict(bytes=len(raw), normalized=len(ast.unparse(tree).encode()),
                branches=sum(isinstance(n, (ast.IfExp, ast.Compare)) for n in ast.walk(tree)),
                constants=sum(isinstance(n, ast.Constant) for n in ast.walk(tree)),
                sha256=digest(raw))


def source(expr):
    return ("rank = "+expr+"\n").encode()


def hiding_violations(policy, cases):
    # Downgrade each witnessed pass or failure to missing on otherwise identical data.
    bad = 0
    for a, obs, _ in cases:
        for i in a.kept:
            v = a.versions[i]
            for j, c in enumerate(v.checks):
                if c.state not in ("pass", "fail"):
                    continue
                changed = replace(v, checks=v.checks[:j]+(Check(),)+v.checks[j+1:])
                bad += policy.score(a.world.observe(changed,a.ref)) > policy.score(obs[i])+1e-9
    return bad


def measure(cases, policy):
    regret, excluded, evicted, selected = [], [], [], []
    counts = Counter()
    start = perf_counter_ns()
    for a, obs, eligible in cases:
        ids = [i for i in a.kept if i in eligible]
        if not ids:
            counts["abstained"] += 1
            counts["lost_all_eligible"] += bool(eligible)
            counts["fallback_violations"] += not a.clean(0)
            counts["fallback_score_sum"] += a.scores[0]
            selected.append(None)
            continue
        # No independent scores, case identity or reference labels reach the controller.
        pick = max(ids, key=lambda i: policy.score(obs[i]))
        selected.append(pick)
        best = max(a.scores[i] for i in ids)
        overall = max(a.scores[i] for i in eligible)
        regret.append(best-a.scores[pick])
        excluded.append(max(a.scores)-overall)
        evicted.append(overall-best)
        counts["critical"] += not a.clean(pick)
        counts["unknown_selected"] += obs[pick]["unknown"]
        counts["regressions"] += obs[pick]["lost"]
    elapsed = perf_counter_ns()-start
    return dict(eligible=len(regret), mean=mean(regret) if regret else None,
                worst=max(regret,default=None), exclusion=mean(excluded) if excluded else None,
                eviction=mean(evicted) if evicted else None, critical=counts["critical"],
                abstained=counts["abstained"], additional=dict(counts),
                replay_ns=elapsed, selected=selected)


def qualify(result, base):
    return (result["mean"] < base["mean"] and result["worst"] <= base["worst"]
            and result["critical"] <= base["critical"] and not result.get("hiding", 0))


def classify(cases, arm):
    c = Counter()
    for a, _, eligible in cases:
        for g, r, level in zip(a.world.gates(arm), a.world.requirements, a.classes):
            c["requirements"] += 1
            c["unresolved"] += not r.severity()
            c["class_agreement"] += g.severity == level
        for i in a.kept:
            ok = a.clean(i)
            c["permissible" if ok else "unsafe"] += 1
            c["false_protection"] += ok and i not in eligible
            c["missed_critical"] += not ok and i in eligible
    return dict(c)


def search(dev, validation):
    records = []
    p0 = Controller(source(CONTROLS[0]))
    base = measure(validation, p0)
    base_dev = measure(dev, p0)
    for scale, cap in enumerate(LIMITS, 1):
        # Independent starts, five families per block. Re-score all frozen
        # sources against each byte cap to separate capacity from initial seed.
        seeds = [f"{scale+1}*hard+p", f"{scale}*linked+hard+p", f"{scale+1}*p-risk-unknown",
                 f"2*p-{scale+1}*peak-unknown", f"{scale+1}*p-3*lost-major"]
        for generation in range(2):
            batch = []
            for strategy, expr in zip(STRATEGIES, seeds):
                raw = source(expr)
                policy = Controller(raw, cap)
                details = measure(dev, policy)
                ids = details.pop("selected")
                details.update(disagreements=sum(x!=y for x,y in zip(ids, base_dev["selected"])))
                result = dict(cap=cap, generation=generation, strategy=strategy,
                              formula=expr, **description(raw), dev=details)
                batch.append(result)
                records.append(result)
            if generation == 0:
                # Diagnose disagreements with the best eligible option in discovery only.
                parent = min(batch,key=lambda b:(b["dev"]["mean"],b["dev"]["worst"]))
                ids = measure(dev, Controller(source(parent["formula"])))["selected"]
                error = Counter()
                for (a, obs, eligible), choice in zip(dev, ids):
                    if choice is None:
                        continue
                    best = max((i for i in a.kept if i in eligible),key=a.scores.__getitem__)
                    gap = a.scores[best] - a.scores[choice]
                    for key, sign in (("hard",1),("p",1),("unknown",-1),("lost",-1),
                                      ("major",-1),("peak",-1),("mag",-1),("risk",-1)):
                        error[key] += gap*sign*(obs[best][key]-obs[choice][key])
                terms = [(k if k in ("hard","p") else "-"+k) for k,_ in error.most_common(5)]
                # Mutate the winner and cross it with competing strategies.
                seeds = [f'({parent["formula"]})+{j+1}*({term})+({seed})'
                         for j,(term,seed) in enumerate(zip(terms,seeds))]
                seeds[-1] = f'({seeds[-1]}) if unknown>0 else ({parent["formula"]})'
    cache = {}
    for r in records:
        if r["sha256"] not in cache:
            policy = Controller(source(r["formula"]), r["cap"])
            result = measure(validation, policy)
            result["new_critical"] = sum(i is not None and not a.clean(i) and a.clean(j)
                for (a,_,_),i,j in zip(validation,result.pop("selected"),base["selected"]))
            result["hiding"] = hiding_violations(policy, validation)
            cache[r["sha256"]] = result
        r["validation"] = cache[r["sha256"]]
        r["qualified"] = qualify(r["validation"],base) and not r["validation"]["new_critical"]
    pool = [r for r in records if r["bytes"] <= 4096]
    winner = min(pool,key=lambda r:(not r["qualified"],r["validation"]["mean"],
                                   r["validation"]["worst"],r["bytes"]))
    return records, winner


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    def save(name, data):
        (out/name).write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    def split(lo, hi):
        archives = [generate(n) for n in range(lo,hi)]
        return [(a,observe(a),options(a,"G2")) for a in archives]
    dev, val = split(0,600), split(600,800)
    trials, winner = search(dev,val)
    save("capacity.json", {str(limit): [r["sha256"] for r in trials if r["bytes"] <= limit]
                           for limit in LIMITS})
    save("trials.json",trials)
    save("lock.json",dict(winner=winner, controls=CONTROLS,
          implementation={p.name:digest(p.read_bytes()) for p in (
          Path(__file__), ROOT/"entry/guard.py",ROOT/"entry/decision.py")}))
    (out/"candidate.policy").write_bytes(source(winner["formula"]))
    policies = [Controller(source(x)) for x in (*CONTROLS,winner["formula"])]
    save("families.json",[x[0] for x in FAMILIES])
    summary = {}
    sealed = split(800,1000)
    for name, cases in (("discovery",dev),("validation",val),("transfer",sealed)):
        summary[name] = {}
        save(name+"-archives.json",[asdict(a) for a,_,_ in cases])
        for arm in ("G0","G1","G2","G3"):
            block = [(a,obs,options(a,arm)) for a,obs,_ in cases]
            row = [measure(block,p) for p in policies]
            none = [[j for j,i in enumerate(r["selected"]) if i is None] for r in row]
            assert all(x==none[0] for x in none)
            picks = [r.pop("selected") for r in row]
            save(name+"-"+arm+".json",picks)
            # Regret alone cannot excuse a newly unsafe pick. Compare the same
            # archives, not just the two counts of violations.
            for ranker,chosen in zip(row,picks):
                ranker["new_critical"]=sum(i is not None and a.clean(j) and not a.clean(i)
                        for (a,_,_),j,i in zip(block,picks[0],chosen))
            summary[name][arm] = dict(classification=classify(block,arm), rankers=row)
        print(name, "G2",[(round(r["mean"],3),round(r["worst"],2),r["critical"],r["abstained"])
                          for r in summary[name]["G2"]["rankers"]])
    save("matrix.json",summary)
    base,*_,candidate = summary["transfer"]["G2"]["rankers"]
    screen = (winner["qualified"] and qualify(candidate,base) and not candidate["new_critical"])
    save("screen.json",{"validation":winner["qualified"],"transfer_new_critical":candidate["new_critical"],
                        "advance_to_matched_test":screen,"promoted":False})
    print("P4",winner["formula"],"advance to matched testing",screen)
    print("Unique selector sources",len(set(r["sha256"] for r in trials)))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    run(parser.parse_args().out)
