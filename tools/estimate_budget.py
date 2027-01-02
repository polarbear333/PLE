"""Offline Wind and Heat budget scenarios from user-supplied Basic totals and rates."""
import argparse
import math


def amount(text):
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError("Use a finite nonnegative number")
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for task in ("wind", "heat"):
        p.add_argument("--"+task, required=True, nargs=4, type=amount,
                       metavar=("INPUT","CACHED","OUTPUT","MINUTES"))
    p.add_argument("--rates", nargs=3, required=True, type=amount,
                   metavar=("INPUT_USD_PER_M","CACHED_USD_PER_M","OUTPUT_USD_PER_M"))
    p.add_argument("--verify", type=amount, default=1, help="Volume and duration multiplier")
    p.add_argument("--controller", type=amount, default=1, help="Volume and duration multiplier")
    p.add_argument("--paged", type=amount, help="Optional volume and duration multiplier")
    p.add_argument("--reuse", type=amount, default=1, help="Fraction of cache hits retained")
    a=p.parse_args()
    if a.reuse>1 or any(row[1]>row[0] for row in (a.wind,a.heat)):
        p.error("Cache hits must be a subset of input and reuse must be at most one")
    print("Illustrative API scenarios only. No subscription credit conversion.")
    total=minutes=0
    for arm,scale in (("Basic",1),("Verify",a.verify),("Controller",a.controller),("Paged",a.paged)):
        if scale is None:
            continue
        for name,(inputs,cached,outputs,duration) in (("Wind",a.wind),("Heat",a.heat)):
            hits=cached*a.reuse
            usd=scale*sum(x*r for x,r in zip((inputs-hits,hits,outputs),a.rates))/1e6
            print(f"{name:5} {arm:10} {duration*scale:8.1f} min  USD {usd:.2f}")
            total+=usd
            minutes+=duration*scale
    print(f"Serial total      {minutes:8.1f} min  USD {total:.2f}")


if __name__=="__main__":
    main()
