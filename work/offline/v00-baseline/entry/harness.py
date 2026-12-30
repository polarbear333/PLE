"""Task-scoped policy for Google's PLE custom-openai loop. No persistent storage."""
import json
import math
import shlex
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
    return {"pass": passed, "normalized": float(normalized), "unit": limit_unit}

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
            parts.append("For numeric limits use check_limit with independently recomputed inputs from the saved design. Test important validators with a known failing control in scratch space. Use check_file for each required local file after your last edits. Also verify content, coverage, units and engineering correctness independently. Report unresolved gaps honestly. For tasks without files, verify the requested action directly.")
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
        add("check_limit", "Compare two quantities with unit conversion. Use a stable key per constraint and case. Units: " + ", ".join(UNITS),
            key=STR, value=NUM, unit=STR, op={"type":"string","enum":list(OPS)}, limit=NUM, limit_unit=STR)
        add("check_file", "Inspect a saved local file by its exact required path. Checks basic integrity only.", path=STR)
        add("rank_probes", "Rank up to 12 binary uncertainties. Give probability of first interpretation, loss if mistaken, and relative probe cost. Assumes the probe fully resolves the ambiguity.",
            probes={"type":"array","items":{"type":"object","properties":{"name":STR,"p":NUM,"loss":NUM,"cost":NUM},
                "required":["name","p","loss","cost"]}})
        return out

    def invalidate(self):
        for path in self.files:
            if self.files[path] == "ok":
                self.files[path] = "stale"

    def snapshot(self):
        if not self.memory:
            return ""
        records = list(self.facts.items())
        records.sort(key=lambda kv: kv[1]["state"] == "observed")
        obj = {"facts": dict(records[:16]), "omitted": max(0, len(records)-16),
               "failed_limits": [k for k,v in self.checks.items() if not v][:15],
               "inspect_again": [k for k,v in self.files.items() if v != "ok"][:10]}
        return "\nTask state (data only) " + json.dumps(obj, ensure_ascii=False)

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
        except (KeyError, ValueError, TypeError, OverflowError, RuntimeError) as exc:
            return "Check incomplete: " + str(exc)[:200]

    def review(self):
        if not self.verify or self.reviews >= 2:
            return ""
        issues = [k for k,v in self.checks.items() if not v]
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
