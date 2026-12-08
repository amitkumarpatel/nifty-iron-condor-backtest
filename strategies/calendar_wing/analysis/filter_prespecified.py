"""Calendar + wing: filters fixed in advance (from the condor and the double-calendar work) – checked in both periods, with a plateau,
a luck test (random subsets of the same size) and the plain double calendar in the same months.

Run: python strategies/calendar_wing/analysis/filter_prespecified.py [--wing 200]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.calendar_wing import config as C                                           # noqa: E402
from strategies.calendar_wing.engine import load_rows, raw_rows                            # noqa: E402
from strategies.calendar_wing.analysis.filter_study import RULES, entry_features, line_stats   # noqa: E402
from strategies.calendar_wing.report import trades                                         # noqa: E402

LINES = [  # (label, feature, op, threshold)
    ("IC filter |10d move| <= 2%", "abs_move_10d", "<=", 2.0), ("IC filter |10d move| <= 2.5%", "abs_move_10d", "<=", 2.5),
    ("5-day move <= +1.5%", "move_5d", "<=", 1.5),
    ("VIX >= 13", "vix", ">=", 13), ("VIX >= 14", "vix", ">=", 14), ("VIX >= 15 (rule C line)", "vix", ">=", 15),
    ("VIX >= 16", "vix", ">=", 16), ("VIX >= 17", "vix", ">=", 17), ("VIX >= 18", "vix", ">=", 18),
    ("front IV >= 12.5", "front_iv", ">=", 12.5), ("front IV >= 14", "front_iv", ">=", 14),
    ("VIX >= 15 & |10d| <= 2.5%", None, None, None),
]


def mask_of(T, feat, op, t):
    if feat is None:
        return (T.vix >= 15) & (T.abs_move_10d <= 2.5)
    return (T[feat] >= t) if op == ">=" else (T[feat] <= t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wing", type=int, default=200)
    ap.add_argument("--perms", type=int, default=5000)
    a = ap.parse_args()
    S = load_rows()
    F = pd.DataFrame([entry_features(r, a.wing) for r in S.itertuples()]).set_index("id")
    rng = np.random.default_rng(11)
    rows, tabs = [], {}
    for rname, rk in RULES.items():
        T = trades(S, wing=a.wing, **rk).set_index("id").join(F)
        T["p1"] = pd.to_datetime(T.entry).dt.year < 2021
        tabs[rname] = T
        base = line_stats(T, T.index == T.index)
        rows.append(dict(rule=rname[0], line="NO FILTER", **{f"all_{k}": v for k, v in base.items()},
                         p1920_net=line_stats(T, T.p1)["net"], p2126_net=line_stats(T, ~T.p1)["net"], luck_p=None))
        net = T.net.values
        for label, feat, op, t in LINES:
            m = mask_of(T, feat, op, t).fillna(False)
            st = line_stats(T, m)
            k = int(m.sum())
            # luck test: share of random subsets of the same size with at least this net P&L
            sims = np.array([net[rng.choice(len(net), k, replace=False)].sum() for _ in range(a.perms)])
            rows.append(dict(rule=rname[0], line=label, **{f"all_{k}": v for k, v in st.items()},
                             p1920_net=line_stats(T, m & T.p1)["net"], p2126_net=line_stats(T, m & ~T.p1)["net"],
                             luck_p=round(float((sims >= st["net"]).mean()), 3)))
    R = pd.DataFrame(rows)
    pd.set_option("display.width", 220)
    print(R.to_string(index=False))

    # losers: what do they share? (rule A and B)
    for rname in list(RULES)[:2]:
        T = tabs[rname]
        L = T[T.net < -3000].sort_values("net")
        print(f"\nLOSERS (net < -3,000) under {rname}: {len(L)} of {len(T)}")
        print(L[["entry", "exit", "reason", "net", "vix", "front_iv", "move_10d", "move_5d", "ce_dist", "pe_dist"]].round(1).to_string())

    # VIX >= 15 trades under rule A: by year, and the plain double calendar in the same months
    TA = tabs[list(RULES)[0]]
    V = TA[TA.vix >= 15].copy()
    print("\nVIX >= 15 trades by entry year (rule A):")
    print(V.groupby(pd.to_datetime(V.entry).dt.year).net.agg(["size", "sum", "min"]).round(0).to_string())
    try:
        if C.ENTRY_WEEKS != 6:
            raise RuntimeError('plain double-calendar comparison only for the 43-DTE entry (no strike set / data for the other timing)')
        from strategies.double_calendar.engine import run as dc_run
        D = raw_rows()
        dc = {}
        for r in D.itertuples():
            x = dc_run(r, 50, 999, 18)
            if x:
                dc[r.id] = x["net"]
        dcs = pd.Series(dc)
        common = [i for i in V.index if i in dcs.index]
        print(f"\nPLAIN DOUBLE CALENDAR (43 -> 18 DTE, TP 50% no stop) in the same VIX >= 15 months: {len(common)} of {len(V)} priced; "
              f"net Rs {dcs[common].sum():,.0f} (worst Rs {dcs[common].min():,.0f}) vs calendar+wing {a.wing}-pt Rs {V.loc[common].net.sum():,.0f} "
              f"(worst Rs {V.loc[common].net.min():,.0f}); same months, rule A")
        print("by the wing's other rules, same months: B hold Rs",
              f"{tabs[list(RULES)[1]].loc[common].net.sum():,.0f}")
    except Exception as e:                                                                 # pragma: no cover
        print("double-calendar comparison failed:", e)
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    R.to_excel(C.OUTPUT_DIR / f"CW_filter_prespecified_w{a.wing}{C.SUFFIX}{C.EXIT_SUFFIX}.xlsx", index=False)


if __name__ == "__main__":
    main()
