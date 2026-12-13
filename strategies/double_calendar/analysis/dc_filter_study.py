"""Double calendar entry-filter study (user request 11-Dec-2026: "the DC will be better with a filter like VIX is increasing, and then
better than the IC").

DC = rule C's double calendar run in EVERY monthly cycle: Monday 11:16, 43 DTE (the condor's entry), sell the front-month ~30-delta CE + PE,
buy the same strikes in the next monthly expiry, TP +50% / SL -100% of the debit, one 15:16 check incl. the entry day, 18-DTE time exit,
1 lot, VIX-centred strikes with the fallback (strike sets dc30_w6_fbv, dc30_w6_fbv_2609, dc30_w6_fbv_2019_2020).
Periods: 2021-26 = front expiries Feb-2021 .. Sep-2026 (the rulebook's 68 cycles; 2212 and 2301 have no DC price); 2019-20 = out of sample.

1. The user's filter exactly as stated, decided before looking: "VIX is increasing" = India VIX close before entry above its close 5 (and
   10) trading days earlier; neighbours 1 / 3 / 20 days and VIX above its 20-day average.
2. Scan: every feature known at entry (VIX level / changes / vs average / percentile, NIFTY moves, 50-DMA, realised vol, VIX - realised vol,
   front / back IV at 11:16, term spread, skew, debit) with thresholds at the 20/33/50/67/80% quantiles (and 0 for changes), both
   directions, at least 15 trades; plus VIX-level x VIX-change pairs.
3. Robustness: 2021-23 vs 2024-26, 2019-20 with the same thresholds, walk-forward fits, a permutation test of the whole scan
   (how good is the best filter when the P&L is shuffled across months?), random-subset luck test of the user's filter,
   volume-aware prices (see ic_vs_dc_in_ic_months.py) and 0.5-pt slippage.
4. Comparison with the iron condor rule and the rulebook.
Run from the repo root:  python strategies/double_calendar/analysis/dc_filter_study.py
Writes output/double_calendar/DC_filter_study_2021_2026.xlsx
"""
import math
import os
import sys

sys.path.insert(0, os.getcwd())
import numpy as np
import pandas as pd

from strategies.double_calendar import config as C
import strategies.double_calendar.engine as DE
from strategies.double_calendar.analysis.ic_vs_dc_in_ic_months import vol_price_at, ORIG_PRICE_AT, dd, daily_dd
from shared.options_math import implied_vol
from shared.calendar import lot_size

OUT = C.OUTPUT_DIR / "DC_filter_study_2021_2026.xlsx"
RULEBOOK = "output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx"
VIX = pd.read_csv("data/shared/india_vix_daily.csv", parse_dates=["date"]).set_index("date").close
ND = pd.read_csv("data/shared/nifty_daily.csv", parse_dates=["date"]).set_index("date").close
MIN_N = 15
SLIP_PTS = 0.5
RNG = np.random.default_rng(11122026)


def run_cycle(s, rule):
    r = type("R", (), dict(id=int(s.name), **s.to_dict()))()
    DE.price_at = ORIG_PRICE_AT if rule == "booked" else vol_price_at
    try:
        return DE.run(r, 50, 100, 18, detail=True)
    finally:
        DE.price_at = ORIG_PRICE_AT


def features(s, x):
    e = pd.Timestamp(s.entry_date)
    v, n = VIX[VIX.index < e], ND[ND.index < e]
    v0 = float(v.iloc[-1])
    f = dict(vix=v0)
    for k in (1, 3, 5, 10, 20):
        f[f"vix_chg{k}d_pct"] = (v0 / v.iloc[-1 - k] - 1) * 100
    f["vix_vs_ma20_pct"] = (v0 / v.iloc[-20:].mean() - 1) * 100
    f["vix_vs_ma50_pct"] = (v0 / v.iloc[-50:].mean() - 1) * 100
    f["vix_pctile_1y"] = float((v.iloc[-252:] < v0).mean() * 100)
    for k in (5, 10, 20):
        f[f"move{k}d_pct"] = (n.iloc[-1] / n.iloc[-1 - k] - 1) * 100
    f["nifty_vs_50dma_pct"] = (n.iloc[-1] / n.iloc[-50:].mean() - 1) * 100
    rv = float(np.log(n).diff().iloc[-20:].std() * math.sqrt(252) * 100)
    f["rv20"] = rv
    f["vix_minus_rv20"] = v0 - rv
    d = s.entry_date.date()
    sp = DE.spot(d)
    T1, T2 = DE.years(d, s.front_expiry.date(), C.ENTRY_TIME), DE.years(d, s.back_expiry.date(), C.ENTRY_TIME)
    px = [ORIG_PRICE_AT(DE.key(xp, k, o), d, C.ENTRY_TIME)[0] for _, xp, k, o in DE.legs_of(type("R", (), s.to_dict())())]
    iv = [implied_vol(px[0], sp, s.ce, T1, "CE"), implied_vol(px[1], sp, s.pe, T1, "PE"),
          implied_vol(px[2], sp, s.ce, T2, "CE"), implied_vol(px[3], sp, s.pe, T2, "PE")]
    iv = [None if a is None else a * 100 for a in iv]
    fi = [a for a in iv[:2] if a]; bi = [a for a in iv[2:] if a]
    f["front_iv"] = np.mean(fi) if fi else np.nan
    f["back_iv"] = np.mean(bi) if bi else np.nan
    f["term_back_minus_front"] = f["back_iv"] - f["front_iv"]
    f["put_skew_front"] = iv[1] - iv[0] if iv[0] and iv[1] else np.nan
    f["debit_pct_spot"] = x["debit"] / sp * 100 if sp else np.nan
    return f


def summary(sub, lab, net_col="net"):
    if not len(sub):
        return dict(filter=lab, trades=0)
    nets = sub[net_col]
    win, loss = nets[nets > 0], nets[nets <= 0]
    out = dict(filter=lab, trades=len(sub), net_rs=round(nets.sum()), winners=len(win), worst_rs=round(nets.min()),
               max_dd_closed_rs=round(dd(nets)), profit_factor=round(win.sum() / -loss.sum(), 2) if loss.sum() < 0 else None)
    if net_col == "net":
        out["max_dd_daily_marked_rs"] = round(daily_dd(list(zip(sub.net, sub.cost, sub.path))))
    return out


def by_period(D, mask, lab):
    row = summary(D[mask & (D.period == "2021-26")], lab)
    for p, m in (("2021-23", D.year <= 2023), ("2024-26", D.year >= 2024)):
        s = D[mask & (D.period == "2021-26") & m]
        row[f"{p}_n"], row[f"{p}_net_rs"], row[f"{p}_dd_rs"] = len(s), round(s.net.sum()), round(dd(s.net))
    s = D[mask & (D.period == "2019-20")]
    row["2019-20_n"], row["2019-20_net_rs"], row["2019-20_dd_rs"] = len(s), round(s.net.sum()), round(dd(s.net))
    s = D[mask & (D.period == "2021-26")]
    row["volaware_net_rs"], row["volaware_dd_rs"] = round(s.net_vol.sum()), round(dd(s.net_vol))
    row["slip_0.5pt_net_rs"] = round((s.net - s.slip).sum())
    return row


def scan_filters(D, feats, min_n=MIN_N):
    """[(label, mask)] of single-feature filters (quantile thresholds + 0 for change features, both directions) and VIX pairs,
    thresholds read from the 2021-26 rows only."""
    base = D[D.period == "2021-26"]
    out = []
    for f in feats:
        q = sorted(set(np.round(base[f].quantile([0.2, 1 / 3, 0.5, 2 / 3, 0.8]).values, 2)) | ({0.0} if "chg" in f or "vs_" in f or "move" in f else set()))
        for t in q:
            for op in (">=", "<="):
                m = (D[f] >= t) if op == ">=" else (D[f] <= t)
                if (m & (D.period == "2021-26")).sum() >= min_n:
                    out.append((f"{f} {op} {t:g}", m))
    for lv in (13, 14, 15, 16):
        for ch in ("vix_chg5d_pct", "vix_chg10d_pct", "vix_vs_ma20_pct"):
            for op in (">=", "<="):
                m = (D.vix >= lv) & ((D[ch] >= 0) if op == ">=" else (D[ch] <= 0))
                if (m & (D.period == "2021-26")).sum() >= min_n:
                    out.append((f"vix >= {lv} & {ch} {op} 0", m))
    return out


def score(nets):
    d = dd(nets)
    return nets.sum() / max(-d, 1000.0)          # recovery factor (net / max drawdown), drawdowns under Rs 1,000 count as 1,000


def main():
    S = pd.concat([pd.read_csv(C.STRIKE_SETS_DIR / f"strikes_{n}.csv", parse_dates=["entry_date", "front_expiry", "back_expiry"])
                   for n in ("dc30_w6_fbv_2019_2020", "dc30_w6_fbv", "dc30_w6_fbv_2609")]).set_index("id")
    rows = []
    for cid, s in S.sort_index().iterrows():
        x, y = run_cycle(s, "booked"), run_cycle(s, "vol")
        if x is None:
            continue
        q = lot_size(s.front_expiry.date())
        rows.append(dict(id=cid, expiry=s.front_expiry.strftime("%b-%Y"), entry=s.entry_date.strftime("%d-%b-%y"),
                         period="2019-20" if cid <= 2101 else "2021-26", year=2000 + cid // 100, strikes=f"{int(s.ce)} CE / {int(s.pe)} PE",
                         debit_rs=round(x["debit"] * x["qty"]), reason=x["reason"], exit=x["exit"].strftime("%d-%b-%y"),
                         net=x["net"], cost=x["cost"], path=[(d, g) for d, g, _ in x["path"]],
                         worst_mark_rs=round(min(g for _, g, _ in x["path"]) - x["cost"]),
                         net_vol=y["net"] if y else x["net"], slip=SLIP_PTS * 8 * q,
                         nifty_move_pct=round((ND.get(pd.Timestamp(x["exit"])) / ND.get(pd.Timestamp(x["entry"])) - 1) * 100, 2),
                         **features(s, x)))
    D = pd.DataFrame(rows).reset_index(drop=True)
    feats = [c for c in D.columns if c not in ("id", "expiry", "entry", "period", "year", "strikes", "debit_rs", "reason", "exit", "net",
                                               "cost", "path", "worst_mark_rs", "net_vol", "slip", "nifty_move_pct")]
    P = D[D.period == "2021-26"]

    # ---- benchmarks ----
    A = pd.read_excel(RULEBOOK, "All months 2019-26")
    A["id"] = pd.to_datetime(A.expiry_month, format="%b-%Y").dt.strftime("%y%m").astype(int)
    A26 = A[A.period == "2021-26"]
    ic = A26[A26.decision.str.contains("iron condor")]
    bench = [dict(filter="BENCHMARK iron condor rule (37 condor months)", trades=len(ic), net_rs=round(ic.net_rs.sum()),
                  winners=int((ic.net_rs > 0).sum()), worst_rs=round(ic.net_rs.min()), max_dd_closed_rs=round(dd(ic.net_rs)),
                  max_dd_daily_marked_rs=-8044, note="daily-marked DD from IC_vs_DC_in_IC_months_2021_2026.xlsx"),
             dict(filter="BENCHMARK whole rulebook (IC + rule C DC + call calendar)", trades=int((A26.net_rs != 0).sum()),
                  net_rs=round(A26.net_rs.sum()), worst_rs=round(A26.net_rs.min()), max_dd_closed_rs=round(dd(A26.net_rs)))]

    # ---- 1. the user's filter ----
    user = [("no filter (DC every month)", pd.Series(True, index=D.index)),
            ("USER: VIX rising over 5 days (vix_chg5d > 0)", D.vix_chg5d_pct > 0),
            ("USER: VIX rising over 10 days (vix_chg10d > 0)", D.vix_chg10d_pct > 0),
            ("neighbour: VIX up on the day before entry (1 day)", D.vix_chg1d_pct > 0),
            ("neighbour: VIX rising over 3 days", D.vix_chg3d_pct > 0),
            ("neighbour: VIX rising over 20 days", D.vix_chg20d_pct > 0),
            ("neighbour: VIX above its 20-day average", D.vix_vs_ma20_pct > 0),
            ("opposite: VIX falling over 5 days", D.vix_chg5d_pct <= 0),
            ("opposite: VIX falling over 10 days", D.vix_chg10d_pct <= 0),
            ("rule C line: VIX >= 15", D.vix >= 15),
            ("VIX >= 15 and rising over 5 days", (D.vix >= 15) & (D.vix_chg5d_pct > 0)),
            ("VIX >= 15 and rising over 10 days", (D.vix >= 15) & (D.vix_chg10d_pct > 0)),
            ("VIX < 15 and rising over 10 days", (D.vix < 15) & (D.vix_chg10d_pct > 0))]
    U = pd.DataFrame([by_period(D, m, lab) for lab, m in user])
    # luck test of the user's filters: random subsets of the same size (2021-26)
    for lab, m in user[1:3]:
        k = int((m & (D.period == "2021-26")).sum())
        sims = np.array([[P.net.values[ix].sum(), dd(pd.Series(P.net.values[np.sort(ix)]))] for ix in
                         (RNG.choice(len(P), k, replace=False) for _ in range(5000))])
        act = P[m[P.index]]
        U.loc[U["filter"] == lab, "luck_p_net"] = round(float((sims[:, 0] >= act.net.sum()).mean()), 3)
        U.loc[U["filter"] == lab, "luck_p_dd"] = round(float((sims[:, 1] >= dd(act.net)).mean()), 3)

    # ---- 2. scan ----
    F = scan_filters(D, feats)
    Sc = pd.DataFrame([dict(by_period(D, m, lab), score_2126=round(score(D[m & (D.period == "2021-26")].net), 2)) for lab, m in F])
    nof = by_period(D, pd.Series(True, index=D.index), "no filter")
    Sc["beats_no_filter_on_net_and_dd"] = (Sc.net_rs > nof["net_rs"]) & (Sc.max_dd_closed_rs > nof["max_dd_closed_rs"])
    Sc["beats_IC_rule_on_net_and_dd"] = (Sc.net_rs > bench[0]["net_rs"]) & (Sc.max_dd_closed_rs > bench[0]["max_dd_closed_rs"])
    Sc["positive_all_3_periods"] = (Sc["2021-23_net_rs"] > 0) & (Sc["2024-26_net_rs"] > 0) & (Sc["2019-20_net_rs"] > 0)
    Sc = Sc.sort_values("score_2126", ascending=False)

    # permutation test of the scan: best score when the 2021-26 P&L is shuffled across months
    masks = [m[P.index].values for _, m in F]
    best = max(score(pd.Series(P.net.values[mk])) for mk in masks)
    perm = []
    for _ in range(1000):
        sh = RNG.permutation(P.net.values)
        perm.append(max(score(pd.Series(sh[mk])) for mk in masks))
    perm = np.array(perm)

    # walk-forward: pick the best-scoring filter on one half (>= 8 trades there), apply to the other half and to 2019-20
    WF = []
    for fit, test in (("2021-23", "2024-26"), ("2024-26", "2021-23")):
        fm = (D.year <= 2023) if fit == "2021-23" else (D.year >= 2024)
        tm = (D.year >= 2024) if fit == "2021-23" else (D.year <= 2023)
        fm, tm = fm & (D.period == "2021-26"), tm & (D.period == "2021-26")
        cand = [(score(D[m & fm].net), lab, m) for lab, m in F if (m & fm).sum() >= 8]
        sc, lab, m = max(cand, key=lambda z: z[0])
        WF.append(dict(fit_on=fit, best_filter=lab, fit_n=int((m & fm).sum()), fit_net_rs=round(D[m & fm].net.sum()),
                       fit_dd_rs=round(dd(D[m & fm].net)), test_on=test, test_n=int((m & tm).sum()), test_net_rs=round(D[m & tm].net.sum()),
                       test_dd_rs=round(dd(D[m & tm].net)), test_no_filter_net_rs=round(D[tm].net.sum()), test_no_filter_dd_rs=round(dd(D[tm].net)),
                       on_2019_20_n=int((m & (D.period == "2019-20")).sum()), on_2019_20_net_rs=round(D[m & (D.period == "2019-20")].net.sum())))
    WF = pd.DataFrame(WF)

    # ---- 4. inside the rulebook: DC instead of the IC in condor months when the filter passes ----
    dcnet = P.set_index("id").net
    def rulebook_with(m, lab):
        pas = set(D[m & (D.period == "2021-26")].id)
        nets, sw, gain = [], 0, 0.0
        for _, r in A26.sort_values("id").iterrows():
            v = r.net_rs
            if "iron condor" in r.decision and r.id in pas and r.id in dcnet.index:
                sw += 1; gain += dcnet[r.id] - v; v = dcnet[r.id]
            nets.append(v)
        nets = pd.Series(nets, dtype=float)
        return dict(variant=f"DC replaces the IC when: {lab}", condor_months_swapped=sw, swap_gain_rs=round(gain),
                    rulebook_net_rs=round(nets.sum()), rulebook_dd_rs=round(dd(nets)), rulebook_worst_rs=round(nets.min()))
    RB = pd.DataFrame([dict(variant="rulebook as adopted", condor_months_swapped=0, swap_gain_rs=0, rulebook_net_rs=round(A26.net_rs.sum()),
                            rulebook_dd_rs=round(dd(A26.net_rs)), rulebook_worst_rs=round(A26.net_rs.min()))]
                      + [rulebook_with(m, lab) for lab, m in user[1:]]
                      + [rulebook_with(m, lab) for lab, m in F if lab in set(Sc.head(5)["filter"])])

    # ---- sensitivity of the user's filter: lookback (threshold 0) and threshold (10-day lookback) ----
    def vchg(e, k):
        v = VIX[VIX.index < pd.Timestamp(e)]
        return (v.iloc[-1] / v.iloc[-1 - k] - 1) * 100
    ent = pd.to_datetime(D.entry, format="%d-%b-%y")
    SENS = []
    for k in (3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 20):
        c = ent.apply(lambda e: vchg(e, k))
        SENS.append(dict(by_period(D, c > 0, f"VIX rising over {k} trading days"), lookback=k, threshold=0))
    for t in (-10, -8, -6, -4, -2, -1, 0, 2, 4, 6, 8, 10, 15):
        SENS.append(dict(by_period(D, D.vix_chg10d_pct >= t, f"VIX 10-day change >= {t}%"), lookback=10, threshold=t))
    SENS = pd.DataFrame(SENS)

    # ---- rulebook variants: the DC condition in condor-skipped months (5-day-filter skips stay 'no trade', group A call calendar when
    #      the DC condition fails), and the same with the DC also replacing the condor ----
    c15 = ent.apply(lambda e: vchg(e, 15))
    cond = {"rising10": dict(zip(D.id, D.vix_chg10d_pct > 0)), "rising15": dict(zip(D.id, c15 > 0)), "vix15": dict(zip(D.id, D.vix >= 15))}
    dcn = dict(zip(D.id, D.net))
    def variant(lab, skip_test, ic_test=None, skip5_test=None):
        """skip_test: DC condition in condor-skipped months (else the group A call calendar where the rulebook has one, else no trade);
        ic_test: DC replaces the condor when true; skip5_test: DC in 5-day-filter skip months when true (adopted: never)."""
        nets = []
        for _, r in A26.sort_values("id").iterrows():
            i, v = r.id, r.net_rs
            has = i in dcn
            if "iron condor" in r.decision:
                v = dcn[i] if (ic_test and has and ic_test(i)) else v
            elif "5-day filter" in str(r.why):
                v = dcn[i] if (skip5_test and has and skip5_test(i)) else 0.0
            elif r.decision in ("double calendar", "call calendar", "no trade", "put spread (DC fallback)"):
                if has and skip_test(i):
                    v = dcn[i]
                elif r.decision == "call calendar":
                    v = r.net_rs
                else:
                    v = 0.0
            nets.append(v)
        n = pd.Series(nets, dtype=float)
        yrs = (A26.sort_values("id").id // 100 + 2000).values
        return dict(variant=lab, trades=int((n != 0).sum()), net_rs=round(n.sum()), max_dd_closed_rs=round(dd(n)), worst_rs=round(n.min()),
                    **{f"{y}_net_rs": round(n[yrs == y].sum()) for y in range(2021, 2027)})
    R10, R15, V15 = (lambda i: cond["rising10"].get(i, False)), (lambda i: cond["rising15"].get(i, False)), (lambda i: cond["vix15"].get(i, False))
    RV = pd.DataFrame([variant("adopted rulebook: DC if VIX >= 15 (check = Rs 1,53,663)", V15),
                       variant("DC if VIX rising 10 days (instead of VIX >= 15)", R10),
                       variant("DC if VIX >= 15 OR rising 10 days", lambda i: V15(i) or R10(i)),
                       variant("DC if VIX >= 15 AND rising 10 days", lambda i: V15(i) and R10(i)),
                       variant("DC if VIX rising 15 days (instead of VIX >= 15)", R15),
                       variant("DC if VIX >= 15 OR rising 15 days", lambda i: V15(i) or R15(i)),
                       variant("adopted + DC replaces the condor when VIX rising 10 days", V15, ic_test=R10),
                       variant("adopted + DC replaces the condor when VIX rising 15 days", V15, ic_test=R15),
                       variant("DC if VIX >= 15 OR rising 10 days, also in 5-day-skip months", lambda i: V15(i) or R10(i), skip5_test=R10),
                       variant("DC whenever VIX rising 10 days (any month), IC / CC as adopted otherwise", lambda i: V15(i) or R10(i), ic_test=R10, skip5_test=R10),
                       variant("DC whenever VIX rising 15 days (any month), IC / CC as adopted otherwise", lambda i: V15(i) or R15(i), ic_test=R15, skip5_test=R15)])

    # feature correlations with DC P&L in both periods
    Cr = pd.DataFrame({"corr_2021_26": P[feats].corrwith(P.net), "corr_2019_20": D[D.period == "2019-20"][feats].corrwith(D[D.period == "2019-20"].net),
                       "corr_2021_23": P[P.year <= 2023][feats].corrwith(P[P.year <= 2023].net),
                       "corr_2024_26": P[P.year >= 2024][feats].corrwith(P[P.year >= 2024].net)}).round(2)

    readme = pd.DataFrame({"Double calendar entry-filter study, 2021-26 with 2019-20 out of sample (11-Dec-2026)": [
        "DC = rule C's double calendar in every monthly cycle: Monday 11:16 43 DTE, sell front ~30-delta CE + PE, buy the same strikes in the next monthly expiry, TP +50% / SL -100% of the debit, 15:16 check incl. the entry day, 18-DTE time exit, 1 lot, VIX-centred strikes.",
        f"2021-26: {len(P)} priced cycles (Feb-2021 .. Sep-2026; Jan-2023 and Feb-2023 expiries have no DC price). 2019-20: {int((D.period == '2019-20').sum())} priced cycles (out of sample).",
        "Features use the NSE closes BEFORE the entry day (VIX, NIFTY) and the 11:16 entry prices (IVs) - all known when the trade is placed.",
        "Max drawdown: closed trades in month order (rulebook convention); daily-marked = open trade marked at every 15:16 check.",
        "USER = the user's filter as stated (VIX rising), decided before seeing results. luck_p = share of 5,000 random sets of the same size that did at least as well (low = unlikely to be luck).",
        f"Scan: {len(F)} filters (quantile thresholds, both directions, >= {MIN_N} trades in 2021-26). score = net / max closed drawdown (drawdowns under Rs 1,000 count as 1,000).",
        f"Permutation test: best scan score {best:.2f}; with the 2021-26 P&L shuffled across months the best scan score was >= that in {(perm >= best).mean():.0%} of 1,000 shuffles (median {np.median(perm):.2f}, 95th pct {np.percentile(perm, 95):.2f}).",
        "volaware = every leg re-priced at its nearest real trade when the booked price was > 15 min old; slip = 0.5 pt per leg per fill (8 fills).",
        "Benchmark: the iron condor rule's 37 trades in the same period, Rs 90,668 / closed DD -Rs 5,523 / daily-marked -Rs 8,044."]})
    with pd.ExcelWriter(OUT) as w:
        readme.to_excel(w, sheet_name="Read me", index=False)
        pd.concat([pd.DataFrame(bench), U]).to_excel(w, sheet_name="User filter VIX rising", index=False)
        Sc.to_excel(w, sheet_name="Scan (all filters)", index=False)
        WF.to_excel(w, sheet_name="Walk-forward", index=False)
        RB.to_excel(w, sheet_name="Inside the rulebook", index=False)
        SENS.to_excel(w, sheet_name="Sensitivity VIX rising", index=False)
        RV.to_excel(w, sheet_name="Rulebook variants", index=False)
        Cr.to_excel(w, sheet_name="Feature correlations")
        D.drop(columns=["path"]).round(2).to_excel(w, sheet_name="DC trades + features", index=False)
    pd.set_option("display.width", 280); pd.set_option("display.max_columns", 40)
    print(pd.concat([pd.DataFrame(bench), U]).to_string(index=False))
    print(Sc.head(25).to_string(index=False))
    print("scan size", len(F), "best", round(best, 2), "perm p", (perm >= best).mean(), "median", np.median(perm).round(2), "p95", np.percentile(perm, 95).round(2))
    print("filters beating no-filter on net & DD:", int(Sc.beats_no_filter_on_net_and_dd.sum()), "| beating IC rule on net & DD:", int(Sc.beats_IC_rule_on_net_and_dd.sum()),
          "| positive in all 3 periods:", int(Sc.positive_all_3_periods.sum()))
    print(WF.to_string(index=False)); print(RB.to_string(index=False)); print(Cr.sort_values("corr_2021_26").to_string())
    print(SENS[["filter", "trades", "net_rs", "max_dd_closed_rs", "max_dd_daily_marked_rs", "2021-23_net_rs", "2024-26_net_rs", "2019-20_n", "2019-20_net_rs", "2019-20_dd_rs"]].to_string(index=False))
    print(RV.to_string(index=False))
    print("corr VIX 10-day change vs term spread (2021-26):", round(P.vix_chg10d_pct.corr(P.term_back_minus_front), 2))
    print(f"saved {OUT}")


if __name__ == "__main__":
    main()
