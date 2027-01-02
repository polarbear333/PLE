"""Synthetic artifacts only, inside throwaway containers without a network or host mounts."""
import asyncio,io,os,json,sys,subprocess,zipfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/"entry")]
from tools.plan_lab import task_spec,TASKS,DATA_DIR
from guard_repair import Guard
from general import General
import parcel
MAKE="""
import json,sys,io,zipfile,ezdxf,pymupdf,csv
from openpyxl import Workbook
from pathlib import Path
spec=json.loads(sys.argv[1])
f=Path(spec["path"])
f.parent.mkdir(parents=True,exist_ok=True)
draw=ezdxf.new()
draw.modelspace().add_line((0,0),(1,1))
content=io.StringIO()
draw.write(content)
pdf=pymupdf.open()
pdf.new_page().insert_text((72,72),"Structure check only")
dxf=content.getvalue().encode()
files={}
for name,rule in spec["rules"].items():
    suffix=Path(name).suffix
    if suffix==".xlsx":
        wb=Workbook()
        wb.remove(wb.active)
        for sheet in rule["sheets"]:
            wb.create_sheet(sheet).append(["fixture"])
        data=io.BytesIO()
        wb.save(data)
        files[name]=data.getvalue()
    elif suffix==".csv":
        handle=io.StringIO()
        csv.writer(handle).writerow(rule["columns"])
        files[name]=handle.getvalue().encode()
    elif suffix==".dxf": files[name]=dxf
    elif suffix==".pdf": files[name]=pdf.tobytes()
    elif suffix==".md": files[name]=b"Synthetic fixture only"
    else: raise ValueError()
drop=[k for k in files if k.endswith(".dxf")][-1]
(f.parent/"original.dxf").write_bytes(files.pop(drop))
with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in files.items(): z.writestr(name,raw)
"""
async def exercise(task,slug,tag):
    spec=task_spec(slug)
    inst=(DATA_DIR/slug/"instruction.md").read_text()
    cid=subprocess.check_output(["docker","run","--pull=never","--rm","-d","--network","none","--read-only","--tmpfs","/tmp:rw,size=160m","-e","HOME=/tmp","--entrypoint","python3",tag,"-I","-B","-c","import time;time.sleep(90)"],text=True).strip()
    try:
        base=["docker","exec","-i",cid]
        spec.update(root="/tmp/fixture",path="/tmp/fixture/output/synthetic.zip")
        subprocess.run(base+["python3","-I","-B","-",json.dumps(spec)],text=True,input=MAKE,check=True)
        async def bash(cmd,timeout_sec):
            p=subprocess.run(base+["bash","-c",cmd],capture_output=True,text=True,timeout=timeout_sec)
            return "exit code %s\n%s"%(p.returncode,p.stdout)
        clock=[21600]
        s=NS(instruction=inst,workdir="/filesystem",time_left=lambda:clock[0],cancelled=asyncio.Event())
        g=General(s,NS(),True,False)
        a=NS(general=g,bash=bash,session=s,finish_margin=180)
        guard=a.guard=Guard(a)
        assert guard.spec["files"]==spec["files"]
        g.path=spec["path"]
        guard.spec=spec
        clock[0]=540
        drop=[k for k in spec["files"] if k.endswith(".dxf")][-1]
        initial=parcel.parse_result(await bash(parcel.inspect_command(spec),30))
        assert initial['status']=='incomplete' and initial['issues']==['Missing member '+drop],initial['issues']
        args=json.dumps(dict(member=drop,source="/tmp/fixture/output/original.dxf",text=""))
        guard.propose=AsyncMock(return_value=dict(accounting=NS(completion_tokens=4096),
            output=[dict(type="function_call",name="repair_package",arguments=args)]))
        await g.schedule(a,True)
        guard.propose.assert_awaited_once()
        result=parcel.parse_result(await bash(parcel.inspect_command(spec),30))
        assert result['status']=='ok' and result['version']==guard.last['version'],g.stats
        assert all(result['members'][k]==v for k,v in initial['members'].items())
        print(task,drop,len(initial['members']),len(result['members']),g.stats['repair_result'],flush=True)
    finally:
        subprocess.run(["docker","stop","-t","1",cid],stdout=subprocess.DEVNULL,check=True)
if len(sys.argv)!=3 or any(x.startswith("-") for x in sys.argv[1:]):
    raise SystemExit("Supply Wind then Heat local Docker image tags")
for task,tag in zip(("Wind","Heat"),sys.argv[1:]):
    asyncio.run(exercise(task,TASKS[task],tag))
