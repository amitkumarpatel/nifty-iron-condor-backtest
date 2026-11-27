"""Double calendar backtest report: every cycle of a strike set, summary (n / net / drawdowns / PF / by year), variants of
target / stop / exit day, and the 10-day / VIX filters. Writes output/double_calendar/DC_backtest_<set>.xlsx.

Run: python strategies/double_calendar/scripts/backtest.py [--name dc30] [--tp 25 --sl 25 --exit-dte 7]
"""
import argparse

import pandas as pd

from strategies.double_calendar import config as C
from strategies.double_calendar.engine import run, ND

VIX = pd.read_csv(C.DATA_DIR / "shared" / "india_vix_daily.csv", parse_dates=["date"]).set_index("date").close


def features(e):
    c = ND.close[ND.index < pd.Timestamp(e)]
    v = VIX[VIX.index < pd.Timestamp(e)]
    return dict(move_10d=(c.iloc[-1] / c.iloc[-11] - 1) * 100, vix=v.iloc[-1], vix_ch10=(v.iloc[-1] / v.iloc[-11] - 1) * 100)


def stats(df):
    if not len(df):
        return dict(n=0)
    d = df.sort_values("exit")
    cum = d.net.cumsum()
    dd = (cum - cum.cummax().clip(lower=0)).min()
    w, l = d.net[d.net > 0].sum(), -d.net[d.net <= 0].sum()
    y = d.groupby(pd.to_datetime(d.exit).dt.year).net.sum()
    return dict(n=len(d), net=round(d.net.sum()), max_dd=round(dd), worst=round(d.net.min()), W=int((d.net > 0).sum()),
                targets=int((d.reason == "TARGET").sum()), stops=int((d.reason == "STOPLOSS").sum()),
                PF=round(w / l, 2) if l else None, losing_years=int((y < 0).sum()), avg_debit_pts=round(d.debit.mean(), 1),
                avg_days=round(d.days.mean(), 1))


def main():
    ap = argparse.ArgumentParser(description="Double calendar backtest")
    ap.add_argument("--name", default=C.STRIKE_SET)
    ap.add_argument("--tp", type=float, default=C.TP_PCT)
    ap.add_argument("--sl", type=float, default=C.SL_PCT)
    ap.add_argument("--exit-dte", default=C.EXIT_DTE, help="calendar days before front expiry, or fri")
    a = ap.parse_args()
    S = pd.read_csv(C.STRIKE_SETS_DIR / f"strikes_{a.name}.csv", parse_dates=["entry_date", "front_expiry", "back_expiry"])
    F = pd.DataFrame({r.id: features(r.entry_date) for r in S.itertuples()}).T
    base = []
    for r in S.itertuples():
        x = run(r, a.tp, a.sl, a.exit_dte)
        if x:
            base.append(dict(x, ce=r.ce, pe=r.pe, ce_delta=r.ce_delta, pe_delta=r.pe_delta, **F.loc[r.id].round(2).to_dict()))
    T = pd.DataFrame(base)
    rows = [dict(variant=f"base TP {a.tp:g}% SL {a.sl:g}% exit {a.exit_dte} DTE", **stats(T))]
    X = a.exit_dte
    for tp, sl, xd in ((15, 25, X), (25, 50, X), (50, 50, X), (999, 999, X), (25, 999, X), (15, 999, X), (35, 999, X)):
        V = pd.DataFrame([x for r in S.itertuples() if (x := run(r, tp, sl, xd))])
        rows.append(dict(variant=f"TP {'none' if tp > 500 else f'{tp}%'} SL {'none' if sl > 500 else f'{sl}%'} exit {xd} DTE", **stats(V)))
    for name, f in (("|10-day move| <= 2%", lambda x: abs(x.move_10d) <= 2), ("|10-day move| <= 2.5%", lambda x: abs(x.move_10d) <= 2.5),
                    ("VIX <= 15", lambda x: x.vix <= 15), ("VIX <= 18", lambda x: x.vix <= 18), ("VIX >= 13", lambda x: x.vix >= 13),
                    ("VIX fell > 10% in 10 days (skip)", lambda x: x.vix_ch10 >= -10)):
        rows.append(dict(variant=f"base + {name}", **stats(T[T.apply(f, axis=1)])))
    R = pd.DataFrame(rows)
    by = T.groupby(pd.to_datetime(T.exit).dt.year).agg(trades=("net", "size"), net=("net", "sum"), worst=("net", "min")).round(0)
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = C.OUTPUT_DIR / (f"DC_backtest_{a.name}.xlsx" if str(a.exit_dte) == "7" else f"DC_backtest_{a.name}_x{a.exit_dte}.xlsx")
    with pd.ExcelWriter(out) as w:
        pd.DataFrame({"Read me": [
            "Double calendar (NIFTY, 1 lot): first trading day after the previous monthly expiry at 11:16, sell the front-month ~30Δ call and put, "
            "buy the same strikes in the next monthly expiry. One check a day at 15:16 (entry day included): stop if P&L <= −SL% of the net debit, else "
            "target if >= +TP%, else time exit on the last trading day on/before front expiry − exit DTE. Costs approximate. Filters use NSE closes and "
            "India VIX before the entry day."]}).to_excel(w, sheet_name="Read me", index=False)
        R.to_excel(w, sheet_name="Summary", index=False)
        by.to_excel(w, sheet_name="By year")
        T.to_excel(w, sheet_name="Trades", index=False)
    pd.set_option("display.width", 250)
    print(R.to_string()); print(by.to_string()); print(f"Report saved: {out}")


if __name__ == "__main__":
    main()
