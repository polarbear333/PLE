"""Publish a local, read-only 7B / 7C monitor from redacted summaries.

Only pass public, short descriptions to the display fields. Never pass raw
provider responses or prompts. The producer attests to matched conditions via
matched=True on both records, a shared match_id or a candidate control_id.
A record with matched=False is never comparable. Times use seconds, scores
use fractions, counts include failed attempts, and None signifies unknown.
"""
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time

_TASKS = ("Wind", "Heat")
_CONTROL = {"Basic": None, "Verify": "Basic", "Controller": "Basic", "Paged":"Basic",
            "Guard": "Controller", "Register": "Verify"}
_STATUS = {"queued", "running", "blocked", "conditional", "complete",
           "interrupted", "excluded", "paused", "failed", "cancelled", "skipped"}
_COUNTS = """inputs outputs cached requests tools checks repairs rejected peak_input decisions cues cuts summaries
             prefix_checks prefix_matches header_changes paged recalls omitted_chars recall_chars bypassed
             repair_steps repair_tokens constraints_met constraints_checked retries rechecked
             confirmed_defects false_alarms lost_files unresolved changes_fixed
             changes_new silent_eligible silent_failures""".split()
_SECONDS = "client_s model_s wall_s first_complete_s first_verified_s repair_s".split()
_HIDE = re.compile(
    r"(?i)(?:\bbearer\s+\S+|(?:sk-|sk_)[\w-]{12,}|eyJ[\w-]+\.[\w-]+\.[\w-]+"
    r"|(?:access_token|refresh_token|id_token|api[ _-]?key|authorization|"
    r"client_secret|password|code_verifier|[?&]code)\s*[\"']?\s*[:=])"
)


def _text(value, limit=180):
    if not isinstance(value, str):
        return ""
    # Defence in depth. This filter cannot make raw model logs safe to publish.
    if _HIDE.search(value):
        return "[redacted]"
    clean = " ".join(value.split())
    return clean if len(clean) <= limit else clean[:limit-1] + "…"


def _number(value, count=False):
    if type(value) not in (int, float) or not 0 <= value < 2**53 or not math.isfinite(value):
        return None
    if count:
        return int(value) if int(value) == value else None
    return value


def _flag(value):
    return value if type(value) is bool else None


def _rows(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, (list, tuple)) else []


def _run(r):
    out = {k: _number(r.get(k), True) for k in _COUNTS}
    out.update({k: _number(r.get(k)) for k in _SECONDS})
    for k in ("matched", "grade_ok"):
        out[k] = _flag(r.get(k))
    for k in ("id", "match_id", "control_id", "model"):
        out[k] = _text(r.get(k), 120)
    for key, allowed in (("task", _TASKS), ("arm", _CONTROL), ("status", _STATUS)):
        val = _text(r.get(key))
        out[key] = val if val in allowed else "unknown"
    art = r.get("artifact")
    out["artifact"] = ("Captured" if art else "Missing") if type(art) is bool else _text(art, 120)
    out["delivery"] = _text(r.get("delivery"),36)
    out["repair_result"] = _text(r.get("repair_result"),60)
    out["observed_at_close"] = _flag(r.get("observed_at_close"))
    out["failure"] = _text(r.get("failure"), 220)
    score = _number(r.get("score"))
    reported = (out["status"] in ("complete", "excluded") and out["grade_ok"] is not False
                or out["status"] in ("interrupted", "failed") and out["grade_ok"] is True)
    out["score"] = score if reported and score is not None and score <= 1 else None
    out["delta_pp"] = None
    out["reference"] = _CONTROL.get(out["arm"])
    for numerator, denominator in (("cached", "inputs"), ("silent_failures", "silent_eligible"),
                                   ("constraints_met", "constraints_checked")):
        n, d = out[numerator], out[denominator]
        if n is not None and d is not None and n > d:
            out[numerator] = None
    return out


def _paired(row, runs):
    """Find a unique same-task reference when the runner verified comparability."""
    def eligible(r):
        return (r["status"] == "complete" and r["grade_ok"] is True
                and r["matched"] is not False and r["score"] is not None
                and r["task"] in _TASKS and r["id"] not in ("", "[redacted]")
                and sum(other["id"] == r["id"] for other in runs) == 1)
    if not row["reference"] or not eligible(row):
        return None
    possible = []
    for ref in runs:
        if (ref["arm"] != row["reference"] or ref["task"] != row["task"]
                or ref["model"] != row["model"] or not eligible(ref)):
            continue
        if row["control_id"]:
            if ref["id"] != row["control_id"]:
                continue
        elif not row["match_id"] and not (row["matched"] and ref["matched"]):
            continue
        if (row["match_id"] or ref["match_id"]) and row["match_id"] != ref["match_id"]:
            continue
        if "[redacted]" in (row["control_id"], row["match_id"], row["model"]):
            continue
        possible.append(ref)
    if len(possible) == 1:
        return round((row["score"] - possible[0]["score"]) * 100, 8)
    return None


def public_state(state):
    """Allowlist display fields and calculate verified paired score changes."""
    obj = {k: _text(state.get(k), 540 if k == "message" else 150)
           for k in ("updated", "phase", "message", "model", "access", "billing", "model_identity")}
    obj["runs"] = runs = [_run(r) for r in _rows(state.get("runs"))]
    setup = state.get("setup") if isinstance(state.get("setup"),dict) else {}
    obj["setup"] = {k:_number(setup.get(k),k!="client_s") for k in ("requests","inputs","outputs","cached","client_s")}
    for r in runs:
        r["delta_pp"] = _paired(r, runs)
    obj["events"] = [{"at": _text(e.get("at"), 60), "message": _text(e.get("message"), 320)}
                     for e in _rows(state.get("events"))[-50:]]
    obj["tests"] = [{"name": _text(t.get("name"), 150), "status": _text(t.get("status"), 32),
                     "detail": _text(t.get("detail"), 320)}
                    for t in _rows(state.get("tests"))]
    return obj


def _atomic(target, data):
    temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                       dir=target.parent, prefix=".ple-", delete=False)
    try:
        with temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        for delay in (0, .02, .05, .10):
            if delay:
                time.sleep(delay)
            try:
                os.replace(temp.name, target)
                break
            except PermissionError:
                if delay == .10:
                    raise
    finally:
        Path(temp.name).unlink(missing_ok=True)


def render(state: dict):
    """Produce one redacted, immutable JSON and HTML pair for all live readers."""
    data = json.dumps(public_state(state), ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).replace("<", "\\u003c")
    return data.encode("utf8"), _PAGE.replace("{{STATE}}", data).encode("utf8")


def persist(directory, snapshot):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name,body in zip(("status.json","index.html"),snapshot):
        _atomic(directory / name, body.decode("utf8"))


def write(directory: Path, state: dict):
    """Write the standalone snapshot for offline callers."""
    persist(directory, render(state))


_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Wind &amp; Heat • PLE monitor</title>
<style>
:root{--page:#f1f4f3;--ink:#142f37;--muted:#53686e;--line:#d5dfdc;--green:#006c5a;--orange:#a5481b;--blue:#365e99;--mono:Consolas,'SFMono-Regular',monospace}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:14px/1.48 'Segoe UI',system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1330px;padding:20px clamp(10px,2.3vw,32px) 28px;margin:auto}
h1,h2,p,dl,dd{margin:0}h1{font-size:clamp(29px,4vw,43px);letter-spacing:-.045em;line-height:1.12;font-weight:650}
h2{font-size:18px;letter-spacing:-.025em;font-weight:650}p,dd,.wrap,.feed span,small{overflow-wrap:anywhere}
small,.sub,footer{font-size:12px;color:var(--muted)}.label,th,dt{font-size:11px;line-height:1.4;color:var(--muted);font-weight:650;letter-spacing:.06em;text-transform:uppercase}
header,footer,.row,.line,.test,.feed{display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap}
header{margin-bottom:15px}.brand,.link{display:flex;align-items:center;gap:9px;font-weight:650}.brand{font-size:14px;letter-spacing:-.01em}
.mark{width:29px;height:29px;border-radius:8px;background:var(--green);display:grid;place-items:center}.mark svg{width:21px;fill:none;stroke:#fff;stroke-width:1.6;stroke-linejoin:round;stroke-linecap:round}
.link{color:var(--muted);font-size:12px}.dot{width:8px;height:8px;border-radius:50%;background:#748589}.live{background:#12a47f}.warn{background:#d8832b}
.hero{background:#13343d;color:white;padding:clamp(17px,2.6vw,30px);border-radius:16px}
.hero .label{color:#9cddd1}.hero p{color:#deecec;margin-top:8px;max-width:90ch;font-size:15px}.hero h1{margin:5px 0;overflow-wrap:anywhere}
.hero small{color:#c3d5d7}.flag{padding:5px 10px;border-radius:6px;background:#264c55;color:#d1edeb;font-size:12px;font-weight:600;overflow-wrap:anywhere}
.track{height:7px;display:flex;gap:3px;margin:18px 0 10px}.track i{background:#426069;border-radius:3px;flex:1}.track .complete{background:#5cd7b0}.track .running{background:#79bfff}.track .blocked,.track .failed,.track .interrupted{background:#f3b374}
.meta{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;padding-top:15px;border-top:1px solid #3f5b63;margin-top:16px}
.meta dt{color:#a8c4c9}.meta dd{padding-top:3px;font-size:14px}
.kpis,.grid,.facts{display:grid;gap:12px;margin:14px 0;grid-template-columns:repeat(4,minmax(0,1fr))}
.grid{grid-template-columns:repeat(2,minmax(0,1fr));align-items:start}.panel,.kpi{background:white;border:1px solid var(--line);border-radius:13px;min-width:0}
.kpi{padding:14px 16px}.value{font-size:clamp(21px,2.5vw,29px);font-weight:650;letter-spacing:-.035em;line-height:1.3;overflow-wrap:anywhere;margin:5px 0}
.panel{padding:18px;margin-top:14px}.grid .panel{margin-top:0}.panel>.sub{margin-top:6px}
button{font:inherit;font-weight:600;color:var(--muted);cursor:pointer;padding:5px 10px;border:1px solid transparent;background:none;border-radius:7px}button:focus-visible,.scroll:focus-visible{outline:3px solid #4188ba;outline-offset:2px}
button:hover{background:#e5efed}button[aria-pressed=true]{background:var(--green);color:#fff}
.toggle{display:inline-flex;flex-wrap:wrap;padding:3px;background:#eef3f2;gap:2px;font-size:12px;border-radius:9px}
.scroll{overflow:auto;margin:10px 0;scrollbar-width:thin}table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:13px}
th,td{text-align:right;padding:10px 9px;border-bottom:1px solid #e5ebe9}th{font-size:10px;text-align:right;background:#f5f8f7}th:nth-child(-n+3),td:nth-child(-n+3){text-align:left}
tbody tr{cursor:pointer}tbody tr:hover{background:#f7faf9}tr.active{background:#eaf6f2}tr.active td:first-child{box-shadow:inset 3px 0 var(--green)}
td button{padding:2px 3px;color:var(--ink);text-align:left}.tag{display:inline-block;border-radius:6px;font-size:12px;padding:3px 8px;font-weight:600;line-height:1.4;background:#ebeff0;color:#4f6068}
.good{color:#00614d;background:#d8f3e9}.bad{color:#973b16;background:#ffecdd}.busy{color:#215b90;background:#deedfc}.pos{color:var(--green)}.neg{color:var(--orange)}.delta{font-weight:600}
.facts{gap:1px;background:var(--line);border-radius:8px;overflow:hidden;border:1px solid var(--line);margin:12px 0}
.facts div{background:#f9fbfb;padding:10px 12px;min-width:0}.facts dd{font-size:15px;font-weight:650;margin-top:4px}
.detail{margin-top:18px;padding-top:14px;border-top:1px solid var(--line)}.detail b{overflow-wrap:anywhere}.empty{background:#f3f7f5;color:var(--muted);border-radius:8px;padding:14px;margin-top:12px;font-size:13px}
.bar{display:grid;align-items:center;grid-template-columns:minmax(90px,1.4fr) minmax(30px,3fr) 74px;gap:9px;padding:5px 0;font-size:12px}.bar b{text-align:right;font-size:12px}
.rail{height:9px;background:#edf1f1;overflow:hidden;border-radius:3px}.fill{height:100%;background:#158673;border-radius:3px}.heat{background:#c66a32}
.charts{margin:10px 0}.test,.feed{flex-wrap:nowrap;border-top:1px solid #e4ebe8;padding:10px 0;align-items:baseline}.test div,.feed span{flex:1;min-width:0}.test small{display:block;margin-top:2px}.test:first-child,.feed:first-child{border:0}
.feed time{font-family:var(--mono);font-size:11px;color:var(--muted);min-width:57px}.feed{font-size:13px}.stack{margin-top:10px;max-height:340px;overflow:auto;scrollbar-width:thin}
[hidden]{display:none!important}footer{border-top:1px solid var(--line);margin-top:16px;padding-top:12px}
@media(max-width:870px){.grid{grid-template-columns:1fr}.kpis,.facts{grid-template-columns:repeat(2,minmax(0,1fr))}.kpi,.panel{padding:13px}.hero p{font-size:14px}.meta{gap:10px}.grid,.panel,.kpis{margin-top:10px}}
@media(max-width:540px){.meta{grid-template-columns:1fr}.meta div{display:flex;align-items:baseline;gap:8px}.meta dt{min-width:68px}.meta dd{padding:0}.kpis{gap:8px}.kpi{padding:11px}.label,dt{font-size:10px}.kpi small{font-size:11px}header .link{font-size:11px}td,th{padding:8px 6px}.test{font-size:13px}.facts div{padding:9px}.bar{grid-template-columns:99px 1fr 65px}}
@media print{body{background:white}.panel,.kpi{break-inside:avoid}.toggle{display:none}.stack,.scroll{overflow:visible;max-height:none}.grid{display:block}.hero{color:#14343d;background:white;border:1px solid var(--line)}.hero p,.hero small,.hero .label,.meta dt{color:#355660}.panel{margin:10px 0!important}td,th{font-size:10px;padding:5px}}
</style>
</head>
<body>
<main>
<header>
  <div class="brand"><div class="mark" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M2 14h4l3-9 5 14 3-9 2 4h3"/></svg></div>PLE &nbsp; / &nbsp; Wind &amp; Heat</div>
  <div class="link" role="status"><i class="dot" id="dot"></i><span id="link">Saved snapshot</span></div>
</header>
<section class="hero">
  <div class="row"><span class="label">Iterations 7B &amp; 7C · Development</span><span class="flag" id="focus">Subscription</span></div>
  <h1 id="phase"></h1><p id="message"></p>
  <div class="track" id="progress" aria-hidden="true"></div>
  <div class="row"><small id="capacity"></small><small id="updated"></small></div>
  <dl class="meta" id="meta"></dl>
</section>
<div class="kpis" id="kpis"></div>
<p class="sub" style="margin:0 0 12px" id="setup"></p>
<p class="sub" style="margin:0 0 12px" id="forecast"></p>
<section class="panel">
  <div class="row">
    <h2>Engineering trials</h2>
    <div class="toggle" id="scope" role="group" aria-label="Filter trials"><button type="button" aria-pressed="true">All</button><button type="button" aria-pressed="false">Wind</button><button type="button" aria-pressed="false">Heat</button></div>
  </div>
  <p class="sub">Select a trial to inspect its delivery, usage and checks. A dash means the measurement is unavailable.</p>
  <div class="scroll" tabindex="0" aria-label="Trial results">
    <table><thead><tr><th>Task</th><th>Harness</th><th>Status</th><th>Score</th><th>Change</th><th>Wall time</th><th>Requests</th><th>Tools</th><th>Artifact</th></tr></thead><tbody id="trials"></tbody></table>
  </div>
  <p id="noRuns" class="empty" hidden>No trials in this selection.</p>
  <p class="sub">Changes in percentage points use complete matched runs only. Verify, Controller and Paged compare with Basic, Guard with Controller, and Register with Verify.</p>
  <div id="detail" class="detail" hidden></div>
</section>
<div class="grid">
  <section class="panel"><h2>Input tokens</h2><p class="sub">Total input across all task requests, including the cached subset.</p><div class="charts" id="inputs"></div></section>
  <section class="panel"><h2>Uncached input</h2><p class="sub">Input less reported cache hits. Client prefix matches do not guarantee reuse.</p><div class="charts" id="uncached"></div></section>
</div>
<div class="grid">
  <section class="panel"><h2>Model requests</h2><p class="sub">Reported requests per trial, including retries when measured.</p><div class="charts" id="calls"></div></section>
  <section class="panel">
    <div class="row"><h2>Time per trial</h2>
      <div class="toggle" id="timeScope" role="group" aria-label="Time metric"><button type="button" aria-pressed="true">Wall</button><button type="button" aria-pressed="false">Client</button><button type="button" aria-pressed="false">Model</button></div>
    </div>
    <p class="sub" id="timeHelp"></p><div class="charts" id="times"></div>
  </section>
</div>
<section class="panel">
  <div class="row"><h2>Delivery &amp; verification</h2><span id="coverage" class="tag"></span></div>
  <dl id="guard" class="facts"></dl>
  <p class="sub">Totals cover reported values in the selection. Silent failure is measured only for eligible claims with independent outcomes. Passing package checks establishes structural integrity only.</p>
  <p class="sub">7C permits one repair in six minutes, followed by a protected three-minute handoff. The repair and reread share that six-minute budget. Rejected responses still consume usage.</p>
</section>
<div class="grid">
  <section class="panel"><div class="row"><h2>Readiness checks</h2><span class="tag" id="nTests"></span></div><p class="sub">Validation results are separate from engineering scores.</p><div id="tests" class="stack"></div></section>
  <section class="panel"><h2>Recent activity</h2><p class="sub">Local summaries, newest last.</p><div id="events" class="stack"></div></section>
</div>
<footer><span>PLE research · Private development screen</span><span>Initial comparisons cannot promote a policy.</span></footer>
</main>
<script id="snapshot" type="application/json">{{STATE}}</script>
<script>
'use strict';
const $=id=>document.getElementById(id);
const el=(name,txt='',cls='')=>{const n=document.createElement(name);n.textContent=txt;if(cls)n.className=cls;return n};
const set=(id,text)=>{$(id).textContent=text};
const yes=Number.isFinite, dash='—';
const count=n=>yes(n)?n.toLocaleString('en-US'):dash;
const score=x=>yes(x)?(100*x).toFixed(2)+'%':dash;
const duration=x=>{if(!yes(x))return dash;if(x>0&&x<1)return '<1s';const s=Math.round(x);return s<60?s+'s':s<3600?Math.floor(s/60)+'m '+s%60+'s':Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m'};
const label=r=>({Controller:'4 KB controller',Guard:'7C guard',Register:'Verify + register'}[r.arm]||r.arm);
const stamp=(s,short=false)=>{const d=new Date(s);if(!s||!yes(+d))return s||dash;return short?d.toLocaleTimeString('en-GB'):d.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'medium'})};
const tone=s=>{const t=String(s).toLowerCase();return ['complete','pass','passed','ok','ready','success'].includes(t)?'good':['fail','failed','interrupted','error','blocked','excluded','cancelled'].includes(t)?'bad':['running','testing'].includes(t)?'busy':''};
const badge=s=>el('span',s?s[0].toUpperCase()+s.slice(1):dash,'tag '+tone(s));
function facts(parent,pairs){parent.replaceChildren();for(const [name,value] of pairs){const box=el('div');box.append(el('dt',name),el('dd',value));parent.append(box)}}
function sum(rows,k){let valid=rows.map(r=>r[k]).filter(yes);return valid.length?valid.reduce((a,b)=>a+b,0):null}
function card(title,value,desc){const c=el('div','','kpi');c.append(el('div',title,'label'),el('div',value,'value'),el('small',desc));return c}
function fraction(a,b){return yes(a)&&yes(b)?count(a)+' / '+count(b):dash}
function topState(s){
 const running=s.runs.find(r=>r.status==='running'),active=s.runs.filter(r=>r.status!=='conditional');
 set('phase',s.phase||'Awaiting a status update');set('message',s.message||'');set('focus',running?running.task+' · '+label(running):s.access==='Local Basalt'?'Local Basalt':'Subscription');
 set('updated',s.updated?'Record updated '+stamp(s.updated):'No timestamp');
 facts($('meta'),[['Access',s.access||'Unconfirmed'],['Model',s.model_identity||s.model||'Unselected'],['Billing',s.billing||'Unconfirmed']]);
 const measuredTimes=s.runs.filter(x=>x.status==='complete'&&x.matched&&yes(x.wall_s));
 const pending=s.runs.filter(x=>['running','queued'].includes(x.status));
 const mean=xs=>xs.reduce((t,x)=>t+x.wall_s,0)/xs.length;
 const predicts=x=>{const same=measuredTimes.filter(t=>t.task===x.task);return Math.max(0,mean(same.length?same:measuredTimes)-(x.wall_s||0))};
 set('forecast',measuredTimes.length?'Estimated task time remaining · '+duration(pending.reduce((n,x)=>n+predicts(x),0))+' for '+pending.length+' active or queued trials. Based on '+measuredTimes.length+' comparable runs, using per-task means when available. Setup, grading and pauses excluded.':'Estimates begin after the first complete trial. Each task has a six-hour limit.');
 const prep=s.setup||{};
 set('setup',yes(prep.requests)?'Outside task totals · qualification and kit checks · '+count(prep.requests)+' requests · '+count(prep.inputs)+' input tokens · '+count(prep.outputs)+' output tokens · '+duration(prep.client_s)+' client time':'Qualification and kit checks are counted separately from task runs.');
 const done=active.filter(r=>r.status==='complete').length;
 const n=active.length, other=s.runs.length-n;
 $('progress').replaceChildren(...active.map(r=>el('i','',r.status)));
 set('capacity',n?done+' of '+n+' trials complete'+(other?'  ·  '+other+' conditional':''):'Waiting for the trial queue');
 const measured=active.filter(r=>yes(r.score)).length;
 const summary=(k)=>{const m=active.filter(r=>yes(r[k])).length;return m?m+' of '+n+' trials reporting':'No measurements yet'};
 $('kpis').replaceChildren(
 card('Kit scores',n?measured+' / '+n:dash,'Measured grades'),
 card('Requests',count(sum(active,'requests')),summary('requests')),
 card('Output tokens',count(sum(active,'outputs')),summary('outputs')),
 card('Wall time',duration(sum(active,'wall_s')),summary('wall_s')));
}
let data=JSON.parse($('snapshot').textContent),filter='All',mode='Wall',selected=null;
const choice=()=>data.runs.filter(r=>filter==='All'||r.task===filter);
function table(rows){
 const tb=$('trials'),before=document.activeElement,focusId=tb.contains(before)?before.dataset.id:null;
 const current=rows.find(r=>r.id===selected)||rows.find(r=>r.status==='running')||rows.find(r=>yes(r.score))||rows.find(r=>r.status==='interrupted');
 const open=$('detail').querySelector('details')?.open;
 tb.replaceChildren();$('noRuns').hidden=rows.length>0;
 let refocus;
 rows.forEach(r=>{
  const tr=el('tr','',''+(current===r?'active':'')),cell=el('td'),bt=el('button',r.task);
  bt.type='button';bt.dataset.id=r.id;bt.setAttribute('aria-label','Inspect '+r.task+' '+label(r)+' '+r.id);bt.setAttribute('aria-pressed',String(r===current));cell.append(bt);
  if(focusId===r.id)refocus=bt;
  tr.onclick=()=>{selected=r.id;table(rows)};
  const stat=el('td');stat.append(badge(r.status));
  const x=r.delta_pp;const diff=el('td',yes(x)?(x>0?'+':'')+x.toFixed(2)+' pp':dash,'delta '+(x<0?'neg':x>0?'pos':''));
  if(r.reference)diff.title='Compared with '+r.reference;
  const art=el('td',r.delivery||r.artifact||dash,'wrap');art.style.whiteSpace='normal';art.style.maxWidth='170px';
  tr.append(cell,el('td',label(r)),stat,el('td',score(r.score)),diff,el('td',duration(r.wall_s)),el('td',count(r.requests)),el('td',count(r.tools)),art);
  tb.append(tr);
 });
 if(refocus)refocus.focus({preventScroll:true});
 const detail=$('detail');detail.hidden=!current;detail.replaceChildren();if(!current)return;
 const r=current,line=el('div','','row');line.append(el('b',r.task+' / '+label(r)),el('small',r.id||'No run ID'));
 const m=el('dl','','facts');facts(m,[['Input tokens',count(r.inputs)],['Cached subset',count(r.cached)],['Output tokens',count(r.outputs)],['Retries',count(r.retries)],['Client time',duration(r.client_s)],['Model time',duration(r.model_s)],['First complete ZIP',duration(r.first_complete_s)],['First verified result',duration(r.first_verified_s)],['Checks',count(r.checks)],['Repair attempts',count(r.repairs)],['Repair time',duration(r.repair_s)],['Actions to repair',count(r.repair_steps)]]);
 detail.append(line,m);
 const tokens=el('dl','','facts');
 const known=yes(r.inputs)&&yes(r.cached);
 facts(tokens,[['Uncached input',known?count(r.inputs-r.cached):dash],['Cache reuse',known&&r.inputs?score(r.cached/r.inputs):dash],['Mean input / request',yes(r.inputs)&&r.requests?count(Math.round(r.inputs/r.requests)):dash],['Unchanged request prefixes',fraction(r.prefix_matches,r.prefix_checks)]]);
 detail.append(tokens);
 const more=el('details'),audit=el('dl','','facts');more.open=Boolean(open);
 facts(audit,[['Confirmed defects',count(r.confirmed_defects)],['Rechecks',count(r.rechecked)],['Rejected',count(r.rejected)],['Unresolved',count(r.unresolved)],['Fixed issues',count(r.changes_fixed)],['New issues',count(r.changes_new)],['Constraints met',fraction(r.constraints_met,r.constraints_checked)],['Silent failures',fraction(r.silent_failures,r.silent_eligible)]]);
 more.append(el('summary','Additional evidence'),audit);detail.append(more);
 const paging=el('dl','','facts');facts(paging,[['Header changes',count(r.header_changes)],['Outputs paged',count(r.paged)],['Page reads',count(r.recalls)],['Preview chars omitted',count(r.omitted_chars)],['Readback chars',count(r.recall_chars)],['Buffer bypasses',count(r.bypassed)]]);more.append(paging);
 const context=el('dl','','facts');facts(context,[['Peak input tokens',count(r.peak_input)],['Results shortened',count(r.cuts)],['Summaries',count(r.summaries)],['Review decisions',count(r.decisions)],['Review prompts',count(r.cues)]]);more.append(context);
 if(r.delivery)detail.append(el('p','Final capture readback · '+r.delivery+(r.observed_at_close?' · First seen complete at close. Earlier time unknown.':'')+' Structural checks do not establish engineering accuracy.','sub'));
 if(r.repair_result)detail.append(el('p','Repair · '+r.repair_result+' · '+count(r.repair_tokens)+' output tokens','sub'));
 if(yes(r.constraints_checked))detail.append(el('p','Constraint totals inferred from complete per-scenario verifier lists and fractions.','sub'));
 if(r.failure)detail.append(el('p',r.failure,'empty'));
}
function bars(id,rows,k,format,missing){
 const node=$(id);node.replaceChildren();const group=rows.filter(r=>yes(r[k]));
 if(!group.length){node.append(el('div',missing,'empty'));return}
 const max=Math.max(...group.map(r=>r[k]),1);
 group.forEach(r=>{
  const b=el('div','','bar'),rail=el('div','','rail'),fill=el('div','',r.task==='Heat'?'fill heat':'fill');fill.style.width=100*r[k]/max+'%';rail.append(fill);
  b.title=r.id;b.append(el('span',r.task+' · '+r.arm),rail,el('b',format(r[k])));node.append(b);
 });
 node.append(el('small',group.length+' of '+rows.length+' trials reporting'));
}
function charts(rows){
 bars('inputs',rows,'inputs',count,'Waiting for input usage.');
 const usage=rows.map(r=>({...r,uncached:yes(r.inputs)&&yes(r.cached)?r.inputs-r.cached:null}));
 bars('uncached',usage,'uncached',count,'Waiting for input and cache counts.');
 bars('calls',rows,'requests',count,'Request counts appear after the first recorded call.');
 const [key,note,missing]={
  Wall:['wall_s','Elapsed trial time, including tool work.','No trial has reported elapsed time.'],
  Client:['client_s','Request wait time includes network and queue delays.','No client timings reported.'],
  Model:['model_s','Reconciled model execution time, including retries.','No reconciled model timings. Efficiency is unproven.']
 }[mode];set('timeHelp',note);bars('times',rows,key,duration,missing);
}
function verification(rows){
 const evaluated=rows.filter(r=>r.status==='complete'&&r.grade_ok===true&&yes(r.score)&&yes(r.silent_eligible)&&yes(r.silent_failures));
 const a=sum(evaluated,'silent_failures'),b=sum(evaluated,'silent_eligible');
 set('coverage',evaluated.length+' of '+rows.length+' trials report eligibility');
 facts($('guard'),[['Checks',count(sum(rows,'checks'))],['Confirmed defects',count(sum(rows,'confirmed_defects'))],['Repairs attempted',count(sum(rows,'repairs'))],['Rechecks',count(sum(rows,'rechecked'))],['Rejected repairs',count(sum(rows,'rejected'))],['False alarms',count(sum(rows,'false_alarms'))],['Valid files lost',count(sum(rows,'lost_files'))],['Silent failure rate',b>0?score(a/b)+' ('+fraction(a,b)+')':dash]]);
}
function support(s){
 set('nTests',s.tests.length?s.tests.filter(t=>tone(t.status)==='good').length+' of '+s.tests.length+' passed':'Awaiting results');
 const checks=$('tests'),feed=$('events'),bottom=feed.scrollHeight-feed.clientHeight-feed.scrollTop<25;
 checks.replaceChildren();feed.replaceChildren();
 if(!s.tests.length)checks.append(el('div','No offline checks reported.','empty'));
 s.tests.forEach(t=>{const box=el('div','','test'),copy=el('div','','wrap');copy.append(el('b',t.name));if(t.detail)copy.append(el('small',t.detail));box.append(copy,badge(t.status));checks.append(box)});
 if(!s.events.length)feed.append(el('div','No activity reported.','empty'));
 s.events.forEach(e=>{const box=el('div','','feed'),tm=el('time',stamp(e.at,true));tm.title=stamp(e.at);box.append(tm,el('span',e.message));feed.append(box)});
 if(bottom)feed.scrollTop=feed.scrollHeight;
}
function render(){const rows=choice();topState(data);table(rows);charts(rows);verification(rows);support(data)}
function toggle(id,fn){$(id).onclick=e=>{if(e.target.tagName!=='BUTTON')return;for(const b of $(id).children)b.setAttribute('aria-pressed',String(e.target===b));fn(e.target.textContent)}}
toggle('scope',value=>{filter=value;selected=null;render()});toggle('timeScope',value=>{mode=value;charts(choice())});
render();
const local=location.protocol==='http:'&&['localhost','127.0.0.1','[::1]'].includes(location.hostname);
async function tick(){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),6000);
 try{
  const r=await fetch('./status.json',{cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',signal:controller.signal});
  if(!r.ok)throw Error();
  const fresh=await r.json();if(![fresh.runs,fresh.tests,fresh.events].every(Array.isArray))throw Error();
  if(JSON.stringify(fresh)!==JSON.stringify(data)){data=fresh;render()}
  set('link','Local feed · checked '+new Date().toLocaleTimeString('en-GB'));$('dot').className='dot live';
 }catch{set('link','Feed unavailable · last snapshot');$('dot').className='dot warn'}
 finally{clearTimeout(timeout);setTimeout(tick,4000)}
}
if(local)tick();
</script>
</body></html>
"""
