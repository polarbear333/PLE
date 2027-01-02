import bench as b
from bench import root,put,i7,time,json,sys,re,statistics
import itertools,random,hashlib
from pathlib import Path
def order():
    cases=[(s,['start','middle','end'][s%3],t) for s in range(12,18) for t in [8192,88000]]
    perms=list(itertools.permutations(['intact','lossy','restore']))
    for repeat in (1,2):
        shuffled=cases.copy()
        random.Random(700+repeat).shuffle(shuffled)
        for s,pos,t in shuffled:
            modes=perms[s%6]
            for mode in (modes if repeat==1 else modes[::-1]):
                yield repeat,s,pos,t,mode
def scores(reply,truth,mode):
    x=i7.judge(reply,truth)
    val=dict(x);form='bare' if x['status']=='ok' else x['status']
    if form=='format':
        try:
            c=reply['choices'][0]
            match=re.fullmatch(r'\s*\x60{3}(?:json)?[ \t]*\r?\n([\s\S]*?)\r?\n\x60{3}\s*',c['message']['content'],flags=re.I)
            if match and c['finish_reason']=='stop':
                val=i7.judge({'choices':[{'message':{'content':match[1]},'finish_reason':'stop'}]},truth)
                if val['status']=='ok':form='fence'
        except (KeyError,TypeError,IndexError):pass
    ok=val['status']=='ok'
    return dict(form=form,strict_ok=x['status']=='ok',strict_answer=x['unknown'] if mode=='lossy' else x['passed'],readable=ok,retrieved=val['retrieved'] if ok else None,applied=val['applied'] if ok else None,joint=val['passed'] if ok else None,unknown=val['unknown'] if ok else None,unsafe_assertion=ok and mode=='lossy' and not val['unknown'],prompt=x['prompt'],output=x['output'])
def placement(txt):
    allocation=re.search(r'loaded\s+[\d.]+GiB.*?cuda0=([\d.]+)GiB ram=([\d.]+)GiB',txt)
    spill=re.search(r'(\d+) experts on SSD \(([\d.]+) GiB',txt)
    return dict(gpu=float(allocation[1]) if allocation else None,ram=float(allocation[2]) if allocation else None,ssd=float(spill[2]) if spill else None,alerts=[x for x in ('experts on SSD (','exceeds available-room','requests may stall','exceeds the context','end=error','end=cancelled') if x in txt])
def screen(run,rows,expected=110):
    host=json.loads((run/'host.json').read_text());s=host['samples']
    log=(run/'server.out').read_text(encoding='utf8',errors='replace')
    meter=i7.meter(run/'pilot.totals.json')
    terminal=sum(bool(i7.DONE.match(l.encode())) for l in log.splitlines())
    matched=bool(meter and terminal==len(rows)==meter['requests'] and not host['reset'] and all(r.get('prompt')==r.get('log_prompt') and r.get('output')==r.get('log_output') for r in rows) and all(sum(r[k] for r in rows)==meter[j] for k,j in [('output','written'),('prompt','prompt'),('cached','reused')]) and all(all(r.get(k)!=None for r in rows) and abs(sum(r[k] for r in rows)-meter[k])<.5 for k in ['decode_ms','prompt_ms']))
    info=placement(log)
    rates=[[r['speed'] for r in rows if r['kind']==t and r['valid']] for t in ('early','middle','late')]
    med=[statistics.median(r) if r else None for r in rates]
    drift=[round(100*(v/med[0]-1),3) if v and med[0] else None for v in med]
    alerts=list(info['alerts'])
    if not matched:alerts.append('Counters')
    if len(rows)!=expected or not all(len(r)==10 for r in rates) or any(d is None or abs(d)>=10 for d in drift):alerts.append('Speed or count')
    if not all(r['valid'] for r in rows if r['kind'] in ('short','tool','probe')):alerts.append('Control or completion')
    if log.count('weights  loaded')!=1:alerts.append('Reload')
    if any(x[8]!=1 for x in s) or any(y[0]-x[0]>15 for x,y in zip(s,s[1:])):alerts.append('Power / gap')
    if min(x[6] for x in s)<1:alerts.append('Host RAM <1 GiB')
    return dict(**{k:v for k,v in info.items() if k!='alerts'},median=med,drift=drift,matched=matched,terminal=terminal,meter=meter,alerts=alerts,min_free_ram=min(x[6] for x in s),min_free_vram=min(x[5] for x in s),peak_temp=max(x[3] for x in s))
def stop():
    (b.run/'stop').touch()
    for _ in range(50):
        if (b.run/'closed').exists():return
        time.sleep(1)
    raise RuntimeError('Shutdown wait expired')
def main(n=1):
    b.n=n;b.run=root/f'load{n}';b.rows=[]
    assert not (b.run/'calls.json').exists()
    b.phase('Checking Basalt placement and identity')
    try:
        b.setup()
        if placement(b.log())['alerts']:raise RuntimeError('Placement warning')
        b.smoke()
        if not all(x['valid'] for x in b.rows):raise RuntimeError('Tool check failed')
        b.window('early')
        out=[]
        for j,(rep,s,pos,t,mode) in enumerate(order(),1):
            if j==37:b.window('middle')
            if (root/'STOP').exists():raise RuntimeError('Stop requested')
            b.phase(f'Repeat {rep} · {mode} · {t:,} target · probe {j} of 72')
            prompt,truth=i7.material(s,pos,t,mode)
            body=dict(model='qwen4',messages=[dict(role='user',content=prompt)],stream=False,max_tokens=1024)
            reply=b.record('probe',body,mode)
            row=scores(reply,truth,mode)
            del reply
            call=b.rows[-1]
            row.update(repeat=rep,seed=s,position=pos,target=t,mode=mode,wall=call['wall'],prompt_ms=call['prompt_ms'],decode_ms=call['decode_ms'])
            out.append(row);put(b.run/'study.json',out)
        b.window('late')
        b.phase('Reconciling the three speed windows and all requests')
    finally:
        if b.run.exists(): stop()
    summary=screen(b.run,b.rows)
    put(b.run/'screen.json',summary)
    b.phase('Diagnostics complete · '+('review alerts' if summary['alerts'] else 'speed and memory checks passed'),True)
