"""Weekly iron condor engine: one trade = sold ~30-delta call + put, hedges `width` pts out, simulated with shared/spread_sim (same
price rule, 15:16 check incl. the entry day, stop before target, costs as the monthly condor). Per-side fallback strikes."""
import os

from strategies.weekly_ic import config as C
from strategies.weekly_ic.common import held_days, leg
from shared import spread_sim
from shared.pricing import price_at


def usable(lg, day):
    """11:16 price of a leg, or None (no price, or only a trade more than MAX_AFTER_MIN_AT_ENTRY minutes later)."""
    px, q, m = price_at(lg.key, day, C.ENTRY_TIME)
    return px if (px is not None and not (q == "AFTER" and abs(m) > C.MAX_AFTER_MIN_AT_ENTRY)) else None


def cover(lg, days):
    f = os.path.join(str(C.CACHE_DIR), lg.key)
    have = {z[:-4] for z in os.listdir(f)} if os.path.isdir(f) else set()
    return sum(d.isoformat() in have for d in days) / len(days)


def side_tries(k, opt, w):
    out = 1 if opt == "CE" else -1
    return ([(k, k + out * w, "")] + [(k + out * s, k + out * (s + w), f"spread {s:+d}") for s in C.FALLBACK_SHIFTS]
            + [(k, k + out * (w + z), f"hedge +{z}") for z in C.FALLBACK_HEDGE_EXTRA])


def side(t, opt, k, w, need_cover=True):
    """(sold, bought, note) of one side: the wanted pair, else the first fallback pair priced at 11:16 with hedge < sold (and, with
    need_cover, candles on >= MIN_COVER of the days held). None if nothing works."""
    days = held_days(t)
    for ks, kb, note in side_tries(k, opt, w):
        a, b = leg(t.expiry, ks, opt), leg(t.expiry, kb, opt)
        pa, pb = usable(a, t.entry_date), usable(b, t.entry_date)
        if pa and pb and pb < pa and (not need_cover or min(cover(a, days), cover(b, days)) >= C.MIN_COVER):
            return ks, kb, note
    return None


def run_trade(t, strikes, w, tp_pct=None, sl_pct=None):
    """One weekly condor. strikes = {"CE": k, "PE": k}. Returns a row dict (net etc. missing if it could not be priced)."""
    tp_pct = C.TP_PCT if tp_pct is None else tp_pct
    sl_pct = C.SL_PCT if sl_pct is None else sl_pct
    row = dict(trade_id=t.trade_id, entry=t.entry_date, exit_planned=t.exit_date, expiry=t.expiry, dte_entry=t.dte_entry,
               qty=t.qty, vix_prev=t.vix_prev, width=w)
    if not strikes:
        return {**row, "note": "no strikes"}
    a, b = side(t, "CE", strikes["CE"], w), side(t, "PE", strikes["PE"], w)
    if not a or not b:
        return {**row, "note": "no usable price"}
    legs = [(-1, "CE", a[0]), (1, "CE", a[1]), (-1, "PE", b[0]), (1, "PE", b[1])]
    exp = t.expiry.isoformat()
    dte = (t.expiry - t.exit_date).days
    r0 = spread_sim.run(t.entry_date, exp, legs, t.qty, exit_dte=dte, detail=True)
    if r0 is None:
        return {**row, "note": "no usable price"}
    cr = -r0["entry_val"]
    if cr <= 0:
        return {**row, "note": f"credit {cr:.2f} <= 0"}
    r = spread_sim.run(t.entry_date, exp, legs, t.qty, tp_pts=tp_pct / 100 * cr, sl_pts=sl_pct / 100 * cr, exit_dte=dte)
    wid = max(a[1] - a[0], b[0] - b[1])
    nonexact = sum(q != "EXACT" for _, q in r0["legs_entry"].values())
    return {**row, "sell_pe": b[0], "buy_pe": b[1], "sell_ce": a[0], "buy_ce": a[1],
            "note": " ".join(f"{o} {n}" for o, n in (("CE", a[2]), ("PE", b[2])) if n),
            "credit": round(cr, 2), "cw_pct": round(cr / wid * 100, 1), "max_loss_rs": round((wid - cr) * t.qty),
            "exit": r["exit_day"], "reason": r["reason"], "days_held": len([d for d in held_days(t) if d <= r["exit_day"]]),
            "pnl_pts": round(r["pnl_pts"], 2), "gross": round(r["gross"], 2), "cost": round(r["cost"], 2), "net": round(r["net"], 2),
            "slip_rs": C.SLIP_PTS * r["n_fills"] * t.qty, "entry_nonexact_legs": nonexact}
