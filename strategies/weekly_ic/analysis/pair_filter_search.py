#!/usr/bin/env python3
"""Weekly iron condor - every PAIR of entry filters (user, 12-Dec-2026: 'can the weekly IC be traded with any rules').

analysis/rule_search.py tests one entry filter at a time. The monthly rulebook uses two (10-day move AND credit), so this script tests every
pair of those filters on the CONDOR only: 3 timings x 2 widths x 144 exits x ≈ 100,000 pairs. Two lines on the same feature are allowed when they
form a band (>= one and <= the other). Same prices, caps, charges and slippage as rule_search.py.
Screens: >= 40 trades and positive after charges + 0.5-pt slippage -> positive in 2021-23 AND 2024-26 -> positive at 1-pt slippage.
So many rules always contain lucky ones, so the result is only meaningful next to: the same search on shuffled weeks, and walk-forward (lines and
rules picked on one half of the data, scored on the other half).

Run:  python strategies/weekly_ic/analysis/pair_filter_search.py [--random 200] [--shift-step 2]   -> output/weekly_ic/WIC_pair_filter_search.xlsx
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.analysis import rule_search as RS  # noqa: E402

CHUNK = 20_000
NX = RS.SBLOCK                                                  # condor exits = the first structure's columns
assert RS.STRUCTS[0] == "IC"


def pair_index(fam):
    """Index arrays of all filter pairs except two lines of one feature in the same direction (that is just the stricter line)."""
    i, j = np.triu_indices(len(fam), k=1)
    feat = np.array([f[0] for f in fam])
    op = np.array([f[1] for f in fam])
    ok = (feat[i] != "none") & ~((feat[i] == feat[j]) & (op[i] == op[j]))
    return i[ok], j[ok]


def chunks(M, I, J):
    for s in range(0, len(I), CHUNK):
        yield s, M[I[s:s + CHUNK]] * M[J[s:s + CHUNK]]


def prep(g, w=None):
    """Condor matrices (week x exit) of one group; w = optional week mask (bool)."""
    k = np.ones(len(g["fit"]), np.float32) if w is None else w.astype(np.float32)
    s = slice(0, NX)
    return dict(AV=(g["AV"][:, s][:, ::RS.BLOCK] * k[:, None]), A=(g["A05"][:, s] * k[:, None]), NET=(g["NET"][:, s] * k[:, None]))


def products(P, m):
    """(n, after 0.5-pt slip, after 1-pt slip) per pair x exit."""
    a = P @ m["A"]
    return np.repeat(P @ m["AV"], RS.BLOCK, axis=1), a, 2 * a - P @ m["NET"]


def search(g, M, I, J, keep=0):
    """Best after-slip result and screen counts of one group; with keep > 0 also the top rules and every rule passing the 3 screens."""
    full, fit = g["full"], g["fitm"]
    best, cnt, n_rules, top, cand = -np.inf, np.zeros(3, np.int64), 0, [], []
    for s, P in chunks(M, I, J):
        n, a, a10 = products(P, full)
        af = P @ fit["A"]
        ok = n >= RS.MIN_N
        s1 = ok & (a > 0)
        s2 = s1 & (af > 0) & (a - af > 0)
        s3 = s2 & (a10 > 0)
        cnt += [int(x.sum()) for x in (s1, s2, s3)]
        n_rules += int(ok.sum())
        v = np.where(ok, a, -np.inf)
        best = max(best, float(v.max()))
        if keep:
            for store, score in ((top, v), (cand, np.where(s3, a, -np.inf))):
                f = np.argpartition(score, -keep, axis=None)[-keep:]
                for q in f[np.isfinite(score.flat[f])]:
                    r, x = np.unravel_index(q, score.shape)
                    store.append((float(score[r, x]), s + int(r), int(x)))
    return best, cnt, n_rules, top, cand


def describe(g, M, fam, I, J, rows):
    out = []
    for _, r, x in rows:
        i, j = I[r], J[r]
        m = (M[i] * M[j] > 0) & (g["AV"][:, x] > 0)
        v, net, e = g["A05"][m, x].astype(float), float(g["NET"][m, x].sum()), pd.to_datetime(g["F"].entry[m])
        yr = pd.Series(v, index=e.dt.year.values).groupby(level=0).sum().reindex(RS.YEARS, fill_value=0)
        eq = np.cumsum(v)
        _, early, tp, sl = RS.COMBOS[x]
        f = [f"{fam[k][0]} {fam[k][1]} {fam[k][2]}" for k in (i, j)]
        out.append(dict(timing=g["timing"], width=g["width"], filter_1=f[0], filter_2=f[1], tp_pct=tp or "none", sl_pct=sl or "none", exit_early_days=early, n=int(m.sum()),
                        net=round(net), after_05=round(v.sum()), after_1=round(2 * v.sum() - net), y2021_23=round(v[(e <= RS.FIT_END).values].sum()),
                        y2024_26=round(v[(e > RS.FIT_END).values].sum()), losing_years=int((yr < -0.5).sum()), max_dd=round((eq - np.maximum.accumulate(np.maximum(eq, 0))).min()),
                        worst=round(v.min()), **{str(k): round(z) for k, z in yr.items()}))
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--random", type=int, default=200, help="random shuffles of the weeks")
    ap.add_argument("--shift-step", type=int, default=2, help="use every n-th circular shift")
    a = ap.parse_args()
    t0 = time.time()
    N, V = RS.daily()
    groups = [RS.make_group(t, w, N, V) for t in RS.TIMINGS for w in RS.WIDTHS]
    act_b, act_c, act_n, tops, cands = [], [], [], [], []
    for g in groups:
        g["full"], g["fitm"] = prep(g), prep(g, g["fit"])
        g["I"], g["J"] = pair_index(g["fam"])
        b, c, n, top, cand = search(g, g["M"], g["I"], g["J"], keep=200)
        act_b.append(b)
        act_c.append(c)
        act_n.append(n)
        tops.append(describe(g, g["M"], g["fam"], g["I"], g["J"], sorted(top, reverse=True)[:100]))
        cands.append(describe(g, g["M"], g["fam"], g["I"], g["J"], sorted(cand, reverse=True)[:200]))
    act_b, act_c = np.array(act_b), np.array(act_c)
    show = ["timing", "width", "filter_1", "filter_2", "tp_pct", "sl_pct", "exit_early_days", "n", "after_05", "after_1", "y2021_23", "y2024_26", "losing_years", "max_dd", "worst"]
    TOP = pd.concat(tops).sort_values("after_05", ascending=False)
    CAND = pd.concat([c for c in cands if len(c)]).sort_values("after_05", ascending=False) if any(len(c) for c in cands) else pd.DataFrame()
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 50)
    print(f"pairs per group ≈ {len(groups[0]['I']):,}; rules with >= {RS.MIN_N} trades {sum(act_n):,}; screens 1-3 {act_c.sum(axis=0).tolist()}; best {act_b.max():,.0f}"
          f"  ({time.time() - t0:.0f} s)", flush=True)

    # ---------- shuffled weeks ----------
    sizes = {g["timing"]: len(g["data"]) for g in groups}
    rng = np.random.default_rng(11)
    runs = {"random order": [{t: rng.permutation(w) for t, w in sizes.items()} for _ in range(a.random)],
            "circular shift (keeps time pattern)": [{t: np.roll(np.arange(w), k) for t, w in sizes.items()}
                                                    for k in range(26, min(sizes.values()) - 25, a.shift_step)]}
    rows = []
    for name, perms in runs.items():
        B, CN = [], []
        for p in perms:
            r = [search(g, g["M"][:, p[g["timing"]]], g["I"], g["J"]) for g in groups]
            B.append([x[0] for x in r])
            CN.append([x[1] for x in r])
        B, CN = np.array(B), np.array(CN)
        for scope, gs in [("all timings", list(range(len(groups))))] + [(t, [i for i, g in enumerate(groups) if g["timing"] == t]) for t in RS.TIMINGS]:
            b, c, ba, ca = B[:, gs].max(axis=1), CN[:, gs].sum(axis=1), act_b[gs].max(), act_c[gs].sum(axis=0)
            rows.append(dict(null=name, scope=scope, runs=len(b), best_actual=round(ba), best_null_median=round(np.median(b)), best_null_95=round(np.quantile(b, .95)),
                             p_best=round(float((b >= ba).mean()), 3),
                             **{k: v for q in range(3) for k, v in ((f"screen{q + 1}_actual", int(ca[q])), (f"screen{q + 1}_null_median", int(np.median(c[:, q]))),
                                                                    (f"screen{q + 1}_p", round(float((c[:, q] >= ca[q]).mean()), 3)))}))
        print(f"{name} done ({time.time() - t0:.0f} s)", flush=True)
    NULL = pd.DataFrame(rows)

    # ---------- walk-forward ----------
    wfs, wft = [], []
    for name, sel in (("pick on 2021-23, score 2024-26", True), ("pick on 2024-26, score 2021-23", False)):
        tot = dict(rules=0, pos=0, good=0, good_pos=0, good_sum=0.0, all_sum=0.0)
        picks = []
        for g in groups:
            fm = g["fit"] if sel else ~g["fit"]
            fam, M, _ = RS.family(g["F"], fm)
            I, J = pair_index(fam)
            f, t = prep(g, fm), prep(g, ~fm)
            for s, P in chunks(M, I, J):
                nf, af, af10 = products(P, f)
                nt, at, _ = products(P, t)
                e = (nf >= RS.MIN_N_FIT) & (nt >= RS.MIN_N_TEST)
                gd = e & (af10 > 0)
                tot["rules"] += int(e.sum())
                tot["pos"] += int((e & (at > 0)).sum())
                tot["all_sum"] += float(at[e].sum(dtype=np.float64))
                tot["good"] += int(gd.sum())
                tot["good_pos"] += int((gd & (at > 0)).sum())
                tot["good_sum"] += float(at[gd].sum(dtype=np.float64))
                v = np.where(e, af, -np.inf)
                q = np.argpartition(v, -10, axis=None)[-10:]
                for r, x in zip(*np.unravel_index(q, v.shape)):
                    if np.isfinite(v[r, x]):
                        k = [fam[I[s + r]], fam[J[s + r]]]
                        _, early, tp, sl = RS.COMBOS[x]
                        picks.append(dict(walk=name, timing=g["timing"], width=g["width"], filter_1=f"{k[0][0]} {k[0][1]} {k[0][2]}", filter_2=f"{k[1][0]} {k[1][1]} {k[1][2]}",
                                          tp_pct=tp or "none", sl_pct=sl or "none", exit_early_days=early, fit_n=int(nf[r, x]), fit_after_slip=round(float(af[r, x])),
                                          test_n=int(nt[r, x]), test_after_slip=round(float(at[r, x]))))
        wfs.append(dict(walk=name, rules=tot["rules"], positive_in_test_all_pct=round(tot["pos"] / tot["rules"] * 100, 1), avg_test_all=round(tot["all_sum"] / tot["rules"]),
                        rules_good_in_fit=tot["good"], positive_in_test_good_pct=round(tot["good_pos"] / max(tot["good"], 1) * 100, 1),
                        avg_test_good=round(tot["good_sum"] / max(tot["good"], 1))))
        wft.append(pd.DataFrame(picks).sort_values("fit_after_slip", ascending=False).head(20))
    WFS, WFT = pd.DataFrame(wfs), pd.concat(wft)

    out = C.OUTPUT_DIR / "WIC_pair_filter_search.xlsx"
    with pd.ExcelWriter(out) as xw:
        pd.DataFrame(dict(item=["pairs per group", f"rules with >= {RS.MIN_N} trades", "screen 1: positive after charges + 0.5-pt slippage", "screen 2: + both 2021-23 and 2024-26",
                                "screen 3: + positive at 1-pt slippage", "best rule after slippage (in sample)"],
                          value=[len(groups[0]["I"]), sum(act_n), *act_c.sum(axis=0).tolist(), round(act_b.max())])).to_excel(xw, sheet_name="Counts", index=False)
        NULL.to_excel(xw, sheet_name="Shuffled weeks", index=False)
        WFS.to_excel(xw, sheet_name="Walk-forward summary", index=False)
        WFT.to_excel(xw, sheet_name="Walk-forward top 20", index=False)
        TOP.head(100).to_excel(xw, sheet_name="Top 100 after slip", index=False)
        CAND.head(500).to_excel(xw, sheet_name="Passing screens (top)", index=False)
        pd.DataFrame({"note": [l for l in __doc__.strip().splitlines() if l.strip()]}).to_excel(xw, sheet_name="Notes", index=False)
    print(NULL.to_string(index=False))
    print(WFS.to_string(index=False))
    print(WFT.groupby("walk").head(5).to_string(index=False))
    print("TOP 10 in sample:\n", TOP[show].head(10).to_string(index=False))
    if len(CAND):
        print("TOP passing the screens:\n", CAND[show].head(10).to_string(index=False))
    print(f"-> {out}  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
