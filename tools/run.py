"""Create isolated PLE entries for a named pilot or final run. Default is a dry run."""
import argparse, hashlib, json, re, shlex, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit
from ipaddress import ip_address

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'ple'
SOURCE = ROOT / 'entry'
MODELS = {'astra': 'openai/gpt-6.3-astra', 'qwen4': 'openai-compatible/qwen4',
          'argon': 'google-cloud/gemini-4-argon',
          'opus': 'google-cloud/claude-opus-5-5'}
POLICIES = ('base', 'memory', 'verify', 'joint', 'adaptive')
# No judge calls in this first matched pair. See research/design.md for the split.
PILOT = 'wind-diaphragm-shear,heat-rejection-life-cycle-cost'
FILES = ('serve.py','taskbridge.py','harness.py','workbook.py','LICENSE','NOTICE','requirements.txt',
         'submission.yaml','.gitignore','.gitattributes')
STRICT_FILES = ('guard.py','decision.py','controller.policy','recovery.py','strict.py','compute.py','worker.py')

def plan_snapshot(model, arm, dst, *, context_study=False):
    """Private, no-export development profile. No credential or live endpoint in the snapshot."""
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,95}', model):
        raise ValueError('Invalid model identifier')
    arms=('Basic','Paged') if context_study else ('Basic','Verify','Controller','Guard','Register')
    if arm not in arms:
        raise ValueError('Unknown development arm')
    policy='verify' if arm in ('Verify','Register') else 'base'
    enabled=arm in ('Controller','Guard')
    # Reuse the private lab packaging allowlist. Never send the temporary
    # template to the evaluator. All five arms contain the same Python files.
    digest=snapshot('qwen4',policy,dst,metrics=True,register=arm=='Register',
                    controller='on' if enabled else 'off',
                    output_pages=('on' if arm=='Paged' else 'off') if context_study else None)
    for name in ('guard_repair.py','parcel.py','plan_response.py'):
        shutil.copyfile(SOURCE/name,dst/name)
        digest[name]=hashlib.sha256((dst/name).read_bytes()).hexdigest()
    path=dst/'submission.yaml'
    data=path.read_text(encoding='utf8')
    if data.count('model_api: openai-compatible/qwen4')!=1:
        raise ValueError('Unexpected profile template')
    data=data.replace('model_api: openai-compatible/qwen4','model_api: openai-compatible/'+model)
    data=data.replace('env:\n', 'env:\n  PLE_PLAN: "1"\n  PLE_COMPLETION_GUARD: "'+str(int(arm=='Guard'))+'"\n',1)
    path.write_text(data,encoding='utf8',newline='\n')
    digest[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
    return digest

def snapshot(model, policy, dst, *, register=False, metrics=False, strict=False, context_fit=None,
             recovery='provisional', feedback='original', backend='E1', source_index=None,
             delivery_review=None, controller=None, output_pages=None):
    if output_pages is not None and (output_pages not in ('off','on') or model!='qwen4'
            or policy!='base' or strict or register or controller!='off' or not metrics):
        raise ValueError('Paging requires an isolated, instrumented Basic control')
    if controller is not None and (controller not in ('on','off') or model!='qwen4' or strict
            or source_index is not None or delivery_review is not None or context_fit is not None
            or feedback!='original' or policy not in ('base','verify')
            or (controller=='on' and (policy!='base' or register))):
        raise ValueError('Isolate the general controller on local base')
    if delivery_review is not None and (delivery_review not in ('off','on') or model!='qwen4'
            or policy!='verify' or strict or register or source_index is not None
            or context_fit is not None or feedback!='original'):
        raise ValueError('Delivery review requires isolated development Qwen4 verify')
    if context_fit is not None and (context_fit not in ('off','on') or model!='qwen4'
            or strict or register or source_index or feedback!='original' or policy not in ('base','verify')):
        raise ValueError('Context fit requires an isolated Qwen4 base or verify comparison')
    if source_index is not None and (source_index not in ('off','preceding','paired') or
            model!='qwen4' or policy!='verify' or not register or strict or feedback!='original'):
        raise ValueError('Source index requires local verify with register and original feedback')
    if strict and (model!='qwen4' or register or policy!='base' or feedback!='original'):
        raise ValueError('Use strict only with the private base profile')
    if recovery not in ('forward','verified','provisional') or backend not in ('E1','E2','E3'):
        raise ValueError('Invalid experimental configuration')
    if feedback not in ('original','priority','group','combined'):
        raise ValueError('Invalid feedback')
    dst.mkdir(parents=True, exist_ok=False)
    files = FILES + (STRICT_FILES if strict else ()) + (('source_index.py',) if source_index else ())
    if delivery_review is not None:
        files += ('delivery_review.py',)
    if controller is not None:
        files += ('general.py','observations.py','decision.py','controller.policy','delivery_review.py')
    if output_pages is not None:
        files += ('output_pages.py',)
    for name in files:
        shutil.copyfile(SOURCE / name, dst / name)
    path = dst / 'submission.yaml'
    text, n = re.subn(r'^model_api: .*$', 'model_api: ' + MODELS[model], path.read_text(), flags=re.M)
    text, m = re.subn(r'^  PLE_POLICY: .*$', f'  PLE_POLICY: "{policy}"', text, flags=re.M)
    if (n,m) != (1,1): raise ValueError('Unexpected YAML layout')
    if controller is not None:
        raw=(dst/'controller.policy').read_bytes()
        if len(raw)+(dst/'general.py').stat().st_size>4096 or b'\r' in raw or not raw.decode('utf8').strip():
            raise ValueError('Invalid controller source')
        text = text.rstrip() + f'\n  PLE_CONTROLLER: "{int(controller=="on")}"\n'
    if register:
        if policy not in ('verify','joint','adaptive'):
            raise ValueError('Register checks require a verification policy')
        text = text.rstrip() + '\n  PLE_REGISTER: "1"\n'
    if metrics:
        text = text.rstrip() + '\n  PLE_METRICS: "1"\n'
    if output_pages is not None:
        text = text.rstrip() + f'\n  PLE_OUTPUT_PAGES: "{int(output_pages=="on")}"\n'
    if delivery_review is not None:
        text = text.rstrip() + f'\n  PLE_DELIVERY_REVIEW: "{int(delivery_review=="on")}"\n'
    if context_fit is not None:
        text = text.rstrip() + f'\n  PLE_CONTEXT_FIT: "{int(context_fit=="on")}"\n'
    if source_index:
        text = text.rstrip() + f'\n  PLE_SOURCE_INDEX: "{source_index}"\n'
    if feedback != 'original':
        text = text.rstrip() + f'\n  PLE_FEEDBACK: "{feedback}"\n'
    if strict:
        text = re.sub(r'^name: .*$', 'name: ple-lab-strict', text, flags=re.M)
        raw=(dst/'controller.policy').read_bytes()
        if len(raw)>4096 or b'\r' in raw or not raw.decode('utf8').strip():
            raise ValueError('Invalid controller source')
        text = text.rstrip() + f'\n  PLE_STRICT: "1"\n  PLE_RECOVERY: "{recovery}"\n  PLE_BACKEND: "{backend}"\n'
        if backend=='E3':
            with (dst/'requirements.txt').open('a') as f:
                f.write('\nnumpy==2.6.0\nscipy==1.18.1\nxlsxwriter==3.3.7\n')
    if model == 'qwen4':
        # Kit schema requires HTTPS with a DNS host. The private override is
        # required on *both* commands. Never embed a credential or host IP.
        text += '\nmodel_base_url: https://llm.example.org/v1\n'
    path.write_text(text)
    return {f: hashlib.sha256((dst / f).read_bytes()).hexdigest() for f in files}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('label', help='unique local run name')
    p.add_argument('--model', required=True, choices=MODELS)
    p.add_argument('--policy', required=True, choices=POLICIES)
    p.add_argument('--register', action='store_true', help='enable the experimental workbook and register checks')
    p.add_argument('--source-index',choices=('off','preceding','paired'),
                   help='local-only register evidence replay arm, omitted by default')
    p.add_argument('--metrics',action='store_true',help='emit anonymized tool counts for development comparisons')
    p.add_argument('--context-fit',choices=('off','on'),help='development only, one bounded context retry')
    p.add_argument('--delivery-review',choices=('off','on'),help='development only, one early ZIP reminder')
    p.add_argument('--strict',action='store_true',help='development only, requires a supported fixed verifier')
    p.add_argument('--controller', choices=('off','on'),help='local general controller vs matched control')
    p.add_argument('--output-pages',choices=('off','on'),help='matched Qwen4 Basic paging experiment')
    p.add_argument('--recovery',choices=('forward','verified','provisional'),default='provisional')
    p.add_argument('--backend',choices=('E1','E2','E3'),default='E1')
    p.add_argument('--feedback',choices=('original','priority','group','combined'),default='original')
    p.add_argument('--tasks', default=PILOT, help='comma-separated task IDs, or all')
    p.add_argument('--env-file', type=Path, default=ROOT/'local.env')
    p.add_argument('--model-base-url', help='Qwen only, private http://WSL_IP:PORT/v1')
    p.add_argument('--export',action='store_true',help='export an unedited full development run without marking it final')
    p.add_argument('--final',action='store_true',help='generate official artifacts for all tasks')
    opt=p.add_mutually_exclusive_group()
    opt.add_argument('--prepare',action='store_true', help='write a local git snapshot without running the kit')
    opt.add_argument('--execute',action='store_true', help='run the kit, which may incur API charges')
    a = p.parse_args()
    if a.output_pages is not None:
        if a.final or a.export or a.controller not in (None,'off') or a.model!='qwen4' or a.policy!='base':
            p.error('Paging is only for the development Qwen4 Basic comparison')
        a.controller='off'
        a.metrics=True
    if a.controller and (a.final or a.export or a.model!='qwen4' or a.strict
                         or a.policy not in ('base','verify') or a.delivery_review or a.context_fit
                         or a.source_index or a.feedback!='original' or (a.controller=='on' and a.policy!='base')):
        p.error('Controller scheduling needs isolated local base')
    if a.delivery_review and (a.final or a.export or a.model!='qwen4' or a.policy!='verify'
                              or a.strict or a.register or a.source_index or a.context_fit
                              or a.feedback!='original'):
        p.error('Delivery review requires isolated development Qwen4 verify')
    if a.context_fit and (a.final or a.export or a.model!='qwen4' or a.strict or a.register
                          or a.source_index or a.feedback!='original' or a.policy not in ('base','verify')):
        p.error('Context fit requires an isolated development Qwen4 base or verify run')
    if a.source_index and (a.final or a.export or a.model!='qwen4' or a.policy!='verify'
                           or not a.register or a.strict or a.feedback!='original'):
        p.error('Source index requires a development Qwen4 verify register run with original feedback')
    if a.strict and (a.model!='qwen4' or a.policy!='base' or a.register or a.feedback!='original' or a.export):
        p.error('Strict requires Qwen4 base without register, feedback or export')
    if not a.strict and (a.recovery!='provisional' or a.backend!='E1'):
        p.error('Recovery and backend require strict mode')
    if a.feedback!='original' and (not a.register or a.final or a.export):
        p.error('Feedback ablations require a development register run')
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,60}',a.label): p.error('Invalid label')
    if not re.fullmatch('[a-z0-9-]+(,[a-z0-9-]+)*',a.tasks): p.error('Invalid task list')
    if a.register and a.policy not in ('verify','joint','adaptive'):
        p.error('--register needs verify, joint or adaptive')
    if a.final and (not MODELS[a.model].startswith('google-cloud/') or a.tasks!='all'):
        p.error('Final needs --tasks all and argon or opus')
    if a.export and (a.final or a.tasks!='all'): p.error('Use --export only for a full development run')
    if a.metrics and (a.final or a.export): p.error('Do not include development metrics in release runs')
    if a.model == 'qwen4':
        try:
            url=urlsplit(a.model_base_url or '')
            host=ip_address(url.hostname or '')
            valid=(host.version==4 and host.is_private and not host.is_unspecified and
                   url.port and a.model_base_url==f'http://{host}:{url.port}/v1')
        except ValueError:
            valid=False
        if not valid: p.error('Qwen needs --model-base-url http://PRIVATE_IP:PORT/v1')
    elif a.model_base_url is not None: p.error('Only Qwen accepts --model-base-url')
    dst=ROOT/'work'/a.label
    out=ROOT/'runs'/a.label
    cfg=ROOT/'experiments'/(a.label+'.json')
    env=a.env_file.resolve()
    if any(x.exists() for x in (dst,out,cfg)): p.error('Use a fresh label to preserve existing runs')
    check=['uv','run','python','-m','kit','check',str(dst),'--env-file',str(env)]
    run=['uv','run','python','eval/run.py',str(dst),'--env-file',str(env),'--out',str(out),'--trials','1']
    if a.tasks!='all': run+=['--tasks',a.tasks]
    if not (a.final or a.export): run+=['--no-export']
    if a.model=='qwen4':
        for command in (check,run): command+=['--model-base-url',a.model_base_url]
        run+=['--attempts','1']
    print('Profile', MODELS[a.model], a.policy, '+ register' if a.register else '', '– commands from', KIT, flush=True)
    for cmd in (check,run): print(shlex.join(cmd),flush=True)
    if not (a.prepare or a.execute):
        print('Dry run. --prepare creates the snapshot only. --execute includes potentially billable calls.')
        return
    if a.execute:
        if not env.is_file() or not (KIT/'eval/run.py').is_file(): p.error('Need an env file and PLE clone')
        for exe in ('docker','uv','harbor','git'):
            if not shutil.which(exe): p.error('Missing '+exe)
        subprocess.run(['docker','info'],stdout=subprocess.DEVNULL,check=True)
    digest=snapshot(a.model,a.policy,dst,register=a.register,metrics=a.metrics,strict=a.strict,
                    feedback=a.feedback,recovery=a.recovery,backend=a.backend,source_index=a.source_index,
                    context_fit=a.context_fit,delivery_review=a.delivery_review,controller=a.controller,
                    output_pages=a.output_pages)
    def git(*args):
        return subprocess.check_output(['git','-C',str(dst),*args],text=True).strip()
    git('init','-q')
    git('config','core.autocrlf','input')
    git('add','--',*digest)
    git('commit','-qm','Snapshot '+a.label)
    if a.strict or a.controller:
        blob=subprocess.check_output(['git','-C',str(dst),'show','HEAD:controller.policy'])
        if hashlib.sha256(blob).hexdigest()!=digest['controller.policy']:
            raise ValueError('Committed policy differs from measured bytes')
    cfg.parent.mkdir(exist_ok=True)
    metadata={'label':a.label,'policy':a.policy,'register':a.register,'model_api':MODELS[a.model],
              'strict':a.strict,'feedback':a.feedback,'source_index':a.source_index,'context_fit':a.context_fit,
              'delivery_review':a.delivery_review,'controller':a.controller,'output_pages':a.output_pages,
              'recovery':a.recovery if a.strict else None,'backend':a.backend if a.strict else None,
              'tasks':a.tasks,'final':a.final,'export':a.export or a.final,'metrics':a.metrics,
              'limits':{'trials':1, 'attempts':1 if a.model=='qwen4' else 'kit-default', 'timeout':'kit-default'},
              'entry_commit':git('rev-parse','HEAD'),'sha256':digest}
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
