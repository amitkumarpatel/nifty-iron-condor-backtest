"""Weekly double calendar backtest report (first run: every week, no filter - user, 11-Dec-2026).

Run:  python strategies/weekly_dc/scripts/backtest.py [--back-weeks 2] [--tp 50] [--sl 100]
      -> output/weekly_dc/WDC_<timing>_b<weeks>[_tp<TP>_sl<SL>].xlsx  (Summary, By_year, Trades)"""
import argparse

import pandas as pd

from strategies.weekly_dc import config as C
from strategies.weekly_dc.common import cycles
from strategies.weekly_dc.engine import run_cycle


def stats(df: pd.DataFrame) -> dict:
    g = df.dropna(subset=["net"]).sort_values(["exit", "entry"])
    if not len(g):
        return dict(n=0, not_run=len(df))
    s = g.net
    eq = s.cumsum()
    loss = s[s <= 0]
    yrs = g.groupby(pd.to_datetime(g.exit).dt.year).net.sum()
    e = pd.to_datetime(g.entry)
    return dict(n=len(s), net=round(s.sum()), gross=round(g.gross.sum()), costs=round(g.cost.sum()),
                W=int((s > 0).sum()), L=len(loss), win_pct=round((s > 0).mean() * 100, 1),
                max_dd=round((eq - eq.cummax().clip(lower=0)).min()), worst=round(s.min()), best=round(s.max()), avg=round(s.mean()),
                avg_win=round(s[s > 0].mean()) if (s > 0).any() else 0, avg_loss=round(loss.mean()) if len(loss) else 0,
                PF=round(s[s > 0].sum() / -loss.sum(), 2) if len(loss) and loss.sum() else None,
                targets=int((g.reason == "TARGET").sum()), stops=int((g.reason == "STOPLOSS").sum()), time=int((g.reason == "TIME").sum()),
                losing_years=int((yrs < 0).sum()), net_2021_23=round(s[e.dt.year <= 2023].sum()), net_2024_26=round(s[e.dt.year >= 2024].sum()),
                net_slip05=round((s - g.slip_rs).sum()), debit_pts=round(g.debit.mean(), 1), debit_rs=round(g.debit_rs.mean()),
                gross_per_trade=round(g.gross.mean()), cost_per_trade=round(g.cost.mean()),
                worst_mark_pct_median=round(g.worst_pct_debit.median(), 1), best_mark_pct_median=round(g.best_pct_debit.median(), 1),
                fallback=int(g.note.fillna("").str.contains("strike").sum()), stale_entries=int((g.entry_stale_legs > 0).sum()), checks_skipped=int(g.checks_skipped.sum()),
                last_check_early=int(g.note.fillna("").str.contains("last check").sum()),
                not_run=int(df.net.isna().sum()))


def main():
    ap = argparse.ArgumentParser(description="Weekly double calendar backtest")
    ap.add_argument("--timing", default=C.TIMING, choices=list(C.TIMINGS))
    ap.add_argument("--back-weeks", type=int, default=C.BACK_WEEKS)
    ap.add_argument("--tp", type=float, default=C.TP_PCT)
    ap.add_argument("--sl", type=float, default=C.SL_PCT)
    a = ap.parse_args()
    cyc = cycles(a.timing, a.back_weeks)
    df = pd.DataFrame([run_cycle(c, a.tp, a.sl) for c in cyc])
    if "net" not in df:
        raise SystemExit("No cycle could be priced - run strategies/weekly_dc/scripts/download.py first.")
    st = stats(df)
    sm = pd.DataFrame([dict(timing=a.timing, back_weeks=a.back_weeks, tp=a.tp, sl=a.sl, **st)])
    ok = df.dropna(subset=["net"])
    yr = ok.groupby(pd.to_datetime(ok.exit).dt.year).agg(n=("net", "size"), net=("net", "sum"), gross=("gross", "sum"),
                                                          targets=("reason", lambda r: (r == "TARGET").sum()),
                                                          stops=("reason", lambda r: (r == "STOPLOSS").sum())).round()
    tag = "" if (a.tp, a.sl) == (C.TP_PCT, C.SL_PCT) else f"_tp{a.tp:g}_sl{a.sl:g}"
    if C.PRICE_RULE != "volume":
        tag += f"_{C.PRICE_RULE}"
    out = C.OUTPUT_DIR / f"WDC_{a.timing}_b{a.back_weeks}{tag}.xlsx"
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    notes = [C.TIMINGS[a.timing] + f"; bought legs {a.back_weeks} weekly expiries after the sold week (same strikes)",
             f"sold strikes = the weekly IC's ~{C.SOLD_DELTA:.2f} delta call + put; TP {a.tp:g}% / SL {a.sl:g}% of the net debit; 15:16 check "
             "incl. the entry day; 1 lot (sold week's lot for all four legs)",
             f"price rule: {C.PRICE_RULE} - " + ("only candles with volume: entry = real trade within "
             f"{C.ENTRY_FRESH_MIN} min of 11:16, 15:16 check = last real trade within {C.CHECK_FRESH_MIN} min before (else the check is skipped)"
             if C.PRICE_RULE == "volume" else "candle close incl. zero-volume candles (Breeze placeholder prices)"),
             "No entry filter. P&L net of approximate costs (8 orders); net_slip05 = after 0.5 pt per leg per fill; max_dd on closed trades in "
             "exit order; worst/best_pct_debit = the lowest/highest 15:16 mark while held.",
             f"entry_stale_legs = legs with no real trade (volume > 0) in the {C.STALE_TRADE_MIN} minutes up to 11:16 (Breeze repeats old prices in "
             "zero-volume candles); stale_entries = trades with at least one. Data flag only - the price rule is unchanged."]
    with pd.ExcelWriter(out) as xw:
        sm.to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame({"note": notes}).to_excel(xw, sheet_name="Summary", startrow=len(sm) + 2, index=False)
        yr.to_excel(xw, sheet_name="By_year")
        df.to_excel(xw, sheet_name="Trades", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 50)
    print(f"=== weekly double calendar {a.timing}, bought legs +{a.back_weeks} weeks -> {out}")
    print(sm.drop(columns=["timing"]).T.to_string(header=False))
    print(yr.to_string())


if __name__ == "__main__":
    main()
