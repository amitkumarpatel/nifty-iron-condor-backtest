#!/usr/bin/env python3
"""Weekly iron condor in RICH-CREDIT weeks vs weekly double calendar in RISING-VIX or VIX > 15 weeks (user, 12-Dec-2026).

Like for like: both enter Monday 11:16 and leave Friday 15:16 (the DC only exists in this timing), sell the same ~30-delta call and put of the same
weekly expiry, 1 lot, one 15:16 check a day. The condor buys hedges 150 or 100 pts out; the calendar buys the same strikes two weeks later.
Both on real-trade prices (volume > 0), after charges; 'after slip' = also 0.5 pt per leg per fill (8 fills each).

Filters, fixed before looking at the results (known at 11:16 on the entry day):
  IC  rich credit   = credit >= 45% of the hedge width - the monthly rulebook's 'rich' line
  DC  VIX weeks     = VIX close before entry > its close 10 trading days earlier (the line used in the earlier weekly and monthly DC tests) OR VIX > 15
Exits: A = TP 50% / SL 100% of credit (IC) or debit (DC), both strategies' base rule | B = TP 25 / SL 50 | C = hold to Friday |
       D = target Rs500 + charges + slippage, stop Rs1,000 (user's weekly rule)
Checks: 2021-23 vs 2024-26, by year, luck (random weeks of the same number, and the filter shifted in time), other lines, the same weeks for both,
and using both together as the monthly rulebook does. 'Other lines' also has the richest 50 / 40 / 30 / 20% of weeks (line from 2021-23), because 45% of
width is not selective for weekly options (it passes 69% of the Mon->Fri 150-pt weeks and almost every 100-pt week). Margin = estimate (2% ELM per sold leg + SPAN; see the two configs).

Run:  python strategies/weekly_dc/analysis/ic_rich_vs_dc_vix.py   -> output/weekly_dc/WEEKLY_IC_rich_vs_DC_vix.xlsx
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_dc import config as C  # noqa: E402
from strategies.weekly_dc.analysis import rule_search as DC  # noqa: E402
from strategies.weekly_dc.engine import capital_rs  # noqa: E402
from strategies.weekly_ic.analysis import rule_search as IC  # noqa: E402
from shared.pricing import order_costs  # noqa: E402

RICH, VIX_LEVEL, VIX_N = 45.0, 15.0, 10
EXITS = {"A TP50/SL100": (50, 100), "B TP25/SL50": (25, 50), "C hold to Friday": (None, None), "D Rs500 net/Rs1000": None}
MAIN = "A TP50/SL100"
RS_TARGET, RS_STOP = 500, 1000
SETS = [("mon_fri", 150), ("mon_fri", 100), ("exp_exp", 150), ("exp_exp", 100), ("13_6", 150), ("13_6", 100)]
FIT_END = pd.Timestamp("2023-12-31")
YEARS = [2021, 2022, 2023, 2024, 2025, 2026]
N_RAND = 20_000
NIFTY = pd.read_csv(C.INDEX_DAILY["NIFTY"], parse_dates=["date"]).set_index("date").close


# ---------- trades ----------
def ic_trades(data, ex):
    rows = []
    for tr in data:
        pa = IC.path(tr, ("CE", "PE"))
        if pa is None:
            continue
        credit, pnl, cost, nf, wing = pa
        t, q = tr["t"], tr["qty"]
        slip = C.SLIP_PTS * nf * q
        tp, sl = EXITS[ex] or ((RS_TARGET + cost + slip) / q / credit * 100, RS_STOP / q / credit * 100)
        r = IC.first_exit(pnl, credit, len(pnl), tp, sl)
        if r is None:
            continue
        net = r[1] * q - cost
        cap = wing * q + IC.ELM_PCT / 100 * t.prev_close * q * 2 * (2 if t.exit_date == t.expiry else 1)
        rows.append(dict(trade_id=int(t.trade_id), entry=t.entry_date, exit=tr["days"][r[0]], reason=r[2], premium_pts=round(credit, 2), premium_rs=credit * q,
                         max_loss_rs=round((wing - credit) * q), cost=cost, net=net, after=net - slip, after_1=net - 2 * slip, capital=cap,
                         move=(NIFTY.asof(pd.Timestamp(tr["days"][r[0]])) / t.prev_close - 1) * 100))
    return pd.DataFrame(rows).set_index("trade_id")


def dc_trades(data, ex):
    rows = []
    for cy in data:
        if cy["CE"] is None or cy["PE"] is None:
            continue
        c, q = cy["c"], cy["qty"]
        f, b = [cy[o]["f0"] for o in ("CE", "PE")], [cy[o]["b0"] for o in ("CE", "PE")]
        debit, slip = sum(b) - sum(f), C.SLIP_PTS * 8 * q
        fills = [("SELL", x) for x in f] + [("BUY", x) for x in b]
        est = order_costs(fills, q, True) + order_costs(fills, q, False)
        tp, sl = EXITS[ex] or ((RS_TARGET + est + slip) / q / debit * 100, RS_STOP / q / debit * 100)
        r = DC.sim(cy, "both", tp, sl, 5)
        if r is None:
            continue
        rows.append(dict(trade_id=int(c.trade_id), entry=c.entry_date, exit=r["exit"], reason=r["reason"], premium_pts=round(debit, 2), premium_rs=debit * q, max_loss_rs=round(debit * q),
                         cost=r["cost"], net=r["net"], after=r["net"] - slip, after_1=r["net"] - 2 * slip, capital=capital_rs(c, debit),
                         move=(NIFTY.asof(pd.Timestamp(r["exit"])) / c.prev_close - 1) * 100))
    return pd.DataFrame(rows).set_index("trade_id")


# ---------- statistics ----------
def dd(x):
    eq = np.cumsum(x)
    return float((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()) if len(x) else 0.0


def stats(d, span):
    if not len(d):
        return dict(n=0)
    d = d.sort_values(["exit", "entry"])
    x, e = d.after.values, pd.to_datetime(d.entry)
    yr = d.groupby(e.dt.year.values).after.sum().reindex(YEARS, fill_value=0)
    pos, neg = x[x > 0].sum(), -x[x <= 0].sum()
    return dict(n=len(d), per_yr=round(len(d) / span, 1), gross=round((d.net + d.cost).sum()), gross_per_trade=round((d.net + d.cost).mean()),
                costs_per_trade=round((d.net + d.cost - d.after).mean()), premium_rs=round(d.premium_rs.mean()), net=round(d.net.sum()), after_slip=round(x.sum()), after_1pt=round(d.after_1.sum()), per_trade=round(x.mean()),
                y2021_23=round(x[(e <= FIT_END).values].sum()), y2024_26=round(x[(e > FIT_END).values].sum()), max_dd=round(dd(x)), worst=round(x.min()),
                win_pct=round((x > 0).mean() * 100, 1), PF=round(pos / neg, 2) if neg else None, losing_years=int((yr < 0).sum()), avg_margin=round(d.capital.mean()),
                ret_pct_yr=round(x.sum() / d.capital.mean() / span * 100, 1), **{str(y): round(v) for y, v in yr.items()})


def luck(d, m, rng):
    """(p random weeks, p shifted filter): share of random subsets / time-shifted filters of the same size with at least this after-slip result."""
    d, m = d.after.values, np.asarray(m, bool)
    k, act = int(m.sum()), d[m].sum()
    if k in (0, len(d)):
        return None, None
    idx = np.argsort(rng.random((N_RAND, len(d))), axis=1)[:, :k]
    sh = np.array([d[np.roll(m, s)].mean() for s in range(13, len(d) - 12)])
    return round(float((d[idx].sum(axis=1) >= act).mean()), 3), round(float((sh >= act / k).mean()), 3)


def main():
    rng = np.random.default_rng(12)
    N, V = IC.daily()
    ic_data = {s: IC.build(*s, "real") for s in SETS}
    ic_f = {s: IC.features(s[0], ic_data[s], N, V).set_index("trade_id") for s in SETS}
    dc_data = DC.build()
    dc_f = DC.features(dc_data).set_index("trade_id")
    dc_f.index = dc_f.index.astype(int)
    icT = {(s, ex): ic_trades(ic_data[s], ex) for s in SETS for ex in EXITS}
    dcT = {ex: dc_trades(dc_data, ex) for ex in EXITS}
    M1 = ("mon_fri", 150)
    ent = pd.to_datetime(icT[M1, MAIN].entry)
    span = (ent.max() - ent.min()).days / 365.25 + 4 / 365.25

    rich = lambda s, d, line=RICH: (ic_f[s].cw_ic.reindex(d.index) >= line).values  # noqa: E731
    up = lambda d, n=VIX_N: (dc_f[f"vix_chg{n}"].reindex(d.index) > 0).values  # noqa: E731
    hi = lambda d, lv=VIX_LEVEL: (dc_f.vix_prev.reindex(d.index) > lv).values  # noqa: E731

    # ---------- 1 main comparison + every exit ----------
    rows = []
    for ex in EXITS:
        for s in SETS:
            d = icT[s, ex]
            for nm, m in (("every week", np.ones(len(d), bool)), (f"rich credit (>= {RICH:.0f}% of width)", rich(s, d))):
                p = luck(d, m, rng) if nm != "every week" else (None, None)
                rows.append(dict(exit=ex, strategy=f"IC {s[1]}-pt {s[0]}", weeks=nm, **stats(d[m], span), luck_p=p[0], luck_shift_p=p[1]))
        d = dcT[ex]
        for nm, m in (("every week", np.ones(len(d), bool)), (f"VIX rising {VIX_N}d OR VIX > {VIX_LEVEL:.0f}", up(d) | hi(d)), (f"VIX > {VIX_LEVEL:.0f}", hi(d)),
                      (f"VIX rising {VIX_N}d", up(d)), (f"VIX rising {VIX_N}d AND VIX > {VIX_LEVEL:.0f}", up(d) & hi(d)), ("VIX rising 5d OR VIX > 15", up(d, 5) | hi(d))):
            p = luck(d, m, rng) if nm != "every week" else (None, None)
            rows.append(dict(exit=ex, strategy="DC +2 weeks mon_fri", weeks=nm, **stats(d[m], span), luck_p=p[0], luck_shift_p=p[1]))
    R = pd.DataFrame(rows)

    # ---------- 2 other lines ----------
    lad = []
    keep = ("n", "gross_per_trade", "costs_per_trade", "net", "after_slip", "y2021_23", "y2024_26", "max_dd", "losing_years")

    def rung(ex, strategy, line, d, m):
        st = stats(d[m], span)
        lad.append(dict(exit=ex, strategy=strategy, line=line, **{k: st.get(k) for k in keep}, luck_p=luck(d, m, rng)[0] if st["n"] else None))

    for ex in EXITS:
        for s in SETS:
            d = icT[s, ex]
            f = ic_f[s]
            rel = {f"richest {100 - q}% of weeks": float(np.nanpercentile(f.cw_ic[pd.to_datetime(f.entry) <= FIT_END], q)) for q in (50, 60, 70, 80)}   # 2021-23 lines
            for nm, ln in [(f"credit >= {x}%", x) for x in (40, 42.5, 45, 47.5, 50, 55)] + [(f"{k} (credit >= {v:.1f}%)", v) for k, v in rel.items()]:
                rung(ex, f"IC {s[1]}-pt {s[0]}", nm, d, rich(s, d, ln))
        d = dcT[ex]
        for lv in (12, 13, 14, 15, 16, 17, 18, 20):
            for nm, m in ((f"VIX > {lv}", hi(d, lv)), (f"VIX rising {VIX_N}d OR > {lv}", up(d) | hi(d, lv))):
                rung(ex, "DC", nm, d, m)
        for n, th in ((5, 5), (5, 10), (5, 15), (10, 5), (10, 10), (10, 15)):                  # how big the rise is
            rung(ex, "DC", f"VIX up > {th}% in {n}d", d, (dc_f[f"vix_chg{n}"].reindex(d.index) > th).values)
        for n in (1, 3, 5, 10, 20):
            for nm, m in ((f"VIX rising {n}d", up(d, n)), (f"VIX rising {n}d OR > 15", up(d, n) | hi(d))):
                rung(ex, "DC", nm, d, m)
    L = pd.DataFrame(lad).drop_duplicates(["exit", "strategy", "line"])

    # ---------- 3 the same weeks: which structure in which kind of week ----------
    same = []
    for ex in EXITS:
        for w in (150, 100):
            a, b = icT[("mon_fri", w), ex], dcT[ex]
            k = a.index.intersection(b.index)
            a, b = a.loc[k], b.loc[k]
            r, v = rich(("mon_fri", w), a), up(a) | hi(a)
            for nm, m in (("all weeks priced in both", np.ones(len(k), bool)), ("rich credit AND VIX week", r & v), ("rich credit, not a VIX week", r & ~v),
                          ("VIX week, credit not rich", ~r & v), ("neither", ~r & ~v)):
                if m.sum():
                    same.append(dict(exit=ex, ic_width=w, weeks=nm, n=int(m.sum()), ic_after_slip=round(a.after[m].sum()), dc_after_slip=round(b.after[m].sum()),
                                     ic_per_trade=round(a.after[m].mean()), dc_per_trade=round(b.after[m].mean()), dc_better_weeks=int((b.after[m] > a.after[m]).sum()),
                                     pnl_corr=round(a.after[m].corr(b.after[m]), 2) if m.sum() > 2 else None, ic_worst=round(a.after[m].min()), dc_worst=round(b.after[m].min())))
    SAME = pd.DataFrame(same)

    # ---------- 4 both together ----------
    comb = []
    for ex in EXITS:
        for w in (150, 100):
            a, b = icT[("mon_fri", w), ex], dcT[ex]
            ia, ib = a.index[rich(("mon_fri", w), a)], b.index[up(b) | hi(b)]
            opts = {"DC in VIX weeks, else IC if credit rich": pd.concat([b.loc[ib], a.loc[ia.difference(ib)]]),
                    "IC if credit rich, else DC in VIX weeks": pd.concat([a.loc[ia], b.loc[ib.difference(ia)]]),
                    "both whenever their filter says so (2 positions)": pd.concat([a.loc[ia], b.loc[ib]])}
            comb += [dict(exit=ex, ic_width=w, rule=k, **stats(d, span)) for k, d in opts.items()]
    COMB = pd.DataFrame(comb)

    # ---------- 5 NIFTY move ----------
    mv = []
    for nm, d, m in (("IC 150-pt, rich credit", icT[M1, "C hold to Friday"], rich(M1, icT[M1, "C hold to Friday"])),
                     ("DC, VIX weeks", dcT["C hold to Friday"], up(dcT["C hold to Friday"]) | hi(dcT["C hold to Friday"])),
                     ("IC 150-pt, every week", icT[M1, "C hold to Friday"], np.ones(len(icT[M1, "C hold to Friday"]), bool)),
                     ("DC, every week", dcT["C hold to Friday"], np.ones(len(dcT["C hold to Friday"]), bool))):
        x = d[m]
        g = pd.cut(x.move.abs(), [-1, 1, 2, 99], labels=["< 1%", "1-2%", "> 2%"])
        for lab, y in x.groupby(g, observed=True):
            mv.append(dict(strategy=nm, nifty_move=lab, n=len(y), share_pct=round(len(y) / len(x) * 100), after_slip=round(y.after.sum()), per_trade=round(y.after.mean())))
    MV = pd.DataFrame(mv)

    cw = pd.DataFrame({f"{t} {w}": ic_f[t, w].cw_ic.describe(percentiles=[.2, .4, .5, .6, .8]).round(1) for t, w in SETS})
    out = C.OUTPUT_DIR / "WEEKLY_IC_rich_vs_DC_vix.xlsx"
    with pd.ExcelWriter(out) as xw:
        R.to_excel(xw, sheet_name="Comparison", index=False)
        SAME.to_excel(xw, sheet_name="Same weeks", index=False)
        COMB.to_excel(xw, sheet_name="Both together", index=False)
        L.to_excel(xw, sheet_name="Other lines", index=False)
        MV.to_excel(xw, sheet_name="NIFTY move (hold)", index=False)
        cw.to_excel(xw, sheet_name="Credit % of width")
        for nm, d, f in (("Trades IC 150", icT[M1, MAIN], lambda d: d.assign(credit_pct=ic_f[M1].cw_ic.reindex(d.index).round(1), rich=rich(M1, d))),
                         ("Trades DC", dcT[MAIN], lambda d: d.assign(vix_prev=dc_f.vix_prev.reindex(d.index), vix_chg10=dc_f.vix_chg10.reindex(d.index).round(1), vix_week=up(d) | hi(d)))):
            f(d).round(2).reset_index().to_excel(xw, sheet_name=nm, index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 60)
    c1 = ["strategy", "weeks", "n", "gross_per_trade", "costs_per_trade", "net", "after_slip", "after_1pt", "y2021_23", "y2024_26", "max_dd", "worst", "win_pct", "losing_years", "avg_margin", "ret_pct_yr", "luck_p", "luck_shift_p"]
    print("Credit as % of width:\n", cw.to_string())
    for ex in EXITS:
        print(f"\n=== {ex} ===\n", R[(R.exit == ex) & ~R.strategy.str.contains("exp_exp|13_6")][c1].to_string(index=False))
    print("\nBY YEAR (after slip, exit A)\n", R[R.exit == MAIN][["strategy", "weeks", "n", "premium_rs"] + [str(y) for y in YEARS]].to_string(index=False))
    print("\nOTHER LINES with a positive result after slippage\n", L[L.after_slip > 0].to_string(index=False))
    print("\nRICHEST WEEKS (exit A)\n", L[(L.exit == MAIN) & L.line.str.contains("richest")].to_string(index=False))
    print(f"\nlines x exits positive after slippage: IC {int((L[L.strategy != 'DC'].after_slip > 0).sum())} of {int((L.strategy != 'DC').sum())}, DC {int((L[L.strategy == 'DC'].after_slip > 0).sum())} of {int((L.strategy == 'DC').sum())}")
    print("\nSAME WEEKS\n", SAME[SAME.exit == MAIN].to_string(index=False))
    print("\nBOTH TOGETHER\n", COMB[["exit", "ic_width", "rule", "n", "net", "after_slip", "y2021_23", "y2024_26", "max_dd", "losing_years"]].to_string(index=False))
    print("\nNIFTY MOVE\n", MV.to_string(index=False))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
