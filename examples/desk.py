"""Generate a standalone offline decision tree for the six-RFQ demo."""
import argparse
import json
from itertools import product
from pathlib import Path

from workstation.session import DATA, read_day, run


def build(path=DATA):
    events = read_day(path)
    if len(events) != 8 or not all(e.option for e in events[1:-1]):
        raise ValueError("The offline demo expects six RFQs between opening and close")
    tree = {}
    for branch in product("AR", repeat=6):
        key = "".join(branch)
        rows = run(events, key)
        for i, row in enumerate(rows):
            prefix = key[:i] if i < 7 else key+"C"
            if prefix in tree and tree[prefix] != row:
                raise ArithmeticError("A later choice changed earlier results")
            tree[prefix] = row
    template = Path(__file__).with_name("desk.html").read_text(encoding="utf-8")
    return template.replace("__DATA__", json.dumps(tree, ensure_ascii=False).replace("<", "\\u003c"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=DATA)
    parser.add_argument("--out", type=Path, default=Path("output/desk.html"))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build(args.csv), encoding="utf-8")
    print(args.out.resolve())
    for row in run(read_day(args.csv)):
        print(row["time"], row["status"], f'hedge {row["hedge"]:+d} | P&L {row["pnl"]:.2f} EUR')
