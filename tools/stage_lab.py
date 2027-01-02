"""Prepare an isolated WSL development copy, without credentials or model calls."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ("v04-recovery", "v05-reserved", "p01-dev", "p02-reserved")


def sources():
    for name in ("tools/eval_review.css", "notebooks/PLE_Experiments.ipynb",
                 "research/evidence-cases.json", "tools/basalt/trial.py",
                 "tools/basalt/build_first.py"):
        yield ROOT / name
    for folder in ("entry", "tools", "tests"):
        yield from (ROOT / folder).glob("*.py")
    for name in (".gitattributes", ".gitignore", "LICENSE", "NOTICE", "requirements.txt",
                 "submission.yaml", "controller.policy"):
        yield ROOT / "entry" / name
    yield ROOT / "work/offline/v00-baseline/entry/harness.py"
    for name in FIXTURES:
        yield ROOT / "work/offline" / name / "report.json"


def prepare(lab, revision, context_study):
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Expected a Git source revision")
    lab = lab.expanduser().resolve(strict=True)
    for path in (".venv/bin/python", "ple/.venv/bin/python"):
        if not (lab / path).is_file():
            raise SystemExit(f"Missing {lab/path}. Prepare the native Linux lab first.")
    os.umask(0o077)
    stage = Path(tempfile.mkdtemp(prefix="ple-plan-lab-", dir="/var/tmp"))
    print(f"Private worker {stage}", file=sys.stderr)
    for src in sources():
        if src.is_symlink():
            raise ValueError(f"Unexpected source link at {src.name}")
        dst = stage / src.relative_to(ROOT)
        dst.parent.mkdir(exist_ok=True, parents=True)
        dst.write_bytes(src.read_bytes().replace(b"\r\n", b"\n"))
    for directory in ("ple", ".venv"):
        (stage / directory).symlink_to(lab / directory, target_is_directory=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ("OPENAI_", "MODEL_", "JUDGE_", "GOOGLE_API_", "ANTHROPIC_", "PLE_", "GIT_", "PYTHON"))}
    env.update(PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1",
               MPLCONFIGDIR=str(stage / ".mpl"), UV_OFFLINE="1", HF_HUB_OFFLINE="1")
    py = "./.venv/bin/python"
    checks = []
    with (stage / "prepare.log").open("x") as log:
        def run(*args):
            p = subprocess.run(args, cwd=stage, env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            log.write(p.stdout)
            log.flush()
            if p.returncode:
                raise SystemExit(f"{' '.join(args)} failed. See {stage}/prepare.log")
            return p.stdout

        def passed(name, detail):
            checks.append(dict(name=name, status="passed", detail=detail))
            print(f"{name} passed", file=sys.stderr)

        # The protected synthetic replay records a Git revision. Keep it private.
        run("git", "init", "-q")
        run("git", "add", "--", "tools", "tests", "entry")
        run("git", "-c", "user.name=PLE lab", "-c", "user.email=ple@localhost",
            "commit", "-qm", f"Private working tree based on {revision}")
        run("python3", "tools/controls.py")
        passed("Synthetic controls", "No inference or grading")
        suite = run(py, "-m", "unittest", "discover", "-s", "tests", "-v")
        passed("Offline tests", " · ".join(suite.strip().splitlines()[-3:]))
        replay = run(py, "tools/replay_previous.py", "ready")
        passed("Protected replay", replay.strip().splitlines()[-1])
        result = run(py, "-m", "tools.plan_lab", "offline-fixture", "prepare",
                     *(["--context-study"] if context_study else []))
        event = json.loads(result)
        if event["event"] != "prepared" or event["count"] != (4 if context_study else 10):
            raise SystemExit("Unexpected queue configuration")
        passed("Kit validation", f"{event['count']} configurations, {event['controller_bytes']} controller bytes")
    return dict(stage=str(stage), revision=revision, tests=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, default=Path.home() / "PLE")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--context-study", action="store_true")
    args = parser.parse_args()
    print(json.dumps(prepare(args.lab, args.revision, args.context_study)))
