"""Entry-filter study for the calendar + wing (default: wing 200, 43-DTE entry, round-100 strikes) – can a rule known BEFORE the entry skip the losers?

Features at the 11:16 entry (NSE closes before the entry day, India VIX before the entry day, entry-day prices): the condor's own filters (10-day move),
5 / 20-day moves, VIX level / change, realised volatility, VIX − RV, distance from the 50-DMA, entry-day gap, sold-leg / back-month IV, term structure,
put-call IV skew, strike distances, debit, model max profit, max profit ÷ debit (the analogue of the condor's credit test), max profit ÷ model worst case.

Outputs (output/calendar_wing/CW_filter_study_w<wing>.xlsx): correlations, every single-feature line (kept trades) by period, walk-forward fits,
and a permutation test (how big a gain the BEST of all lines shows when P&L is shuffled across trades = the gain you get by luck from scanning).

Run: python strategies/calendar_wing/analysis/filter_study.py [--wing 200]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.calendar_wing import config as C                                  # noqa: E402
from strategies.calendar_wing.engine import load_rows, pick_wing, legs_of, spot, years, ND, key   # noqa: E402
from strategies.calendar_wing.report import trades, stats, VIX                    # noqa: E402
from shared.options_math import implied_vol                                       # noqa: E402
from shared.pricing import price_at                                               # noqa: E402

RULES = {
    "A user rule (maxprofit TP50 SL100)": dict(mode="maxprofit", tp=50, sl=100),
    "B hold to 18 DTE (no TP/SL)": dict(mode="debit", tp=999, sl=999),
    "C maxprofit TP100 no stop (post-hoc)": dict(mode="maxprofit", tp=100, sl=999),
}


def entry_features(r, wing):
    e, fr = r.entry_date.date(), r.front_expiry.date()
    h = pick_wing(r, wing)
    L = legs_of(r, h)
    p0 = [price_at(key(x, k, o), e, C.ENTRY_TIME)[0] for _, x, k, o in L]
    s0 = spot(e)
    iv = [implied_vol(p, s0, k, years(e, x, C.ENTRY_TIME), o) for (q, x, k, o), p in zip(L, p0)]
    c = ND.close[ND.index < pd.Timestamp(e)]
    v = VIX[VIX.index < pd.Timestamp(e)]
    lr = np.log(c.iloc[-21:]).diff().dropna()
    rv20 = float(lr.std() * np.sqrt(252) * 100)
    f = dict(id=r.id,
             move_10d=(c.iloc[-1] / c.iloc[-11] - 1) * 100, abs_move_10d=abs(c.iloc[-1] / c.iloc[-11] - 1) * 100,
             move_5d=(c.iloc[-1] / c.iloc[-6] - 1) * 100, move_20d=(c.iloc[-1] / c.iloc[-21] - 1) * 100,
             range_10d=(c.iloc[-10:].max() - c.iloc[-10:].min()) / c.iloc[-1] * 100,
             dist_50dma=(c.iloc[-1] / c.iloc[-50:].mean() - 1) * 100, dist_250hi=(c.iloc[-1] / c.iloc[-250:].max() - 1) * 100,
             vix=float(v.iloc[-1]), vix_ch10=(v.iloc[-1] / v.iloc[-11] - 1) * 100, rv20=rv20, vix_minus_rv=float(v.iloc[-1]) - rv20,
             gap_entry=(ND.open.get(pd.Timestamp(e), np.nan) / c.iloc[-1] - 1) * 100,
             ce_dist=(r.ce / s0 - 1) * 100, pe_dist=(1 - r.pe / s0) * 100)
    f["strike_width_pct"] = f["ce_dist"] + f["pe_dist"]
    f["strike_asym"] = f["ce_dist"] - f["pe_dist"]
    if all(iv):
        f["front_iv"] = (iv[0] + iv[3]) / 2 * 100
        f["back_iv"] = (iv[2] + iv[5]) / 2 * 100
        f["term_iv"] = f["back_iv"] - f["front_iv"]
        f["skew_iv"] = (iv[3] - iv[0]) * 100            # sold put IV − sold call IV
        f["wing_iv_slope_ce"] = (iv[1] - iv[0]) * 100
        f["wing_iv_slope_pe"] = (iv[4] - iv[3]) * 100
    return f


def dd(series_net, exit_dates):
    d = pd.DataFrame(dict(n=series_net.values, x=pd.to_datetime(exit_dates).values)).sort_values("x")
    cum = d.n.cumsum()
    return float((cum - cum.cummax().clip(lower=0)).min()) if len(d) else 0.0


def line_stats(T, mask):
    k = T[mask]
    if not len(k):
        return dict(n=0, net=0, dd=0, worst=0, PF=None, W=0)
    w, l = k.net[k.net > 0].sum(), -k.net[k.net <= 0].sum()
    return dict(n=len(k), net=round(k.net.sum()), dd=round(dd(k.net, k.exit)), worst=round(k.net.min()), W=int((k.net > 0).sum()),
                PF=round(w / l, 2) if l else None)


def main():
    ap = argparse.ArgumentParser(description="Calendar + wing entry-filter study")
    ap.add_argument("--wing", type=int, default=200)
    ap.add_argument("--perms", type=int, default=2000)
    a = ap.parse_args()
    S = load_rows()
    F = pd.DataFrame([entry_features(r, a.wing) for r in S.itertuples()]).set_index("id")
    feats = [c for c in F.columns]
    out, notes = {}, []
    rng = np.random.default_rng(7)
    for rname, rk in RULES.items():
        T = trades(S, wing=a.wing, **rk).set_index("id").join(F)
        T["entry_year"] = pd.to_datetime(T.entry).dt.year
        T["p1"] = T.entry_year < 2021                       # 2019-20 (out of sample for 2021-26 fits)
        T["early"] = T.entry_year < 2024                    # 2019-23
        base = dict(all=line_stats(T, T.index == T.index), p1920=line_stats(T, T.p1), p2126=line_stats(T, ~T.p1))
        # ---- correlations
        cor = pd.DataFrame({f: dict(all=T[f].corr(T.net), spearman=T[f].rank().corr(T.net.rank()),
                                    p1920=T[T.p1][f].corr(T[T.p1].net), p2126=T[~T.p1][f].corr(T[~T.p1].net)) for f in feats}).T.round(2)
        # ---- lines
        lines, masks = [], []
        N = len(T)
        for f in feats:
            x = T[f]
            for q in (10, 20, 30, 40, 50, 60, 70, 80, 90):
                t = float(np.nanpercentile(x, q))
                for op in (">=", "<="):
                    m = (x >= t) if op == ">=" else (x <= t)
                    m = m.fillna(False)
                    if m.sum() < 0.4 * N or m.sum() > 0.95 * N:
                        continue
                    s_all, s1, s2 = line_stats(T, m), line_stats(T, m & T.p1), line_stats(T, m & ~T.p1)
                    lines.append(dict(feature=f, op=op, threshold=round(t, 2), keep_pct=round(100 * m.mean()), **{f"all_{k}": v for k, v in s_all.items()},
                                      **{f"p1920_{k}": v for k, v in s1.items() if k in ("n", "net")},
                                      **{f"p2126_{k}": v for k, v in s2.items() if k in ("n", "net")}))
                    masks.append(m.values)
        L = pd.DataFrame(lines)
        L["gain_all"] = L.all_net - base["all"]["net"]
        L["gain_p1920"] = L.p1920_net - base["p1920"]["net"]
        L["gain_p2126"] = L.p2126_net - base["p2126"]["net"]
        L["both_periods_better"] = (L.gain_p1920 > 0) & (L.gain_p2126 > 0)
        L = L.sort_values("gain_all", ascending=False)
        # ---- permutation: the best gain of ANY line when the P&L is shuffled across trades
        M = np.array(masks, dtype=float)
        net = T.net.values
        best_real = float(L.gain_all.max())
        null = np.array([(M @ rng.permutation(net)).max() - net.sum() for _ in range(a.perms)])
        p_val = float((null >= best_real).mean())
        # ---- walk-forward: fit the best line (max net, >= 50% kept) on one period, apply the same absolute threshold to the other
        wf = []
        for fit_name, fit_m in (("fit 2021-26 -> test 2019-20", ~T.p1), ("fit 2019-20 -> test 2021-26", T.p1),
                                ("fit 2019-23 -> test 2024-26", T.early), ("fit 2024-26 -> test 2019-23", ~T.early)):
            test_m = ~fit_m
            best = None
            for f in feats:
                xf = T.loc[fit_m, f]
                for q in range(10, 100, 10):
                    t = float(np.nanpercentile(xf, q))
                    for op in (">=", "<="):
                        keep = ((T[f] >= t) if op == ">=" else (T[f] <= t)).fillna(False)
                        kf = keep & fit_m
                        if kf.sum() < 0.5 * fit_m.sum() or kf.sum() > 0.95 * fit_m.sum():
                            continue
                        g = T.net[kf].sum()
                        if best is None or g > best[0]:
                            best = (g, f, op, t)
            g, f, op, t = best
            keep = ((T[f] >= t) if op == ">=" else (T[f] <= t)).fillna(False)
            wf.append(dict(split=fit_name, line=f"{f} {op} {t:.2f}", fit_all=line_stats(T, fit_m)["net"], fit_kept=line_stats(T, keep & fit_m)["net"],
                           test_all_n=line_stats(T, test_m)["n"], test_all_net=line_stats(T, test_m)["net"], test_all_dd=line_stats(T, test_m)["dd"],
                           test_kept_n=line_stats(T, keep & test_m)["n"], test_kept_net=line_stats(T, keep & test_m)["net"],
                           test_kept_dd=line_stats(T, keep & test_m)["dd"]))
        WF = pd.DataFrame(wf)
        out[rname] = dict(T=T, cor=cor, L=L, WF=WF, base=base, p=p_val, best_real=best_real, null95=float(np.percentile(null, 95)))
        print("=" * 100); print(rname); print("unfiltered", base)
        print("CORRELATION with net P&L (|all| >= 0.2 shown):"); print(cor[cor["all"].abs() >= 0.2].to_string())
        print("TOP LINES by total net gain:"); print(L.head(12)[["feature", "op", "threshold", "keep_pct", "all_n", "all_net", "all_dd", "all_PF", "gain_p1920", "gain_p2126", "both_periods_better"]].to_string())
        print("TOP LINES that improve BOTH periods:"); print(L[L.both_periods_better].head(10)[["feature", "op", "threshold", "keep_pct", "all_n", "all_net", "all_dd", "all_PF", "p1920_net", "p2126_net", "gain_p1920", "gain_p2126"]].to_string())
        print(f"PERMUTATION: best real gain ₹{best_real:,.0f}; shuffled-P&L best gain 95th pct ₹{np.percentile(null, 95):,.0f}, median ₹{np.median(null):,.0f}; p = {p_val:.3f}")
        print("WALK-FORWARD:"); print(WF.to_string())
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    f = C.OUTPUT_DIR / f"CW_filter_study_w{a.wing}{C.SUFFIX}{C.EXIT_SUFFIX}.xlsx"
    with pd.ExcelWriter(f) as w:
        F.round(3).to_excel(w, sheet_name="Entry features")
        for i, (rname, d) in enumerate(out.items()):
            tag = rname[0]
            d["T"].round(2).to_excel(w, sheet_name=f"{tag} trades")
            d["cor"].to_excel(w, sheet_name=f"{tag} correlations")
            d["L"].to_excel(w, sheet_name=f"{tag} lines", index=False)
            d["WF"].to_excel(w, sheet_name=f"{tag} walk-forward", index=False)
    print(f"saved {f}")


if __name__ == "__main__":
    main()
