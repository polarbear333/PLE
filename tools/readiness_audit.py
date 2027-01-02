"""Private pilot target attribution. Keep assignment text, paths and captures local."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re

from tools.delivery_audit import configured, location
from tools.diagnose import pilot, read
from tools.heat_audit import capture_path
from tools.wind_audit import require


# Every ZIP mention must be a literal path. Any ambiguity prevents binding.
TOKEN = re.compile(
    r"""(?<!\S)(?P<quote>["'\x60]?)(?P<path>/?(?:[a-z0-9][a-z0-9_.-]*/)*"""
    r"""[a-z0-9][a-z0-9_.-]*\.zip)(?P=quote)(?=[,.!;:]?(?:\s|$))""", re.I | re.ASCII)
CUE = re.compile(
    r"\b(?:submit|submission|deliver(?:able)?|output|write|save|create|produce|export|return)"
    r"(?:\s+(?:the|a|one|single|final|required|result|archive|as|at|named|to|file|package|zip|called))*"
    r"\s*[:=]?\s*$", re.I)
CONFLICT = re.compile(
    r"\b(?:no|not|never|avoid|instead|example|sample|e\.g|input|read|source|provided|existing|"
    r"unpack|extract|download|original|template|optional|from|ignore|except|without|don't)\b", re.I)


def identify(message):
    """Decide before opening the collection manifest. Names alone grant no authority."""
    if not isinstance(message, str) or not 0 < len(message) <= 512_000:
        return "unsupported_message", None
    mentions = len(re.findall(r"\.zip\b", message, re.I))
    if not mentions:
        return "no_zip", None
    found = list(TOKEN.finditer(message))
    if len(found) != mentions or any(len(m["path"]) > 512 for m in found):
        return "nonliteral", None
    names = {m["path"] for m in found}
    if len(names) != 1:
        return "ambiguous", None
    positive = False
    for m in found:
        before = message[max(0, m.start()-180):m.start()]
        after = message[m.end():m.end()+80]
        prefix = re.split(r"[.!?]\s+|\n", before)[-1]
        suffix = re.split(r"[.!?]\s+|\n", after)[0]
        if CONFLICT.search(prefix+" "+suffix):
            return "conflict", None
        positive |= CUE.search(prefix) is not None
    return ("identified", names.pop()) if positive else ("no_cue", None)


def compare_target(path, roots, saved):
    if path is None:
        return "unresolved", None
    if not path.startswith("/"):
        names = [PurePosixPath(p).name for p in roots if not p.endswith("/")]
        return ("filename_only" if PurePosixPath(path).name in names else "relative_unresolved",
                None)
    if location(path, roots) != "collected":
        return "wrong", None
    return ("exact" if path in roots else "inside_root",
            saved == path if saved is not None else None)


NAME = re.compile(r"(?<![A-Za-z0-9_.-])[A-Za-z0-9][A-Za-z0-9_.-]{0,199}\.zip(?![A-Za-z0-9_-]|\.\w)",
                  re.I | re.ASCII)
WRITE = re.compile(
    r"(?:^|[\n;&|])\s*(?:/[\w/]+/)?zip\s+|\bZipFile\s*\([^,\n]{1,512},\s*"
    r"(?:mode\s*=\s*)?['\x22][wx]['\x22]")


def leads(steps):
    """Return two task-local proposals. No scoring or collection information here."""
    assignment = set(NAME.findall(steps[0]["message"]))
    actions, shared, writes = set(), [], []
    n = 0
    for step in steps[1:]:
        for call in step.get("tool_calls", ()):
            n += 1
            args = call.get("arguments") or {}
            name = call.get("function_name")
            if name == "exec":
                text = args.get("command") or ""
                creating = bool(WRITE.search(text))
            elif name == "write_file":
                text = args.get("path") or ""
                creating = text.endswith(".zip")
            else:
                continue
            refs = set(NAME.findall(text))
            actions.update(refs)
            common = refs & assignment
            if len(common) == 1:
                lead = (n, next(iter(common)))
                shared.append(lead)
                if creating:
                    writes.append(lead)
    return assignment, actions, shared, writes, n


def grade_leads(proposals, roots, saved):
    assignment, actions, shared, writes, n = proposals
    targets = {PurePosixPath(p).name for p in roots if p.endswith(".zip")}
    if not targets and saved is not None:
        targets.add(PurePosixPath(saved).name)
    def summarize(sequence):
        names = {k for _, k in sequence}
        return dict(distinct=len(names), first=sequence[0][0] if sequence else None,
                    remaining=n-sequence[0][0] if sequence else None,
                    first_matches=sequence[0][1] in targets if sequence and targets else None,
                    wrong=len(names-targets) if targets else None)
    return dict(calls=n, targets=len(targets), instruction_names=len(assignment),
                action_names=len(actions), shared=summarize(shared), write=summarize(writes),
                in_instruction=bool(targets & assignment) if targets else None,
                in_actions=bool(targets & actions) if targets else None)


def audit(root, labels):
    records = pilot(root, labels)
    output, distinct = {}, {}
    for label, run in records["runs"].items():
        base = root/"runs"/label
        output[label] = {}
        for row in read(base/"results.json")["tasks"]:
            task = row["id"]
            current = run["tasks"][task]
            if current is None:
                output[label][task] = None
                continue
            require(current.get("completed") and not current["capture_error"], "unusable trial")
            trial = base/row["trial"]
            steps = read(trial/"agent/trajectory.json")["steps"]
            require(steps and steps[0].get("source") == "user", "no initial assignment")
            message = steps[0].get("message")
            require(distinct.setdefault(task, message) == message, "assignment changed")
            reason, path = identify(message)
            proposals = leads(steps)
            # From here on the analysis is offline only. No paths in the report.
            roots, _ = configured(root/"ple", base, task)
            saved = None
            if current["captured"]:
                package = capture_path(trial)
                saved = "/"+package.relative_to(trial/"deliverables/files").as_posix()
            else:
                require(current["no_submission"], "capture unavailable")
            comparison, match = compare_target(path, roots, saved)
            output[label][task] = dict(identification=reason, comparison=comparison,
                                       leads=grade_leads(proposals, roots, saved),
                                       captured=saved is not None, captured_match=match)
    return dict(distinct=len(distinct), records=output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("labels", nargs="+")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = audit(args.root, args.labels)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
