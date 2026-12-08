#!/usr/bin/env python3
"""User request (3-Dec-2026): combine the adopted monthly rulebook (IC + DC + group-A call calendar, rule C) with the weekly expiry-day setup R18C
(nifty-expiry-ccs-backtest: 10:15 sell the call closest to ₹18, buy the ₹1.5 call within 300 pts, stop 1.5x, hold to the close).
Versions (2019-02 .. Nov-2026, 1 lot each):
  A  rulebook alone                         (actual lots, as quoted: output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx)
  B  R18C alone, every expiry day           (lot 65, 0.25 pt per leg per fill, the expiry repo's standard)
  C  both, every week                       (two positions at once on most expiry days -> both margins)
  D  rulebook + R18C ONLY on expiry days when no rulebook position is open (entry day <= expiry day <= exit day = busy) -> one margin
  E  rulebook + R18C only in cycles the rulebook skipped (no trade that month, between that cycle's entry and time-exit dates)
P&L booked on the exit date (rulebook) / expiry day (R18C); drawdown on that date order.
  -> output/iron_condor/rulebook_plus_weekly_R18C.xlsx     python strategies/iron_condor/analysis/rulebook_plus_r18c.py"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
RB = ROOT / "output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx"
R18 = ROOT.parent / "nifty-expiry-ccs-backtest/output/CCS_R18C_trade_list.xlsx"
OUT = ROOT / "output/iron_condor/rulebook_plus_weekly_R18C.xlsx"
CAP_RB, CAP_EXP = 150000, 85000
PERIODS = (("2019 - Nov 2026", "2019-01-01", "2026-12-31"), ("2019-20", "2019-01-01", "2020-12-31"),
           ("2021-23", "2021-01-01", "2023-12-31"), ("2024 - Nov 2026", "2024-01-01", "2026-12-31"))


def dd(x):
    c = np.cumsum(x)
    return float((c - np.maximum.accumulate(np.maximum(c, 0))).min()) if len(x) else 0.0


def main():
    allm = pd.read_excel(RB, "All months 2019-26")
    allm["entry_d"] = pd.to_datetime(allm.entry, format="%d-%b-%y")
    allm["exit_d"] = pd.to_datetime(allm["exit"], format="%d-%b-%y", errors="coerce")
    tr = allm[allm.net_rs.notna() & allm.exit_d.notna()].copy()
    R = pd.read_excel(R18, "R18C trades")
    R["d"] = pd.to_datetime(R.expiry)
    R["net"] = R["net_rs_0.25pt"]
    busy = np.zeros(len(R), bool)
    for t in tr.itertuples():
        busy |= ((R.d >= t.entry_d) & (R.d <= t.exit_d)).values
    R["rulebook_open"] = busy
    # skipped cycles: no trade; window = that cycle's entry day .. 18 DTE (approx: the next cycle's entry - 4 weeks + 25 days -> use entry + 25 days)
    skip = allm[allm.net_rs.isna() | allm.exit_d.isna()]
    in_skip = np.zeros(len(R), bool)
    for t in skip.itertuples():
        in_skip |= ((R.d >= t.entry_d) & (R.d <= t.entry_d + pd.Timedelta(days=25))).values
    R["in_skipped_cycle"] = in_skip & ~busy

    ev = {"A rulebook alone": [(t.exit_d, t.net_rs, "RB") for t in tr.itertuples()],
          "B R18C alone (every expiry)": [(r.d, r.net, "R18C") for r in R.itertuples()]}
    ev["C both, every week"] = ev["A rulebook alone"] + ev["B R18C alone (every expiry)"]
    ev["D rulebook + R18C when no rulebook position open"] = ev["A rulebook alone"] + [(r.d, r.net, "R18C") for r in R[~R.rulebook_open].itertuples()]
    ev["E rulebook + R18C only in skipped cycles"] = ev["A rulebook alone"] + [(r.d, r.net, "R18C") for r in R[R.in_skipped_cycle].itertuples()]
    ev["R18C only on the free days (part of D)"] = [(r.d, r.net, "R18C") for r in R[~R.rulebook_open].itertuples()]
    ev["R18C only on the busy days"] = [(r.d, r.net, "R18C") for r in R[R.rulebook_open].itertuples()]
    capital = {"A rulebook alone": CAP_RB, "B R18C alone (every expiry)": CAP_EXP, "C both, every week": CAP_RB + CAP_EXP,
               "D rulebook + R18C when no rulebook position open": CAP_RB, "E rulebook + R18C only in skipped cycles": CAP_RB,
               "R18C only on the free days (part of D)": CAP_EXP, "R18C only on the busy days": CAP_EXP}
    rows, yrs, mon = [], {}, {}
    for name, e in ev.items():
        E = pd.DataFrame(e, columns=["d", "net", "src"]).sort_values("d", kind="stable")
        yrs[name] = E.groupby(E.d.dt.year).net.sum().round(0)
        mon[name] = E.groupby(E.d.dt.strftime("%Y-%m")).net.sum()
        for per, a, b in PERIODS:
            x = E[(E.d >= a) & (E.d <= b)]
            if not len(x):
                continue
            yrs_n = (min(x.d.max(), pd.Timestamp(b)) - max(x.d.min(), pd.Timestamp(a))).days / 365.25
            m = x.groupby(x.d.dt.strftime("%Y-%m")).net.sum()
            rows.append(dict(period=per, version=name, rb_trades=int((x.src == "RB").sum()), r18c_trades=int((x.src == "R18C").sum()),
                             net=round(x.net.sum()), max_dd=round(dd(x.net.values)), worst_month=round(m.min()), losing_months=int((m < 0).sum()),
                             months=len(m), capital=capital[name], pct_per_year=round(x.net.sum() / capital[name] / max(yrs_n, 0.1) * 100, 1),
                             dd_pct_capital=round(dd(x.net.values) / capital[name] * 100, 1)))
    S = pd.DataFrame(rows)
    Y = pd.DataFrame(yrs).fillna(0)
    # do the two lose in the same months?
    M = pd.DataFrame({"rulebook": mon["A rulebook alone"], "R18C": mon["B R18C alone (every expiry)"]}).fillna(0)
    corr = M.corr().iloc[0, 1]
    both_lose = int(((M.rulebook < 0) & (M.R18C < 0)).sum())
    free = R.groupby(R.d.dt.year).agg(expiry_days=("d", "size"), free_days=("rulebook_open", lambda s: int((~s).sum())),
                                      free_in_skipped_cycles=("in_skipped_cycle", "sum"))
    free_net = R.groupby([R.d.dt.year, R.rulebook_open]).net.sum().unstack().rename(columns={False: "R18C_net_free_days", True: "R18C_net_busy_days"})
    F = free.join(free_net).round(0)
    with pd.ExcelWriter(OUT) as w:
        pd.DataFrame({"Read me": [__doc__, f"Monthly P&L correlation rulebook vs R18C: {corr:.2f}; months both lost: {both_lose} of {len(M)}.",
                                  "Rulebook basis = as quoted (actual lots, no extra slippage; 0.5-pt slippage costs it ≈ ₹16k over 2019-26). R18C basis = lot 65, "
                                  "0.25 pt per leg per fill. Capital: rulebook ₹1.5L per lot, R18C ₹85k; D and E use the rulebook's ₹1.5L for R18C on free days "
                                  "(R18C's margin ≈ ₹80-90k fits inside it)."]}).to_excel(w, sheet_name="Read me", index=False)
        S.to_excel(w, sheet_name="Summary", index=False)
        Y.to_excel(w, sheet_name="By year")
        F.to_excel(w, sheet_name="Free expiry days")
        M.to_excel(w, sheet_name="By month A vs B")
        R[["expiry", "net", "rulebook_open", "in_skipped_cycle", "exit_reason"]].to_excel(w, sheet_name="R18C days", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 20)
    print(S.to_string(index=False))
    print(Y.to_string())
    print(F.to_string())
    print(f"corr {corr:.2f}; both lose {both_lose}/{len(M)}; R18C free days {int((~R.rulebook_open).sum())} of {len(R)}; saved {OUT}")


if __name__ == "__main__":
    main()
