"""Unscored, read-only checks on generated operating tables. No task inputs or grades."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal as D
from itertools import combinations
from itertools import accumulate
import json
from pathlib import Path
import re
from zipfile import ZipFile

from tools.heat_audit import bounded, capture_path, captured, literal_tabs, number, difference, require


TEMP = D("0.002")
POWER = D("0.01")
LOAD = D("0.001")
WATER = 0.01
COMPONENTS = ("chiller","fan","pump","total")
WEATHER = ("wet","dry","load")
CONTROLS = ("flow","airflow","plr","supply")
WATER_FIELDS = ("evaporation","drift","blowdown","makeup")
TEMPERATURE = {"wetbulb":"wet","drybulb":"dry","range":"span","cws":"supply","cwr":"return"}
RATES = {"makeup":"makeup","cwflow":"flow"}
LITERAL = {"hours":"hours","loadtons":"load","airflowratio":"airflow","fanplr":"plr"}
FIELDS = set(TEMPERATURE.values())|set(RATES.values())|set(LITERAL.values())|set(COMPONENTS)
DESIGN_FIELDS = ("rangef","approachf","cwsf","cwrf")


def normalized(text):
    return re.sub(r"[\s_-]+","",(text or "").casefold())


def column(text):
    """Return a recognized field, scale and offset. No position-based guessing."""
    text = normalized(text)
    if text in LITERAL:
        return LITERAL[text],1,0
    for label,name in TEMPERATURE.items():
        if text==label+"f":
            return name,1,0
        if text==label+"c":
            return name,D("1.8"),0 if name=="span" else 32
    for label,name in RATES.items():
        # Use gallons per hour internally. Dividing a conversion factor by
        # 60 first can spoil exact equality of equivalent decimal readings.
        if text==label+"gpm":
            return name,60,0
        if text==label+"gph":
            return name,1,0
    for key in COMPONENTS:
        if text in (key+"kw",key+"w"):
            return key,1 if text.endswith("kw") else D(".001"),0
    return None


def parse(tabs):
    series,summary = [],{}
    for rows in tabs:
        if not rows:
            continue
        design = any(normalized(r.get("A"))=="designwetbulbf" for r in rows)
        cols = [(key,column(v)) for key,v in rows[0].items() if column(v)]
        fields = {rule[0] for _,rule in cols}
        if "hours" in fields and len(fields)>1:
            require(len(fields)==len(cols) and fields==FIELDS,"missing or ambiguous channels")
            values = []
            for row in rows[1:]:
                point = {name:number(row.get(k))*scale+offset for k,(name,scale,offset) in cols}
                require(all(point[k]>=0 for k in (*COMPONENTS,"hours","makeup","flow","load")),
                        "unsupported signed quantity")
                values.append(point)
            require(values,"empty series")
            series.append(values)
        for row in rows:
            label = normalized(row.get("A"))
            matches = [key for key in WATER_FIELDS if key in label and
                       "annual" in label and label.endswith("kgal")]
            if "design" in label and label.endswith("loadtons"):
                matches.append("design")
            if label.endswith("capacitytons"):
                matches.append("capacity")
                summary["capacity_scope"] = tuple(term for term in
                    ("system","plant","total","installed","available","net","nominal",
                     "unit","percell","pertower","chiller","component") if term in label)
            if design and label in (*DESIGN_FIELDS,"designwetbulbf"):
                matches.append(label)
            if label.endswith("demandkw") and "peak" in label:
                matches.append("peak")
            if "annual" in label and label.endswith("kwh") and (
                    "plant" in label or "total" in label):
                matches.append("annual_energy")
            if matches:
                require(len(matches)==1 and matches[0] not in summary,"ambiguous summary")
                summary[matches[0]] = number(row.get("B"))
    require(len(series)==1 and set(WATER_FIELDS)<=summary.keys(),"incomplete balance")
    require(all(summary[k]>=0 for k in (*WATER_FIELDS,"design","capacity","peak","annual_energy")
                if k in summary),"signed summary unsupported")
    return series[0],summary


def key(point, fields):
    return tuple(point[k] for k in fields)


def spread(values):
    return max(values)-min(values)


def design_closure(summary):
    if not all(k in summary for k in (*DESIGN_FIELDS,"designwetbulbf")):
        return None
    span,approach,supply,returning = [summary[k] for k in DESIGN_FIELDS]
    residuals = (returning-supply-span,supply-summary["designwetbulbf"]-approach)
    return dict(range_error_f=float(residuals[0]),approach_error_f=float(residuals[1]),
                flags=sum(abs(v)>D("0.02") for v in residuals))


def exposure(books):
    """Descriptive threshold crossings. No capacity interpretation is assumed."""
    if not books:
        return None
    result = {}
    for field in ("design","capacity"):
        groups,rows,keys = [],[],None
        for points,summary in books:
            table = {key(p,("wet","dry","hours")):p["load"] for p in points}
            if (field not in summary or len(table)!=len(points) or
                    keys is not None and table.keys()!=keys):
                break
            keys = table.keys()
            hours = sum(k[-1] for k in table)
            total = sum(k[-1]*value for k,value in table.items())
            if not total or not hours:
                break
            group = {k for k,v in table.items() if v>summary[field]+LOAD}
            groups.append(group)
            rows.append(dict(bins=len(group),
                hours_pct=float(100*sum(k[-1] for k in group)/hours),
                load_hours_pct=float(100*sum(k[-1]*table[k] for k in group)/total)))
        else:
            result[field] = dict(alternatives=rows,in_all=len(set.intersection(*groups)),
                                 in_any=len(set.union(*groups)))
    return result or None


def scope_terms(path):
    """Presence only. No text or identifiers leave the reader."""
    with ZipFile(path) as package:
        summaries = [info for info in bounded(package) if info.filename.lower().endswith(".md")]
        if len(summaries)!=1 or summaries[0].file_size>262144:
            return None
        text = package.read(summaries[0]).decode("utf-8",errors="replace").casefold()
    return {kind:bool(re.search(pattern,text)) for kind,pattern in (
        ("common_demand",r"\b(?:common|same|shared|identical|equal)\s+(?:thermal |cooling )?(?:loads?|demand|service)\b"),
        ("distinct_demand",r"\b(?:different|distinct|individual|separate|unequal)\s+(?:thermal |cooling )?(?:loads?|demand|service)\b"),
        ("multiple_sites",r"\b(?:sites|facilities|campuses|buildings|zones|locations)\b"),
        ("multiple_options",r"\b(?:options|alternatives|variants|scenarios|cases)\b"))}


def within(points,summary):
    """Closure and descriptive variation only. No assumed governing coefficient."""
    dt = [abs(p["return"]-p["supply"]-p["span"]) for p in points]
    annual = sum(p["makeup"]*p["hours"]/1000 for p in points)
    components = sum(summary[k] for k in WATER_FIELDS if k!="makeup")
    errors = [difference(v,summary["makeup"]) for v in (annual,components)]
    pairs,states = defaultdict(list),defaultdict(list)
    ratios = []
    for p in points:
        states[key(p,WEATHER+CONTROLS)].append(p["total"])
        if p["load"]>0 and p["flow"]>0:
            pairs[key(p,("load","flow"))].append(p)
            ratios.append(p["span"]*p["flow"]/p["load"])
    groups = [g for g in pairs.values() if len(g)>1]
    varied = [g for g in groups if spread([p["chiller"] for p in g])>POWER]
    ambiguous = [v for v in states.values() if len(v)>1]
    return dict(rows=len(points),hours=float(sum(p["hours"] for p in points)),
                bounds=energy_bounds(points,summary),
                design_closure=design_closure(summary),capacity_scope=summary.get("capacity_scope"),
                range_max_abs_f=float(max(dt)),range_flags=sum(e>TEMP for e in dt),
                makeup_rate_pct=errors[0],makeup_components_pct=errors[1],
                makeup_flags=sum(abs(e)>WATER for e in errors),
                peak_vs_max_pct=difference(summary["peak"],max(p["total"] for p in points))
                    if "peak" in summary and any(p["total"] for p in points) else None,
                repeated_observed_states=len(ambiguous),
                differing_total_given_state=sum(spread(v)>POWER for v in ambiguous),
                repeated_load_flow=len(groups),different_chiller=len(varied),
                different_range_given_chiller=sum(
                    spread([p["span"] for p in g])>TEMP for g in varied),
                ratio_rows=len(ratios),ratio_spread_pct=difference(max(ratios),min(ratios))
                    if ratios and min(ratios)>0 else None)


def energy_bounds(points,summary):
    """Most a nonnegative replacement could remove from the declared annual kWh."""
    declared = summary.get("annual_energy")
    if not declared or not points or any(p[k]<0 for p in points for k in (*COMPONENTS,"hours")):
        return None
    parts = COMPONENTS[:-1]
    def energy(key):
        return sum(p["hours"]*p[key] for p in points)
    total = energy("total")
    if not total:
        return None
    residual = sum(p["hours"]*abs(p["total"]-sum(p[k] for k in parts)) for p in points)
    def ceiling(unchanged):
        # Allow all component mismatches to favor the proposed explanation.
        lower = max(D(0),unchanged-residual)
        return max(0.,-difference(lower,declared))
    periods = {}
    for field in ("design","capacity"):
        if field in summary:
            high = sum(p["total"]*p["hours"] for p in points if p["load"]>summary[field]+LOAD)
            periods[field] = dict(share_pct=float(100*high/declared),
                                  reduction_bound_pct=ceiling(total-high))
    def contribution(p):
        return p["hours"]*p["total"]
    shares = sorted(map(contribution,points),reverse=True)
    peak = max(points,key=lambda p:(p["load"],contribution(p)))
    ordinary = [p for p in points if p["load"]<=summary.get("design",D(-1))]
    probes = dict(peak_load_share_pct=float(100*contribution(peak)/declared),
                  ordinary_share_pct=float(100*max(map(contribution,ordinary))/declared)
                  if ordinary else None)
    # Index 0 accounts for discrepancies between row totals, parts and declaration.
    # Use a cumulative upper envelope and discard row keys and raw observations.
    cumulative = [ceiling(total-removed) for removed in accumulate(shares,initial=D(0))]
    return dict(periods=periods,abs_row_residual_pct=float(100*residual/declared),
                probes=probes,upper_reduction_pct_by_count=cumulative,
                channel_share_pct={k:float(100*energy(k)/declared) for k in parts},
                channel_reduction_bound_pct={k:ceiling(total-energy(k)) for k in parts})


def service(a,b,sa,sb):
    """Check whether equal weather-duration bins carry equivalent service."""
    def align(rows):
        table = defaultdict(list)
        for p in rows:
            table[key(p,("wet","dry","hours"))].append(p["load"])
        return table
    x,y = align(a),align(b)
    pairs = [(x[k][0],y[k][0],k[-1]) for k in x.keys() & y.keys()
             if len(x[k])==len(y[k])==1]
    def weighted(points):
        return sum(p["load"]*p["hours"] for p in points)
    def duplicate_rows(groups):
        return sum(len(v) for v in groups.values() if len(v)>1)
    # Intersect admissible positive multiplier intervals. Insufficient data
    # and zero denominators do not establish equivalence.
    positive = [(u,v) for u,v,h in pairs if u>LOAD and v>LOAD and h>0]
    possible = None
    if len(positive)>=2:
        low = max((v-LOAD)/(u+LOAD) for u,v in positive)
        high = min((v+LOAD)/(u-LOAD) for u,v in positive)
        possible = low<=high
    scale = {}
    for label in ("design","capacity"):
        if sa.get(label) and sb.get(label):
            factor = sb[label]/sa[label]
            scale[label] = dict(delta_pct=difference(sb[label],sa[label]),
                scaled_matches=sum(abs(u*factor-v)<=LOAD*(1+factor) for u,v in positive),
                at_limit=[sum(abs(p["load"]-s[label])<=LOAD for p in rows)
                          for rows,s in ((a,sa),(b,sb))],
                above_limit=[sum(p["load"]>s[label]+LOAD for p in rows)
                             for rows,s in ((a,sa),(b,sb))])
    return dict(same_bins={k:len(v) for k,v in x.items()}=={k:len(v) for k,v in y.items()},
                duplicate_rows=[duplicate_rows(x),duplicate_rows(y)],
                unique_common=len(pairs),common_hours=float(sum(h for _,_,h in pairs)),
                different_load_bins=sum(abs(u-v)>LOAD for u,v,_ in pairs),
                different_load_hours=float(sum(h for u,v,h in pairs if abs(u-v)>LOAD)),
                higher=sum(v-u>LOAD for u,v,h in pairs),lower=sum(u-v>LOAD for u,v,h in pairs),
                annual_load_hours_delta_pct=difference(weighted(b),weighted(a)) if weighted(a) else None,
                positive_points=len(positive),compatible_scale=possible,declared=scale)


def compare(a,b):
    # Conservative linkage. Even matching durations do not resolve duplicate weather keys.
    def indexed(points):
        counts = Counter(key(p,WEATHER) for p in points)
        return {key(p,WEATHER):p for p in points if counts[key(p,WEATHER)]==1}
    x,y = indexed(a),indexed(b)
    common = x.keys() & y.keys()
    same = [(x[k],y[k]) for k in common if x[k]["hours"]==y[k]["hours"]]
    controls = [(p,q) for p,q in same if key(p,CONTROLS)==key(q,CONTROLS)]
    def changes(rows):
        return {field:sum(abs(p[field]-q[field])>POWER for p,q in rows)
                for field in COMPONENTS}
    def schedule(points):
        return Counter(key(p,WEATHER+("hours",)) for p in points)
    return dict(same_schedule=schedule(a)==schedule(b),unique_common=len(common),
                equal_hours=len(same),differing_power=changes(same),
                same_observed_controls=len(controls),differing_given_controls=changes(controls))


def audit(trial):
    books,unknown = captured(trial,lambda z:parse(literal_tabs(z)))
    return dict(available=len(books),unsupported=unknown,
                scope_terms=scope_terms(capture_path(trial)),exposure=exposure(books) if not unknown else None,
                alternatives=[within(*b) for b in books],
                contrasts=[dict(first=i,second=j,**compare(books[i][0],books[j][0]),
                                service=service(books[i][0],books[j][0],books[i][1],books[j][1]))
                           for i,j in combinations(range(len(books)),2)])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    # Require a single-task, single-attempt public development capture.
    trials = list(run.glob("attempt*/jobs/dev/*/deliverables/capture.json"))
    require(len(trials)==1 and trials[0].resolve().is_relative_to(run),"ambiguous trial")
    result = audit(trials[0].parent.parent)
    with args.out.open("x") as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
