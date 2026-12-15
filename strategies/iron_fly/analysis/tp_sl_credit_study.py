"""Iron fly (Monday 11:16, 700-pt wings, |10-day move| <= 2%): target and stop as % of the NET CREDIT received.

The credit is most of the width (~510 of 700 pts), so the maximum loss is only ~35-40% of the credit: a stop above that can never fire.
Grid: target 10..40% / none x stop 10..35% / none. Choice rule (fixed before looking): a plateau, not a peak - average of each cell and its
neighbours on 2021-26 - then it must hold in 2021-23, 2024-26 and 2019-20 and on the estimated (smoothed) prices; walk-forward fits shown.
Run:  python strategies/iron_fly/analysis/tp_sl_credit_study.py   -> output/iron_fly/tp_sl_credit_study_mon_w700.xlsx"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis import screen_rules  # noqa: E402
from strategies.iron_fly.analysis.filter_study import daily_dd  # noqa: E402
from strategies.iron_fly.engine import paths, run  # noqa: E402

TPS = [10, 15, 20, 25, 30, 35, 40, None]
SLS = [10, 15, 20, 25, 30, 35, None]
MOVE = 2.0


def dd(t):
    s = t.sort_values("exit").net.values
    c = np.cumsum(s)
    return round(float((c - np.maximum.accumulate(np.maximum(c, 0))).min())) if len(c) else 0


def lab(x):
    return "none" if x is None else f"{x}%"


def cell(P, E, tp, sl):
    t = run(P, tp, sl, base="credit")
    t = t[t.m10.abs() <= MOVE]
    a, b = t[t.period == "2021-26"], t[t.period == "2019-20"]
    lo = -a.net[a.net < 0].sum()
    o = dict(tp=lab(tp), sl=lab(sl), n=len(a), net=round(a.net.sum()), dd=dd(a), daily_dd=daily_dd(P, a), worst=round(a.net.min()),
             win=round((a.net > 0).mean() * 100), targets=int((a.why == "TARGET").sum()), stops=int((a.why == "STOP").sum()),
             days=round(a.days.mean(), 1), pf=round(a.net[a.net > 0].sum() / lo, 2) if lo else np.inf,
             losing_years=int((a.groupby("year").net.sum() < 0).sum()), slip05=round(a.net.sum() - (4 * a.lot).sum()),
             net_21_23=round(a[a.year <= 2023].net.sum()), dd_21_23=dd(a[a.year <= 2023]), net_24_26=round(a[a.year >= 2024].net.sum()),
             dd_24_26=dd(a[a.year >= 2024]), n_19_20=len(b), net_19_20=round(b.net.sum()), dd_19_20=dd(b), net_19_26=round(t.net.sum()), dd_19_26=dd(t))
    e = run(E, tp, sl, base="credit")
    e = e[e.m10.abs() <= MOVE]
    o |= dict(est_net_21_26=round(e[e.period == "2021-26"].net.sum()), est_dd_21_26=dd(e[e.period == "2021-26"]),
              est_net_19_20=round(e[e.period == "2019-20"].net.sum()), est_dd_19_20=dd(e[e.period == "2019-20"]))
    return o, t


def main():
    pd.set_option("display.width", 260, "display.max_columns", 40)
    P, E = paths("mon", 700)[0], screen_rules.paths("mon", "spot", 700)
    t0 = run(P, None, None)
    t0 = t0[(t0.m10.abs() <= MOVE) & (t0.period == "2021-26")]
    print(f"credit avg {t0.credit.mean():.0f} pts (min {t0.credit.min():.0f}, max {t0.credit.max():.0f}); max loss avg {t0.max_loss.mean():.0f} pts = "
          f"{(t0.max_loss / t0.credit).mean() * 100:.0f}% of credit (range {(t0.max_loss / t0.credit).min() * 100:.0f}-{(t0.max_loss / t0.credit).max() * 100:.0f}%)")
    print(f"P&L at the 18-DTE exit (hold): avg {(t0.pts / t0.credit).mean() * 100:.0f}% of credit; best {(t0.pts / t0.credit).max() * 100:.0f}%, worst {(t0.pts / t0.credit).min() * 100:.0f}%")
    best = pd.Series([max(p for d, p in c["path"]) / c["credit"] * 100 for c in P if c["id"] in set(t0.id)])
    print("highest 15:16 mark reached, % of credit: ", best.describe().round(0).to_dict())
    rows, trades = [], {}
    for tp in TPS:
        for sl in SLS:
            o, t = cell(P, E, tp, sl)
            rows.append(o)
            trades[(lab(tp), lab(sl))] = t
    G = pd.DataFrame(rows)
    # plateau: average of the cell and its grid neighbours (2021-26)
    ti, si = {lab(x): i for i, x in enumerate(TPS)}, {lab(x): i for i, x in enumerate(SLS)}
    for k in ("net", "dd"):
        M = G.pivot(index="tp", columns="sl", values=k).reindex(index=[lab(x) for x in TPS], columns=[lab(x) for x in SLS])
        G[f"{k}_nbhd"] = [round(np.nanmean([M.iloc[i, j] for i in range(max(ti[a] - 1, 0), min(ti[a] + 2, len(TPS)))
                                            for j in range(max(si[b] - 1, 0), min(si[b] + 2, len(SLS)))])) for a, b in zip(G.tp, G.sl)]
    G["min_period_net"] = G[["net_21_23", "net_24_26", "net_19_20"]].min(axis=1)
    show = ["net", "dd", "daily_dd", "net_21_23", "net_24_26", "net_19_20", "dd_19_20", "est_net_21_26", "est_net_19_20", "net_nbhd", "dd_nbhd"]
    out = {}
    for k in show:
        M = G.pivot(index="tp", columns="sl", values=k).reindex(index=[lab(x) for x in TPS], columns=[lab(x) for x in SLS])
        M.index.name, M.columns.name = "target \\ stop", None
        out[k] = M
        print(f"\n{k}\n{M.to_string()}")
    # walk-forward: pick the best net on one period, read it on the others
    W = []
    for fit, cols in (("2021-23", "net_21_23"), ("2024-26", "net_24_26"), ("2021-26", "net"), ("2019-20", "net_19_20")):
        g = G.sort_values(cols, ascending=False).iloc[0]
        W.append(dict(fitted_on=fit, best=f"TP {g.tp} / SL {g.sl}", **{c: g[c] for c in ("net_21_23", "net_24_26", "net", "net_19_20", "dd", "dd_19_20")}))
    h = G[(G.tp == "none") & (G.sl == "none")].iloc[0]
    W.append(dict(fitted_on="(hold, no target / stop)", best="-", **{c: h[c] for c in ("net_21_23", "net_24_26", "net", "net_19_20", "dd", "dd_19_20")}))
    W = pd.DataFrame(W)
    print("\nwalk-forward\n", W.to_string(index=False))
    cols = ["tp", "sl", "n", "net", "dd", "daily_dd", "worst", "win", "targets", "stops", "days", "pf", "losing_years", "slip05", "net_21_23", "net_24_26",
            "n_19_20", "net_19_20", "dd_19_20", "net_19_26", "dd_19_26", "est_net_21_26", "est_net_19_20", "net_nbhd", "dd_nbhd", "min_period_net"]
    print("\ntop 12 by the neighbourhood average\n", G.sort_values("net_nbhd", ascending=False)[cols].head(12).to_string(index=False))
    with pd.ExcelWriter(C.OUTPUT_DIR / "tp_sl_credit_study_mon_w700.xlsx") as xl:
        G[cols].to_excel(xl, sheet_name="All settings", index=False)
        r = 0
        for k, M in out.items():
            pd.DataFrame([[k]]).to_excel(xl, sheet_name="Grids", startrow=r, index=False, header=False)
            M.to_excel(xl, sheet_name="Grids", startrow=r + 1)
            r += len(M) + 4
        W.to_excel(xl, sheet_name="Walk-forward", index=False)
    return G, trades, P


if __name__ == "__main__":
    main()
