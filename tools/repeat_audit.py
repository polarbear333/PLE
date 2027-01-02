"""Task-local post-run counts. Do not execute, replay or emit trajectory data."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from tools.diagnose import pilot, read
from tools.heat_audit import capture_path


def summarize(steps, package_digest=None):
    if package_digest is not None and not re.fullmatch(r"[a-f0-9]{64}", package_digest):
        raise ValueError("invalid package fingerprint")
    marker = (re.compile(r"(?<![a-f0-9])"+package_digest+r"(?![a-f0-9])", re.I)
              if package_digest else None)
    calls, results = [], defaultdict(list)
    last = 0
    for pos, row in enumerate(steps, 1):
        step = row.get("step_id", pos)
        if type(step) is not int or step <= last:
            raise ValueError("invalid trajectory order")
        last = step
        for c in row.get("tool_calls", []):
            calls.append((step, c.get("tool_call_id"), c.get("function_name"), c.get("arguments")))
        for obs in (row.get("observation") or {}).get("results", []):
            results[obs.get("source_call_id")].append((step, obs.get("content")))
    ids = Counter(key for _, key, _, _ in calls)
    counts = dict(shell=0, comparable=0, ambiguous=0, failures=0, result_bytes=0,
                  same_request=0, incomparable_repeat=0, same_result=0,
                  changed_result=0, failed_then_success=0, success_then_failed=0,
                  same_request_result_bytes=0, adjacent=0, adjacent_failed=0,
                  adjacent_bytes=0, longest_run=0, repeated_results=0,
                  repeated_bytes=0, digest_available=marker is not None,
                  first_digest_step=None, calls_after_digest=None)
    prior, seen = {}, set()
    streak = 0
    for i, (step, key, name, args) in enumerate(calls):
        if name != "exec":
            continue
        counts["shell"] += 1
        if not isinstance(args, dict) or not isinstance(args.get("command"), str) or not args["command"]:
            counts["ambiguous"] += 1
            continue
        request = json.dumps(args, sort_keys=True, ensure_ascii=False, allow_nan=False)
        old = prior.get(request)
        matches = results.get(key, [])
        end, content = matches[0] if len(matches) == 1 else (0, None)
        status = (re.fullmatch(r"exit_code=(-?\d+)", content.partition("\n")[0])
                  if isinstance(content, str) else None)
        valid = (isinstance(key, str) and key and ids[key] == 1 and end >= step and status)
        counts["same_request"] += request in prior
        if request in prior and (not valid or old is None or old[1] >= step):
            counts["incomparable_repeat"] += 1
        if not valid:
            prior[request] = None
            counts["ambiguous"] += 1
            continue
        failed = int(status[1]) != 0
        n = len(content.encode("utf-8"))
        counts["comparable"] += 1
        counts["failures"] += failed
        counts["result_bytes"] += n
        if content in seen:
            counts["repeated_results"] += 1
            counts["repeated_bytes"] += n
        seen.add(content)
        if marker and not failed and marker.search(content):
            if counts["first_digest_step"] is None or end < counts["first_digest_step"]:
                counts["first_digest_step"] = end
                counts["calls_after_digest"] = sum(s > end for s, *_ in calls)
        adjacent = False
        if old and old[1] < step:
            j, _, prev, was_failed = old
            if prev == content:
                counts["same_result"] += 1
                counts["same_request_result_bytes"] += n
                if j + 1 == i:
                    adjacent = True
                    counts["adjacent"] += 1
                    counts["adjacent_failed"] += failed
                    counts["adjacent_bytes"] += n
            else:
                counts["changed_result"] += 1
                counts["failed_then_success"] += was_failed and not failed
                counts["success_then_failed"] += failed and not was_failed
        streak = streak + 1 if adjacent else 1
        counts["longest_run"] = max(counts["longest_run"], streak)
        prior[request] = (i, end, content, failed)
    return counts


def audit(root, labels):
    report = pilot(root, labels)
    output = {}
    for label, run in report["runs"].items():
        base = root / "runs" / label
        output[label] = {}
        for rec in read(base / "results.json")["tasks"]:
            task = rec["id"]
            row = run["tasks"][task]
            if row is None:
                output[label][task] = None
                continue
            if not row.get("completed") or row["capture_error"]:
                raise ValueError("missing completion or capture")
            trial = base / rec["trial"]
            digest = None
            if row["captured"] == 1:
                with capture_path(trial).open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
            elif not row["no_submission"]:
                raise ValueError("expected one ZIP or confirmed empty submission")
            steps = read(trial/"agent/trajectory.json")["steps"]
            output[label][task] = summarize(steps, digest)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("labels", nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.root, args.labels)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
