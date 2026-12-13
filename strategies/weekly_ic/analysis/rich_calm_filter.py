#!/usr/bin/env python3
"""Weekly iron condor: trade only RICH-CREDIT, NON-TRENDING weeks (user, 12-Dec-2026) - the monthly rulebook's two entry filters (credit ÷
hedge width and the NIFTY 10-day move) applied to the weekly condor: all three timings, both hedge widths, data already downloaded.

Filters (known at the 11:16 entry):
  rich credit  = credit ÷ hedge width (C/W) >= a line: the 50 / 60 / 70 / 80% quantile of that set's weeks (or no credit filter)
  non-trending = |NIFTY 10-day move| <= 1 / 1.5 / 2 / 2.5 / 3% (NSE official closes: close before entry vs 10 trading days earlier - the
                 monthly rule's measure) or |5-day move| <= 0.75 / 1 / 1.5 / 2% (one week), or no move filter
Exits (fixed in advance, not tuned here):
  A = TP 50% / SL 100% of credit at 15:16 (the monthly rule = the weekly base runs)
  B = TP 25% / SL 50% at 15:16 (the realistic weekly setting from tp_sl_study.py)
  C = no target / stop - time exit only (the pure filter effect)
  D = target ₹500 + that trade's charges + 0.5-pt slippage, stop ₹1,000 MTM, at 15:16 (the user's ₹1L rule, 11-Dec-2026)
PRE-DECLARED RULE (written down before any result was seen): P = |10-day move| <= 2% AND C/W >= the 2021-23 median C/W of that set (the
  monthly rule's ±2% and 'the richer half' - 45% of 400 pts was about the median of the calm months). Its 2024-26 result is out of sample.
Every result is after charges AND 0.5-pt slippage per leg per fill (8 fills) unless a column says 'before slippage'. Checks: 2021-23 vs
2024-26; walk-forward both ways (cell and its lines chosen on one period, scored on the other); luck = random subsets of the same size; data
mining = the best cell vs the best cell over shuffled P&L; neighbouring cells; stale entry prints (a leg that had not traded for > 15 minutes
can inflate the credit - Breeze repeats old prices in zero-volume candles). Capital ₹1L per lot (margin estimate ₹73-77k at lot 65).
Charges = the base run's charges per trade (exit prices differ a little by exit rule). The three impossible-credit entries are left out.

Run:  python strategies/weekly_ic/analysis/rich_calm_filter.py [--paths-cache DIR]   -> output/weekly_ic/WIC_rich_calm_filter.xlsx
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.analysis import capital_tp_sl as K  # noqa: E402
from strategies.weekly_ic.common import last_trade_minutes, leg  # noqa: E402

SETS = [("mon_fri", 150), ("mon_fri", 100), ("exp_exp", 150), ("exp_exp", 100), ("13_6", 150), ("13_6", 100)]
EXITS = {
    "A TP50/SL100": lambda B: (0.50 * B.credit.values, 1.00 * B.credit.values),
    "B TP25/SL50": lambda B: (0.25 * B.credit.values, 0.50 * B.credit.values),
    "C hold": lambda B: (np.full(len(B), float(K.BIG)), np.full(len(B), float(K.BIG))),
    "D Rs500net/SL1000": lambda B: ((K.NET_TARGET + B.cost.values + B.slip_rs.values) / B.qty.values, 1000.0 / B.qty.values),
}
CW_QS = [None, 0.5, 0.6, 0.7, 0.8]
TRENDS = [("none", None)] + [("mv10", x) for x in (1.0, 1.5, 2.0, 2.5, 3.0)] + [("mv5", x) for x in (0.75, 1.0, 1.5, 2.0)]
P_LIMIT, P_Q = 2.0, 0.5                   # pre-declared rule: |10-day move| <= 2% and C/W >= the 2021-23 median
CAPITAL = 100_000
FIT_END = K.FIT_END                       # 2023-12-31 (entry date)
MIN_N, MIN_N_FIT = 30, 15                 # a cell needs >= 30 trades (>= 15 in a walk-forward fit period) to be a candidate
N_RAND, N_SHUFFLE = 5000, 2000
STALE_MIN = 15
BUCKETS = ([-np.inf, -2, -1, 0, 1, 2, np.inf], ["< -2%", "-2...-1%", "-1...0%", "0...1%", "1...2%", "> 2%"])
_AGE = {}


def stale_legs(B):
    """Per trade: number of entry legs with no real trade (volume > 0) in the STALE_MIN minutes up to 11:16, and which."""
    n_out, txt_out = [], []
    for t in B.itertuples():
        d, x = t.entry.date(), t.expiry.date()
        n, txt = 0, []
        for nm, k, o in (("sold CE", t.sell_ce, "CE"), ("bought CE", t.buy_ce, "CE"), ("sold PE", t.sell_pe, "PE"), ("bought PE", t.buy_pe, "PE")):
            key = leg(x, int(k), o).key
            if (key, d) not in _AGE:
                _AGE[(key, d)] = last_trade_minutes(key, d, C.ENTRY_TIME)
            a = _AGE[(key, d)]
            if a is None or a > STALE_MIN:
                n += 1
                txt.append(f"{nm} {'no trade yet' if a is None else f'{a} min'}")
        n_out.append(n)
        txt_out.append(", ".join(txt))
    return np.array(n_out), txt_out


def span_years(X):
    return max((X.exit.max() - X.entry.min()).days / 365.25, 0.25) if len(X) else 1.0


def cell_stats(d, years):
    """d: rows of X (entry, exit, net = before slippage, after = after slippage, stale)."""
    if not len(d):
        return dict(n=0)
    d = d.sort_values(["exit", "entry"])
    x = d.after.values
    e = d.entry
    pos, neg = x[x > 0].sum(), -x[x <= 0].sum()
    yr = d.groupby(d.exit.dt.year).after.sum()
    return dict(n=len(d), per_yr=round(len(d) / years, 1), net_before_slip=int(d.net.sum()), net=int(x.sum()),
                ret_pct_yr=round(x.sum() / CAPITAL / years * 100, 2), max_dd=int(K.dd(x)), worst=int(x.min()),
                PF=round(pos / neg, 2) if neg else None, win_pct=round((x > 0).mean() * 100, 1), per_trade=int(round(x.mean())),
                n_2021_23=int((e <= FIT_END).sum()), net_2021_23=int(x[(e <= FIT_END).values].sum()),
                n_2024_26=int((e > FIT_END).sum()), net_2024_26=int(x[(e > FIT_END).values].sum()),
                losing_years=int((yr < 0).sum()), stale_pct=round((d.stale > 0).mean() * 100, 1))


def cells(X, ref):
    """All filter cells, lines (C/W quantiles) taken from the rows in ref. -> list of (q, line, kind, limit, mask)."""
    out = []
    for q in CW_QS:
        line = None if q is None else float(np.quantile(X.cw.values[ref], q))
        cm = np.ones(len(X), bool) if q is None else X.cw.values >= line
        for kind, lim in TRENDS:
            tm = np.ones(len(X), bool) if kind == "none" else np.abs(X[kind].values) <= lim
            out.append((q, line, kind, lim, cm & tm))
    return out


def label(q, line, kind, lim):
    c = "any credit" if q is None else f"C/W >= {line:.1f}% (q{int(q * 100)})"
    t = "any move" if kind == "none" else f"|{'10' if kind == 'mv10' else '5'}-day move| <= {lim:g}%"
    return f"{c} & {t}"


def luck_p(after, m, rng, pool=None):
    """Share of random subsets (same size, drawn from pool) with at least the filter's net after slippage."""
    pool = np.ones(len(after), bool) if pool is None else pool
    idx_pool = np.flatnonzero(pool)
    k = int((m & pool).sum())
    if k == 0 or k == len(idx_pool):
        return None
    actual = after[m & pool].sum()
    r = np.argsort(rng.random((N_RAND, len(idx_pool))), axis=1)[:, :k]
    sims = after[idx_pool][r].sum(axis=1)
    return round(float((sims >= actual).mean()), 4)


def walk(X, fitm, testm):
    """Pick the best cell (net after slippage, >= MIN_N_FIT trades) with lines from the fit period; score it on the test period."""
    cand = [c for c in cells(X, fitm) if (c[4] & fitm).sum() >= MIN_N_FIT]
    q, line, kind, lim, m = max(cand, key=lambda c: X.after.values[c[4] & fitm].sum())
    fs, ts = cell_stats(X[m & fitm], span_years(X[fitm])), cell_stats(X[m & testm], span_years(X[testm]))
    return dict(rule=label(q, line, kind, lim), fit_n=fs["n"], fit_net=fs["net"], test_n=ts["n"], test_net=ts.get("net", 0),
                test_dd=ts.get("max_dd", 0), test_PF=ts.get("PF"), test_win_pct=ts.get("win_pct"),
                test_unfiltered_net=int(X.after.values[testm].sum()))


def main():
    ap = argparse.ArgumentParser(description="Weekly IC: rich-credit + non-trending week filter")
    ap.add_argument("--paths-cache", default=None, help="folder for the minute-path pickles (speeds up re-runs)")
    ap.add_argument("--out", default=str(C.OUTPUT_DIR / "WIC_rich_calm_filter.xlsx"))
    a = ap.parse_args()
    K.IS.CAP = True
    N, V = K.daily()
    rng = np.random.default_rng(12)
    summ, grid, wf, byyear, buck, calmq, stale_rows, trade_sheets = [], [], [], [], [], [], [], {}
    for timing, w in SETS:
        sname = f"{timing} h{w}"
        B = K.load_base(timing, w)
        P = K.get_paths(timing, w, B, a.paths_cache)
        F = K.add_features(B, N, V)
        CK = [K.checks(P[t.trade_id], 0) for t in B.itertuples()]
        st_n, st_txt = stale_legs(B)
        e = pd.to_datetime(B.entry)
        fit = (e <= FIT_END).values
        line_p = float(np.quantile(B.cw_pct.values[fit], P_Q))
        pm_credit = B.cw_pct.values >= line_p
        pm_calm = np.abs(F.mv10.values) <= P_LIMIT
        pm = pm_credit & pm_calm
        tsheet = pd.DataFrame(dict(trade_id=B.trade_id, entry=e.dt.date, expiry=B.expiry.dt.date, mv10=F.mv10, mv5=F.mv5,
                                   cw_pct=B.cw_pct, credit=B.credit, qty=B.qty, stale_legs=st_n, stale=st_txt))[pm]
        # stale entries by C/W quintile (all weeks) - does 'rich credit' pick stale prints?
        qn = pd.qcut(B.cw_pct, 5, labels=["q1 lowest", "q2", "q3", "q4", "q5 richest"])
        for qq, g in pd.DataFrame(dict(q=qn, cw=B.cw_pct, stale=st_n, yr=e.dt.year)).groupby("q", observed=True):
            stale_rows.append(dict(set=sname, cw_quintile=qq, cw_range=f"{g.cw.min():.1f}-{g.cw.max():.1f}", n=len(g),
                                   stale_entries_pct=round((g.stale > 0).mean() * 100, 1),
                                   stale_2021_22_pct=round((g.stale[g.yr <= 2022] > 0).mean() * 100, 1) if (g.yr <= 2022).any() else None,
                                   stale_2023_26_pct=round((g.stale[g.yr >= 2023] > 0).mean() * 100, 1) if (g.yr >= 2023).any() else None))
        for ex, fn in EXITS.items():
            tp, sl = fn(B)
            df = K.run(B, CK, P, tp, sl)
            X = pd.DataFrame(dict(trade_id=B.trade_id.values, entry=pd.to_datetime(df.entry), exit=pd.to_datetime(df.exit),
                                  net=df.net.values.astype(float), after=(df.net - df.slip_rs).values.astype(float), reason=df.reason.values,
                                  cw=B.cw_pct.values, mv10=F.mv10.values, mv5=F.mv5.values, stale=st_n))
            yrs, after = span_years(X), X.after.values
            allm = np.ones(len(X), bool)
            tsheet[f"{ex} reason"] = X.reason.values[pm]
            tsheet[f"{ex} net after slip"] = X.after.values[pm].round()
            # ---- full-period grid (lines from all weeks) ----
            cl = cells(X, allm)
            gstats = []
            for q, line, kind, lim, m in cl:
                s = cell_stats(X[m], yrs)
                row = dict(set=sname, exit=ex, credit_q=q if q is not None else "none", cw_line=None if line is None else round(line, 1),
                           trend=kind, limit=lim, filter=label(q, line, kind, lim), **s)
                grid.append(row)
                gstats.append(row)
            cand = [(c, r) for c, r in zip(cl, gstats) if r["n"] >= MIN_N]
            (bq, bline, bkind, blim, bm), brow = max(cand, key=lambda z: z[1]["net"])
            # data mining: best candidate cell vs the best over shuffled P&L
            M = np.array([c[4] for c, _ in cand], float)
            best_net = (M @ after).max()
            sh = np.array([(M @ rng.permutation(after)).max() for _ in range(N_SHUFFLE)])
            dm_p = round(float((sh >= best_net).mean()), 4)
            # neighbours of the best cell (same move measure, credit line and limit one step either side)
            qi = CW_QS.index(bq)
            lims = [lim for kind, lim in TRENDS if kind == bkind]
            li = lims.index(blim)
            nb = [r for c, r in cand if c[2] == bkind and abs(CW_QS.index(c[0]) - qi) <= 1 and abs(lims.index(c[3]) - li) <= 1
                  and not (c[0] == bq and c[3] == blim)]
            rows = [("no filter", allm), (f"credit only (C/W >= {line_p:.1f}% = 2021-23 median)", pm_credit),
                    (f"calm only (|10-day move| <= {P_LIMIT:g}%)", pm_calm), ("P = both (pre-declared)", pm),
                    ("P without stale entries", pm & (st_n == 0)), (f"best cell, in sample: {label(bq, bline, bkind, blim)}", bm)]
            for name, m in rows:
                s = cell_stats(X[m], yrs)
                extra = {}
                if name.startswith("P = both"):
                    extra = dict(luck_p=luck_p(after, m, rng), luck_p_2024_26=luck_p(after, m, rng, pool=~fit))
                if name.startswith("best cell"):
                    extra = dict(luck_p=luck_p(after, m, rng), data_mining_p=dm_p, shuffle_best_median=int(np.median(sh)),
                                 shuffle_best_p95=int(np.quantile(sh, .95)), neighbours=len(nb),
                                 neighbours_positive=sum(r["net"] > 0 for r in nb),
                                 neighbours_median_net=int(np.median([r["net"] for r in nb])) if nb else None)
                summ.append(dict(set=sname, exit=ex, filter=name, **s, **extra))
            for k, (fm, tm) in {"fit 2021-23 -> test 2024-26": (fit, ~fit), "fit 2024-26 -> test 2021-23": (~fit, fit)}.items():
                wf.append(dict(set=sname, exit=ex, walk=k, **walk(X, fm, tm)))
            yr = X[pm].groupby(X.entry[pm].dt.year).after.agg(["size", "sum"])
            byyear.append(dict(set=sname, exit=ex, **{f"{y} n": int(r["size"]) for y, r in yr.iterrows()},
                               **{f"{y} net": int(r["sum"]) for y, r in yr.iterrows()}))
            # where do the rich weeks lose? by 10-day move (rich = C/W >= that set's median, all weeks)
            rich = X.cw.values >= np.quantile(X.cw.values, 0.5)
            for b, g in X[rich].groupby(pd.cut(X.mv10[rich], BUCKETS[0], labels=BUCKETS[1]), observed=False):
                buck.append(dict(set=sname, exit=ex, ten_day_move=b, n=len(g), net=int(g.after.sum()),
                                 per_trade=int(round(g.after.mean())) if len(g) else None,
                                 win_pct=round((g.after > 0).mean() * 100, 1) if len(g) else None))
            calm = np.abs(X.mv10.values) <= P_LIMIT
            for b, g in X[calm].groupby(pd.qcut(X.cw[calm], 5), observed=True):
                calmq.append(dict(set=sname, exit=ex, cw_range=f"{b.left:.1f}-{b.right:.1f}", n=len(g), net=int(g.after.sum()),
                                  per_trade=int(round(g.after.mean())), win_pct=round((g.after > 0).mean() * 100, 1),
                                  net_2021_23=int(g.after[g.entry <= FIT_END].sum()), net_2024_26=int(g.after[g.entry > FIT_END].sum())))
        trade_sheets[f"P {sname}"] = tsheet
        print(f"{sname}: {len(B)} weeks, P keeps {int(pm.sum())} (line C/W >= {line_p:.1f}%), stale entries {int((st_n > 0).sum())}")

    S = pd.DataFrame(summ)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    notes = [l.strip() for l in __doc__.strip().splitlines() if l.strip()] + [
        f"Cells need >= {MIN_N} trades (>= {MIN_N_FIT} in a walk-forward fit period). luck_p = share of {N_RAND:,} random subsets of the same "
        "size with at least the filter's net after slippage (luck_p_2024_26: drawn from the 2024-26 weeks only). data_mining_p = share of "
        f"{N_SHUFFLE:,} shuffles (P&L randomly re-assigned to weeks) whose best cell beats the actual best cell - a small value means the best "
        "cell is better than the best of the same number of random filters.",
        "max_dd = closed trades in exit order, after slippage; ret_pct_yr = net after slippage ÷ ₹1L ÷ years of the whole period.",
        "Dropped (impossible entry credit >= wing): " + ("; ".join(K.DROPPED) if K.DROPPED else "none"),
    ]
    with pd.ExcelWriter(out) as xw:
        S.to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame(wf).to_excel(xw, sheet_name="Walk-forward", index=False)
        pd.DataFrame(byyear).to_excel(xw, sheet_name="P by entry year", index=False)
        pd.DataFrame(grid).to_excel(xw, sheet_name="Grid", index=False)
        pd.DataFrame(buck).to_excel(xw, sheet_name="Rich weeks by 10d move", index=False)
        pd.DataFrame(calmq).to_excel(xw, sheet_name="Calm weeks by CW quintile", index=False)
        pd.DataFrame(stale_rows).to_excel(xw, sheet_name="Stale entries by CW", index=False)
        for k, v in trade_sheets.items():
            v.to_excel(xw, sheet_name=k[:31], index=False)
        pd.DataFrame({"note": notes}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 30)
    pd.set_option("display.max_colwidth", 70)
    cols = ["set", "exit", "filter", "n", "per_yr", "net_before_slip", "net", "max_dd", "worst", "PF", "win_pct", "net_2021_23", "net_2024_26",
            "losing_years", "stale_pct", "luck_p", "luck_p_2024_26", "data_mining_p", "neighbours_positive", "neighbours"]
    print(S[[c for c in cols if c in S]].to_string(index=False))
    print(pd.DataFrame(wf).to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
