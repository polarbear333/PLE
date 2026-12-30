"""Read literal register cells through the evaluator. Never open task files on the host."""
import json
import re
import shlex


# This isolated program runs in the task. Read named ZIP members in memory only.
# Do not follow links, execute macros, infer merged cells or trust formula caches.
READ_XLSX = r"""
import io, json, re, stat, sys, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

MIB = 1 << 20
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

def require(condition, why="malformed workbook"):
    if not condition:
        print("PLE_ERROR", why)
        sys.exit(1)

def archive(source):
    z = zipfile.ZipFile(source)
    items = z.infolist()
    require(0 < len(items) <= 2048 and sum(i.file_size for i in items) <= 128*MIB,
            "archive too large")
    seen = set()
    for item in items:
        name = item.orig_filename
        require(name == item.filename and not stat.S_ISLNK(item.external_attr >> 16)
                and not item.flag_bits & 1 and not re.search(r"[:\\]", name)
                and not set(name.removesuffix("/").split("/")) & {"", ".", ".."}
                and name.casefold() not in seen, "unsafe or duplicate member")
        seen.add(name.casefold())
    return z

def xml(z, path):
    require(z.getinfo(path).file_size <= 4*MIB, "XML part too large")
    text = z.read(path).decode("utf-8-sig")
    require("\0" not in text and "<!DOCTYPE" not in text and "<!ENTITY" not in text)
    return ET.fromstring(text)

def rich(node):
    plain = node.findall(S+"t")
    if plain:
        require(len(plain) == 1 and not node.findall(S+"r"))
        return plain[0].text or ""
    runs = node.findall(S+"r")
    require(all(len(r.findall(S+"t")) == 1 for r in runs))
    return "".join(r.find(S+"t").text or "" for r in runs)

def literal(cell, strings):
    require(cell.find(S+"f") is None, "formula in selected cells")
    kind = cell.get("t", "n")
    inline = cell.find(S+"is")
    values = cell.findall(S+"v")
    require(len(values) <= 1 and len(cell.findall(S+"is")) <= 1)
    if kind == "inlineStr":
        require(not values)
        return rich(inline) if inline is not None else ""
    require(inline is None)
    value = (values[0].text or "") if values else ""
    if kind == "s":
        require(re.fullmatch("[0-9]{1,8}", value))
        return rich(strings[int(value)])
    if kind == "n":
        require(not value or re.fullmatch(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", value))
    else:
        require(kind == "str", "unsupported cell type")
    return value

def read(z, sheet, columns, addresses):
    require(not any("vbaproject" in n.lower() or n.lower().startswith("xl/externallinks/") for n in z.namelist()))
    types = xml(z, "[Content_Types].xml")
    require(not any("macroenabled" in t.get("ContentType","").lower() for t in types))
    roots = [r for r in xml(z, "_rels/.rels") if r.get("Type") == R+"/officeDocument"]
    require(len(roots) == 1 and roots[0].get("TargetMode", "Internal") == "Internal"
            and roots[0].get("Target") in ("xl/workbook.xml","/xl/workbook.xml"))
    book = xml(z, "xl/workbook.xml")
    require(book.tag == S+"workbook" and book.find(S+"externalReferences") is None)
    sheets = [s for s in book.findall(S+"sheets/"+S+"sheet") if s.get("name","").casefold() == sheet.casefold()]
    require(len(sheets) == 1 and sheets[0].get("name") == sheet and sheets[0].get("state","visible") == "visible",
            "expected one visible sheet with the exact name")
    rid = sheets[0].attrib["{"+R+"}id"]
    parts, ids = {}, set()
    for rel in xml(z, "xl/_rels/workbook.xml.rels"):
        require(rel.get("TargetMode", "Internal") == "Internal", "external link")
        require(rel.attrib["Id"] not in ids)
        ids.add(rel.attrib["Id"])
        role = rel.attrib["Type"]
        if rel.get("Id") == rid or role == R+"/sharedStrings":
            name = rel.attrib["Target"]
            require(role not in parts)
            parts[role] = name[1:] if name.startswith("/") else "xl/"+name
    strings = []
    if R+"/sharedStrings" in parts:
        strings = xml(z, parts[R+"/sharedStrings"]).findall(S+"si")
    tab = xml(z, parts[R+"/worksheet"])
    require(tab.tag == S+"worksheet")
    # An array formula outside the selected columns may populate them from its cache.
    require(not any("ref" in f.attrib for f in tab.iter(S+"f")), "formula range on register sheet")
    data, = tab.findall(S+"sheetData")
    rows, seen, remaining = [], set(), 28000
    for row in data:
        n = int(row.attrib["r"])
        require(row.tag == S+"row" and 1 <= n <= 1048576 and n not in seen)
        seen.add(n)
        cells, used = {}, set()
        for cell in row:
            col, num = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", cell.attrib["r"]).groups()
            require(cell.tag == S+"c" and int(num) == n and col not in used
                    and (len(col) < 3 or col <= "XFD"))
            used.add(col)
            if addresses and cell.attrib["r"] not in addresses:
                continue
            if columns and col not in columns:
                continue
            value = literal(cell, strings)
            if value:
                remaining -= len(value) + len(col) + 6
                require(remaining >= 0, "register too large, select fewer columns")
                require(len(value) <= 2048 and row.get("hidden","0") in ("0","false"),
                        "hidden row or oversized cell")
                cells[col] = value
        if cells:
            rows.append([n, cells])
    return rows

try:
    path, sheet, member, addresses, *columns = sys.argv[1:]
    file = Path(path)
    require(file.is_file() and not file.is_symlink() and file.stat().st_size <= 64*MIB)
    if member:
        with archive(file) as outer:
            require(outer.getinfo(member).file_size <= 16*MIB, "workbook too large")
            file = io.BytesIO(outer.read(member))
    with archive(file) as z:
        result = json.dumps(read(z, sheet, columns, addresses.split()), separators=(",",":"))
        require(len(result) <= 28000, "register too large, select fewer columns")
        print(len(result), result)
except Exception:
    require(False, "unreadable workbook or missing member")
"""


async def read_rows(path, sheet, bash, member="", columns=None, *, addresses=None):
    """Return sparse {row number: {column letters: literal text}} or raise ValueError.

    Numbers use the stored decimal spelling, without display formats or implied units.
    """
    if not all(isinstance(s, str) and len(s) <= 512 and "\0" not in s for s in (path, sheet, member)):
        raise ValueError("Invalid workbook locator")
    if not sheet or not (path.lower().endswith(".zip") and member.lower().endswith(".xlsx")
                         or path.lower().endswith(".xlsx") and not member):
        raise ValueError("Specify sheet and XLSX path, or ZIP path and exact XLSX member")
    if columns is not None and not (
        isinstance(columns, (tuple, list)) and 1 <= len(columns) <= 64
        and all(isinstance(c, str) and re.fullmatch("[A-Z]{1,3}", c)
                and (len(c) < 3 or c <= "XFD") for c in columns)
        and len(set(columns)) == len(columns)
    ):
        raise ValueError("Expected 1-64 distinct uppercase column letters")
    if addresses is not None and not (
        columns is None and isinstance(addresses, (tuple, list)) and 1 <= len(addresses) <= 2
        and all(isinstance(a, str) and re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}", a)
                for a in addresses) and len(set(addresses)) == len(addresses)
    ):
        raise ValueError("Expected one or two distinct cell addresses")
    cmd = shlex.join(["python3", "-I", "-c", READ_XLSX, path, sheet, member,
                      " ".join(addresses or []), *(columns or [])])
    response = await bash(cmd, timeout_sec=30)
    if not isinstance(response, str):
        raise ValueError("Missing workbook response")
    status, _, output = response.partition("\n")
    size, _, body = output.rstrip("\r\n").partition(" ")
    if status != "exit code 0" or len(body) > 28000 or size != str(len(body)):
        if size == "PLE_ERROR" and body and len(body) <= 80:
            raise ValueError("Workbook: " + body)
        raise ValueError("Could not read complete workbook register")
    try:
        rows = json.loads(body)
        if not isinstance(rows, list):
            raise ValueError
        result = {}
        for n, cells in rows:
            if (type(n) is not int or not 1 <= n <= 1048576 or n in result
                    or not isinstance(cells, dict) or not cells
                    or not all(isinstance(v, str) for v in cells.values())):
                raise ValueError
            result[n] = cells
        return result
    except (TypeError, ValueError, RecursionError):
        raise ValueError("Invalid workbook response") from None
