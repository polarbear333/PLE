"""Known-answer controls. Reads only disposable files it generates. No PLE data or API."""
import asyncio
import json
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'entry'))
from harness import Policy, check_limit

# The toy acceptance threshold is a dimensionless yield of at least 25 percent.
CASES = [
    ('boundary', '{"yield":25,"unit":"%"}', True),
    ('same quantity', '{"yield":0.25,"unit":"ratio"}', True),
    ('below', '{"yield":24,"unit":"%"}', False),
    ('wrong unit', '{"yield":25,"unit":"V"}', False),
    ('missing field', '{"unit":"%"}', False),
    ('malformed', '{"yield":', False),
]
async def bash(command,timeout_sec):
    p=subprocess.run(shlex.split(command),text=True,capture_output=True,timeout=timeout_sec)
    return f'exit code {p.returncode}\n{p.stdout}'

async def experiment():
    results=[]
    with TemporaryDirectory() as d:
        for name,body,truth in CASES:
            p=Path(d)/'report.json'
            p.write_text(body)
            state=Policy('verify')
            await state.call('check_file',{'path':str(p)},bash)
            parse=state.files[str(p)]=='ok'
            # Deliberately stale internal value. Reusing it would miss a corrupted export.
            shared=parse and check_limit(25,'%','>=',.25,'ratio')['pass']
            try:
                got=json.loads(p.read_text())
                reread=parse and check_limit(got['yield'],got['unit'],'>=',.25,'ratio')['pass']
            except (KeyError,ValueError):
                reread=False
            results.append((name,truth,shared,reread))
    return results

if __name__=='__main__':
    print('SYNTHETIC ONLY   | expected | stale value | reread')
    for name,truth,a,b in asyncio.run(experiment()):
        print(f'{name:18} {str(truth):10} {str(a):13} {b}')
