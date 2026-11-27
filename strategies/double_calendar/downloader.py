"""Double calendar data: (1) entry-day candidates for the ~30Δ strikes in both expiries, (2) the chosen four legs from entry to
the time exit. Restart-safe (cached contract-days are skipped)."""
import argparse

import pandas as pd

from strategies.double_calendar import config as C
from strategies.double_calendar.engine import exit_day, cycles, candidates, pick, leg, key, cache_file, fallback_strikes, front_iv
from shared.calendar import load_calendar, time_exit_day
from shared.pricing import candles


def front_ranked(cyc):
    """{opt: [strikes ordered by |front delta - SHORT_DELTA|]} from the cached front-month 11:16 prices."""
    from shared.options_math import bs, implied_vol
    from shared.pricing import price_at
    cid, e, fr, bk = cyc
    s, T, cand = candidates(cyc)
    out = {}
    for opt, ks in cand.items():
        r = []
        for k in ks:
            p, q, _ = price_at(key(fr, k, opt), e, C.ENTRY_TIME)
            v = implied_vol(p, s, k, T, opt) if (p and q in ("EXACT", "FFILL")) else None
            if v:
                r.append((abs(abs(bs(s, k, T, v, opt)[1]) - C.SHORT_DELTA), k))
        out[opt] = [k for _, k in sorted(r)]
    return out


def fetch(todo, dry):
    if dry or not todo:
        return 0
    from shared.breeze_client import connect
    from shared.breeze_data import Api, fetch_chunk
    api = Api(connect())
    try:
        for n, (lg, days) in enumerate(todo, 1):
            st, msg = fetch_chunk(api, lg, days)
            if st == "ERROR":
                print("  error", lg.key, days[0], msg)
            if n % 100 == 0:
                print(f"  {n}/{len(todo)}", flush=True)
    except RuntimeError as e:
        if str(e) != "DAILY_LIMIT":
            raise
        print("Stopped at the daily call limit - progress saved; run again tomorrow.")
        candles.cache_clear()
        raise SystemExit(1)
    candles.cache_clear()
    return api.calls


def main():
    ap = argparse.ArgumentParser(description="Double calendar: pick strikes and download candles")
    ap.add_argument("--from", dest="first", default="2021-01-01")
    ap.add_argument("--to", dest="last", default="2026-12-31")
    ap.add_argument("--name", default=None, help="strike set name (default DC_STRIKE_SET, e.g. dc30 / dc30_2019_2020)")
    ap.add_argument("--exit-dte", default=C.EXIT_DTE, help="calendar days before front expiry, or fri")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    name = a.name or C.STRIKE_SET
    cyc = cycles(a.first, a.last)
    # 1a) front-month candidates on the entry day
    todo = []
    for c in cyc:
        cid, e, fr, bk = c
        _, _, cand = candidates(c)
        for opt, ks in cand.items():
            todo += [(leg(fr, k, opt), [e]) for k in ks if not cache_file(leg(fr, k, opt).key, e).exists()]
    print(f"{len(cyc)} cycles; {len(todo)} front-month candidate calls")
    calls = fetch(todo, a.dry_run)
    # 1b) back month only for the 3 strikes per side nearest the target delta (front-month delta)
    todo = []
    for c in cyc:
        cid, e, fr, bk = c
        for opt, ks in front_ranked(c).items():
            todo += [(leg(bk, k, opt), [e]) for k in ks[:3] if not cache_file(leg(bk, k, opt).key, e).exists()]
    print(f"{len(todo)} back-month candidate calls" + (" (after 1a)" if a.dry_run else ""))
    calls += fetch(todo, a.dry_run)
    # 1c) fallback: for a side with no usable candidate, entry-day prices of the 100-pt strikes inside FALLBACK_DELTA (front, then back
    #     for the strikes whose front price gives a delta inside the band)
    if C.FALLBACK:
        from shared.options_math import bs, implied_vol
        from shared.pricing import price_at
        from strategies.double_calendar.engine import spot, years
        need = []
        for c in cyc:
            p = pick(c, fallback=False)
            if p:
                continue
            cid, e, fr, bk = c
            _, _, cand = candidates(c)
            fb = fallback_strikes(c, {o: front_iv(c, ks, o) for o, ks in cand.items()})
            need.append((c, fb))
        todo = [(leg(c[2], k, o), [c[1]]) for c, fb in need for o, ks in fb.items() for k in ks if not cache_file(leg(c[2], k, o).key, c[1]).exists()]
        print(f"fallback: {len(need)} cycles; {len(todo)} front-month calls")
        calls += fetch(todo, a.dry_run)
        todo = []
        lo, hi = C.FALLBACK_DELTA
        for c, fb in need:
            cid, e, fr, bk = c
            s, T = spot(e), years(e, fr, C.ENTRY_TIME)
            for o, ks in fb.items():
                for k in ks:
                    pf, qf, _ = price_at(key(fr, k, o), e, C.ENTRY_TIME)
                    v = implied_vol(pf, s, k, T, o) if (pf and qf in ("EXACT", "FFILL")) else None
                    if (v and lo <= abs(bs(s, k, T, v, o)[1]) <= hi) or (a.dry_run and not v):
                        if not cache_file(leg(bk, k, o).key, e).exists():
                            todo.append((leg(bk, k, o), [e]))
        print(f"fallback: {len(todo)} back-month calls" + (" (upper bound in a dry run)" if a.dry_run else ""))
        calls += fetch(todo, a.dry_run)
    # 2) pick and download the four legs to the time exit
    rows, todo2 = [], []
    for c in cyc:
        cid, e, fr, bk = c
        p = pick(c)
        if not p:
            print("  no usable strikes", cid); continue
        rows.append(dict(id=cid, entry_date=e, front_expiry=fr, back_expiry=bk, ce=p["CE"][0], pe=p["PE"][0],
                         ce_delta=p["CE"][1], pe_delta=p["PE"][1], note=" ".join(f"{o} {p[o][4]}" for o in ("CE", "PE") if p[o][4])))
        tx = exit_day(fr, load_calendar(e, fr), a.exit_dte)
        days = [d for d in load_calendar(e, fr) if e <= d <= tx]
        for x in (fr, bk):
            for opt, k in (("CE", p["CE"][0]), ("PE", p["PE"][0])):
                lg = leg(x, k, opt)
                need = [d for d in days if not cache_file(lg.key, d).exists()]
                todo2 += [(lg, need[i:i + 2]) for i in range(0, len(need), 2)]
    print(f"{len(rows)} cycles with strikes; {len(todo2)} candle calls"
          + (" (estimate: strikes picked from what is cached so far)" if a.dry_run else ""))
    calls += fetch(todo2, a.dry_run)
    if not a.dry_run:
        C.STRIKE_SETS_DIR.mkdir(parents=True, exist_ok=True)
        f = C.STRIKE_SETS_DIR / f"strikes_{name}.csv"
        pd.DataFrame(rows).to_csv(f, index=False)
        print(f"saved {f}; API calls {calls}")


if __name__ == "__main__":
    main()
