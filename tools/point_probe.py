"""Synthetic evidence experiment. No model, kit data or release-path dependencies."""
import argparse
from collections import Counter
from dataclasses import dataclass, replace
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path


@dataclass(frozen=True)
class Point:
    demand: int
    hours: int
    watts: int


@dataclass(frozen=True)
class Source:
    scope: str
    revision: str
    rows: tuple[tuple[int, int, str], ...]


def digest(value):
    return sha256(repr(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Observation:
    artifact: str
    authority: str
    point: int
    result: str

    def current(self, points, authority):
        if digest(points)!=self.artifact or authority!=self.authority:
            return "stale"
        return self.result


def choose(points, design, policy):
    if policy=="peak":
        return max(points,key=lambda p:(p.demand,p.watts*p.hours))
    if policy=="ordinary":
        return max((p for p in points if p.demand<=design),key=lambda p:p.watts*p.hours,
                   default=None)
    raise ValueError("unknown selection policy")


def observe(points, selected, supplied, authority, scope, revision):
    """A trusted fixture binds the witness before the candidate is generated."""
    def reading(state):
        return Observation(digest(points),authority,selected.demand if selected else None,state)
    if (not selected or not supplied or not authority or digest(supplied)!=authority
            or supplied.scope!=scope or supplied.revision!=revision
            or selected not in points or sum(p.demand==selected.demand for p in points)!=1):
        return reading("unknown")
    matches = [(v,u) for x,v,u in supplied.rows if x==selected.demand]
    if len(matches)!=1:
        return reading("unknown")
    v,unit = matches[0]
    if type(v) is not int or unit not in ("W","kW"):
        return reading("unknown")
    expected = Fraction(v)*(1000 if unit=="kW" else 1)
    return reading("agree" if expected==selected.watts else "disagree")


# This fixture is the only independent authority. An untrusted copy of a
# proposed output is never added to the independently accepted sources.
ORIGIN = Source("device","R1",((2,1,"kW"),(9,4000,"W")))
AUTHORITY = digest(ORIGIN)


def cases():
    for ordinary,peak in ((False,False),(True,False),(False,True),(True,True)):
        points = (Point(2,40,1100 if ordinary else 1000),Point(9,2,4400 if peak else 4000))
        yield points,ORIGIN,{2:ordinary,9:peak}
    biased = (Point(2,40,1100),Point(9,2,4400))
    copied = replace(ORIGIN,rows=tuple((p.demand,p.watts,"W") for p in biased))
    yield biased,copied,{2:True,9:True}


def evaluate():
    summary = {}
    for rule in ("peak","ordinary"):
        for with_source in (False,True):
            result = Counter()
            for points,source,broken in cases():
                # All self-reported sums are coherent even after the interventions.
                selected = choose(points,6,rule)
                witness = source if with_source else None
                ob = observe(points,selected,witness,AUTHORITY,"device","R1")
                state = ob.current(points,AUTHORITY)
                flagged = state=="disagree"
                detected = flagged and broken[selected.demand]
                result.update(cases=1,attempts=1,defects=sum(broken.values()),
                              detected=int(detected),missed=sum(broken.values())-int(detected),
                              false_alarms=int(flagged and not detected),
                              unresolved=int(state=="unknown"),agreement=int(state=="agree"))
            summary[rule+("_with" if with_source else "_without")] = dict(result)
    return summary


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    args = p.parse_args()
    with args.out.open("x") as f:
        json.dump(evaluate(),f,indent=2)
