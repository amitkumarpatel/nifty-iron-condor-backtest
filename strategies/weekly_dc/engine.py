"""Weekly double calendar engine: one cycle = sold week's call + put sold, the same strikes bought BACK_WEEKS later; one 15:16 check a day
incl. the entry day (stop before target), time exit on the exit day 15:16. Price rule (config PRICE_RULE): "volume" (default) = real trades
only (weekly_ic.common.real_price: last trade within ENTRY_FRESH_MIN / CHECK_FRESH_MIN, else the first shortly after); "candle" = shared
pricing.price_at (exact minute, else last candle before it that day, else first after, entry at most MAX_AFTER_MIN_AT_ENTRY minutes later).
Costs = shared/pricing.order_costs, entry at the entry prices and exit at the exit prices (8 orders)."""
import os

from strategies.weekly_dc import config as C
from strategies.weekly_dc.common import held_days, last_trade_minutes, leg
from strategies.weekly_ic.common import real_price, traded
from shared.pricing import order_costs, price_at


_traded = traded                   # real trades (volume > 0) of one contract-day; used by analysis/intraday_stop.py


def real_px(key, day, hhmm, before_min, after_min=None):
    """Last real trade at or before hh:mm within before_min, else the first within after_min (default ENTRY_FRESH_MIN) after. (px, quality)."""
    return real_price(key, day, hhmm, before_min, C.ENTRY_FRESH_MIN if after_min is None else after_min)


def check_px(key, day):
    if C.PRICE_RULE == "volume":
        return real_px(key, day, C.CHECK_TIME, C.CHECK_FRESH_MIN)[0]
    return price_at(key, day, C.CHECK_TIME)[0]


def usable(key, day):
    """(11:16 price or None, quality)."""
    if C.PRICE_RULE == "volume":
        return real_px(key, day, C.ENTRY_TIME, C.ENTRY_FRESH_MIN)
    px, q, m = price_at(key, day, C.ENTRY_TIME)
    if px is None or (q == "AFTER" and abs(m) > C.MAX_AFTER_MIN_AT_ENTRY):
        return None, q
    return px, q


def cover(key, days):
    f = os.path.join(str(C.CACHE_DIR), key)
    have = {z[:-4] for z in os.listdir(f)} if os.path.isdir(f) else set()
    return sum(d.isoformat() in have for d in days) / len(days)


def side_tries(k, opt):
    out = 1 if opt == "CE" else -1
    return [(k, "")] + [(k + out * s, f"{opt} strike {out * s:+d}") for s in C.FALLBACK_SHIFTS]


def side(c, opt, k, need_cover=True):
    """(strike, sold-week px, bought-week px, note, qualities) of one side: the IC strike, else the first fallback strike priced in both weeks at
    11:16 with the bought leg dearer than the sold leg (and, with need_cover, candles on >= MIN_COVER of the days held). None if none."""
    days = held_days(c)
    for s, note in side_tries(k, opt):
        f, b = leg(c.front, s, opt), leg(c.back, s, opt)
        (pf, qf), (pb, qb) = usable(f.key, c.entry_date), usable(b.key, c.entry_date)
        if pf and pb and pb > pf and (not need_cover or min(cover(f.key, days), cover(b.key, days)) >= C.MIN_COVER):
            return s, pf, pb, note, (qf, qb)
    return None


def capital_rs(c, debit):
    """Estimated capital for one calendar: extreme-loss margin on both sold legs + SPAN after the calendar benefit + the debit (rupees)."""
    notional = c.prev_close * c.qty
    return notional * (2 * C.MARGIN_ELM_PCT + C.MARGIN_SPAN_PCT) / 100 + debit * c.qty


def run_cycle(c, tp_pct=None, sl_pct=None, cap_tp=None, cap_sl=None):
    """One weekly double calendar. Returns a row dict (net etc. missing if it could not be priced).
    tp_pct / sl_pct = % of the net debit; cap_tp / cap_sl (if given) = % of the estimated capital (capital_rs) instead, MTM before charges."""
    tp_pct = C.TP_PCT if tp_pct is None else tp_pct
    sl_pct = C.SL_PCT if sl_pct is None else sl_pct
    row = dict(trade_id=c.trade_id, entry=c.entry_date, exit_planned=c.exit_date, front=c.front, back=c.back, dte_entry=c.dte_entry,
               back_dte_entry=c.back_dte_entry, qty=c.qty, vix_prev=c.vix_prev, ic_ce=c.ce, ic_pe=c.pe)
    a, b = side(c, "CE", c.ce), side(c, "PE", c.pe)
    if not a or not b:
        return {**row, "note": "no usable price"}
    legs = [(-1, c.front, a[0], "CE"), (-1, c.front, b[0], "PE"), (1, c.back, a[0], "CE"), (1, c.back, b[0], "PE")]
    keys = [leg(x, k, o).key for _, x, k, o in legs]
    p0 = [a[1], b[1], a[2], b[2]]
    debit = (a[2] - a[1]) + (b[2] - b[1])
    cap = capital_rs(c, debit)
    if cap_tp is not None:
        tp_pct = cap_tp / 100 * cap / (debit * c.qty) * 100
    if cap_sl is not None:
        sl_pct = cap_sl / 100 * cap / (debit * c.qty) * 100
    days = held_days(c)
    reason, val, xd, px1, worst, best, skipped = "TIME", None, None, None, 0.0, 0.0, 0
    for d in days:
        now = [check_px(k, d) for k in keys]
        if None in now:
            skipped += 1
            continue
        v = sum(q * p for (q, *_), p in zip(legs, now))          # bought minus sold = what closing the calendar returns
        pnl = v - debit
        val, xd, px1 = v, d, now
        worst, best = min(worst, pnl), max(best, pnl)
        if pnl <= -sl_pct / 100 * debit:
            reason = "STOPLOSS"
            break
        if pnl >= tp_pct / 100 * debit:
            reason = "TARGET"
            break
    if val is None:
        return {**row, "note": "no prices while held"}
    notes = [n for n in (a[3], b[3]) if n]
    if reason == "TIME" and xd != days[-1]:
        notes.append(f"last check {xd}")
    if skipped:
        notes.append(f"{skipped} check(s) skipped - no recent trade")
    if c.qty_back != c.qty:
        notes.append(f"lot {c.qty} sold week / {c.qty_back} bought week - equal quantity {c.qty}")
    ages = [last_trade_minutes(k, c.entry_date, C.ENTRY_TIME) for k in keys]
    stale = [a is None or a > C.STALE_TRADE_MIN for a in ages]
    fills0 = [("SELL" if q < 0 else "BUY", p) for (q, *_), p in zip(legs, p0)]
    fills1 = [("SELL" if q < 0 else "BUY", p) for (q, *_), p in zip(legs, px1)]
    cost = order_costs(fills0, c.qty, True) + order_costs(fills1, c.qty, False)
    pnl = val - debit
    return {**row, "ce": a[0], "pe": b[0], "note": "; ".join(notes),
            "front_ce": a[1], "back_ce": a[2], "front_pe": b[1], "back_pe": b[2],
            "debit": round(debit, 2), "debit_rs": round(debit * c.qty), "capital_rs": round(cap),
            "tp_rs": round(tp_pct / 100 * debit * c.qty), "sl_rs": round(sl_pct / 100 * debit * c.qty), "exit": xd, "reason": reason,
            "checks_skipped": skipped, "days_held": len([d for d in days if d <= xd]), "pnl_pts": round(pnl, 2), "pnl_pct_debit": round(pnl / debit * 100, 1),
            "worst_pct_debit": round(worst / debit * 100, 1), "best_pct_debit": round(best / debit * 100, 1),
            "gross": round(pnl * c.qty, 2), "cost": round(cost, 2), "net": round(pnl * c.qty - cost, 2),
            "slip_rs": C.SLIP_PTS * 8 * c.qty, "entry_nonexact_legs": sum(q != "EXACT" for q in a[4] + b[4]),
            "entry_stale_legs": sum(stale), "entry_stale": ", ".join(f"{n} {'no trade yet' if a is None else f'{a} min'}"
                                                                  for n, a, st in zip(("sold CE", "sold PE", "bought CE", "bought PE"), ages, stale) if st)}
