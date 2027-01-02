"""Observable-only query proposals. No archive labels, generator or scoring API."""
from dataclasses import asdict, replace
import json
from random import Random

from tools.discover import Check, Controller, CONTROLS, source
from harness import Register

P0 = Controller(source(CONTROLS[0]))
UNRESOLVED = ("unknown","conflict","stale")


def change(versions, i, j, check):
    v = versions[i]
    return versions[:i]+(replace(v,checks=v.checks[:j]+(check,)+v.checks[j+1:]),)+versions[i+1:]


def decide(world, versions):
    gates = world.gates("G2")
    ref = versions[0]
    ids = tuple(i for i,v in enumerate(versions) if world.eligible(v,ref,gates))
    winner = max(ids,key=lambda i:P0.score(world.observe(versions[i],ref)),default=None)
    return winner,ids


def cost(i,j):
    return 1+(i+j)%2


def probability(versions,j):
    states = [v.checks[j].state for v in versions]
    return (1+states.count("pass"))/(2+states.count("pass")+states.count("fail"))


def level(r):
    return r.severity() or (4 if r.hazard else 3)


def representation(world,versions,view):
    """Only query discovery uses this message. Exact gate state lives outside it."""
    pending = [(i,j) for i,v in enumerate(versions) for j,c in enumerate(v.checks)
               if c.state in UNRESOLVED]
    if view=="C0":
        payload = [asdict(world),[asdict(v) for v in versions]]
    elif view in ("C1","C2"):
        registers = []
        for i,v in enumerate(versions):
            reg = Register()
            reg.record([dict(key=r.key,document=r.source,clause=r.evidence[0],scope=r.scope,
                             revision=r.revision,source=r.source,value=c.state,
                             state="conflict" if c.state=="conflict" else
                                   "uncertain" if c.state in UNRESOLVED else "confirmed")
                        for r,c in zip(world.requirements,v.checks)])
            registers.append(reg.records)
        pending = [(i,j) for i,reg in enumerate(registers) for j,r in enumerate(world.requirements)
                   if reg[r.key]["state"]!="confirmed"]
        payload = registers if view=="C1" else [
            registers,[[v.digest,v.epoch,[c.witness for c in v.checks]] for v in versions]]
    elif view=="C3":
        payload = [[i,j,versions[i].checks[j].state,world.requirements[j].source,
                    world.requirements[j].revision,round(probability(versions,j),3)] for i,j in pending]
    elif view=="C4":
        payload = ["".join("1" if c.state=="pass" else "0" if c.state=="fail" else "?"
                           for c in v.checks) for v in versions]
        pending = [(i,j) for i,row in enumerate(payload) for j,s in enumerate(row) if s=="?"]
    else:
        raise ValueError("representation")
    size = len(json.dumps(payload,separators=(",",":"),ensure_ascii=False).encode())
    return pending,size


def influence(world,versions,i,j):
    predicted = []
    for state in ("pass","fail"):
        trial = change(versions,i,j,Check(state,witness="hypothesis"))
        winner,ids = decide(world,trial)
        coverage = world.observe(trial[winner],trial[0])["p"] if winner is not None else 0
        predicted.append((winner,set(ids),coverage))
    (a,left,gain),(b,right,loss) = predicted
    return int(a!=b),len(left^right),abs(gain-loss)


def propose(world,versions,arm,pending,allowance,seed):
    options = [(i,j) for i,j in pending if cost(i,j)<=allowance]
    if not options or arm=="V0":
        return None
    if arm=="V1":
        return Random(seed).choice(options)
    if arm=="V6":
        return options[0]
    def priority(pair):
        i,j = pair
        p = probability(versions,j)
        if arm=="V2":
            return (level(world.requirements[j]),)
        if arm=="V3":
            return (p*(1-p),)
        switched,affected,spread = influence(world,versions,i,j)
        if arm=="V4":
            return switched,affected
        if arm=="V5":
            exposure = level(world.requirements[j])*affected
            return (p*(1-p)*(switched*(1+spread)+exposure)/cost(i,j),)
        raise ValueError("verification arm")
    score,pair = max(((priority(x),x) for x in options),key=lambda t:t[0])
    return pair if any(score) else None


def repair(world,versions):
    """One deterministic edit on a non-reference version with an observed failure."""
    options = [(i,j) for i,v in enumerate(versions) for j,c in enumerate(v.checks)
               if i and c.state=="fail"]
    def priority(pair):
        i,j = pair
        r = world.requirements[j]
        v = world.observe(versions[i],versions[0])
        return r.mandatory,v["hard"],level(r),v["p"]
    return max(options,key=priority,default=None)
