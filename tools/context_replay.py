"""Offline context replay with artificial messages. Only token counts come from the host."""
import argparse
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace as Obj
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"entry"))
import serve

# Numeric rejection counts in session order. No messages, labels or task inputs.
OBSERVED = [(n,m,131072) for n,m in (
    (111508,23984),(100270,32000),(100018,32000),(104262,32000),(112015,23984),
    (110715,23984),(101515,32000),(99936,32000),(112032,23984),(102744,32000))]
MARKER = "CURRENT-REVISION-SYNTHETIC"


def refusal(prompt,output,window):
    return (f"context window: prompt ({prompt} tokens) + max tokens ({output}) "
            f"exceeds the context ({window})")


def turns():
    # Two older records fit the same 30,000 character tool limit as the serving agent.
    messages = [dict(role="system",content="test"),dict(role="user",content="test")]
    for i in range(2):
        messages.append(dict(role="assistant",content="call"))
        messages.append(dict(role="tool",content="x"*29960+(MARKER if not i else "")))
    messages.extend([dict(role="assistant",content="last call"),dict(role="tool",content="unread")])
    return messages


async def replay(case, fit, answer=1024, mode="stream", repeated=False):
    """Simulate the short and long response boundaries on the real completion path."""
    prompt,output,window = case
    with patch.dict(os.environ,PLE_CONTEXT_FIT=str(int(fit)),PLE_POLICY="base",
                    PLE_REGISTER="0",PLE_STRICT="0",PLE_SOURCE_INDEX="off",
                    MAX_OUTPUT_TOKENS="32000",PLE_METRICS="1"):
        agent = serve.Agent(Obj(time_left=lambda:600))
        agent.responses = False
        agent.messages = turns()
        sent = []
        original = agent.estimate_prompt_tokens()
        async def endpoint(**request):
            ceiling = request[agent.token_limit]
            sent.append(ceiling)
            if len(sent)>4:
                raise AssertionError("request loop")
            current = prompt - original + agent.estimate_prompt_tokens()
            # For engines reporting an internal generation budget below the request,
            # model it as an upper bound. The real server may allocate differently.
            effective = min(output,ceiling)
            if current+effective>window or (repeated and len(sent)==2):
                diagnostic = refusal(current,effective,window)
                if mode=="http":
                    import httpx2
                    resp = httpx2.Response(400, request=httpx2.Request("POST","https://local.invalid"))
                    raise serve.openai.BadRequestError(diagnostic,response=resp,body=None)
                raise serve.StreamBadRequest(diagnostic)
            async def response():
                delta = Obj(content="fixture",tool_calls=[])
                delta.model_dump = lambda **kw: {}
                reason = "stop" if effective>=answer else "length"
                yield Obj(usage=None,choices=[Obj(delta=delta,finish_reason=reason)])
            return response()
        with patch.object(serve.client.chat.completions,"create",endpoint):
            reply = await agent.complete()
        return dict(requests=len(sent),caps=sent,retained=MARKER in agent.messages[3]["content"],
                    clipped=reply.finish=="length",fit=agent.policy.counts["context_fit_retries"],
                    timed=len(agent.timings),next_cap=agent.output_limit())


async def study():
    result = {}
    for name,amount in (("short",1024),("long",None)):
        rows = []
        totals = Counter()
        for case in OBSERVED:
            # A reply at the original effective ceiling is a worst-case stress test.
            a,b = [await replay(case,fit,amount or case[1]) for fit in (False,True)]
            rows.append(dict(off=a,on=b))
            for field in ("retained","clipped"):
                totals[field+"_gained"] += int(b[field] and not a[field])
                totals[field+"_lost"] += int(a[field] and not b[field])
                totals[field+"_tied"] += int(a[field]==b[field])
            totals["off_requests"] += a["requests"]
            totals["on_requests"] += b["requests"]
        result[name] = dict(totals=dict(totals),pairs=rows)
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    result = asyncio.run(study())
    with args.output.open("x") as stream:
        json.dump(result,stream,indent=2)
    for key,r in result.items():
        print(key,r["totals"])
