"""Iron fly entry filters: NIFTY 10-day move and India VIX level (both at the close before entry), alone and together.
Main exit = target 15% / stop 15% of capital (fixed on 13-Dec-2026 before the real prices); "hold" = no target / stop, 18 DTE.
Run:  python strategies/iron_fly/analysis/filter_study.py [--entry mon] [--wing 700]   -> output/iron_fly/filter_study_<entry>_w<wing>.xlsx"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.engine import paths, run, stats, table  # noqa: E402

MOVES, VIXES = (1, 1.5, 1.75, 2, 2.25, 2.5, 3, 4), (12, 13, 14, 15, 16, 18)


def daily_dd(P, t):
    """Drawdown on the account marked every day at 15:16 (open trades included)."""
    by, closed, peak, dd = {c["id"]: c for c in P}, 0.0, 0.0, 0.0
    for r in t.sort_values("entry").itertuples():
        for d, p in by[r.id]["path"]:
            if d > r.exit:
                break
            eq = closed + p * r.lot - r.cost
            peak, dd = max(peak, eq), min(dd, eq - max(peak, eq))
        closed += r.net
        peak = max(peak, closed)
    return round(dd)


def luck(t, keep, n=20000, seed=7):
    """Share of random month selections of the same size that do at least as well: (net, drawdown)."""
    t = t.sort_values("exit")
    x, k = t.net.values, int(keep.sum())
    rng = np.random.default_rng(seed)
    idx = np.sort(np.argsort(rng.random((n, len(x))), axis=1)[:, :k], axis=1)
    eq = np.cumsum(x[idx], axis=1)
    dd = (eq - np.maximum(np.maximum.accumulate(eq, axis=1), 0)).min(axis=1)
    s = stats(t[keep.loc[t.index]])
    return round((eq[:, -1] >= s["net"]).mean(), 3), round((dd >= s["dd"]).mean(), 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entry", default="mon")
    ap.add_argument("--wing", type=int, default=700)
    a = ap.parse_args()
    pd.set_option("display.width", 260)
    P, _ = paths(a.entry, a.wing)
    sheets, T = {}, {"15/15": run(P, 15, 15), "hold": run(P, None, None)}
    for ex, t in T.items():
        m, v = t.m10, t.vix
        sets = {"10-day move": [("no filter", v > 0)] + [(f"|10d| <= {x}", m.abs() <= x) for x in MOVES] +
                               [("rise > 2", m > 2), ("fall < -2", m < -2), ("only up limit: 10d <= 2", m <= 2), ("only down limit: 10d >= -2", m >= -2)],
                "VIX level": [(f"VIX >= {x}", v >= x) for x in VIXES] + [(f"VIX < {x}", v < x) for x in VIXES + (20, 25)],
                "VIX bands": [(f"{lo}-{hi}", (v >= lo) & (v < hi)) for lo, hi in ((0, 12), (12, 13), (13, 15), (15, 18), (18, 22), (22, 99))],
                "both": [(f"|10d| <= {x} & VIX {o} {y}", (m.abs() <= x) & ((v >= y) if o == ">=" else (v < y)))
                         for x in (2, 2.5) for o, y in ((">=", 12), (">=", 13), (">=", 14), (">=", 15), ("<", 15), ("<", 18), ("<", 20), ("<", 25))]}
        for title, items in sets.items():
            b = table((n, t[k]) for n, k in items)
            b["daily_dd"] = [daily_dd(P, t[k & (t.period == "2021-26")]) if (k & (t.period == "2021-26")).any() else None for _, k in items]
            u = t[t.period == "2021-26"]
            b["luck_net"], b["luck_dd"] = zip(*[luck(u, k[u.index]) if 3 < k[u.index].sum() < len(u) else (None, None) for _, k in items])
            sheets[f"{title} {ex.replace('/', '-')}"] = b
            print(f"\n{title}, exit {ex}\n{b.to_string(index=False)}")
    t = T["15/15"]
    keep = t[t.m10.abs() <= 2]
    print("\nby entry year, 15/15, |10d| <= 2\n", keep.groupby("year").net.agg(["size", "sum", "min"]).round().T.to_string())
    g = pd.DataFrame({f"{x}%": {f"TP{p} SL{s}": stats((lambda z: z[(z.m10.abs() <= x) & (z.period == "2021-26")])(run(P, p, s)))["net"]
                                for p, s in ((2, 2), (4, 4), (6, 6), (8, 8), (10, 10), (10, 15), (15, 10), (15, 15), (20, 20), (10, None), (15, None), (None, None))} for x in (1.5, 2, 2.5)})
    h = pd.DataFrame({f"{x}% dd": {i: stats((lambda z: z[(z.m10.abs() <= x) & (z.period == "2021-26")])(run(P, *[None if q == "None" else float(q) for q in i[2:].split(" SL")])))["dd"] for i in g.index} for x in (1.5, 2, 2.5)})
    print("\nexit grid with the move filter, 2021-26\n", g.join(h).to_string())
    print("\nlosers 15/15 with |10d| <= 2\n", keep[keep.net < 0].sort_values("net")[["id", "entry", "exit", "why", "net", "m10", "vix"]].round(2).to_string(index=False))
    with pd.ExcelWriter(C.OUTPUT_DIR / f"filter_study_{a.entry}_w{a.wing}.xlsx") as xl:
        for n, b in sheets.items():
            b.to_excel(xl, sheet_name=n, index=False)
        g.join(h).to_excel(xl, sheet_name="Exit grid")
        for ex, t in T.items():
            t.round(2).to_excel(xl, sheet_name=f"Trades {ex.replace('/', '-')}", index=False)


if __name__ == "__main__":
    main()
