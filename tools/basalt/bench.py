import http.client as http,psutil,statistics,os,time,json,re,sys,traceback,shutil,subprocess
from load import root,work,base,i7,start
from pathlib import Path
def put(f,o):
    tmp=f.with_suffix('.tmp')
    tmp.write_text(json.dumps(o,ensure_ascii=True,allow_nan=False))
    for _ in range(30):
        try:os.replace(tmp,f);return
        except PermissionError:time.sleep(.1)
    raise RuntimeError('Cannot save readings')
def phase(label,done=False):
    print(i7.utc(),n,label,flush=True)
    put(root/'state.json',dict(phase=label,n=n,finished=done,utc=i7.utc()))
def owner():
    if not (run/'owned.pid').exists():return False
    pid=int((run/'owned.pid').read_text())
    parent=psutil.Process(pid)
    assert Path(parent.exe()).samefile(i7.files(base)[0])
    listeners=[x.pid for x in psutil.net_connections('tcp') if x.status=='LISTEN' and x.laddr.port==8080 and x.laddr.ip=='127.0.0.1']
    return len(listeners)==1 and listeners[0] in {pid,*[x.pid for x in parent.children(recursive=True)]}
def setup():
    global key
    for _ in range(300):
        if (run/'server.out').exists() and 'weights  loaded' in log() and owner():break
        time.sleep(1)
    else:raise RuntimeError('Expected local model did not load')
    key=(base/'api-key.txt').read_text(encoding='utf-8-sig').strip()
    assert key and '\n' not in key and '\r' not in key
    assert get('/health') is not None
    assert 'ctx=131072' in log() and 'max-running=1' in log() and 'resident-budget=8GiB' in log()
def log():
    return (run/'server.out').read_text(encoding='utf8',errors='replace')
def call(body=None,route='/v1/chat/completions'):
    if not owner():
        raise RuntimeError("Local Basalt process changed")
    conn=http.HTTPConnection('127.0.0.1',8080,timeout=360)
    try:
        conn.request('POST' if body else 'GET',route,body=json.dumps(body).encode() if body else None,headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        resp=conn.getresponse()
        if resp.status!=200:raise RuntimeError('Endpoint status '+str(resp.status))
        raw=resp.read(2**23)
        if body and body['stream']:
            return [json.loads(line[6:]) for line in raw.splitlines() if line.startswith(b'data: {')]
        return [json.loads(raw)]
    finally:conn.close()
def get(path):return call(None,path)[0]
def record(kind,body,mode=None):
    assert not (run/'stop').exists()
    t=time.perf_counter()
    try:msgs=call(body)
    except Exception:
        rows.append(dict(kind=kind,valid=False,error=True,wall=time.perf_counter()-t))
        put(run/'calls.json',rows);raise
    elapsed=round(time.perf_counter()-t,4)
    usage=next((m['usage'] for m in reversed(msgs) if m.get('usage')),{})
    timings=next((m['timings'] for m in reversed(msgs) if m.get('timings')),{})
    prompt=usage.get('prompt_tokens')
    out=usage.get('completion_tokens')
    end=next((c['finish_reason'] for m in reversed(msgs) for c in m.get('choices',[]) if c.get('finish_reason')),None)
    r=dict(kind=kind,mode=mode,wall=elapsed,prompt=prompt,output=out,finish=end,valid=False,utc=i7.utc())
    r.update({k:timings.get(k) for k in ['prompt_ms','decode_ms']})
    if r['decode_ms'] is None:r['decode_ms']=timings.get('predicted_ms')
    for attempt in range(15):
        lines=[l for l in log().splitlines() if i7.DONE.match(l.encode())]
        if len(lines)>len(rows):break
        time.sleep(.08)
    if len(lines)==len(rows)+1:
        m=re.search(r'pp=(\d+)/(\d+)c.*?tg=(\d+)\s+([\d.]+)t/s.*?end=(\w+)',lines[-1])
        if m:
            a,c,b,s,e=m.groups()
            r.update(speed=float(s),cached=int(c),log_prompt=int(a),log_output=int(b),end=e)
    if kind=='tool':
        bits=[z['function'] for m in msgs for ch in m.get('choices',[]) for z in ch['delta' if body['stream'] else 'message'].get('tool_calls',[]) or []]
        try:r['valid']=''.join(x.get('name') or '' for x in bits)=='echo' and json.loads(''.join(x.get('arguments') or '' for x in bits))=={'text':'zebra'} and end=='tool_calls'
        except ValueError:pass
    elif kind=='probe':r['valid']=end=='stop'
    elif kind=='short':r['valid']=end=='stop' and msgs[0]['choices'][0]['message']['content'].strip()=='42'
    else:r['valid']=bool(r.get('speed') and r['log_output']==out==512 and 65536<=r['log_prompt']<=67000 and r['end'] in ('stop','length') and r['cached']>=.95*r['log_prompt'])
    rows.append(r)
    put(run/'calls.json',rows)
    return msgs[0]
def smoke():
    for stream in (False,True):
        phase(('Streaming' if stream else 'Ordinary')+' tool-call check')
        body=dict(model='qwen4',messages=[dict(role='user',content='Call the echo tool once with text zebra. Do not explain.')],stream=stream,tools=[dict(type='function',function=dict(name='echo',description='Echo given text',parameters=dict(type='object',properties={'text':{'type':'string'}},required=['text'])))],tool_choice='auto',reasoning_effort='high',max_completion_tokens=512)
        if stream:body['stream_options']={'include_usage':True}
        record('tool',body,'stream' if stream else 'ordinary')
def window(side):
    assert owner()
    phase(side.capitalize()+' window · short control')
    def chat(prompt):return dict(model='qwen4',messages=[dict(role='user',content=prompt)],stream=False,max_tokens=512,temperature=0)
    record('short',chat('What is 6 times 7? Reply with just the number.'),side)
    body=chat('Reference filler follows.\n'+' data'*66000+'\nWrite a numbered list from 1 to 600. On each line write the number and a different everyday mechanical part. Never abbreviate or skip a number. Start immediately.')
    phase(side.capitalize()+' window · warming 66k prompt')
    record('warmup',body,side)
    for j in range(10):
        phase(side.capitalize()+' window · 66k speed test '+str(j+1)+' of 10')
        record(side,body)
