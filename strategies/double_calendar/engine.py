"""Double calendar: cycles, strike selection, download list and backtest (shared by the three entry scripts)."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pandas as pd

from strategies.double_calendar import config as C
from shared.calendar import cache_file, contract_key, load_calendar, time_exit_day, lot_size
from shared.options_math import bs, implied_vol
from shared.pricing import price_at, order_costs

ND = pd.read_csv(C.DATA_DIR / "shared" / "nifty_daily.csv", parse_dates=["date"]).set_index("date")
VIX = pd.read_csv(C.DATA_DIR / "shared" / "india_vix_daily.csv", parse_dates=["date"]).set_index("date").close


def expiries():
    ex = set()
    for f in C.EXPIRY_FILES:
        if f.exists():
            ex |= set(pd.read_csv(f, parse_dates=["expiry"]).expiry.dt.date)
    return sorted(ex)


def cycles(first="2021-01-01", last="2026-12-31"):
    """[(id, entry_day, front_expiry, back_expiry)]; id = front expiry YYMM."""
    ex = expiries(); out = []
    for prev, fr, bk in zip(ex, ex[1:], ex[2:]):
        start = prev + timedelta(days=1) if not C.ENTRY_WEEKS else fr - timedelta(days=fr.weekday() + 7 * C.ENTRY_WEEKS)
        cal = load_calendar(start, fr)
        if not cal:
            continue
        e = cal[0]
        if pd.Timestamp(first).date() <= e <= pd.Timestamp(last).date():
            out.append((int(fr.strftime("%y%m")), e, fr, bk))
    return out


def exit_day(fr, cal, exit_dte):
    """Time-exit day: front expiry − exit_dte calendar days, or 'friN' = the Friday N weeks before the expiry week's Monday
    (fri1 = Friday of the week before the expiry week; previous trading day if that Friday is a holiday)."""
    x = str(exit_dte).lower()
    if x.startswith("fri"):
        f = fr - timedelta(days=fr.weekday() + 3 + 7 * (int(x[3:] or 1) - 1))
        return max(d for d in cal if d <= f)
    return time_exit_day(fr, cal, int(exit_dte))


def years(day, expiry, t):
    return (datetime.combine(expiry, datetime.strptime("15:30", "%H:%M").time())
            - datetime.combine(day, datetime.strptime(t, "%H:%M").time())) / timedelta(days=365)


def spot(day):
    p = price_at(C.SPOT_KEY, day, C.ENTRY_TIME)[0]
    if p:
        return p
    r = ND.loc[pd.Timestamp(day)] if pd.Timestamp(day) in ND.index else None
    return None if r is None else (r.open + r.close) / 2


def key(exp, k, opt):
    return contract_key(exp.strftime("%Y-%m-%d"), int(k), opt)


def leg(exp, k, opt):
    return SimpleNamespace(expiry=exp.strftime("%Y-%m-%d"), opt_type=opt, strike=int(k), key=key(exp, k, opt))


def candidates(cyc):
    """Entry-day candidate strikes per side around the Black-Scholes ~SHORT_DELTA estimate (13% IV first guess)."""
    cid, e, fr, bk = cyc
    s = spot(e)
    T = years(e, fr, C.ENTRY_TIME)
    iv0 = 0.13
    if C.IV_GUESS == "vix":
        v = VIX[VIX.index < pd.Timestamp(e)]
        iv0 = float(v.iloc[-1]) / 100 if len(v) else 0.13
    out = {}
    for opt in ("CE", "PE"):
        grid = range(int(s * 0.7) // 50 * 50, int(s * 1.3), 50)
        c = min(grid, key=lambda k: abs(abs(bs(s, k, T, iv0, opt)[1]) - C.SHORT_DELTA))
        out[opt] = list(range(c - C.SEARCH_AROUND * 50, c + C.SEARCH_AROUND * 50 + 1, 50))
    return s, T, out


def fallback_strikes(cyc, iv=None):
    """{opt: [100-pt strikes whose Black-Scholes front delta (at iv, default 15%) is roughly inside FALLBACK_DELTA]}."""
    cid, e, fr, bk = cyc
    s = spot(e); T = years(e, fr, C.ENTRY_TIME); lo, hi = C.FALLBACK_DELTA
    out = {}
    for opt in ("CE", "PE"):
        v = (iv or {}).get(opt) or 0.15
        grid = range(int(s * 0.8) // C.FALLBACK_STEP * C.FALLBACK_STEP, int(s * 1.2), C.FALLBACK_STEP)
        out[opt] = [k for k in grid if lo - 0.04 <= abs(bs(s, k, T, v, opt)[1]) <= hi + 0.04]
    return out


def front_iv(cyc, ks, opt):
    """Average IV of the priced front-month candidates of one side (None if none priced)."""
    cid, e, fr, bk = cyc
    s = spot(e); T = years(e, fr, C.ENTRY_TIME); v = []
    for k in ks:
        p, q, _ = price_at(key(fr, k, opt), e, C.ENTRY_TIME)
        x = implied_vol(p, s, k, T, opt) if (p and q in ("EXACT", "FFILL")) else None
        if x:
            v.append(x)
    return sum(v) / len(v) if v else None


def _rows(cyc, ks, opt, s, T, band=None):
    cid, e, fr, bk = cyc
    rows = []
    for k in ks:
        pf, qf, _ = price_at(key(fr, k, opt), e, C.ENTRY_TIME)
        pb, qb, _ = price_at(key(bk, k, opt), e, C.ENTRY_TIME)
        if pf and pb and qf in ("EXACT", "FFILL") and qb in ("EXACT", "FFILL") and pb > pf:
            v = implied_vol(pf, s, k, T, opt)
            if v:
                d = abs(bs(s, k, T, v, opt)[1])
                if band is None or band[0] <= d <= band[1]:
                    rows.append((abs(d - C.SHORT_DELTA), k, d, pf, pb))
    return rows


def pick(cyc, fallback=None):
    """{opt: (strike, front delta, front px, back px, note)} nearest SHORT_DELTA with a usable 11:16 price in BOTH expiries;
    with the fallback, a failing side may use a 100-pt strike inside FALLBACK_DELTA. None if a side still fails."""
    fallback = C.FALLBACK if fallback is None else fallback
    cid, e, fr, bk = cyc
    s, T, cand = candidates(cyc)
    fb = fallback_strikes(cyc, {o: front_iv(cyc, ks, o) for o, ks in cand.items()}) if fallback else {}
    res = {}
    for opt, ks in cand.items():
        rows, note = _rows(cyc, ks, opt, s, T), ""
        if not rows and fallback:
            rows, note = _rows(cyc, fb[opt], opt, s, T, C.FALLBACK_DELTA), "fallback"
        if not rows:
            return None
        _, k, d, pf, pb = min(rows)
        res[opt] = (k, round(d, 4), pf, pb, note)
    return res


def legs_of(row):
    fr, bk = row.front_expiry.date(), row.back_expiry.date()
    return [(-1, fr, row.ce, "CE"), (-1, fr, row.pe, "PE"), (1, bk, row.ce, "CE"), (1, bk, row.pe, "PE")]


def run(row, tp=None, sl=None, exit_dte=None, detail=False):
    """Simulate one cycle. Returns dict or None (no price)."""
    tp = C.TP_PCT if tp is None else tp
    sl = C.SL_PCT if sl is None else sl
    exit_dte = C.EXIT_DTE if exit_dte is None else exit_dte
    e, fr = row.entry_date.date(), row.front_expiry.date()
    L = legs_of(row)
    p0 = [price_at(key(x, k, o), e, C.ENTRY_TIME)[0] for _, x, k, o in L]
    if None in p0:
        return None
    debit = sum(-p if q < 0 else p for (q, *_), p in zip(L, p0))      # long minus short
    qty = lot_size(fr)
    cal = load_calendar(e, fr)
    tx = exit_day(fr, cal, exit_dte)
    reason, val, xd, path = "TIME", None, tx, []
    for d in [c for c in cal if e <= c <= tx]:
        now = [price_at(key(x, k, o), d, C.CHECK_TIME)[0] for _, x, k, o in L]
        if None in now:
            continue
        v = sum(-p if q < 0 else p for (q, *_), p in zip(L, now))
        pnl = v - debit
        val, xd = v, d
        path.append((d, pnl * qty, round(nd_close(d), 1) if nd_close(d) else None))
        if pnl <= -sl / 100 * debit:
            reason = "STOPLOSS"; break
        if pnl >= tp / 100 * debit:
            reason = "TARGET"; break
    if val is None:
        return None
    fills = [("SELL" if q < 0 else "BUY", p) for (q, *_), p in zip(L, p0)]
    cost = order_costs(fills, qty, True) + order_costs(fills, qty, False)
    out = dict(id=row.id, entry=e, exit=xd, reason=reason, debit=debit, pnl_pts=val - debit, qty=qty,
               gross=(val - debit) * qty, cost=cost, net=(val - debit) * qty - cost, days=(xd - e).days)
    if detail:
        out["path"] = path
    return out


def nd_close(d):
    return ND.close.get(pd.Timestamp(d))
