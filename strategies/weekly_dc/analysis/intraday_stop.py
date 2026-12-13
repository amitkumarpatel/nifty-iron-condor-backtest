#!/usr/bin/env python3
"""Weekly double calendar, STOP WATCHED DURING THE DAY (user, 12-Dec-2026): stop = -1% of the capital one trade needs (MTM before charges),
checked every 1 / 5 / 15 minutes from 11:17 on the entry day to 15:16 on the exit day (09:15-15:29 on the days between); target = +0.5% of
capital checked at 15:16 (main) or also during the day (variant). Capital = engine.capital_rs (margin estimate + debit), as capital_tp_sl.py.

Intraday price = the last REAL trade (volume > 0) of each leg; a minute counts only if all four legs traded within FRESH_MIN minutes (the
two-weeks-out legs are thin - a stale bought-leg price would trigger false stops). The 15:16 checks and the Friday time exit use the engine's
volume rule. Exit at the prices of the minute the stop fires (no extra slippage beyond the 0.5-pt line). Entries, strikes and debits = the
engine's (complete data). Charges recomputed with the actual exit prices. All results after charges; 'after slip' = 0.5 pt per leg per fill.

Run:  python strategies/weekly_dc/analysis/intraday_stop.py   -> output/weekly_dc/WDC_intraday_stop.xlsx
"""
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_dc import config as C  # noqa: E402
from strategies.weekly_dc.analysis.vix_rising_filter import vix_features  # noqa: E402
from strategies.weekly_dc.common import cycles, held_days, leg  # noqa: E402
from strategies.weekly_dc.engine import _traded, check_px, run_cycle  # noqa: E402
from shared.pricing import order_costs  # noqa: E402

GRID = [time((555 + i) // 60, (555 + i) % 60) for i in range(375)]       # 09:15 .. 15:29
I1516 = GRID.index(time(15, 16))
I1116 = GRID.index(time(11, 16))
FRESH_MIN = 15
EVERY = [1, 5, 15]
FIT_END = pd.Timestamp("2023-12-31")


def day_matrix(keys, day):
    """(4 x 375 prices, 4 x 375 minutes since that leg's last real trade) for one day; NaN before the first trade."""
    P, A = np.full((4, 375), np.nan), np.full((4, 375), np.inf)
    g = pd.DatetimeIndex([datetime.combine(day, t) for t in GRID])
    for j, k in enumerate(keys):
        s = _traded(k, day)
        if s is None or not len(s):
            continue
        s = s[~s.index.duplicated(keep="last")]
        P[j] = s.reindex(g, method="ffill").values
        last = pd.Series(s.index, index=s.index).reindex(g, method="ffill")
        A[j] = np.where(last.isna().values, np.inf, (g.values - last.values).astype("timedelta64[s]").astype(float) / 60)
    return P, A


def simulate(c, base, every, target_intraday, sl_pct=C.CAP_SL_PCT, tp_pct=C.CAP_TP_PCT, tp_rs=None, sl_rs=None):
    """One trade with the intraday stop. base = run_cycle row (strikes, entry prices, debit, capital). tp_rs / sl_rs = fixed rupee MTM levels
    (override the % of capital)."""
    sgn = np.array([-1, -1, 1, 1])
    keys = [leg(c.front, base["ce"], "CE").key, leg(c.front, base["pe"], "PE").key, leg(c.back, base["ce"], "CE").key, leg(c.back, base["pe"], "PE").key]
    debit, qty, cap = base["debit"], c.qty, base["capital_rs"]
    tp_pts, sl_pts = tp_pct / 100 * cap / qty, sl_pct / 100 * cap / qty
    if tp_rs is not None:
        tp_pts = tp_rs / qty
    if sl_rs is not None:
        sl_pts = sl_rs / qty
    days = held_days(c)
    last_val, last_px, last_day = None, None, None
    for n, d in enumerate(days):
        P, A = day_matrix(keys, d)
        lo = I1116 + 1 if n == 0 else 0
        hi = I1516 if n == len(days) - 1 else 374
        for i in range(lo, hi + 1):
            if i != I1516 and (every is None or i % every):
                continue
            if i == I1516:
                now = [check_px(k, d) for k in keys]                      # the engine's 15:16 check (volume rule, 60 min)
                if None in now:
                    continue
                px = np.array(now)
            else:
                if not np.all(A[:, i] <= FRESH_MIN):
                    continue
                px = P[:, i]
            pnl = float(sgn @ px) - debit
            if i == I1516:
                last_val, last_px, last_day = pnl, px, d
            if pnl <= -sl_pts:
                return d, GRID[i], "STOPLOSS" if i != I1516 else "STOPLOSS 15:16", pnl, px, n + 1
            if pnl >= tp_pts and (target_intraday or i == I1516):
                return d, GRID[i], "TARGET", pnl, px, n + 1
    if last_val is None:
        return None
    return last_day, time(15, 16), "TIME", last_val, last_px, len([x for x in days if x <= last_day])


def stats(d, years):
    d = d.sort_values(["exit", "exit_time"])
    x = d.after.values
    eq = np.cumsum(x)
    e = pd.to_datetime(d.entry)
    yr = d.groupby(pd.to_datetime(d.exit).dt.year).after.sum()
    return dict(n=len(d), gross=int(d.gross.sum()), costs=int(d.cost.sum()), net=int(d.net.sum()), after_slip=int(x.sum()),
                max_dd=int((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()), worst=int(x.min()), win_pct=round((x > 0).mean() * 100, 1),
                targets=int((d.reason == "TARGET").sum()), stops_intraday=int((d.reason == "STOPLOSS").sum()),
                stops_1516=int((d.reason == "STOPLOSS 15:16").sum()), time=int((d.reason == "TIME").sum()),
                stop_trade_gross_avg=int(d.gross[d.reason.str.startswith("STOP")].mean()) if d.reason.str.startswith("STOP").any() else None,
                stop_overshoot_med_pct=round(float((d.gross / d.sl_rs)[d.reason.str.startswith("STOP")].median() * -100), 0)
                if d.reason.str.startswith("STOP").any() else None,
                target_trade_gross_avg=int(d.gross[d.reason == "TARGET"].mean()) if (d.reason == "TARGET").any() else None,
                exits_entry_day=int((d.days_held == 1).sum()), net_2021_23=int(x[(e <= FIT_END).values].sum()),
                net_2024_26=int(x[(e > FIT_END).values].sum()), losing_years=int((yr < 0).sum()))


def main():
    cyc = cycles()
    base = {}
    for c in cyc:
        r = run_cycle(c, cap_tp=1e6, cap_sl=1e6)          # entry, strikes, debit, capital only
        if pd.notna(r.get("net")):
            base[c.trade_id] = (c, r)
    print(f"{len(base)} priced weeks")
    runs = [("15:16 only (previous run)", None, False)] + [(f"stop every {e} min, target 15:16", e, False) for e in EVERY] + \
           [(f"stop + target every {e} min", e, True) for e in EVERY]
    rows, trades = [], {}
    for name, every, tgt in runs:
        out = []
        for tid, (c, r) in base.items():
            res = simulate(c, r, every, tgt)
            if res is None:
                continue
            d, t, why, pnl, px, nd = res
            legs = [("SELL", r["front_ce"]), ("SELL", r["front_pe"]), ("BUY", r["back_ce"]), ("BUY", r["back_pe"])]
            fills1 = [(s, p) for (s, _), p in zip(legs, px)]
            cost = order_costs(legs, c.qty, True) + order_costs(fills1, c.qty, False)
            gross = pnl * c.qty
            out.append(dict(trade_id=tid, entry=c.entry_date, exit=d, exit_time=t.strftime("%H:%M"), days_held=nd, reason=why, qty=c.qty,
                            debit=r["debit"], capital_rs=r["capital_rs"], tp_rs=round(C.CAP_TP_PCT / 100 * r["capital_rs"]),
                            sl_rs=round(C.CAP_SL_PCT / 100 * r["capital_rs"]), vix_prev=c.vix_prev, pnl_pts=round(pnl, 2),
                            gross=round(gross), cost=round(cost), net=round(gross - cost), after=round(gross - cost - r["slip_rs"])))
        df = pd.DataFrame(out)
        years = (pd.to_datetime(df.exit).max() - pd.to_datetime(df.entry).min()).days / 365.25
        rows.append(dict(run=name, filter="no filter", **stats(df, years)))
        F = vix_features(df.entry)
        for fname, m in (("VIX >= 15", df.vix_prev.values >= 15), ("VIX up > 10% in 5 days", F["vix_chg5"] > 10)):
            rows.append(dict(run=name, filter=fname, **stats(df[m], years)))
        trades[name] = df
        print(name, "done")
    R = pd.DataFrame(rows)
    out = C.OUTPUT_DIR / "WDC_intraday_stop.xlsx"
    with pd.ExcelWriter(out) as xw:
        R.to_excel(xw, sheet_name="Summary", index=False)
        for k, v in trades.items():
            v.to_excel(xw, sheet_name=k.replace(":", "")[:31], index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    print(R.to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
