#!/usr/bin/env python3
"""Weekly iron condor - is there ANY rule that makes it profitable and tradeable? (user, 12-Dec-2026; same method as
strategies/weekly_dc/analysis/rule_search.py)

Search space (all downloaded weekly data, entries 2021 - Nov-2026):
  timing    : Mon->Fri | expiry->expiry (held to expiry day 15:16) | 13->6 DTE      (strategies/weekly_ic/config.py TIMINGS)
  width     : 150 | 100 pts
  structure : iron condor | call credit spread only | put credit spread only | the spread WITH the 10-day trend (puts after a rise, calls after
              a fall) | the spread AGAINST it
  exit      : target 10/15/20/25/35/50/75% of the credit or none x stop 50/75/100/150/200% or none x leave on the planned exit day or 1 / 2
              trading days earlier; 15:16 checks incl. the entry day
  entry     : no filter, or one feature above / below a line (20...80% quantiles + round lines): VIX level and 1/3/5/10/20-day change, NIFTY
              5/10/20-day move (signed, absolute), realised vol 10/20 days, VIX - RV, distance from the 20- / 50-day average and the 250-day high,
              opening gap, move to 11:16, credit / width (condor, call side, put side), sold-leg IV, IV / VIX, put-call skew, strike distances
              (not DTE or expiry weekday: they only split Thursday from Tuesday expiries, i.e. by date)            -> ≈ 2 million rules
'Tradeable' = >= 40 trades; positive after charges and 0.5-pt slippage per leg per fill; positive in 2021-23 AND 2024-26; positive at 1-pt
slippage; <= 2 losing years (by entry year); both neighbouring lines positive. Tests: the same search on shuffled weeks (random order, and
circular shifts that keep the time pattern) and walk-forward (rules picked on 2021-23 scored on 2024-26, and the reverse).
Prices: REAL trades only (volume > 0: entry within 15 min of 11:16, 15:16 check within 60 min - Breeze fills untraded minutes with placeholder
prices); each spread's value capped at 0...width; spreads with credit >= width dropped. Charges as the engine (exit charges at entry prices).
Capital = margin estimate: wing x lot + 2% ELM on each sold leg (+2% more if held through expiry day).
Validation: with the engine's candle rule (no caps) TP 50 / SL 100 must reproduce output/weekly_ic/WIC_<timing>.xlsx.

Run:  python strategies/weekly_ic/analysis/rule_search.py   -> output/weekly_ic/WIC_rule_search.xlsx
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.common import held_days, leg, load_strikes, load_trades, real_price, strikes_file, years as tte_years  # noqa: E402
from strategies.weekly_ic.engine import cover, side_tries, usable  # noqa: E402
from shared.options_math import implied_vol  # noqa: E402
from shared.pricing import order_costs, price_at  # noqa: E402

TIMINGS, WIDTHS = list(C.TIMINGS), list(C.HEDGE_WIDTHS)
STRUCTS = ["IC", "CCS", "PCS", "TREND", "AGAINST"]
EARLY = [0, 1, 2]
TPS = [10, 15, 20, 25, 35, 50, 75, None]
SLS = [50, 75, 100, 150, 200, None]
QS = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
FIXED = {"vix_prev": [13, 15, 17, 20], "vix_chg5": [0, 5, 10], "abs_mv10": [1, 2, 3], "abs_mv5": [0.5, 1, 2], "cw_ic": [35, 40, 45, 50]}
FEATS = ["vix_prev", "vix_chg1", "vix_chg3", "vix_chg5", "vix_chg10", "vix_chg20", "mv5", "mv10", "mv20", "abs_mv5", "abs_mv10", "rv10", "rv20",
         "vix_rv", "dma20", "dma50", "dist_high", "gap", "abs_gap", "move_1116", "cw_ic", "cw_ce", "cw_pe", "iv", "iv_ce", "iv_pe", "iv_vs_vix", "skew",
         "dist_ce", "dist_pe"]
MIN_N, MIN_N_FIT, MIN_N_TEST = 40, 20, 10
FIT_END = pd.Timestamp("2023-12-31")
YEARS = [2021, 2022, 2023, 2024, 2025, 2026]
N_RANDOM = 300
ELM_PCT = 2.0
COMBOS = [(st, e, tp, sl) for st in STRUCTS for e in EARLY for tp in TPS for sl in SLS]
BLOCK = len(TPS) * len(SLS)
SBLOCK = len(EARLY) * BLOCK                               # columns of one structure


# ---------- prices and daily marks ----------
def entry_px(lg, d, rule):
    return usable(lg, d) if rule == "candle" else real_price(lg.key, d, C.ENTRY_TIME, C.ENTRY_FRESH_MIN, C.ENTRY_FRESH_MIN)[0]


def check_px(lg, d, rule):
    return price_at(lg.key, d, C.CHECK_TIME)[0] if rule == "candle" else real_price(lg.key, d, C.CHECK_TIME, C.CHECK_FRESH_MIN, 0)[0]


def pick_side(t, opt, k, w, days, rule):
    """First usable strike pair of one side (engine order) with its 15:16 spread values on every held day."""
    real = rule == "real"
    for ks, kb, _ in side_tries(k, opt, w):
        a, b = leg(t.expiry, ks, opt), leg(t.expiry, kb, opt)
        pa, pb = entry_px(a, t.entry_date, rule), entry_px(b, t.entry_date, rule)
        if not (pa and pb and pb < pa) or min(cover(a, days), cover(b, days)) < C.MIN_COVER:
            continue
        wid = abs(ks - kb)
        if real and pa - pb >= wid:                      # credit above the wing = a bad print
            continue
        marks = []
        for d in days:
            x, y = check_px(a, d, rule), check_px(b, d, rule)
            v = None if x is None or y is None else x - y
            marks.append(None if v is None else (float(min(max(v, 0.0), wid)) if real else v))
        return dict(ks=ks, w=wid, pa=pa, pb=pb, credit=pa - pb, marks=marks)
    return None


def build(timing, width, rule):
    S = load_strikes(timing)
    out = []
    for t in load_trades(timing).itertuples():
        days = held_days(t)
        k = S.get(int(t.trade_id))
        out.append(dict(t=t, days=days, qty=int(t.qty),
                        **{o: pick_side(t, o, k[o], width, days, rule) if k else None for o in ("CE", "PE")}))
    return out


def struct_sides(st, mv10):
    if st in ("IC", "CCS", "PCS"):
        return {"IC": ("CE", "PE"), "CCS": ("CE",), "PCS": ("PE",)}[st]
    if not mv10 == mv10:
        return None
    return ("PE",) if (mv10 > 0) == (st == "TREND") else ("CE",)


def path(tr, sides):
    """(credit, pnl per held day (None = no check), cost, n_fills, wing) of one structure, or None."""
    if any(tr[o] is None for o in sides):
        return None
    ss = [tr[o] for o in sides]
    credit = sum(s["credit"] for s in ss)
    if credit <= 0:
        return None
    pnl = [None if any(s["marks"][i] is None for s in ss) else credit - sum(s["marks"][i] for s in ss) for i in range(len(tr["days"]))]
    fills = [("SELL", s["pa"]) for s in ss] + [("BUY", s["pb"]) for s in ss]
    cost = order_costs(fills, tr["qty"], True) + order_costs(fills, tr["qty"], False)
    return credit, pnl, cost, 2 * len(fills), max(s["w"] for s in ss)


def first_exit(pnl, credit, nd, tp, sl):
    """(day index, pnl pts, reason): stop first, then target, else the last priced check of the first nd days."""
    last = None
    for i in range(nd):
        if pnl[i] is None:
            continue
        last = (i, pnl[i], "TIME")
        if sl is not None and pnl[i] <= -sl / 100 * credit:
            return i, pnl[i], "STOP"
        if tp is not None and pnl[i] >= tp / 100 * credit:
            return i, pnl[i], "TARGET"
    return last


# ---------- entry features ----------
def daily():
    rd = lambda k: pd.read_csv(C.INDEX_DAILY[k], parse_dates=["date"]).set_index("date").sort_index()  # noqa: E731
    return rd("NIFTY"), rd("INDVIX")


def features(timing, data, N, V):
    spot = pd.read_csv(strikes_file(timing)).groupby("trade_id").spot.first()
    c, lr, vc = N.close.values, np.log(N.close).diff().values, V.close.values
    rows = []
    for tr in data:
        t = tr["t"]
        e = pd.Timestamp(t.entry_date)
        p, q = N.index.searchsorted(e) - 1, V.index.searchsorted(e) - 1
        S = float(spot.get(int(t.trade_id), np.nan))
        rv = lambda n: np.std(lr[p - n + 1:p + 1], ddof=1) * np.sqrt(252) * 100  # noqa: E731
        r = dict(trade_id=t.trade_id, entry=e, vix_prev=t.vix_prev, **{f"vix_chg{n}": (vc[q] / vc[q - n] - 1) * 100 for n in (1, 3, 5, 10, 20)},
                 mv5=(c[p] / c[p - 5] - 1) * 100, mv10=(c[p] / c[p - 10] - 1) * 100, mv20=(c[p] / c[p - 20] - 1) * 100, rv10=rv(10), rv20=rv(20),
                 dma20=(c[p] / c[p - 19:p + 1].mean() - 1) * 100, dma50=(c[p] / c[p - 49:p + 1].mean() - 1) * 100,
                 dist_high=(c[p] / c[max(0, p - 249):p + 1].max() - 1) * 100, gap=(N.open.get(e, np.nan) / c[p] - 1) * 100,
                 move_1116=(S / t.prev_close - 1) * 100, dte_entry=t.dte_entry, tue_expiry=float(t.expiry.weekday() == 1))
        T, ok = tte_years(t.entry_date, t.expiry), S == S
        for o in ("CE", "PE"):
            s = tr[o]
            if s is None:
                continue
            u = o.lower()
            r[f"cw_{u}"] = s["credit"] / s["w"] * 100
            if ok:
                iv = implied_vol(s["pa"], S, s["ks"], T, o)
                r[f"iv_{u}"] = iv * 100 if iv else np.nan
                r[f"dist_{u}"] = (s["ks"] / S - 1) * 100 if o == "CE" else (1 - s["ks"] / S) * 100
        if tr["CE"] and tr["PE"]:
            r["cw_ic"] = (tr["CE"]["credit"] + tr["PE"]["credit"]) / max(tr["CE"]["w"], tr["PE"]["w"]) * 100
            if ok:
                r["iv"] = np.nanmean([r.get("iv_ce", np.nan), r.get("iv_pe", np.nan)])
                r["skew"] = r.get("iv_pe", np.nan) - r.get("iv_ce", np.nan)
                r["iv_vs_vix"] = r["iv"] / t.vix_prev
        rows.append(r)
    F = pd.DataFrame(rows)
    F["abs_mv5"], F["abs_mv10"], F["abs_gap"] = F.mv5.abs(), F.mv10.abs(), F.gap.abs()
    F["vix_rv"] = F.vix_prev - F.rv20
    for col in FEATS:
        if col not in F:
            F[col] = np.nan
    return F


def family(F, ref):
    """Entry filters as a list of (feature, op, line, kind) and the mask matrix; + neighbour indices (-1 = none). kind q20..q80 = quantile of the
    rows in ref, f0.. = round line, none = every week."""
    fam, masks = [("none", "", None, "none")], [np.ones(len(F), bool)]
    for f in FEATS:
        x = F[f].values.astype(float)
        if np.isfinite(x[ref]).sum() < 10:
            continue
        lines = [(float(np.nanquantile(x[ref], q)), f"q{int(round(q * 100))}") for q in QS] + [(float(v), f"f{i}") for i, v in enumerate(FIXED.get(f, []))]
        for v, kind in lines:
            for op in (">=", "<="):
                with np.errstate(invalid="ignore"):
                    m = (x >= v) if op == ">=" else (x <= v)
                fam.append((f, op, round(v, 3), kind))
                masks.append(m & ~np.isnan(x))
    pos = {(f, op, kind): i for i, (f, op, _, kind) in enumerate(fam)}
    nb = []
    for f, op, _, kind in fam:
        if kind == "none":
            nb.append((-1, -1))
            continue
        step = 10 if kind[0] == "q" else 1
        k = int(kind[1:])
        nb.append(tuple(pos.get((f, op, f"{kind[0]}{k + d}"), -1) for d in (-step, step)))
    return fam, np.array(masks, np.float32), np.array(nb)


# ---------- one timing x width ----------
def make_group(timing, width, N, V):
    data = build(timing, width, "real")
    F = features(timing, data, N, V)
    W, K = len(data), len(COMBOS)
    AV, NET, SLIP, CAP = (np.zeros((W, K), np.float32) for _ in range(4))
    for i, tr in enumerate(data):
        t = tr["t"]
        notional = t.prev_close * tr["qty"]
        for si, st in enumerate(STRUCTS):
            sides = struct_sides(st, F.mv10.iat[i])
            pa = path(tr, sides) if sides else None
            if pa is None:
                continue
            credit, pnl, cost, nf, wing = pa
            for ei, e in enumerate(EARLY):
                nd = max(1, len(pnl) - e)
                b = (si * len(EARLY) + ei) * BLOCK
                vals = [first_exit(pnl, credit, nd, tp, sl) for tp in TPS for sl in SLS]
                if vals[0] is None:
                    continue
                AV[i, b:b + BLOCK] = 1
                NET[i, b:b + BLOCK] = np.array([v[1] for v in vals]) * tr["qty"] - cost
                SLIP[i, b:b + BLOCK] = C.SLIP_PTS * nf * tr["qty"]
                CAP[i, b:b + BLOCK] = wing * tr["qty"] + ELM_PCT / 100 * notional * len(sides) * (2 if e == 0 and t.exit_date == t.expiry else 1)
    entry = pd.to_datetime(F.entry)
    fit = (entry <= FIT_END).values
    A05 = NET - SLIP
    g = dict(timing=timing, width=width, data=data, F=F, fit=fit, AV=AV, NET=NET, A05=A05, CAP=CAP, SLIP=SLIP, A05F=A05 * fit[:, None],
             YEARS=[A05 * (entry.dt.year == y).values[:, None] for y in YEARS],
             span=((entry.max() - entry.min()).days + 4) / 365.25)
    g["fam"], g["M"], g["NB"] = family(F, np.ones(W, bool))
    return g


def evaluate(M, g):
    n, a, af = M @ g["AV"], M @ g["A05"], M @ g["A05F"]
    a10 = 2 * a - M @ g["NET"]                               # net - 2 x slippage
    ly = sum(((M @ Y) < -0.5).astype(np.int8) for Y in g["YEARS"])
    return n, a, af, a - af, a10, ly


def screens(ev, NB):
    """Boolean matrices of the 5 screens."""
    n, a, af, at, a10, ly = ev
    ok = n >= MIN_N
    s1 = ok & (a > 0)
    s2 = s1 & (af > 0) & (at > 0)
    s3 = s2 & (a10 > 0)
    s4 = s3 & (ly <= 2)
    lo, hi = NB[:, 0], NB[:, 1]
    vlo, vhi = ok[lo] & (lo >= 0)[:, None], ok[hi] & (hi >= 0)[:, None]
    good = (~vlo | (a[lo] > 0)) & (~vhi | (a[hi] > 0)) & (vlo | vhi)
    none = (lo < 0) & (hi < 0)
    return s1, s2, s3, s4, s4 & (good | none[:, None])


def per_struct(ev, S):
    """(best after-slip result, rules >= MIN_N, rules passing each screen) per structure -> arrays [structure], [structure], [structure, 5]."""
    shape = (ev[0].shape[0], len(STRUCTS), SBLOCK)
    ok = ev[0] >= MIN_N
    return (np.where(ok, ev[1], -np.inf).reshape(shape).max(axis=(0, 2)), ok.reshape(shape).sum(axis=(0, 2)),
            np.stack([x.reshape(shape).sum(axis=(0, 2)) for x in S], axis=1))


def rule_text(timing, width, combo, filt):
    st, e, tp, sl = combo
    f, op, v, _ = filt
    ex = "planned exit" if e == 0 else f"{e} day(s) early"
    return f"{timing} h{width} {st} | TP {tp if tp else 'none'} SL {sl if sl else 'none'} | {ex} | " + ("no filter" if f == "none" else f"{f} {op} {v}")


def rows_from(g, ev, idx, M, fam):
    n, a, af, at, a10, ly = ev
    cap = (M[idx[0]] * 1.0)                                     # masks of the chosen filters
    out = []
    for k, (i, j) in enumerate(zip(*idx)):
        st, e, tp, sl = COMBOS[j]
        f, op, v, kind = fam[i]
        m = cap[k] > 0
        avg_cap = g["CAP"][m, j].sum() / max(n[i, j], 1)
        out.append(dict(timing=g["timing"], width=g["width"], structure=st, exit_early_days=e, tp_pct=tp or "none", sl_pct=sl or "none", feature=f, op=op,
                        line=v, kind=kind, n=int(n[i, j]), net=int(round(2 * a[i, j] - a10[i, j])), after_05=int(round(a[i, j])), after_1=int(round(a10[i, j])),
                        y2021_23=int(round(af[i, j])), y2024_26=int(round(at[i, j])), losing_years=int(ly[i, j]), avg_capital=int(avg_cap),
                        ret_pct_yr=round(float(a[i, j]) / max(avg_cap, 1) / g["span"] * 100, 1), ifilt=int(i), icombo=int(j)))
    return pd.DataFrame(out)


def trade_stats(g, i, j):
    """Max DD, worst, win % and by-year of one rule (trades in entry order = exit order, one position at a time)."""
    m = (g["M"][i] > 0) & (g["AV"][:, j] > 0)
    x = g["A05"][m, j].astype(float)
    eq = np.cumsum(x)
    y = pd.to_datetime(g["F"].entry[m]).dt.year.values
    return dict(max_dd=int((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()), worst=int(x.min()), win_pct=round(float((x > 0).mean() * 100), 1),
                **{str(k): int(round(x[y == k].sum())) for k in YEARS})


def validate(timing, width):
    """Engine candle rule, TP 50 / SL 100, planned exit, no caps -> n and net; must equal the base report."""
    tot, n = 0.0, 0
    for tr in build(timing, width, "candle"):
        pa = path(tr, ("CE", "PE"))
        if pa is None:
            continue
        credit, pnl, cost, _, _ = pa
        r = first_exit(pnl, credit, len(pnl), 50, 100)
        if r:
            n, tot = n + 1, tot + r[1] * tr["qty"] - cost
    b = pd.read_excel(C.OUTPUT_DIR / f"WIC_{timing}.xlsx", f"Trades_h{width}").dropna(subset=["net"])
    return dict(timing=timing, width=width, n=n, net=round(tot), engine_n=len(b), engine_net=round(b.net.sum()), same=bool(n == len(b) and abs(tot - b.net.sum()) < 5))


def main():
    VAL = pd.DataFrame([validate(t, w) for t in TIMINGS for w in WIDTHS])
    print(VAL.to_string(index=False), flush=True)
    N, V = daily()
    groups = [make_group(t, w, N, V) for t in TIMINGS for w in WIDTHS]
    print("groups built", flush=True)

    # ---------- full-period search ----------
    cand, counts, base_rows, total = [], np.zeros(5, int), [], 0
    best = -np.inf
    act = []
    for g in groups:
        ev = evaluate(g["M"], g)
        S = screens(ev, g["NB"])
        act.append(per_struct(ev, S))
        counts += [int(s.sum()) for s in S]
        total += int((ev[0] >= MIN_N).sum())
        ok = ev[0] >= MIN_N
        best = max(best, float(np.where(ok, ev[1], -np.inf).max()))
        cand.append(rows_from(g, ev, np.nonzero(S[4]), g["M"], g["fam"]))
        top = np.argsort(np.where(ok, ev[1], -np.inf), axis=None)[::-1][:20]
        g["top"] = rows_from(g, ev, np.unravel_index(top, ev[0].shape), g["M"], g["fam"])
        for si, st in enumerate(STRUCTS):                            # best exit without a filter
            block = slice(si * len(EARLY) * BLOCK, (si + 1) * len(EARLY) * BLOCK)
            j = int(np.argmax(np.where(ok[0, block], ev[1][0, block], -np.inf))) + block.start
            base_rows.append(rows_from(g, ev, (np.array([0]), np.array([j])), g["M"], g["fam"]))
    CAND = pd.concat([c for c in cand if len(c)]) if any(len(c) for c in cand) else pd.DataFrame()
    BASE = pd.concat(base_rows)
    TOP = pd.concat([g["top"] for g in groups]).sort_values("after_05", ascending=False)
    print("rules >= 40 trades", total, "screens 1-5", counts.tolist(), "best after slip", int(best), flush=True)

    def add(df, k):
        df = df.sort_values("after_05", ascending=False).head(k).reset_index(drop=True)
        gi = {(g["timing"], g["width"]): g for g in groups}
        st = [trade_stats(gi[r.timing, r.width], r.ifilt, r.icombo) for r in df.itertuples()]
        df["rule"] = [rule_text(r.timing, r.width, COMBOS[r.icombo], gi[r.timing, r.width]["fam"][r.ifilt]) for r in df.itertuples()]
        return pd.concat([df, pd.DataFrame(st)], axis=1).drop(columns=["ifilt", "icombo"])

    CANDT = add(CAND, 500) if len(CAND) else pd.DataFrame()
    TOPT, BASET = add(TOP, 40), add(BASE, 100)
    ICT = add(CAND[CAND.structure == "IC"], 200) if len(CAND) and (CAND.structure == "IC").any() else pd.DataFrame()

    # ---------- shuffled weeks ----------
    def null(perms_per_iter):
        """Best and screen counts per run x group x structure."""
        r = [[per_struct(ev, screens(ev, g["NB"])) for g in groups for ev in [evaluate(g["M"][:, perms[g["timing"]]], g)]] for perms in perms_per_iter]
        return np.array([[x[0] for x in it] for it in r]), np.array([[x[2] for x in it] for it in r])

    ACT_B, ACT_N, ACT_C = np.array([x[0] for x in act]), np.array([x[1] for x in act]), np.array([x[2] for x in act])
    sizes = {g["timing"]: len(g["data"]) for g in groups}
    rng = np.random.default_rng(7)
    runs = {"random order": [{t: rng.permutation(w) for t, w in sizes.items()} for _ in range(N_RANDOM)],
            "circular shift (keeps time pattern)": [{t: np.roll(np.arange(w), k) for t, w in sizes.items()} for k in range(26, min(sizes.values()) - 25)]}
    gi_all = list(range(len(groups)))
    scopes = [("all rules", gi_all, list(range(len(STRUCTS))))]
    scopes += [(f"{st} only", gi_all, [si]) for si, st in enumerate(STRUCTS)]
    scopes += [(f"IC only, {t}", [i for i, g in enumerate(groups) if g["timing"] == t], [0]) for t in TIMINGS]
    null_rows = []
    for name, perms in runs.items():
        B, CN = null(perms)
        for scope, gs, ss in scopes:
            b = B[:, gs][:, :, ss].max(axis=(1, 2))
            c = CN[:, gs][:, :, ss].sum(axis=(1, 2))
            ba, ca = float(ACT_B[gs][:, ss].max()), ACT_C[gs][:, ss].sum(axis=(0, 1))
            null_rows.append(dict(null=name, scope=scope, runs=len(b), rules=int(ACT_N[gs][:, ss].sum()), best_actual=int(ba), best_null_median=int(np.median(b)),
                                  best_null_95=int(np.quantile(b, .95)), p_best=round(float((b >= ba).mean()), 3),
                                  **{k: v for q in range(5) for k, v in ((f"screen{q + 1}_actual", int(ca[q])), (f"screen{q + 1}_null_median", int(np.median(c[:, q]))),
                                                                         (f"screen{q + 1}_p", round(float((c[:, q] >= ca[q]).mean()), 3)))}))
        print(name, "done", flush=True)
    NULL = pd.DataFrame(null_rows)

    # ---------- walk-forward of the search ----------
    wft, wfs = [], []
    for name, sel in (("pick on 2021-23, score 2024-26", True), ("pick on 2024-26, score 2021-23", False)):
        pool = []
        for g in groups:
            fm = g["fit"] if sel else ~g["fit"]
            fam, Mf, _ = family(g["F"], fm)
            A, N_, AVg = g["A05"], g["NET"], g["AV"]
            nf, af = Mf @ (AVg * fm[:, None]), Mf @ (A * fm[:, None])
            af10 = 2 * af - Mf @ (N_ * fm[:, None])
            nt, at = Mf @ (AVg * ~fm[:, None]), Mf @ (A * ~fm[:, None])
            e = (nf >= MIN_N_FIT) & (nt >= MIN_N_TEST)
            i, j = np.nonzero(e)
            pool.append(pd.DataFrame(dict(g=len(pool), i=i, j=j, nf=nf[i, j], af=af[i, j], af10=af10[i, j], nt=nt[i, j], at=at[i, j])))
            g.setdefault("wf_fam", {})[name] = fam
        P = pd.concat(pool, ignore_index=True)
        for rank, r in enumerate(P.sort_values("af", ascending=False).head(10).itertuples()):
            g = groups[r.g]
            wft.append(dict(walk=name, rank=rank + 1, rule=rule_text(g["timing"], g["width"], COMBOS[r.j], g["wf_fam"][name][r.i]), fit_n=int(r.nf),
                            fit_after_slip=int(r.af), test_n=int(r.nt), test_after_slip=int(r.at)))
        P["st"] = P.j // SBLOCK
        for scope, X in [("all rules", P)] + [(f"{st} only", P[P.st == si]) for si, st in enumerate(STRUCTS)]:
            good, top = X[X.af10 > 0], X.loc[X["af"].idxmax()]
            g = groups[int(top.g)]
            wfs.append(dict(walk=name, scope=scope, rules=len(X), positive_in_test_all_pct=round((X["at"] > 0).mean() * 100, 1), avg_test_all=int(X["at"].mean()),
                            rules_good_in_fit=len(good), positive_in_test_good_pct=round((good["at"] > 0).mean() * 100, 1) if len(good) else None,
                            avg_test_good=int(good["at"].mean()) if len(good) else None, best_fit_rule_fit=int(top["af"]), best_fit_rule_test=int(top["at"]),
                            best_fit_rule=rule_text(g["timing"], g["width"], COMBOS[int(top.j)], g["wf_fam"][name][int(top.i)])))
    WFT, WFS = pd.DataFrame(wft), pd.DataFrame(wfs)

    out = C.OUTPUT_DIR / "WIC_rule_search.xlsx"
    with pd.ExcelWriter(out) as xw:
        VAL.to_excel(xw, sheet_name="Validation", index=False)
        pd.DataFrame(dict(item=["rules with >= 40 trades", "screen 1: positive after charges + 0.5-pt slippage", "screen 2: + both 2021-23 and 2024-26",
                                "screen 3: + positive at 1-pt slippage", "screen 4: + <= 2 losing years", "screen 5: + neighbouring lines positive (candidates)",
                                "best rule after slippage (in sample)"], value=[total, *counts.tolist(), int(best)])).to_excel(xw, sheet_name="Counts", index=False)
        BASET.to_excel(xw, sheet_name="No filter - best exits", index=False)
        CANDT.to_excel(xw, sheet_name="Candidates (top 500)", index=False)
        ICT.to_excel(xw, sheet_name="Candidates - condor only", index=False)
        TOPT.to_excel(xw, sheet_name="Top 40 after slip", index=False)
        NULL.to_excel(xw, sheet_name="Shuffled weeks", index=False)
        WFS.to_excel(xw, sheet_name="Walk-forward summary", index=False)
        WFT.to_excel(xw, sheet_name="Walk-forward top 10", index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 50)
    pd.set_option("display.max_colwidth", 110)
    show = ["rule", "n", "net", "after_05", "after_1", "y2021_23", "y2024_26", "losing_years", "max_dd", "worst", "win_pct", "ret_pct_yr"]
    print("NO FILTER, best exit per timing x width x structure:\n", BASET[show].to_string(index=False))
    print(NULL[[c for c in NULL if "screen2" not in c and "screen4" not in c]].to_string(index=False))
    print(WFS.to_string(index=False))
    print(WFT.to_string(index=False))
    print("TOP 15:\n", TOPT[show].head(15).to_string(index=False))
    if len(CANDT):
        by = CAND.groupby(["timing", "width", "structure"]).size()
        print("candidates by group:\n", by.to_string())
        print("TOP CANDIDATES:\n", CANDT[show].head(20).to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
