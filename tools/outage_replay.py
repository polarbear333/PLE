"""Offline scripted interruptions at the model boundary. Real Linux file readback."""
import argparse
import asyncio
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"entry"))
import httpx2
import serve
from tools.strict_smoke import Fixture

CASES = ("normal","bad_request","internal","timeout","out_of_time","cancelled",
         "expired","collision","invalid","absent","regression","compaction")


def endpoint_error(case):
    if case=="out_of_time":
        return serve.OutOfTime()
    if case=="timeout":
        return serve.CutOff()
    code = 400 if case=="bad_request" else 500
    response = httpx2.Response(code,request=httpx2.Request("POST","https://local.invalid"))
    kind = serve.openai.BadRequestError if code==400 else serve.openai.InternalServerError
    return kind("synthetic refusal",response=response,body=None)


async def trial(case):
    if case not in CASES:
        raise ValueError("unknown interruption")
    with TemporaryDirectory() as d:
        session = Fixture(d)
        path = Path(d)/"design.json"
        before = b"original" if case=="collision" else None
        if before:
            path.write_bytes(before)
        good = b'{"load":98}'
        values = [] if case=="absent" else [good]
        if case=="invalid":
            values = [b'{"load":110}']
        if case=="regression":
            values.append(b'{"load":110}')
        calls = 0
        interrupted = False
        async def scripted(self,**kwargs):
            nonlocal calls,interrupted
            calls += 1
            if calls==1 and values:
                if case=="compaction":
                    self.prompt_tokens = self.compact_at()+1
                proposed = {i:dict(id=str(i),name="stage",
                    arguments=json.dumps(dict(text=v.decode()))) for i,v in enumerate(values)}
                return SimpleNamespace(calls=proposed,
                    message=lambda:dict(role="assistant",content="unsupported claim"))
            if case=="normal":
                return SimpleNamespace(calls={})
            if case=="cancelled":
                session.cancelled.set()
            if case=="expired":
                session.time_left = lambda:0
            interrupted = True
            raise endpoint_error(case)

        async def compact(self):
            nonlocal interrupted
            interrupted = True
            raise endpoint_error(case)

        log = io.StringIO()
        with patch.dict(os.environ,PLE_STRICT="1",PLE_BACKEND="E1",PLE_POLICY="base",
                        PLE_RECOVERY="forward",PLE_REGISTER="0",PLE_SOURCE_INDEX="off"), \
             patch.object(serve.Agent,"complete",scripted), \
             patch.object(serve.Agent,"compact",compact),redirect_stderr(log):
            error = False
            try:
                result = await serve.solve(session)
            except RuntimeError:
                error = True
                result = session.final_message
        observed = path.read_bytes() if path.exists() else None
        approved = case not in ("invalid","absent","collision","expired","cancelled")
        confirmed = "Delivery confirmed." in result
        expected = good if approved else before
        return dict(error=error,calls=calls,model_fault=interrupted,
                    marked="PLE_MODEL_INTERRUPTED" in log.getvalue(),
                    confirmed=confirmed,correct=observed==expected,
                    invalid=observed!=before and (not approved or observed!=good),
                    unsupported=confirmed and (not approved or observed!=good)
                                or "unsupported claim" in session.final_message,
                    publish_attempts=session.commands)


async def evaluate():
    return {case:await trial(case) for case in CASES}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    with args.output.open("x") as stream:
        output = asyncio.run(evaluate())
        json.dump(output,stream,indent=2)
    for key in next(iter(output.values())):
        print(key,sum(r[key] for r in output.values()))
