"""Synthetic capability tests. Run with worker dependencies installed in the test venv."""
import asyncio
from io import BytesIO
import json
from pathlib import Path
import resource
import sys
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"entry"))
import compute

CASES = [
    ("arithmetic","result=math.sqrt(81)+float(inputs['load'])",11),
    ("vector","result=float(np.dot([2,3],[3,1]))",9),
    ("minimize","result=round(float(optimize.minimize_scalar(lambda x:(x-4)**2).x),4)",4.0),
    ("workbook","f=io.BytesIO(); b=Workbook(f,{'in_memory':True}); b.add_worksheet().write('A1',9); b.close(); artifact=f.getvalue()",None),
    ("source","artifact=b'print(42)'",None),
]
DENIALS = {
    "input file":"open('/dev/null','wb')",
    "publisher":"open('/synthetic-publisher','wb')",
    "records":"open('/synthetic-record','wb')",
    "session":"__import__('socket').socket()",
    "credentials":"open('/proc/self/environ','rb')",
    "subprocess":"__import__('os').fork()",
}


def wasi_probe():
    import wasmtime
    config=wasmtime.Config()
    config.consume_fuel=True
    engine=wasmtime.Engine(config)
    store=wasmtime.Store(engine)
    store.set_fuel(10000)
    store.set_limits(memory_size=1024*1024)
    store.set_wasi(wasmtime.WasiConfig())
    linker=wasmtime.Linker(engine)
    linker.define_wasi()
    module=wasmtime.Module(engine,'(module (func (export "area") (param i32 i32) (result i32) local.get 0 local.get 1 i32.mul) (func (export "spin") (loop br 0)))')
    funcs=linker.instantiate(store,module).exports(store)
    assert funcs["area"](store,6,7)==42
    try:
        funcs["spin"](store)
    except wasmtime.Trap:
        return {"arithmetic":True,"bounded":store.get_fuel()==0,"scientific_python":"unverified"}
    raise RuntimeError("fuel bound")


async def trusted_fixture(index):
    # A fresh, isolated-mode interpreter for the exact fixed baseline fixtures.
    # Never accept program text or project input in this path.
    program=CASES[index][1]
    setup="""import math,io,json,base64
import numpy as np
from scipy import optimize
from xlsxwriter import Workbook
inputs={'load':b'2'}
artifact=b''
result=None
"""
    code=setup+program+"\nprint(json.dumps([result,base64.b64encode(artifact).decode()]))"
    p=await asyncio.create_subprocess_exec(sys.executable,"-I","-B","-c",code,
          env={"OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"},
          stdout=asyncio.subprocess.PIPE)
    data,_=await p.communicate()
    import base64
    result,blob=json.loads(data)
    return result,base64.b64decode(blob)


async def benchmark(level="E3"):
    results={}
    for index,(name, program, expected) in enumerate(CASES):
        results[name]={}
        for label in (("base","isolated") if index%2 else ("isolated","base")):
            start=time.perf_counter()
            try:
                if label=="base":
                    result,blob=await trusted_fixture(index)
                else:
                    result, blob = await compute.run(program,{"load":b"2"},level=level)
                ok = result==expected
                if name=="workbook":
                    with zipfile.ZipFile(BytesIO(blob)) as z:
                        ok = b"<v>9</v>" in z.read("xl/worksheets/sheet1.xml")
                if name=="source":
                    ok = blob==b"print(42)"
            except Exception:
                ok=False
            results[name][label] = dict(ok=ok,seconds=time.perf_counter()-start)
    for name, operation in DENIALS.items():
        code = "try:\n "+operation+"\nexcept PermissionError:\n result='denied'\n"
        result,_ = await compute.run(code,{},level=level)
        results[name] = result=="denied"
    try:
        await compute.run("while True: pass",{},level=level,timeout=1.5)
        results["bounded"] = False
    except asyncio.TimeoutError:
        results["bounded"] = True
    results["peak_child_kib"]=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    good=[results[k] for k,_,_ in CASES if results[k]["base"]["ok"]]
    common=[row for row in good if row["isolated"]["ok"]]
    results["retention"]=len(common)/len(good) if good else None
    results["overhead"]=(sum(row["isolated"]["seconds"] for row in common)/
                         sum(row["base"]["seconds"] for row in common)-1 if common else None)
    print(json.dumps(results))
    if not all(results[name] for name in DENIALS) or not results["bounded"]:
        raise RuntimeError("permission test failed")


if __name__ == "__main__":
    if "--wasi" in sys.argv:
        print(json.dumps(wasi_probe()))
    else:
        asyncio.run(benchmark(sys.argv[1] if len(sys.argv)>1 else "E3"))
