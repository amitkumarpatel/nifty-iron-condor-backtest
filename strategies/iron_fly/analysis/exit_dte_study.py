"""Iron fly time exit at 18 / 11 / 4 DTE (Monday 11:16 entry, 700-pt wings; target as % of the net credit; no stop unless stated).
11 DTE = the Friday 11 days before a Tuesday expiry (older Thursday expiries: the Friday before = 13 DTE); 4 DTE = the Friday before a
Tuesday expiry (Thursday expiries: 6 DTE) - the same 'last trading day on/before expiry - N days' rule as 18 DTE.
Needs the legs cached to the latest exit:  FLY_EXIT_DTE=4 python strategies/iron_fly/scripts/download.py --entry mon --wing 700
Run:  python strategies/iron_fly/analysis/exit_dte_study.py [--dte 18 11 4]   -> output/iron_fly/exit_dte_study_mon_w700.xlsx"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis.filter_study import daily_dd  # noqa: E402
from strategies.iron_fly.analysis.fly_condor_combination import line, months, pick  # noqa: E402
from strategies.iron_fly.engine import paths, run  # noqa: E402

MOVE = 2.0
RULES = [("TP 15%", 15, None), ("TP 20%", 20, None), ("TP 25%", 25, None), ("TP 30%", 30, None), ("TP 40%", 40, None), ("hold", None, None),
         ("TP 20% + SL 25%", 20, 25)]


def dd(t):
    c = np.cumsum(t.sort_values("exit").net.values)
    return round(float((c - np.maximum.accumulate(np.maximum(c, 0))).min())) if len(c) else 0


def stats(P, t):
    lo = -t.net[t.net < 0].sum()
    return dict(n=len(t), net=round(t.net.sum()), dd=dd(t), daily_dd=daily_dd(P, t) if len(t) else 0, worst=round(t.net.min()) if len(t) else 0,
                win=round((t.net > 0).mean() * 100) if len(t) else 0, targets=int((t.why == "TARGET").sum()), stops=int((t.why == "STOP").sum()),
                days=round(t.days.mean(), 1) if len(t) else 0, pf=round(t.net[t.net > 0].sum() / lo, 2) if lo else np.inf,
                losing_years=int((t.groupby("year").net.sum() < 0).sum()), slip05=round(t.net.sum() - (4 * t.lot).sum()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dte", type=int, nargs="*", default=[18, 11, 4])
    a = ap.parse_args()
    pd.set_option("display.width", 260, "display.max_columns", 40)
    PS = {d: paths("mon", 700, last_dte=d) for d in a.dte}
    for d, (P, S) in PS.items():
        print(f"{d} DTE: {len(P)} priced, skipped {pd.Series([s['why'] for s in S]).value_counts().to_dict()}")
    common = set.intersection(*[{c["id"] for c in P} for P, _ in PS.values()])
    rows, years, trades = [], {}, {}
    for d, (P, _) in PS.items():
        P = [c for c in P if c["id"] in common]
        for name, tp, sl in RULES:
            t = run(P, tp, sl, base="credit", exit_dte=d)
            trades[(d, name)] = t
            for scope, x in (("filter 2021-26", t[(t.m10.abs() <= MOVE) & (t.period == "2021-26")]), ("filter 2019-20", t[(t.m10.abs() <= MOVE) & (t.period == "2019-20")]),
                             ("every month 2021-26", t[t.period == "2021-26"]), ("every month 2019-20", t[t.period == "2019-20"])):
                rows.append(dict(exit_dte=d, rule=name, scope=scope) | stats(P, x))
            years[(d, name)] = t[t.m10.abs() <= MOVE].groupby("year").net.sum().round()
    R = pd.DataFrame(rows)
    for scope in R.scope.unique():
        print(f"\n{scope}\n", R[R.scope == scope].drop(columns="scope").to_string(index=False))
    Y = pd.DataFrame(years).fillna(0).astype(int)
    print("\nby entry year, filter months\n", Y.to_string())
    # what holding past 18 DTE did to the trades still open at 18 DTE (hold, filter months)
    if 18 in a.dte:
        base = trades[(18, "hold")].set_index("id")
        for d in [x for x in a.dte if x < 18]:
            h = trades[(d, "hold")].set_index("id")
            j = pd.DataFrame({"m10": base.m10, "at18": base.net, f"at{d}": h.net}).dropna()
            j = j[j.m10.abs() <= MOVE]
            g = j[f"at{d}"] - j.at18
            print(f"\nhold 18 -> {d} DTE, filter months: better {int((g > 0).sum())}, worse {int((g < 0).sum())}, total {g.sum():,.0f}; "
                  f"biggest gains {g.nlargest(3).round().to_dict()}, biggest losses {g.nsmallest(3).round().to_dict()}")
    # the fly in the condor's 300-pt months and in the whole rulebook
    K = []
    for d in a.dte:
        for name, tp, sl in [r for r in RULES if r[0] in ("TP 20%", "hold")]:
            m = months(tp, sl, "credit", d)
            K.append(line(f"{d} DTE, fly {name} in the 300-pt condor months", pick(m, m.tier == "thin")))
            K.append(line(f"{d} DTE, fly {name}: whole rulebook", pick(m, m.tier == "thin", True)))
    K = pd.DataFrame(K)
    print("\n", K.to_string(index=False))
    with pd.ExcelWriter(C.OUTPUT_DIR / "exit_dte_study_mon_w700.xlsx") as xl:
        R.to_excel(xl, sheet_name="Results", index=False)
        Y.to_excel(xl, sheet_name="By year (filter)")
        K.to_excel(xl, sheet_name="Rulebook", index=False)
        for (d, name), t in trades.items():
            if name in ("TP 20%", "hold"):
                t.drop(columns=["note"], errors="ignore").round(2).to_excel(xl, sheet_name=f"Trades {d}DTE {name.replace('%', '')}", index=False)


if __name__ == "__main__":
    main()
