"""Weekly IC with the target and stop in RUPEES, as a share of the account capital (user request 11-Dec-2026):
TP = 0.5% of capital, SL = 1% of capital, on the condor's MTM P&L before charges (what the broker's MTM shows).

Capital ₹90,000 and ₹1,00,000 (the user's figure). Exchange margin for one lot (lot 65, NIFTY ≈ 25,700), rules from Nov-2024: SPAN ≈ the
wing's maximum loss (100 / 150 pts × 65 ≈ ₹6.5k / ₹9.8k) + 2% extreme-loss margin on each SOLD leg (2 × 2% × 25,700 × 65 ≈ ₹66.8k)
≈ ₹73–77k; on expiry day another 2% per sold leg, hedged or not (≈ ₹1.4L – only exp_exp holds on expiry day). Estimate only: the exact
figure = the four legs in a Kite basket -> Margin. Two ways to apply the capital to history:
  static – the same rupee target / stop every week (₹500 / ₹1,000 at ₹1L) whatever the lot (75 → 50 → 25 → 75 → 65);
  scaled – capital moves with the margin: capital × (NIFTY × lot) / (NIFTY today × 65) = the same rule at that week's margin.
Same trades, strikes and credit as the base reports (WIC_<timing>.xlsx); minute paths from intraday_stop.paths with each spread capped at its
width; checks at 15:16 only, every 15 min or every minute (target and stop both); exit at that minute's closes; costs = the base report's
cost per trade; slippage line = 0.5 pt per leg per fill.
Trades whose entry credit is at or above the wing width (impossible – a stale entry print) are left out (3 in all sets).
Part 2 – entry filters on the user's rule (static, both capitals' ₹1L version): single features known at entry × quantile thresholds (≥ / ≤,
>= 20% of the trades kept), walk-forward (fit 2021–23 -> test 2024–26 and the reverse) and a shuffle test (best filter vs the best filter found
on randomly re-assigned P&L).
Part 3 – the credit filter (the family that recurs in part 2) on the earlier %-of-credit TP/SL grid: only weeks with credit ÷ width at or
above the 50% / 70% quantile line, full period and out of sample (line from 2021–23 weeks, tested on 2024–26).
Part 4 – target = ₹500 + the trade's charges + 0.5-pt slippage (so a target exit nets ≈ ₹500), stop ₹1,000 / ₹2,000; no filter / credit filter.

Run:  python strategies/weekly_ic/analysis/capital_tp_sl.py [--timing mon_fri exp_exp 13_6] [--paths-cache DIR]
      -> output/weekly_ic/WIC_capital_tp_sl.xlsx"""
import argparse
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.analysis import intraday_stop as IS  # noqa: E402
from strategies.weekly_ic.report import stats  # noqa: E402

CAPITALS = [90_000, 100_000]
TP_CAP, SL_CAP = 0.5, 1.0                 # % of capital (user rule)
MAIN_CAPITAL = 100_000                    # filter scan / trade sheets
CHECKS = {"15:16": 0, "15 min": 15, "1 min": 1}
SENS_TP = [0.25, 0.5, 0.75, 1.0]          # sensitivity grid around the rule, % of capital (₹1L, static)
SENS_SL = [0.5, 1.0, 1.5, 2.0]
REF_LOT = 65                              # today's weekly lot
FIT_END = pd.Timestamp("2023-12-31")      # walk-forward split (entry date)
QS = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
MIN_FRAC = 0.2                            # a filter must keep >= 20% of the trades
N_SHUFFLE = 2000
FEATURES = {
    "vix_prev": "India VIX close before entry", "vix_chg5": "VIX % change, 5 days", "vix_chg10": "VIX % change, 10 days",
    "mv5": "NIFTY % move, 5 days", "mv10": "NIFTY % move, 10 days", "mv20": "NIFTY % move, 20 days",
    "abs_mv5": "|5-day move| %", "abs_mv10": "|10-day move| %", "rv10": "realised vol 10 days %", "rv20": "realised vol 20 days %",
    "vix_rv": "VIX − realised vol 20", "dma20": "% above the 20-day average", "gap": "entry-day opening gap %",
    "abs_gap": "|opening gap| %", "credit_pts": "credit, points", "credit_rs": "credit, rupees", "cw_pct": "credit ÷ width %",
    "dist_ce": "sold call % above spot", "dist_pe": "sold put % below spot", "dte_entry": "days to expiry at entry",
}
BIG = 10 ** 9
# Part 3: the credit filter (the only family that recurs in part 2) on the earlier %-of-credit grid (tp_sl_study.py)
PCT_TPS = [10, 15, 20, 25, 30, 35, 40, 50, None]
PCT_SLS = [50, 75, 100, 150, 200, None]
CW_QS = (0.5, 0.7)                        # trade only weeks with credit ÷ width >= this quantile of all weeks
PCT_CHECKS = ("15:16", "15 min")
# Part 4 (user, 11-Dec-2026): the target must clear charges and slippage – trigger = ₹500 + that trade's charges + 0.5-pt slippage (8 fills)
NET_TARGET = 500
NET_SLS = (1000, 2000)
DROPPED = []                              # trades with an impossible entry credit (>= wing width), not run


# ---------- trades, paths, features ----------
def load_base(timing, w):
    B = pd.read_excel(C.OUTPUT_DIR / f"WIC_{timing}.xlsx", f"Trades_h{w}").dropna(subset=["net"]).reset_index(drop=True)
    for c in ("entry", "exit_planned", "expiry"):
        B[c] = pd.to_datetime(B[c])
    S = pd.read_csv(C.STRIKE_SETS_DIR / f"strikes_{timing}.csv").groupby("trade_id").spot.first()
    T = pd.read_csv(C.TRADE_SETS_DIR / f"trades_{timing}.csv").set_index("trade_id").prev_close
    B["spot"] = B.trade_id.map(S)
    B["prev_close"] = B.trade_id.map(T)
    bad = B.credit >= np.maximum(B.buy_ce - B.sell_ce, B.sell_pe - B.buy_pe)    # credit above the wing = impossible entry print
    if bad.any():
        DROPPED.append(f"{timing} h{w}: " + ", ".join(f"{i} (credit {c:.1f} on a {wd}-pt wing, base net {n:+,.0f})"
                                                     for i, c, wd, n in zip(B.trade_id[bad], B.credit[bad], B.width[bad], B.net[bad])))
        print("dropped:", DROPPED[-1])
    return B[~bad].reset_index(drop=True)


def get_paths(timing, w, B, cache_dir):
    f = Path(cache_dir) / f"paths_{timing}_h{w}.pkl" if cache_dir else None
    if f and f.exists():
        return pickle.load(open(f, "rb"))
    P = {t.trade_id: IS.paths(t) for t in B.itertuples()}
    if f:
        f.parent.mkdir(parents=True, exist_ok=True)
        pickle.dump(P, open(f, "wb"))
    return P


def daily():
    N = pd.read_csv(C.INDEX_DAILY["NIFTY"], parse_dates=["date"]).set_index("date").sort_index()
    V = pd.read_csv(C.INDEX_DAILY["INDVIX"], parse_dates=["date"]).set_index("date").sort_index()
    return N, V


def add_features(B, N, V):
    c, lr = N.close.values, np.log(N.close).diff().values
    vc = V.close.values
    rows = []
    for t in B.itertuples():
        p = N.index.searchsorted(t.entry) - 1                 # close before entry
        q = V.index.searchsorted(t.entry) - 1
        op = N.open.get(t.entry, np.nan)
        rv = lambda n: np.std(lr[p - n + 1:p + 1], ddof=1) * np.sqrt(252) * 100  # noqa: E731
        rows.append(dict(
            vix_prev=t.vix_prev, vix_chg5=(vc[q] / vc[q - 5] - 1) * 100, vix_chg10=(vc[q] / vc[q - 10] - 1) * 100,
            mv5=(c[p] / c[p - 5] - 1) * 100, mv10=(c[p] / c[p - 10] - 1) * 100, mv20=(c[p] / c[p - 20] - 1) * 100,
            rv10=rv(10), rv20=rv(20), dma20=(c[p] / c[p - 19:p + 1].mean() - 1) * 100, gap=(op / c[p] - 1) * 100,
            credit_pts=t.credit, credit_rs=t.credit * t.qty, cw_pct=t.cw_pct,
            dist_ce=(t.sell_ce / t.spot - 1) * 100, dist_pe=(1 - t.sell_pe / t.spot) * 100, dte_entry=t.dte_entry))
    F = pd.DataFrame(rows)
    F["abs_mv5"], F["abs_mv10"], F["abs_gap"] = F.mv5.abs(), F.mv10.abs(), F.gap.abs()
    F["vix_rv"] = F.vix_prev - F.rv20
    return F[list(FEATURES)].round(3)


# ---------- simulation ----------
def checks(P, every):
    """Check minutes of one trade -> (pnl pts at each check, day no., minute index, time-exit pnl)."""
    v0 = P[0][1][IS.I1116]
    pn, dn, mn = [], [], []
    for n, (d, v) in enumerate(P):
        lo = IS.I1116 + 1 if n == 0 else 0
        idx = np.arange(lo, IS.I1516 + 1)
        idx = idx[(idx == IS.I1516) | ((idx % every == 0) if every else False)]
        pn.append(v[idx] - v0)
        dn.append(np.full(len(idx), n))
        mn.append(idx)
    return np.concatenate(pn), np.concatenate(dn), np.concatenate(mn), P[-1][1][IS.I1516] - v0


def first_exit(ck, tp, sl):
    """Same rule as intraday_stop.simulate (stop before target at a check; time exit at the last 15:16)."""
    pn, dn, mn, fin = ck
    ok = ~np.isnan(pn)
    s = np.flatnonzero(ok & (pn <= -sl))
    g = np.flatnonzero(ok & (pn >= tp))
    ks, kg = (s[0] if len(s) else BIG), (g[0] if len(g) else BIG)
    if ks == BIG and kg == BIG:
        return dn[-1], "TIME", fin, IS.I1516
    k, why = (ks, "STOPLOSS") if ks < kg else (kg, "TARGET")
    return dn[k], why, pn[k], mn[k]


def run(B, CK, P, tp_pts, sl_pts):
    """tp_pts / sl_pts: arrays (per trade) in points."""
    out = []
    for i, t in enumerate(B.itertuples()):
        n, why, pnl, m = first_exit(CK[i], tp_pts[i], sl_pts[i])
        gross = pnl * t.qty
        out.append(dict(trade_id=t.trade_id, entry=t.entry.date(), exit=P[t.trade_id][n][0], exit_time=str(IS.GRID[m])[:5],
                        days_held=int(n), reason=why, qty=t.qty, credit=t.credit, cw_pct=t.cw_pct, max_loss_rs=t.max_loss_rs,
                        tp_rs=round(tp_pts[i] * t.qty), sl_rs=round(sl_pts[i] * t.qty),
                        tp_pct_credit=round(tp_pts[i] / t.credit * 100, 1), sl_pct_credit=round(sl_pts[i] / t.credit * 100, 1),
                        pnl_pts=round(pnl, 2), gross=round(gross), cost=t.cost, net=round(gross - t.cost), slip_rs=t.slip_rs, note=t.note))
    return pd.DataFrame(out)


def years_span(df):
    return (pd.to_datetime(df.exit).max() - pd.to_datetime(df.entry).min()).days / 365.25


def summarise(df, capital_ref, cap_used):
    st = stats(df)
    e = pd.to_datetime(df.entry)
    yrs = years_span(df)
    return dict(**{k: st[k] for k in ("n", "net", "gross", "costs", "W", "L", "win_pct", "max_dd", "worst", "avg_win", "avg_loss", "PF",
                                      "targets", "stops", "time", "losing_years", "net_slip05")},
                net_2021_23=int(df.net[e <= FIT_END].sum()), net_2024_26=int(df.net[e > FIT_END].sum()),
                gross_per_trade=round(df.gross.mean()), cost_per_trade=round(df.cost.mean()),
                tp_pct_credit_med=df.tp_pct_credit.median(), sl_pct_credit_med=df.sl_pct_credit.median(),
                avg_days_held=round(df.days_held.mean(), 1),
                ret_pct_yr=round(st["net"] / capital_ref / yrs * 100, 2), avg_capital=round(np.mean(cap_used)))


# ---------- filters ----------
def dd(x):
    eq = np.cumsum(x)
    return float((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()) if len(x) else 0.0


def rule_masks(F, ref=None):
    """Quantile-threshold rules; thresholds from ref (default F). -> list of (feature, op, thr, mask over F)."""
    ref = F if ref is None else ref
    out = []
    for f in FEATURES:
        for q in QS:
            thr = float(np.nanquantile(ref[f], q))
            for op in (">=", "<="):
                m = (F[f] >= thr) if op == ">=" else (F[f] <= thr)
                out.append((f, op, round(thr, 3), m.fillna(False).values))
    return out


def rule_row(df, m, slip):
    x = df.net.values[m]
    e = pd.to_datetime(df.entry)[m]
    pos, neg = x[x > 0].sum(), -x[x <= 0].sum()
    return dict(n=int(m.sum()), net=int(x.sum()), net_slip05=int((x - slip[m]).sum()), max_dd=int(dd(x)),
                PF=round(pos / neg, 2) if neg else None, win_pct=round((x > 0).mean() * 100, 1) if len(x) else None,
                per_trade=round(x.mean()) if len(x) else None,
                net_2021_23=int(x[(e <= FIT_END).values].sum()), net_2024_26=int(x[(e > FIT_END).values].sum()))


def filter_scan(df, F, label):
    """df sorted by exit; F aligned to df. -> (top rules, best row with walk-forward and shuffle p)."""
    n0 = len(df)
    slip = df.slip_rs.values
    rules = [r for r in rule_masks(F) if r[3].sum() >= MIN_FRAC * n0]
    rows = [dict(set=label, feature=f, op=op, thr=thr, **rule_row(df, m, slip)) for f, op, thr, m in rules]
    R = pd.DataFrame(rows).sort_values("net", ascending=False)
    base = rule_row(df, np.ones(n0, bool), slip)
    # shuffle test: best net over the same rule set with P&L randomly re-assigned to trades
    M = np.array([m for *_, m in rules], dtype=float)
    pnl = df.net.values.astype(float)
    best = (M @ pnl).max()
    rng = np.random.default_rng(11)
    sh = np.array([(M @ rng.permutation(pnl)).max() for _ in range(N_SHUFFLE)])
    p_val = float((sh >= best).mean())
    # walk-forward both ways (thresholds and choice on the fit period only)
    e = pd.to_datetime(df.entry)
    wf = {}
    for name, fit, test in (("21-23 -> 24-26", e <= FIT_END, e > FIT_END), ("24-26 -> 21-23", e > FIT_END, e <= FIT_END)):
        Ff, Ft = F[fit.values].reset_index(drop=True), F[test.values].reset_index(drop=True)
        dff, dft = df[fit.values].reset_index(drop=True), df[test.values].reset_index(drop=True)
        cand = [(f, op, thr, m) for f, op, thr, m in rule_masks(Ff) if m.sum() >= MIN_FRAC * len(Ff)]
        f, op, thr, m = max(cand, key=lambda r: dff.net.values[r[3]].sum())
        mt = ((Ft[f] >= thr) if op == ">=" else (Ft[f] <= thr)).fillna(False).values
        wf[name] = dict(rule=f"{f} {op} {thr}", fit_n=int(m.sum()), fit_net=int(dff.net.values[m].sum()),
                        test_n=int(mt.sum()), test_net=int(dft.net.values[mt].sum()),
                        test_net_slip05=int((dft.net.values[mt] - dft.slip_rs.values[mt]).sum()),
                        test_all_net=int(dft.net.sum()))
    top = R.iloc[0]
    best_row = dict(set=label, n_all=n0, net_all=base["net"], dd_all=base["max_dd"],
                    best_rule=f"{top.feature} {top.op} {top.thr}", best_n=top.n, best_net=top.net, best_dd=top.max_dd,
                    best_PF=top.PF, best_net_slip05=top.net_slip05, best_2021_23=top.net_2021_23, best_2024_26=top.net_2024_26,
                    rules=len(R), rules_net_pos=int((R.net > 0).sum()),
                    rules_both_periods_pos=int(((R.net_2021_23 > 0) & (R.net_2024_26 > 0)).sum()),
                    rules_pos_after_slip=int((R.net_slip05 > 0).sum()), shuffle_p=round(p_val, 3),
                    shuffle_best_median=int(np.median(sh)), shuffle_best_p95=int(np.quantile(sh, .95)))
    for k, v in wf.items():
        for kk, vv in v.items():
            best_row[f"wf {k} {kk}"] = vv
    return R, best_row


def credit_filter_grid(B, CK, P, timing, w, chk):
    """%-of-credit TP/SL grid, only weeks with C/W >= a quantile line: full period (line from all weeks) and out of sample (line from
    2021–23 weeks, applied to 2024–26)."""
    e = pd.to_datetime(B.entry)
    fit, cr, cw = (e <= FIT_END).values, B.credit.values, B.cw_pct.values
    rows, frames = [], {}
    for tp in PCT_TPS:
        for sl in PCT_SLS:
            df = run(B, CK, P, (tp or BIG) / 100 * cr, (sl or BIG) / 100 * cr)
            net, slip = df.net.values, df.slip_rs.values
            for q in CW_QS:
                thr, thr_fit = np.quantile(cw, q), np.quantile(cw[fit], q)
                m, mt = cw >= thr, (~fit) & (cw >= thr_fit)
                d = df[m]
                rows.append(dict(timing=timing, width=w, check=chk, tp_pct=tp or "none", sl_pct=sl or "none", cw_quantile=q,
                                 cw_line=round(thr, 1), n=int(m.sum()), net=int(net[m].sum()), net_slip05=int((net[m] - slip[m]).sum()),
                                 max_dd=int(dd(d.sort_values(["exit", "entry"]).net.values)), worst=int(net[m].min()),
                                 net_2021_23=int(net[m & fit].sum()), net_2024_26=int(net[m & ~fit].sum()),
                                 oos_line=round(thr_fit, 1), oos_n=int(mt.sum()), oos_net=int(net[mt].sum()),
                                 oos_net_slip05=int((net[mt] - slip[mt]).sum()), unfiltered_net=int(net.sum())))
                frames[(tp, sl, q)] = d
    return rows, frames


def net_target_rows(B, CK, P, timing, w, chk):
    """Target = ₹500 + charges + slippage (a target exit nets ≈ ₹500), stop ₹1,000 / ₹2,000 MTM; no filter, the credit filter (C/W >= the
    70% line of all weeks) and out of sample (line from 2021–23 weeks, 2024–26 trades only). Results after charges AND 0.5-pt slippage."""
    qty = B.qty.values.astype(float)
    tp_rs = NET_TARGET + B.cost.values + B.slip_rs.values
    e = pd.to_datetime(B.entry)
    fit, cw = (e <= FIT_END).values, B.cw_pct.values
    thr, thr_fit = np.quantile(cw, .7), np.quantile(cw[fit], .7)
    rows = []
    for sl in NET_SLS:
        df = run(B, CK, P, tp_rs / qty, np.full(len(B), float(sl)) / qty)
        after = df.net.values - df.slip_rs.values
        for filt, m in (("none", np.ones(len(B), bool)), (f"C/W >= {thr:.1f}", cw >= thr), (f"2024-26 only, line from 2021-23: C/W >= {thr_fit:.1f}", (~fit) & (cw >= thr_fit))):
            d = df[m].assign(after=after[m]).sort_values(["exit", "entry"])
            rows.append(dict(timing=timing, width=w, check=chk, sl_rs=sl, filter=filt, n=int(m.sum()), tp_trigger_med=int(np.median(tp_rs[m])),
                             targets=int((d.reason == "TARGET").sum()), stops=int((d.reason == "STOPLOSS").sum()), time=int((d.reason == "TIME").sum()),
                             net_before_slip=int(df.net.values[m].sum()), net_after_slip=int(after[m].sum()),
                             after_slip_2021_23=int(after[m & fit].sum()), after_slip_2024_26=int(after[m & ~fit].sum()),
                             max_dd_after_slip=int(dd(d.after.values))))
    return rows


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timing", nargs="*", default=list(C.TIMINGS))
    ap.add_argument("--paths-cache", default=None, help="folder to keep the minute paths between runs")
    ap.add_argument("--out", default=str(C.OUTPUT_DIR / "WIC_capital_tp_sl.xlsx"))
    a = ap.parse_args()
    IS.CAP = True
    N, V = daily()
    n_ref = float(N.close.iloc[-1])
    summ, sens, tops, bests, trade_sheets, cgrid, cframes, nett = [], [], [], [], {}, [], {}, []
    for timing in a.timing:
        for w in C.HEDGE_WIDTHS:
            B = load_base(timing, w)
            P = get_paths(timing, w, B, a.paths_cache)
            F = add_features(B, N, V)
            qty, spot = B.qty.values.astype(float), B.prev_close.values.astype(float)
            for chk, every in CHECKS.items():
                CK = [checks(P[t], every) for t in B.trade_id]
                for cap in CAPITALS:
                    for scale in ("static", "scaled"):
                        capt = np.full(len(B), float(cap)) if scale == "static" else cap * spot * qty / (n_ref * REF_LOT)
                        df = run(B, CK, P, TP_CAP / 100 * capt / qty, SL_CAP / 100 * capt / qty)
                        r = summarise(df, cap, capt)
                        summ.append(dict(timing=timing, width=w, check=chk, capital=cap, scaling=scale,
                                         tp_rs=f"{TP_CAP}% = {round(TP_CAP / 100 * cap):,}", sl_rs=f"{SL_CAP}% = {round(SL_CAP / 100 * cap):,}", **r))
                        if cap == MAIN_CAPITAL and scale == "static":
                            g = df.join(F.drop(columns=[c for c in F.columns if c in df.columns]))
                            trade_sheets[(timing, w, chk)] = g
                            dfs = g.sort_values(["exit", "entry"]).reset_index(drop=True)
                            R, br = filter_scan(dfs[df.columns], dfs[list(FEATURES)], f"{timing} h{w} {chk}")
                            tops.append(R.head(10))
                            bests.append(br)
                        print(f"{timing:7s} h{w} {chk:6s} ₹{cap:,} {scale:6s} net {r['net']:>9,} gross {r['gross']:>8,} DD {r['max_dd']:>8,} "
                              f"T/S/time {r['targets']}/{r['stops']}/{r['time']} 21-23 {r['net_2021_23']:>8,} 24-26 {r['net_2024_26']:>8,}", flush=True)
                nett += net_target_rows(B, CK, P, timing, w, chk)
                if chk in PCT_CHECKS:
                    r3, f3 = credit_filter_grid(B, CK, P, timing, w, chk)
                    cgrid += r3
                    cframes.update({(timing, w, chk) + k: v for k, v in f3.items()})
                for tpc in SENS_TP:
                    for slc in SENS_SL:
                        capt = np.full(len(B), float(MAIN_CAPITAL))
                        df = run(B, CK, P, tpc / 100 * capt / qty, slc / 100 * capt / qty)
                        r = summarise(df, MAIN_CAPITAL, capt)
                        sens.append(dict(timing=timing, width=w, check=chk, tp_pct_capital=tpc, sl_pct_capital=slc,
                                         tp_rs=round(tpc / 100 * MAIN_CAPITAL), sl_rs=round(slc / 100 * MAIN_CAPITAL), **r))
    S, SE, BE = pd.DataFrame(summ), pd.DataFrame(sens), pd.DataFrame(bests)
    TOP = pd.concat(tops)
    yrs = []
    for (timing, w, chk), g in trade_sheets.items():
        y = g.groupby(pd.to_datetime(g.exit).dt.year).net.sum()
        yrs.append(dict(timing=timing, width=w, check=chk, **{str(k): int(v) for k, v in y.items()}))
    with pd.ExcelWriter(a.out) as xw:
        S.to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame(yrs).to_excel(xw, sheet_name="By year (Rs1L static)", index=False)
        SE.sort_values(["timing", "width", "check", "net"], ascending=[True, True, True, False]).to_excel(xw, sheet_name="Sensitivity (Rs1L)", index=False)
        BE.to_excel(xw, sheet_name="Filters - best per set", index=False)
        TOP.to_excel(xw, sheet_name="Filters - top 10 per set", index=False)
        CG = pd.DataFrame(cgrid)
        CG.sort_values("net_slip05", ascending=False).to_excel(xw, sheet_name="Credit filter on % grid", index=False)
        ok = CG[(CG.net_2021_23 > 0) & (CG.net_2024_26 > 0)]
        if len(ok):
            b = ok.loc[ok.net_slip05.idxmax()]
            k = (b.timing, b.width, b.check, None if b.tp_pct == "none" else b.tp_pct, None if b.sl_pct == "none" else b.sl_pct, b.cw_quantile)
            d = cframes[k]
            d.to_excel(xw, sheet_name="Credit filter best - trades", index=False)
            print(f"part 3 best (both periods > 0): {b.timing} h{b.width} {b.check} TP {b.tp_pct} SL {b.sl_pct} C/W >= {b.cw_line} "
                  f"n {b.n} net {b.net:,} slip {b.net_slip05:,} DD {b.max_dd:,} | out of sample {b.oos_n} tr {b.oos_net:,} slip {b.oos_net_slip05:,}")
        print(f"part 3: runs {len(CG)}, net > 0 {(CG.net > 0).sum()}, after slip > 0 {(CG.net_slip05 > 0).sum()}, both periods & slip > 0 "
              f"{((CG.net_2021_23 > 0) & (CG.net_2024_26 > 0) & (CG.net_slip05 > 0)).sum()}, out of sample after slip > 0 {(CG.oos_net_slip05 > 0).sum()}")
        NT = pd.DataFrame(nett)
        NT.sort_values("net_after_slip", ascending=False).to_excel(xw, sheet_name="Net Rs500 target", index=False)
        for f in ("none", "C/W", "2024"):
            g = NT[NT["filter"].str.startswith(f)]
            print(f"part 4 (target = ₹500 + charges + slippage), filter {f}: runs {len(g)}, after slippage > 0: {(g.net_after_slip > 0).sum()}, "
                  f"best {g.net_after_slip.max():,} ({g.loc[g.net_after_slip.idxmax(), ['timing', 'width', 'check', 'sl_rs']].tolist()})")
        pd.DataFrame([dict(feature=k, meaning=v) for k, v in FEATURES.items()]).to_excel(xw, sheet_name="Feature list", index=False)
        for (timing, w, chk), g in trade_sheets.items():
            g.to_excel(xw, sheet_name=f"{timing} h{w} {chk}".replace(":", "")[:31], index=False)
        pd.DataFrame({"note": [__doc__, f"NIFTY reference close {n_ref:,.2f} ({N.index[-1].date()}), reference lot {REF_LOT}.",
                               "Not run (entry credit >= wing width = bad entry print): " + ("; ".join(DROPPED) or "none")]}).to_excel(
            xw, sheet_name="Notes", index=False)
    print("->", a.out)


if __name__ == "__main__":
    main()
