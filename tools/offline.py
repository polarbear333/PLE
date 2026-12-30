"""Replay only generated fixtures. Never starts a model, kit or grader."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import platform
import re
import subprocess
from tempfile import TemporaryDirectory

import replays as data
from controls import bash
from harness import Policy

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "work" / "offline"
ORIGINAL = OUT / "v00-baseline" / "entry" / "harness.py"
ORIGINAL_HASH = "b761378f84c23942a616511ba8ff4a7774bc96953aa1f34ed691a6e20572ac75"
LIMIT = dict(op=">=", limit=0.25, limit_unit="ratio")
FIELD = dict(pointer="/yield", unit_pointer="/unit")


def original():
    if sha256(ORIGINAL.read_bytes()).hexdigest() != ORIGINAL_HASH:
        raise ValueError("Baseline differs from the frozen source")
    spec = importlib.util.spec_from_file_location("original", ORIGINAL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Policy


def record(label, phase, rows, summary):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", label):
        raise ValueError("Use a unique lowercase run label")
    private = ROOT / "work/offline-history.git"
    git = ["git"]
    if private.exists():
        git += ["--git-dir=" + str(private), "--work-tree=" + str(ROOT)]

    def revision(*args):
        return subprocess.check_output(git + list(args), cwd=ROOT, text=True).strip()

    sources = [p for folder in ("entry", "tools", "tests") for p in (ROOT/folder).glob("*.py")]
    report = dict(synthetic_only=True, label=label, phase=phase,
                  utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                  revision=revision("rev-parse", "HEAD"),
                  instructions_chars=len(Policy("verify").instructions()),
                  files={p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest()
                         for p in sorted(sources)}, frozen_baseline=ORIGINAL_HASH,
                  model=None, judge=None, api_calls=0, rows=rows, summary=summary)
    directory = OUT / label
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "report.json").open("x", encoding="utf8") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    print(label, report["revision"])
    print(json.dumps(summary, indent=2))


async def verdict(policy, **args):
    result = await policy.call("check_limit", {"key": "criterion", **args}, bash)
    if result.startswith("Check incomplete:"):
        return "unknown"
    return "pass" if json.loads(result)["pass"] else "fail"


async def inspect(policy, path):
    await policy.call("check_file", {"path": str(path)}, bash)
    return policy.files[str(path)] == "ok"


async def compare_exports(path, baseline, reserved):
    rows = []
    cases, target, field = data.EXPORTS, LIMIT, FIELD
    working = dict(value=25, unit="%")
    if reserved:
        cases = data.RESERVED
        target = dict(op="<=", limit=1, limit_unit="m")
        field = dict(pointer="/a~1b/0/~0n", unit_pointer="/a~1b/0/u")
        working = dict(value=1, unit="m")
    for name, body, expected in cases:
        path.write_text(body, encoding="utf8")
        results = {}
        for arm, cls in [("original", baseline), ("saved", Policy), ("removed", Policy)]:
            policy = cls("verify")
            parsed = await inspect(policy, path)
            measurement = dict(saved=dict(path=str(path), **field)) if arm == "saved" else working
            results[arm] = await verdict(policy, **target, **measurement) if parsed else "unknown"
        rows.append(dict(family="export", name=name, expected=expected, **results))
    return rows


async def compare_sources(path, bind):
    path.write_text(data.EXPORTS[0][1], encoding="utf8")
    rows = []
    for name, evidence, expected in data.SOURCES:
        saved = dict(path=str(path), **FIELD)
        first = {k: evidence[0][k] for k in LIMIT}
        fixed = await verdict(Policy("verify"), saved=saved, **first)
        row = dict(family="source", name=name, expected=expected, first=fixed)
        if bind:
            binding = dict(**data.TARGET, constraints=evidence)
            row["matched"] = await verdict(Policy("verify"), saved=saved, binding=binding)
            row["removed"] = await verdict(Policy("verify"), saved=saved, **first)
        rows.append(row)
    return rows


async def compare_edits(path, baseline):
    rows = []
    for name, body, expected in (data.EXPORTS[1], data.EXPORTS[2]):
        results = {}
        for arm, cls in [("original", baseline), ("saved", Policy), ("no_invalidation", Policy)]:
            path.write_text(data.EXPORTS[0][1], encoding="utf8")
            policy = cls("verify")
            measurement = (dict(saved=dict(path=str(path), **FIELD)) if arm != "original"
                           else dict(value=25, unit="%"))
            if not await inspect(policy, path) or await verdict(policy, **measurement, **LIMIT) != "pass":
                raise ValueError("Edit requires an initial pass")
            # Same sequence as write_file followed by check_file.
            if arm != "no_invalidation":
                policy.invalidate()
            path.write_text(body, encoding="utf8")
            if not await inspect(policy, path):
                raise ValueError("Both edits must preserve parseability")
            prompted = bool(policy.review())
            results[arm] = dict(review=prompted, final=(
                await verdict(policy, **measurement, **LIMIT) if prompted else "pass"))
        rows.append(dict(family="edit", name=name, expected=expected, **results))
    return rows


async def wrong_target(path):
    path.write_text(data.EXPORTS[0][1], encoding="utf8")
    evidence = [data.A1, data.A2]
    result = {}
    for revision in ("R1", "R2"):
        binding = dict(data.TARGET, revision=revision, constraints=evidence)
        result[revision] = await verdict(Policy("verify"), saved=dict(path=str(path), **FIELD),
                                         binding=binding)
    return dict(family="target_error", name="incorrect caller revision", expected="fail", **result)


def paired(rows, before, after):
    counts = Counter()
    for row in rows:
        a, b = row[before], row[after]
        if isinstance(a, dict):
            a, b = a["final"], b["final"]
        expected = row["expected"]
        counts["kept" if a == b == expected else "repaired" if b == expected
               else "regressed" if a == expected else "both_wrong"] += 1
        if "removed" in row and a != row["removed"]:
            raise ValueError("Rule removal did not reproduce the control")
    return dict(counts)


async def run(label, phase):
    baseline = original()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "unit's report.json"
        rows = await compare_exports(path, baseline, phase == "reserved")
        summary = {"export": paired(rows, "original", "saved")}
        if phase != "reserved":
            edits = await compare_edits(path, baseline)
            rows.extend(edits)
            summary["edit"] = paired(edits, "original", "saved")
            summary["invalidation"] = paired(edits, "no_invalidation", "saved")
            sources = await compare_sources(path, phase == "binding")
            rows.extend(sources)
            summary["source"] = paired(sources, "first", "matched" if phase == "binding" else "first")
            if phase == "binding":
                diagnostic = await wrong_target(path)
                rows.append(diagnostic)
                summary["caller_error"] = {k: diagnostic[k] for k in ("expected", "R1", "R2")}
    record(label, phase, rows, summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("phase", choices=("read", "binding", "reserved"))
    ns = parser.parse_args()
    asyncio.run(run(ns.label, ns.phase))
