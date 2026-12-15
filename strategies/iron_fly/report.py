"""Iron fly report -> output/iron_fly/IRONFLY_backtest_w<wing>.xlsx
Run:  python strategies/iron_fly/scripts/backtest.py [--wing 1000]

Rules fixed on 13-Dec-2026, BEFORE the real at-the-money prices were downloaded (chosen on estimated prices, analysis/screen_rules.py):
  A = the user's rule: every month, target 2% / stop 2% of the capital used, 18 DTE
  B = A + skip the month when |NIFTY 10-day move| > 2% (the condor's filter)
  C = refined rule: 10-day filter, target 15% / stop 15% of the capital used, 18 DTE
  D = C + the condor's minimum-credit test (400-pt ~30-delta condor worth >= 160 pts at 11:16, read off the fitted price curve)
"""
import argparse

import pandas as pd

from strategies.iron_fly import config as C
from strategies.iron_fly.engine import paths, run, stats, table

RULES = {"A user rule: TP2 SL2, every month": (2, 2, None, 0), "B TP2 SL2, |10d| <= 2%": (2, 2, 2, 0), "C refined: TP15 SL15, |10d| <= 2%": (15, 15, 2, 0),
         "D = C + condor credit >= 160": (15, 15, 2, 160)}
GRID = [(2, 2), (2, 4), (4, 2), (4, 4), (6, 6), (8, 8), (10, 10), (10, 15), (15, 10), (15, 15), (20, 15), (20, 20), (2, None), (6, None), (10, None), (15, None), (None, 15), (None, None)]

CREDIT_GRID = [(10, 10), (15, 15), (20, 20), (25, 25), (15, 30), (25, 50), (40, 50), (None, 50)]


def flt(t, m, credit=0):
    t = t if m is None else t[t.m10.abs() <= m]
    return t[t.ic_credit >= credit] if credit else t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wing", type=int, default=C.WING)
    ap.add_argument("--filter", action="store_true", help="also show the 10-day-filter blocks (default: every month, no filter)")
    a = ap.parse_args()
    pd.set_option("display.width", 250)
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = C.OUTPUT_DIR / f"IRONFLY_backtest_w{a.wing}.xlsx"
    runs = {ent: paths(ent, a.wing) for ent in C.ENTRIES}
    if not any(P for P, _ in runs.values()):
        print("0 of 94 cycles priced - run strategies/iron_fly/scripts/download.py first.")
        return
    from strategies.iron_fly.analysis.smile_prices import condor_credit, fits
    F = fits()
    with pd.ExcelWriter(out) as xl:
        for ent, (P, skipped) in runs.items():
            for c in P:
                c["ic_credit"] = condor_credit(F.get((c["expiry"].isoformat(), c["entry"], c["entry_time"])), c["spot"])
            why = pd.Series([s["why"] for s in skipped]).value_counts().to_dict() if skipped else {}
            print(f"\n=== entry {ent}: {len(P)} of {len(P) + len(skipped)} cycles priced; not run: {why}")
            if not P:
                continue
            main_t = {n: flt(run(P, tp, sl), m, cr) for n, (tp, sl, m, cr) in RULES.items()}
            blocks = {"target / stop in % of capital, every month": table((f"TP{x} SL{y}", run(P, x, y)) for x, y in GRID),
                      "target / stop in % of credit, every month": table((f"TP{x} SL{y}", run(P, x, y, "credit")) for x, y in CREDIT_GRID),
                      "exit day, no target / stop, every month": table((f"exit {x} DTE", run(P, None, None, exit_dte=x)) for x in (18, 21, 25, 28))}
            if a.filter:
                blocks |= {"rules A-D": table(main_t.items()),
                           "grid, |10d| <= 2%": table((f"TP{x} SL{y}", flt(run(P, x, y), 2)) for x, y in GRID),
                           "rule C, move limit": table((f"|10d| <= {m}", flt(run(P, 15, 15), m)) for m in (1, 1.5, 1.75, 2, 2.25, 2.5, 3, 4))}
            else:
                main_t = {"A user rule": run(P), "H hold to the time exit": run(P, None, None), "S TP15 SL15": run(P, 15, 15)}
            row = 0
            for title, b in blocks.items():
                print(f"\n{title}\n{b.to_string(index=False)}")
                pd.DataFrame([[title]]).to_excel(xl, sheet_name=f"Summary_{ent}", startrow=row, header=False, index=False)
                b.to_excel(xl, sheet_name=f"Summary_{ent}", startrow=row + 1, index=False)
                row += len(b) + 4
            for n, t in main_t.items():
                t.round(2).to_excel(xl, sheet_name=f"{n[0]}_{ent}", index=False)
            pd.DataFrame(skipped).to_excel(xl, sheet_name=f"Not_run_{ent}", index=False)
    print(f"\nWritten: {out}")
