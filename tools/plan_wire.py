"""Protocol boundary for a single local PLE instance. No generic model endpoint."""
import json
import gzip
import io
import re
import time
import zlib


def valid_model(model):
    return isinstance(model,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}",model) is not None


def convert(path,body,model):
    if not valid_model(model) or body.get("model")!=model:
        raise ValueError("wrong model")
    if path=="/v1/chat/completions":
        # The pinned kit's connectivity probe is its sole direct Chat caller.
        if body.get("messages")!=[{"role":"user","content":"Reply with the word OK."}] or body.get("tools"):
            raise ValueError("not the kit connectivity probe")
        return dict(model=model,store=False,stream=True,input=body["messages"])
    if path!="/v1/responses" or body.get("stream") is not True or body.get("store") is not False:
        raise ValueError("unsupported operation")
    if set(body)-{"model","stream","store","tools","tool_choice","input","include"}:
        raise ValueError("unexpected setting")
    if not body["input"] or not isinstance(body["input"],list):
        raise ValueError("invalid input")
    allowed={"message","reasoning","function_call","function_call_output","compaction"}
    if any(i.get("type","message") not in allowed or i.get("role")=="system" for i in body["input"]):
        raise ValueError("invalid item")
    if body.get("include",[]) not in ([],["reasoning.encrypted_content"]):
        raise ValueError("unsupported include")
    for group in body.get("tools",[]):
        if group.get("type")!="namespace" or group.get("name")!="ple" or not all(
                tool.get("type")=="function" for tool in group["tools"]):
            raise ValueError("only local task functions")
    return body


def encode_result(path,body,response):
    if response.get("status")!="completed":
        raise ValueError("non-terminal")
    if path=="/v1/responses":
        event={"type":"response.completed","sequence_number":1,"response":response}
        raw="event: response.completed\ndata: "+json.dumps(event)+"\n\ndata: [DONE]\n\n"
        return "text/event-stream",raw.encode()
    text="".join(p.get("text","") for item in response["output"] if item.get("type")=="message"
                 for p in item["content"] if p.get("type")=="output_text")
    usage=response["usage"]
    return "application/json",json.dumps(dict(id="ple-probe",created=int(time.time()),model=body["model"],
            object="chat.completion",choices=[dict(index=0,finish_reason="stop",message=dict(role="assistant",content=text))],
            usage=dict(prompt_tokens=usage["input_tokens"],completion_tokens=usage["output_tokens"],
                       total_tokens=usage["input_tokens"]+usage["output_tokens"]))).encode()


class Halt(RuntimeError):
    """A redacted stop reason safe for the PLE monitor."""


class ReplyFormat(Halt):
    """A rejected reply. A manual retry can use the existing authorization."""


MAX_BYTES=48*1024*1024
_MEDIA={"text/event-stream","application/json","application/octet-stream","text/plain",
        "application/x-ndjson","application/jsonl","text/html","application/problem+json"}


def _event(event):
    if not isinstance(event,dict):
        raise ReplyFormat("Invalid event shape")
    kind=event.get("type")
    response=event.get("response")
    if not isinstance(response,dict):
        response={}
    if kind in ("response.failed","response.incomplete","error") or event.get("error") or response.get("error"):
        error=response.get("error") or event.get("error") or event
        code=error.get("code") if isinstance(error,dict) else None
        if code in ("subscription_sharing_usage_limit_exceeded","subscription_sharing_usage_unavailable",
                    "insufficient_quota","rate_limit_exceeded"):
            raise Halt("Plan usage limit or unavailability")
        if code in ("invalid_token","access_denied","subscription_sharing_user_not_eligible","invalid_api_key"):
            raise Halt("Plan authorization unavailable")
        allowed=("invalid_request_error","unsupported_parameter","invalid_value","invalid_type",
                 "unsupported_value","model_not_found","context_length_exceeded","server_error")
        label=code if code in allowed else "incomplete" if kind=="response.incomplete" else "rejected"
        param=error.get("param") if isinstance(error,dict) else None
        field=(" for "+param) if param in ("model","store","input","include","tools","tool_choice","stream") else ""
        raise ReplyFormat("Provider response "+label+field)
    if kind=="response.completed":
        if response.get("status")!="completed" or not isinstance(response.get("output"),list):
            raise ReplyFormat("Invalid terminal event")
        return response
    if not isinstance(kind,str) or not kind.startswith("response."):
        raise ReplyFormat("Unrecognized response envelope")
    return None


def _decode(data):
    try:
        return json.loads(data)
    except (ValueError,RecursionError):
        raise ReplyFormat("Malformed event JSON") from None


def _lines(source):
    size=0
    while True:
        raw=source.readline(MAX_BYTES-size+1)
        if not raw:
            return
        size+=len(raw)
        if size>MAX_BYTES:
            raise ReplyFormat("Response too large")
        line=raw.rstrip(b"\r\n")
        if size==len(raw):
            line=line.removeprefix(b"\xef\xbb\xbf")
        yield line


def read_events(lines,meta=None):
    """Require a Responses completion event, regardless of its HTTP media label."""
    if meta is None:
        meta={}
    lines=iter(_lines(lines))
    pending=[]
    framing=None
    for line in lines:
        if not line.strip() and not pending:
            continue
        if framing is None:
            if line.lstrip().startswith(b"<"):
                raise ReplyFormat("Received markup instead of model events")
            if line.lstrip().startswith(b"{"):
                framing="JSON"
            elif line.startswith((b"data:",b"event:",b":",b"id:",b"retry:")):
                framing="SSE"
            else:
                raise ReplyFormat("Unrecognized response framing")
            meta["framing"]=framing
        if framing=="JSON":
            # Some HTTP paths represent the event as JSON or NDJSON.
            # A bare response, delta or error must never release tools.
            try:
                event=json.loads(line)
            except (ValueError,RecursionError):
                event=_decode(b"\n".join([line,*lines]))
            done=_event(event)
            if done is not None:
                return done
            continue
        if line.startswith(b"data:"):
            pending.append(line[5:].removeprefix(b" "))
        elif not line:
            data=b"\n".join(pending).strip()
            pending.clear()
            if data==b"[DONE]":
                break
            if not data:
                continue
            done=_event(_decode(data))
            if done is not None:
                return done
        elif not line.startswith((b"event:",b":",b"id:",b"retry:")):
            raise ReplyFormat("Invalid event stream")
    # Some relays omit the trailing blank line after the complete final JSON.
    if pending and pending!=[b"[DONE]"]:
        done=_event(_decode(b"\n".join(pending)))
        if done is not None:
            return done
    raise ReplyFormat("Missing terminal response" if framing else "Empty response")


def read_reply(res,meta):
    """Classify only safe transport properties. Never persist provider bodies."""
    media=res.headers.get_content_type() if res.headers.get("Content-Type") else "missing"
    encoding=res.headers.get("Content-Encoding","identity").strip().lower()
    meta["media"]=media if media in _MEDIA or media=="missing" else "other"
    meta["encoding"]=encoding if encoding in ("identity","gzip","deflate") else "other"
    try:
        if media=="text/html":
            raise ReplyFormat("Received an HTML page")
        if encoding=="gzip":
            with gzip.GzipFile(fileobj=res) as decoded:
                return read_events(decoded,meta)
        if encoding=="deflate":
            compressed=res.read(MAX_BYTES+1)
            if len(compressed)>MAX_BYTES:
                raise ReplyFormat("Compressed response too large")
            decoder=zlib.decompressobj()
            raw=decoder.decompress(compressed,MAX_BYTES+1)
            if not decoder.eof or decoder.unused_data:
                raise ReplyFormat("Invalid deflate body")
            return read_events(io.BytesIO(raw),meta)
        if encoding!="identity":
            raise ReplyFormat("Unsupported content encoding")
        return read_events(res,meta)
    except (gzip.BadGzipFile,zlib.error,EOFError):
        raise ReplyFormat("Compressed data unreadable") from None
