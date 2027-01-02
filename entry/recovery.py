"""Self-contained task versions. Verification and publication are trusted capabilities."""
from dataclasses import dataclass

from guard import Check, Universe, Version, digest


@dataclass(frozen=True)
class Snapshot:
    data: bytes
    version: Version


def dominates(a, b):
    """Preserve tradeoffs between individual passes, unknowns and violations."""
    def vector(s):
        for c in s.version.checks:
            yield int(c.state == "pass")
            yield int(c.state in ("pass", "fail"))
            yield -(c.magnitude if c.magnitude is not None else int(c.state != "pass"))
        yield s.version.objective
    pairs = list(zip(vector(a), vector(b)))
    return all(x >= y for x,y in pairs) and any(x > y for x,y in pairs)


class Archive:
    def __init__(self, world: Universe, verify, policy, mode="provisional"):
        if mode not in ("forward", "verified", "provisional"):
            raise ValueError("recovery mode")
        self.world, self.verify, self.policy, self.mode = world, verify, policy, mode
        self.serial = 0
        self.current = self.reference = self.incumbent = None
        self.partial = ()
        self.history = []
        self.events = []
        self.revalidations = 0
        self.evidence = [world]
        self.last = "Withheld. No independently confirmed delivery."

    def _read(self, data, previous=None):
        if type(data) is not bytes or not 0 < len(data) <= 9_000_000:
            raise ValueError("invalid artifact size or type")
        if previous and digest(data) != previous.version.digest:
            raise ValueError("checkpoint integrity")
        self.revalidations += 1
        checks, objective = self.verify(data, self.world)
        if (set(checks) - {r.key for r in self.world.requirements}
                or any(type(c) is not Check for c in checks.values())):
            raise ValueError("unexpected verification")
        self.serial += 1
        v = Version(self.serial, digest(data), self.world.epoch,
                    tuple(checks.get(r.key, Check()) for r in self.world.requirements), objective)
        if not self.world.current(v):
            raise ValueError("invalid verifier result")
        failures = tuple(r.key for r,c in zip(self.world.requirements,v.checks) if c.state == "fail")
        if failures:
            self.history.append((v.serial, v.digest, v.epoch, failures))
        return Snapshot(data,v)

    def stage(self, data):
        # The previous version stays immutable. A failed parse cannot reuse its checks.
        self.current = None
        self.current = self._read(data)
        if self.reference is None:
            self.reference = self.current
        self.events.append(("stage", self.current.version.serial))
        self._protect(self.current)
        return self.current

    def eligible(self, item):
        return self.world.eligible(item.version, self.reference.version, self.world.gates())

    def _protect(self, item):
        if self.world.feasible(item.version) and self.eligible(item):
            if not self.incumbent or item.version.objective > self.incumbent.version.objective:
                self.incumbent = item
            return True
        return False

    def score(self, item):
        return self.policy.score(self.world.observe(item.version, self.reference.version))

    def checkpoint(self):
        item = self.current
        if not item or self._protect(item) or self.mode != "provisional":
            return
        if any(i.version.digest == item.version.digest or dominates(i, item) for i in self.partial):
            return
        pool = [i for i in self.partial if not dominates(item, i)] + [item]
        self.partial = tuple(sorted(pool, key=self.score, reverse=True)[:5])
        self.events.append(("checkpoint", item.version.serial))

    def revise(self, new):
        old = {r.key:r for r in self.world.requirements}
        if new.epoch <= self.world.epoch:
            raise ValueError("evidence must advance")
        changed = [r.key for r in new.requirements if old.get(r.key) != r]
        affected = new.affected(changed)
        def stale(item):
            if item is None:
                return None
            indexed = {r.key:c for r,c in zip(self.world.requirements,item.version.checks)}
            checks = tuple(Check("stale") if j in affected else indexed[r.key]
                           for j,r in enumerate(new.requirements))
            v = item.version
            return Snapshot(item.data, Version(v.serial,v.digest,new.epoch,checks,v.objective))
        items = [stale(i) for i in (self.reference,self.current,self.incumbent,*self.partial)]
        self.world = new
        self.evidence.append(new)
        self.reference, self.current, prior, *partial = items
        self.incumbent = None
        self.partial = ()
        if self.reference:
            self.reference = self._read(self.reference.data, self.reference)
        # Rebuild from current evidence, retaining old failed observations in history.
        current = self.current
        try:
            for snap in (prior,*partial):
                if snap:
                    self.current = self._read(snap.data,snap)
                    self.checkpoint()
        finally:
            self.current = current

    def choices(self):
        if self.mode == "forward":
            return ()
        return ((self.incumbent,) if self.incumbent else ()) + (
            self.partial if self.mode == "provisional" else ())

    def restore(self, serial=None):
        items = [i for i in self.choices() if serial is None or i.version.serial == serial]
        if not items:
            raise ValueError("restore unavailable")
        item = max(items,key=lambda i:(i is self.incumbent,self.score(i)))
        restored = self._read(item.data,item)
        self.events.append(("restore", item.version.serial, restored.version.serial))
        self.current = restored
        return restored

    def select(self):
        """Revalidate one real reference and the exact same bytes for every option."""
        if not self.reference:
            return None
        self.reference = self._read(self.reference.data,self.reference)
        pool = {}
        # The final verified incumbent is protected in every mode. Modes restrict
        # exploration. Forward-only cannot recover an older partial output.
        for item in (self.incumbent,self.current,*self.partial):
            if item and item.version.digest not in pool:
                checked = self._read(item.data,item)
                if self.eligible(checked):
                    pool[item.version.digest] = checked
        feasible = [i for i in pool.values() if self.world.feasible(i.version)]
        self.incumbent = max(feasible,key=lambda i:i.version.objective,default=None)
        return self.incumbent or max(pool.values(),key=self.score,default=None)

    def diagnostics(self, item):
        if not item:
            return "no version"
        counts = {k:sum(c.state == k for c in item.version.checks)
                  for k in ("fail","unknown","stale","conflict")}
        return ", ".join(f"{k}={n}" for k,n in counts.items())

    async def deliver(self, publish, remaining, cancelled):
        """Only a trusted publisher may install bytes and return an independent readback."""
        self.last = "Withheld. Delivery check did not complete."
        if cancelled() or remaining() <= 0:
            return self.last
        selected = self.select()
        if not selected:
            self.last = "Withheld. No eligible design. " + self.diagnostics(self.current)
            return self.last
        if cancelled() or remaining() <= 0:
            return self.last
        epoch = self.world.epoch
        self.last = "Delivery unconfirmed. No compliance claim."
        observed = await publish(selected.data)
        if observed != selected.data or epoch != self.world.epoch:
            return self.last
        label = ("Verified against the current hard checks." if self.world.feasible(selected.version)
                 else "Provisional. Full compliance is unverified.")
        self.last = "Delivery confirmed. " + label + " " + self.diagnostics(selected)
        return self.last
