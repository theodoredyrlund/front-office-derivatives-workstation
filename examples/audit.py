"""Descriptive measurements on the fixed synthetic session. No trading signals."""
from itertools import product
from math import ceil
from statistics import median
from time import perf_counter_ns

from workstation.session import read_day, run, proposal


def measure(fn, samples=500):
    for _ in range(20):
        fn()
    elapsed = []
    for _ in range(samples):
        start = perf_counter_ns()
        fn()
        elapsed.append((perf_counter_ns()-start)/1000)
    return median(elapsed), sorted(elapsed)[ceil(.95*samples)-1]


def main():
    events = read_day()
    rows = run(events)
    first = events[1]
    q = rows[1]["rfq"]
    print("first requested trade, cash delta reduction %", 100*(1-abs(q["covered"][0]/q["traded"][0])))
    print("worst stress reduction %, before costs", 100*(1-q["covered"][3]/q["traded"][3]))
    residual = [r["residual_move"] for r in rows[2:]]
    print("six invested intervals, absolute Taylor residual EUR, median and max",
          median(map(abs,residual)), max(map(abs,residual)))
    print("fills",sum(len(r["fills"]) for r in rows))
    print("price us (p50,p95)",measure(lambda:first.surface.price(first.option)))
    print("first proposal us (p50,p95)",measure(lambda:proposal(first,{})))
    paths = [run(events,"".join(k)) for k in product("AR",repeat=6)]
    print("paths",len(paths),"distinct execution histories",
          len({tuple(tuple(x) for r in rows for x in r["fills"]) for rows in paths}))
    print("largest absolute gap EUR",max(abs(r["gap"]) for rows in paths for r in rows))


if __name__ == "__main__":
    main()
