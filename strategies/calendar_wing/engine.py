"""Calendar + wing: wing selection, model maximum profit and the daily-check simulation (see config.py for the rules)."""
import pandas as pd

from strategies.calendar_wing import config as C
from strategies.double_calendar.engine import spot, years, key, leg, exit_day, nd_close, ND   # noqa: F401  (shared helpers)
from shared.calendar import load_calendar, lot_size
from shared.options_math import bs, implied_vol
from shared.pricing import price_at, order_costs


def raw_rows(sets=None):
    """Cycles (id, dates, 50-pt strikes) of the double-calendar strike sets."""
    if C.ENTRY_WEEKS != 6:        # other entry timing: cycles from the double-calendar builder (dates only; strikes are re-picked)
        from strategies.double_calendar.engine import cycles
        R = pd.DataFrame([dict(id=i, entry_date=pd.Timestamp(e), front_expiry=pd.Timestamp(f), back_expiry=pd.Timestamp(b), ce=0, pe=0,
                               ce_delta=0.0, pe_delta=0.0) for i, e, f, b in cycles("2019-01-01", "2026-12-31")])
        return R.sort_values("entry_date").reset_index(drop=True)
    out = []
    for name in (sets or C.BASE_SETS):
        f = C.DC_STRIKE_SETS_DIR / f"strikes_{name}.csv"
        if f.exists():
            out.append(pd.read_csv(f, parse_dates=["entry_date", "front_expiry", "back_expiry"]))
    return pd.concat(out, ignore_index=True)


def _vix_iv(e):
    from strategies.double_calendar.engine import VIX
    v = VIX[VIX.index < pd.Timestamp(e)]
    return float(v.iloc[-1]) / 100 if len(v) else 0.15


def ranked_round(row, opt, n=None):
    """Round-STEP strikes of one side ranked by the Black-Scholes distance of their front delta from 0.30 (IV = mean IV of the cached
    50-pt candidates, else 15%). Used to decide which entry-day candles to fetch."""
    from strategies.double_calendar.engine import candidates, front_iv
    cyc = (row.id, row.entry_date.date(), row.front_expiry.date(), row.back_expiry.date())
    s, T, cand = candidates(cyc)
    iv = front_iv(cyc, cand[opt], opt) or _vix_iv(e_ := row.entry_date)
    grid = range(int(s * 0.8) // C.STEP * C.STEP, int(s * 1.2), C.STEP)
    return sorted(grid, key=lambda k: abs(abs(bs(s, k, T, iv, opt)[1]) - C.SOLD_DELTA))[: (n or C.N_RANKED)]


def pick_round(row, wing=None):
    """(ce, pe) round-STEP sold strikes: nearest 30Δ (own-IV delta inside DELTA_BAND) with a usable 11:16 price in the front AND back month
    (back > front) and a priced wing. None if a side has no such strike."""
    wing = C.WING if wing is None else wing
    e, fr, bk = row.entry_date.date(), row.front_expiry.date(), row.back_expiry.date()
    s = spot(e)
    T = years(e, fr, C.ENTRY_TIME)
    out = []
    for opt in ("CE", "PE"):
        best = None
        for k in ranked_round(row, opt, 8):
            pf, qf, _ = price_at(key(fr, k, opt), e, C.ENTRY_TIME)
            pb, qb, _ = price_at(key(bk, k, opt), e, C.ENTRY_TIME)
            if not (pf and pb and qf in ("EXACT", "FFILL") and qb in ("EXACT", "FFILL") and pb > pf):
                continue
            v = implied_vol(pf, s, k, T, opt)
            if not v:
                continue
            d = abs(bs(s, k, T, v, opt)[1])
            if not C.DELTA_BAND[0] <= d <= C.DELTA_BAND[1] or _wing_side(e, fr, opt, k, pf, wing) is None:
                continue
            if best is None or abs(d - C.SOLD_DELTA) < best[0]:
                best = (abs(d - C.SOLD_DELTA), k, d)
        if best is None:
            return None
        out.append(best[1:])
    return out


def load_rows(sets=None):
    """Cycles with the sold strikes to trade: the double-calendar strikes as they are (STEP 50) or re-picked on round strikes (STEP 100).
    Cycles with no usable round strike are dropped (printed)."""
    R = raw_rows(sets)
    if C.STEP < 100:
        return R
    keep, dropped = [], []
    for i, r in enumerate(R.itertuples()):
        p = pick_round(r)
        if p is None:
            dropped.append(r.id)
            continue
        keep.append(i)
        R.loc[i, ["ce", "pe", "ce_delta", "pe_delta"]] = [p[0][0], p[1][0], round(p[0][1], 4), round(p[1][1], 4)]
    if dropped:
        print(f"round-{C.STEP} strikes: {len(dropped)} of {len(R)} cycles have no usable strike yet (data not downloaded or unpriced): {dropped}")
    R = R.loc[keep].reset_index(drop=True)
    R[["ce", "pe"]] = R[["ce", "pe"]].astype(int)
    return R


def _wing_side(e, fr, opt, k, ps, wing):
    """(wing strike, price, note) for one side or None."""
    sgn = 1 if opt == "CE" else -1
    for off in (0,) + tuple(C.WING_FALLBACK):
        w = wing + off
        if w < min(50, C.STEP):
            continue
        hk = int(k + sgn * w)
        p, q, _ = price_at(key(fr, hk, opt), e, C.ENTRY_TIME)
        if p and q in ("EXACT", "FFILL") and p < ps:
            return hk, p, "" if off == 0 else f"wing {w}"
    return None


def pick_wing(row, wing=None):
    """{opt: (wing strike, entry price, note)} – the strike `wing` pts beyond the sold strike if it has a usable 11:16 price (EXACT/FFILL)
    below the sold leg's price, else the nearest fallback width. None if a side has no usable wing."""
    wing = C.WING if wing is None else wing
    e, fr = row.entry_date.date(), row.front_expiry.date()
    res = {}
    for opt, k in (("CE", row.ce), ("PE", row.pe)):
        ps, qs, _ = price_at(key(fr, k, opt), e, C.ENTRY_TIME)
        if not ps or qs not in ("EXACT", "FFILL"):
            return None
        h = _wing_side(e, fr, opt, k, ps, wing)
        if h is None:
            return None
        res[opt] = h
    return res


def legs_of(row, h):
    """[(position, expiry, strike, opt)] – per side: −2 front sold, +1 front wing, +1 back same strike."""
    fr, bk = row.front_expiry.date(), row.back_expiry.date()
    L = []
    for opt, k in (("CE", row.ce), ("PE", row.pe)):
        L += [(-C.SOLD_LOTS, fr, int(k), opt), (1, fr, h[opt][0], opt), (1, bk, int(k), opt)]
    return L


def model_profile(L, p0, e, tx):
    """(max profit, worst case) in points at the time-exit date over a ±15% spot grid, every leg at its own entry IV (sticky strike).
    None if an entry IV cannot be solved."""
    s0 = spot(e)
    ivs = []
    for (q, x, k, o), p in zip(L, p0):
        iv = implied_vol(p, s0, k, years(e, x, C.ENTRY_TIME), o)
        if not iv:
            return None
        ivs.append(iv)
    Tx = [max(years(tx, x, C.CHECK_TIME), 1e-6) for _, x, _, _ in L]
    v0 = sum(q * p for (q, *_), p in zip(L, p0))
    vals = [sum(q * bs(s0 * (1 + i / 400), k, T, iv, o)[0] for (q, _, k, o), T, iv in zip(L, Tx, ivs)) for i in range(-60, 61)]
    return max(vals) - v0, min(vals) - v0


def run(row, wing=None, mode=None, tp=None, sl=None, exit_dte=None, detail=False, skip_entry_day=False):
    """Simulate one cycle. tp / sl in % (None / >500 = no such exit). Returns dict or None (not priceable)."""
    mode = mode or C.TP_SL_MODE
    tp = C.TP_PCT if tp is None else tp
    sl = C.SL_PCT if sl is None else sl
    exit_dte = C.EXIT_DTE if exit_dte is None else exit_dte
    e, fr = row.entry_date.date(), row.front_expiry.date()
    h = pick_wing(row, wing)
    if not h:
        return None
    L = legs_of(row, h)
    p0 = [price_at(key(x, k, o), e, C.ENTRY_TIME)[0] for _, x, k, o in L]
    if None in p0:
        return None
    v0 = sum(q * p for (q, *_), p in zip(L, p0))             # > 0 = net debit
    qty = lot_size(fr)
    cal = load_calendar(e, fr)
    tx = exit_day(fr, cal, exit_dte)
    prof = model_profile(L, p0, e, tx)
    mp, worst_model = prof if prof else (None, None)
    s0 = spot(e)
    tp_pts = sl_pts = None
    if mode == "maxprofit" and mp and mp > 0:
        tp_pts, sl_pts = tp / 100 * mp, sl / 100 * mp
    elif mode == "debit":
        base = max(v0, 1.0)
        tp_pts, sl_pts = tp / 100 * base, sl / 100 * base
    elif mode == "rupees":                                    # tp / sl in Rs per lot-set (e.g. 5% / 10% of an assumed capital)
        tp_pts = None if tp is None else tp / qty
        sl_pts = None if sl is None else sl / qty
    elif mode == "capital" and C.MARGIN_K:
        cap = C.MARGIN_K * s0 * qty
        tp_pts, sl_pts = tp / 100 * cap / qty, sl / 100 * cap / qty
    if tp is None or (mode != "rupees" and tp > 500):
        tp_pts = None
    if sl is None or (mode != "rupees" and sl > 500):
        sl_pts = None
    reason, val, xd, path, bad = "TIME", None, tx, [], 0
    mfe, mae = 0.0, 0.0
    for d in [c for c in cal if e <= c <= tx]:
        now = [price_at(key(x, k, o), d, C.CHECK_TIME)[0] for _, x, k, o in L]
        if None in now or (skip_entry_day and d == e):
            continue
        if any(now[i + 1] >= now[i] for i in (0, 3)):           # wing priced at or above its sold leg = bad print: skip this check
            bad += 1
            continue
        v = sum(q * p for (q, *_), p in zip(L, now))
        pnl = v - v0
        val, xd = v, d
        mfe, mae = max(mfe, pnl), min(mae, pnl)
        path.append((d, round(pnl * qty), round(nd_close(d), 1) if nd_close(d) else None))
        if sl_pts is not None and pnl <= -sl_pts:
            reason = "STOPLOSS"; break
        if tp_pts is not None and pnl >= tp_pts:
            reason = "TARGET"; break
    if val is None:
        return None
    fills = [("BUY" if q > 0 else "SELL", p) for (q, *_), p in zip(L, p0) for _ in range(abs(q))]
    cost = order_costs(fills, qty, True) + order_costs(fills, qty, False)
    pnl = val - v0
    out = dict(id=row.id, entry=e, exit=xd, reason=reason, debit=v0, max_profit_pts=mp, worst_model_pts=worst_model,
               tp_pts=tp_pts, sl_pts=sl_pts, pnl_pts=pnl, qty=qty, gross=pnl * qty, cost=cost, net=pnl * qty - cost,
               days=(xd - e).days, mfe_pts=mfe, mae_pts=mae, bad_checks=bad, ce=row.ce, pe=row.pe,
               ce_wing=h["CE"][0], pe_wing=h["PE"][0], wing_note=" ".join(f"{o} {h[o][2]}" for o in h if h[o][2]))
    if detail:
        out["path"] = path
    return out
