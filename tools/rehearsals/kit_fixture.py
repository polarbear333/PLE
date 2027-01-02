"""One-off compatibility test. Only the kit's own synthetic smoke environment."""
import subprocess,json,re,sys,uuid
stage=sys.argv[1]
src="""
from tools import plan_lab as q
import os, time
os.umask(0o077)
q.require_lab()
label='mock-'+str(time.time_ns())[-10:]
a=q.freeze('offline-fixture',label)
launch=q.launch
def test(server,cmd,log,label,part,timeout):
    if part!='check':
        raise SystemExit(0)
    launch(server,cmd,log,label,part,min(timeout,420))
q.launch=test
q.execute([a[6]],'offline-fixture')
"""
p=subprocess.Popen(["wsl.exe","--cd",stage,"--exec","./.venv/bin/python","-B","-c",src],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
def reply(d):
    req=d['input']
    calls=[i['name'] for i in req if i.get('type')=='function_call']
    names=[f['name'] for grp in d.get('tools',[]) for f in grp['tools']]
    head=' '.join(i.get('content','') for i in req if i.get('role')=='user')
    a=''
    text='done'
    if not names: text='OK'
    elif 'write_file' in calls: pass
    elif 'hello.txt' in head: a='write_file'; args=dict(path='hello.txt',content='HELLO\n')
    elif 'mcp.txt' in head:
        key=re.search('MCP-[0-9A-F]{8}',str(req))
        if key: a='write_file'; args=dict(path='mcp.txt',content=key.group())
        elif any('secret_word' in n for n in names):
            a=next(n for n in names if 'secret_word' in n);args={}
        elif 'mcp_call' in names:
            a='mcp_call';args=dict(tool='secret_word',arguments={})
        else: raise ValueError(names)
    else: a='bash';args=dict(command="sleep 8")
    ident=uuid.uuid4().hex
    print('fixture',a or text,len(calls),flush=True)
    if len(calls)>5: raise ValueError(names)
    if a: out=dict(type='function_call',namespace='ple',name=a,status='completed',call_id='call_'+ident,arguments=json.dumps(args))
    else: out=dict(type='message',id='msg_'+ident,role='assistant',status='completed',content=[dict(type='output_text',text=text,annotations=[])])
    return dict(output=[out],status='completed',model='offline-fixture',id='resp_'+ident,
                usage=dict(input_tokens=100,output_tokens=10,total_tokens=110))
for b in p.stdout:
    data=json.loads(b)
    if data["event"]=="request":
        assert data["part"]=="check"
        p.stdin.write(json.dumps(dict(response=reply(data['payload']))).encode()+b'\n')
        p.stdin.flush()
    else: print(data,flush=True)
sys.exit(p.wait())
