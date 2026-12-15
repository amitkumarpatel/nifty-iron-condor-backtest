"""Iron fly data from Breeze: NIFTY at entry, the entry-day candles of the strikes (with fallbacks), then every chosen leg from entry to
the time exit. Restart-safe: anything already in data/shared/cache is skipped. Two days per call.

Run:  python strategies/iron_fly/scripts/download.py --dry-run               (count the calls; no login)
      python strategies/iron_fly/scripts/download.py [--entry mon fri] [--wing 1000]
"""
import argparse
from types import SimpleNamespace

from shared.calendar import cache_file, contract_key, index_closes, load_calendar, time_exit_day
from shared.pricing import candles
from strategies.iron_fly import config as C
from strategies.iron_fly.common import load_cycles
from strategies.iron_fly.engine import pick


class Stop(Exception):
    pass


def leg(r, k, o):
    e = r.expiry.isoformat()
    return SimpleNamespace(expiry=e, opt_type=o, strike=int(k), key=contract_key(e, k, o))


def chunks(r, strikes):
    cal = load_calendar(r.entry_date, r.expiry)
    days = [d for d in cal if r.entry_date <= d <= time_exit_day(r.expiry, cal, C.EXIT_DTE)]
    out = []
    for k, o in strikes:
        lg = leg(r, k, o)
        need = [d for d in days if not cache_file(lg.key, d).exists()]
        out += [(lg, need[i:i + 2]) for i in range(0, len(need), 2)]
    return out


def estimate(cycles, wings):
    """Calls still needed; where the entry-minute NIFTY price is not cached yet the previous close stands in for it."""
    from shared.pricing import price_at
    cl, n = index_closes(), 0
    for r in cycles:
        spot = price_at(C.SPOT_KEY, r.entry_date, r.entry_time)[0]
        if not spot:
            n, spot = n + 1, cl[:str(r.entry_date)].iloc[-1]
        k, ks = int(round(spot / 100) * 100), set()
        for w in wings:
            legs = pick(r, w)[0]
            ks |= {(x[2], x[1]) for x in legs} if legs else {(k, "CE"), (k, "PE"), (k + w, "CE"), (k - w, "PE")}
        n += len(chunks(r, ks))
    return n


def main():
    ap = argparse.ArgumentParser(description="Download the iron fly legs (entry -> time exit)")
    ap.add_argument("--entry", nargs="*", default=list(C.ENTRIES), choices=list(C.ENTRIES))
    ap.add_argument("--wing", type=int, nargs="*", default=[C.WING])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cycles = [r for e in a.entry for r in load_cycles(e).itertuples()]
    for e in a.entry:
        print(f"  {e}: about {estimate(list(load_cycles(e).itertuples()), a.wing)} calls on its own (legs shared between entries are counted twice)")
    print(f"{len(cycles)} entries, wings {a.wing}; limit per day {C.DAILY_CALL_LIMIT}")
    if a.dry_run:
        return
    from shared.breeze_client import connect
    from shared.breeze_data import Api, fetch_chunk
    from strategies.iron_condor.strikes import fetch_spot_day
    api, errors = Api(connect()), []

    def get(r, lg, days):
        status, msg = fetch_chunk(api, lg, days)
        if status == "ERROR":
            errors.append((lg.key, str(days[0]), msg))
            if "session" in msg.lower() or "unauthor" in msg.lower():
                raise Stop(f"Session problem: {msg}. Generate a new session token and run again.")
        if api.calls % 100 == 0:
            print(f"  {api.calls} calls, errors {len(errors)}", flush=True)
        return status == "OK"

    try:
        for r in cycles:
            if not cache_file(C.SPOT_KEY, r.entry_date).exists():
                fetch_spot_day(api, r.entry_date)
            for w in a.wing:
                for _ in range(20):                       # entry-day candles until four priced legs are found
                    candles.cache_clear()
                    legs, note, todo = pick(r, w)
                    if not todo or not all([get(r, leg(r, k, o), [r.entry_date]) for k, o in todo]):
                        break
                if not legs:
                    print(f"  {r.trade_id} {r.entry_date}: {note}")
                    continue
                for lg, days in chunks(r, [(x[2], x[1]) for x in legs]):
                    get(r, lg, days)
        print("Done. Next: python strategies/iron_fly/scripts/backtest.py" if not errors else f"{len(errors)} calls failed - run again: {errors[:3]}")
    except Stop as e:
        print(e)
    except RuntimeError as e:
        if str(e) != "DAILY_LIMIT":
            raise
        print("Stopped at the daily call limit. Progress is saved - run again tomorrow with a new session token.")
    print(f"API calls this run: {api.calls}")
