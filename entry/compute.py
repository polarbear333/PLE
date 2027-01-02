"""Bounded communication with an isolated computation. Nothing here publishes."""
import asyncio
import ast
import base64
import json
import math
from pathlib import Path
import sys

from decision import expression


def calculate(formula):
    if not isinstance(formula,str) or len(formula) > 512:
        raise ValueError("formula length")
    number = expression(ast.parse(formula,mode="eval").body, set())({})
    if not math.isfinite(number):
        raise ValueError("nonfinite")
    return number


async def run(code, inputs, *, level="E1", timeout=15, interpreter=sys.executable):
    if level == "E1":
        return calculate(code), b""
    if level not in ("E2", "E3") or sys.platform != "linux":
        raise ValueError("unsupported backend")
    if len(code.encode()) > 128000 or sum(map(len,inputs.values()))>9_000_000:
        raise ValueError("worker input size")
    data = json.dumps({"inputs":{k:base64.b64encode(v).decode() for k,v in inputs.items()},
                       "code":code}).encode()
    env = {"OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1",
           "PYTHONDONTWRITEBYTECODE":"1"}
    proc = await asyncio.create_subprocess_exec(
        interpreter, "-I","-B",str(Path(__file__).with_name("worker.py")),level,
        cwd="/",env=env,close_fds=True,stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
    async def exchange():
        proc.stdin.write(data)
        await proc.stdin.drain()
        proc.stdin.close()
        out = bytearray()
        while chunk := await proc.stdout.read(65536):
            out.extend(chunk)
            if len(out) > 12_100_000:
                raise ValueError("worker output size")
        if await proc.wait():
            raise ValueError("worker failed or isolation unavailable")
        obj = json.loads(out)
        if type(obj) is not dict or set(obj) != {"artifact", "result"}:
            raise ValueError("unexpected worker result")
        artifact = base64.b64decode(obj["artifact"],validate=True)
        if len(artifact)>9_000_000 or len(json.dumps(obj["result"],allow_nan=False))>50000:
            raise ValueError("result size")
        return obj["result"], artifact
    try:
        return await asyncio.wait_for(exchange(), timeout)
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.communicate()
