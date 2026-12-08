"""Calendar + wing data: (1) entry-day 11:16 candles of the wing candidates (front month), (2) the chosen wings entry → time exit.
The sold and back-month legs come from the double-calendar download (checked here, fetched only if missing). Restart-safe."""
import argparse

import pandas as pd

from strategies.calendar_wing import config as C
from strategies.calendar_wing.engine import load_rows, raw_rows, ranked_round, pick_wing, legs_of, leg, key, exit_day
from strategies.double_calendar.downloader import fetch
from shared.calendar import cache_file, load_calendar


def main():
    ap = argparse.ArgumentParser(description="Calendar + wing: download the wing strikes' candles")
    ap.add_argument("--wing", type=int, default=C.WING)
    ap.add_argument("--exit-dte", type=int, default=C.EXIT_DTE)
    ap.add_argument("--dry-run", action="store_true", help="count calls only (no login)")
    a = ap.parse_args()
    # 1) entry-day candles: round-strike candidates (front + back month) and their wing candidates (front month)
    todo = []
    if C.STEP >= 100:
        for r in raw_rows().itertuples():
            e, fr, bk = r.entry_date.date(), r.front_expiry.date(), r.back_expiry.date()
            for opt in ("CE", "PE"):
                sgn = 1 if opt == "CE" else -1
                for k in ranked_round(r, opt):
                    todo += [(leg(x, k, opt), [e]) for x in (fr, bk)]
                    todo += [(leg(fr, k + sgn * (a.wing + off), opt), [e]) for off in (0,) + tuple(C.WING_FALLBACK) if a.wing + off >= C.STEP]
    else:
        for r in raw_rows().itertuples():
            e, fr = r.entry_date.date(), r.front_expiry.date()
            for opt, k in (("CE", r.ce), ("PE", r.pe)):
                sgn = 1 if opt == "CE" else -1
                todo += [(leg(fr, k + sgn * (a.wing + off), opt), [e]) for off in (0,) + tuple(C.WING_FALLBACK) if a.wing + off >= 50]
    seen, uniq = set(), []
    for lg, d in todo:
        if lg.key not in seen and not cache_file(lg.key, d[0]).exists():
            seen.add(lg.key); uniq.append((lg, d))
    print(f"{len(raw_rows())} cycles; {len(uniq)} entry-day candidate calls (step {C.STEP}, wing {a.wing})")
    calls = fetch(uniq, a.dry_run)
    S = load_rows()
    # 2) chosen wings (+ any missing sold / back candles) entry → exit
    todo2, rows, miss = [], [], 0
    for r in S.itertuples():
        e, fr = r.entry_date.date(), r.front_expiry.date()
        h = pick_wing(r, a.wing)
        if not h:
            miss += 1
            continue
        days = [d for d in load_calendar(e, fr) if e <= d <= exit_day(fr, load_calendar(e, fr), a.exit_dte)]
        for q, x, k, o in legs_of(r, h):
            lg = leg(x, k, o)
            need = [d for d in days if not cache_file(lg.key, d).exists()]
            todo2 += [(lg, need[i:i + 2]) for i in range(0, len(need), 2)]
        rows.append(dict(id=r.id, entry_date=r.entry_date.date(), front_expiry=fr, ce=r.ce, pe=r.pe, ce_wing=h["CE"][0], pe_wing=h["PE"][0],
                         note=" ".join(f"{o} {h[o][2]}" for o in h if h[o][2])))
    print(f"{len(rows)} cycles with wings ({miss} without a priced wing at entry); {len(todo2)} candle calls to the time exit"
          + (" (dry run: wings can only be picked where the entry candidates are already cached)" if a.dry_run else ""))
    calls += fetch(todo2, a.dry_run)
    if not a.dry_run:
        C.STRIKE_SETS_DIR.mkdir(parents=True, exist_ok=True)
        f = C.STRIKE_SETS_DIR / f"wings_w{a.wing}{C.SUFFIX}.csv"
        pd.DataFrame(rows).to_csv(f, index=False)
        print(f"saved {f}; API calls {calls}")


if __name__ == "__main__":
    main()
