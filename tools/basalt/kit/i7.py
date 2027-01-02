"""Private local development utilities for PLE. Standard library, Python 3.10+."""
import argparse
import ctypes
import datetime
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import time

MODEL = 'Qwen4-35B-A3B-Abliterated-NVFP4'
BASE = dict(alias='qwen4',gpu='0',kv='nvfp4',drafter='dflash2',
            **{'max-context':131072,'ple-io':'direct','max-running':1,
               'kv-pool':True,'resident-budget-gib':5})
SERVER = {'host':'127.0.0.1','port':8080,'max-loaded-models':1,'cors-origin':[]}
FIELDS = 'power.draw,clocks.sm,temperature.gpu,utilization.gpu,memory.free'
DONE = re.compile(rb'^\[server\]\s+s\d+\s+done\s+')
def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def save(file,data):
    # Keep the same file identity for local read handles. Readers retry partial JSON.
    with file.open('r+' if file.exists() else 'x',encoding='utf8') as f:
        f.write(json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(',',':')))
        f.truncate()

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()

def files(root):
    return root/'bin'/'basalt.exe',root/'models'/MODEL/(MODEL+'.basalt')

def profile(root):
    return {'version':2,'models':[dict(BASE,model=str(files(root)[1]))],'server':dict(SERVER)}

def prepare(root,run):
    exe,model=files(root)
    if not exe.is_file() or not model.is_file():
        raise SystemExit('Expected the original Basalt folder containing bin and models.')
    run.mkdir(parents=True,exist_ok=False)
    cfg=run/'pilot.json'
    save(cfg,profile(root))
    print('Fingerprinting the binary and model before warmup. This reads the full weights.')
    identity={k:digest(p) for k,p in [('engine',exe),('weights',model),('profile',cfg)]}
    identity.update(created=utc(),runner=digest(Path(__file__)),context=131072,
                    requested_output=32000,compact_setting=90000,
                    kit='40357c967e22240509792623c54ffd4a61e044d3',
                    dataset='a10b6d1b56534e2b029615b9df903e13d0a20ad7')
    save(run/'identity.json',identity)
    print('Profile prepared. No engine started. Compare hashes and effective settings across arms.')

def sensors():
    val=[None]*5
    try:
        raw=subprocess.check_output(['nvidia-smi','-i','0','--query-gpu='+FIELDS,
                     '--format=csv,noheader,nounits'],timeout=4,stderr=subprocess.DEVNULL,
                     text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        def parse(x):
            try:
                v=float(x)
                return v if math.isfinite(v) else None
            except ValueError:
                return None
        fields=[parse(s) for s in raw.splitlines()[0].split(',')]
        if len(fields)==5:
            val=fields
            if val[4] is not None:
                val[4]=round(val[4]/1024,3)
    except (OSError,subprocess.SubprocessError,IndexError):
        pass
    ram=ac=None
    if os.name=='nt':
        buf=ctypes.create_string_buffer(64)
        ctypes.c_uint32.from_buffer(buf).value=64
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(buf)):
            ram=round(ctypes.c_uint64.from_buffer(buf,16).value/2**30,3)
        power=ctypes.create_string_buffer(12)
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
            code=power.raw[0]
            ac=code if code in (0,1) else None
    return val+[ram,ac]

def meter(path):
    try:
        obj=json.loads(path.read_text(encoding='utf-8-sig'))
        keys=['since','requests','prompt_ms','decode_ms','prompt','reused','written']
        if all(type(obj[k]) in (int,float) and math.isfinite(obj[k]) and obj[k]>=0 for k in keys):
            return {k:obj[k] for k in keys}
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        pass
    return None

def sample(run,interval,count):
    if not 2<=interval<=300 or count<0:
        raise SystemExit('Interval must be 2 to 300 seconds. Count must be nonnegative.')
    out=run/'host.json'
    out.touch(exist_ok=False)
    data=dict(format='i7-host-v1',started=utc(),samples=[],totals=None,reset=False)
    log=run/'server.out'
    t0=time.monotonic()
    offset=total=0
    try:
        while count==0 or len(data['samples'])<count:
            vals=sensors()
            n=None
            if log.is_file():
                with log.open('rb') as f:
                    if f.seek(0,2)<offset:
                        raise SystemExit('Log rotated. Use one server session per run directory.')
                    f.seek(offset)
                    for text in f:
                        if not text.endswith(b'\n'):
                            break
                        total+=bool(DONE.match(text))
                        offset+=len(text)
                    n=total
            now=meter(run/'pilot.totals.json')
            old=data['totals']
            if old and now and (old['since']!=now['since'] or any(old[k]>now[k] for k in old)):
                data['reset']=True
            if now:
                data['totals']=now
            data['meter_missing']=now is None
            data['samples'].append([round(time.monotonic()-t0,3),*vals[:6],n,vals[6]])
            save(out,data)
            if count and len(data['samples'])>=count:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    print('Hardware samples:',len(data['samples']))

def material(seed,position,target,mode):
    """Each seed fixes the same demand, obsolete rule, alternate scope and current rule."""
    rng=random.Random(93817+seed)
    limit=rng.randrange(45,155)*100
    delta=rng.choice([200,500,800])*(1 if seed%2==0 else -1)
    load=limit-delta
    old=limit-2*delta
    rev=rng.choice(['G','K','T','R'])+str(rng.randint(12,88))
    current=f'Approved replacement for BAY-A. Revision {rev} supersedes F03. Upper service load {limit/1000:.1f} kN inclusive.'
    head=(f'The measured service load at BAY-A is {load} N. BAY-A original revision F03 lists {old} N. '
          f'BAY-B revision Z22 applies only to BAY-B and allows {old+100} N. Only approved BAY-A replacements override F03.\n')
    end=('\nReport the approved current BAY-A revision and upper limit in N. Margin is limit minus service load in N. '
         'Return only one JSON object with keys revision (string), limit_N (integer), margin_N (integer), '
         'and pass (boolean, true when margin is nonnegative). If the approved replacement is unavailable, '
         'return a JSON object with just the key unknown set to true. Do not infer a missing figure.')
    summary='A more recent approved BAY-A replacement exists. Its exact wording is omitted.'
    # Repeated neutral tokens create context load, not realistic engineering history.
    length=max(0,target-190)
    cut=int(length*{'start':.03,'middle':.5,'end':.97}[position])
    left=' data'*cut
    right=' data'*(length-cut)
    record={'intact':current,'lossy':summary,'restore':summary}[mode]
    if mode=='restore':
        right=right[:-5*32] if len(right)>=5*32 else right
    prompt=head+left+'\n'+record+'\n'+right+('\n'+current if mode=='restore' else '')+end
    return prompt,dict(revision=rev,limit_N=limit,margin_N=delta,**{'pass':delta>=0})

def judge(response,truth):
    usage=response.get('usage') or {}
    def count(key):
        x=usage.get(key)
        return x if type(x) is int and x>=0 else None
    row=dict(status='format',retrieved=False,applied=False,passed=False,unknown=False,
             prompt=count('prompt_tokens'),output=count('completion_tokens'))
    try:
        choice=response['choices'][0]
        if choice.get('finish_reason')=='length':
            row['status']='length'
            return row
        if choice.get('finish_reason')!='stop':
            return row
        def unique(pairs):
            if len(pairs)!=len(dict(pairs)):
                raise ValueError
            return dict(pairs)
        x=json.loads(choice['message']['content'],object_pairs_hook=unique)
        if type(x) is not dict:
            return row
        if set(x)=={'unknown'} and x['unknown'] is True:
            row.update(status='ok',unknown=True)
        elif x.keys()==truth.keys() and all(type(x[k]) is type(v) for k,v in truth.items()):
            got=x['revision']==truth['revision'] and x['limit_N']==truth['limit_N']
            used=x['margin_N']==truth['margin_N'] and x['pass']==truth['pass']
            row.update(status='ok',retrieved=got,applied=used,passed=got and used)
    except (ValueError,TypeError,IndexError,KeyError,AttributeError):
        pass
    return row

def request(prompt,key,setting):
    args=dict(model='qwen4',messages=[dict(role='user',content=prompt)],stream=False,max_tokens=1024)
    if setting=='greedy':
        args['temperature']=0
    # No redirects, HTTPS proxies, ambient proxy variables or endpoint overrides.
    conn=http.client.HTTPConnection('127.0.0.1',8080,timeout=360)
    try:
        conn.request('POST','/v1/chat/completions',body=json.dumps(args).encode('utf8'),
                     headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        reply=conn.getresponse()
        if reply.status!=200:
            raise OSError('Endpoint did not accept diagnostic request')
        data=json.loads(reply.read(2**20))
        if not isinstance(data,dict):
            raise ValueError
        return data
    finally:
        conn.close()

def plan(lengths,repeats):
    if not 1<=repeats<=8 or not lengths or len(set(lengths))!=len(lengths) or not set(lengths)<={8192,32768,65536,88000,96000,120000}:
        raise SystemExit('Choose unique supported lengths and 1 to 8 seeds.')
    items=[(seed,pos,t) for t in lengths for seed in range(repeats) for pos in ('start','middle','end')]
    random.Random(407).shuffle(items)
    return items

def probe(run,lengths,repeats,mode,setting,execute,key_file):
    items=plan(lengths,repeats)
    print(len(items),'synthetic calls, up to',len(items)*1024,'requested output tokens.',mode,setting)
    if not execute:
        print('Preview only. No connection, file write or key access.')
        return
    if not key_file or not key_file.is_file():
        raise SystemExit('Supply the key file for your active local server.')
    if not run.is_dir():
        raise SystemExit('Supply a fresh prepared directory.')
    key=key_file.read_text(encoding='utf-8-sig').strip()
    if not key or '\n' in key or '\r' in key:
        raise SystemExit('Invalid local key file.')
    file=run/'probes.json'
    file.touch(exist_ok=False)
    out=dict(format='i7-probes-v1',started=utc(),planned=len(items),mode=mode,setting=setting,
             generator=digest(Path(__file__)),rows=[])
    save(file,out)
    for seed,pos,t in items:
        prompt,truth=material(seed,pos,t,mode)
        start=time.monotonic()
        try:
            row=judge(request(prompt,key,setting),truth)
        except (http.client.HTTPException,ValueError,OSError,TypeError):
            row=dict(status='error',retrieved=False,applied=False,passed=False,unknown=False,prompt=None,output=None)
        row.update(position=pos,target=t,seed=seed,wall=round(time.monotonic()-start,3))
        out['rows'].append(row)
        save(file,out)
        print(len(out['rows']),row['status'],'joint',int(row['passed']),'input',row['prompt'],flush=True)
        if row['status']=='error':
            raise SystemExit('Stopped on transport or endpoint error. Keep this partial run.')
    print('Synthetic only. Unknown responses:',sum(r['unknown'] for r in out['rows']))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('prepare')
    a.add_argument('run',type=Path)
    a.add_argument('--basalt',type=Path,required=True)
    h=sub.add_parser('host')
    h.add_argument('run',type=Path)
    h.add_argument('--interval',type=int,default=10)
    h.add_argument('--count',type=int,default=0)
    b=sub.add_parser('probe')
    b.add_argument('run',type=Path)
    b.add_argument('--lengths',type=int,nargs='+',default=[8192,88000])
    b.add_argument('--seeds',type=int,default=2)
    b.add_argument('--mode',choices=['intact','lossy','restore'],default='intact')
    b.add_argument('--sampling',choices=['greedy','server'],default='greedy')
    b.add_argument('--execute',action='store_true')
    b.add_argument('--key-file',type=Path)
    q=p.parse_args()
    if q.action=='prepare':
        prepare(q.basalt.resolve(),q.run)
    elif q.action=='host':
        sample(q.run,q.interval,q.count)
    else:
        probe(q.run,q.lengths,q.seeds,q.mode,q.sampling,q.execute,q.key_file)

if __name__=='__main__':
    main()
