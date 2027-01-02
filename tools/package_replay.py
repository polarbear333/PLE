"""Private read-only endpoint contrast. No recorded code, commands or final outputs executed."""
import argparse
import asyncio
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

from tools.delivery_audit import configured
from tools.diagnose import pilot, read
from tools.heat_audit import capture_path
from tools.readiness_audit import NAME, compare_target
from tools.wind_audit import require

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"entry"))
from harness import INSPECT, Policy


def work_directory(path):
    files = list(path.glob("*.txt"))
    require(len(files) == 1, "ambiguous console")
    lines = files[0].read_text(encoding="utf-8").splitlines()
    values = [m[1] for line in lines if (m := re.fullmatch(
        r"task sent: workdir (/[^,]*), (?:no time limit|\d+ s left), \d+ MCP server\(s\)", line))]
    require(len(values) == 1, "work directory unavailable")
    cwd = PurePosixPath(values[0])
    require(str(cwd) == values[0] and ".." not in cwd.parts, "unexpected directory")
    return cwd


def proposals(instruction, cwd):
    """Frozen baseline hypothesis and independent support. Never issue either command."""
    names = set(NAME.findall(instruction))
    if len(names) != 1:
        return None, None
    relative = str(cwd / names.pop())
    paths = set()
    for m in re.finditer(r"(?<![\w./-])/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.zip(?![\w-]|\.\w)",
                         instruction, re.I):
        p = PurePosixPath(m[0])
        if str(p) == m[0] and ".." not in p.parts and p.is_relative_to(cwd):
            paths.add(str(p))
    return relative, paths.pop() if len(paths) == 1 else None


def unrelated_zip():
    buf = BytesIO()
    with ZipFile(buf,"w") as z:
        z.writestr("fixture.txt", "Unrelated example")
    return buf.getvalue()


async def cases(data):
    results = {}
    for scenario in ("missing","intact","other_valid","corrupt","directory","symlink",
                     "read_error","cancelled"):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"probe.zip"
            if scenario == "intact":
                p.write_bytes(data)
            elif scenario == "other_valid":
                p.write_bytes(unrelated_zip())
            elif scenario == "corrupt":
                p.write_bytes(b"PK\x03\x04")
            elif scenario == "directory":
                p.mkdir()
            elif scenario == "symlink":
                (p.parent/"fixture").write_bytes(unrelated_zip())
                p.symlink_to("fixture")
            policy = Policy("verify")
            row = dict(commands=0, result_bytes=0)
            async def bash(command, timeout_sec):
                require(shlex.split(command)==["python3","-I","-c",INSPECT,p.name],
                        "unexpected verifier")
                if scenario == "cancelled":
                    raise asyncio.CancelledError
                row["commands"] += 1
                if scenario == "read_error":
                    raise RuntimeError("simulated read failure")
                outcome = subprocess.run([sys.executable,"-I","-c",INSPECT,p.name],cwd=folder,
                    capture_output=True,timeout=timeout_sec,check=False)
                return "exit code %d\n"%outcome.returncode+outcome.stdout.decode("utf-8")
            start = time.perf_counter()
            try:
                text = await policy.call("check_file", {"path":p.name}, bash)
                row["result_bytes"] = len(text.encode("utf-8"))
            except asyncio.CancelledError:
                if scenario != "cancelled":
                    raise
                row["cancelled"] = True
            row["elapsed_ms"] = round(1000*(time.perf_counter()-start),3)
            row["integrity_ok"] = policy.files.get(p.name) == "ok"
            policy.invalidate()
            row["ok_after_edit"] = policy.files.get(p.name) == "ok"
            results[scenario] = row
    return results


async def audit(root,labels):
    records = pilot(root, labels)
    output = {}
    for label, run in records["runs"].items():
        base = root/"runs"/label
        output[label] = {}
        for source in read(base/"results.json")["tasks"]:
            task = source["id"]
            current = run["tasks"][task]
            if current is None:
                output[label][task] = None
                continue
            require(current.get("completed") and not current["capture_error"], "unusable trial")
            trial = base/source["trial"]
            cwd = work_directory(trial/"agent")
            steps = read(trial/"agent/trajectory.json")["steps"]
            require(steps and steps[0].get("source") == "user", "no assignment")
            proposed = proposals(steps[0]["message"],cwd)
            roots, _ = configured(root/"ple",base,task)
            package = capture_path(trial) if current["captured"] else None
            saved = "/"+package.relative_to(trial/"deliverables/files").as_posix() if package else None
            locators = {}
            for key, path in zip(("relative","absolute"),proposed):
                status, match = compare_target(path, roots, saved)
                locators[key] = dict(comparison=status, captured_match=match)
            report = dict(locators=locators, calls=current["requests"])
            if package and any(v["captured_match"] for v in locators.values()):
                require(package.stat().st_size <= 128*1024**2, "large package")
                report["checks"] = await cases(package.read_bytes())
            output[label][task] = report
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("labels",nargs="+")
    p.add_argument("--out",type=Path, required=True)
    a = p.parse_args()
    result = asyncio.run(audit(a.root,a.labels))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
