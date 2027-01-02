"""Serial, local-only follow-up to a measured base/verify pair. Default is a forecast.

The caller owns the private Qwen4 server and bridge. This script only launches
registered controls and an unchanged reference export. It never promotes policies.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess

from tools.compare_trials import compare, DEADLINE
from tools.stage1_report import report, plot


def schedule(results, hours_left, *, pairs_left=2, judge_hours=8.5, fixed_hours=12):
    # 17 tasks need grading beyond the checks. Replace the initial 30 min
    # allowance per task when rubric and mixed timing are available.
    times=[]
    for result in results:
        for pair in result["pairs"]:
            if any(r["times_reported"]!=r["measured"] or not r["agent_seconds"]
                   or r["harness_errors"] for r in pair):
                raise ValueError("requires complete timings without harness errors")
            times.append(sum(r["agent_seconds"] for r in pair)/3600)
    if not times or min(times)<=0 or pairs_left<0 or judge_hours<0 or fixed_hours<0:
        raise ValueError("invalid forecast")
    pair=max(times)
    per_task=pair/4
    reserve=max(29.,29*per_task+judge_hours+fixed_hours)
    # Never partially open a planned two-repeat block on a known deficit.
    use_register=bool(pairs_left and hours_left>reserve+pairs_left*pair)
    return dict(hours_left=hours_left,mean_hours_floor=per_task,export_reserve=reserve,
                register_pairs_remaining=pairs_left,judge_estimate=judge_hours,
                next_step="register" if use_register else
                "export" if hours_left>reserve else "preserve_partial")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--pair",nargs=2,required=True)
    p.add_argument("--env-file",type=Path)
    p.add_argument("--model-base-url")
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    root=a.root.resolve()
    out=a.out.resolve()
    out.mkdir(exist_ok=True,parents=True)
    candidate=root/"candidate"
    kit=root/"ple"
    if a.execute:
        from ipaddress import IPv4Address
        from urllib.parse import urlsplit
        if not (a.env_file and a.env_file.is_file() and a.model_base_url):
            p.error("need private Qwen4 endpoint")
        host=IPv4Address(urlsplit(a.model_base_url).hostname)
        if (not host.is_private or host.is_unspecified or a.model_base_url!=f"http://{host}:18080/v1"):
            p.error("need private relay")
    if any(k.startswith("JUDGE_") for k in os.environ):
        p.error("remove external judge settings")
    def save(key,result):
        with (out/(key+".json")).open("x") as f:
            json.dump(result,f,indent=2)
    def left():
        return (DEADLINE-datetime.now(timezone.utc)).total_seconds()/3600
    base=compare(root,[a.pair])
    if (base["conditions"]["model"]!="openai-compatible/qwen4" or
        base["conditions"]["kit"]!="40357c967e22240509792623c54ffd4a61e044d3" or
        set(base["tasks"])!={"wind-diaphragm-shear","heat-rejection-life-cycle-cost"}
        or [r["policy"] for r in base["pairs"][0]]!=["base","verify"]):
        raise ValueError("expected registered local pair")
    report_text,points=report(root,a.pair)
    (out/"pilot.md").write_text(report_text)
    if points:
        plot(points,out/"score-time.png")
    save("baseline",base)
    plans=[base]
    pairs=[]
    def forecast():
        result=schedule(plans,left(),pairs_left=2-len(pairs))
        save("forecast-"+str(len(pairs)),result)
        print(result,flush=True)
        return result
    plan=forecast()
    if not a.execute or plan["next_step"]=="preserve_partial":
        return
    if subprocess.check_output(["git","-C",str(kit),"rev-parse","HEAD"],text=True).strip()!=base["conditions"]["kit"]:
        raise ValueError("kit changed")
    if not (candidate/"ple").samefile(kit):
        raise ValueError("different kit")
    # Never send local artifacts to any other endpoint. The frozen runner also
    # requires a private IPv4 endpoint on every check and run.
    endpoint=["--model-base-url",a.model_base_url,"--env-file",str(a.env_file)]
    def execute(cwd,command,log,margin):
        timeout=3600*(left()-margin)
        if timeout<=0:
            raise TimeoutError("deadline reserve")
        with (out/(log+".log")).open("xb") as f:
            proc=subprocess.Popen(command,cwd=cwd,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                code=proc.wait(timeout=timeout)
            except BaseException:
                os.killpg(proc.pid,signal.SIGINT)
                proc.wait(timeout=180)
                raise
            if code:
                raise RuntimeError("inspect private run log "+log)
    def trial(where,label,flags,margin):
        command=["python3","tools/run.py",label,"--model","qwen4",*flags,*endpoint]
        execute(where,command,label+"-preview",margin)
        execute(where,[*command,"--execute"],label,margin)
    for idx in (1,2):
        if plan["next_step"]!="register":
            break
        if subprocess.check_output(["git","-C",str(candidate),"rev-parse","HEAD"],text=True).strip()!="d3393835ceb477c3513d5a16db76b4f1e3985421":
            raise ValueError("candidate changed")
        subprocess.run(["git","-C",str(candidate),"diff","--exit-code","HEAD","--","entry","tools/run.py"],
                       stdout=subprocess.DEVNULL,check=True)
        pair=[f"i04-q4-control-r{idx}",f"i04-q4-register-r{idx}"]
        for arm in ([0,1] if idx==1 else [1,0]):
            trial(candidate,pair[arm],["--policy","verify","--metrics"]+
                  (["--register"] if arm else []),12)
        pairs.append(pair)
        results=compare(candidate,pairs)
        if any(results["conditions"][key]!=base["conditions"][key]
               for key in ("model","judge","kit","dataset","repo")):
            raise ValueError("changed conditions")
        save("registered-"+str(idx),results)
        plans.append(results)
        plan=forecast()
    if plan["next_step"]!="export":
        return
    # No Iteration 5 policy cleared the protection screen. Keep the original
    # development reference. Record full provenance and never mix earlier files.
    recorded=json.loads((root/"experiments"/(a.pair[0]+".json")).read_text())
    if any(sha(root/"entry"/f)!=value for f,value in recorded["sha256"].items() if f!="submission.yaml"):
        raise ValueError("reference changed")
    label="i05-q4-reference-export-r1"
    trial(root,label,["--policy","base","--tasks","all","--export"],12)
    path=root/"work"/label
    results=json.loads((root/"runs"/label/"results.json").read_text())
    save("coverage",dict(requested=29,measured=sum(t["measured"] for t in results["tasks"]),
                         judge=results["judge_model"],complete=results["complete"]))
    if not results.get("complete") or len(results["tasks"])!=29 or not all(t.get("measured") for t in results["tasks"]):
        raise ValueError("incomplete export")
    execute(kit,["uv","run","python","-m","kit","artifacts",str(path)],"artifacts",2)
    execute(kit,["uv","run","python","-m","kit","check",str(path),*endpoint],"kit-check",2)


if __name__=="__main__":
    main()
