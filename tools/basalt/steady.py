import study as st,bench as b,panel,statistics as stats
from bench import put,root,json,time,i7,start
def status(message,finished=False):
    print(i7.utc(),message,flush=True)
    put(root/'trials.json',dict(phase=message,active=b.n,finished=finished,steady=windows(),rows=[]))
    panel.snapshot()
def windows():
    groups={}
    for row in b.rows:
        k=row["kind"]
        if k not in ('short','warmup','tool'):
            groups.setdefault(k,[])
            if row["valid"]:groups[k].append(row["speed"])
    return [dict(window=k,n=len(v),median=round(stats.median(v),3) if v else None) for k,v in groups.items()]
def prepare():
    b.smoke()
    for j in range(1,4):b.window('soak'+str(j))
    if len(b.rows)!=38 or not all(r['valid'] for r in b.rows if r['kind']!='warmup'):
        raise ValueError("Setup controls incomplete")
def main():
    b.n=2;b.run=root/'load2';b.rows=[]
    assert not b.run.exists()
    b.phase=lambda label:status('Extended speed · '+label)
    while not (root/'load1/closed').exists():
        if (root/'STOP').exists():return
        time.sleep(3)
    time.sleep(4)
    first=panel.read(root/'load1/screen.json')
    assert first and not (set(first['alerts'])-{'Speed or count'}) and first['terminal']==110
    if (root/'STOP').exists():return
    status('Starting steady-load qualification')
    p=start(2)
    try:
        b.setup()
        if st.placement(b.log())['alerts']:raise ValueError("Placement alert")
        prepare()
        for name in ['early','bridge1','bridge2','bridge3','middle','bridge4','bridge5','bridge6','late']:
            if (root/'STOP').exists():raise RuntimeError('Stop requested')
            b.window(name)
    finally:
        if b.run.exists() and p.poll() is None:st.stop()
    out=st.screen(b.run,b.rows,expected=146)
    out['windows']=windows()
    if len(out['windows'])!=12 or any(v['n']!=10 for v in out['windows']):out['alerts'].append('Incomplete windows')
    if any(abs(first[k]-out[k])>.5 for k in ('gpu','ram')):out['alerts'].append('Placement mismatch')
    put(b.run/'screen.json',out)
    status('Steady speed · '+('review alerts' if out['alerts'] else 'passed · preparing PLE controls'),True)
