"""Iron fly engine on cached Breeze candles: picks the strikes (with fallbacks), builds the daily 15:16 P&L path of every cycle,
applies target / stop / time exit, and summarises. One path per cycle, so any rule can be tested without reading prices again."""
import numpy as np
import pandas as pd

from shared.calendar import cache_file, contract_key, index_closes, load_calendar, time_exit_day
from shared.pricing import order_costs, price_at
from strategies.iron_fly import config as C
from strategies.iron_fly.common import load_cycles

CL = index_closes()
VIX = pd.read_csv(C.INDEX_DAILY["INDVIX"], parse_dates=["date"]).set_index("date").close


def entry_price(r, opt, k):
    """(price, quality) at the entry minute; price None = unusable; quality NOT_DOWNLOADED = must be fetched first."""
    px, q, m = price_at(contract_key(r.expiry.isoformat(), k, opt), r.entry_date, r.entry_time)
    if q == "STALE" or (q == "AFTER" and abs(m) > C.MAX_AFTER_MIN_AT_ENTRY):
        return None, q
    return px, q


def pick(r, wing):
    """Strikes of one cycle: round-100 centre nearest to NIFTY at the entry minute, wings `wing` points away; next strikes when a leg has no
    price. Returns (legs [(pos, opt, strike, price, quality)] or None, note, contracts still to download for the entry day)."""
    spot = price_at(C.SPOT_KEY, r.entry_date, r.entry_time)[0]
    if not spot:
        return None, "no NIFTY price", []
    base = int(round(spot / C.CENTRE_STEP) * C.CENTRE_STEP)
    shifts = sorted(C.CENTRE_SHIFTS, key=lambda s: abs(base + s - spot))
    for s in shifts:
        k = base + s
        sold = {o: entry_price(r, o, k) for o in ("CE", "PE")}
        miss = [(k, o) for o, (_, q) in sold.items() if q == "NOT_DOWNLOADED"]
        if miss:
            return None, "download", miss
        if any(p is None for p, _ in sold.values()):
            continue
        legs, note = [(-1, o, k, *sold[o]) for o in ("CE", "PE")], [f"centre {s:+d}"] if s else []
        for o, sgn in (("CE", 1), ("PE", -1)):
            for w in C.WING_SHIFTS:
                kw = k + sgn * (wing + w)
                p, q = entry_price(r, o, kw)
                if q == "NOT_DOWNLOADED":
                    return None, "download", [(kw, o)]
                if p is not None and p < sold[o][0]:
                    legs.append((1, o, kw, p, q))
                    note += [f"{o} wing {wing + w}"] if w else []
                    break
            else:
                break
        if len(legs) == 4:
            return legs, ", ".join(note), []
    return None, "no strike with a price", []


def entry_features(day):
    h, v = CL[CL.index < pd.Timestamp(day)], VIX[VIX.index < pd.Timestamp(day)]
    return dict(m10=(h.iloc[-1] / h.iloc[-11] - 1) * 100, m5=(h.iloc[-1] / h.iloc[-6] - 1) * 100,
                vix=v.iloc[-1], vix10=(v.iloc[-1] / v.iloc[-11] - 1) * 100)


def paths(entry="mon", wing=C.WING, last_dte=C.EXIT_DTE):
    """(list of cycles with their P&L path in points at every 15:16 check, list of cycles that could not run)."""
    out, skipped = [], []
    for r in load_cycles(entry).itertuples():
        legs, note, _ = pick(r, wing)
        if not legs:
            skipped.append(dict(trade_id=r.trade_id, entry=r.entry_date, expiry=r.expiry, why=note))
            continue
        spot = price_at(C.SPOT_KEY, r.entry_date, r.entry_time)[0]
        credit = -sum(p * px for p, _, _, px, _ in legs)
        width = max(abs(k - legs[0][2]) for p, _, k, _, _ in legs if p > 0)
        cal, path, bad, missing = load_calendar(r.entry_date, r.expiry), [], 0, 0
        tx = time_exit_day(r.expiry, cal, last_dte)
        for d in (d for d in cal if r.entry_date <= d <= tx):
            got = [price_at(contract_key(r.expiry.isoformat(), k, o), d, C.CHECK_TIME) for _, o, k, _, _ in legs]
            missing += any(q == "NOT_DOWNLOADED" for _, q, _ in got)
            px = [x[0] for x in got]
            if None in px:
                bad += 1
                continue
            v = -sum(leg[0] * x for leg, x in zip(legs, px))          # cost to close, 0 .. width when prices are sane
            if not 0 <= v <= 1.1 * width:
                bad += 1                                             # bad print -> no check that day
                continue
            v = min(v, width)                                        # a little above the width = full loss with noisy prices, not a bad print
            path.append((d, credit - v))
        if missing:                                                  # never judge a trade on a half-downloaded path
            skipped.append(dict(trade_id=r.trade_id, entry=r.entry_date, expiry=r.expiry, why="download"))
            continue
        if not path or not 0 < credit < width:
            skipped.append(dict(trade_id=r.trade_id, entry=r.entry_date, expiry=r.expiry, why="no usable daily prices / credit"))
            continue
        fills = [("BUY" if p > 0 else "SELL", px) for p, _, _, px, _ in legs]
        out.append(dict(id=r.trade_id, entry=r.entry_date, entry_time=r.entry_time, expiry=r.expiry, dte=r.dte, lot=r.lot, period=r.period, spot=spot,
                        centre=legs[0][2], ce_wing=legs[2][2], pe_wing=legs[3][2], credit=credit, max_loss=width - credit,
                        cap=C.capital_used(spot, r.lot, credit, width), cost=sum(order_costs(fills, r.lot, s) for s in (True, False)),
                        note=note, bad_days=bad, path=path, legs=legs, **entry_features(r.entry_date)))
    return out, skipped


def run(P, tp=C.TP_PCT, sl=C.SL_PCT, base="cap", exit_dte=C.EXIT_DTE, slip=0.0):
    """One row per trade. tp / sl = % of capital (base "cap") or of the credit (base "credit"); None = off. slip = points per leg per fill."""
    rows = []
    for c in P:
        unit = c["cap"] / c["lot"] if base == "cap" else c["credit"]
        why, last = "TIME", c["path"][0]
        for i, (d, pnl) in enumerate(c["path"]):
            if i and (c["expiry"] - d).days < exit_dte:
                break
            last = (d, pnl)
            if sl and pnl <= -sl / 100 * unit:
                why = "STOP"
                break
            if tp and pnl >= tp / 100 * unit:
                why = "TARGET"
                break
        rows.append({k: v for k, v in c.items() if k not in ("path", "legs")} |
                    dict(exit=last[0], why=why, days=(last[0] - c["entry"]).days, pts=last[1], gross=last[1] * c["lot"],
                         net=last[1] * c["lot"] - c["cost"] - slip * 8 * c["lot"], year=c["entry"].year,
                         worst_mark=min(p for d, p in c["path"] if d <= last[0]) * c["lot"]))
    return pd.DataFrame(rows)


def stats(t):
    if not len(t):
        return dict(n=0)
    t = t.sort_values("exit")
    eq = t.net.cumsum()
    w, l = t.net[t.net > 0].sum(), -t.net[t.net < 0].sum()
    return dict(n=len(t), net=round(t.net.sum()), dd=round((eq - eq.cummax().clip(lower=0)).min()), worst=round(t.net.min()),
                win=f"{(t.net > 0).mean():.0%}", TST="/".join(str((t.why == x).sum()) for x in ("TARGET", "STOP", "TIME")),
                pf=round(w / l, 2) if l else np.inf, days=round(t.days.mean()),
                losing_years=int((t.groupby("year").net.sum() < 0).sum()), slip05=round(t.net.sum() - (4 * t.lot).sum()))


def table(items):
    """items: [(rule name, trades)] -> one line per rule, 2021-26 first, then the 2019-20 out-of-sample years."""
    rows = []
    for name, t in items:
        a, b = stats(t[t.period == "2021-26"]), stats(t[t.period == "2019-20"])
        rows.append(dict(rule=name) | a | {"1920_n": b["n"], "1920_net": b.get("net"), "1920_dd": b.get("dd")})
    return pd.DataFrame(rows)
