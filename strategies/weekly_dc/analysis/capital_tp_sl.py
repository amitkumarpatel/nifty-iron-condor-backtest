#!/usr/bin/env python3
"""Weekly double calendar with capital-based exits (user, 12-Dec-2026): target = +0.5% and stop = -1% of the capital one trade needs
(0.5% a week ~ 2% a month), on the MTM before charges, at the 15:16 check incl. the entry day; else time exit Friday 15:16. Capital = margin
estimate scaled with NIFTY and lot (engine.capital_rs: 2% extreme-loss margin on each sold leg + 1% of notional SPAN after the calendar benefit +
the debit; config CAP_* / MARGIN_*). Weekly trades never overlap, so one trade uses the whole capital. Complete data, volume price rule.
Also: neighbouring target/stop pairs and the VIX filters tested before (VIX >= 15, VIX up > 10% in 5 days).
All results after charges; 'after slip' = 0.5 pt per leg per fill (8 fills).

Run:  python strategies/weekly_dc/analysis/capital_tp_sl.py   -> output/weekly_dc/WDC_capital_tp_sl.xlsx
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_dc import config as C  # noqa: E402
from strategies.weekly_dc.analysis.vix_rising_filter import vix_features  # noqa: E402
from strategies.weekly_dc.common import cycles  # noqa: E402
from strategies.weekly_dc.engine import run_cycle  # noqa: E402

TPS = [0.25, 0.5, 0.75, 1.0, None]
SLS = [0.5, 1.0, 1.5, 2.0, None]
FIT_END = pd.Timestamp("2023-12-31")


def stats(d, years):
    if not len(d):
        return dict(n=0)
    d = d.sort_values(["exit", "entry"])
    x = d.after.values
    eq = np.cumsum(x)
    e = pd.to_datetime(d.entry)
    yr = d.groupby(pd.to_datetime(d.exit).dt.year).after.sum()
    return dict(n=len(d), gross=int(d.gross.sum()), costs=int(d.cost.sum()), net=int(d.net.sum()), after_slip=int(x.sum()),
                max_dd=int((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()), worst=int(x.min()), win_pct=round((x > 0).mean() * 100, 1),
                targets=int((d.reason == "TARGET").sum()), stops=int((d.reason == "STOPLOSS").sum()), time=int((d.reason == "TIME").sum()),
                avg_days=round(d.days_held.mean(), 1), avg_capital=int(d.capital_rs.mean()), tp_rs_med=int(d.tp_rs.median()),
                sl_rs_med=int(d.sl_rs.median()), net_2021_23=int(x[(e <= FIT_END).values].sum()), net_2024_26=int(x[(e > FIT_END).values].sum()),
                losing_years=int((yr < 0).sum()), ret_pct_yr=round(x.sum() / d.capital_rs.mean() / years * 100, 2))


def run(cyc, **kw):
    df = pd.DataFrame([run_cycle(c, **kw) for c in cyc]).dropna(subset=["net"]).reset_index(drop=True)
    df["after"] = df.net - df.slip_rs
    return df


def main():
    cyc = cycles()
    rows, main_df = [], None
    for tp in TPS:
        for sl in SLS:
            df = run(cyc, cap_tp=tp if tp is not None else 1e6, cap_sl=sl if sl is not None else 1e6)
            years = (pd.to_datetime(df.exit).max() - pd.to_datetime(df.entry).min()).days / 365.25
            rows.append(dict(rule="MAIN" if (tp, sl) == (C.CAP_TP_PCT, C.CAP_SL_PCT) else "", tp_pct_capital=tp or "none",
                             sl_pct_capital=sl or "none", **stats(df, years)))
            if (tp, sl) == (C.CAP_TP_PCT, C.CAP_SL_PCT):
                main_df = df
    G = pd.DataFrame(rows)
    G.loc[G.tp_pct_capital == "none", "tp_rs_med"] = None
    G.loc[G.sl_pct_capital == "none", "sl_rs_med"] = None
    m = main_df.copy()
    years = (pd.to_datetime(m.exit).max() - pd.to_datetime(m.entry).min()).days / 365.25
    F = vix_features(m.entry)
    filt = {"no filter": np.ones(len(m), bool), "VIX >= 15": m.vix_prev.values >= 15, "VIX up > 10% in 5 days": F["vix_chg5"] > 10,
            "VIX rising 10 days": F["vix_chg10"] > 0}
    frows = [dict(filter=k, **stats(m[v], years)) for k, v in filt.items()]
    yr = m.groupby(pd.to_datetime(m.exit).dt.year).agg(n=("after", "size"), net=("net", "sum"), after_slip=("after", "sum"),
                                                        targets=("reason", lambda r: (r == "TARGET").sum()),
                                                        stops=("reason", lambda r: (r == "STOPLOSS").sum())).round()
    out = C.OUTPUT_DIR / "WDC_capital_tp_sl.xlsx"
    with pd.ExcelWriter(out) as xw:
        G.to_excel(xw, sheet_name="TP-SL grid", index=False)
        pd.DataFrame(frows).to_excel(xw, sheet_name="Main rule + VIX filters", index=False)
        yr.to_excel(xw, sheet_name="Main rule by year")
        m.to_excel(xw, sheet_name="Trades main rule", index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    print(G.to_string(index=False))
    print(pd.DataFrame(frows).to_string(index=False))
    print(yr.to_string())
    print(f"-> {out}")


if __name__ == "__main__":
    main()
