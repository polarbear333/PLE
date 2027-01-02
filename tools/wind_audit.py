"""Local, post-run counts only. Never expose reports or prior keys to a serving agent."""
import argparse
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
import itertools
import json
from math import isclose
from pathlib import Path
import re
from zipfile import ZipFile

from defusedxml import ElementTree

from tools.diagnose import coverage, read, pilot
from entry.source_index import extract, encoded_size


def require(ok, message):
    if not ok:
        raise ValueError(message)


def bounded(z):
    entries = z.infolist()
    require(0<len(entries)<=2048 and sum(x.file_size for x in entries)<=128*1024**2
            and len({x.filename.casefold() for x in entries})==len(entries),"invalid archive")
    return entries


def xml(z,name):
    require(z.getinfo(name).file_size<=4*1024**2,"oversized XML")
    return ElementTree.fromstring(z.read(name),forbid_dtd=True)


def cells(book,part,strings):
    rows = []
    for row in xml(book,part).findall(".//{*}sheetData/{*}row"):
        data = {}
        for cell in row.findall("{*}c"):
            addr = re.fullmatch(r"([A-Z]{1,3})[1-9]\d{0,6}",cell.get("r",""))
            require(addr and addr[1] not in data,"invalid coordinate")
            kind = cell.get("t","n")
            value = cell.findtext("{*}v","")
            if cell.find("{*}f") is not None:
                value = None
            elif kind=="inlineStr":
                value = "".join(x.text or "" for x in cell.findall(".//{*}t"))
            elif kind=="s":
                require(value.isdigit() and int(value)<len(strings),"bad string index")
                value = strings[int(value)]
            elif kind not in ("n","str"):
                value = ""
            data[addr[1]] = value.strip() if value is not None else None
        if any(x is None or x for x in data.values()):
            rows.append(data)
    return rows


def register(path,*,locator=False):
    """Read never-executed literal cells from a single identifiable register."""
    found = []
    with ZipFile(path) as outer:
        for info in bounded(outer):
            if not info.filename.lower().endswith(".xlsx"):
                continue
            require(info.file_size<=16*1024**2,"oversized workbook")
            with ZipFile(BytesIO(outer.read(info))) as book:
                names = [i.filename for i in bounded(book)]
                strings = []
                if "xl/sharedStrings.xml" in names:
                    strings = ["".join(x.text or "" for x in node.findall(".//{*}t"))
                               for node in xml(book,"xl/sharedStrings.xml").findall("{*}si")]
                for part in names:
                    if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml",part):
                        continue
                    rows = cells(book,part,strings)
                    for n,row in enumerate(rows[:5]):
                        def columns(name):
                            return [col for col,text in row.items()
                                    if re.search(r"\b"+name+r"\b",(text or "").replace("_"," "),re.I)]
                        if not (columns("document") and columns("clause")):
                            continue
                        require(len(columns("document"))==len(columns("clause"))==1,"ambiguous register")
                        doc,clause = columns("document")[0],columns("clause")[0]
                        require(doc!=clause,"joined key unsupported")
                        counts = Counter()
                        seen = Counter()
                        for data in rows[n+1:]:
                            raw = [data.get(col,"") for col in (doc,clause)]
                            counts["body_rows"] += 1
                            counts["complete_fields"] += all(data.get(col) for col in row)
                            counts["formula_key"] += None in raw
                            counts["missing_key"] += "" in raw
                            counts["units_present"] += any(bool(data.get(col)) for col in columns("units?"))
                            if all(raw):
                                seen[tuple(x.casefold() for x in raw)] += 1
                        counts.update(documents=len({d for d,_ in seen}),keys=len(seen),
                                      repeated_keys=sum(n>1 for n in seen.values()),
                                      additional_rows=sum(seen.values())-len(seen),
                                      revision_columns=len(columns("(?:rev|revision)")))
                        if locator:
                            rels = xml(book,"xl/_rels/workbook.xml.rels")
                            ids = {r.get("Id") for r in rels
                                   if r.get("Target") in (part[3:],"/"+part)}
                            sheets = xml(book,"xl/workbook.xml").findall(".//{*}sheet")
                            names = [s.get("name") for s in sheets if any(
                                k.endswith("}id") and v in ids for k,v in s.attrib.items())]
                            require(len(names)==1,"no unique register sheet")
                            found.append((info.filename,names[0],doc,clause))
                        else:
                            found.append((dict(counts),set(seen)))
    require(len(found)==1,"missing or ambiguous register")
    return found[0]


def early(steps):
    out = []
    for s in steps:
        if any(t.get("function_name")=="write_file" for t in s.get("tool_calls",())):
            return out
        for obs in (s.get("observation") or {}).get("results",[]):
            if isinstance(obs.get("content"),str):
                out.append((s["step_id"],obs["content"]))
    raise ValueError("no explicit write boundary")


def token(value):
    return re.compile(r"(?<![\w.-])"+re.escape(value)+r"(?![\w-]|\.\d)")


def exposure(responses,groups):
    groups = {name:{(d.casefold(),c.casefold()) for d,c in keys}
              for name,keys in groups.items()}
    known = set.union(*groups.values())
    docs,clauses = ({k[i] for k in known} for i in (0,1))
    valid = {c for c in clauses if len(c)>=3 and not c.isdecimal() and re.search(r"\d",c)}
    doc_patterns = {d:token(d) for d in docs}
    clause_patterns = {c:token(c) for c in valid}
    same, tight, seen_doc = set(),set(),set()
    for _,text in responses:
        dset,cset = set(),set()
        for line in text.casefold().splitlines():
            here = {d for d,p in doc_patterns.items() if p.search(line)}
            there = {c for c,p in clause_patterns.items() if p.search(line)}
            tight.update(itertools.product(here,there))
            dset.update(here)
            cset.update(there)
        seen_doc.update(dset)
        same.update(itertools.product(dset,cset))
    def count(keys):
        pairs = {(d,c) for d,c in keys if c in valid}
        return dict(total=len(keys),testable=len(pairs),same_line=len(pairs&tight),
                    same_response=len(pairs&same),doc_seen=sum(d in seen_doc for d,c in keys))
    result = {}
    for name,keys in groups.items():
        others = set(itertools.product({d for d,c in keys},{c for d,c in keys}))-known
        result[name] = dict(observed=count(keys),mismatched=count(others))
    return result


def lead_counts(responses,leads,groups):
    known = set.union(*groups.values())
    def summarize(section):
        pairs = {(x.document.casefold(),x.clause.casefold()) for x in section}
        first = min((responses[x.response][0] for x in section),default=None)
        return dict(mentions=len(section),first=first,distinct=len(pairs),unlinked=len(pairs-known),
                    **{name:len(pairs&keys) for name,keys in groups.items()})
    return dict(early_bytes=sum(len(text.encode()) for _,text in responses),
                index_bytes=encoded_size(leads),preceding=summarize(leads),
                bracketed=summarize([x for x in leads if x.end is not None]))


@dataclass
class Run:
    base: Path
    task: str
    dataset: str
    checksum: str
    trial: Path
    metrics: dict
    score: float


def measured(root,task):
    data = read(root/"results.json")
    matches = [r for r in data["tasks"] if r["id"]==task]
    require(len(matches)==1 and matches[0]["measured"] is True and matches[0]["kind"]=="ok",
            "expected measured task")
    r = matches[0]
    rel = Path(r["trial"])
    trial = (root/rel).resolve()
    require(len(rel.parts)==4 and rel.parts[1:3]==("jobs","dev") and rel.name.startswith(task+"__")
            and trial.is_relative_to(root.resolve()),"expected local development trial")
    metrics = read(trial/"verifier/metrics.json")
    paper = read(trial/"verifier/paper_score.json")
    check = read(trial/"result.json")["task_checksum"]
    require(check and data["tasks_revision"] and metrics.get("parse_ok") and
            isclose(paper["reward"],r["score"],abs_tol=1e-6),"inconsistent measurements")
    return Run(root,task,data["tasks_revision"],check,trial,metrics,r["score"])


def artifact(run):
    folder = run.trial/"deliverables"
    capture = read(folder/"capture.json")
    files = [p for p in folder.rglob("*.zip") if p.resolve().is_relative_to(folder.resolve())]
    require(not capture.get("error") and len(files)==len(capture["files"])==1 and
            next(iter(capture["files"].values()))["bytes"]==files[0].stat().st_size,
            "expected one captured package")
    return register(files[0])


def partition(m):
    stats = coverage(m)
    require(stats and isclose(m["mean_p"],stats["inferred_credited"]/stats["inferred_total"],
                             abs_tol=1e-6),"unrecognized scenario totals")
    by_case = {}
    for key,sc in m["scenarios"].items():
        by_case[key] = {x:s for field,s in (("failed","F"),("unregistered","U"))
                        for x in sc[field]}
    return stats["inferred_total"]//len(by_case),by_case


def transitions(metrics):
    """Status P is inferred from absence in the two exhaustive miss categories."""
    parts = [partition(m) for m in metrics]
    n,first = parts[0]
    require(all(k==n and rows.keys()==first.keys() for k,rows in parts),"different scenarios")
    counts = Counter()
    recurring = {}
    for key in first:
        maps = [rows[key] for _,rows in parts]
        known = set.union(*(set(m) for m in maps))
        require(len(known)<=n,"inconsistent identities")
        rows = {identity:"".join(m.get(identity,"P") for m in maps) for identity in known}
        counts.update(rows.values())
        counts["P"*len(parts)] += n-len(known)
        for status in ("F","U"):
            hits = {k for k,s in rows.items() if s==status*len(parts)}
            recurring[status] = hits & recurring.get(status,hits)
    return dict(total=sum(counts.values()),by_status=dict(sorted(counts.items())),
                always_across_scenarios={k:len(v) for k,v in recurring.items()})


def paired(root,task,before,after):
    data = pilot(root,[before,after])
    runs = [measured(root/"runs"/label,task) for label in (before,after)]
    require([data["runs"][label]["policy"] for label in (before,after)]==["base","verify"]
            and len({r.checksum for r in runs})==1,"not a comparable control pair")
    stats = transitions([r.metrics for r in runs])
    changes = Counter(stats["by_status"])
    gains = changes["UP"]+changes["FP"]
    losses = changes["PU"]+changes["PF"]
    score_delta = data["descriptive_delta_pp"][task]
    expected = 40*(gains-losses)/stats["total"]
    if all(r.metrics.get("hard_rate")==0 and r.metrics.get("objective_paid")==0 for r in runs):
        require(abs(expected-score_delta)<.00011,"unexplained official change")
    summaries = []
    keys = []
    for run,label in zip(runs,(before,after)):
        row = data["runs"][label]["tasks"][task]
        counts,seen = artifact(run)
        keys.append(seen)
        summaries.append(dict(row,register_shape=counts))
    return dict(arms=summaries,official_delta_pp=score_delta,transitions=stats,
                gains=gains,losses=losses,retained=changes["PP"],
                new_keys=len(keys[1]-keys[0]),dropped_keys=len(keys[0]-keys[1]),
                coverage_term_change_pp=expected)


def audit(roots,task):
    require(len(roots)==3 and len({p.resolve() for p in roots})==3,"three distinct runs required")
    runs = [measured(root,task) for root in roots]
    target = runs[0]
    require(len({r.checksum for r in runs})==len({r.dataset for r in runs})==1,
            "task or dataset changed")
    responses = early(read(target.trial/"agent/trajectory.json")["steps"])
    leads = extract(responses)
    summaries,keys = zip(*(artifact(r) for r in runs))
    own,left,right = keys
    groups = dict(own=own,missing_both=(left&right)-own,other=(left^right)-own)
    matrix = transitions([r.metrics for r in runs])
    return dict(dataset=target.dataset,scores=[r.score for r in runs],
                registers=summaries,own_in_both=len(own&left&right),
                transitions=matrix,exposure=exposure(responses,groups),
                grade_blind_index=lead_counts(responses,leads,groups))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task")
    p.add_argument("roots",nargs="*",type=Path,help="target, historical base, historical verify")
    p.add_argument("--pair",nargs=3,metavar=("LAB","BASE","VERIFY"))
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    if not (args.pair and not args.roots or not args.pair and len(args.roots)==3):
        p.error("use three historical roots or --pair LAB BASE VERIFY")
    try:
        result = (paired(Path(args.pair[0]),args.task,*args.pair[1:])
                  if args.pair else audit(args.roots,args.task))
    except (OSError,ValueError,KeyError,TypeError):
        p.error("invalid or incomplete public development record")
    with args.out.open("x") as f:
        json.dump(result,f,indent=2,allow_nan=False)
