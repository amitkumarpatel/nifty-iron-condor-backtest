"""Screen iron-fly rules on ESTIMATED prices (smile_prices.py) - decides what is worth downloading; not the backtest itself.
Run:  python strategies/iron_fly/analysis/screen_rules.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shared.calendar import load_calendar, time_exit_day  # noqa: E402
from shared.pricing import order_costs  # noqa: E402
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis.smile_prices import fits, price  # noqa: E402
from strategies.iron_fly.common import load_cycles  # noqa: E402
from strategies.iron_fly.engine import entry_features, run, table  # noqa: E402


def legs(f, spot, centre, wing):
    k = round((f["F"] if centre == "forward" else spot) / 100) * 100
    return [(-1, "CE", k), (-1, "PE", k), (1, "CE", k + wing), (1, "PE", k - wing)]


def paths(entry, centre, wing, last_dte=18):
    """One dict per cycle: entry data + [(day, P&L points at 15:16)]."""
    F, out = fits(), []
    for r in load_cycles(entry).itertuples():
        exp, f0 = r.expiry.isoformat(), None
        f0 = F.get((exp, r.entry_date, r.entry_time))
        if not f0 or f0["rms"] > 6:
            continue
        # spot at entry = forward discounted at the average NIFTY basis (6% a year): good to ~0.2%, only used to pick the centre strike
        spot = f0["F"] * np.exp(-.06 * f0["T"])
        L = legs(f0, spot, centre, wing)
        e = [price(f0, k, o) for _, o, k in L]
        cr = -sum(p * x for (p, _, _), x in zip(L, e))
        cal = load_calendar(r.entry_date, r.expiry)
        tx, path = time_exit_day(r.expiry, cal, last_dte), []
        for d in cal:
            if r.entry_date <= d <= tx:
                f = F.get((exp, d, C.CHECK_TIME))
                if f and f["rms"] <= 6:
                    path.append((d, cr + sum(p * price(f, k, o) for p, o, k in L)))
        if not path:
            continue
        cost = sum(order_costs([("BUY" if p > 0 else "SELL", x) for (p, _, _), x in zip(L, e)], r.lot, s) for s in (True, False))
        out.append(dict(id=r.trade_id, entry=r.entry_date, expiry=r.expiry, dte=r.dte, lot=r.lot, period=r.period, spot=spot, credit=cr,
                        cap=C.capital_used(spot, r.lot, cr, wing), cost=cost, path=path, **entry_features(r.entry_date)))
    return out


def show(title, items):
    print("\n" + title + "\n" + table(items).to_string(index=False))


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    for ent in C.ENTRIES:
        P = paths(ent, "spot", 1000)
        t = run(P)
        print(f"\n=== {ent}: {len(P)} cycles; credit avg {t.credit.mean():.0f} pts, capital avg Rs {t.cap.mean():,.0f}, 2% = {(t.cap / t.lot).mean() * .02:.0f} pts")
        show("target / stop, % of capital", [(f"TP{a} SL{b}", run(P, a, b)) for a, b in
             ((2, 2), (2, 4), (3, 3), (4, 2), (4, 4), (5, 5), (6, 6), (4, 8), (6, 10), (8, 8), (10, 10), (2, None), (4, None), (6, None), (10, None), (None, None))])
        show("target / stop, % of credit", [(f"TP{a} SL{b}", run(P, a, b, "credit")) for a, b in ((10, 10), (15, 15), (20, 20), (25, 25), (15, 30), (25, 50))])
        for nm, c, w in (("forward centre, wing 1000", "forward", 1000), ("spot, wing 700", "spot", 700), ("spot, wing 1500", "spot", 1500), ("forward, wing 1500", "forward", 1500)):
            Q = paths(ent, c, w)
            show(nm, [(f"TP{a} SL{b}", run(Q, a, b)) for a, b in ((2, 2), (4, 4), (6, 6), (6, None), (None, None))])
        for a, b in ((2, 2), (6, 6), (None, None)):
            t = run(P, a, b)
            show(f"entry filters on TP{a} SL{b}", [(n, t[m]) for n, m in (("all", t.lot > 0), ("|10d|<=2", t.m10.abs() <= 2), ("|10d|<=2.5", t.m10.abs() <= 2.5), ("|10d|>2", t.m10.abs() > 2),
                 ("VIX>=15", t.vix >= 15), ("VIX<15", t.vix < 15), ("VIX>=13", t.vix >= 13), ("VIX rising 10d", t.vix10 > 0), ("VIX falling 10d", t.vix10 <= 0), ("|10d|<=2 & VIX>=15", (t.m10.abs() <= 2) & (t.vix >= 15)))])
