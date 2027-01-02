"""Preview or manually run the pinned private Windows Basalt pilot in the foreground."""
import argparse
import json
from pathlib import Path
import subprocess
import i7

def validate(run,base,ref):
    profile=json.loads((run/'pilot.json').read_text(encoding='utf8'))
    identity=json.loads((run/'identity.json').read_text(encoding='utf8'))
    if profile!=i7.profile(base) or i7.digest(run/'pilot.json')!=identity.get('profile'):
        raise ValueError('Configuration differs from the prepared profile.')
    for key in ('engine','weights','runner'):
        if identity[key]!=ref[key]:
            raise ValueError('Unexpected fingerprint for '+key+'. Use a separate qualification for changed components.')
    if i7.digest(Path(i7.__file__))!=identity['runner'] or i7.digest(i7.files(base)[0])!=identity['engine']:
        raise ValueError('The diagnostic runner or engine changed after preparation.')
    if any((run/f).exists() for f in ['server.out','server.err','pilot.totals.json','probes.json']):
        raise ValueError('Run already used. Prepare a new directory.')
    return [str(i7.files(base)[0]),'serve','--config',str(run/'pilot.json'),
            '--api-key-file',str(base/'api-key.txt'),'--host','127.0.0.1','--port','8080']

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path)
    p.add_argument('--basalt',required=True,type=Path)
    p.add_argument('--reference',required=True,type=Path)
    p.add_argument('--execute',action='store_true')
    args=p.parse_args()
    base,run=args.basalt.resolve(),args.run.resolve()
    ref=json.loads(args.reference.read_text(encoding='utf8'))
    cmd=validate(run,base,ref)
    print('Prepared fingerprints and configuration match. Weight identity is from preparation.')
    if not args.execute:
        print('Preview only. No server started. Target is local loopback port 8080.')
        return
    if not (base/'api-key.txt').is_file():
        raise SystemExit('Missing local Basalt key file.')
    if i7.digest(i7.files(base)[1])!=ref['weights']:
        raise SystemExit('The weights have changed since preparation.')
    print('Starting a single local server. This terminal stays attached. Press Ctrl+C to stop after the run.',flush=True)
    with (run/'server.out').open('xb') as out,(run/'server.err').open('xb') as err:
        rc=subprocess.run(cmd,cwd=base,stdin=subprocess.DEVNULL,stdout=out,stderr=err,check=False).returncode
    raise SystemExit(rc)

if __name__=='__main__':
    main()
