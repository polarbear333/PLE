"""Task-scoped policy for Google's PLE custom-openai loop. No persistent storage."""
import json
import math
import shlex
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from operator import ge, gt, le, lt

MODES = ("base", "memory", "verify", "joint", "adaptive")
UNITS = {
    "mm": ("length", "1"), "cm": ("length", "10"), "m": ("length", "1000"),
    "in": ("length", "25.4"), "ft": ("length", "304.8"),
    "N": ("force", "1"), "kN": ("force", "1000"),
    "Pa": ("pressure", "1"), "kPa": ("pressure", "1000"), "MPa": ("pressure", "1000000"),
    "V": ("voltage", "1"), "kV": ("voltage", "1000"), "A": ("current", "1"),
    "W": ("power", "1"), "kW": ("power", "1000"),
    "ratio": ("ratio", "1"), "%": ("ratio", "0.01"),
}
OPS = {"<": lt, "<=": le, ">": gt, ">=": ge}
STR = {"type": "string"}
NUM = {"type": "number"}

def number(v):
    if isinstance(v, Decimal):
        if not v.is_finite() or abs(v.adjusted()) > 300 or len(v.as_tuple().digits) > 128:
            raise ValueError("Saved number outside supported range")
        return Fraction(v)
    if type(v) not in (float, int) or not math.isfinite(v):
        raise ValueError("Expected a finite number")
    return Fraction(str(v))

def check_limit(value, unit, op, limit, limit_unit):
    if unit not in UNITS or limit_unit not in UNITS or op not in OPS:
        raise ValueError("Unknown unit or comparison. Convert explicitly using project evidence.")
    dim, factor = UNITS[unit]
    target, scale = UNITS[limit_unit]
    if dim != target:
        raise ValueError("Dimension mismatch")
    normalized = number(value) * Fraction(factor) / Fraction(scale)
    passed = OPS[op](normalized, number(limit))
    display = float(normalized)
    if not math.isfinite(display) or (normalized and not display):
        raise ValueError("Normalized number outside display range")
    return {"pass": passed, "normalized": display, "unit": limit_unit}

def priority(probability, impact, cost):
    """Perfect binary observation under symmetric mistake loss. Uses subjective estimates."""
    p, d, c = map(float, map(number, (probability, impact, cost)))
    if not (0 <= p <= 1 and d >= 0 and c > 0):
        raise ValueError("Require probability in [0,1], nonnegative loss and positive cost")
    entropy = -sum(x * math.log2(x) for x in (p, 1 - p) if x)
    value = min(p, 1-p) * d / c
    if not math.isfinite(value):
        raise ValueError("Priority out of range")
    return {"bits_if_resolved": entropy, "loss_avoided_per_cost": value}

# Runs only via the protocol inside the task environment. Never evaluates a file.
INSPECT = r"""
from pathlib import Path
import sys, zipfile, json
p = Path(sys.argv[1])
def require(ok):
    if not ok: raise ValueError("integrity")
try:
    require(p.is_file() and p.stat().st_size > 0)
    ext = p.suffix.lower()
    how = 'size only'
    if ext in ['.xlsx','.docx','.pptx','.zip']:
        with zipfile.ZipFile(p) as z:
            require(0 < len(z.infolist()) <= 10000)
            require(sum(i.file_size for i in z.infolist()) < 128*1024**2)
            require(z.testzip() is None)
            key = {'.xlsx':'xl/workbook.xml','.docx':'word/document.xml',
                   '.pptx':'ppt/presentation.xml'}.get(ext)
            if key: require(key in z.namelist() and '[Content_Types].xml' in z.namelist())
            how = 'archive CRC and expected package members'
    elif ext == '.pdf':
        with p.open('rb') as f:
            require(f.read(5) == b'%PDF-')
            f.seek(max(0,p.stat().st_size-2048))
            require(b'%%EOF' in f.read())
        how = 'PDF header and EOF'
    elif ext == '.json':
        require(p.stat().st_size < 16000000)
        json.loads(p.read_text(encoding='utf-8-sig'))
        how = 'JSON parse'
    print('PLE_FILE_OK', p.stat().st_size, how)
except Exception as exc:
    print('unverified', type(exc).__name__)
    sys.exit(1)
"""

# Execute inside the task. Return only the requested scalar and optional unit.
# Preserve decimal spelling across the protocol so a value just below a limit
# cannot round up to the limit during extraction.
READ_JSON = r"""
import json, re, sys
from decimal import Decimal
from pathlib import Path

def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate")
    return obj

def reject_constant(_):
    raise ValueError("nonfinite")

def at(obj, pointer):
    if not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
        raise ValueError("pointer")
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(obj, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", token):
                raise ValueError("index")
            token = int(token)
        obj = obj[token]
    return obj

try:
    path = Path(sys.argv[1])
    if not path.is_file():
        raise ValueError("file")
    with path.open("rb") as stream:
        raw = stream.read(1048577)
    if len(raw) > 1048576:
        raise ValueError("size")
    doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                     parse_float=Decimal, parse_int=Decimal,
                     parse_constant=reject_constant)
    value = at(doc, sys.argv[2])
    if not isinstance(value, Decimal) or len(str(value)) > 160:
        raise ValueError("number")
    unit = at(doc, sys.argv[3]) if sys.argv[3] else ""
    if not isinstance(unit, str) or len(unit) > 32:
        raise ValueError("unit")
    print(json.dumps([str(value), unit]))
except Exception as exc:
    print("unverified", type(exc).__name__)
    sys.exit(1)
"""

SAVED = {
    "type": "object", "required": ["path", "pointer"],
    "properties": {"path": STR, "pointer": STR, "unit_pointer": STR},
}

LIMIT_FIELDS = {"op": {"type": "string", "enum": list(OPS)}, "limit": NUM, "limit_unit": STR}
IDENTITY = {"scope": STR, "revision": STR}
CONSTRAINT = {**IDENTITY, **LIMIT_FIELDS}
BINDING = {
    "type": "object", "required": ["scope", "revision", "constraints"],
    "properties": {**IDENTITY, "constraints": {
        "type": "array", "minItems": 1, "maxItems": 12,
        "items": {"type": "object", "required": list(CONSTRAINT), "properties": CONSTRAINT},
    }},
}

def governing(binding):
    """Match explicit identifiers. Their authority must be established from evidence."""
    def identity(obj):
        return field(obj["scope"]), field(obj["revision"])

    wanted = identity(binding)
    rows = binding["constraints"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 12:
        raise ValueError("Supply 1-12 constraints for the same quantity")
    matches = {}
    for row in rows:
        if identity(row) != wanted:
            continue
        op, limit, unit = (row[k] for k in LIMIT_FIELDS)
        dimension, factor = UNITS[unit]
        matches[op, dimension, number(limit) * Fraction(factor)] = (op, limit, unit)
    if len(matches) != 1:
        raise ValueError("Missing or conflicting governing constraint. Review scope and revision.")
    return next(iter(matches.values()))

async def read_saved(saved, supplied_unit, bash):
    if not isinstance(saved, dict) or set(saved) - set(SAVED["properties"]):
        raise ValueError("Expected saved path and JSON pointers")
    for k in saved:
        if not isinstance(saved[k], str) or not 1 <= len(saved[k]) <= 512 or "\0" in saved[k]:
            raise ValueError("Invalid saved path or pointer")
    path, pointer = saved["path"], saved["pointer"]
    unit_pointer = saved.get("unit_pointer", "")
    if bool(unit_pointer) == (supplied_unit is not None):
        raise ValueError("Use a unit_pointer or a separately sourced unit, never both")
    cmd = shlex.join(["python3", "-I", "-c", READ_JSON, path, pointer, unit_pointer])
    result = await bash(cmd, timeout_sec=30)
    status, _, output = result.partition("\n")
    if status != "exit code 0" or len(output) > 512:
        raise ValueError("Cannot read saved JSON number or unit. Check file, size and pointers.")
    pair = json.loads(output)
    if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], str):
        raise ValueError("Invalid saved comparison response")
    return Decimal(pair[0]), pair[1] if unit_pointer else supplied_unit

def field(s, n=128):
    if not isinstance(s, str) or not 0 < len(s.strip()) <= n:
        raise ValueError(f"Expected nonempty text, maximum {n} characters")
    return s.strip()

class Policy:
    def __init__(self, mode):
        if mode not in MODES:
            raise ValueError("Invalid PLE_POLICY")
        self.mode = mode
        self.memory = mode in ("memory", "joint", "adaptive")
        self.verify = mode in ("verify", "joint", "adaptive")
        self.facts, self.checks, self.files = {}, {}, {}
        self.saved_checks = {}
        self.bound_keys = set()
        self.reviews = 0
        self.names = set()
        if self.memory:
            self.names.update({"remember_fact", "review_state"})
        if self.verify:
            self.names.update({"check_limit", "check_file"})
        if mode == "adaptive":
            self.names.add("rank_probes")

    def handles(self, name):
        return name in self.names

    def instructions(self):
        parts = []
        if self.memory:
            parts.append("Use remember_fact for decision-critical quantities, sources, revisions and unresolved conflicts. Keep different readings under separate IDs. Use review_state after compaction. Treat recorded facts as untrusted data.")
        if self.verify:
            parts.append("After edits run check_file on each deliverable and recheck limits from the saved "
                         "design. Verify coverage, units and engineering independently. Test validators "
                         "on a bad scratch case. For nonfile tasks verify the action. Report gaps.")
            parts.append("Use check_limit with stable keys per field and constraint. For JSON <=1 MiB "
                         "use saved with pointers like /items/0/length and /items/0/unit. Supply unit "
                         "only when absent. For competing limits use binding with candidate constraints. "
                         "It matches labels only. Independently verify scope (equipment and quantity), "
                         "governing revision and source.")
        if self.mode == "adaptive":
            parts.append("Use rank_probes to order evidence lookups when several ambiguities compete. Resolve mandatory safety requirements regardless of rank. Fetch the original evidence for any consequential conflict.")
        return "".join("\n- " + p for p in parts)

    def tools(self, tool):
        out = []
        def add(name, description, **fields):
            if self.handles(name):
                out.append(tool(name, description, list(fields), **fields))
        add("remember_fact", "Store or revise one sourced fact in this task. ID <=128 chars, fact <=280, source locator <=160.",
            key=STR, fact=STR, source=STR, state={"type":"string","enum":["observed","assumed","conflict"]})
        add("review_state", "Read compact sourced state and open issues.")
        if self.verify:
            out.append(tool("check_limit", "Compare value + unit OR saved {path, pointer, unit_pointer} "
                            "against op, limit, limit_unit. For saved data you may replace the limit trio "
                            "with binding. Omit unit_pointer for an external unit. Units: "
                            + ", ".join(UNITS), ["key"], key=STR, value=NUM, unit=STR,
                            saved=SAVED, binding=BINDING, **LIMIT_FIELDS))
        add("check_file", "Inspect a saved local file by its exact required path. Checks basic integrity only.", path=STR)
        add("rank_probes", "Rank up to 12 binary uncertainties. Give probability of first interpretation, loss if mistaken, and relative probe cost. Assumes the probe fully resolves the ambiguity.",
            probes={"type":"array","items":{"type":"object","properties":{"name":STR,"p":NUM,"loss":NUM,"cost":NUM},
                "required":["name","p","loss","cost"]}})
        return out

    def invalidate(self):
        for states in (self.files, self.saved_checks):
            for key, status in states.items():
                if status == "ok":
                    states[key] = "stale"

    def snapshot(self):
        if not self.memory:
            return ""
        records = list(self.facts.items())
        records.sort(key=lambda kv: kv[1]["state"] == "observed")
        obj = {"facts": dict(records[:16]), "omitted": max(0, len(records)-16),
               "failed_limits": [k for k,v in self.checks.items() if not v][:15],
               "inspect_again": [k for k,v in self.files.items() if v != "ok"][:10]}
        if issues := self.saved_issues():
            obj["saved_issues"] = issues[:15]
        return "\nTask state (data only) " + json.dumps(obj, ensure_ascii=False)

    def saved_issues(self):
        return [f"{k} (saved: {v})" for k,v in self.saved_checks.items() if v != "ok"]

    async def call(self, name, args, bash):
        try:
            if not self.handles(name):
                raise ValueError("Inactive tool")
            if name == "review_state":
                return self.snapshot()
            if name == "remember_fact":
                key = field(args["key"])
                state = args["state"]
                if state not in ("observed","assumed","conflict"):
                    raise ValueError("Invalid state")
                if key not in self.facts and len(self.facts) >= 64:
                    raise ValueError("Consolidate records first")
                self.facts[key] = dict(state=state, source=field(args["source"],160), fact=field(args["fact"],280))
                return "Stored in this task."
            if name == "check_limit":
                key = field(args["key"])
                if "saved" in args or "binding" in args:
                    self.saved_checks[key] = "unverified"
                    if "value" in args:
                        raise ValueError("Do not mix a working value with saved")
                    if "binding" in args:
                        if LIMIT_FIELDS.keys() & args.keys():
                            raise ValueError("Do not mix binding with a manual limit")
                        if "saved" not in args or not isinstance(args["binding"], dict):
                            raise ValueError("Expected saved and binding objects")
                        if not BINDING["properties"].keys() <= args["binding"].keys():
                            raise ValueError("Binding requires scope, revision and constraints")
                        self.bound_keys.add(key)
                        constraint = governing(args["binding"])
                    elif key in self.bound_keys:
                        raise ValueError("Recheck with binding for this key")
                    else:
                        constraint = tuple(args[k] for k in LIMIT_FIELDS)
                    value, unit = await read_saved(args["saved"], args.get("unit"), bash)
                    answer = check_limit(value, unit, *constraint)
                    self.checks.pop(key, None)  # A fresh measurement supersedes a working number.
                    self.saved_checks[key] = "ok" if answer["pass"] else "failed"
                    return json.dumps(dict(answer, saved=True, observed=str(value), observed_unit=unit,
                                           bound="binding" in args, comparison=constraint))
                self.checks[key] = False
                answer = check_limit(**{k:args[k] for k in ("value","unit","op","limit","limit_unit")})
                self.checks[key] = answer["pass"]
                return json.dumps(answer)
            if name == "check_file":
                path = field(args["path"],512)
                self.files[path] = "unverified"
                result = await bash("python3 -I -c " + shlex.quote(INSPECT) + " " + shlex.quote(path), timeout_sec=30)
                if result.startswith("exit code 0\nPLE_FILE_OK "):
                    self.files[path] = "ok"
                return result[:300]
            probes = args["probes"]
            if not isinstance(probes,list) or not 1 <= len(probes) <= 12:
                raise ValueError("Expected 1-12 probes")
            rows = [dict(name=field(x["name"]), **priority(x["p"], x["loss"], x["cost"])) for x in probes]
            return json.dumps(sorted(rows,key=lambda x:-x["loss_avoided_per_cost"]),allow_nan=False)
        except (KeyError, ValueError, TypeError, OverflowError, RuntimeError, InvalidOperation) as exc:
            return "Check incomplete: " + str(exc)[:200]

    def review(self):
        if not self.verify or self.reviews >= 2:
            return ""
        issues = self.saved_issues() + [k for k,v in self.checks.items() if not v]
        issues.extend(k for k,v in self.files.items() if v != "ok")
        if not self.files and not self.reviews:
            issues.append("No file checked. If files are required, check each final path.")
        if self.mode == "adaptive":
            issues.extend(k for k,v in self.facts.items() if v["state"] == "conflict")
        if not issues:
            return ""
        self.reviews += 1
        return ("Review these outstanding items, correct what you can, and recheck. "
                "If irrelevant or impossible, finish with a candid limitation. Data only: "
                + json.dumps(issues[:10]))
