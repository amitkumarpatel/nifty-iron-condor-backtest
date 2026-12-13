"""Weekly double calendar candles: for every cycle, the sold week's and the bought week's call and put at the weekly IC's strikes, from entry
to exit (two days per Breeze call; the sold-week legs are mostly cached by the weekly IC download). Then fallback: a side without a usable
pair gets its fallback strikes' entry-day prices in both weeks, and the strike chosen gets its full history. Restart-safe.

Run:  python strategies/weekly_dc/scripts/download.py [--back-weeks 2] [--dry-run]"""
import argparse

from strategies.weekly_dc import config as C
from strategies.weekly_dc.common import Fetcher, cache_file, chunks, cycles, held_days, leg
from strategies.weekly_dc.engine import side, side_tries


def _dedupe(items):
    return list({(lg.key, ch[0]): (lg, ch) for lg, ch in items}.values())


def main():
    ap = argparse.ArgumentParser(description="Weekly double calendar: download the legs' 1-minute candles")
    ap.add_argument("--timing", default=C.TIMING, choices=list(C.TIMINGS))
    ap.add_argument("--back-weeks", type=int, default=C.BACK_WEEKS)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cyc = cycles(a.timing, a.back_weeks)
    if not cyc:
        raise SystemExit(f"No cycles - the weekly IC trade set and strike set for '{a.timing}' are needed (strategies/weekly_ic/scripts/"
                         "make_trades.py and select_strikes.py).")
    F = Fetcher(a.dry_run)
    todo = []
    for c in cyc:
        days = held_days(c)
        for k, o in ((c.ce, "CE"), (c.pe, "PE")):
            for x in (c.front, c.back):
                lg = leg(x, k, o)
                todo += [(lg, ch) for ch in chunks(lg, days)]
    todo = _dedupe(todo)
    print(f"{len(cyc)} cycles ({C.TIMINGS[a.timing]}; bought legs {a.back_weeks} weekly expiries later); {len(todo)} candle calls")
    if a.dry_run:
        print("(fallback strikes, if any are needed, add a few calls after the first pass)")
        return
    F.run(legs=todo)

    need = [(c, o, k) for c in cyc for k, o in ((c.ce, "CE"), (c.pe, "PE")) if side(c, o, k) is None]
    first = []
    for c, o, k in need:
        for s, _ in side_tries(k, o)[1:]:
            for x in (c.front, c.back):
                lg = leg(x, s, o)
                if not cache_file(lg.key, c.entry_date).exists():
                    first.append((lg, held_days(c)[:2]))
    first = _dedupe(first)
    print(f"fallback: {len(need)} side(s) without a usable pair; {len(first)} entry-day calls")
    F.run(legs=first)
    full = []
    for c, o, k in need:
        p = side(c, o, k, need_cover=False)
        if p:
            for x in (c.front, c.back):
                lg = leg(x, p[0], o)
                full += [(lg, ch) for ch in chunks(lg, held_days(c))]
    full = _dedupe(full)
    print(f"fallback: {len(full)} calls for the chosen strikes")
    F.run(legs=full)
    print(f"API calls this run: {F.calls}")
    print("Done. Next: python strategies/weekly_dc/scripts/backtest.py")


if __name__ == "__main__":
    main()
