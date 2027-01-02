"""One-shot Windows host guard. Independent of WSL, the agent and the submission."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import queue
import subprocess
import threading
import time


def meter(result):
    buckets = result.get("rateLimitsByLimitId") or {}
    snapshot = buckets.get("codex") if buckets else result.get("rateLimits")
    if not snapshot or snapshot.get("limitId") not in ("codex", None):
        raise ValueError("Codex bucket unavailable")
    window = snapshot.get("primary") or {}
    used = window.get("usedPercent")
    reset = window.get("resetsAt")
    if (window.get("windowDurationMins") != 300 or type(used) not in (float,int)
            or not math.isfinite(used) or used < 0 or type(reset) is not int):
        raise ValueError("five-hour window unavailable")
    return used,reset


class Reader:
    """Only initialize and read account limits. No thread creation or model calls."""
    def __init__(self, cli):
        self.messages = queue.Queue()
        self.proc = subprocess.Popen([str(cli),"app-server","--listen","stdio://"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        threading.Thread(target=self._listen,daemon=True).start()
        try:
            self.send("initialize",{"clientInfo":{"name":"ple_usage_guard","version":"1.0"}},1)
            self.send("initialized",{})
        except Exception:
            self.close()
            raise

    def _listen(self):
        try:
            for line in self.proc.stdout:
                obj = json.loads(line)
                if "id" in obj and "method" not in obj:
                    self.messages.put(obj)
        finally:
            self.messages.put(None)

    def send(self,method,params,request=None):
        msg = dict(method=method,params=params)
        if request is not None:
            msg["id"] = request
        self.proc.stdin.write(json.dumps(msg).encode()+b"\n")
        self.proc.stdin.flush()
        if request is not None:
            reply = self.messages.get(timeout=20)
            if not reply or reply.get("id") != request or "result" not in reply:
                raise RuntimeError("limit read unavailable")
            return reply["result"]

    def poll(self):
        return meter(self.send("account/rateLimits/read",{"excludeResetCreditDetails":True},2))

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=3)
        except (OSError,subprocess.TimeoutExpired):
            self.proc.kill()
            self.proc.wait()


def stop_hosts():
    # Deliberately restricted to the two host resources requested by the user.
    system = Path(os.environ["SystemRoot"])/"System32"
    ps = system/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    wsl = system/"wsl.exe"
    def run(*args):
        return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW,timeout=50)
    run(ps,"-NoProfile","-NonInteractive","-Command",
        "Get-Process -Name basalt -ErrorAction SilentlyContinue | Stop-Process -Force")
    result = run(wsl,"--shutdown")
    time.sleep(2)
    active = run(wsl,"--list","--running","--quiet")
    server = run(ps,"-NoProfile","-NonInteractive","-Command",
                 "if (Get-Process -Name basalt -ErrorAction SilentlyContinue) {exit 1}")
    return (result.returncode==active.returncode==server.returncode==0 and
            not active.stdout.replace(b'\0',b'').strip())


def write_state(path, **fields):
    data = dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),pid=os.getpid(),**fields)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2),encoding="utf-8")
    os.replace(tmp,path)


def watch(cli, folder, until):
    status = folder/"usage.json"
    trip = folder/"shutdown-requested"
    client = None
    reached = False
    last = {}
    try:
        while time.time() < until:
            try:
                if client is None:
                    client = Reader(cli)
                used, reset = client.poll()
                if reset <= time.time():
                    raise ValueError("stale window")
                last = dict(used_percent=used,reset_utc=dt.datetime.fromtimestamp(
                    reset,dt.timezone.utc).isoformat())
                if used >= 100:
                    reached = True
                    trip.touch()
                    break
                write_state(status,state="armed",**last)
                interval = 5 if used>=95 else 20 if used>=80 else 60
                time.sleep(min(interval,max(2,reset-time.time()-3)))
            except (OSError,ValueError,RuntimeError,queue.Empty) as exc:
                if client:
                    client.close()
                    client = None
                write_state(status,state="retrying",reason=type(exc).__name__,**last)
                time.sleep(10)
        if reached:
            write_state(status,state="stopping",**last)
            for _ in range(4):
                try:
                    if stop_hosts():
                        write_state(status,state="shutdown verified",**last)
                        return
                except (OSError,subprocess.TimeoutExpired):
                    pass
                time.sleep(5)
            write_state(status,state="shutdown unconfirmed",**last)
        else:
            write_state(status,state="study ended",**last)
    finally:
        if client:
            client.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cli",type=Path)
    p.add_argument("--arm",type=Path,help="fresh directory for one study")
    args = p.parse_args()
    if not args.arm:
        reader = Reader(args.cli)
        try:
            print(reader.poll())
            print(reader.poll())
        finally:
            reader.close()
    else:
        args.arm.mkdir(parents=True,exist_ok=False)
        watch(args.cli,args.arm,dt.datetime(2027,1,5,23,59,tzinfo=dt.timezone.utc).timestamp())
