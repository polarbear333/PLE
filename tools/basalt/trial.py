"""Private WSL driver. Standard kit check, single development task and report audit."""
import argparse,contextlib,hashlib,io,ipaddress,json,os,re,secrets,shlex,shutil,subprocess,sys,threading,time
from pathlib import Path
from http.server import ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
os.umask(0o077)
ROOT=Path.cwd()
sys.path.insert(0,str(ROOT))
from tools import run,basalt_bridge as bridge,diagnose as diag
from tools.compare_trials import checkpoint

KIT='40357c967e22240509792623c54ffd4a61e044d3'
DATA='a10b6d1b56534e2b029615b9df903e13d0a20ad7'
TASKS=dict(Wind='wind-diaphragm-shear', Heat='heat-rejection-life-cycle-cost')
ARMS=dict(Paged=['base'],Base=['base'],Verify=['verify'],Controller=['base'],Register=['verify','--register'])
def read(f):
    return json.loads(f.read_text())
def checked(*args):
    return subprocess.check_output(args,text=True).strip()
def config(meta):
    common={k:v for k,v in meta['sha256'].items() if k!='submission.yaml'}
    p=ROOT/'work'/meta['label']
    yaml=(p/'submission.yaml').read_text()
    assert all(hashlib.sha256((p/name).read_bytes()).hexdigest()==v for name,v in meta['sha256'].items())
    return common, re.sub(r'^  PLE_(POLICY|CONTROLLER|REGISTER|OUTPUT_PAGES): .+\n','',yaml,flags=re.M),meta['limits']
def records(label):
    logs=list((ROOT/'runs'/label).glob('*/jobs/dev/*/agent/serve.log'))
    if len(logs)!=1:return {}
    out={};timeline=[]
    for line in logs[0].open(errors='replace'):
        tag,_,raw=line.partition(' ')
        if tag not in ('PLE7_EVENT','PLE_DURATION','PLE_TIMES','PLE_COUNTS'):continue
        try:d=json.loads(raw)
        except ValueError:continue
        if tag=='PLE7_EVENT' and type(d)==dict:
            out['progress']={k:v for k,v in d.items() if k in ('tools','checks','misses','cues','rechecks','failures','repair_steps','first_ok','first_s','passed','failed_checks','stale','decisions','inspection_ms','eligible','exact','matched_rows','clauses','claim','paged','recalls','omitted_chars','recall_chars','bypassed') and (v is None or type(v)==int)}
            values=[d.get(k) for k in ('tools','passed','failed_checks','stale','matched_rows','clauses','checks','misses','rechecks','cues')]
            if all(v is None or type(v)==int for v in values) and (not timeline or values[1:]!=timeline[-1][1:]):timeline.append(values)
        if tag=='PLE_DURATION' and isinstance(d,dict) and type(d.get('tool_seconds')) in (int,float):
            out['tool_s']=round(d['tool_seconds'],3)
        if tag=='PLE_TIMES' and isinstance(d,list) and all(type(x)==dict for x in d):
            out['client_requests']=len(d)
            if all(all(type(x.get(k)) in (float,int) for k in ('prompt_ms','predicted_ms')) for x in d):
                out['client_ms']=sum(x['prompt_ms']+x['predicted_ms'] for x in d)
        if tag=='PLE_COUNTS' and isinstance(d,dict):
            out['policy']={k:v for k,v in d.items() if k in ('recorded','unresolved','checked_clauses','matched_rows','missing_rows','omissions_repaired','omissions_introduced','review_prompts','incomplete','check_file','check_limit') and type(v)==int}
    if timeline:out['timeline']=timeline
    return out

def facts(label,task):
    cond,meta,kit=checkpoint(ROOT,label)
    assert cond['kit']==KIT and cond['dataset']==DATA and cond['judge']=='qwen4'
    assert cond['model']=='openai-compatible/qwen4' and len(kit['tasks'])==1
    row=kit['tasks'][0]
    assert row['id']==task and row['measured'] and kit.get('complete') is True
    folder=ROOT/'runs'/label
    t=diag.describe(folder,row,diag.fingerprints(ROOT/'work'/label/'harness.py'))
    r=dict(score=t['score'],wall_s=t['seconds'],tokens=t['tokens'],commit=meta['entry_commit'],dataset=DATA)
    if 'captured' not in t:return {**r,'failed':True}
    r.update(capture=t['captured']>0,files=t['captured'],failed=bool(t['serving_error'] or t['capture_error'] or not t['completed']),
             serving=bool(t['serving_error']),capture_error=bool(t['capture_error']),protocol=t['completed'],
             hard=t.get('hard_rate'),coverage=t.get('coverage'),limits=t['limits_digest'],checksum=t['task_checksum'])
    return r

def changes(baseline,label):
    def outcomes(name):
        folder=ROOT/'runs'/name
        row=read(folder/'results.json')['tasks'][0]
        f=diag.serving_log(folder,row).parent.parent/'verifier/metrics.json'
        d=read(f).get('scenarios') or {}
        if not d or not isinstance(d,dict):return None
        if not all(type(v)==dict and all(type(v.get(k))==list and all(type(x)==str for x in v[k]) for k in ('failed','unregistered')) for v in d.values()):return None
        return set(d),{(k,x):key for k,v in d.items() for key in ('failed','unregistered') for x in v[key]}
    a,b=outcomes(baseline),outcomes(label)
    if not a or not b or a[0]!=b[0]:return None
    l,r=a[1],b[1]
    return dict(new=len(r.keys()-l.keys()),cleared=len(l.keys()-r.keys()),remaining=len(l.keys()&r.keys()),changed=sum(l[k]!=r[k] for k in l.keys()&r.keys()))

class Metered(bridge.Relay):
    def send_response(self,code,message=None):
        with self.server.guard:
            self.server.counts[int(code)]+=1
        return super().send_response(code,message)

def main(a):
    if not __debug__ or not re.fullmatch(r'/var/tmp/ple-plan-lab-[\w-]+',str(ROOT)):
        raise SystemExit('Use a private staged worker')
    from tools.plan_lab import require_lab
    require_lab()
    if a.context_study and a.arm not in ('Base','Paged') or a.arm=='Paged' and not a.context_study:
        raise ValueError('Paging requires the matched context study')
    if a.ref and not re.fullmatch(r'[a-z0-9-]+',a.ref):
        raise ValueError('Invalid control label')

    assert ROOT==run.ROOT and re.fullmatch('[a-z0-9-]+',a.label)
    assert checked('git','-C','ple','rev-parse','HEAD')==KIT
    assert not checked('git','-C','ple','status','--porcelain','--untracked-files=no')
    assert all(shutil.which(exe) for exe in ('docker','uv','harbor','git','python.exe'))
    subprocess.run(['docker','info'],stdout=subprocess.DEVNULL,check=True)
    ip=ipaddress.IPv4Address(checked('ip','-4','-o','addr','show','eth0').split('inet ')[1].split('/')[0])
    assert ip.is_private and not ip.is_loopback
    env=ROOT/'work'/(a.label+'.env')
    task=TASKS[a.task]
    os.environ['HF_HUB_OFFLINE']='1'
    revisions=[p.name for p in (Path.home()/'.cache/plebench/tasks').glob('*') if (p/'.finished'/task).is_file()]
    assert revisions==[DATA], 'Expected a single pinned local task revision'
    dest=Path(checked('wslpath','-u',a.dest))
    actual=dest
    if a.build_first:
        dest=actual.parent/('prep-'+a.label)
        dest.mkdir(exist_ok=False)
    info=dict(status='Preparing snapshot')
    with ThreadingHTTPServer((str(ip),18080),Metered) as srv:
        key=secrets.token_urlsafe(32)
        srv.auth=('Bearer '+key).encode()
        srv.key_path=a.keypath
        srv.counts=Counter()
        srv.guard=threading.Lock()
        def save(**fields):
            with srv.guard:
                info.update(fields,relay=sum(srv.counts.values()),http_errors=sum(n for code,n in srv.counts.items() if code!=200))
            tmp=dest/'trial.tmp'
            tmp.write_text(json.dumps(info,allow_nan=False))
            for _ in range(20):
                try:tmp.replace(dest/'trial.json');return
                except PermissionError:time.sleep(.1)
            raise RuntimeError('monitor write failed')
        save()
        f=io.StringIO()
        sys.argv=['run.py',a.label,'--model','qwen4','--policy',*ARMS[a.arm],'--metrics','--controller','on' if a.arm=='Controller' else 'off','--tasks',task,'--env-file',str(env),'--model-base-url',f'http://{ip}:18080/v1','--prepare']
        if a.context_study:
            sys.argv+=['--output-pages','on' if a.arm=='Paged' else 'off']
        with contextlib.redirect_stdout(f):run.main()
        commands=[shlex.split(s) for s in f.getvalue().splitlines() if s.startswith("uv run python ")]
        check,trial=commands
        assert check[3:6]==['-m','kit','check'] and trial[3]=='eval/run.py' and '--no-export' in trial
        assert trial[trial.index('--tasks')+1]==task and trial[trial.index('--attempts')+1]=='1'
        meta=read(ROOT/'experiments'/(a.label+'.json'))
        frozen=config(meta)
        if a.ref:
            original=read(ROOT/'experiments'/(a.ref+'.json'))
            assert config(original)==frozen and original['tasks']==task
        if a.preview:
            save(status='Prepared');return
        if a.build_first:
            save(status='Building kit image')
            with (ROOT/'experiments'/(a.label+'.build.log')).open('xb') as log:
                subprocess.run(['uv','run','python','-',str(ROOT/'work'/a.label)],cwd=run.KIT,
                               input=Path(__file__).with_name('build_first.py').read_bytes(),
                               stdout=log,stderr=log,timeout=1500,check=True)
            save(status='Image ready')
            for _ in range(1200):
                if (dest/'abort').exists():return
                if (dest/'warmed').exists():break
                time.sleep(1)
            else:raise RuntimeError('Model startup took too long')
            dest=actual
            assert config(meta)==frozen
        with env.open('x') as h:h.write('MODEL_API_KEY='+key+'\n')
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            with (ROOT/'experiments'/(a.label+'.log')).open('xb') as log:
                def launch(command,timeout):
                    p=subprocess.Popen(command,cwd=run.KIT,stdout=log,stderr=log)
                    start=time.monotonic()
                    while p.poll() is None:
                        if time.monotonic()-start>timeout:
                            p.terminate()
                            raise RuntimeError('Kit timeout')
                        save(**records(a.label))
                        time.sleep(5)
                    save(**records(a.label))
                    if p.returncode:raise RuntimeError('Kit process ended with error')
                save(status='Kit check')
                launch(check,1200)
                if a.build_first:
                    save(status='Checking host reserve',setup_relay=info['relay'])
                    for _ in range(180):
                        if (dest/'hold').exists():raise RuntimeError('Hold before task')
                        if (dest/'release').exists():break
                        time.sleep(1)
                    else:raise RuntimeError('No release after kit check')
                save(status='Running task',setup_relay=info['relay'])
                if info['relay']:
                    for _ in range(45):
                        if (dest/'before-task.json').exists():break
                        time.sleep(1)
                launch(trial,24600)
                save(status='Auditing kit result')
                result=facts(a.label,task)
                if a.ref:
                    ref=facts(a.ref,task)
                    result['comparable']=all(ref.get(k) and ref.get(k)==result.get(k) for k in ('checksum','limits','dataset'))
                    if result['comparable']:result['changes']=changes(a.ref,a.label)
                else:result['comparable']=True
                save(status='Graded',**result)
        finally:
            env.unlink(missing_ok=True)
            srv.shutdown()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('label','task','arm','dest','keypath'):p.add_argument(arg)
    p.add_argument('--ref')
    p.add_argument('--context-study',action='store_true')
    p.add_argument('--preview',action='store_true')
    p.add_argument('--build-first',action='store_true')
    main(p.parse_args())
