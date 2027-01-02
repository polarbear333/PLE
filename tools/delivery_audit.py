"""Post-run delivery evidence. Never execute or print recorded commands or paths."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import shlex

from tools.diagnose import fingerprints, pilot, read


def canonical(path):
    # The public trajectory lacks a trustworthy cwd. Do not guess or follow links.
    if (not isinstance(path,str) or not path.startswith("/") or path.startswith("//")
            or "\0" in path or ".." in PurePosixPath(path).parts):
        return None
    return str(PurePosixPath(path))


def location(path, roots):
    target = canonical(path)
    if not target:
        return "unknown"
    for r in roots:
        if target == r or r.endswith("/") and target.startswith(r):
            return "collected"
    return "outside"


def configured(kit, run, task):
    # The pinned kit hashes parsed YAML, while its runner resolves dataset HEAD.
    import yaml
    data = yaml.safe_load((kit/"eval/dev_set.yaml").read_text(encoding="utf-8"))
    raw = json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False,default=str)
    records = [r for r in data["tasks"] if r["id"]==task]
    if (sha256(raw.encode()).hexdigest()!=read(run/"export.json")["dev_set"]
            or len(records)!=1):
        raise ValueError("development manifest mismatch")
    roots = records[0]["deliverables"]
    if not roots or not all(canonical(r) for r in roots):
        raise ValueError("invalid collection locations")
    return roots,records[0]["time_limit_min"]


def reader(command, prefixes):
    for prefix,kind in prefixes.items():
        if not command.startswith(prefix):
            continue
        tail = command[len(prefix):]
        try:
            args = shlex.split(tail)
        except ValueError:
            return None
        if (len(args)==(1 if kind=="file_inspection" else 3)
                and shlex.join(args)==tail and args[0]):
            return kind,tuple(args)
    return None


def outcome(kind, content, args):
    if not isinstance(content,str):
        return "unknown"
    if kind=="write_file":
        try:
            result = json.loads(content)
        except ValueError:
            return "unknown"
        if isinstance(result,dict):
            if result.get("ok") is False:
                return "failed"
            if (result.get("ok") is True and type(result.get("size")) is int
                    and result["size"]==args.get("bytes") and not args.get("append")):
                return "confirmed"
        return "unknown"
    status,_,body = content.partition("\n")
    if not re.fullmatch(r"exit_code=-?\d+",status):
        return "unknown"
    if status!="exit_code=0":
        return "failed"
    if kind=="file_inspection":
        if re.fullmatch(r"PLE_FILE_OK [1-9]\d* (size only|JSON parse|PDF header and EOF|"
                        r"archive CRC and expected package members)\n?",body):
            return "confirmed"
    elif len(body)<=512:
        try:
            pair = json.loads(body)
            if (isinstance(pair,list) and len(pair)==2 and type(pair[0]) is str
                    and type(pair[1]) is str and Decimal(pair[0]).is_finite()):
                return "confirmed"
        except (ValueError,InvalidOperation):
            pass
    return "unknown"


def summarize(steps, roots, captured, prefixes):
    calls,results = [],defaultdict(list)
    for pos,s in enumerate(steps,1):
        step = s.get("step_id",pos)
        if type(step) is not int:
            raise ValueError("invalid step")
        calls.extend((step,c) for c in s.get("tool_calls",[]))
        for o in (s.get("observation") or {}).get("results",[]):
            results[o.get("source_call_id")].append((step,o.get("content")))
    ids = Counter(c.get("tool_call_id") for _,c in calls)
    files = {canonical("/"+path) for path in captured}
    if None in files or any(location(p,roots)!="collected" for p in files):
        raise ValueError("capture outside declared locations")
    counts,seen = Counter(),set()
    # A reader has no demonstrated mutation. Any other command may edit.
    mutations = []
    reads = []
    writes = []
    target_mentions = []
    for i,(step,c) in enumerate(calls):
        name = c.get("function_name")
        args = c.get("arguments",{})
        key = c.get("tool_call_id")
        matches = results.get(key,[])
        content = None
        if key and ids[key]==1 and len(matches)==1 and matches[0][0]>=step:
            content = matches[0][1]
        else:
            counts["uncertain_link"] += 1
        command = args.get("command","") if name=="exec" else ""
        check = reader(command,prefixes)
        if check:
            kind,parameters = check
            counts[kind] += 1
            counts["repeat"] += check in seen
            seen.add(check)
            state = outcome(kind,content,args)
            counts["read_"+state] += 1
            if state=="confirmed":
                path = canonical(parameters[0])
                counts["read_"+location(parameters[0],roots)] += 1
                counts["read_captured_path"] += path in files
                reads.append((i,step,path))
        elif name=="write_file":
            mutations.append(i)
            path = args.get("path","")
            counts["write_"+location(path,roots)] += 1
            counts["write_"+outcome(name,content,args)] += 1
            counts["script_write"] += path.endswith((".py",".sh"))
            writes.append((i,step))
        elif name!="read_file":
            mutations.append(i)
            if any(r in command for r in roots):
                target_mentions.append(step)
    last = max(mutations,default=-1)
    return dict(tool_calls=len(calls),counts=dict(counts),
                first_write=writes[0][1] if writes else None,
                last_write=writes[-1][1] if writes else None,
                calls_after_last_write=len(calls)-writes[-1][0]-1 if writes else None,
                shell_target_mentions=len(target_mentions),
                first_target_mention=next(iter(target_mentions),None),
                confirmed_with_later_possible_edit=sum(i<last for i,_,_ in reads),
                captured_paths_checked_after_possible_edits=len({
                    p for i,_,p in reads if i>last and p in files}),
                last_confirmed_read=reads[-1][1] if reads else None)


def audit(root,labels):
    result = pilot(root,labels)
    reports = {}
    for label,data in result["runs"].items():
        run = root/"runs"/label
        prefixes = fingerprints(root/"work"/label/"harness.py")
        if set(prefixes.values())!={"file_inspection","saved_json_read"}:
            raise ValueError("unrecognized frozen harness")
        reports[label] = {}
        for source in read(run/"results.json")["tasks"]:
            task = source["id"]
            row = data["tasks"][task]
            if row is None:
                reports[label][task] = None
                continue
            if not row.get("completed") or row["capture_error"]:
                raise ValueError("incomplete serving or capture evidence")
            roots,minutes = configured(root/"ple",run,task)
            trial = run/source["trial"]
            steps = read(trial/"agent/trajectory.json")["steps"]
            files = read(trial/"deliverables/capture.json")["files"]
            report = summarize(steps,roots,files,prefixes)
            report.update(files=len(files),seconds=row["seconds"],limit_minutes=minutes,
                          no_submission=row["no_submission"],score=row["score"],
                          serving_error=row["serving_error"])
            reports[label][task] = report
    return reports


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("labels",nargs="+")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    data = audit(args.root,args.labels)
    with args.out.open("x") as stream:
        json.dump(data,stream,indent=2,allow_nan=False)
