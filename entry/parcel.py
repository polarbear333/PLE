"""Task-local structural checks. Only the task interpreter opens the archive."""
import json
import posixpath
import re
import shlex

_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_ZIP = re.compile(r"(?<![^\s`'\"(*:])(/?[\w./-]+\.zip)(?=$|[\s`'\"*),;:]|\.(?:\s|$))", re.I)
_CUE = re.compile(r"\b(?:write|save|submit|produce|create|package|deliver|deliverable|output|return|provide)\b", re.I)
_BIND = re.compile(r"\b([A-Za-z]\w*)\s+(?:in|∈)\s*\{([^{}\n]{1,512})\}")
_FILE = re.compile(r"(?<![\w.])([\w./{}<>-]+\.[A-Za-z][A-Za-z0-9]{1,7})(?!\w)")
_BULLET = re.compile(r"(?m)^[ \t]*\**(?:\d+[.)]|[-+*])\s+\**`?([\w./{}<>-]+\.[A-Za-z][A-Za-z0-9]{1,7})(?=[\s`*,:;]|$)")
_CLAUSE = re.compile(r"\b(?:contain(?:s|ing)?|consist(?:s|ing)? of|includ(?:e|es|ing)|with|(?:required )?(?:files|members)\s*:)(?=\b|\s|$)",re.I)
_UNCERTAIN = re.compile(r"\b(?:optional(?:ly)?|either|or|example|except|instead|may|excluding|if|unless|not|don't)\b", re.I)


def _number(text):
    val = text.lower()
    return _WORDS.index(val) if val in _WORDS else (int(val) if val.isdigit() and len(val) < 4 else None)


def _destination(text, root):
    if not root.startswith("/") or posixpath.normpath(root) != root or root.startswith("//"):
        return None, []
    found = list(_ZIP.finditer(text))
    if not found or len(found)>64 or len(found) != len(re.findall(r"\.zip\b", text, re.I)):
        return None, []
    targets = set()
    for m in found:
        name = m[1]
        if (not name.isascii() or len(name) > 512 or name.startswith(("-", "//")) or
                any(part in ("", "..", ".") for part in name.lstrip("/").split("/"))):
            return None, []
        line = re.split(r"[;\n]|[.!?]\s",text[max(0,m.start()-180):m.start()])[-1]
        if re.search(r"\b(?:input|example|source|not|avoid|instead|optional|template)\b",line,re.I):
            return None, []
        if any(line.count(q)%2 and not line.endswith(q) for q in ('"',"`")):
            return None, []
        if _CUE.search(line):
            targets.add(name)
    if not targets:
        return None, []
    path = max(targets,key=len)
    if len(targets)>1 and not path.startswith("/"):
        return None, []
    if any(x[1] != path and (x[1].startswith("/") or not path.endswith("/"+x[1])) for x in found):
        return None, []
    path = posixpath.join(root,path)
    if posixpath.commonpath((path,root)) != root or path == root:
        return None, []
    return path, found


def _details(name, desc, text):
    # Supplement the short list description only with headings naming the same file.
    for h in re.finditer(r"(?m)^#{1,6}\s+`?"+re.escape(name)+r"`?\s*$", text):
        desc += "\n" + re.split(r"(?m)^#+ ",text[h.end():],maxsplit=1)[0]
    rule = {}
    if name.lower().endswith(".xlsx"):
        counts = {_number(x) for x in re.findall(r"\b(\w+)\s+(?:work)?sheets\b", desc, re.I)} - {None}
        named = re.findall(r"\b(?:work)?sheet\s+(?:named\s+)?`([^`\n]{1,31})`",desc,re.I)
        named += re.findall(r"(?m)^\s*[-*]\s+`([^`\n]{1,31})`\s*:",desc)
        if re.search(r"(?im)^\|\s*(?:work)?sheet\s*\|",desc):
            named += re.findall(r"(?m)^\|\s*`([^`\n]{1,31})`\s*\|",desc)
        names = list(dict.fromkeys(named))
        if len(counts)>1 or (counts and len(names) != next(iter(counts))):
            rule["uncertain"] = True
        elif names:
            rule["sheets"] = names
    if name.lower().endswith(".csv"):
        header = re.search(r"\b(?:columns?|headers?)\s*:?\s*`([^`]{1,512})`",desc,re.I)
        if header:
            fields = [x.strip() for x in header[1].split(",")]
            if len(fields)>1 and all(fields):
                rule["columns"] = fields
    return rule


def _extract(text, refs):
    candidates = []
    for ref in refs:
        tail = text[ref.end():].lstrip("*`'\" ")
        if not _CLAUSE.match(tail):
            continue
        section = re.split(r"(?m)^#{1,6}\s",tail,maxsplit=1)[0]
        bullets = list(_BULLET.finditer(section))
        first = section[:bullets[0].start()] if bullets else section.split("\n\n",1)[0]
        if _UNCERTAIN.search(first) or (not bullets and re.search(r"[.!?]\s+.*?\.\w+\b",first,re.S)):
            return None
        items = bullets or list(_FILE.finditer(first))
        if not items:
            return None
        exact = bool(re.search(r"\b(?:exactly|only)\b",first,re.I))
        count = re.search(r"\b(?:exactly|only)\s+(?:these\s+)?(\w+)\s+files\b",first,re.I)
        bindings = {}
        for match in _BIND.finditer(first):
            vals = [x.strip(" \t`") for x in match[2].split(",")]
            if match[1] in bindings or not all(re.fullmatch(r"[\w-]{1,40}",x) for x in vals):
                return None
            bindings[match[1]] = vals
        rules = {}
        used = set()
        for i, item in enumerate(items):
            name = item[1]
            end = items[i+1].start() if i+1 < len(items) else (len(section) if bullets else len(first))
            desc = section[item.end():end]
            if _UNCERTAIN.search(desc.splitlines()[0][:70] if desc else "") and not bullets:
                return None
            if re.search(r"\b(?:optional(?:ly)?|either|instead|unless)\b",desc[:90],re.I):
                return None
            names = [name]
            for symbol,vals in bindings.items():
                slot = r"(?<![a-zA-Z0-9])(?:\{"+re.escape(symbol)+r"\}|"+re.escape(symbol)+r")(?![a-zA-Z0-9])"
                if re.search(slot,name):
                    used.add(symbol)
                    if len(names)*len(vals)>64:
                        return None
                    names = [re.sub(slot,v,n) for n in names for v in vals]
            if not bindings and re.search(r"(?<![A-Za-z0-9])[A-Z](?=\.)",name) and re.search(r"\b(?:each|per|for)\b",first,re.I):
                return None
            rule = _details(name,desc,text)
            for n in names:
                if (not re.fullmatch(r"[\w./-]{1,180}",n) or any(p in ("",".","..") for p in n.split("/"))
                        or n.casefold() in {k.casefold() for k in rules} or len(rules)>=64):
                    return None
                rules[n] = rule
        if set(bindings)!=used or count and _number(count[1]) != len(rules):
            return None
        candidates.append((rules,exact))
    if not candidates or any(c!=candidates[0] for c in candidates):
        return None
    return candidates[0]


def requirements(instruction, workdir):
    """Read only explicit output declarations. Never guess a missing locator."""
    spec = dict(path=None,root=workdir,files=[],exact=False,rules={})
    if not isinstance(instruction,str) or not isinstance(workdir,str) or len(instruction)>512000:
        return spec
    path,refs = _destination(instruction,workdir)
    spec["path"] = path
    if path:
        found = _extract(instruction,refs)
        if found:
            rules,spec["exact"] = found
            spec.update(files=list(rules),rules=rules)
    return spec


# This program, unlike the calling harness, runs in the task container.
# Open the destination beneath / one component at a time, refusing links and
# non-regular files. No extraction to disk or use of a file as executable code.
_READER = r"""
import csv, hashlib, io, json, os, posixpath, re, stat, sys, zipfile
from xml.etree import ElementTree as ET

M = 1024*1024
spec = json.loads(sys.argv[1])
out = dict(status="unknown",issues=[],version="",members={},unknowns=[],evidence=[])

class Unknown(Exception): pass
class Bad(Exception): pass

def require(ok):
    if not ok:
        raise Bad()

def open_target():
    p, root = spec["path"], spec["root"]
    if not (p and p.startswith("/") and root.startswith("/") and p != root
            and posixpath.commonpath((p,root)) == root and not p.startswith("//")
            and not set(p.split("/")[1:]) & {"", ".", ".."}):
        raise Unknown()
    d = os.open("/",os.O_RDONLY|os.O_DIRECTORY)
    try:
        for name in p.split("/")[1:-1]:
            child = os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY,dir_fd=d)
            os.close(d)
            d = child
        if not stat.S_ISREG(os.stat(posixpath.basename(p),dir_fd=d,follow_symlinks=False).st_mode):
            raise Unknown()
        fd = os.open(posixpath.basename(p),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=d)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise Unknown()
        return os.fdopen(fd,"rb")
    finally:
        os.close(d)

def stamp(f):
    s = os.fstat(f.fileno())
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns

def index(z,limit=128):
    infos = z.infolist()
    if len(infos)>limit or sum(i.file_size for i in infos)>128*M:
        raise Unknown()
    seen = set()
    for info in infos:
        name = info.orig_filename
        kind = stat.S_IFMT(info.external_attr >> 16)
        require(name == info.filename and name.casefold() not in seen
                and kind in (0,stat.S_IFREG,stat.S_IFDIR)
                and not re.search(r"[:\\\x00-\x1f\x7f]",name)
                and not set(name.removesuffix("/").split("/")) & {"",".",".."})
        if len(name.encode())>240 or info.flag_bits & 1:
            raise Unknown()
        seen.add(name.casefold())
    return [item for item in infos if not item.is_dir()]

def xml(z,name):
    if z.getinfo(name).file_size>8*M:
        raise Unknown()
    b = z.read(name)
    if b"\x00" in b or b"<!DOCTYPE" in b or b"<!ENTITY" in b:
        raise Unknown()
    return ET.fromstring(b)

def workbook(raw):
    S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        index(z,2048)
        require(z.testzip() is None)
        types = xml(z,"[Content_Types].xml")
        require(types.tag.endswith("}Types"))
        roots = [x for x in xml(z,"_rels/.rels") if x.get("Type")==R+"/officeDocument"]
        if len(roots)!=1 or roots[0].get("Target") not in ("xl/workbook.xml","/xl/workbook.xml"):
            raise Unknown()
        book = xml(z,"xl/workbook.xml")
        if book.tag!=S+"workbook":
            raise Unknown()
        rel = {}
        for link in xml(z,"xl/_rels/workbook.xml.rels"):
            rid = link.attrib["Id"]
            require(rid not in rel)
            if link.get("TargetMode","Internal")!="Internal":
                raise Unknown()
            rel[rid] = link
        names = []
        for sheet in book.findall(S+"sheets/"+S+"sheet"):
            name = sheet.attrib["name"]
            require(name and name.casefold() not in {n.casefold() for n in names})
            link = rel[sheet.attrib["{"+R+"}id"]]
            if link.get("Type")!=R+"/worksheet":
                raise Unknown()
            path = posixpath.join("xl",link.attrib["Target"]).lstrip("/")
            tab = xml(z,path)
            require(tab.tag==S+"worksheet" and tab.find(S+"sheetData") is not None)
            names.append(name)
        require(names)
        return names

def member(name,raw,rule):
    ext = posixpath.splitext(name)[1].lower()
    if not raw:
        raise Bad()
    if rule.get("uncertain"):
        out["unknowns"].append("Cannot bind required sheets for "+name)
    if ext==".xlsx":
        names = workbook(raw)
        for need in rule.get("sheets",[]):
            if need not in names:
                out["issues"].append("Missing sheet "+need+" in "+name)
    elif ext in (".csv",".md",".txt",".json"):
        text = raw.decode("utf-8-sig")
        require(text.strip() and "\x00" not in text)
        if ext==".csv":
            rows = csv.reader(io.StringIO(text,newline=""),strict=True)
            header = next(rows,[])
            require(any(field.strip() for field in header))
            if "columns" in rule:
                if len(header)==1 and any(c in header[0] for c in ";\t"):
                    raise Unknown()
                for col in rule["columns"]:
                    if col not in header:
                        out["issues"].append("Missing column "+col+" in "+name)
            for row in rows:
                pass
        if ext==".json":
            json.loads(text)
    elif ext==".pdf":
        require(b"%PDF-" in raw[:1024] and b"%%EOF" in raw[-2048:])
        import pymupdf
        with pymupdf.open(stream=raw,filetype="pdf") as doc:
            if doc.is_repaired or doc.needs_pass:
                raise Unknown()
            require(doc.page_count>0)
            for page in doc:
                _ = page.rect
    elif ext==".dxf":
        import ezdxf
        if raw.startswith(b"AutoCAD Binary DXF"):
            raise Unknown()
        doc = ezdxf.read(io.StringIO(raw.decode("utf-8-sig")))
        require(doc.modelspace() is not None)
    else:
        raise Unknown()

def inspect_zip(raw):
    required = spec["files"]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = index(z)
        actual = {i.filename for i in files}
        if not required:
            out["unknowns"].append("Required members unresolved")
        out["issues"].extend("Missing member "+n for n in required if n not in actual)
        if spec["exact"] and required and actual-set(required):
            out["issues"].append("Extra files in an exact member list")
        malformed = False
        checked = 0
        for item in files:
            n = item.filename
            try:
                data = z.read(item)
                out["members"][n] = hashlib.sha256(data).hexdigest()
                if n not in required:
                    continue
                member(n,data,spec["rules"].get(n,{}))
                checked += 1
            except (Bad,zipfile.BadZipFile,ET.ParseError,KeyError,json.JSONDecodeError,csv.Error):
                malformed = True
                out["issues"].append("Malformed member "+n if n in required else "Malformed member")
            except Exception:
                out["unknowns"].append("Readability unresolved for "+n if n in required else "Unreadable extra member")
        out["evidence"].append("Required files structurally read %d/%d"%(checked,len(required)))
        if malformed:
            out["status"]="malformed"
        elif out["issues"]:
            out["status"]="incomplete"
        elif not out["unknowns"]:
            out["status"]="ok"

def inspect():
    try:
        fh = open_target()
    except FileNotFoundError:
        out.update(status="missing",version="absent",issues=["Required archive absent"])
        return
    with fh:
        original = stamp(fh)
        if original[2]>128*M:
            raise Unknown()
        raw = fh.read(128*M+1)
        if len(raw)!=original[2] or original!=stamp(fh):
            raise Unknown()
    out["version"] = hashlib.sha256(raw).hexdigest()
    try:
        inspect_zip(raw)
    except (Bad,zipfile.BadZipFile):
        out.update(status="malformed",issues=["Invalid or unsafe ZIP structure"])
    except Exception:
        out.update(status="unknown",unknowns=["Archive inspection incomplete"])
    with open_target() as current:
        if stamp(current)!=original:
            raise Unknown()

try:
    inspect()
except Exception:
    out.update(status="unknown",version="",members={},issues=[],evidence=[],
               unknowns=["Unsafe, unavailable or changing destination"])
if out["status"]=="unknown" and not out["issues"]:
    out["issues"] = out["unknowns"][:]
for key in ("issues","unknowns","evidence"):
    out[key] = [line[:256] for line in out[key][:16]]
print("PLE_PARCEL",json.dumps(out,separators=(",",":")))
"""


def inspect_command(spec):
    """Build a read-only task command. A staged copy may override path only."""
    payload = json.dumps(spec, separators=(",",":"))
    if len(payload)>48000:
        payload = "{}"
    return "python3 -I -B -c " + shlex.quote(_READER) + " " + shlex.quote(payload)


def parse_result(result):
    """Reject unframed, truncated, or contradictory tool replies."""
    unknown = dict(status="unknown", issues=["No reliable package receipt"], version="",
                   members={}, unknowns=["No reliable package receipt"], evidence=[])
    prefix = "exit code 0\nPLE_PARCEL "
    if not isinstance(result,str) or not result.startswith(prefix) or len(result)>100000:
        return unknown
    try:
        obj = json.loads(result[len(prefix):])
        status = obj["status"]
        if status not in ("ok","missing","malformed","incomplete","unknown"):
            return unknown
        if any(type(obj[k]) is not list or len(obj[k])>16 or
               any(not isinstance(v,str) or len(v)>256 for v in obj[k])
               for k in ("issues","unknowns","evidence")):
            return unknown
        digest = re.compile("[0-9a-f]{64}")
        if not isinstance(obj["members"],dict) or not all(digest.fullmatch(d) for d in obj["members"].values()):
            return unknown
        if status=="missing":
            if obj["version"]!="absent" or obj["members"]:
                return unknown
        elif not (status=="unknown" and obj["version"]=="") and not digest.fullmatch(obj["version"]):
            return unknown
        if status=="ok" and (obj["issues"] or obj["unknowns"] or not obj["members"] or not obj["evidence"]):
            return unknown
        if status!="ok" and not obj["issues"]:
            return unknown
        return {k:obj[k] for k in unknown}
    except (KeyError,TypeError,ValueError,RecursionError):
        return unknown
