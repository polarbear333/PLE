"""Private task-level pilot diagnostics. Read kit reports only, never print messages."""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import re
import shlex
from statistics import mean

from tools.compare_trials import checkpoint, number


def fingerprints(harness):
    """Extract literal command prefixes without executing anything in the snapshot."""
    names = {"INSPECT":"file_inspection", "READ_JSON":"saved_json_read"}
    prefixes = {}
    for node in ast.parse(harness.read_text(encoding="utf-8")).body:
        if isinstance(node,ast.Assign) and len(node.targets)==1:
            key = getattr(node.targets[0],"id",None)
            if key in names and isinstance(node.value,ast.Constant) and type(node.value.value) is str:
                prefixes[shlex.join(["python3","-I","-c",node.value.value])+" "] = names[key]
    return prefixes


def events(steps, prefixes=None):
    counts, first, last = Counter(), {}, {}
    def mark(kind, step):
        counts[kind] += 1
        first.setdefault(kind, step)
        last[kind] = step

    for i, row in enumerate(steps, 1):
        step = row.get("step_id", i)
        if type(step) is not int:
            raise ValueError("invalid step")
        for call in row.get("tool_calls", []):
            name = call.get("function_name")
            mark(name if name in ("read_file", "write_file", "exec") else "other", step)
            # A mention is a weak signal. Neither execution nor success is implied.
            args = call.get("arguments")
            command = args.get("command") if isinstance(args,dict) else None
            if isinstance(command,str):
                for prefix,kind in (prefixes or {}).items():
                    if command.startswith(prefix):
                        mark(kind,step)
                if "load_workbook" in command:
                    mark("workbook_read_mention", step)
                    if "register" in command.lower():
                        mark("workbook_register_mention", step)
        for obs in (row.get("observation") or {}).get("results", []):
            text = obs.get("content")
            if not isinstance(text, str):
                continue
            code = re.search(r'exit[_ ]code["\s:=]+(\d+)', text, re.I)
            if code and int(code[1]):
                mark("nonzero_exit_marker", step)
            if "Traceback (most recent call last)" in text:
                mark("traceback_marker", step)
                if code and not int(code[1]):
                    mark("traceback_with_zero_exit", step)
            if re.search(r"timed out|TimeoutError", text, re.I):
                mark("timeout_marker", step)
    return {k: dict(n=n, first=first[k], last=last[k]) for k, n in counts.items()}


def coverage(metrics):
    """Infer counts only for a disjoint, exhaustive scenario partition with known p."""
    groups = metrics.get("scenarios")
    if not isinstance(groups, dict) or not groups:
        return None
    failed, missing, totals = [], [], []
    for sc in groups.values():
        if not isinstance(sc, dict):
            return None
        f, m, p = (sc.get(k) for k in ("failed", "unregistered", "p"))
        if not (isinstance(f, list) and isinstance(m, list) and number(p) and p < 1
                and all(isinstance(v, str) for v in f+m)
                and len(set(f+m)) == len(f+m) > 0):
            return None
        n = (len(f)+len(m))/(1-p)
        if not isclose(n, round(n), abs_tol=1e-6):
            return None
        failed.append(set(f))
        missing.append(set(m))
        totals.append(round(n))
    if len(set(totals)) != 1:
        return None
    n = sum(totals)
    f, m = sum(map(len, failed)), sum(map(len, missing))
    return dict(scenarios=len(groups), inferred_total=n, inferred_credited=n-f-m,
                failed=f, unregistered=m, failed_in_every_scenario=len(set.intersection(*failed)),
                unregistered_in_every_scenario=len(set.intersection(*missing)))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def serving_error(path):
    """Protocol completion can mask an error after streaming a partial response."""
    if not path.is_file():
        return "missing_log"
    categories = {"BadRequestError","InternalServerError","APIConnectionError",
                  "APITimeoutError","RateLimitError","StreamBadRequest","StreamCut"}
    for line in path.read_text(encoding="utf-8",errors="replace").splitlines():
        if line=="PLE_MODEL_INTERRUPTED":
            return "model_interrupted"
        if line.startswith("harness error:"):
            kind = line.removeprefix("harness error: RuntimeError: ")
            return kind if kind in categories else "other"
    return None


def serving_log(root, row):
    rel = Path(row["trial"])
    trial = (root / rel).resolve()
    if (rel.is_absolute() or ".." in rel.parts or not trial.is_relative_to(root.resolve()) or
            rel.parts[1:3] != ("jobs","dev") or not rel.name.startswith(row["id"]+"__")):
        raise ValueError("expected matching public development trial")
    return trial / "agent/serve.log"


def describe(root, row, prefixes=None):
    if not row["measured"]:
        return None
    out = dict(score=row["score"], seconds=row.get("seconds"),
               tokens={k: (row.get("tokens") or {}).get(k) for k in ("input","cache","output")})
    if row.get("kind") != "ok":
        return dict(out, nonstandard_outcome=True)
    rel = Path(row["trial"])
    log = serving_log(root,row)
    trial = log.parent.parent
    paper = trial / "verifier/paper_score.json"
    scoring = read(paper) if paper.is_file() else {}
    if paper.is_file() and not isclose(scoring["reward"], row["score"], abs_tol=1e-6):
        raise ValueError("different kit score and paper reward")
    m = read(trial / "verifier/metrics.json")
    result = read(trial / "result.json")
    meta = result["agent_result"].get("metadata") or {}
    capture = read(trial / "deliverables/capture.json")
    # Missing evidence and a completed, graded empty capture are different outcomes.
    empty = (m.get("exec_status")=="ERR_NO_SUBMISSION" and m.get("valid")==0
             and scoring.get("reward")==row["score"]==0 and scoring.get("items")==0
             and capture.get("files")=={} and capture.get("error") is None
             and capture.get("skipped")==[] and capture.get("deleted")==[])
    limits = (root / rel.parts[0] / "task-limits.yaml").read_bytes()
    # Exclude only the ephemeral kit label.
    limits = re.sub(rb"(?m)^\s*plebench\.run: [0-9a-f]+\s*$", b"", limits)
    out.update(limits_digest=sha256(limits).hexdigest(), captured=len(capture["files"]),
               task_checksum=result.get("task_checksum"), no_submission=empty,
               serving_error=serving_error(log),
               capture_error=bool(capture.get("error")), completed=meta.get("serve_status")=="completed",
               requests=meta.get("serve_requests"),
               events=events(read(trial/"agent/trajectory.json")["steps"],prefixes),
               coverage=coverage(m))
    for source, keys in [(m, ("parse_ok","hard_rate","mean_p","objective_paid")),
                         (m.get("register") or {}, ("precision","recall_hard","recall_all","rows_filed","wrong_rows"))]:
        if isinstance(source, dict):
            out.update({k:source[k] for k in keys if type(source.get(k)) in (bool,int,float)})
    return out


def pilot(root, labels):
    if not labels or len(set(labels)) != len(labels):
        raise ValueError("distinct run labels required")
    runs, index, common, frozen = {}, {}, {}, {}
    requested = set()
    for label in labels:
        cond, meta, kit = checkpoint(root,label)
        policy = meta["policy"]
        if policy not in ("base","verify") or common.setdefault("conditions",cond) != cond:
            raise ValueError("incompatible controls or conditions")
        shared = {k:v for k,v in meta["sha256"].items() if k != "submission.yaml"}
        snapshot = root/"work"/label
        for name, expected in meta["sha256"].items():
            if Path(name).name!=name or sha256((snapshot/name).read_bytes()).hexdigest()!=expected:
                raise ValueError("changed snapshot")
        config = (snapshot/"submission.yaml").read_text(encoding="utf-8")
        setting = f'  PLE_POLICY: "{policy}"'
        canonical = config.replace(setting,"  PLE_POLICY: <arm>")
        if config.count(setting)!=1 or common.setdefault("config",canonical)!=canonical:
            raise ValueError("changed entry settings")
        if common.setdefault("files",shared) != shared or frozen.setdefault(policy,meta["sha256"]) != meta["sha256"]:
            raise ValueError("changed control")
        prefixes = fingerprints(snapshot/"harness.py")
        rows = {r["id"]:describe(root/"runs"/label,r,prefixes) for r in kit["tasks"]}
        requested.update(rows)
        runs[label] = dict(policy=policy, complete=kit.get("complete") is True,
                           entry_commit=meta["entry_commit"], tasks=rows)
        for task, row in rows.items():
            if row is None:
                continue
            arms = index.setdefault(task,{})
            if policy in arms:
                raise ValueError("duplicate measurement")
            arms[policy] = row
    delta = {}
    for task, arms in index.items():
        if set(arms)=={"base","verify"}:
            a,b = arms["base"], arms["verify"]
            if not a.get("limits_digest") or a["limits_digest"] != b.get("limits_digest"):
                raise ValueError("missing or inconsistent task limits")
            if not a.get("task_checksum") or a["task_checksum"]!=b.get("task_checksum"):
                raise ValueError("missing or inconsistent task checksum")
            delta[task] = 100*(b["score"]-a["score"])
    return dict(conditions=common["conditions"],runs=runs,descriptive_delta_pp=delta,
                mean_delta_pp=mean(delta.values()) if delta.keys()==requested and delta else None,
                promotion=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("labels",nargs="+")
    args = parser.parse_args()
    print(json.dumps(pilot(args.root,args.labels),indent=2,allow_nan=False))
