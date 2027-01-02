"""Windows supervisor for private Basalt experiments. Defaults to command preview."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--context-study", action="store_true")
    p.add_argument("--stage", help="Private WSL stage printed by Start-PLE-Lab.ps1 -PrepareOnly")
    p.add_argument("--run", type=Path, help="Fresh private Windows directory")
    p.add_argument("--basalt", type=Path)
    p.add_argument("--reference", type=Path, help="Pinned identity.json from the reference profile")
    opt = p.add_mutually_exclusive_group()
    opt.add_argument("--prepare", action="store_true", help="Check local snapshots without model calls")
    opt.add_argument("--execute", action="store_true", help="Start Basalt, qualify, then run the local block")
    args = p.parse_args()
    arms = ["Base", "Paged"] if args.context_study else ["Base", "Verify", "Controller", "Register"]
    queue = [(a,t) for a in arms for t in ("Wind", "Heat")]
    print("Basalt ·",len(queue),"trials after evidence and extended speed qualification")
    for arm,task in queue:
        print(task, arm)
    if not (args.prepare or args.execute):
        print("Preview only. No inference, credentials or server access.")
        return
    if os.name!="nt" or not __debug__:
        p.error("Use standard Windows Python without optimization")
    if not re.fullmatch(r"/var/tmp/ple-plan-lab-[A-Za-z0-9_-]+",args.stage or ""):
        p.error("Supply a private --stage")
    if not args.run or args.run.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        p.error("Choose a fresh --run outside the repository")
    run = args.run.resolve()
    os.environ.update(PLE_BASALT_RUN=str(run), PLE_BASALT_STAGE=args.stage)
    if args.execute:
        if not args.basalt or not args.reference or not args.reference.is_file():
            p.error("Execution needs --basalt and an independently pinned --reference")
        os.environ.update(PLE_BASALT_HOME=str(args.basalt.resolve()),
                          PLE_BASALT_REFERENCE=str(args.reference.resolve()))
    import pilots, load, steady, study, panel
    run.mkdir(exist_ok=False, parents=True)
    pilots.planned=queue
    prefix=f"check-{time.time_ns()}"
    for arm,task in queue:
        label = f"{prefix}-{arm.lower()}-{task.lower()}"
        row = dict(arm=arm, task=task, label=label, study=args.context_study)
        if arm!="Base":
            control="verify" if arm=="Register" else "base"
            row["ref"]=f"{prefix}-{control}-{task.lower()}"
        dest=run/label
        dest.mkdir()
        subprocess.run(pilots.cli(row, dest, preview=True), check=True,timeout=180)
        if panel.read(dest/"trial.json",{}).get("status")!="Prepared":
            raise RuntimeError("Local snapshot preparation failed")
    if args.prepare:
        print("Matched local snapshots prepared. No engine started.")
        return
    if (run/"STOP").exists() or load.i7.sensors()[-1]!=1:
        raise RuntimeError("Stop requested or no AC power")
    child = load.start(1)
    try:
        study.main()
    finally:
        if child.poll() is None:
            for _ in range(60):
                if child.poll() is not None:
                    break
                if (run/"load1").is_dir():
                    (run/"load1/stop").touch()
                    break
                time.sleep(1)
            child.wait(timeout=90)
    steady.main()
    if not (run/"STOP").exists():
        pilots.main()


if __name__=="__main__":
    main()
