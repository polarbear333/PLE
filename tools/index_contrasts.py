"""Paired uncertainty for the locked source screen, resampling complete cases."""
import argparse
from pathlib import Path
import json
import numpy as np

from tools import source_replay as screen


def rates(layout,mode):
    counts = []
    for n in range(120):
        packets,saved,truth,relevant = screen.example(layout,n)
        index = screen.SourceIndex(mode)
        for text in packets:
            index.observe("bash",text)
        index.observe("write_file","")
        examples,details = screen.advise(index,saved)
        shown = {(d,c) for d,c,*_ in examples}
        counts.append((len(relevant),len(relevant&shown),len(shown-truth),
                       len(shown-relevant),details["bytes"]))
    return np.asarray(counts)


def contrast(layout,observed):
    stats = []
    draws = np.random.default_rng(260631).multinomial(120,np.full(120,1/120),size=2000)
    weights = np.vstack([np.ones(120),draws])
    for mode in ("preceding","paired"):
        a = rates(layout,mode)
        target = observed[mode]
        if a.sum(axis=0).tolist()!=[target["relevant"],target["useful"],
                  target["shown"]-target["associated"],target["distractions"],target["bytes"]]:
            raise ValueError("different source study")
        all_keys,useful,false,extra,cost = (weights@a).T
        stats.append(dict(relevant_pp=100*useful/all_keys,false_per_case=false/120,
                          distractions_per_case=extra/120,bytes_per_case=cost/120))
    result = {}
    for name in stats[0]:
        d = stats[1][name]-stats[0][name]
        result[name] = dict(delta=d[0],ci95=np.quantile(d[1:],[.025,.975]).tolist())
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study",type=Path)
    args = parser.parse_args()
    if screen.read(args.study/"lock.json")!=screen.lock():
        parser.error("different source screen")
    data = screen.read(args.study/"screen.json")
    result = {name:contrast(name,data[name]) for name in screen.LAYOUTS}
    with (args.study/"contrasts.json").open("x") as f:
        json.dump(result,f,indent=2,allow_nan=False)
