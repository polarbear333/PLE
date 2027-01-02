"""Windows host for the approved PLE development queue. All requests originate here."""
import argparse
import datetime as dt
import html
import hashlib
import http.client
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from tools.plan_login import PlanSession, PlanLoginError, USAGE_URL
from tools.plan_wire import Halt, ReplyFormat, read_reply, valid_model, convert
from tools import plan_monitor

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP/"entry"))
from plan_response import accounting, InvalidTurn

ARMS=("Basic","Verify","Controller","Guard","Register")
TASKS=("Wind","Heat")


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def api(session,body):
    # No redirects, alternate endpoints or other provider credentials.
    conn=http.client.HTTPSConnection("api.openai.com",timeout=300)
    try:
        headers={**session.headers(),"Content-Type":"application/json","Accept":"*/*","Accept-Encoding":"identity"}
        conn.request("POST","/v1/responses",json.dumps(body).encode(),headers)
        res=conn.getresponse()
        if res.status!=200:
            reasons={401:"Sign-in expired",403:"Plan access denied",429:"Usage or rate limit reached"}
            raise Halt(reasons.get(res.status,"Responses request stopped (HTTP %d)"%res.status))
        meta={}
        try:
            return read_reply(res,meta)
        finally:
            session.transport="HTTP 200 · "+ " · ".join(meta.get(k,"unknown") for k in ("media","encoding","framing"))
    finally:
        conn.close()


def qualify(call,model):
    """One synthetic task with a single tool turn. The reply never executes code."""
    toy=dict(type="function",name="read_sample",description="Read the synthetic measurement.",
             parameters=dict(type="object",properties={},additionalProperties=False),strict=False)
    group=dict(type="namespace",name="ple",description="Local measurement tools.",tools=[toy])
    items=[dict(role="user",content="Use read_sample once. Return only the number in its tool result.")]
    body=dict(model=model,input=items,stream=True,store=False,include=["reasoning.encrypted_content"])
    first=call({**body,"tools":[group],"tool_choice":"required"})
    calls=[i for i in first["output"] if i.get("type")=="function_call"]
    if (len(calls)!=1 or calls[0].get("name")!="read_sample" or not calls[0].get("call_id")
        or json.loads(calls[0].get("arguments","null"))!={}):
        raise ReplyFormat("Synthetic function dispatch did not match")
    value=str(1000+secrets.randbelow(8900))
    follow=items+first["output"]+[dict(type="function_call_output",call_id=calls[0]["call_id"],output=value)]
    final=call({**body,"input":follow,"tools":[group],"tool_choice":"none"})
    if not any(p.get("text","").strip()==value for i in final["output"]
               if i.get("type")=="message" for p in i["content"]):
        raise ReplyFormat("Synthetic tool result did not round trip")


class Host:
    def __init__(self,folder,staged,tests,context_study=False,identity=None):
        self.folder=Path(folder)
        self.staged=staged
        self.session=PlanSession(identity or self.folder/"identity")
        self.context_study=context_study
        self.prefix=None
        self.lock=threading.RLock()
        self.key=secrets.token_urlsafe(32)
        self.stop=threading.Event()
        self.busy=False
        self.connected=False
        self.started=False
        self.actual=None
        self.last_transport=None
        self.setup={}
        self.qualification_attempt=0
        self.part=None
        self.current=None
        self.picker=None
        self.disk_retry=None
        self.disk_stale=False
        self.models={}
        self.state=dict(phase="Awaiting sign-in",model=None,access="Not connected",
            billing="Inference locked",events=[],tests=tests,runs=[
                dict(task=t,arm=a,id=a.lower()+"-"+t.lower(),status="conditional" if a=="Register" else "queued")
                for a in (("Basic","Paged") if context_study else ARMS) for t in TASKS])
        self.update("Offline preparation complete. Connect ChatGPT and confirm included usage before live qualification.")

    def update(self,message=None,**fields):
        with self.lock:
            self.state.update(fields,updated=now())
            if message:
                self.state["message"]=message
                self.state["events"].append(dict(at=now(),message=message))
            self.snapshot=plan_monitor.render(self.state)
            if self.disk_retry is None:
                self.save_public()

    def save_public(self):
        # The offline export is secondary. A Windows reader, search indexer or
        # scanner may hold a handle without FILE_SHARE_DELETE. Retry only the
        # export, never the operation that produced it.
        with self.lock:
            self.disk_retry=None
            try:
                plan_monitor.persist(self.folder/"public",self.snapshot)
            except OSError as exc:
                if not self.disk_stale:
                    self.disk_stale=True
                    code=getattr(exc,"winerror",None) or exc.errno
                    self.state["events"].append(dict(at=now(),message=
                        f"Offline copy pending ({type(exc).__name__}, code {code}). Live data available."))
                    self.snapshot=plan_monitor.render(self.state)
                self.disk_retry=threading.Timer(2,self.save_public)
                self.disk_retry.daemon=True
                self.disk_retry.start()
            else:
                self.disk_stale=False

    def connect(self):
        self.update("Complete Sign in with ChatGPT in your browser. No inference yet.",phase="Connecting")
        def launch(url):
            self.picker=url
            try:
                opened=webbrowser.open(url)
            except (webbrowser.Error,OSError):
                opened=False
            if not opened:
                self.update("Use the account chooser link on Plan access to open the sign-in page.")
            return True
        def stage(name):
            if name=="picker":
                self.update("The account chooser opened. Select Continue with ChatGPT in that window.",phase="Choose account")
            if name=="provider":
                self.picker=None
                self.update("Waiting for ChatGPT authorization in the browser. No inference yet.",phase="Awaiting authorization")
        try:
            self.session.login(open_url=launch,cancel=self.stop,on_stage=stage)
        finally:
            self.picker=None
        if self.stop.is_set():
            raise Halt("Sign-in cancelled")
        catalog=self.session.models()
        self.models={m:self.session.model_labels[m] for m in catalog if valid_model(m)}
        if not self.models:
            raise Halt("No eligible models returned")
        self.connected=True
        self.update("Confirm the PLE Lab credit settings before any inference.",access="Signed in",phase="Check usage settings")

    def submit(self,form):
        with self.lock:
            action=form.get("action")
            if action=="stop":
                self.stop.set()
                self.update("Stop requested. No new model requests will be sent.",phase="Stopping")
                if not self.busy:
                    self.disconnect()
                return
            if self.busy or self.started:
                raise ValueError()
            if action=="connect" and not self.connected:
                fn=self.connect
            elif (action=="start" and self.connected and form.get("included")=="yes"
                  and form.get("model") in self.models and form.get("background")=="yes"):
                self.started=True
                self.state.update(model=form["model"],billing="Included only · confirmed")
                fn=self.run
            else:
                raise ValueError()
            self.stop.clear()
            self.busy=True
            threading.Thread(target=self.handle,args=(fn,),daemon=True).start()

    def disconnect(self):
        self.connected=False
        if not self.session.close():
            self.update("Credentials cleared locally. Remote revocation could not be confirmed. Check ChatGPT settings.",access="Disconnected")
        else:
            self.update(access="Disconnected")

    def handle(self,fn):
        try:
            fn()
            if self.stop.is_set():
                raise Halt("Stopped by user")
        except Exception as exc:
            note=str(exc).rstrip(".") if isinstance(exc,(PlanLoginError,Halt)) else "Local check failed ("+type(exc).__name__+")"
            if isinstance(exc,OSError):
                code=getattr(exc,"winerror",None) or exc.errno
                note=f"{self.state['phase']} failed ({type(exc).__name__}, code {code})"
            if self.current and self.current["status"]=="running":
                self.current.update(status="interrupted",matched=False,failure=note)
            if (self.started and self.connected and self.current is None and not self.stop.is_set()
                    and self.state.get("phase")=="Qualification"
                    and isinstance(exc,(ReplyFormat,InvalidTurn,json.JSONDecodeError))):
                self.started=False
                if isinstance(exc,InvalidTurn):
                    note="Missing or inconsistent final usage"
                if isinstance(exc,json.JSONDecodeError):
                    note="Invalid synthetic tool arguments"
                info=self.last_transport or "no transport metadata"
                self.update(f"{note} ({info}). Still signed in. Paused without retry. See Plan access.",
                            phase="Paused",access="Signed in",billing="Inference locked")
                return
            if self.started and self.current is None and not self.stop.is_set() and isinstance(exc,OSError) and not self.setup.get("requests"):
                self.started=False
                self.update(note+". Paused before inference. Retry from Plan access.",phase="Paused",billing="Inference locked")
                return
            self.update(note+". Queue paused. No paid fallback.",phase="Paused",access="Unavailable")
            self.disconnect()
            if self.current is None:
                self.started=False
        finally:
            if self.started and self.connected:
                self.disconnect()
            self.busy=False

    def invoke(self,body):
        model=self.state.get("model")
        if (not self.started or self.stop.is_set() or not self.connected or not valid_model(model)
                or self.state["billing"]!="Included only · confirmed"):
            raise Halt("No active plan authorization")
        body=convert("/v1/responses",body,model)
        begin=time.monotonic()
        row=self.current if self.part=="trial" else self.setup
        if self.part=="trial":
            self.observe_prefix(body,row)
        row["requests"]=row.get("requests",0)+1
        self.session.transport=None
        try:
            response=api(self.session,body)
            returned=response.get("model")
            if not valid_model(returned) or self.actual not in (None,returned):
                raise Halt("Provider model identity changed or was missing")
            self.actual=returned
            counts=accounting(response.get("usage"))
            row["peak_input"]=max(row.get("peak_input",0),counts.prompt_tokens)
            for key,value in (("inputs",counts.prompt_tokens),("outputs",counts.completion_tokens),
                              ("cached",counts.prompt_tokens_details.cached_tokens)):
                row[key]=row.get(key,0)+value
            if self.stop.is_set():
                raise Halt("Stopped by user")
            return response
        except Exception:
            row.update(inputs=None,outputs=None,cached=None)
            raise
        finally:
            row["client_s"]=round(row.get("client_s",0)+time.monotonic()-begin,3)
            info=self.session.transport
            if info and info!=self.last_transport:
                self.last_transport=info
                self.state["events"].append(dict(at=now(),message="Model transport · "+info))
            self.update()

    def observe_prefix(self,body,row):
        """Compare client-side prefixes without keeping their text or exporting hashes."""
        items=body["input"]
        def digest(value):
            return hashlib.sha256(json.dumps(value,separators=(",",":")).encode()).digest()
        header=digest([{k:v for k,v in body.items() if k!="input"},items[0]])
        if self.prefix:
            prev,length,history=self.prefix
            row["prefix_checks"]=row.get("prefix_checks",0)+1
            row["header_changes"]=row.get("header_changes",0)+int(header!=prev)
            exact=header==prev and len(items)>=length and digest(items[:length])==history
            row["prefix_matches"]=row.get("prefix_matches",0)+int(exact)
        self.prefix=(header,len(items),digest(items))

    def run(self):
        if self.qualification_attempt:
            self.state["events"].append(dict(at=now(),message=
                f"Prior qualification · {self.setup.get('requests',0)} requests · {self.setup.get('client_s',0)} s · "
                f"output tokens {self.setup.get('outputs') if self.setup.get('outputs') is not None else 'unknown'}"))
        self.qualification_attempt+=1
        self.actual=None
        self.last_transport=None
        self.setup={}
        self.state["setup"]=self.setup
        self.update("Checking the selected model with a two-turn synthetic task.",phase="Qualification",model_identity=None)
        qualify(self.invoke,self.state["model"])
        self.state["model_identity"]=self.actual
        self.state["tests"].append(dict(name="Subscription tool round trip",status="passed",
            detail="Two complete responses with matching tool output and usage."))
        self.update("Tool round trip passed. Freezing all trial configurations.",phase="Preparing trials")
        stamp="sub-"+dt.datetime.now(dt.timezone.utc).strftime("%y%m%d-%H%M%S")
        cmd=["wsl.exe","--cd",self.staged,"--exec","./.venv/bin/python","-B","-m",
             "tools.plan_lab",self.state["model"],stamp,"--run"]
        if self.context_study:
            cmd.append("--context-study")
        with (self.folder/(stamp+".log")).open("xb") as diag:
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=diag,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                for line in proc.stdout:
                    event=json.loads(line)
                    if self.stop.is_set():
                        raise Halt("Stopped by user")
                    kind=event["event"]
                    if kind=="request":
                        self.part=event["part"]
                        response=self.invoke(event["payload"])
                        try:
                            proc.stdin.write(json.dumps(dict(response=response)).encode()+b"\n")
                            proc.stdin.flush()
                        except OSError as exc:
                            raise Halt(f"Worker pipe failed after a response (code {exc.errno}). Check the private kit record") from None
                    elif kind=="prepared":
                        if event["count"]!=len(self.state["runs"]):
                            raise Halt("Worker configuration count mismatch")
                        self.update(f"Kit validated {event['count']} configurations.",phase="Ready")
                    elif kind=="start":
                        self.prefix=None
                        self.current=next(r for r in self.state["runs"] if r["arm"]==event["arm"] and r["task"]==event["task"])
                        self.current.update(id=event["label"],status="running",model=self.actual)
                        self.update(event["task"]+" · "+event["arm"],phase="Preparing")
                    elif kind=="phase":
                        self.part=event["part"]
                        self.update(phase="Kit check" if self.part=="check" else "Running task")
                    elif kind=="progress":
                        self.current.update(event["metrics"],wall_s=event["wall_s"])
                        self.update()
                    elif kind=="outcome":
                        result=event["metrics"]
                        recorded=result.pop("kit_tokens",None)
                        if not recorded or any(recorded.get(k)!=self.current.get(v) for k,v in
                                                (("input","inputs"),("output","outputs"))):
                            result.update(matched=False,failure="Unreconciled usage")
                        self.current.update(result,status="complete" if result["matched"] else "excluded")
                        self.update("Kit result recorded. Checking match eligibility.",phase="Review")
                        if not result["matched"]:
                            raise Halt("Comparison excluded. Review the record")
                        proc.stdin.write(b"next\n")
                        proc.stdin.flush()
                    elif kind=="done":
                        if proc.wait(timeout=30)!=0:
                            raise Halt("Trial worker did not exit normally")
                        self.update("Screen completed. No automatic promotion or submission.",phase="Complete")
                        return
                raise Halt("Worker stopped. Check the private stage record before a new attempt")
            finally:
                if proc.poll() is None:
                    try:
                        proc.stdin.write(b'{"error":"stop"}\n')
                        proc.stdin.flush()
                    except OSError:
                        pass
                    try: proc.stdin.close()
                    except OSError: pass
                    try: proc.wait(timeout=35)
                    except subprocess.TimeoutExpired: proc.terminate()

def access_page(host):
    # No secrets, source data, callback URLs or user credentials in the page.
    e=html.escape
    phase=e(host.state["phase"])
    notice=e(host.state["message"])
    forms=""
    plan=("Four development trials compare Basic and paged output on Wind and Heat."
          if host.context_study else "Eight development trials run first. Two workbook trials depend on clean controls.")
    token='<input type="hidden" name="form" value="'+host.key+'">'
    if not host.busy and not host.started and not host.connected:
        forms=f"""<h2>Connect the PLE Lab app</h2>
<p>Sign in with ChatGPT in your default browser. Choose the account with the subscription you want to use. Return here after authorization. Signing in does not start a model request.</p>
<form method="post" action="/control">{token}<button name="action" value="connect">Sign in with ChatGPT</button></form>"""
    elif not host.busy and not host.started and host.connected:
        choices="".join(f'<option value="{e(v)}">{e(name)} ({e(v)})</option>' for v,name in host.models.items())
        forms=f"""<h2>Confirm included usage</h2>
<p>In <a href="{USAGE_URL}" target="_blank" rel="noreferrer">ChatGPT usage settings</a>, find PLE Lab. Set its weekly share below 100% to block credits, or confirm that app credit use is disabled. A share is a ceiling on the same allowance you use elsewhere. If you cannot verify protection, do not start.</p>
<form method="post" action="/control">{token}
<label>One model for every trial<select required name="model">{choices}</select></label>
<label><input type="checkbox" name="included" value="yes" required> I verified that PLE Lab can use only my included allowance.</label>
<label><input type="checkbox" name="background" value="yes" required> Allow this local PLE app to run the qualification and queue in the background. Public task instructions, engineering inputs and tool results go to OpenAI.</label>
<button name="action" value="start">Start qualification and trials</button></form>"""
    elif host.busy and not host.started:
        forms="<h2>Waiting for your browser</h2><p>Complete sign-in in your usual browser. This page refreshes automatically.</p>"
        picker=host.picker
        if picker:
            forms+=f'<p><a href="{e(picker)}" target="_blank" rel="noreferrer noopener">Open the local account chooser</a></p><p>If no window opened, copy this link into your usual browser. Keep this one-time link private.</p>'
        forms+='<p>To try again, use Stop and disconnect, then choose Sign in with ChatGPT.</p>'
    if host.connected or host.busy:
        forms+=f'<form method="post" action="/control">{token}<button class="secondary" name="action" value="stop">Stop and disconnect</button></form>'
    refresh='<meta http-equiv="refresh" content="5">' if host.busy else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">{refresh}
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PLE Lab · Subscription access</title>
<style>
*{{box-sizing:border-box}}body{{font:16px/1.55 system-ui;background:#edf3f1;color:#15353c;margin:0}}
main{{max-width:720px;margin:auto;padding:32px 20px}}article{{background:white;border:1px solid #ccdcd9;border-radius:16px;padding:clamp(18px,4vw,34px)}}
h1{{line-height:1.1;font-size:34px;letter-spacing:-.04em}}h2{{font-size:20px;letter-spacing:-.02em}}a{{color:#006859}}small{{color:#4c6264}}
label{{display:block;margin:18px 0}}select,button{{font:inherit;border-radius:8px;padding:11px 15px}}select{{width:100%;border:1px solid #a8bfb9}}
button{{cursor:pointer;border:0;background:#006859;color:white;font-weight:600}}input{{accent-color:#006859}}.secondary{{background:#fff1ec;color:#9b431d}}
aside{{background:#e3f2ec;padding:16px;border-radius:10px;margin-bottom:24px}}p{{margin:10px 0 17px}}
</style><main><a href="/">← Wind &amp; Heat monitor</a><h1>PLE Lab · Plan access</h1><article><aside><b>{phase}</b><br>{notice}</aside>{forms}
<hr><p><b>What will run</b></p>
<p>One synthetic tool check runs first. {plan} The six-hour maximum applies to each task. The queue pauses on quota errors. There is no paid or local fallback.</p>
<small>Authorization stays in memory in this Windows process. Disconnect before closing the app. Local history contains anonymous run summaries and the registration details needed to reconnect.</small></article></main></html>""".encode()


class Handler(BaseHTTPRequestHandler):
    timeout=6
    def log_message(self,*args):
        pass

    def respond(self,body=b"",code=200,media="text/html; charset=utf-8",location=None):
        self.send_response(code)
        if location: self.send_header("Location",location)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Type",media)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.send_header("Referrer-Policy","same-origin")
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        return self.headers.get_all("Host")==[self.server.authority]

    def do_GET(self):
        if not self.valid():
            return self.respond(code=403)
        host=self.server.app
        if self.path=="/access":
            return self.respond(access_page(host))
        if self.path=="/control":
            return self.respond(code=303,location="/access")
        if self.path=="/status.json":
            return self.respond(host.snapshot[0],media="application/json")
        if self.path in ("/","/index.html"):
            doc=host.snapshot[1]
            banner=b'<div style="padding:9px 14px;background:#15353c;text-align:center;color:white;font:14px system-ui">PLE Lab &nbsp; &middot; &nbsp; <a href="/access" style="color:#a8f6d5;font-weight:650">Connect ChatGPT or manage trials &rarr;</a></div>'
            return self.respond(doc.replace(b"<body>",b"<body>"+banner))
        return self.respond(code=404)

    def do_POST(self):
        if (not self.valid() or self.path!="/control" or
            self.headers.get("Origin")!="http://"+self.server.authority):
            return self.respond(b'<h1>PLE Lab</h1><p>This form must be submitted from the local access page.</p><a href="/access">Reload access</a>',403)
        host=self.server.app
        try:
            size=int(self.headers.get("Content-Length",0))
            if not 0<size<=2048:
                raise ValueError()
            fields={k:v[0] for k,v in parse_qs(self.rfile.read(size).decode(),max_num_fields=5).items()
                    if len(v)==1}
            if not secrets.compare_digest(fields.pop("form",""),host.key):
                return self.respond(code=303,location="/access")
            host.submit(fields)
            self.respond(code=303,location="/" if fields["action"]=="start" else "/access")
        except (KeyError,ValueError,TypeError):
            self.respond(b"Invalid or stale form. Reload the access page.",409)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--staged",required=True)
    parser.add_argument("--report",required=True,type=Path)
    parser.add_argument("--port",default=8769,type=int)
    parser.add_argument("--connect",action="store_true",help="Open the interactive account chooser on startup")
    parser.add_argument("--context-study",action="store_true")
    parser.add_argument("--identity",type=Path)
    args=parser.parse_args()
    folder=Path(os.environ["LOCALAPPDATA"])/"PLE-I7"/Path(args.staged).name
    tests=json.loads(args.report.read_text(encoding="utf8"))
    if not tests or any(x["status"]!="passed" for x in tests):
        raise RuntimeError("Review offline checks first")
    with ThreadingHTTPServer(("127.0.0.1",args.port),Handler) as server:
        server.authority=f"127.0.0.1:{server.server_port}"
        server.app=Host(folder,args.staged,tests,args.context_study,args.identity)
        try:
            if args.connect:
                server.app.submit(dict(action="connect"))
            server.serve_forever()
        finally:
            server.app.stop.set()
            if server.app.connected:
                server.app.disconnect()


if __name__=="__main__":
    main()
