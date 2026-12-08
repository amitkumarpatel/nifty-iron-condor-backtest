"""Calendar + wing backtest: every cycle, summary by period, TP/SL variants (pre-registered), filters, slippage.
Writes output/calendar_wing/CW_backtest_w<wing>.xlsx.   Run: python strategies/calendar_wing/scripts/backtest.py [--wing 100]
"""
import argparse

import pandas as pd

from strategies.calendar_wing import config as C
from strategies.calendar_wing.engine import run, load_rows, ND

VIX = pd.read_csv(C.DATA_DIR / "shared" / "india_vix_daily.csv", parse_dates=["date"]).set_index("date").close


def features(e):
    c = ND.close[ND.index < pd.Timestamp(e)]
    v = VIX[VIX.index < pd.Timestamp(e)]
    return dict(move_10d=(c.iloc[-1] / c.iloc[-11] - 1) * 100, vix=v.iloc[-1])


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
                PF=round(w / l, 2) if l else None, losing_years=int((y < 0).sum()), avg_debit=round(d.debit.mean(), 1),
                avg_maxprofit=round(d.max_profit_pts.mean(), 1) if d.max_profit_pts.notna().any() else None, avg_days=round(d.days.mean(), 1))


def trades(S, **kw):
    out = []
    for r in S.itertuples():
        x = run(r, **kw)
        if x:
            out.append(dict(x, period="2019-20" if r.entry_date.year < 2021 else "2021-26"))
    return pd.DataFrame(out)


def block(label, T):
    rows = [dict(variant=label, period="ALL", **stats(T))]
    for p, g in T.groupby("period"):
        rows.append(dict(variant=label, period=p, **stats(g)))
    return rows


def main():
    ap = argparse.ArgumentParser(description="Calendar + wing backtest")
    ap.add_argument("--wing", type=int, default=C.WING)
    ap.add_argument("--mode", default=C.TP_SL_MODE)
    ap.add_argument("--tp", type=float, default=C.TP_PCT)
    ap.add_argument("--sl", type=float, default=C.SL_PCT)
    ap.add_argument("--exit-dte", type=int, default=C.EXIT_DTE)
    a = ap.parse_args()
    S = load_rows()
    k = dict(wing=a.wing, exit_dte=a.exit_dte)
    T = trades(S, mode=a.mode, tp=a.tp, sl=a.sl, **k)
    F = pd.DataFrame({r.id: features(r.entry_date) for r in S.itertuples()}).T
    T = T.join(F.round(2), on="id")
    rows = block(f"USER RULE: {a.mode} TP {a.tp:g}% SL {a.sl:g}%, exit {a.exit_dte} DTE", T)
    # pre-registered grid first; the rows after 'debit none/none' were added AFTER seeing the first results (exploratory)
    grid = [("maxprofit", 50, 999), ("maxprofit", 25, 100), ("maxprofit", 25, 999), ("maxprofit", 100, 100),
            ("debit", 50, 100), ("debit", 25, 100), ("debit", 25, 999), ("debit", 15, 999),
            ("debit", 999, 999),
            ("maxprofit", 50, 200), ("maxprofit", 100, 999), ("debit", 50, 999), ("debit", 75, 999), ("debit", 50, 150),
            ("rupees", 7500, 15000), ("rupees", 5000, 10000), ("rupees", 7500, 999999)]
    if C.MARGIN_K:
        grid += [("capital", 5, 10), ("capital", 5, 999)]
    for mode, tp, sl in grid:
        V = trades(S, mode=mode, tp=tp, sl=sl, **k)
        none_at = 1e5 if mode == "rupees" else 500
        u, pc = ("Rs ", "") if mode == "rupees" else ("", "%")
        fmt = lambda x: "none" if x > none_at else f"{u}{x:g}{pc}"
        rows += block(f"{mode} TP {fmt(tp)} SL {fmt(sl)}", V)
    rows += block("user rule, no check on the entry day", trades(S, mode=a.mode, tp=a.tp, sl=a.sl, skip_entry_day=True, **k))
    for name, f in (("|10-day move| <= 2%", lambda x: abs(x.move_10d) <= 2), ("VIX >= 15", lambda x: x.vix >= 15)):
        rows += block(f"user rule + {name}", T[T.apply(f, axis=1)])
    for slip in (0.5, 1.0, 2.0):
        C.COSTS["slippage_pts_per_leg"] = slip
        rows += block(f"user rule, slippage {slip} pt/leg/fill", trades(S, mode=a.mode, tp=a.tp, sl=a.sl, **k))
    C.COSTS["slippage_pts_per_leg"] = 0.0
    R = pd.DataFrame(rows)
    by = T.groupby(pd.to_datetime(T.exit).dt.year).agg(trades=("net", "size"), net=("net", "sum"), worst=("net", "min")).round(0)
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = C.OUTPUT_DIR / f"CW_backtest_w{a.wing}{C.SUFFIX}{'' if a.exit_dte == 18 else f'_x{a.exit_dte}'}.xlsx"
    skipped = [r.id for r in S.itertuples() if r.id not in set(T.id)]
    with pd.ExcelWriter(out) as w:
        pd.DataFrame({"Read me": [
            f"Calendar + wing (NIFTY, 1 lot-set): per side sell 2 front-month ~30Δ, buy 1 front-month {a.wing} pts further out, buy 1 back-month same strike as the "
            "sold leg. Entry = condor Monday 11:16 (43 DTE); sold / back strikes = double-calendar VIX-centred set. Daily 15:16 check incl. entry day; time exit 18 DTE. "
            "TP / SL base: maxprofit = Black-Scholes maximum profit at the exit date (entry IVs per leg); debit = net debit; capital = MARGIN_K x NIFTY x lot. "
            "Costs approximate. Skipped cycles (no priced leg): " + ", ".join(map(str, skipped))]}).to_excel(w, sheet_name="Read me", index=False)
        R.to_excel(w, sheet_name="Summary", index=False)
        by.to_excel(w, sheet_name="By year")
        T.to_excel(w, sheet_name="Trades", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
    print(R.to_string()); print(by.to_string()); print("skipped cycles:", skipped); print(f"Report saved: {out}")


if __name__ == "__main__":
    main()
