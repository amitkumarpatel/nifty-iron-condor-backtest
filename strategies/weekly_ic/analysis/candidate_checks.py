#!/usr/bin/env python3
"""Weekly iron condor - stress tests of the strongest-looking rules from analysis/rule_search.py (user, 12-Dec-2026).

In the full search the condor rules are no better than the same search on shuffled weeks; only put spreads pass the screens more often than luck.
This script tests the strongest families one by one - including all three condor families that passed every screen (C6, C7, C8) - with the filter
line FIXED on 2021-23 (quantile of 2021-23 only), so 2024-26 is a partial out-of-sample check:
  C1 Mon->Fri 150 put spread when the sold put's IV is high (exit Thu)      C2 the same filter on the full iron condor, engine exits
  C3 13->6 150 call spread when VIX is not much above realised vol          C4 expiry->expiry 150 put spread after a strong entry morning
  C5 expiry->expiry 150 spread AGAINST the 10-day move when the condor credit is rich
  C6 expiry->expiry 150 iron condor when put-call skew is flat (exit a day early)   C7 expiry->expiry 150 iron condor when the put credit is rich
  C8 expiry->expiry 150 iron condor when VIX rose the day before entry
  B0-B2 the unfiltered iron condor (engine exits TP 50 / SL 100) for each timing
Checks: slippage 0.5 / 1 / 2 pts per leg per fill, 2021-23 vs 2024-26, by year, drawdown, worst trade, dependence on the NIFTY move,
neighbouring lines x exits, stricter price freshness at the 15:16 checks (15 min), and a within-family luck test (the same feature and structure
on circularly shifted weeks - optimistic, because the family itself was picked after seeing the data).

Run:  python strategies/weekly_ic/analysis/candidate_checks.py   -> output/weekly_ic/WIC_candidate_checks.xlsx
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.analysis import rule_search as RS  # noqa: E402

# name: (timing, width, structure, exit_early, tp, sl, feature, op, 2021-23 quantile or None)
RULES = {
    "C1 Mon->Fri PCS, put IV high, exit Thu, TP75/SL100": ("mon_fri", 150, "PCS", 1, 75, 100, "iv_pe", ">=", 0.5),
    "C2 Mon->Fri IC, put IV high, engine exits TP50/SL100": ("mon_fri", 150, "IC", 0, 50, 100, "iv_pe", ">=", 0.5),
    "C3 13->6 CCS, VIX - RV low, no TP / SL150": ("13_6", 150, "CCS", 0, None, 150, "vix_rv", "<=", 0.5),
    "C4 exp->exp PCS, strong entry morning, no TP / SL75": ("exp_exp", 150, "PCS", 0, None, 75, "move_1116", ">=", 0.7),
    "C5 exp->exp against the 10-day move, credit rich, hold": ("exp_exp", 150, "AGAINST", 0, None, None, "cw_ic", ">=", 0.4),
    "C6 exp->exp IC, flat skew, exit a day early, TP25/SL100": ("exp_exp", 150, "IC", 1, 25, 100, "skew", "<=", 0.2),
    "C7 exp->exp IC, put credit rich, no TP / SL75": ("exp_exp", 150, "IC", 0, None, 75, "cw_pe", ">=", 0.6),
    "C8 exp->exp IC, VIX rose the day before, no TP / SL50": ("exp_exp", 150, "IC", 0, None, 50, "vix_chg1", ">=", 0.8),
    "B0 Mon->Fri IC, no filter, TP50/SL100": ("mon_fri", 150, "IC", 0, 50, 100, None, None, None),
    "B1 exp->exp IC, no filter, TP50/SL100": ("exp_exp", 150, "IC", 0, 50, 100, None, None, None),
    "B2 13->6 IC, no filter, TP50/SL100": ("13_6", 150, "IC", 0, 50, 100, None, None, None),
}
NEIGHBOUR_TP, NEIGHBOUR_SL = [25, 50, 75, None], [50, 100, 150, None]
NIFTY = pd.read_csv(C.INDEX_DAILY["NIFTY"], parse_dates=["date"]).set_index("date").close


def line_of(g, feat, q):
    return None if feat is None else float(np.nanquantile(g["F"][feat][g["fit"]].astype(float), q))


def mask_of(g, feat, op, line):
    if feat is None:
        return np.ones(len(g["F"]), bool)
    x = g["F"][feat].astype(float).values
    with np.errstate(invalid="ignore"):
        return ((x >= line) if op == ">=" else (x <= line)) & ~np.isnan(x)


def trades(g, mask, st, early, tp, sl):
    rows = []
    for i, tr in enumerate(g["data"]):
        if not mask[i]:
            continue
        sides = RS.struct_sides(st, g["F"].mv10.iat[i])
        pa = RS.path(tr, sides) if sides else None
        if pa is None:
            continue
        credit, pnl, cost, nf, wing = pa
        r = RS.first_exit(pnl, credit, max(1, len(pnl) - early), tp, sl)
        if r is None:
            continue
        t, q = tr["t"], tr["qty"]
        slip = C.SLIP_PTS * nf * q
        net = r[1] * q - cost
        cap = wing * q + RS.ELM_PCT / 100 * t.prev_close * q * len(sides) * (2 if early == 0 and t.exit_date == t.expiry else 1)
        ex = tr["days"][r[0]]
        rows.append(dict(trade_id=t.trade_id, entry=t.entry_date, exit=ex, reason=r[2], credit_pts=round(credit, 2), net=round(net),
                         after_05=round(net - slip), after_1=round(net - 2 * slip), after_2=round(net - 4 * slip), capital_rs=round(cap),
                         nifty_move_pct=round((NIFTY.asof(pd.Timestamp(ex)) / t.prev_close - 1) * 100, 2)))
    return pd.DataFrame(rows)


def summary(d, span):
    e = pd.to_datetime(d.entry)
    eq = d.after_05.cumsum()
    yr = d.groupby(e.dt.year).after_05.sum().reindex(RS.YEARS, fill_value=0)
    return dict(n=len(d), net=int(d.net.sum()), after_05=int(d.after_05.sum()), after_1=int(d.after_1.sum()), after_2=int(d.after_2.sum()),
                y2021_23=int(d.after_05[(e <= RS.FIT_END).values].sum()), y2024_26=int(d.after_05[(e > RS.FIT_END).values].sum()),
                max_dd=int((eq - eq.cummax().clip(lower=0)).min()), worst=int(d.after_05.min()), win_pct=round((d.after_05 > 0).mean() * 100, 1),
                stops=int((d.reason == "STOP").sum()), losing_years=int((yr < 0).sum()), trades_per_year=round(len(d) / span, 1),
                avg_capital=int(d.capital_rs.mean()), ret_pct_yr=round(d.after_05.sum() / d.capital_rs.mean() / span * 100, 1),
                corr_nifty_move=round(d.after_05.corr(d.nifty_move_pct), 2), up_weeks=int(d.after_05[d.nifty_move_pct > 0].sum()),
                down_weeks=int(d.after_05[d.nifty_move_pct <= 0].sum()), **{str(k): int(v) for k, v in yr.items()})


def neighbours(g, st, feat, op):
    """Share of neighbouring cells (2021-23 quantile lines 20..80% x TP x SL x exit timing) positive after slippage / in both halves."""
    combos = [(st, e, tp, sl) for e in RS.EARLY for tp in NEIGHBOUR_TP for sl in NEIGHBOUR_SL]
    js = [RS.COMBOS.index(c) for c in combos if c in RS.COMBOS]
    pos = both = cells = 0
    for q in RS.QS:
        m = mask_of(g, feat, op, line_of(g, feat, q)).astype(np.float32)
        a = m @ g["A05"][:, js]
        f = (m * g["fit"]) @ g["A05"][:, js]
        n = m @ g["AV"][:, js]
        ok = n >= 20
        cells += int(ok.sum())
        pos += int((ok & (a > 0)).sum())
        both += int((ok & (f > 0) & (a - f > 0)).sum())
    return dict(cells=cells, positive_pct=round(pos / max(cells, 1) * 100), both_halves_pct=round(both / max(cells, 1) * 100))


def family_luck(g, st, feat, rng_shifts):
    """Best after-slip over the family (this feature, both directions, 2021-26 quantile + round lines, this structure, every exit) vs the same
    family with the feature circularly shifted in time."""
    fam, M, _ = RS.family(g["F"], np.ones(len(g["F"]), bool))
    rows = [i for i, f in enumerate(fam) if f[0] == feat]
    js = [j for j, c in enumerate(RS.COMBOS) if c[0] == st]
    A, AV = g["A05"][:, js], g["AV"][:, js]
    Mf = M[rows]

    def best(m):
        return float(np.where((m @ AV) >= RS.MIN_N, m @ A, -np.inf).max())

    act = best(Mf)
    null = np.array([best(np.roll(Mf, k, axis=1)) for k in rng_shifts])
    return dict(family_best=int(act), null_median=int(np.median(null)), null_95=int(np.quantile(null, .95)), p=round(float((null >= act).mean()), 3))


def main():
    N, V = RS.daily()
    need = sorted({(t, w) for t, w, *_ in RULES.values()})
    groups = {k: RS.make_group(*k, N, V) for k in need}
    keep = C.CHECK_FRESH_MIN
    C.CHECK_FRESH_MIN = 15
    strict = {k: RS.make_group(*k, N, V) for k in need}
    C.CHECK_FRESH_MIN = keep
    rows, nb, trd = [], [], {}
    for name, (timing, width, st, early, tp, sl, feat, op, q) in RULES.items():
        g, g15 = groups[timing, width], strict[timing, width]
        line = line_of(g, feat, q)
        m = mask_of(g, feat, op, line)
        d = trades(g, m, st, early, tp, sl)
        d15 = trades(g15, mask_of(g15, feat, op, line), st, early, tp, sl)
        s = summary(d, g["span"])
        rows.append(dict(rule=name, filter="none" if feat is None else f"{feat} {op} {line:.2f} (2021-23 {int(q * 100)}% line)", **s,
                         after_05_15min=int(d15.after_05.sum()) if len(d15) else None))
        if feat is not None:
            nb.append(dict(rule=name, **neighbours(g, st, feat, op),
                           **family_luck(g, st, feat, range(26, len(g["data"]) - 25))))
        trd[name] = d
        print(name, "done", flush=True)
    S, NB = pd.DataFrame(rows), pd.DataFrame(nb)
    out = C.OUTPUT_DIR / "WIC_candidate_checks.xlsx"
    with pd.ExcelWriter(out) as xw:
        S.to_excel(xw, sheet_name="Rules", index=False)
        NB.to_excel(xw, sheet_name="Neighbours + luck", index=False)
        for k, d in trd.items():
            d.to_excel(xw, sheet_name=k.split(" ")[0] + " trades", index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 50)
    pd.set_option("display.max_colwidth", 60)
    print(S.to_string(index=False))
    print(NB.to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
