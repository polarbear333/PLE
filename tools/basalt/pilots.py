"""One private, fresh Basalt load at a time. Never run a judge or submit."""
import datetime as dt,os,sys,subprocess,time,statistics,traceback,json,hashlib,re,shutil
from pathlib import Path
import bench as b,study,steady,panel
from load import work,root,base,i7,start
from bench import put
from panel import read
out=root
planned=[(arm,task) for arm in ['Base','Verify','Controller','Register'] for task in ['Wind','Heat']]
active=None
lastsnap=0
rows=[]
def render(msg,finished=False,force=False):
    global lastsnap
    stamp=i7.utc()
    q=read(root/'load2/screen.json',{})
    data=dict(phase=msg,finished=finished,active=active,utc=stamp,rows=rows,steady=q.get('windows',[]),steady_alerts=q.get('alerts',[]))
    put(root/'trials.json',data)
    if time.monotonic()-lastsnap>30 or finished or force:
        print(stamp,msg,flush=True)
        try:
            panel.snapshot()
            report(data)
        except (OSError,ValueError) as e:print(type(e).__name__,flush=True)
        lastsnap=time.monotonic()
def report(data):
    lines=['# Wind and heat • live local pilot ledger','',f"Updated {data['utc']} · {data['phase']}",'',
            'One matched screening block. Only completed kit results receive scores. Clean comparisons require matched hardware, task checksum, limits, inputs and normal execution. A zero from an empty graded delivery remains a zero. A dash means pending or unavailable.','',
            '| Task | Profile | State | Kit score | Capture | Model seconds | Wall seconds | Review cues |',
            '|---|---|---|---:|---|---:|---:|---:|']
    def val(x,d=1):return f'{x:,.{d}f}' if type(x) in (int,float) else '—'
    for r in data['rows']:
        score=f"{100*r['score']:.2f}%" if r.get('score') is not None else '—'
        capture={True:'Yes',False:'No',None:'—'}[r.get('capture')]
        lines.append(f"| {r['task']} | {r['arm']} | {r['status']} | {score} | {capture} | {val(r.get('model_s'))} | {val(r.get('wall_s'))} | {r.get('progress',{}).get('cues','—')} |")
    lines+=['','## Clean comparisons','']
    for task in ['Wind','Heat']:
        clean={r['arm']:r for r in data['rows'] if r.get('clean') and r.get('comparable') and r['task']==task}
        pairs=[('Base','Paged')] if ('Paged',task) in planned else [('Base','Controller'),('Base','Verify'),('Verify','Register')]
        for ca,cb in pairs:
            if ca not in clean or cb not in clean:
                lines.append(f'- {task} · {cb} versus {ca} · awaiting a matched pair')
                continue
            l,r=clean[ca],clean[cb]
            v=f"- {task} · {cb} versus {ca} · {100*(r['score']-l['score']):+.2f} percentage points"
            if l.get('matched') and r.get('matched') and l.get('model_s'):v+=f" · {100*(r['model_s']/l['model_s']-1):+.1f}% model time"
            if l.get('wall_s') and r.get('wall_s'):v+=f" · {100*(r['wall_s']/l['wall_s']-1):+.1f}% wall time"
            lines.append(v)
    lines+=['','A controller arm with zero cues and no inspection had no exposure. Integrity checks cannot establish physical correctness. Hardware, token and event details are in the offline monitor. This ledger makes no promotion or transfer claim.']
    tmp=out/'Pilot-ledger.tmp';tmp.write_text('\n'.join(lines)+'\n',encoding='utf-8');os.replace(tmp,out/'Pilot-ledger.md')
def cli(row,dest,preview=False):
    cmd=['wsl.exe','--cd',os.environ.get('PLE_BASALT_STAGE','/missing-stage'),
         '--exec','./.venv/bin/python','-B','tools/basalt/trial.py',row['label'],row['task'],row['arm'],str(dest),str(base/'api-key.txt')]
    if row.get('study'):cmd.append('--context-study')
    if row.get('ref'):cmd+=['--ref',row['ref']]
    if preview:cmd.append('--preview')
    return cmd
def guard(run):
    h=read(run/'host.json')
    samples=h['samples']
    log=b.log()
    place=study.placement(log)
    alerts=place['alerts'].copy()
    if 'RAM low' in log or 'RAM critical' in log:alerts.append('Host guard warning')
    if h['reset'] or log.count('weights  loaded')!=1:alerts.append('Restart')
    if any(x[8]!=1 for x in samples) or any(y[0]-x[0]>15 for x,y in zip(samples,samples[1:])):alerts.append('Power or gap')
    if min(x[6] for x in samples)<2:alerts.append('Host memory')
    ref=read(root/'load2/screen.json')
    if any(place[k] is None or abs(place[k]-ref[k])>.5 for k in ['ram','gpu']):alerts.append('Placement')
    return alerts
def reconcile(row):
    m=i7.meter(b.run/'pilot.totals.json')
    lines=[s for s in b.log().splitlines() if i7.DONE.match(s.encode())]
    n=len(b.rows)
    task_start=n+row.get('setup_relay',0)
    row['requests']=row.get('relay',0)-row.get('setup_relay',0)
    count=row['requests']
    row['matched']=False
    if not (m and len(lines)==m['requests']==count+task_start and count>0 and row.get('http_errors')==0):return
    tok=[]
    for s in lines:
        v=re.search(r'pp=(\d+)/(\d+)c.*?tg=(\d+)\s',s)
        if not v:return
        tok.append(tuple(map(int,v.groups())))
    if any(sum(v[j] for v in tok)!=m[k] for j,k in enumerate(['prompt','reused','written'])):return
    before=read(b.run/'before-task.json')
    if task_start==n:
        off=sum(c[k] for c in b.rows for k in ('prompt_ms','decode_ms'))
    elif before and before['requests']==task_start and before['since']==m['since']:
        off=before['prompt_ms']+before['decode_ms']
    else:return
    used=m['prompt_ms']+m['decode_ms']-off
    if used<=0 or row.get('client_requests',count)!=count:return
    if row.get('client_ms') is not None and abs(row['client_ms']-used)>.5:return
    row.update(matched=True,model_s=round(used/1000,3),tokens=dict(zip(('input','cache','output'),map(sum,zip(*tok[task_start:])))))
def recovered_context(r,log):
    """Allow continued observation after a known context refusal, never credit a clean result."""
    n=r.get('http_errors',0)
    if not n or not r.get('protocol') or r.get('failed') or not r.get('comparable'):return False
    if set(r.get('alerts',[]))!={'exceeds the context','end=error'}:return False
    if log.count('error: engine reported request exceeds the context window:')!=n:return False
    terminal=[s for s in log.splitlines() if i7.DONE.match(s.encode())]
    failed=[i for i,s in enumerate(terminal) if 'end=error' in s]
    return bool(len(failed)==n and any('end=stop' in s or 'end=tool_calls' in s for s in terminal[failed[-1]+1:]))
def execute(r):
    global active
    b.n=active=r['load'];b.run=root/f'load{active}';b.rows=[]
    assert not b.run.exists()
    title=r['task']+' · '+r['arm']+' · '
    def status(message):
        r['status']=message
        render(title+message)
    b.phase=lambda x:status('Warmup · '+x)
    prep=root/('prep-'+r['label'])
    status('Building kit image before loading model')
    proc=None
    with (root/('build-'+r['label']+'.log')).open('xb') as log:
        child=subprocess.Popen(cli(r,b.run)+['--build-first'],stdout=log,stderr=log,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(600):
            if child.poll() is not None:raise RuntimeError('Prebuild failed')
            if read(prep/'trial.json',{}).get('status')=='Image ready':break
            time.sleep(3)
        else:raise RuntimeError('Prebuild timeout')
        r['prebuilt']=True
        status('Kit image ready · checking free memory')
        time.sleep(12)
        for _ in range(60):
            if (root/'STOP').exists():raise RuntimeError('Stopped before launch')
            if i7.sensors()[-2]>=16:break
            time.sleep(5)
        else:raise RuntimeError('Insufficient memory before launch')
        status('Starting fresh load')
        proc=start(active)
        b.setup()
        if guard(b.run):raise RuntimeError('Placement or operating warning')
        steady.prepare()
        if guard(b.run) or not b.owner():raise RuntimeError('Warmup warning')
        if (root/'STOP').exists():raise RuntimeError('Stop requested')
        status('Starting private kit')
        (prep/'warmed').touch()
        if child.poll() is None:
            while True:
                code=child.poll()
                t=read(b.run/'trial.json',{})
                if t:
                    r.update(t)
                    if 'setup_relay' in t:
                        r['requests']=t['relay']-t['setup_relay']
                        if t['setup_relay'] and not (b.run/'before-task.json').exists():
                            m=i7.meter(b.run/'pilot.totals.json')
                            if m and m['requests']==len(b.rows)+t['setup_relay']:put(b.run/'before-task.json',m)
                    if t.get('status')=='Checking host reserve' and not (b.run/'release').exists():
                        if guard(b.run) or (root/'STOP').exists() or t['http_errors']:
                            (b.run/'hold').touch()
                        elif i7.sensors()[-2]>=2.55 and (not t['setup_relay'] or (b.run/'before-task.json').exists()):
                            (b.run/'release').touch()
                    r['elapsed_s']=round(time.monotonic()-rstart)
                    render(title+r['status'])
                if code is not None:break
                if (root/'STOP').exists() and not (b.run/'stop').exists():(b.run/'stop').touch()
                time.sleep(6)
            if code or r.get('status')!='Graded':raise RuntimeError('Check WSL kit logs')
        else:raise RuntimeError('Trial driver ended before check')
    finally:
        if prep.exists() and not (prep/'warmed').exists():(prep/'abort').touch()
        if proc is not None and proc.poll() is None and b.run.exists():study.stop()
    r['alerts']=guard(b.run)
    reconcile(r)
    r['clean']=not (r['alerts'] or r.get('failed') or r.get('http_errors')) and r.get('comparable') is True and r.get('matched') is True
    r['status']='Graded' if r['clean'] else 'Graded · flagged'
    if not r['clean'] and recovered_context(r,b.log()):
        r.update(recovered=True,status='Graded · context retry')
    put(b.run/'audit.json',r)
    render(title+r['status'],force=True)
def main(start_id=10):
    global rows,rstart
    first=read(root/'load1/screen.json')
    assert first['matched'] and first['terminal']==110 and not set(first['alerts'])-{'Speed or count'}
    q=read(root/'load2/screen.json')
    assert q and q['matched'] and not q['alerts'] and q['terminal']==146 and (root/'load2/closed').exists()
    if (root/'trials.json').exists() and read(root/'trials.json',{}).get('rows'):
        raise RuntimeError('Use a fresh run directory for each screen')
    rows=[]
    study=any(a=='Paged' for a,t in planned)
    for arm,task in planned:
        n=start_id
        start_id+=1
        rows.append(dict(study=study,arm=arm,task=task,load=n,label=f'i07b-{n}-{arm.lower()}-{task.lower()}',status='Queued'))
    for r in rows:
        if r['status']!='Queued':continue
        if (root/'STOP').exists():return render('Stopped locally',True)
        if i7.sensors()[-1]!=1:return render('Paused · AC required',True)
        if r['arm']!='Base':
            ref='Verify' if r['arm']=='Register' else 'Base'
            controls=[x for x in rows if x['arm']==ref and x.get('clean')]
            if len({x['task'] for x in controls})!=2:
                r['status']='Held · incomplete control'
                continue
            r['ref']=next(x['label'] for x in controls if x['task']==r['task'])
        if r['arm']=='Register' and not all(any(v.get('clean') and v['arm']==arm and v['task']==t for v in rows) for arm in ('Base','Verify') for t in ('Wind','Heat')):
            r['status']='Held · verify incomplete';continue
        rstart=time.monotonic()
        try:execute(r)
        except BaseException:
            r.update(status='Interrupted · review',failed=True,clean=False)
            render('Paused · '+r['task']+' '+r['arm']+' requires review',True)
            raise
        if r.get('alerts') and not r.get('recovered'):return render('Paused · operating alert',True)
    render('Screening block closed · review grades and exclusions',True)
