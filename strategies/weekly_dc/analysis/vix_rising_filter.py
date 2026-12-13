#!/usr/bin/env python3
"""Weekly double calendar with a 'VIX is rising' entry filter (user, 12-Dec-2026).

VIX rising = India VIX close before entry > its close N trading days earlier (NSE daily file). PRE-DECLARED main version: N = 10 (the
monthly DC study's line, vix_chg10d_pct in the forward-test journal). Also shown, as exploration: N = 1, 3, 5, 15, 20; a rise of more than
+5% / +10%; and VIX rising AND VIX >= 15 (rule C's level line). Same engine and volume-aware price rule as the base report; exits A = TP 50 /
SL 100 of debit, B = TP 25 / SL 50, C = no target/stop, D = stop 50 only. Every number after charges; 'after slip' = 0.5 pt per leg per fill.
Luck p = share of 5,000 random subsets of the same size (from all priced weeks, same exit) with at least the filter's net after slippage.

Run:  python strategies/weekly_dc/analysis/vix_rising_filter.py   -> output/weekly_dc/WDC_vix_rising_filter.xlsx
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_dc import config as C  # noqa: E402
from strategies.weekly_dc.common import cycles  # noqa: E402
from strategies.weekly_dc.engine import run_cycle  # noqa: E402

EXITS = {"A TP50/SL100": (50, 100), "B TP25/SL50": (25, 50), "C hold": (1e9, 1e9), "D SL50 only": (1e9, 50)}
LOOKBACKS = [1, 3, 5, 10, 15, 20]
MAIN_N = 10
FIT_END = pd.Timestamp("2023-12-31")
N_RAND = 5000


def vix_features(entries):
    V = pd.read_csv(C.INDEX_DAILY["INDVIX"], parse_dates=["date"]).set_index("date").sort_index().close
    out = {}
    for n in LOOKBACKS:
        ch = []
        for e in entries:
            p = V.index.searchsorted(pd.Timestamp(e)) - 1           # close before entry
            ch.append((V.iloc[p] / V.iloc[p - n] - 1) * 100)
        out[f"vix_chg{n}"] = np.array(ch)
    return out


def stats(d, years):
    if not len(d):
        return dict(n=0)
    d = d.sort_values(["exit", "entry"])
    x = d.after.values
    eq = np.cumsum(x)
    e = pd.to_datetime(d.entry)
    yr = d.groupby(pd.to_datetime(d.exit).dt.year).after.sum()
    pos, neg = x[x > 0].sum(), -x[x <= 0].sum()
    return dict(n=len(d), per_yr=round(len(d) / years, 1), gross=int(d.gross.sum()), net=int(d.net.sum()), after_slip=int(x.sum()),
                max_dd=int((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()), worst=int(x.min()), PF=round(pos / neg, 2) if neg else None,
                win_pct=round((x > 0).mean() * 100, 1), net_2021_23=int(x[(e <= FIT_END).values].sum()),
                net_2024_26=int(x[(e > FIT_END).values].sum()), losing_years=int((yr < 0).sum()))


def luck(after, m, rng):
    k = int(m.sum())
    if k in (0, len(after)):
        return None
    r = np.argsort(rng.random((N_RAND, len(after))), axis=1)[:, :k]
    return round(float((after[r].sum(axis=1) >= after[m].sum()).mean()), 4)


def main():
    cyc = cycles()
    rng = np.random.default_rng(12)
    rows, trades = [], None
    for ex, (tp, sl) in EXITS.items():
        df = pd.DataFrame([run_cycle(c, tp, sl) for c in cyc]).dropna(subset=["net"]).reset_index(drop=True)
        df["after"] = df.net - df.slip_rs
        F = vix_features(df.entry)
        for k, v in F.items():
            df[k] = v
        years = (pd.to_datetime(df.exit).max() - pd.to_datetime(df.entry).min()).days / 365.25
        after = df.after.values
        filt = {"no filter": np.ones(len(df), bool)}
        for n in LOOKBACKS:
            filt[f"VIX rising {n}d" + (" (MAIN, pre-declared)" if n == MAIN_N else "")] = df[f"vix_chg{n}"].values > 0
        filt[f"VIX falling {MAIN_N}d"] = df[f"vix_chg{MAIN_N}"].values <= 0
        for th in (5, 10):
            filt[f"VIX up > {th}% in {MAIN_N}d"] = df[f"vix_chg{MAIN_N}"].values > th
            filt[f"VIX up > {th}% in 5d"] = df["vix_chg5"].values > th
        filt["VIX >= 15"] = df.vix_prev.values >= 15
        filt[f"VIX rising {MAIN_N}d AND VIX >= 15"] = (df[f"vix_chg{MAIN_N}"].values > 0) & (df.vix_prev.values >= 15)
        filt[f"VIX rising {MAIN_N}d OR VIX >= 15"] = (df[f"vix_chg{MAIN_N}"].values > 0) | (df.vix_prev.values >= 15)
        filt["VIX rising 5d AND VIX >= 15"] = (df["vix_chg5"].values > 0) & (df.vix_prev.values >= 15)
        for name, m in filt.items():
            rows.append(dict(exit=ex, filter=name, **stats(df[m], years), luck_p=None if name == "no filter" else luck(after, m, rng)))
        if ex == "A TP50/SL100":
            trades = df.assign(vix_rising_10d=df[f"vix_chg{MAIN_N}"] > 0)
    R = pd.DataFrame(rows)
    out = C.OUTPUT_DIR / "WDC_vix_rising_filter.xlsx"
    with pd.ExcelWriter(out) as xw:
        R.to_excel(xw, sheet_name="Summary", index=False)
        m = trades.vix_rising_10d
        by = trades.groupby([pd.to_datetime(trades.entry).dt.year, m]).after.agg(["size", "sum"]).unstack()
        by.to_excel(xw, sheet_name="By year (A, 10d)")
        trades.to_excel(xw, sheet_name="Trades A TP50-SL100", index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(R.to_string(index=False))
    print(by.to_string())
    print(f"-> {out}")


if __name__ == "__main__":
    main()
