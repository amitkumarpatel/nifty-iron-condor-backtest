#!/usr/bin/env python3
"""Weekly double calendar with FIXED RUPEE target / stop, stop watched during the day (user, 12-Dec-2026).

MAIN rule (the user's weekly rule from the IC study): target = ₹500 NET - the MTM trigger is ₹500 + that trade's charges + 0.5-pt slippage
(8 fills), so a target exit keeps ≈ ₹500 after costs; stop = ₹1,000 MTM. Stop checked every 1 / 15 minutes (last real trade of each leg, all four
legs traded within 15 minutes) and at 15:16; target at 15:16 or also intraday. Grid: net targets ₹250 / 500 / 750 / 1,000 / 1,500 × stops
₹1,000 / 1,500 / 2,000 / 3,000. Same rupees every week (1 lot at that week's lot size). Engine entries / strikes / debits (complete data,
volume price rule). All results after charges; 'after slip' = 0.5 pt per leg per fill. Simulator = intraday_stop.simulate.

Run:  python strategies/weekly_dc/analysis/fixed_rs_intraday.py   -> output/weekly_dc/WDC_fixed_rs_intraday.xlsx
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_dc import config as C  # noqa: E402
from strategies.weekly_dc.analysis.intraday_stop import simulate, stats  # noqa: E402
from strategies.weekly_dc.analysis.vix_rising_filter import vix_features  # noqa: E402
from strategies.weekly_dc.common import cycles  # noqa: E402
from strategies.weekly_dc.engine import run_cycle  # noqa: E402
from shared.pricing import order_costs  # noqa: E402

NET_TARGETS = [250, 500, 750, 1000, 1500]
STOPS = [1000, 1500, 2000, 3000]
CHECKS = [("stop every 1 min, target 15:16", 1, False), ("stop + target every 1 min", 1, True),
          ("stop every 15 min, target 15:16", 15, False), ("stop + target every 15 min", 15, True), ("both at 15:16 only", None, False)]
MAIN = (500, 1000)


def run(base, net_tp, sl, every, tgt):
    out = []
    for tid, (c, r) in base.items():
        entry_cost = order_costs([("SELL", r["front_ce"]), ("SELL", r["front_pe"]), ("BUY", r["back_ce"]), ("BUY", r["back_pe"])], c.qty, True)
        trigger = net_tp + 2 * entry_cost + r["slip_rs"]               # exit charges ≈ entry charges
        res = simulate(c, r, every, tgt, tp_rs=trigger, sl_rs=sl)
        if res is None:
            continue
        d, t, why, pnl, px, nd = res
        legs = [("SELL", r["front_ce"]), ("SELL", r["front_pe"]), ("BUY", r["back_ce"]), ("BUY", r["back_pe"])]
        cost = entry_cost + order_costs([(s_, p) for (s_, _), p in zip(legs, px)], c.qty, False)
        gross = pnl * c.qty
        out.append(dict(trade_id=tid, entry=c.entry_date, exit=d, exit_time=t.strftime("%H:%M"), days_held=nd, reason=why, qty=c.qty,
                        debit=r["debit"], tp_rs=round(trigger), sl_rs=sl, vix_prev=c.vix_prev, pnl_pts=round(pnl, 2), gross=round(gross),
                        cost=round(cost), net=round(gross - cost), after=round(gross - cost - r["slip_rs"])))
    return pd.DataFrame(out)


def main():
    base = {}
    for c in cycles():
        r = run_cycle(c, cap_tp=1e6, cap_sl=1e6)
        if pd.notna(r.get("net")):
            base[c.trade_id] = (c, r)
    rows, main_trades = [], {}
    for name, every, tgt in CHECKS:
        for tp in NET_TARGETS:
            for sl in STOPS:
                df = run(base, tp, sl, every, tgt)
                years = (pd.to_datetime(df.exit).max() - pd.to_datetime(df.entry).min()).days / 365.25
                st = stats(df, years)
                rows.append(dict(check=name, net_target=tp, stop=sl, main="MAIN" if (tp, sl) == MAIN else "", filter="no filter",
                                 tp_trigger_med=int(df.tp_rs.median()), **st))
                if (tp, sl) == MAIN:
                    F = vix_features(df.entry)
                    for fname, m in (("VIX >= 15", df.vix_prev.values >= 15), ("VIX up > 10% in 5 days", F["vix_chg5"] > 10)):
                        rows.append(dict(check=name, net_target=tp, stop=sl, main="MAIN", filter=fname,
                                         tp_trigger_med=int(df.tp_rs.median()), **stats(df[m], years)))
                    main_trades[name] = df
        print(name, "done")
    R = pd.DataFrame(rows)
    out = C.OUTPUT_DIR / "WDC_fixed_rs_intraday.xlsx"
    with pd.ExcelWriter(out) as xw:
        R[R["filter"] == "no filter"].drop(columns="filter").to_excel(xw, sheet_name="Grid", index=False)
        R[R.main == "MAIN"].to_excel(xw, sheet_name="Main rule + filters", index=False)
        for k, v in main_trades.items():
            v.to_excel(xw, sheet_name=("Main " + k.replace(":", ""))[:31], index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    cols = ["check", "net_target", "stop", "filter", "n", "gross", "net", "after_slip", "max_dd", "worst", "win_pct", "targets", "stops_intraday",
            "stops_1516", "time", "target_trade_gross_avg", "stop_trade_gross_avg", "net_2021_23", "net_2024_26", "losing_years"]
    print(R[R.main == "MAIN"][cols].to_string(index=False))
    g = R[R["filter"] == "no filter"]
    print("positive after charges:", (g.net > 0).sum(), "of", len(g), "| after slip:", (g.after_slip > 0).sum())
    print(g.sort_values("net", ascending=False)[cols].head(8).to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
