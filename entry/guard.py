"""Task-local facts from the independent verifier. No score or model-facing setters."""
from dataclasses import dataclass, replace
from hashlib import sha256
from math import isfinite
from typing import NamedTuple


@dataclass(frozen=True)
class Requirement:
    key: str
    mandatory: bool
    source: str
    revision: str
    scope: str
    unit: str
    consequence: int = 0  # 0 = CU
    confidence: str = "unresolved"
    failure_mode: str = ""
    evidence: tuple[str, ...] = ()
    depends: tuple[str, ...] = ()
    hazard: bool = False
    uncertainty: str = ""

    def severity(self):
        if self.confidence in ("governing", "validated", "corroborated") and (
            self.failure_mode and self.evidence and all(self.evidence)
        ):
            return self.consequence
        return 0


@dataclass(frozen=True)
class Check:
    state: str = "unknown"
    magnitude: float | None = None
    witness: str = ""

    def __post_init__(self):
        if self.state not in {"pass", "fail", "unknown", "stale", "conflict"}:
            raise ValueError("verification state")
        if self.state in ("pass", "fail") and not self.witness:
            raise ValueError("missing independent evidence")
        if self.magnitude is not None and (not isfinite(self.magnitude) or self.magnitude < 0):
            raise ValueError("invalid normalized violation")


@dataclass(frozen=True)
class Version:
    serial: int
    digest: str
    epoch: int
    checks: tuple[Check, ...]
    objective: float = 0  # independently measured utility, higher is better

    def stale(self, affected, epoch):
        return replace(self, epoch=epoch, checks=tuple(
            Check("stale") if i in affected else c for i, c in enumerate(self.checks)))


class Gate(NamedTuple):
    absolute: bool
    preserve: bool
    severity: int


@dataclass(frozen=True)
class Universe:
    requirements: tuple[Requirement, ...]
    epoch: int = 1
    complete: bool = False

    def __post_init__(self):
        keys = {r.key for r in self.requirements}
        if not keys or len(keys) != len(self.requirements):
            raise ValueError("need distinct requirements")
        for r in self.requirements:
            if (not all((r.key, r.source, r.revision, r.scope, r.unit))
                    or r.consequence not in range(5) or set(r.depends) - keys):
                raise ValueError("invalid requirement or provenance")

    def affected(self, keys):
        keys = set(keys)
        if keys - {r.key for r in self.requirements}:
            raise ValueError("missing dependency")
        while True:
            more = {r.key for r in self.requirements if keys.intersection(r.depends)} - keys
            if not more:
                return {i for i, r in enumerate(self.requirements) if r.key in keys}
            keys.update(more)

    def gates(self, arm="G2"):
        if arm not in ("G0", "G1", "G2", "G3"):
            raise ValueError("unknown protection")
        out = []
        for r in self.requirements:
            level = r.severity()
            if arm == "G0":
                out.append(Gate(False, r.mandatory, level))
            elif arm == "G1":
                out.append(Gate(level == 4 and r.confidence == "governing", False, level))
            else:
                critical = level == 4 or (not level and r.hazard)
                out.append(Gate(critical, level in (0, 3, 4), level))
        if arm == "G3":
            base = tuple(out)
            for i, r in enumerate(self.requirements):
                linked = [base[j] for j in self.affected([r.key])]
                out[i] = Gate(any(g.absolute for g in linked), any(g.preserve for g in linked),
                              max(g.severity for g in linked))
        return tuple(out)

    def current(self, v):
        return (v.epoch == self.epoch and len(v.checks) == len(self.requirements)
                and isfinite(v.objective))

    def feasible(self, v):
        return (self.current(v) and self.complete and
                all(c.state == "pass" for r, c in zip(self.requirements, v.checks) if r.mandatory))

    def eligible(self, v, ref, gates):
        if not self.current(v) or not self.current(ref) or len(gates) != len(v.checks):
            return False
        return all(c.state == "pass" or not (g.absolute or g.preserve and prev.state == "pass")
                   for g, prev, c in zip(gates, ref.checks, v.checks))

    def observe(self, v, ref):
        """Same vocabulary in every arm. Missing evidence gets the full risk bound."""
        if not self.current(v) or not self.current(ref):
            raise ValueError("mismatched reference")
        s = dict(p=0, hard=0, lost=0, mag=0., risk=0., peak=0., unknown=0, linked=0, major=0)
        for r, c, prev in zip(self.requirements, v.checks, ref.checks):
            if c.state == "pass":
                s["p"] += 1
                s["hard"] += int(r.mandatory)
                s["linked"] += sum(r.key in d.depends for d in self.requirements)
                continue
            level = r.severity() or 3
            missing = c.state != "fail"
            harm = 1. if missing or c.magnitude is None else min(1., c.magnitude)
            s["unknown"] += int(missing)
            s["lost"] += int(prev.state == "pass")
            s["mag"] += harm
            s["risk"] += level * (1 + harm)
            s["peak"] = max(s["peak"], level * harm)
            s["major"] += int(level >= 3)
        return s


def digest(payload):
    return sha256(payload).hexdigest()
