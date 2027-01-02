"""Experimental execution path. No open-ended shell, MCP, file tool or streamed claims.

The only current automatic binding is an entire governing quantitative assignment
with an explicit deliverable and limits. Arbitrary prose cannot establish coverage.
"""
import asyncio
import base64
import json
import math
import os
import re
import shlex
import sys
from decimal import Decimal
from time import monotonic

import compute
from decision import ACTIONS, frozen
from guard import Check, Requirement, Universe, digest
from harness import check_limit
from recovery import Archive


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate key")
    return d


def bind(instruction):
    # Accept the complete task statement only. Never look for embedded snippets
    # in model output, attached documents, generated files or untrusted tools.
    task = json.loads(instruction, object_pairs_hook=unique,parse_float=Decimal)
    if set(task) != {"output","limits","revision"} or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.json", task["output"]):
        raise ValueError("unsupported delivery")
    limits = task["limits"]
    if not isinstance(limits,dict) or not 1 <= len(limits) <= 128:
        raise ValueError("missing limits")
    evidence = digest(instruction.encode())
    req = []
    for key, rule in limits.items():
        if (not isinstance(rule,dict) or set(rule) != {"unit","op","limit"}
                or not isinstance(task["revision"],str)):
            raise ValueError("unbound rule")
        check_limit(rule["limit"],rule["unit"],rule["op"],rule["limit"],rule["unit"])
        # No independent consequence determination in this generic binder.
        # Treat each unresolved quantity as a potential critical hazard.
        req.append(Requirement(key,True,evidence,task["revision"],task["output"],
                               rule["unit"],hazard=True))
    world = Universe(tuple(req),complete=True)

    def verify(raw, current):
        if current != world:
            raise ValueError("source changed")
        values = json.loads(raw, object_pairs_hook=unique,parse_float=Decimal)
        if not isinstance(values,dict) or set(values)-set(limits):
            raise ValueError("unknown field")
        out = {}
        for k, v in values.items():
            rule = limits[k]
            result = check_limit(v,rule["unit"],rule["op"],rule["limit"],rule["unit"])
            out[k] = Check("pass" if result["pass"] else "fail",None,evidence)
        return out, 0
    return task["output"], world, verify


# Linux O_TMPFILE leaves no draft name under a collected root. Linking an
# anonymous inode is atomic and fails if any destination already exists.
INSTALL = """import os,sys,base64
d=os.open('.',os.O_RDONLY|os.O_DIRECTORY)
fd=os.open('.',os.O_WRONLY|os.O_TMPFILE,0o600,dir_fd=d)
data=base64.b64decode(sys.argv[2],validate=True)
if os.write(fd,data)!=len(data): raise IOError('short write')
os.fsync(fd)
os.link('/proc/self/fd/'+str(fd),sys.argv[1],dst_dir_fd=d,follow_symlinks=True)
"""


def installation(name, data):
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}",name)
            or not 0 < len(data) <= 64000):
        raise ValueError("unsupported destination or size")
    return shlex.join(["/usr/bin/python3","-I","-S","-c",INSTALL,name,
                       base64.b64encode(data).decode("ascii")])


async def publish(session, name, data):
    result = await session.exec(installation(name,data),timeout_sec=10)
    if result["exit_code"] or result.get("timed_out"):
        return None
    return await session.read_file(os.path.join(session.workdir,name))


def state(archive, left, attempts, fresh):
    v = archive.current
    checks = v.version.checks if v else ()
    best = max(map(archive.score, archive.choices()),default=-math.inf)
    return dict(left=left, attempts=attempts, candidate=bool(v),
        regressed=bool(v and best>archive.score(v)), saved=len(archive.choices()),
        progress=fresh, failed=sum(c.state=="fail" for c in checks),
        stale=sum(c.state=="stale" for c in checks), feasible=bool(v and archive.world.feasible(v.version)),
        conflicts=sum(c.state=="conflict" for c in checks), missing=sum(c.state=="unknown" for c in checks),
        branch=len(archive.partial), cost=archive.revalidations)


async def run_strict(agent, tool, endpoint_errors=()):
    session = agent.session
    session.final_message = "Withheld. No verified task binding."
    try:
        name, world, verify = bind(session.instruction)
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return session.final_message
    controller = frozen()
    archive = Archive(world, verify, controller, os.environ.get("PLE_RECOVERY","provisional"))
    backend = os.environ.get("PLE_BACKEND","E1")
    agent.finish_margin = 30
    def left():
        remaining = session.time_left()
        return 21600 if remaining is None else max(0,remaining)
    agent.tools = [tool("stage","Propose a complete JSON object of numeric values.",["text"],
                       text={"type":"string"}),
                   tool("calculate","Use arithmetic or a supported isolated program.",["code"],
                        code={"type":"string"})]
    agent.messages = [dict(role="system", content=(
        "Solve the given quantitative assignment. Use stage for an entire artifact. "
        "Only the fixed verifier may deliver. Do not claim delivery. "
        + ("calculate accepts a numeric expression with + - *." if backend=="E1" else
           "calculate runs isolated Python. Use result and optional bytes artifact. "
           "inputs holds approved bytes. math, io and json are available. "
           + ("np, optimize, Workbook with in_memory are loaded." if backend=="E3" else "")))),
        dict(role="user",content=session.instruction)]
    session.final_message = archive.last
    # Bound this to model calls. A verifier, protocol or publisher failure must
    # never be treated as an opportunity to publish an older checkpoint.
    interruptions = (asyncio.TimeoutError, *endpoint_errors)
    interrupted = False
    fresh = False
    for turn in range(32):
        if session.cancelled.is_set() or left() <= agent.finish_margin:
            break
        features = state(archive,left()-agent.finish_margin,turn,fresh)
        allowed = set(ACTIONS)
        if not archive.choices():
            allowed.discard("restore")
        if not fresh or archive.mode!="provisional":
            allowed.discard("checkpoint")
        if not archive.current:
            allowed.intersection_update({"solve","finish"})
        action = controller.action(features, allowed)
        if action=="finish":
            break
        if action=="checkpoint" and archive.current:
            archive.checkpoint()
            fresh = False
            continue
        if action=="restore" and archive.choices():
            archive.restore()
            fresh = False
            agent.messages.append(dict(role="user",content="Restored and rechecked. "+archive.diagnostics(archive.current)))
            continue
        if action=="check" and archive.current:
            archive.stage(archive.current.data)
            fresh = True
            continue
        if action in ("branch","abandon"):
            if action == "branch":
                archive.checkpoint()
            archive.current = None
            fresh = False
        agent.messages.append(dict(role="user",content=f"Next action {action}. "+archive.diagnostics(archive.current)))
        try:
            reply = await agent.complete(head=None,reserve=agent.finish_margin)
        except interruptions:
            interrupted = True
            break
        if not reply.calls:
            break
        agent.messages.append(reply.message())
        for call in reply.calls.values():
            if session.cancelled.is_set() or left() <= agent.finish_margin:
                break
            started = monotonic()
            try:
                args = json.loads(call["arguments"],object_pairs_hook=unique)
                if call["name"] == "stage":
                    data = args["text"].encode()
                    if not data:
                        raise ValueError("empty deliverable")
                    result = "Staged"
                elif call["name"] == "calculate":
                    inputs = {"instruction":session.instruction.encode()}
                    if archive.current:
                        inputs["candidate"] = archive.current.data
                    result, data = await compute.run(args["code"], inputs, level=backend,
                                                   timeout=min(15,left()-agent.finish_margin))
                else:
                    raise ValueError("unauthorized")
                if data:
                    if len(data)>64000:
                        raise ValueError("size")
                    archive.stage(data)
                    fresh = True
                message = str(result)[:1000]+" "+archive.diagnostics(archive.current)
            except (TypeError,AttributeError,KeyError,ValueError,ArithmeticError,TimeoutError,OSError,RecursionError):
                message = "Unsupported operation or invalid proposal."
            finally:
                agent.tool_seconds += monotonic()-started
            agent.messages.append(dict(role="tool",tool_call_id=call["id"],content=message))
        if agent.prompt_tokens > agent.compact_at() and left()>agent.finish_margin:
            try:
                await agent.compact()
            except interruptions:
                interrupted = True
                break
    if interrupted:
        print("PLE_MODEL_INTERRUPTED",file=sys.stderr,flush=True)
    async def install(data):
        session.final_message = archive.last
        return await publish(session,name,data)
    try:
        await archive.deliver(install,left,session.cancelled.is_set)
    finally:
        session.final_message = archive.last + (" Model interrupted." if interrupted else "")
    return session.final_message
