"""Run inside the offline serving image with no network or live task data."""
import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import serve


class Fixture:
    def __init__(self, path):
        self.workdir = path
        self.cancelled = asyncio.Event()
        self.instruction = json.dumps(dict(output="design.json",revision="B",limits={
            "load":dict(op="<=",limit=100,unit="kN")}))
        self.final_message = ""
        self.commands = 0

    def time_left(self):
        return 120

    async def exec(self, command, **kwargs):
        self.commands += 1
        # Exercise only the fixed unnamed-inode installer in a fresh directory.
        if not command.startswith("/usr/bin/python3 -I -S -c "):
            raise AssertionError("unexpected tool operation")
        p=await asyncio.create_subprocess_exec("/bin/sh","-c",command,cwd=self.workdir,
                                               stderr=asyncio.subprocess.DEVNULL)
        return {"exit_code":await p.wait()}

    async def read_file(self,path):
        return Path(path).read_bytes()


async def check(value, collision=False, cancel=False):
    with TemporaryDirectory() as d:
        path=Path(d)/"design.json"
        if collision:
            path.write_bytes(b"original")
        session=Fixture(d)
        code="artifact=json.dumps({'load':int(np.dot([2],[%s]))}).encode()" % value
        responses=[{"id":"p","name":"calculate","arguments":json.dumps({"code":code})}]
        async def scripted(self, **kwargs):
            if cancel:
                session.cancelled.set()
            return SimpleNamespace(calls={0:responses.pop()} if responses else {},
                message=lambda:dict(role="assistant",content="Untrusted delivery claim"))
        with patch.object(serve.Agent,"complete",scripted):
            result=await serve.solve(session)
        assert result==session.final_message and "Untrusted" not in result
        if cancel or value>50:
            assert not path.exists() and not session.commands and "Withheld" in result
        elif collision:
            assert path.read_bytes()==b"original" and "unconfirmed" in result
        else:
            assert session.commands==1 and json.loads(path.read_bytes())=={"load":98}
            assert "Delivery confirmed" in result
        print(value,collision,cancel,result)


async def main():
    if os.environ.get("PLE_STRICT")!="1" or os.environ.get("PLE_BACKEND")!="E3":
        raise ValueError("use only the strict E3 test image")
    await check(49)
    await check(52)
    await check(49,collision=True)
    await check(49,cancel=True)


if __name__=="__main__":
    asyncio.run(main())
