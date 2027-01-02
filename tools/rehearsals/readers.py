"""Pass local image tags as arguments. Uses only synthetic files."""
import base64, subprocess, sys
from pathlib import Path
program='import base64\nexec(base64.b64decode('+repr(base64.b64encode(Path('entry/parcel.py').read_bytes()))+'))\n'+r'''
import json, subprocess, zipfile, io, pymupdf, ezdxf
pdf=pymupdf.open()
pdf.new_page().insert_text((72,72),"Fixture")
drawing=ezdxf.new()
drawing.modelspace().add_line((0,0),(1,1))
stream=io.StringIO()
drawing.write(stream)
content={"sample.dxf":stream.getvalue(),"sample.pdf":pdf.tobytes(),"items.csv":"field,unit\n2,m"}
spec=dict(root="/tmp",path="/tmp/demo.zip",files=list(content),exact=True,rules={"items.csv":{"columns":["unit"]}})
for test,expected in [("valid","ok"),("missing","incomplete"),("bad","malformed")]:
    files=content.copy()
    if test=="missing": del files["sample.dxf"]
    if test=="bad": files["sample.pdf"]=b"bad pdf"
    with zipfile.ZipFile(spec["path"],"w") as z:
        for name,body in files.items(): z.writestr(name,body)
    result=subprocess.run(shlex.split(inspect_command(spec)),capture_output=True,text=True,check=True)
    status=parse_result('exit code 0\n'+result.stdout)
    print(test,status['status'],status['evidence'],status['issues'])
    assert status['status']==expected, status
'''
if not sys.argv[1:] or any(x.startswith("-") for x in sys.argv[1:]):
    raise SystemExit("Supply one or more local Docker image tags")
for name in sys.argv[1:]:
    print(name,flush=True)
    subprocess.run(["docker","run","--pull=never","--rm","-i","--network","none","--read-only","--tmpfs","/tmp:rw,size=64m","-e","HOME=/tmp","--entrypoint","python3",name,"-I","-B","-"],input=program,text=True,check=True)
