"""Exercise the Windows supervisor without a model, WSL or real grades."""
import sys,tempfile,json,io
from unittest.mock import patch
from pathlib import Path
from tools.plan_host import Host,ARMS,TASKS
from tools import plan_host as host
from tools.plan_wire import Halt
from test_plan_transport import MODEL,synthetic

class Worker:
    def __init__(self,events):
        self.stdin=io.BytesIO()
        self.stdout=io.BytesIO(b''.join((json.dumps(e)+'\n').encode() for e in events))
        self.returncode=0
    def poll(self): return 0
    def wait(self,timeout): return 0

def fake_queue(mismatch=False,study=False):
    arms=("Basic","Paged") if study else ARMS
    yield dict(event='prepared',count=len(arms)*len(TASKS))
    for arm in arms:
        for task in TASKS:
            label=arm+'-'+task
            yield dict(event="start",arm=arm,task=task,label=label)
            for part in ("check","trial"):
                yield dict(event="phase",part=part)
                yield dict(event="request",part=part,payload=dict(model=MODEL,stream=True,store=False,input=[dict(role="user",content="synthetic")]))
            yield dict(event="progress",wall_s=3,metrics=dict(checks=2,tools=1,cuts=0,summaries=0))
            result=dict(kit_tokens=dict(input=20,output=9 if mismatch else 10),matched=True,grade_ok=True,wall_s=4,
                        delivery="missing" if arm=="Basic" else "ok",score=0 if arm=="Basic" else 0.25)
            yield dict(event="outcome",metrics=result)
    yield dict(event="done")

for test in ("complete","mismatch","quota","paging"):
    with tempfile.TemporaryDirectory() as folder:
        h=Host(Path(folder),'/unused',[],context_study=test=="paging")
        h.state.update(model=MODEL,billing="Included only · confirmed")
        h.started=h.connected=True
        proc=Worker(fake_queue(test=="mismatch",test=="paging"))
        def api(session,body):
            if test=='quota' and h.part=="trial": raise Halt("Plan usage limit or unavailability")
            return synthetic(body)
        with patch.object(host,"api",side_effect=api),patch.object(host.subprocess,"Popen",return_value=proc):
            h.handle(h.run)
        s=json.loads((h.folder/'public/status.json').read_text())
        assert not h.connected
        first=s['runs'][0]
        if test=='paging':
            assert s["phase"]=="Complete" and len(s["runs"])==4
            assert all(r["arm"]=="Paged" and r["delta_pp"]==25 for r in s["runs"][2:])
            assert proc.stdin.getvalue().count(b"next\n")==4
        elif test=='complete':
            assert s["phase"]=="Complete" and first["score"]==0
            assert s["runs"][2]["delta_pp"]==25 and s["runs"][6]["delta_pp"]==0
            assert sum(x["requests"] for x in s["runs"])==10 and s["setup"]["requests"]==12
            assert proc.stdin.getvalue().count(b"next\n")==10
        elif test=='mismatch':
            assert s["phase"]=="Paused" and first["score"]==0 and first["status"]=="excluded"
            assert b'next\n' not in proc.stdin.getvalue()
        else:
            assert s["phase"]=="Paused" and first["score"] is None and first["status"]=="interrupted"
            assert first["outputs"] is None and first["requests"]==1
        print('passed',test)
