"""Weekly iron condor strike picker: the call and put nearest SOLD_DELTA at 11:16 on the entry day, from each option's own price
(Black-Scholes implied vol -> delta, NIFTY spot at 11:16). Candidates SEARCH_AROUND strikes either side of an estimate from spot
and India VIX; the window moves out/in while the target is not bracketed. Each candidate is fetched for the entry day and the next
trading day in one call (the next day is usually needed later anyway).

Run:  python strategies/weekly_ic/scripts/select_strikes.py --timing mon_fri [--dry-run]
      -> data/weekly_ic/strike_sets/strikes_<timing>.csv, candidates in output/weekly_ic/strike_candidates_<timing>.csv"""
import argparse

import pandas as pd

from strategies.weekly_ic import config as C
from strategies.weekly_ic.common import (Fetcher, cache_file, held_days, leg, load_trades, strikes_file, years)
from shared.options_math import bs, implied_vol
from shared.pricing import price_at


def spot_at(day, fallback):
    px, q, _ = price_at(C.SPOT_KEY, day, C.ENTRY_TIME)
    return (px, q) if px else (fallback, "PREV_CLOSE")


def centre(t, opt, spot):
    vol = t.vix_prev / 100 * (C.CE_VOL_FACTOR if opt == "CE" else C.PE_VOL_FACTOR)
    T, step = years(t.entry_date, t.expiry), C.STRIKE_STEP
    grid = range(int(spot * 0.8) // step * step, int(spot * 1.2), step)
    return min(grid, key=lambda k: abs(abs(bs(spot, k, T, vol, opt)[1]) - C.SOLD_DELTA))


def first_chunk(t):
    return held_days(t)[:2]


def delta_rows(t, opt, strikes, spot, sq):
    out = []
    T = years(t.entry_date, t.expiry)
    for k in strikes:
        px, q, _ = price_at(leg(t.expiry, k, opt).key, t.entry_date, C.ENTRY_TIME)
        iv = implied_vol(px, spot, k, T, opt) if (px and spot and sq != "PREV_CLOSE") else None
        d = abs(bs(spot, k, T, iv, opt)[1]) if iv else None
        out.append(dict(trade_id=t.trade_id, entry_date=t.entry_date, expiry=t.expiry, opt_type=opt, strike=k, spot=spot,
                        spot_quality=sq, price=px, quality=q, iv=iv and round(iv, 4), delta=d and round(d, 4)))
    return out


def main():
    ap = argparse.ArgumentParser(description="Weekly iron condor: pick the ~30-delta sold strikes at 11:16")
    ap.add_argument("--timing", required=True, choices=list(C.TIMINGS))
    ap.add_argument("--dry-run", action="store_true", help="count the API calls (first window only), no login")
    a = ap.parse_args()
    T_ = load_trades(a.timing)
    F = Fetcher(a.dry_run)
    step, A = C.STRIKE_STEP, C.SEARCH_AROUND

    todo_spot = [t.entry_date for t in T_.itertuples() if not cache_file(C.SPOT_KEY, t.entry_date).exists()]
    F.run(spot_days=todo_spot)
    wins = {}                                  # (trade_id, opt) -> set of strikes searched
    todo = []
    for t in T_.itertuples():
        spot, _ = spot_at(t.entry_date, t.prev_close)
        for opt in ("CE", "PE"):
            mid = centre(t, opt, spot)
            ks = list(range(mid - A * step, mid + A * step + 1, step))
            wins[(t.trade_id, opt)] = set(ks)
            todo += [(leg(t.expiry, k, opt), first_chunk(t)) for k in ks
                     if not cache_file(leg(t.expiry, k, opt).key, t.entry_date).exists()]
    print(f"{len(T_)} trades: {len(todo_spot)} spot days + {len(todo)} option calls for the first window"
          + (f" (extension rounds add a few hundred at most)" if a.dry_run else ""))
    if a.dry_run:
        return
    F.run(legs=todo)

    by_id = {t.trade_id: t for t in T_.itertuples()}
    for rnd in range(C.MAX_EXTEND_ROUNDS):
        extra = []
        for (tid, opt), ks in wins.items():
            t = by_id[tid]
            spot, sq = spot_at(t.entry_date, t.prev_close)
            g = [r for r in delta_rows(t, opt, sorted(ks), spot, sq) if r["delta"] and r["quality"] in ("EXACT", "FFILL")]
            if not g:
                continue
            out_ = 1 if opt == "CE" else -1          # further out of the money = higher call / lower put strike
            if min(r["delta"] for r in g) > C.SOLD_DELTA:
                edge = max(ks) if opt == "CE" else min(ks)
            elif max(r["delta"] for r in g) < C.SOLD_DELTA:
                edge, out_ = (min(ks) if opt == "CE" else max(ks)), -out_
            else:
                continue
            new = [edge + out_ * step * n for n in range(1, A + 1)]
            ks.update(new)
            extra += [(leg(t.expiry, k, opt), first_chunk(t)) for k in new if not cache_file(leg(t.expiry, k, opt).key, t.entry_date).exists()]
        if not extra:
            break
        print(f"round {rnd + 1}: extending {len(extra)} candidates")
        F.run(legs=extra)
    print(f"API calls this run: {F.calls}")

    cand = []
    for (tid, opt), ks in wins.items():
        t = by_id[tid]
        spot, sq = spot_at(t.entry_date, t.prev_close)
        cand += delta_rows(t, opt, sorted(ks), spot, sq)
    cand = pd.DataFrame(cand)
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    cand.to_csv(C.OUTPUT_DIR / f"strike_candidates_{a.timing}.csv", index=False)
    ok = cand[cand.delta.notna() & cand.quality.isin(["EXACT", "FFILL"])]
    pick = (ok.assign(err=(ok.delta - C.SOLD_DELTA).abs()).sort_values("err")
              .groupby(["trade_id", "opt_type"], as_index=False).first())
    f = strikes_file(a.timing)
    f.parent.mkdir(parents=True, exist_ok=True)
    pick[["trade_id", "opt_type", "strike", "delta", "iv", "spot", "price", "quality"]].sort_values(["trade_id", "opt_type"]).to_csv(f, index=False)
    both = pick.groupby("trade_id").opt_type.nunique()
    print(f"Saved {len(pick)} strikes -> {f}; trades with both sides: {(both == 2).sum()} of {len(T_)}")
    for opt in ("CE", "PE"):
        o = pick[pick.opt_type == opt]
        if len(o):
            print(f"  {opt}: delta {o.delta.mean():.3f} (range {o.delta.min():.2f}-{o.delta.max():.2f}), "
                  f"{((o.strike - o.spot).abs() / o.spot * 100).mean():.2f}% from spot on average")


if __name__ == "__main__":
    main()
