#!/usr/bin/env python3
"""Weekly double calendar - stress tests of the rules the rule search found (user, 12-Dec-2026; follows analysis/rule_search.py).

Rules checked (both = double calendar, CE = call calendar only; exit = target / stop % of debit at 15:16, time exit after 3 / 4 / 5 trading
days = Wed / Thu / Fri):
  textbook / pre-declared : R1-R2 both, sold week's IV above the bought week's (term <= 0); R3 both after a VIX jump >= 10% in 5 days
  search families         : R4 CE, sold-leg IV >= the 2021-23 median (line fixed on the first half), exit Wed TP75/SL50;
                            R5 CE, CE term <= 0; R6-R7 both, deeply inverted term (search line / 2021-23 30% line), exit Thu
  baselines               : R8 CE no filter; R9 the original double calendar (both, TP50/SL100, Fri)
Checks: slippage 0.5 / 1 / 2 pts per leg per fill, 2021-23 vs 2024-26, by year, drawdown, worst trade, NIFTY-move dependence (move from the close
before entry to the exit day's close), neighbouring lines and exits, stricter price freshness at the 15:16 checks (15 min instead of 60),
staleness of the exit prices, margin-estimate return vs the 8.05% bond.

Run:  python strategies/weekly_dc/analysis/candidate_checks.py   -> output/weekly_dc/WDC_candidate_checks.xlsx
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_dc import config as C  # noqa: E402
from strategies.weekly_dc.analysis import rule_search as RS  # noqa: E402
from strategies.weekly_dc.common import leg  # noqa: E402
from strategies.weekly_ic.common import last_trade_minutes  # noqa: E402

FIT_END = "2023-12-31"
NIFTY = pd.read_csv(C.INDEX_DAILY["NIFTY"], parse_dates=["date"]).set_index("date").close


def trades(data, mask, st, tp, sl, h):
    rows = []
    for cy, m in zip(data, mask):
        if not m:
            continue
        r = RS.sim(cy, st, tp, sl, h)
        if r is None:
            continue
        c = cy["c"]
        sched = cy["days"][:h][-1]
        cap = c.prev_close * c.qty * (2 if st == "both" else 1) * (C.MARGIN_ELM_PCT + C.MARGIN_SPAN_PCT / 2) / 100 + r["debit_rs"]
        stale = []
        for s in (["CE", "PE"] if st == "both" else [st]):
            for exp in (c.front, c.back):
                stale.append(last_trade_minutes(leg(exp, cy[s]["strike"], s).key, r["exit"], C.CHECK_TIME))
        rows.append(dict(trade_id=c.trade_id, entry=c.entry_date, exit=r["exit"], reason=r["reason"], early_time_exit=r["reason"] == "TIME" and r["exit"] < sched,
                         qty=c.qty, debit_rs=round(r["debit_rs"]), capital_rs=round(cap), net=round(r["net"]), after_05=round(r["net"] - r["slip05"]),
                         after_1=round(r["net"] - 2 * r["slip05"]), after_2=round(r["net"] - 4 * r["slip05"]),
                         nifty_move_pct=round((NIFTY.asof(pd.Timestamp(r["exit"])) / c.prev_close - 1) * 100, 2),
                         exit_stale_max_min=max([x for x in stale if x is not None], default=None)))
    return pd.DataFrame(rows)


def summarise(d, years):
    e = pd.to_datetime(d.entry)
    eq = d.sort_values("exit").after_05.cumsum()
    yr = d.groupby(e.dt.year).after_05.sum()
    return dict(n=len(d), net=int(d.net.sum()), after_05=int(d.after_05.sum()), after_1=int(d.after_1.sum()), after_2=int(d.after_2.sum()),
                y2021_23=int(d.after_05[e <= FIT_END].sum()), y2024_26=int(d.after_05[e > FIT_END].sum()),
                max_dd=int((eq - eq.cummax().clip(lower=0)).min()), worst=int(d.after_05.min()), win_pct=round((d.after_05 > 0).mean() * 100, 1),
                losing_years=int((yr < 0).sum()), trades_per_year=round(len(d) / years, 1),
                avg_capital=int(d.capital_rs.mean()), ret_pct_yr=round(d.after_05.sum() / d.capital_rs.mean() / years * 100, 1),
                corr_nifty_move=round(d.after_05.corr(d.nifty_move_pct), 2), nifty_up_weeks=int(d.after_05[d.nifty_move_pct > 0].sum()),
                nifty_down_weeks=int(d.after_05[d.nifty_move_pct <= 0].sum()), early_time_exits=int(d.early_time_exit.sum()),
                exits_stale_15min=int((d.exit_stale_max_min > 15).sum()), pnl_stale_exits=int(d.after_05[d.exit_stale_max_min > 15].sum()),
                **{str(k): int(v) for k, v in yr.round().items()})


def main():
    data = RS.build()
    F = RS.features(data)
    years = (pd.Timestamp(F.entry.max()) - pd.Timestamp(F.entry.min())).days / 365.25 + 4 / 365.25
    fit = pd.to_datetime(F.entry) <= FIT_END
    iv_line = round(float(F.front_iv[fit].median()), 2)
    term_line = round(float(F.term[fit].quantile(0.3)), 2)
    allw = pd.Series(True, index=F.index)
    rules = {
        "R1 both TP50/SL100 Fri | term <= 0 (textbook)": (F.term <= 0, "both", 50, 100, 5),
        "R2 both TP50/SL100 Wed | term <= 0": (F.term <= 0, "both", 50, 100, 3),
        "R3 both TP50/SL100 Fri | VIX 5-day change >= +10% (earlier lead)": (F.vix_chg5 >= 10, "both", 50, 100, 5),
        f"R4 CE TP75/SL50 Wed | sold IV >= {iv_line} (2021-23 median)": (F.front_iv >= iv_line, "CE", 75, 50, 3),
        f"R4b CE TP50/SL100 Fri | sold IV >= {iv_line}": (F.front_iv >= iv_line, "CE", 50, 100, 5),
        "R5 CE TP75/SL50 Wed | CE term <= 0": (F.term_ce <= 0, "CE", 75, 50, 3),
        "R6 both TP50/SL100 Thu | term <= -0.278 (search line)": (F.term <= -0.278, "both", 50, 100, 4),
        f"R7 both TP50/SL100 Thu | term <= {term_line} (2021-23 30% line)": (F.term <= term_line, "both", 50, 100, 4),
        f"R7b both TP50/SL100 Fri | term <= {term_line}": (F.term <= term_line, "both", 50, 100, 5),
        "R8 CE TP75/SL50 Wed | no filter": (allw, "CE", 75, 50, 3),
        "R9 both TP50/SL100 Fri | no filter (the original weekly DC)": (allw, "both", 50, 100, 5),
    }
    T = {k: trades(data, m.values, *v) for k, (m, *v) in rules.items()}
    S = pd.DataFrame({k: summarise(d, years) for k, d in T.items()}).T

    # neighbourhoods of R4 and R7
    nb = []
    for line in np.arange(12.5, 17.01, 0.5):
        for h in (3, 4, 5):
            for tp, sl in ((75, 50), (50, 100), (None, None), (25, None)):
                d = trades(data, (F.front_iv >= line).values, "CE", tp, sl, h)
                s = summarise(d, years)
                nb.append(dict(family="R4 CE, sold IV >= line", line=line, hold_days=h, tp=tp or "none", sl=sl or "none",
                               **{k: s[k] for k in ("n", "after_05", "after_1", "y2021_23", "y2024_26", "max_dd", "losing_years")}))
    for line in np.arange(-1.0, 0.21, 0.2):
        for h in (3, 4, 5):
            for tp, sl in ((50, 100), (75, 50), (None, None), (25, None)):
                d = trades(data, (F.term <= line).values, "both", tp, sl, h)
                s = summarise(d, years)
                nb.append(dict(family="R7 both, term <= line", line=round(line, 1), hold_days=h, tp=tp or "none", sl=sl or "none",
                               **{k: s[k] for k in ("n", "after_05", "after_1", "y2021_23", "y2024_26", "max_dd", "losing_years")}))
    NB = pd.DataFrame(nb)

    # stricter price freshness at the 15:16 checks
    keep = C.CHECK_FRESH_MIN
    C.CHECK_FRESH_MIN = 15
    data15 = RS.build()
    C.CHECK_FRESH_MIN = keep
    fr = []
    for k, (m, *v) in rules.items():
        s60, s15 = summarise(T[k], years), summarise(trades(data15, m.values, *v), years)
        fr.append(dict(rule=k, n_60=s60["n"], after_05_60min=s60["after_05"], n_15=s15["n"], after_05_15min=s15["after_05"],
                       after_1_15min=s15["after_1"], y2021_23_15=s15["y2021_23"], y2024_26_15=s15["y2024_26"]))
    FR = pd.DataFrame(fr)

    # R4 by NIFTY move bucket
    r4 = T[[k for k in T if k.startswith("R4 ")][0]]
    b = pd.cut(r4.nifty_move_pct, [-99, -2, -1, 0, 1, 2, 99], labels=["< -2%", "-2..-1%", "-1..0%", "0..1%", "1..2%", "> 2%"])
    MV = r4.groupby(b, observed=False).agg(n=("after_05", "size"), after_05=("after_05", "sum"), avg=("after_05", "mean"), win_pct=("after_05", lambda x: (x > 0).mean() * 100)).round(0)

    out = C.OUTPUT_DIR / "WDC_candidate_checks.xlsx"
    with pd.ExcelWriter(out) as xw:
        S.to_excel(xw, sheet_name="Rules")
        FR.to_excel(xw, sheet_name="Price freshness 15 min", index=False)
        NB.to_excel(xw, sheet_name="Neighbours R4 R7", index=False)
        MV.to_excel(xw, sheet_name="R4 by NIFTY move")
        for k, d in T.items():
            d.to_excel(xw, sheet_name=k.split(" ")[0] + " trades", index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    pd.set_option("display.max_colwidth", 70)
    print(S.to_string())
    print(FR.to_string(index=False))
    print(MV.to_string())
    for fam in NB.family.unique():
        g = NB[NB.family == fam]
        print(fam, "| cells", len(g), "| positive after 0.5-pt slip", int((g.after_05 > 0).sum()), "| positive in both halves", int(((g.y2021_23 > 0) & (g.y2024_26 > 0)).sum()),
              "| positive at 1 pt", int((g.after_1 > 0).sum()))
        print(g.pivot_table(index="line", columns=["hold_days", "tp", "sl"], values="after_05").round(-2).to_string())
    print(f"-> {out}")


if __name__ == "__main__":
    main()
