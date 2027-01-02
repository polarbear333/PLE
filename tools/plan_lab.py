"""Private WSL development worker. Use through tools.plan_host, never as a submitter."""
import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

from tools import run,diagnose
from tools.compare_trials import checkpoint
from tools.plan_wire import convert, encode_result, valid_model
from entry import parcel

KIT="40357c967e22240509792623c54ffd4a61e044d3"
DATA="a10b6d1b56534e2b029615b9df903e13d0a20ad7"
TASKS=dict(Wind="wind-diaphragm-shear",Heat="heat-rejection-life-cycle-cost")
CONTROL=dict(Basic=None,Verify="Basic",Controller="Basic",Guard="Controller",Register="Verify")
CONTEXT_CONTROL=dict(Basic=None,Paged="Basic")
ROOT=run.ROOT
LOCK=threading.Lock()
DATA_DIR=Path.home()/".cache/plebench/tasks"/DATA/"tasks"


def task_spec(slug):
    src=DATA_DIR/slug
    info=tomllib.loads((src/"task.toml").read_text())
    ensure(info["metadata"]["grading"]=="checks" and info["agent"]["timeout_sec"]==21600,"task_limits")
    return parcel.requirements((src/"instruction.md").read_text(),info["environment"]["workdir"])


def send(**event):
    with LOCK:
        print(json.dumps(event,allow_nan=False,separators=(",",":")),flush=True)


def ensure(ok, reason):
    if not ok:
        raise ValueError(reason)


def get(*cmd):
    return subprocess.check_output(cmd,text=True,stderr=subprocess.DEVNULL).strip()


def require_lab():
    os.environ["PATH"]=str(Path.home()/".local/bin")+os.pathsep+os.environ.get("PATH","")
    ensure(get("git","-C",str(run.KIT),"rev-parse","HEAD")==KIT,"kit_revision")
    ensure(not get("git","-C",str(run.KIT),"status","--porcelain","--untracked-files=no"),"kit_changed")
    for task in TASKS.values():
        revisions=[p.name for p in (Path.home()/".cache/plebench/tasks").glob("*") if (p/".finished"/task).is_file()]
        ensure(revisions==[DATA],"task_revision")
        task_spec(task)
    for key in list(os.environ):
        if key.startswith(("JUDGE_","MODEL_","OPENAI_","ANTHROPIC_","GOOGLE_API_")):
            os.environ.pop(key)
    for exe in ("docker","uv","git","harbor"):
        ensure(shutil.which(exe),"missing_environment")
    get("docker","info","--format","{{.ServerVersion}}")
    os.environ.update(HF_HUB_OFFLINE="1",UV_OFFLINE="1",PYTHONDONTWRITEBYTECODE="1")
    for role in ("AUTHOR","COMMITTER"):
        os.environ["GIT_"+role+"_NAME"]="Local PLE lab"
        os.environ["GIT_"+role+"_EMAIL"]="ple@localhost"
    for d in ["experiments","runs","work"]:
        (ROOT/d).mkdir(exist_ok=True)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(model,stamp,context_study=False):
    ensure(valid_model(model),"invalid_model")
    ensure(re.fullmatch(r'[a-z0-9-]{1,30}',stamp),"invalid_label")
    queue=[]
    match=None
    for arm in (CONTEXT_CONTROL if context_study else CONTROL):
        for task,slug in TASKS.items():
            label=f"{stamp}-{arm.lower()}-{task.lower()}"
            dst=ROOT/"work"/label
            hashes=run.plan_snapshot(model,arm,dst,context_study=context_study)
            cfg=(dst/"submission.yaml").read_text()
            common=re.sub(r"^  PLE_(POLICY|CONTROLLER|COMPLETION_GUARD|REGISTER|OUTPUT_PAGES): .+\n","",cfg,flags=re.M)
            signature=[common,{k:v for k,v in hashes.items() if k!="submission.yaml"}]
            if match is None:
                match=signature
            ensure(match==signature,"source_drift")
            def git(*args):
                return get("git","-C",str(dst),*args)
            git("init","-q")
            git("config","core.autocrlf","input")
            git("add","--",*hashes)
            git("commit","-qm","Freeze "+label)
            for name,digest in hashes.items():
                blob=subprocess.check_output(["git","-C",str(dst),"show","HEAD:"+name])
                ensure(hashlib.sha256(blob).hexdigest()==digest,"snapshot_changed")
            # Check kit schema on both tasks, without a model or a network service.
            subprocess.run([str(run.KIT/".venv/bin/python"),"-m","kit","validate",str(dst)],
                           cwd=run.KIT,stdout=subprocess.DEVNULL,check=True)
            meta=dict(label=label,model_api="openai-compatible/"+model,tasks=slug,policy=arm,
                      register=arm=="Register",metrics=True,controller=arm in ("Controller","Guard"),
                      context_study=context_study,output_pages=arm=="Paged",
                      sha256=hashes,kit_commit=KIT,tasks_revision=DATA,entry_commit=git("rev-parse","HEAD"),
                      limits=dict(trials=1,attempts=1,timeout="kit-default"),export=False,final=False)
            record=ROOT/"experiments"/(label+".json")
            with record.open("x") as f:
                json.dump(meta,f,indent=2)
            queue.append((arm,task,label,meta))
    return queue


class Link(BaseHTTPRequestHandler):
    """Only an authenticated kit process can reach the owning Windows process."""
    def log_message(self,*args):
        pass

    def do_POST(self):
        s=self.server
        if (not hmac.compare_digest(self.headers.get("Authorization","").encode(),s.auth)
                or not s.active or self.path not in ("/v1/chat/completions","/v1/responses")):
            self.send_error(403)
            return
        try:
            length=int(self.headers.get("Content-Length",0))
            ensure(0<length<=16*1024*1024,"oversize")
            self.connection.settimeout(900)
            body=json.loads(self.rfile.read(length))
            data=convert(self.path,body,s.model)
        except (ValueError,KeyError,TypeError,AttributeError):
            self.send_error(400)
            return
        try:
            with s.turn:
                if s.blocked or not s.active:
                    self.send_error(403)
                    return
                send(event="request",payload=data,part=s.part)
                # Private, one-use pipe to the host. No provider token in WSL.
                raw=sys.stdin.buffer.readline(32*1024*1024)
                reply=json.loads(raw)
                if reply.get("error"):
                    s.blocked=True
                    self.send_error(403,"Plan unavailable")
                    return
            media,raw=encode_result(self.path,body,reply["response"])
            self.send_response(200)
            self.send_header("Content-Type",media)
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except (KeyError,ValueError,OSError,TypeError):
            s.blocked=True


def observations(label):
    paths=list((ROOT/"runs"/label).glob("*/jobs/dev/*/agent/serve.log"))
    if len(paths)!=1:
        return {}
    last={}
    with paths[0].open(errors="replace") as f:
        for line in f:
            if not line.startswith("PLE7_EVENT "):
                continue
            try:
                obj=json.loads(line.partition(" ")[2])
            except ValueError:
                continue
            if isinstance(obj,dict):
                last=obj
    names="tools checks cues repairs rejected repair_s repair_steps first_complete_s rechecked confirmed_defects unresolved guard_tools claim retries repair_tokens decisions cuts summaries"
    names+=" paged recalls omitted_chars recall_chars bypassed"
    out={k:last[k] for k in names.split() if type(last.get(k)) in (int,float)}
    out["tools"]=out.get("tools",0)+out.get("guard_tools",0)
    if last.get("guard_status") in ("unknown","unchecked","stale","ok","incomplete","malformed","missing"):
        out["artifact"]=last["guard_status"]
    if last.get("repair_result") in ("Interrupted","Out of time","Request or check failed","No eligible edit",
          "Over token limit","Too little time","Staging failed","Recheck failed","Would change other files",
          "Publish unconfirmed","Verified and saved"):
        out["repair_result"]=last["repair_result"]
    return out


def readback(trial,slug,spec):
    """After grading only. Reopen just the expected file in an offline task image."""
    if not spec["path"] or not spec["files"]:
        return "unknown"
    folder=trial/"deliverables"
    capture=diagnose.read(folder/"capture.json")
    if capture.get("error") or capture.get("skipped"):
        return "unknown"
    rel=spec["path"].lstrip("/")
    if rel not in capture["files"]:
        return "missing"
    path=folder/"files"/rel
    if (path.resolve()!=path or not path.is_file() or
            path.stat().st_size!=capture["files"][rel]["bytes"] or path.stat().st_size>128*1024*1024):
        return "unknown"
    images=get("docker","image","ls","--format","{{.Repository}} {{.ID}}").splitlines()
    pool=sorted(x.split() for x in images if x.startswith(slug+"__") and "__env-main " in x)
    # Only use an unambiguous task image or the precise trial's image.
    ids={i for name,i in pool if name==trial.name.lower()+"__env-main"} or {i for _,i in pool}
    if len(ids)!=1:
        return "unknown"
    script='import sys\nopen("/tmp/check.zip","wb").write(sys.stdin.buffer.read(134217729))\n'+parcel._READER
    audit={**spec,"root":"/tmp","path":"/tmp/check.zip"}
    with path.open("rb") as f:
        result=subprocess.run(["docker","run","--rm","-i","--network","none","--read-only","--memory","1g",
            "--cpus","1","--pids-limit","64","--tmpfs","/tmp:rw,size=180m","-e","HOME=/tmp",
            "--entrypoint","python3",next(iter(ids)),"-I","-B","-c",script,json.dumps(audit)],
            stdin=f,capture_output=True,timeout=60,check=True)
    report=parcel.parse_result("exit code 0\n"+result.stdout.decode())
    return report["status"] if report["version"]==sha(path) else "unknown"

def load_outcome(label,task):
    cond,meta,kit=checkpoint(ROOT,label)
    ensure(cond["kit"]==KIT and cond["dataset"]==DATA and kit["complete"],"unmatched_revision")
    row=kit["tasks"][0]
    ensure(len(kit["tasks"])==1 and row["id"]==TASKS[task] and row["measured"],"incomplete_measurement")
    folder=ROOT/"runs"/label
    d=diagnose.describe(folder,row,diagnose.fingerprints(ROOT/"work"/label/"harness.py"))
    rec=observations(label)
    eligible=bool(d.get("captured") and d.get("completed") and not d.get("serving_error")
                  and not d.get("capture_error") and rec.get("claim")==1 and d.get("hard_rate") is not None)
    good=bool(d.get("completed") and "captured" in d and not d.get("serving_error")
              and not d.get("capture_error") and d.get("limits_digest") and d.get("task_checksum"))
    good=bool(good and "cuts" in rec and "summaries" in rec and row.get("seconds") is not None)
    rec.update(grade_ok=True,score=row["score"],wall_s=row.get("seconds"),matched=good,
               silent_eligible=int(eligible),silent_failures=int(eligible and d["hard_rate"]<1))
    if "artifact" not in rec:
        rec["artifact"]="Captured" if d.get("captured") else ("Missing" if "captured" in d else "Unknown")
    if row.get("tokens"):
        rec["kit_tokens"]={k:row["tokens"].get(k) for k in ("input","output","cache")}
    issues={}
    if good:
        trial=diagnose.serving_log(folder,row).parent.parent
        try:
            status=readback(trial,row["id"],task_spec(row["id"]))
        except (OSError,ValueError,KeyError,subprocess.SubprocessError):
            status="unknown"
        rec["delivery"]=status
        if status=="ok" and rec.get("first_complete_s") is None:
            rec["observed_at_close"]=True
        cov=d.get("coverage") or {}
        if cov.get("inferred_total"):
            rec.update(constraints_met=cov["inferred_credited"],constraints_checked=cov["inferred_total"])
        metrics=diagnose.read(trial/"verifier/metrics.json")
        for key,value in (metrics.get("scenarios") or {}).items():
            if not all(isinstance(value.get(x),list) for x in ("failed","unregistered")):
                issues={}
                break
            issues[key]={item for k in ("failed","unregistered") for item in value[k] if isinstance(item,str)}
    return rec,(d.get("limits_digest"),d.get("task_checksum"),cond),issues


def launch(server,command,log,label,part,timeout):
    server.part=part
    start=time.monotonic()
    send(event="phase",part=part)
    with log.open("xb") as fd:
        server.active=True
        p=subprocess.Popen(command,cwd=run.KIT,stdout=fd,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
        try:
            while p.poll() is None:
                elapsed=time.monotonic()-start
                if server.blocked or elapsed>timeout:
                    raise RuntimeError("interrupted")
                if part=="trial":
                    send(event="progress",wall_s=round(elapsed,1),metrics=observations(label))
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            ensure(p.returncode==0 and not server.blocked,"kit_stage_failure")
        finally:
            server.active=False
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()


def execute(queue,model):
    ip=ipaddress.IPv4Address(get("ip","-4","-o","addr","show","eth0").split("inet ")[1].split("/")[0])
    ensure(ip.is_private and not ip.is_loopback,"private_network")
    previous={}
    start=time.monotonic()
    with ThreadingHTTPServer((str(ip),0),Link) as srv:
        srv.blocked=srv.active=False
        srv.auth=b""
        srv.turn=threading.Lock()
        srv.model=model
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            for arm,task,label,meta in queue:
                ensure(time.monotonic()-start<30*3600,"session_time_limit")
                dst=ROOT/"work"/label
                ensure(all(sha(dst/k)==v for k,v in meta["sha256"].items()),"source_drift")
                ensure(get("git","-C",str(dst),"rev-parse","HEAD")==meta["entry_commit"],"wrong_revision")
                send(event="start",arm=arm,task=task,label=label)
                key=secrets.token_urlsafe(36)
                srv.auth=("Bearer "+key).encode()
                env=ROOT/"work"/(label+".env")
                with env.open("x") as f:
                    f.write("MODEL_API_KEY="+key+"\n")
                try:
                    common=[str(dst),"--env-file",str(env),"--model-base-url",f"http://{ip}:{srv.server_port}/v1"]
                    check=["uv","run","--frozen","python","-m","kit","check"]+common
                    trial=["uv","run","--frozen","python","eval/run.py"]+common+[
                        "--out",str(ROOT/"runs"/label),"--trials","1","--attempts","1",
                        "--tasks",TASKS[task],"--no-export"]
                    logs=ROOT/"experiments"
                    launch(srv,check,logs/(label+".check.log"),label,"check",1800)
                    launch(srv,trial,logs/(label+".trial.log"),label,"trial",24600)
                finally:
                    env.unlink(missing_ok=True)
                    srv.auth=b""
                row,conditions,issues=load_outcome(label,task)
                ref=(CONTEXT_CONTROL if meta.get("context_study") else CONTROL)[arm]
                if ref:
                    ref_id,original,prev=previous[ref,task]
                    row["control_id"]=ref_id
                    row["matched"] &= (conditions==original)
                    if prev and set(issues)==set(prev):
                        row["changes_fixed"]=sum(len(prev[k]-issues[k]) for k in prev)
                        row["changes_new"]=sum(len(issues[k]-prev[k]) for k in prev)
                previous[arm,task]=(label,conditions,issues)
                send(event="outcome",metrics=row)
                ensure(row["matched"],"unmatched_or_unhealthy")
                ensure(sys.stdin.buffer.readline(128).strip()==b"next","host_paused")
        finally:
            srv.shutdown()


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("model")
    p.add_argument("stamp")
    p.add_argument("--run",action="store_true")
    p.add_argument("--context-study",action="store_true")
    args=p.parse_args()
    require_lab()
    queue=freeze(args.model,args.stamp,args.context_study)
    send(event="prepared",count=len(queue),controller_bytes=sum((run.SOURCE/k).stat().st_size for k in ("general.py","controller.policy")))
    if args.run:
        execute(queue,args.model)
        send(event="done")


if __name__=="__main__":
    main()
