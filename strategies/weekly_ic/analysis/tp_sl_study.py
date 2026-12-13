"""Weekly IC: which target / stop fit a 4–6-day trade? (user request 11-Dec-2026: the monthly TP 50% / SL 100% looks wrong for weeklies.)

Same trades, strikes and credit as the base report (output/weekly_ic/WIC_<timing>.xlsx); minute paths from intraday_stop.paths with each
spread's value capped at its width (stale far-hedge prints). Two parts:
  1. Excursions – per trade the best (MFE) and worst (MAE) P&L as % of credit, at the 15:16 checks and intraday, and the final P&L.
  2. Grid – TP {10..60, none} × SL {50..300, none}, checked at 15:16 only or every 15 min (target and stop both), net after the base
     report's cost per trade; by period (2021–23 = fit, 2024–26 = test, and the reverse) so the choice can be checked out of sample.

Run:  python strategies/weekly_ic/analysis/tp_sl_study.py --timing mon_fri  -> output/weekly_ic/WIC_<timing>_tp_sl_study.xlsx"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.analysis import intraday_stop as IS  # noqa: E402
from strategies.weekly_ic.report import stats  # noqa: E402

TPS = [10, 15, 20, 25, 30, 35, 40, 50, 60, None]
SLS = [50, 75, 100, 150, 200, 300, None]
MODES = {"15:16": 0, "15 min": 15}
BIG = 1e9


def excursion(t, P):
    v0 = P[0][1][IS.I1116]
    cr = -v0
    close, intra = [], []
    for n, (d, v) in enumerate(P):
        lo = IS.I1116 + 1 if n == 0 else 0
        close.append(v[IS.I1516] - v0)
        intra.extend(v[lo:IS.I1516 + 1] - v0)
    close, intra = np.array(close) / cr * 100, np.array(intra) / cr * 100
    return dict(trade_id=t.trade_id, entry=t.entry, credit=t.credit, mfe_close=close.max(), mae_close=close.min(),
                mfe_intraday=np.nanmax(intra), mae_intraday=np.nanmin(intra), final=close[-1])


def run_grid(B, cache, w):
    rows, trades = [], {}
    for mode, every in MODES.items():
        for tp in TPS:
            for sl in SLS:
                out = []
                for t in B.itertuples():
                    d, why, pnl, tm = IS.simulate(t, cache[t.trade_id], every, sl if sl else BIG, "intraday" if every else "close",
                                                  tp_pct=tp if tp else BIG)
                    gross = pnl * t.qty
                    out.append(dict(trade_id=t.trade_id, entry=t.entry, exit=d, exit_time=str(tm)[:5], reason=why, credit=t.credit, cw_pct=t.cw_pct, max_loss_rs=t.max_loss_rs, note=t.note,
                                    pnl_pts=round(pnl, 2), gross=round(gross), cost=t.cost, net=round(gross - t.cost), slip_rs=t.slip_rs))
                df = pd.DataFrame(out)
                yr = pd.to_datetime(df.exit).dt.year
                st = stats(df)
                r = dict(width=w, check=mode, tp=tp or "none", sl=sl or "none",
                         **{k: st[k] for k in ("n", "net", "gross", "max_dd", "worst", "win_pct", "PF", "targets", "stops", "time",
                                               "losing_years", "net_slip05")},
                         net_2021_23=int(df.net[yr <= 2023].sum()), net_2024_26=int(df.net[yr >= 2024].sum()),
                         gross_per_trade=round(df.gross.mean()), cost_per_trade=round(df.cost.mean()))
                rows.append(r)
                trades[(w, mode, tp, sl)] = df
    return pd.DataFrame(rows), trades


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timing", default="mon_fri")
    a = ap.parse_args()
    IS.CAP = True
    base = C.OUTPUT_DIR / f"WIC_{a.timing}.xlsx"
    grids, exc = [], []
    for w in C.HEDGE_WIDTHS:
        B = pd.read_excel(base, f"Trades_h{w}").dropna(subset=["net"])
        cache = {t.trade_id: IS.paths(t) for t in B.itertuples()}
        e = pd.DataFrame([excursion(t, cache[t.trade_id]) for t in B.itertuples()])
        e.insert(0, "width", w)
        exc.append(e)
        g, _ = run_grid(B, cache, w)
        grids.append(g)
        print(f"h{w}: done", flush=True)
    E, G = pd.concat(exc), pd.concat(grids)
    # excursion summary: share of trades whose best / worst point reached a level
    lv = [10, 20, 25, 30, 40, 50, 60, 75]
    es = []
    for w, e in E.groupby("width"):
        for col in ("mfe_close", "mfe_intraday"):
            es.append(dict(width=w, measure=col, **{f">= +{x}%": round((e[col] >= x).mean() * 100) for x in lv}, median=round(e[col].median())))
        for col in ("mae_close", "mae_intraday"):
            es.append(dict(width=w, measure=col, **{f">= +{x}%": round((e[col] <= -x).mean() * 100) for x in lv}, median=round(e[col].median())))
        es.append(dict(width=w, measure="final (time exit, no TP/SL)", median=round(e.final.median())))
    ES = pd.DataFrame(es)
    out = C.OUTPUT_DIR / f"WIC_{a.timing}_tp_sl_study.xlsx"
    with pd.ExcelWriter(out) as xw:
        G.sort_values(["width", "check", "net"], ascending=[True, True, False]).to_excel(xw, sheet_name="Grid", index=False)
        ES.to_excel(xw, sheet_name="Excursions summary", index=False)
        E.round(1).to_excel(xw, sheet_name="Excursions per trade", index=False)
        pd.DataFrame({"note": [__doc__]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 250)
    print(ES.to_string(index=False))
    for (w, m), g in G.groupby(["width", "check"]):
        print(f"\n== h{w} check {m}: top 8 by net")
        print(g.sort_values("net", ascending=False).head(8)[["tp", "sl", "net", "gross", "max_dd", "worst", "PF", "targets", "stops", "time",
                                                             "net_2021_23", "net_2024_26", "gross_per_trade", "net_slip05"]].to_string(index=False))
    print("->", out)


if __name__ == "__main__":
    main()
