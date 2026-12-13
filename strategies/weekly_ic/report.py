"""Weekly iron condor backtest report: every week, each hedge width on its own (no credit test, no filters - user, 10-Dec-2026).

Run:  python strategies/weekly_ic/scripts/backtest.py [--timing mon_fri exp_exp 13_6] [--tp 50] [--sl 100]
      -> output/weekly_ic/WIC_<timing>[_tp<TP>_sl<SL>].xlsx  (Summary, By_year, Trades_h<width>)"""
import argparse

import pandas as pd

from strategies.weekly_ic import config as C
from strategies.weekly_ic.common import load_strikes, load_trades, strikes_file
from strategies.weekly_ic.engine import run_trade


def stats(df: pd.DataFrame) -> dict:
    g = df.dropna(subset=["net"]).sort_values(["exit", "entry"])
    if not len(g):
        return dict(n=0)
    s = g.net
    eq = s.cumsum()
    dd = (eq - eq.cummax().clip(lower=0)).min()
    loss = s[s <= 0]
    yrs = g.groupby(pd.to_datetime(g.exit).dt.year).net.sum()
    return dict(n=len(s), net=round(s.sum()), gross=round(g.gross.sum()), costs=round(g.cost.sum()),
                W=int((s > 0).sum()), L=len(loss), win_pct=round((s > 0).mean() * 100, 1),
                max_dd=round(dd), worst=round(s.min()), best=round(s.max()), avg=round(s.mean()),
                avg_win=round(s[s > 0].mean()) if (s > 0).any() else 0, avg_loss=round(loss.mean()) if len(loss) else 0,
                PF=round(s[s > 0].sum() / -loss.sum(), 2) if len(loss) and loss.sum() else None,
                targets=int((g.reason == "TARGET").sum()), stops=int((g.reason == "STOPLOSS").sum()), time=int((g.reason == "TIME").sum()),
                losing_years=int((yrs < 0).sum()), net_slip05=round((s - g.slip_rs).sum()),
                credit_pts=round(g.credit.mean(), 1), cw_pct=round(g.cw_pct.mean(), 1), max_loss_rs=round(g.max_loss_rs.mean()),
                fallback=int((g.note.fillna("") != "").sum()), not_run=int(df.net.isna().sum()))


def main():
    ap = argparse.ArgumentParser(description="Weekly iron condor backtest (each hedge width on its own, no filters)")
    ap.add_argument("--timing", nargs="*", default=[t for t in C.TIMINGS if strikes_file(t).exists()])
    ap.add_argument("--widths", type=int, nargs="*", default=C.HEDGE_WIDTHS)
    ap.add_argument("--tp", type=float, default=C.TP_PCT)
    ap.add_argument("--sl", type=float, default=C.SL_PCT)
    a = ap.parse_args()
    if not a.timing:
        raise SystemExit("No strike sets yet - run make_trades.py, select_strikes.py and download.py first.")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    allsum = []
    for timing in a.timing:
        T_, S = load_trades(timing), load_strikes(timing)
        runs, summ = {}, []
        for w in a.widths:
            df = pd.DataFrame([run_trade(t, S.get(t.trade_id), w, a.tp, a.sl) for t in T_.itertuples()])
            runs[w] = df
            summ.append(dict(timing=timing, width=w, tp=a.tp, sl=a.sl, **stats(df)))
        sm = pd.DataFrame(summ)
        allsum.append(sm)
        yr = pd.DataFrame({f"h{w}": df.dropna(subset=["net"]).groupby(pd.to_datetime(df.dropna(subset=["net"]).exit).dt.year).net.sum().round()
                           for w, df in runs.items()})
        tag = "" if (a.tp, a.sl) == (C.TP_PCT, C.SL_PCT) else f"_tp{a.tp:g}_sl{a.sl:g}"
        out = C.OUTPUT_DIR / f"WIC_{timing}{tag}.xlsx"
        C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with pd.ExcelWriter(out) as xw:
            notes = pd.DataFrame({"note": [C.TIMINGS[timing], f"sold ~{C.SOLD_DELTA:.2f} delta call + put; hedges each width on its own; "
                                           f"TP {a.tp:g}% / SL {a.sl:g}% of credit; 15:16 check incl. entry day; 1 lot (weekly lot table)",
                                           "No credit test, no entry filter. P&L net of approximate costs; net_slip05 = after 0.5 pt per leg per fill.",
                                           "max_dd on closed trades in exit order; max_loss_rs = (width - credit) x lot, average."]})
            sm.to_excel(xw, sheet_name="Summary", index=False)
            notes.to_excel(xw, sheet_name="Summary", startrow=len(sm) + 2, index=False)
            yr.to_excel(xw, sheet_name="By_year")
            for w, df in runs.items():
                df.to_excel(xw, sheet_name=f"Trades_h{w}", index=False)
        print(f"\n=== {timing}: {C.TIMINGS[timing]} -> {out}")
        print(sm.drop(columns=["timing"]).to_string(index=False))
        print(yr.to_string())
    if len(allsum) > 1:
        print("\n=== all timings")
        print(pd.concat(allsum)[["timing", "width", "n", "net", "max_dd", "worst", "win_pct", "PF", "targets", "stops", "losing_years",
                                 "net_slip05", "credit_pts", "max_loss_rs"]].to_string(index=False))


if __name__ == "__main__":
    main()
