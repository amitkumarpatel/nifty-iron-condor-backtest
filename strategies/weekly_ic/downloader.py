"""Weekly iron condor candles: for every trade with picked strikes, the sold call and put plus the hedges at every width in
HEDGE_WIDTHS, from entry to exit (two days per call). Then fallback: a side with no usable 11:16 price gets its fallback candidates'
entry-day prices, and the pair chosen gets its full history. Restart-safe (cached contract-days are skipped).

Run:  python strategies/weekly_ic/scripts/download.py --timing mon_fri [--widths 150 100] [--dry-run]"""
import argparse

from strategies.weekly_ic import config as C
from strategies.weekly_ic.common import Fetcher, cache_file, chunks, held_days, leg, load_strikes, load_trades
from strategies.weekly_ic.engine import side, side_tries


def main():
    ap = argparse.ArgumentParser(description="Weekly iron condor: download the legs' 1-minute candles")
    ap.add_argument("--timing", required=True, choices=list(C.TIMINGS))
    ap.add_argument("--widths", type=int, nargs="*", default=C.HEDGE_WIDTHS)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    T_, S = load_trades(a.timing), load_strikes(a.timing)
    if not S:
        raise SystemExit(f"No strike set for '{a.timing}' - run strategies/weekly_ic/scripts/select_strikes.py --timing {a.timing} first.")
    F = Fetcher(a.dry_run)
    T_ = T_[T_.trade_id.isin(S)]
    todo, seen = [], set()
    for t in T_.itertuples():
        days = held_days(t)
        k = S[t.trade_id]
        strikes = {(k["CE"], "CE"), (k["PE"], "PE")}
        for w in a.widths:
            strikes |= {(k["CE"] + w, "CE"), (k["PE"] - w, "PE")}
        for s, o in sorted(strikes):
            lg = leg(t.expiry, s, o)
            for ch in chunks(lg, days):
                if (lg.key, ch[0]) not in seen:
                    seen.add((lg.key, ch[0]))
                    todo.append((lg, ch))
    print(f"{len(T_)} trades with strikes; {len(todo)} candle calls (widths {a.widths})")
    if a.dry_run:
        return
    F.run(legs=todo)

    # fallback: entry-day prices of the candidates for sides that fail, then the full history of the pair chosen
    need = []
    for t in T_.itertuples():
        for w in a.widths:
            for o in ("CE", "PE"):
                if side(t, o, S[t.trade_id][o], w) is None:
                    need.append((t, o, w))
    first = []
    for t, o, w in need:
        for ks, kb, _ in side_tries(S[t.trade_id][o], o, w):
            for s in (ks, kb):
                lg = leg(t.expiry, s, o)
                if not cache_file(lg.key, t.entry_date).exists():
                    first.append((lg, held_days(t)[:2]))
    first = list({(lg.key, d[0]): (lg, d) for lg, d in first}.values())
    print(f"fallback: {len(need)} sides without a usable pair; {len(first)} entry-day calls")
    F.run(legs=first)
    full = []
    for t, o, w in need:
        p = side(t, o, S[t.trade_id][o], w, need_cover=False)
        if p:
            for s in p[:2]:
                full += [(leg(t.expiry, s, o), ch) for ch in chunks(leg(t.expiry, s, o), held_days(t))]
    full = list({(lg.key, ch[0]): (lg, ch) for lg, ch in full}.values())
    print(f"fallback: {len(full)} calls for the chosen pairs")
    F.run(legs=full)
    print(f"API calls this run: {F.calls}")
    print(f"Done. Next: python strategies/weekly_ic/scripts/backtest.py --timing {a.timing}")


if __name__ == "__main__":
    main()
