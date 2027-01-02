"""Post-run diagnostics for an equal-weight checks report and literal power workbooks."""
import argparse
import ast
from collections import Counter
from decimal import Decimal, InvalidOperation
from io import BytesIO
import json
from math import isclose
from pathlib import Path
import re
from zipfile import ZipFile

from tools.diagnose import pilot,read
from tools.wind_audit import bounded,cells,require,xml


def number(value):
    if not isinstance(value,str) or not re.fullmatch(r"[+-]?\d{1,20}(?:\.\d{1,20})?(?:[eE][+-]?\d{1,2})?",value):
        raise ValueError("expected literal decimal")
    return Decimal(value)


def difference(value,reference):
    require(reference>0,"nonpositive comparison base")
    return float((value-reference)*100/reference)


def role(text):
    tags = [x for x in ("chill","pump","fan") if x in text]
    if "total" in text or "plant" in text:
        tags.append("total")
    require(len(tags)==1,"ambiguous power channel")
    return tags[0]


def reconcile(tabs):
    """No kit scores, item names, reference values or solution programs."""
    series, annual = [],[]
    for rows in tabs:
        if not rows:
            continue
        header = {k:(v or "").lower().replace("_"," ").strip() for k,v in rows[0].items()}
        duration = [k for k,v in header.items() if re.search(r"\bhours?\b",v)]
        power = {k:v for k,v in header.items() if v.endswith("kw")}
        if duration and power:
            require(len(duration)==1 and len(power)==4,"unsupported power table")
            columns = {role(v):k for k,v in power.items()}
            require(len(columns)==4,"missing distinct channels")
            values = []
            for row in rows[1:]:
                h = number(row.get(duration[0]))
                require(h>=0,"negative time")
                readings = {k:number(row.get(col)) for k,col in columns.items()}
                require(all(v>=0 for v in readings.values()),"signed power unsupported")
                values.append((h,readings))
            require(values,"empty readings")
            series.append(values)
        items = {}
        for row in rows:
            label = (row.get("A") or "").lower().replace("_"," ")
            if "annual" in label and re.search(r"\bkwh\b",label):
                key = role(label)
                require(key not in items,"ambiguous annual energy")
                items[key] = number(row.get("B"))
        if items:
            annual.append(items)
    require(len(series)==len(annual)==1 and len(annual[0])==4,"incomplete or ambiguous workbook")
    values, declared = series[0],annual[0]
    totals = {k:sum(h*row[k] for h,row in values) for k in declared}
    def parts(row):
        return sum(x for k,x in row.items() if k!="total")
    errors = [abs(difference(parts(x),x["total"])) if x["total"] else
              (0. if not parts(x) else float("inf")) for _,x in values]
    require(all(x!=float("inf") for x in errors),"nonzero components with zero sum")
    summary = dict(rows=len(values),max_power_residual_pct=max(errors),
                   annual_residual_pct=difference(totals["total"],declared["total"]),
                   max_component_residual_pct=max(abs(difference(totals[k],declared[k]))
                                                  for k in declared if k!="total"),
                   annual_sum_residual_pct=difference(parts(declared),declared["total"]))
    return declared["total"],summary


def literal_tabs(z):
    names = [i.filename for i in bounded(z)]
    strings = []
    if "xl/sharedStrings.xml" in names:
        strings = ["".join(x.text or "" for x in node.findall(".//{*}t"))
                   for node in xml(z,"xl/sharedStrings.xml")]
    return [cells(z,n,strings) for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml",n)]


def workbook(z):
    return reconcile(literal_tabs(z))


def capture_path(trial):
    folder = trial/"deliverables"
    files = list(folder.rglob("*.zip"))
    capture = read(folder/"capture.json")
    require(len(files)==len(capture["files"])==1 and not capture.get("error") and
            files[0].is_relative_to(folder/"files") and
            files[0].relative_to(folder/"files").as_posix()==next(iter(capture["files"])) and
            files[0].resolve().is_relative_to(trial.resolve()) and
            files[0].stat().st_size==next(iter(capture["files"].values()))["bytes"],
            "expected captured ZIP")
    return files[0]


def captured(trial,reader=workbook):
    books,unknown = [],0
    with ZipFile(capture_path(trial)) as package:
        for info in bounded(package):
            if info.filename.lower().endswith(".xlsx"):
                require(info.file_size<=16*1024**2,"oversized workbook")
                try:
                    with ZipFile(BytesIO(package.read(info))) as z:
                        books.append(reader(z))
                except (ValueError,InvalidOperation,KeyError):
                    unknown += 1
    return books,unknown


def uncounted(note):
    """Use only the two explicit post-run lists. Fail closed on format changes."""
    tags = []
    for field in ("forfeit_ids","uncounted"):
        matches = re.findall(r"\b"+field+r"=(\[[^\[\]\n]{0,4096}\])",note)
        require(len(matches)==1,"no unambiguous paper accounting")
        seq = ast.literal_eval(matches[0])
        require(isinstance(seq,list) and all(isinstance(k,str) for k in seq)
                and len(seq)==len(set(seq)),"malformed exception list")
        tags.append(set(seq))
    return tags


def score_items(artifact,paper,score):
    items = artifact["items"]
    require(len(items)==paper["items"]>0 and artifact["valid"]==1 and
            isclose(score,paper["reward"],abs_tol=1e-6),"wrong item evidence")
    missing,ignored = uncounted(paper["note"])
    register = artifact["register"]
    require(missing==set(register["missing_hard_binding"]),"inconsistent binding lists")
    labels = {}
    counts = []
    identities = None
    for key,item in items.items():
        family = item["families"]
        require(all(type(x) is bool for x in family.values()) and ignored<=family.keys()
                and sum(family.values())==item["passed"]
                and isclose(item["passed"]/len(family),item["p"],abs_tol=1e-6),
                "inconsistent flags")
        if identities is None:
            identities = set(family)
        require(identities==family.keys(),"different item families")
        labels[key] = {k:"F" if not v else "U" if k in ignored else "P" for k,v in family.items()}
        states = Counter(labels[key].values())
        counts.append(dict(pre=item["passed"],credited=states["P"],withheld=states["U"],
                           failed=states["F"],gate=bool(item["G"])))
    size = len(items)*len(identities)
    credited = sum(v["credited"] for v in counts)
    closed = all(not item["G"] and item["O"]==0 for item in items.values())
    if closed:
        require(isclose(.4*credited/size,score,abs_tol=1e-6),"unexplained reward")
    common = set.intersection(*({k for k,v in c.items() if v=="F"} for c in labels.values()))
    return dict(official=score,total=size,credited=credited,by_item=counts,
                failed=sum(v["failed"] for v in counts),recurring_failed=len(common),
                missing_hard=len(missing),withheld=sum(v["withheld"] for v in counts),
                closed_gate_registration_pp=40*sum(v["withheld"] for v in counts)/size if closed else None,
                rows=register["n_rows"],wrong_rows=register["wrong_rows"],
                recall_hard=register["recall_hard"],recall_all=register["recall_all"]),labels


def associate(books,items):
    """Link only unique exact annual declarations, without reading kit reference files."""
    counts = Counter(Decimal(str(x["declared_kwh"])) for x in items.values())
    links = []
    for item in items.values():
        declared = Decimal(str(item["declared_kwh"]))
        observed = [v for value,v in books if value==declared]
        link = dict(declared_vs_recomputed_pct=difference(declared,Decimal(str(item["kwh"]))),
                    workbook=observed[0] if counts[declared]==len(observed)==1 else None)
        links.append(link)
    return links


def execution(steps):
    codes,exceptions = Counter(),Counter()
    attempts,tracebacks,writes = [],[],[]
    for step in steps:
        if any(c["function_name"]=="write_file" for c in step.get("tool_calls",())):
            writes.append(step["step_id"])
        for obs in (step.get("observation") or {}).get("results",[]):
            content = obs.get("content")
            if not isinstance(content,str):
                continue
            if status := re.match(r"^exit_code=(-?\d+)(?:\s|$)",content):
                code = int(status[1])
                codes[code]+=1
                if code:
                    attempts.append(step["step_id"])
                if "Traceback (most recent call last)" in content:
                    tracebacks.append(step["step_id"])
                    if code:
                        classes = re.findall(r"\b(KeyError|ValueError|TypeError|NameError|IndexError)\b",content)
                        exceptions[classes[-1] if classes else "other"]+=1
    return dict(commands=sum(codes.values()),nonzero=len(attempts),code124=codes[124],
                first_error=min(attempts,default=None),last_error=max(attempts,default=None),
                first_write=min(writes,default=None),last_write=max(writes,default=None),
                traceback_markers=len(tracebacks),nonzero_trace_types=dict(exceptions))


def compare(a,b):
    require(a.keys()==b.keys() and all(a[k].keys()==b[k].keys() for k in a),
            "cannot pair different item identities")
    return dict(Counter(a[k][j]+b[k][j] for k in a for j in a[k]))


def audit(root,labels,task):
    measurements = pilot(root,labels)
    results,states,checksums = [],[],set()
    for label in labels:
        record = measurements["runs"][label]
        row = record["tasks"][task]
        require(row and row.get("completed") and row.get("captured")==1,"not measured or delivered")
        base = root/"runs"/label
        source = next(x for x in read(base/"results.json")["tasks"] if x["id"]==task)
        trial = base/source["trial"]
        checksums.add(read(trial/"result.json")["task_checksum"])
        books,unknown = captured(trial)
        report = read(trial/"verifier/artifacts.json")
        grades,flags = score_items(report,read(trial/"verifier/paper_score.json"),row["score"])
        grades.update(policy=record["policy"],seconds=row["seconds"],usable_books=len(books),
                      unknown_books=unknown,energy=associate(books,report["items"]),
                      execution=execution(read(trial/"agent/trajectory.json")["steps"]))
        states.append(flags)
        results.append(grades)
    require(len(checksums)==1 and all(checksums),"different or missing case checksum")
    answer = dict(reports=results)
    if len(labels)==2:
        require([r["policy"] for r in results]==["base","verify"],"expected base then verify")
        answer.update(transitions=compare(*states),change_pp=measurements["descriptive_delta_pp"][task])
    return answer


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("task")
    p.add_argument("labels",nargs="+")
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    if len(args.labels)>2:
        p.error("expected one baseline or a matched pair")
    result = audit(args.root,args.labels,args.task)
    with args.out.open("x") as f:
        json.dump(result,f,indent=2,allow_nan=False)
