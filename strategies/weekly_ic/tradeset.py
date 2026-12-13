"""Weekly iron condor trade sets: one trade per week for a timing (config.TIMINGS), with rough ~30-delta start strikes (previous
close and India VIX, Black-Scholes) that only centre the strike search (strikes.py picks the real ones from 11:16 prices).

Run:  python strategies/weekly_ic/scripts/make_trades.py --timing mon_fri [--from 2021-01-01 --to 2026-11-30]
      -> data/weekly_ic/trade_sets/trades_<timing>.csv   (trade id = entry date YYMMDD)"""
import argparse
from datetime import date, timedelta

import pandas as pd

from strategies.weekly_ic import config as C
from strategies.weekly_ic.common import calendar_end, load_calendar, weekly_expiries, weekly_lot, years, trades_file
from shared.options_math import bs


def schedule(timing: str, first: date, last: date) -> list:
    """[(entry, exit, expiry)] for entries in [first, last] whose exit is inside the known calendar."""
    end = calendar_end()
    days = load_calendar(first - timedelta(days=40), end)
    ds, xs = set(days), weekly_expiries(days)
    nxt = lambda d: next((x for x in days if x > d), None)          # noqa: E731
    out = []
    if timing == "mon_fri":
        m = first - timedelta(days=first.weekday())
        while m <= last:
            wk = [m + timedelta(days=i) for i in range(5)]
            tdays = [d for d in wk if d in ds]
            if tdays:
                entry, exit_ = tdays[0], tdays[-1]
                expiry = next((x for x in xs if x > m + timedelta(days=4)), None)
                if expiry and entry < exit_ and first <= entry <= last and exit_ <= end:
                    out.append((entry, exit_, expiry))
            m += timedelta(days=7)
    elif timing in ("exp_exp", "13_6"):
        ahead = 1 if timing == "exp_exp" else 2
        for i in range(len(xs) - ahead):
            entry = nxt(xs[i])
            expiry = xs[i + ahead]
            exit_ = expiry if timing == "exp_exp" else nxt(xs[i + 1])
            if entry and exit_ and first <= entry <= last and exit_ <= end:
                out.append((entry, exit_, expiry))
    else:
        raise SystemExit(f"Unknown timing '{timing}'. Known: {', '.join(C.TIMINGS)}")
    return out


def start_strike(spot, vol, T, opt):
    step = C.STRIKE_STEP
    grid = range(int(spot * 0.8) // step * step, int(spot * 1.2), step)
    return min(grid, key=lambda k: abs(abs(bs(spot, k, T, vol, opt)[1]) - C.SOLD_DELTA))


def build(timing: str, first: date, last: date) -> pd.DataFrame:
    nifty = pd.read_csv(C.INDEX_DAILY_CSV, parse_dates=["date"]).set_index("date").close.sort_index()
    vix = pd.read_csv(C.INDEX_DAILY["INDVIX"], parse_dates=["date"]).set_index("date").close.sort_index()
    rows = []
    for entry, exit_, expiry in schedule(timing, first, last):
        spot = nifty[nifty.index < pd.Timestamp(entry)].iloc[-1]
        v = vix[vix.index < pd.Timestamp(entry)].iloc[-1]
        T = years(entry, expiry)
        rows.append(dict(trade_id=int(entry.strftime("%y%m%d")), entry_date=entry, exit_date=exit_, expiry=expiry,
                         dte_entry=(expiry - entry).days, dte_exit=(expiry - exit_).days, qty=weekly_lot(expiry),
                         prev_close=round(spot, 2), vix_prev=v,
                         start_ce=start_strike(spot, v / 100 * C.CE_VOL_FACTOR, T, "CE"),
                         start_pe=start_strike(spot, v / 100 * C.PE_VOL_FACTOR, T, "PE")))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description="Weekly iron condor: build a trade set for one timing")
    ap.add_argument("--timing", required=True, choices=list(C.TIMINGS))
    ap.add_argument("--from", dest="first", default=C.FIRST_ENTRY)
    ap.add_argument("--to", dest="last", default=C.LAST_ENTRY)
    a = ap.parse_args()
    t = build(a.timing, date.fromisoformat(a.first), date.fromisoformat(a.last))
    f = trades_file(a.timing)
    f.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(f, index=False)
    print(t.head(3).to_string(index=False))
    print("...")
    print(t.tail(3).to_string(index=False))
    print(f"\n{len(t)} trades ({C.TIMINGS[a.timing]}) -> {f}")
    print(f"DTE at entry {t.dte_entry.value_counts().sort_index().to_dict()}; at exit {t.dte_exit.value_counts().sort_index().to_dict()}; "
          f"lots {t.qty.value_counts().to_dict()}")


if __name__ == "__main__":
    main()
