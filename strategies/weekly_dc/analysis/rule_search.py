#!/usr/bin/env python3
"""Weekly double calendar - is there ANY rule that makes it profitable and tradeable? (user, 12-Dec-2026)

Search space (everything the downloaded data allows; entry Monday 11:16, bought legs two weeks later, 15:16 checks):
  structure : both sides (the double calendar) | call calendar only | put calendar only (each side priced on its own)
  exit      : target 10/15/20/25/35/50/75% of the debit or none × stop 25/50/75/100% or none × hold at most 3 / 4 / 5 trading days
              (Wed / Thu / Fri time exit) -> 120 exits (intraday stops were tested before and only hurt)
  entry     : no filter, or one entry feature above / below a line (20…80% quantiles plus round lines such as VIX 13/15/17/20 and VIX
              5-day change 0/5/10/15%): VIX level and 1/3/5/10/20-day change, NIFTY 5/10/20-day move (signed and absolute), realised vol
              10/20 days, VIX - RV, distance from the 20-day average, opening gap, move to 11:16, implied vol of the sold legs and its ratio
              to VIX, term structure (bought IV - sold IV, both sides and each side), put-call skew, cheapness (sold ÷ bought premium),
              debit ÷ spot, strike distance, DTE, Tuesday vs Thursday expiry
  -> 3 × 120 × ≈ 470 ≈ 170,000 rules.
'Tradeable' = ALL of: >= 40 trades; positive after charges AND 0.5-pt slippage per leg per fill; positive in 2021-23 AND in 2024-26 (after
slippage); positive at 1-pt slippage (the bought week is thin); <= 2 losing years; both neighbouring lines (same feature, next quantile or
round line) positive after slippage. Then: (a) is the best rule better than the best of the same search on shuffled weeks (random order, and
circular shifts that keep the time pattern of the features)? (b) how many rules pass the screens on shuffled weeks? (c) does the SEARCH work
out of sample - rules picked on 2021-23 scored on 2024-26, and the reverse?
Prices: the engine's volume rule (real trades only; complete data). Charges = shared/pricing.order_costs on entry and exit prices. Capital =
margin estimate (2% ELM per sold leg + 1% notional SPAN per pair + debit); return compared with the 8.05% RBI bond.

Run:  python strategies/weekly_dc/analysis/rule_search.py   -> output/weekly_dc/WDC_rule_search.xlsx
"""
import sys
from datetime import datetime, time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_dc import config as C  # noqa: E402
from strategies.weekly_dc.common import cycles, held_days, leg  # noqa: E402
from strategies.weekly_dc.engine import check_px, side  # noqa: E402
from strategies.weekly_ic import config as WC  # noqa: E402
from shared.options_math import implied_vol  # noqa: E402
from shared.pricing import order_costs  # noqa: E402

STRUCTS = ["both", "CE", "PE"]
HOLDS = [5, 4, 3]
TPS = [10, 15, 20, 25, 35, 50, 75, None]
SLS = [25, 50, 75, 100, None]
QS = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
FIXED = {"vix_prev": [13, 15, 17, 20], "vix_chg5": [0, 5, 10, 15], "vix_chg10": [0, 5, 10], "abs_mv10": [1, 2, 3], "abs_mv5": [0.5, 1, 2],
         "term": [0], "tue_expiry": [0.5]}
FEATS = ["vix_prev", "vix_chg1", "vix_chg3", "vix_chg5", "vix_chg10", "vix_chg20", "mv5", "mv10", "mv20", "abs_mv5", "abs_mv10", "rv10", "rv20",
         "vix_rv", "dma20", "gap", "move_1116", "front_iv", "front_iv_vs_vix", "term", "term_ce", "term_pe", "skew", "cheap", "cheap_ce", "cheap_pe",
         "debit_pct_spot", "dist_ce", "dist_pe", "dte_entry", "tue_expiry"]
MIN_N, MIN_N_FIT = 40, 20
FIT_END = pd.Timestamp("2023-12-31")
N_RANDOM = 300
BOND_PCT = 8.05


# ---------- data: entries and the daily 15:16 marks of each side ----------
def build():
    out = []
    for c in cycles():
        days = held_days(c)
        cy = dict(c=c, days=days, qty=c.qty)
        for opt, k in (("CE", c.ce), ("PE", c.pe)):
            s = side(c, opt, k)
            if s is None:
                cy[opt] = None
                continue
            kf, kb = leg(c.front, s[0], opt).key, leg(c.back, s[0], opt).key
            marks = []
            for d in days:
                f, b = check_px(kf, d), check_px(kb, d)
                marks.append(None if f is None or b is None else (f, b))
            cy[opt] = dict(strike=s[0], f0=s[1], b0=s[2], marks=marks)
        out.append(cy)
    return out


def sim(cy, struct, tp, sl, hold):
    sides = ["CE", "PE"] if struct == "both" else [struct]
    if any(cy[s] is None for s in sides):
        return None
    f0, b0 = [cy[s]["f0"] for s in sides], [cy[s]["b0"] for s in sides]
    debit = sum(b0) - sum(f0)
    last, why = None, "TIME"
    for i, d in enumerate(cy["days"][:hold]):
        px = [cy[s]["marks"][i] for s in sides]
        if any(p is None for p in px):
            continue
        pnl = sum(p[1] - p[0] for p in px) - debit
        last = (d, pnl, px)
        if sl is not None and pnl <= -sl / 100 * debit:
            why = "STOP"
            break
        if tp is not None and pnl >= tp / 100 * debit:
            why = "TARGET"
            break
    if last is None:
        return None
    d, pnl, px = last
    q = cy["qty"]
    cost = order_costs([("SELL", f) for f in f0] + [("BUY", b) for b in b0], q, True) + \
        order_costs([("SELL", p[0]) for p in px] + [("BUY", p[1]) for p in px], q, False)
    return dict(gross=pnl * q, cost=cost, net=pnl * q - cost, slip05=0.5 * 2 * 2 * len(sides) * q, exit=d, reason=why, debit_rs=debit * q)


def features(data):
    V = pd.read_csv(C.INDEX_DAILY["INDVIX"], parse_dates=["date"]).set_index("date").sort_index().close
    N = pd.read_csv(C.INDEX_DAILY["NIFTY"], parse_dates=["date"]).set_index("date").sort_index()
    spot = pd.read_csv(WC.STRIKE_SETS_DIR / f"strikes_{C.TIMING}.csv").groupby("trade_id").spot.first()
    spot.index = spot.index.astype(str)
    cl, lr = N.close.values, np.log(N.close).diff().values
    rows = []
    for cy in data:
        c = cy["c"]
        e = pd.Timestamp(c.entry_date)
        p, q = N.index.searchsorted(e) - 1, V.index.searchsorted(e) - 1
        S = float(spot.get(str(c.trade_id), np.nan))
        t0 = datetime.combine(c.entry_date, time(11, 16))
        tf = (datetime.combine(c.front, time(15, 30)) - t0).total_seconds() / 86400 / 365
        tb = (datetime.combine(c.back, time(15, 30)) - t0).total_seconds() / 86400 / 365
        r = dict(trade_id=c.trade_id, entry=e, vix_prev=c.vix_prev,
                 **{f"vix_chg{n}": (V.iloc[q] / V.iloc[q - n] - 1) * 100 for n in (1, 3, 5, 10, 20)},
                 mv5=(cl[p] / cl[p - 5] - 1) * 100, mv10=(cl[p] / cl[p - 10] - 1) * 100, mv20=(cl[p] / cl[p - 20] - 1) * 100,
                 rv10=np.std(lr[p - 9:p + 1], ddof=1) * np.sqrt(252) * 100, rv20=np.std(lr[p - 19:p + 1], ddof=1) * np.sqrt(252) * 100,
                 dma20=(cl[p] / cl[p - 19:p + 1].mean() - 1) * 100,
                 gap=(N.open.get(e, np.nan) / cl[p] - 1) * 100, move_1116=(S / c.prev_close - 1) * 100,
                 dte_entry=c.dte_entry, tue_expiry=float(c.front.weekday() == 1))
        got = {}
        for opt in ("CE", "PE"):
            s = cy[opt]
            if s is None or not S == S:
                continue
            ivf = implied_vol(s["f0"], S, s["strike"], tf, opt)
            ivb = implied_vol(s["b0"], S, s["strike"], tb, opt)
            o = opt.lower()
            r[f"front_iv_{o}"] = ivf * 100 if ivf else np.nan
            r[f"back_iv_{o}"] = ivb * 100 if ivb else np.nan
            r[f"term_{o}"] = r[f"back_iv_{o}"] - r[f"front_iv_{o}"]
            r[f"cheap_{o}"] = s["f0"] / s["b0"]
            r[f"dist_{o}"] = abs(s["strike"] / S - 1) * 100
            got[opt] = s
        if len(got) == 2:
            r["term"] = np.nanmean([r["term_ce"], r["term_pe"]])
            r["front_iv"] = np.nanmean([r["front_iv_ce"], r["front_iv_pe"]])
            r["skew"] = r["front_iv_pe"] - r["front_iv_ce"]
            r["cheap"] = (got["CE"]["f0"] + got["PE"]["f0"]) / (got["CE"]["b0"] + got["PE"]["b0"])
            r["debit_pct_spot"] = (got["CE"]["b0"] - got["CE"]["f0"] + got["PE"]["b0"] - got["PE"]["f0"]) / S * 100
            r["front_iv_vs_vix"] = r["front_iv"] / c.vix_prev
        rows.append(r)
    F = pd.DataFrame(rows)
    for col in FEATS:
        if col not in F:
            F[col] = np.nan
    F["abs_mv5"], F["abs_mv10"] = F.mv5.abs(), F.mv10.abs()
    F["vix_rv"] = F.vix_prev - F.rv20
    return F


def family(F, ref):
    """Entry filters (feature, op, line, kind, mask). Quantile lines (kind q20..q80) from the rows in ref; round lines kind f0, f1, …"""
    out = [("none", "", None, "none", np.ones(len(F), bool))]
    for f in FEATS:
        x = F[f].values.astype(float)
        lines = [(float(np.nanquantile(x[ref], q)), f"q{int(round(q * 100))}") for q in QS] + \
                [(float(v), f"f{i}") for i, v in enumerate(FIXED.get(f, []))]
        for v, kind in lines:
            for op in (">=", "<="):
                with np.errstate(invalid="ignore"):
                    m = (x >= v) if op == ">=" else (x <= v)
                out.append((f, op, round(v, 3), kind, m & ~np.isnan(x)))
    return out


def seq_stats(after, exits):
    """Max DD (exit order), losing years, worst trade, win % of one rule's trades (after slippage)."""
    o = np.argsort(exits, kind="stable")
    x = after[o]
    eq = np.cumsum(x)
    dd = float((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()) if len(x) else 0.0
    yrs = pd.Series(x).groupby(pd.DatetimeIndex(exits[o]).year).sum()
    return int(dd), int((yrs < 0).sum()), int(x.min()), round(float((x > 0).mean() * 100), 1)


def main():
    data = build()
    F = features(data)
    print(f"{len(data)} weeks; spot found for {int(F.move_1116.notna().sum())}; IV features for {int(F.front_iv.notna().sum())}")
    W = len(data)
    entry = pd.to_datetime(F.entry).values
    fit = entry <= np.datetime64(FIT_END)
    combos = [(st, tp, sl, h) for st in STRUCTS for h in HOLDS for tp in TPS for sl in SLS]
    K = len(combos)
    NET, A05, A10, AV, CAPR = (np.zeros((W, K)) for _ in range(5))
    EXIT = np.full((W, K), np.datetime64("2000-01-01"), dtype="datetime64[D]")
    for j, (st, tp, sl, h) in enumerate(combos):
        for i, cy in enumerate(data):
            r = sim(cy, st, tp, sl, h)
            if r is None:
                continue
            AV[i, j] = 1
            NET[i, j], A05[i, j], A10[i, j] = r["net"], r["net"] - r["slip05"], r["net"] - 2 * r["slip05"]
            EXIT[i, j] = np.datetime64(r["exit"])
            c = cy["c"]
            CAPR[i, j] = c.prev_close * c.qty * (2 if st == "both" else 1) * (C.MARGIN_ELM_PCT + C.MARGIN_SPAN_PCT / 2) / 100 + r["debit_rs"]
    jb = combos.index(("both", 50, 100, 5))
    val = dict(n=int(AV[:, jb].sum()), net=int(NET[:, jb].sum()), after_slip=int(A05[:, jb].sum()))
    print("validation (both, TP50/SL100, to Friday) - engine report n 278, net -95,499, after slip -156,819 ->", val)
    years = (pd.Timestamp(F.entry.max()) - pd.Timestamp(F.entry.min())).days / 365.25 + 4 / 365.25
    A05F, A05T = A05 * fit[:, None], A05 * ~fit[:, None]

    # ---------- full-period search ----------
    fam = family(F, np.ones(W, bool))
    M = np.array([m for *_, m in fam], float)
    n, net, a05, a10 = M @ AV, M @ NET, M @ A05, M @ A10
    a05_fit, a05_test, n_fit, n_test = M @ A05F, M @ A05T, M @ (AV * fit[:, None]), M @ (AV * ~fit[:, None])
    cap = (M @ CAPR) / np.maximum(n, 1)
    nF = len(fam)
    fi, cj = np.repeat(np.arange(nF), K), np.tile(np.arange(K), nF)
    obj = lambda vals: np.array(vals, dtype=object)  # noqa: E731
    R = pd.DataFrame(dict(
        fi=fi, cj=cj, feature=obj([f[0] for f in fam])[fi], op=obj([f[1] for f in fam])[fi], line=obj([f[2] for f in fam])[fi],
        kind=obj([f[3] for f in fam])[fi], structure=obj([k[0] for k in combos])[cj], hold_days=np.array([k[3] for k in combos])[cj],
        tp_pct=obj([k[1] if k[1] is not None else "none" for k in combos])[cj], sl_pct=obj([k[2] if k[2] is not None else "none" for k in combos])[cj],
        n=n.ravel().astype(int), net=net.ravel().round().astype(int), after_slip=a05.ravel().round().astype(int),
        after_slip_1pt=a10.ravel().round().astype(int), n_2021_23=n_fit.ravel().astype(int), after_slip_2021_23=a05_fit.ravel().round().astype(int),
        n_2024_26=n_test.ravel().astype(int), after_slip_2024_26=a05_test.ravel().round().astype(int),
        breakeven_slip_pts=np.round(0.5 * net.ravel() / np.maximum(net.ravel() - a05.ravel(), 1e-9), 2),
        ret_pct_yr=np.round(a05.ravel() / np.maximum(cap.ravel(), 1) / years * 100, 2)))
    R = R[R.n >= MIN_N].reset_index(drop=True)
    s2 = R.after_slip > 0
    s3 = s2 & (R.after_slip_2021_23 > 0) & (R.after_slip_2024_26 > 0)
    s4 = s3 & (R.after_slip_1pt > 0)

    def add_seq(df):
        st = [seq_stats(A05[(fam[r.fi][4] & (AV[:, r.cj] > 0)), r.cj], EXIT[(fam[r.fi][4] & (AV[:, r.cj] > 0)), r.cj]) for r in df.itertuples()]
        return df.assign(max_dd=[s[0] for s in st], losing_years=[s[1] for s in st], worst=[s[2] for s in st], win_pct=[s[3] for s in st])

    short = add_seq(R[s4])
    s5 = short[short.losing_years <= 2]
    a05_map = {(r.feature, r.op, r.kind, r.structure, r.tp_pct, r.sl_pct, r.hold_days): r.after_slip for r in R.itertuples()}

    def nb_ok(r):
        if r.kind == "none":
            return True
        i = int(r.kind[1:])
        step = 10 if r.kind[0] == "q" else 1
        vals = [a05_map.get((r.feature, r.op, f"{r.kind[0]}{i + d}", r.structure, r.tp_pct, r.sl_pct, r.hold_days)) for d in (-step, step)]
        vals = [v for v in vals if v is not None]
        return len(vals) > 0 and all(v > 0 for v in vals)

    s5 = s5.assign(neighbours_ok=[nb_ok(r) for r in s5.itertuples()])
    s6 = s5[s5.neighbours_ok].sort_values("after_slip", ascending=False)
    counts = dict(total=len(R), s2=int(s2.sum()), s3=int(s3.sum()), s4=int(s4.sum()), s5=len(s5), s6=len(s6))
    print("screens:", counts)

    # ---------- the same search on shuffled weeks ----------
    def null(perms):
        best, c2, c4 = [], [], []
        for pi in perms:
            Mp = M[:, pi]
            ok = (Mp @ AV) >= MIN_N
            a = Mp @ A05
            best.append(np.where(ok, a, -np.inf).max())
            p2 = ok & (a > 0)
            c2.append(int(p2.sum()))
            c4.append(int((p2 & ((Mp @ A05F) > 0) & ((Mp @ A05T) > 0) & ((Mp @ A10) > 0)).sum()))
        return np.array(best), np.array(c2), np.array(c4)

    rng = np.random.default_rng(12)
    best = float(R.after_slip.max())
    nulls = {"random order": null([rng.permutation(W) for _ in range(N_RANDOM)]),
             "circular shift (keeps time pattern)": null([np.roll(np.arange(W), k) for k in range(26, W - 25)])}
    null_rows = []
    for name, (b, c2, c4) in nulls.items():
        null_rows.append(dict(null=name, runs=len(b), best_actual=int(best), best_null_median=int(np.median(b)), best_null_95=int(np.quantile(b, .95)),
                              p_best=round(float((b >= best).mean()), 3), positive_actual=counts["s2"], positive_null_median=int(np.median(c2)),
                              positive_null_95=int(np.quantile(c2, .95)), p_positive=round(float((c2 >= counts["s2"]).mean()), 3),
                              screens_actual=counts["s4"], screens_null_median=int(np.median(c4)), screens_null_95=int(np.quantile(c4, .95)),
                              p_screens=round(float((c4 >= counts["s4"]).mean()), 3)))
    NULL = pd.DataFrame(null_rows)
    print(NULL.to_string(index=False))

    # ---------- walk-forward of the search itself ----------
    wf_top, wf_sum = [], []
    for name, fm, tm in (("pick on 2021-23, score 2024-26", fit, ~fit), ("pick on 2024-26, score 2021-23", ~fit, fit)):
        famf = family(F, fm)
        Mf = np.array([m for *_, m in famf], float)
        nf, af, af10 = Mf @ (AV * fm[:, None]), Mf @ (A05 * fm[:, None]), Mf @ (A10 * fm[:, None])
        nt, at = Mf @ (AV * tm[:, None]), Mf @ (A05 * tm[:, None])
        elig = (nf >= MIN_N_FIT) & (nt >= 10)
        score = np.where(elig, af, -np.inf)
        for rank, idx in enumerate(np.argsort(score, axis=None)[::-1][:10]):
            i, j = np.unravel_index(idx, score.shape)
            f, op, v, kind, _ = famf[i]
            st, tp, sl, h = combos[j]
            filt = "no filter" if f == "none" else f"{f} {op} {v}"
            wf_top.append(dict(walk=name, rank=rank + 1, rule=f"{st} | TP {tp} SL {sl} | hold {h} d | {filt}", fit_n=int(nf[i, j]),
                               fit_after_slip=int(af[i, j]), test_n=int(nt[i, j]), test_after_slip=int(at[i, j])))
        good = elig & (af10 > 0)
        wf_sum.append(dict(walk=name, rules=int(elig.sum()), share_positive_in_test_all=round(float((at[elig] > 0).mean()) * 100, 1),
                           avg_test_all=int(at[elig].mean()), rules_good_in_fit=int(good.sum()),
                           share_positive_in_test_good=round(float((at[good] > 0).mean()) * 100, 1) if good.any() else None,
                           avg_test_good=int(at[good].mean()) if good.any() else None))
    WFT, WFS = pd.DataFrame(wf_top), pd.DataFrame(wf_sum)
    print(WFS.to_string(index=False))
    print(WFT.to_string(index=False))

    # ---------- tables ----------
    base = add_seq(R[R.feature == "none"]).sort_values("after_slip", ascending=False)
    top = add_seq(R.sort_values("after_slip", ascending=False).head(40))
    pick = s6.head(10) if len(s6) else top.head(10)
    by_year = []
    for r in pick.itertuples():
        m = fam[r.fi][4] & (AV[:, r.cj] > 0)
        yr = pd.Series(A05[m, r.cj]).groupby(pd.DatetimeIndex(entry[m]).year).sum().round().astype(int)
        filt = "no filter" if r.feature == "none" else f"{r.feature} {r.op} {r.line}"
        by_year.append({"rule": f"{r.structure} | TP {r.tp_pct} SL {r.sl_pct} | hold {r.hold_days} d | {filt}", "n": r.n, **yr.to_dict()})
    BY = pd.DataFrame(by_year)
    lead = R[(R.feature == "vix_chg5") & (R.op == ">=") & (R.kind == "f2") & (R.structure == "both") & (R.tp_pct == 50) & (R.sl_pct == 100) &
             (R.hold_days == 5)]
    b0 = base.iloc[0]
    wf1, wf2 = WFS.iloc[0], WFS.iloc[1]
    summary = pd.DataFrame([
        ("weeks (Mon 11:16 entry), 2021 - Nov-2026", W),
        ("priced: both sides / call side / put side", f"{int(AV[:, jb].sum())} / {int(AV[:, combos.index(('CE', 50, 100, 5))].sum())} / "
                                                         f"{int(AV[:, combos.index(('PE', 50, 100, 5))].sum())}"),
        ("validation (both, TP50/SL100, to Friday): n / net / after slip", f"{val['n']} / ₹{val['net']:,} / ₹{val['after_slip']:,} "
                                                                           "(engine report: 278 / −₹95,499 / −₹1,56,819)"),
        (f"rules tested with >= {MIN_N} trades", f"{counts['total']:,}"),
        ("best rule WITHOUT a filter (after 0.5-pt slip)", f"{b0.structure} TP {b0.tp_pct} SL {b0.sl_pct} hold {b0.hold_days} d: ₹{b0.after_slip:,}"),
        ("screen 1: positive after charges AND 0.5-pt slippage", f"{counts['s2']:,}"),
        ("screen 2: ... and positive in 2021-23 AND 2024-26", f"{counts['s3']:,}"),
        ("screen 3: ... and positive at 1-pt slippage", f"{counts['s4']:,}"),
        ("screen 4: ... and <= 2 losing years", f"{counts['s5']:,}"),
        ("screen 5: ... and both neighbouring lines positive = 'tradeable' candidates", f"{counts['s6']:,}"),
        *[(f"shuffled weeks, {r.null}: rules passing screens 1-3", f"median {r.screens_null_median}, 95% {r.screens_null_95} (actual {r.screens_actual}; "
                                                                    f"p {r.p_screens})") for r in NULL.itertuples()],
        *[(f"shuffled weeks, {r.null}: best rule after slip", f"median ₹{r.best_null_median:,}, 95% ₹{r.best_null_95:,} (actual ₹{r.best_actual:,}; "
                                                              f"p {r.p_best})") for r in NULL.itertuples()],
        ("walk-forward: rules good in 2021-23 (≥ 20 tr, + at 1-pt slip) -> positive in 2024-26",
         f"{wf1.share_positive_in_test_good}% of {wf1.rules_good_in_fit:,} (all rules: {wf1.share_positive_in_test_all}%); avg ₹{wf1.avg_test_good}"),
        ("walk-forward: rules good in 2024-26 -> positive in 2021-23",
         f"{wf2.share_positive_in_test_good}% of {wf2.rules_good_in_fit:,} (all rules: {wf2.share_positive_in_test_all}%); avg ₹{wf2.avg_test_good}"),
        ("walk-forward: best rule picked on 2021-23 -> 2024-26 after slip", f"₹{WFT.iloc[0].test_after_slip:,} ({WFT.iloc[0].rule})"),
        ("walk-forward: best rule picked on 2024-26 -> 2021-23 after slip", f"₹{WFT.iloc[10].test_after_slip:,} ({WFT.iloc[10].rule})"),
        ("earlier lead: both, TP50/SL100, to Friday, VIX 5-day change >= 10%",
         str(lead[["n", "net", "after_slip", "after_slip_1pt", "after_slip_2021_23", "after_slip_2024_26", "ret_pct_yr"]].to_dict("records"))),
        ("bond baseline", f"{BOND_PCT}% a year on the same capital"),
    ], columns=["item", "value"])
    out = C.OUTPUT_DIR / "WDC_rule_search.xlsx"
    with pd.ExcelWriter(out) as xw:
        summary.to_excel(xw, sheet_name="Summary", index=False)
        s6.drop(columns=["fi", "cj"]).to_excel(xw, sheet_name="Tradeable candidates", index=False)
        BY.to_excel(xw, sheet_name="Candidates by year", index=False)
        s5.drop(columns=["fi", "cj"]).sort_values("after_slip", ascending=False).to_excel(xw, sheet_name="Passed screens 1-4", index=False)
        top.drop(columns=["fi", "cj"]).to_excel(xw, sheet_name="Top 40 after slip", index=False)
        base.drop(columns=["fi", "cj"]).to_excel(xw, sheet_name="No filter - all exits", index=False)
        NULL.to_excel(xw, sheet_name="Shuffled weeks", index=False)
        WFS.to_excel(xw, sheet_name="Walk-forward summary", index=False)
        WFT.to_excel(xw, sheet_name="Walk-forward top 10", index=False)
        F.to_excel(xw, sheet_name="Entry features", index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    pd.set_option("display.max_colwidth", 140)
    print(summary.to_string(index=False))
    show = ["feature", "op", "line", "structure", "hold_days", "tp_pct", "sl_pct", "n", "net", "after_slip", "after_slip_1pt", "after_slip_2021_23",
            "after_slip_2024_26", "breakeven_slip_pts", "ret_pct_yr", "max_dd", "losing_years", "worst", "win_pct"]
    print("NO FILTER, best exits:\n", base[show].head(8).to_string(index=False))
    print("TOP 15 AFTER SLIP:\n", top[show].head(15).to_string(index=False))
    if len(s6):
        print("TRADEABLE CANDIDATES:\n", s6[show + ["neighbours_ok"]].head(25).to_string(index=False))
        print(BY.to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
