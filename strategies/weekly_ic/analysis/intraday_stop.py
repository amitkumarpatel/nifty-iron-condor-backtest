"""Weekly IC with the stop checked DURING the day (user idea, 10-Dec-2026: one 15:16 check lets stops overshoot to -112..-119% of credit).

Same trades, strikes and credit as the base report (output/weekly_ic/WIC_<timing>.xlsx). For every held day the four legs' 1-minute closes are
put on one minute grid (09:15..15:29; a leg with no candle yet carries its last price, from the day before or the 11:16 entry price).
Stop: combined P&L <= -SL% of credit at a check minute -> exit all legs at that minute's closes. Checks every N minutes (from 09:15; entry
day only after 11:16) plus always 15:16; the last day ends at 15:16 (time exit). Target: at 15:16 only ("tp_close") or at the same checks
("tp_intraday"). Costs = the base report's cost per trade; slip05 = 0.5 pt per leg per fill extra (a stop fill is worse than the close).

Run:  python strategies/weekly_ic/analysis/intraday_stop.py [--timing exp_exp]  -> output/weekly_ic/WIC_<timing>_intraday_stop.xlsx"""
import argparse
import sys
from datetime import datetime, time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shared.calendar import load_calendar  # noqa: E402
from shared.pricing import candles  # noqa: E402
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.report import stats  # noqa: E402

GRID = pd.date_range("2000-01-01 09:15", "2000-01-01 15:29", freq="1min").time
I1116, I1516 = list(GRID).index(time(11, 16)), list(GRID).index(time(15, 16))


def key(exp, k, o):
    return f"{C.INDEX}_{exp}_{int(k)}{o}"


CAP = False   # --cap: each vertical spread's value kept within [0, its width] (stale far-hedge prints can push it outside)


def paths(t):
    """-> list of (day, values array over GRID) for the combined condor value (short = +credit side), entry value."""
    exp = pd.Timestamp(t.expiry).strftime("%Y-%m-%d")
    legs = [(-1, key(exp, t.sell_ce, "CE")), (1, key(exp, t.buy_ce, "CE")), (-1, key(exp, t.sell_pe, "PE")), (1, key(exp, t.buy_pe, "PE"))]
    entry, last = pd.Timestamp(t.entry).date(), pd.Timestamp(t.exit_planned).date()
    days = [d for d in load_calendar(entry, last) if entry <= d <= last]
    carry, out = {}, []
    for d in days:
        tot = np.zeros(len(GRID))
        side = {}
        for p, k in legs:
            s = candles(k, d)
            idx = pd.to_datetime([datetime.combine(d, g) for g in GRID])
            v = (s.reindex(idx) if s is not None and len(s) else pd.Series(np.nan, index=idx)).ffill()
            if d == entry:   # entry price = the 11:16 close (or last before it); minutes before 11:16 unused
                v.iloc[:I1116 + 1] = v.iloc[:I1116 + 1].ffill().bfill()
            v = v.fillna(carry.get(k, np.nan))
            if v.isna().any():
                v = v.bfill()
            carry[k] = v.iloc[-1]
            tot += p * v.values
            side[k[-2:]] = side.get(k[-2:], 0) - p * v.values   # sold - bought = what the spread costs to close
        if CAP:
            wce, wpe = abs(t.buy_ce - t.sell_ce), abs(t.sell_pe - t.buy_pe)
            tot = -(np.clip(side["CE"], 0, wce) + np.clip(side["PE"], 0, wpe))
        out.append((d, tot))
    return out


def simulate(t, P, every, sl_pct, tp_mode, tp_pct=C.TP_PCT):
    v0 = P[0][1][I1116]
    cr = -v0
    sl, tp = sl_pct / 100 * cr, tp_pct / 100 * cr
    for n, (d, v) in enumerate(P):
        lastday = n == len(P) - 1
        lo = I1116 + 1 if n == 0 else 0
        for i in range(lo, I1516 + 1):
            chk = i == I1516 or (every and (i % every == 0))
            if not chk:
                continue
            pnl = v[i] - v0
            if np.isnan(pnl):
                continue
            if pnl <= -sl:
                return d, "STOPLOSS", pnl, GRID[i]
            if pnl >= tp and (tp_mode == "intraday" or i == I1516):
                return d, "TARGET", pnl, GRID[i]
            if lastday and i == I1516:
                return d, "TIME", pnl, GRID[i]
    return P[-1][0], "TIME", P[-1][1][I1516] - v0, GRID[I1516]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timing", default="exp_exp")
    ap.add_argument("--cap", action="store_true", help="keep each spread's value within [0, width]")
    a = ap.parse_args()
    global CAP
    CAP = a.cap
    base = C.OUTPUT_DIR / f"WIC_{a.timing}.xlsx"
    rows, summ = {}, []
    variants = [("15:16 only (base)", 0, 100, "close")] + [(f"every {m} min, SL 100%", m, 100, "close") for m in (60, 30, 15, 5, 1)] \
        + [(f"every {m} min, SL 100%, TP intraday", m, 100, "intraday") for m in (15, 5, 1)] \
        + [(f"every {m} min, SL {s}%", m, s, "close") for m in (15, 5) for s in (50, 75, 150)]
    for w in C.HEDGE_WIDTHS:
        B = pd.read_excel(base, f"Trades_h{w}").dropna(subset=["net"])
        cache = {t.trade_id: paths(t) for t in B.itertuples()}
        for name, every, sl, tpm in variants:
            out = []
            for t in B.itertuples():
                d, why, pnl, tm = simulate(t, cache[t.trade_id], every, sl, tpm)
                gross = pnl * t.qty
                out.append(dict(trade_id=t.trade_id, entry=t.entry, exit=d, exit_time=str(tm)[:5], reason=why, credit=t.credit,
                                cw_pct=t.cw_pct, max_loss_rs=t.max_loss_rs, pnl_pts=round(pnl, 2), pnl_pct_credit=round(pnl / t.credit * 100),
                                gross=round(gross), cost=t.cost, net=round(gross - t.cost), slip_rs=t.slip_rs, note=t.note))
            df = pd.DataFrame(out)
            st = stats(df)
            stops = df[df.reason == "STOPLOSS"]
            summ.append(dict(width=w, variant=name, **{k: st[k] for k in ("n", "net", "gross", "W", "L", "win_pct", "max_dd", "worst", "avg_win",
                                                                             "avg_loss", "PF", "targets", "stops", "time", "losing_years", "net_slip05")},
                             stop_median_pct=round(-stops.pnl_pct_credit.median()) if len(stops) else None,
                             stop_p90_pct=round(-stops.pnl_pct_credit.quantile(.9)) if len(stops) else None))
            rows[(w, name)] = df
            print(f"h{w} {name:38s} net {st['net']:>9,} gross {st['gross']:>9,} DD {st['max_dd']:>9,} worst {st['worst']:>7,} "
                  f"T/S/time {st['targets']}/{st['stops']}/{st['time']} stop med {summ[-1]['stop_median_pct']}%", flush=True)
    sm = pd.DataFrame(summ)
    out = C.OUTPUT_DIR / f"WIC_{a.timing}_intraday_stop{'_capped' if a.cap else ''}.xlsx"
    with pd.ExcelWriter(out) as xw:
        sm.to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame({"note": [__doc__]}).to_excel(xw, sheet_name="Summary", startrow=len(sm) + 2, index=False)
        for (w, name), df in rows.items():
            if name.startswith(("15:16", "every 5 min, SL 100%", "every 1 min, SL 100%")) and "TP" not in name:
                df.to_excel(xw, sheet_name=f"h{w} {name[:22]}".replace(":", "")[:31], index=False)
    print("->", out)


if __name__ == "__main__":
    main()
