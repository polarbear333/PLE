"""Create isolated PLE entries for a named pilot or final run. Default is a dry run."""
import argparse, hashlib, json, re, shlex, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'ple'
SOURCE = ROOT / 'entry'
MODELS = {'astra': 'openai/gpt-6.3-astra', 'argon': 'google-cloud/gemini-4-argon',
          'opus': 'google-cloud/claude-opus-5-5'}
POLICIES = ('base', 'memory', 'verify', 'joint', 'adaptive')
# No judge calls in this first matched pair. See research/design.md for the split.
PILOT = 'wind-diaphragm-shear,heat-rejection-life-cycle-cost'
FILES = ('serve.py','taskbridge.py','harness.py','LICENSE','NOTICE','requirements.txt',
         'submission.yaml','.gitignore','.gitattributes')

def snapshot(model, policy, dst):
    dst.mkdir(parents=True, exist_ok=False)
    for name in FILES:
        shutil.copyfile(SOURCE / name, dst / name)
    path = dst / 'submission.yaml'
    text, n = re.subn(r'^model_api: .*$', 'model_api: ' + MODELS[model], path.read_text(), flags=re.M)
    text, m = re.subn(r'^  PLE_POLICY: .*$', f'  PLE_POLICY: "{policy}"', text, flags=re.M)
    if (n,m) != (1,1): raise ValueError('Unexpected YAML layout')
    path.write_text(text)
    return {f: hashlib.sha256((dst / f).read_bytes()).hexdigest() for f in FILES}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('label', help='unique local run name')
    p.add_argument('--model', required=True, choices=MODELS)
    p.add_argument('--policy', required=True, choices=POLICIES)
    p.add_argument('--tasks', default=PILOT, help='comma-separated task IDs, or all')
    p.add_argument('--env-file', type=Path, default=ROOT/'local.env')
    p.add_argument('--final',action='store_true',help='generate official artifacts for all tasks')
    opt=p.add_mutually_exclusive_group()
    opt.add_argument('--prepare',action='store_true', help='write a local git snapshot without running the kit')
    opt.add_argument('--execute',action='store_true', help='run the kit, which may incur API charges')
    a = p.parse_args()
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,60}',a.label): p.error('Invalid label')
    if not re.fullmatch('[a-z0-9-]+(,[a-z0-9-]+)*',a.tasks): p.error('Invalid task list')
    if a.final and (a.model=='astra' or a.tasks!='all'): p.error('Final needs --tasks all and argon or opus')
    dst=ROOT/'work'/a.label
    out=ROOT/'runs'/a.label
    cfg=ROOT/'experiments'/(a.label+'.json')
    env=a.env_file.resolve()
    if any(x.exists() for x in (dst,out,cfg)): p.error('Use a fresh label to preserve existing runs')
    check=['uv','run','python','-m','kit','check',str(dst),'--env-file',str(env)]
    run=['uv','run','python','eval/run.py',str(dst),'--env-file',str(env),'--out',str(out),'--trials','1']
    if a.tasks!='all': run+=['--tasks',a.tasks]
    if not a.final: run+=['--no-export']
    print('Profile', MODELS[a.model], a.policy, '– commands from', KIT, flush=True)
    for cmd in (check,run): print(shlex.join(cmd),flush=True)
    if not (a.prepare or a.execute):
        print('Dry run. --prepare creates the snapshot only. --execute includes potentially billable calls.')
        return
    if a.execute:
        if not env.is_file() or not (KIT/'eval/run.py').is_file(): p.error('Need an env file and PLE clone')
        for exe in ('docker','uv','harbor','git'):
            if not shutil.which(exe): p.error('Missing '+exe)
        subprocess.run(['docker','info'],stdout=subprocess.DEVNULL,check=True)
    digest=snapshot(a.model,a.policy,dst)
    def git(*args):
        return subprocess.check_output(['git','-C',str(dst),*args],text=True).strip()
    git('init','-q')
    git('config','core.autocrlf','input')
    git('add','--',*FILES)
    git('commit','-qm','Snapshot '+a.label)
    cfg.parent.mkdir(exist_ok=True)
    metadata={'label':a.label,'policy':a.policy,'model_api':MODELS[a.model],
              'tasks':a.tasks,'final':a.final,'entry_commit':git('rev-parse','HEAD'),'sha256':digest}
    if (KIT/'.git').exists():
        metadata['kit_commit']=subprocess.check_output(['git','-C',str(KIT),'rev-parse','HEAD'],text=True).strip()
    cfg.write_text(json.dumps(metadata,indent=2)+'\n')
    if a.prepare:
        print('Snapshot created without model calls. Use the printed commands manually or a fresh label for --execute.')
        return
    out.parent.mkdir(exist_ok=True)
    def execute(command): subprocess.run(command,cwd=KIT,check=True)
    execute(check)
    execute(run)
    if a.final:
        git('add','--','artifacts')
        git('commit','-qm','Record dev artifacts for frozen harness')
        execute(['uv','run','python','-m','kit','artifacts',str(dst)])
        execute(check)
        print('Check the readiness summary and review this local commit before publishing:',git('rev-parse','HEAD'))

if __name__=='__main__': main()
