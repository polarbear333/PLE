"""Model-free engineering trajectories. Use common action costs and exogenous edits."""
from collections import Counter
import json
from pathlib import Path
from random import Random
from statistics import mean
import sys

from tools.discover import Controller, Requirement, Universe, Check, description
from decision import ACTIONS
from recovery import Archive, dominates
from strict import state

MODES = ("forward","verified","provisional")
COST = dict(checkpoint=1,restore=2,solve=3,check=1,repair=3,branch=4,
            optimize=3,abandon=1,bind=1,search=1)
# Hold out a nonlinear capacity relationship, including impossible bounds.
FAMILIES = ("parallel_capacity","coupled_members","nonlinear_capacity")


def scenario(seed, family):
    rng = Random(seed)
    need = rng.randrange(14,27)
    minimum = rng.randrange(2,6)
    budget = (need-3 if seed%5==0 else need+rng.randrange(2,10))
    def values(raw):
        x,y=json.loads(raw)
        capacity = (x+y, x+y-abs(x-y)*.25, 2*(x*y)**.5)[family]
        return capacity,min(x,y),x+1.2*y
    def world(n, epoch):
        return Universe(tuple(Requirement(k,True,"spec",str(v),"assembly","ratio",level,
                        "governing","loss of function",("clause",))
                        for k,v,level in (("capacity",n,3),("redundancy",minimum,2),
                                         ("cost",budget,1))),epoch,True)
    def verify(raw,w):
        cap, reserve, price = values(raw)
        limits = [float(r.revision) for r in w.requirements]
        margins = (cap-limits[0],reserve-limits[1],limits[2]-price)
        return ({r.key:Check("pass" if m>=0 else "fail",max(0,-m/l),"recompute")
                 for r,l,m in zip(w.requirements,limits,margins)},-price)
    return world(need,1),world(need+3,2),verify,values,need,minimum,budget


def simulate(seed,family,policy,mode,budget=24,disable_at=None, *,
             late_change=True, edit_draws=False, audit=False):
    first,revised,verify,values,need,minimum,limit=scenario(seed,family)
    a=Archive(first,verify,policy,mode)
    stats=Counter()
    # Same initial conditions for all arms. The clock drives late evidence.
    clock=0
    step=0
    progress=False
    first_feasible=None
    first_bytes=None
    first_epoch=None
    edits=0
    scheduled=late_change and seed%3==0
    trace=[]
    while clock < budget:
        if scheduled and clock >= budget//2 and a.world.epoch==1:
            a.revise(revised)
            progress=False
        if clock==disable_at:
            a.mode="forward"
            a.partial=()
        before=a.current
        features=state(a,budget-clock,step,progress)
        allowed={k for k in ACTIONS if COST.get(k,0)<=budget-clock}
        if not a.choices():
            allowed.discard("restore")
        if not before:
            allowed.intersection_update({"solve","finish"})
        if not progress:
            allowed.discard("checkpoint")
        if a.mode!="provisional":
            allowed.discard("checkpoint")
        action=policy.action(features,allowed)
        if action=="finish":
            break
        trace.append((clock,action,tuple(c.state for c in before.version.checks) if before else ()))
        stats[action]+=1
        step+=1
        clock+=COST[action]
        progress=False
        if action=="checkpoint":
            a.checkpoint()
        elif action=="restore":
            restored=a.restore()
            if dominates(before,restored) or before.data==restored.data:
                stats["unnecessary"]+=1
            stats["restored_passes"]+=sum(x.state!="pass" and y.state=="pass"
                for x,y in zip(before.version.checks,restored.version.checks))
        elif action=="abandon":
            a.current=None
        elif action=="check":
            a.stage(before.data)
        else:
            edits+=1
            rng=Random(seed*1000+(3*edits if edit_draws else clock))
            target=int(a.world.requirements[0].revision)
            if not before or action in ("solve","branch"):
                x,y=target//2+rng.randrange(-5,6),target//2+rng.randrange(-5,6)
            else:
                x,y=json.loads(before.data)
                missing=[c.state!="pass" for c in before.version.checks]
                if action=="optimize":
                    y-=1
                elif missing[1]:
                    x,y=max(minimum,x),max(minimum,y)
                elif missing[0]:
                    x+=max(1,round(target-values(before.data)[0]))
                else:
                    x,y=x+1,y-2
                if rng.random()<.28:
                    x-=rng.randint(2,6)
            a.stage(json.dumps([max(1,x),max(1,y)]).encode())
            progress=True
            if before:
                stats["repairs"]+=sum(c.state=="fail" and d.state=="pass"
                    for c,d in zip(before.version.checks,a.current.version.checks))
        if a.current and a.world.feasible(a.current.version) and first_feasible is None:
            first_feasible=clock
            first_bytes=a.current.data
            first_epoch=a.world.epoch
    # Apply the same externally scheduled revision even after early termination.
    if scheduled and a.world.epoch==1:
        a.revise(revised)
    # Reserve a fixed eight verifier calls for delivery in all arms.
    end=a.revalidations
    final=a.select()
    assert a.revalidations-end<=8
    target=need+(3 if a.world.epoch==2 else 0)
    # Independent outcome from artifact bytes, including withheld and unreached cases.
    def score(item):
        if not item:
            return [],0.
        cap,reserve,price=values(item.data)
        good=[cap>=target,reserve>=minimum,price<=limit]
        return good,40*mean(good)+60*all(good)*min(1,target/price)
    flags,utility=score(final)
    if disable_at is None and flags:
        for t,action,prior in trace:
            if action=="restore":
                alt=simulate(seed,family,policy,mode,budget,disable_at=t,
                             late_change=late_change,edit_draws=edit_draws)
                if alt["final_passes"]:
                    stats["prevented"]+=int(any(p=="pass" and good and not other
                        for p,good,other in zip(prior,flags,alt["final_passes"])))
    extra={}
    if audit:
        still_good=None
        if first_bytes:
            cap,reserve,price=values(first_bytes)
            still_good=cap>=target and reserve>=minimum and price<=limit
        extra=dict(first_epoch=first_epoch,first_valid_at_end=still_good,
                   final_epoch=a.world.epoch,edits=edits)
    return dict(seed=seed,family=FAMILIES[family],mode=mode,budget=budget,spent=clock,
                checks=a.revalidations,first=first_feasible,feasible=bool(flags and all(flags)),
                final_passes=flags,partial=sum(flags),withheld=not final,utility=utility,
                impossible=seed%5==0,actions=dict(stats),trace=trace,
                recovery_cost=stats["restore"]*COST["restore"]+stats["checkpoint"]*COST["checkpoint"],
                **extra)


def summaries(rows):
    costs=Counter()
    for r in rows:
        costs.update(r["actions"])
    reached=[r["first"] for r in rows if r["first"] is not None]
    return dict(n=len(rows),utility=mean(r["utility"] for r in rows),
                feasible=sum(r["feasible"] for r in rows),abstained=sum(r["withheld"] for r in rows),
                first_mean=mean(reached) if reached else None,unreached=len(rows)-len(reached),
                partial=mean(r["partial"] for r in rows),actions=dict(costs),
                recovery_cost=mean(r["recovery_cost"] for r in rows))


def check_recovery(out):
    out.mkdir(parents=True,exist_ok=False)
    raw=b"rank=-1000*lost+p\nsolve=1-candidate\ncheck=stale\ncheckpoint=progress\nrestore=regressed\nrepair=failed\nfinish=1\n"
    (out/"candidate.policy").write_bytes(raw)
    report={}
    for mode in MODES:
        rows=[simulate(i,2,Controller(raw),mode,h) for i in range(140,240) for h in (12,24,36)]
        report[mode]=summaries(rows)
        report[mode]["impossible"]=summaries([r for r in rows if r["impossible"]])
        (out/(mode+".json")).write_text(json.dumps(rows,indent=1))
        print(mode,report[mode])
    (out/"summary.json").write_text(json.dumps(report,indent=1))


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    def save(name,data):
        (out/name).write_text(json.dumps(data,indent=1)+"\n")
    # Ranking stays at P0 after its challenger failed the sealed safety check.
    head="rank=-1000*lost+p\nsolve=1-candidate\ncheck=stale\n"
    end="repair=failed\nfinish=1\n"
    plans=["checkpoint=progress\nrestore=regressed\n", "optimize=feasible\n",
           "branch=failed>1\ncheckpoint=progress\nrestore=regressed\n",
           "checkpoint=progress\nrestore=regressed*(left<8)\n",
           "abandon=(failed>1)*(attempts<4)\nrestore=regressed\n"]
    logs=[]
    for round_id in range(2):
        batch=[]
        for j,body in enumerate(plans):
            raw=(head+body+end).encode()
            c=Controller(raw)
            rows=[simulate(i,f,c,"provisional",h) for i in range(40)
                  for f in range(2) for h in (12,24)]
            summary=summaries(rows)
            batch.append(dict(source=raw.decode(),round=round_id,**description(raw),**summary))
        logs.extend(batch)
        best=max(batch,key=lambda r:(r["utility"],-r["recovery_cost"],-r["bytes"]))
        body=best["source"][len(head):-len(end)]
        trigger="failed>0" if best["unreached"] else "regressed"
        plans=[prefix+body for prefix in (
            "checkpoint=progress*(left>6)\n", "restore=regressed*(left<6)\n",
            f"branch=({trigger})*(attempts>3)\n","optimize=feasible*(left>6)\n",
            "restore=regressed\ncheckpoint=progress*(failed<2)\n")]
    chosen=max(logs,key=lambda r:(r["utility"],-r["recovery_cost"],-r["bytes"]))
    save("lock.json",dict(chosen=chosen,search=logs))
    (out/"candidate.policy").write_bytes(chosen["source"].encode())
    c=Controller(chosen["source"].encode())
    rows={m:[simulate(i,2,c,m,h) for i in range(40,140) for h in (12,24,36)] for m in MODES}
    report={}
    for m,group in rows.items():
        save(m+".json",group)
        report[m]=summaries(group)
        report[m]["by_horizon"]={h:summaries([x for x in group if x["budget"]==h]) for h in (12,24,36)}
        report[m]["impossible"]=summaries([x for x in group if x["impossible"]])
        print(m,summaries(group))
    save("summary.json",report)


if __name__=="__main__":
    (check_recovery if "--mechanism" in sys.argv else run)(Path(sys.argv[1]))
