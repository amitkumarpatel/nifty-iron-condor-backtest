"""Iron fly (Monday 11:16, 700-pt wings, no stop) with a target of 15% or 20% of the net credit, every monthly cycle 2021-2026
(entry year), with and without the |10-day move| <= 2% filter; hold to 18 DTE and the adopted rulebook shown alongside.
Run:  python strategies/iron_fly/analysis/full_period_tp15_tp20.py   -> output/iron_fly/IF_full_period_2021_2026_tp15_tp20.xlsx"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis.filter_study import daily_dd  # noqa: E402
from strategies.iron_fly.analysis.fly_condor_combination import RB, line, months, pick  # noqa: E402
from strategies.iron_fly.engine import paths, run  # noqa: E402

MOVE = 2.0
VERSIONS = {"TP 15%": 15, "TP 20%": 20, "Hold": None}


def dd(t):
    c = np.cumsum(t.sort_values("exit").net.values)
    return round(float((c - np.maximum.accumulate(np.maximum(c, 0))).min())) if len(c) else 0


def stats(P, t):
    lo = -t.net[t.net < 0].sum()
    yrs = t.groupby("year").net.sum()
    return dict(trades=len(t), net=round(t.net.sum()), max_dd=dd(t), daily_dd=daily_dd(P, t), worst=round(t.net.min()), best=round(t.net.max()),
                win_pct=round((t.net > 0).mean() * 100), targets=int((t.why == "TARGET").sum()), avg_days=round(t.days.mean(), 1),
                avg_win=round(t.net[t.net > 0].mean()), avg_loss=round(t.net[t.net < 0].mean()) if lo else 0, pf=round(t.net[t.net > 0].sum() / lo, 2) if lo else np.inf,
                losing_years=int((yrs < 0).sum()), net_slip_05=round(t.net.sum() - (4 * t.lot).sum()))


def main():
    pd.set_option("display.width", 260, "display.max_columns", 40)
    P = paths("mon", 700)[0]
    T = {k: (lambda t: t[t.period == "2021-26"].copy())(run(P, v, None, base="credit")) for k, v in VERSIONS.items()}
    S, Y = [], {}
    for scope, keep in (("Every month", lambda t: t), ("10-day move within 2%", lambda t: t[t.m10.abs() <= MOVE])):
        for k, t in T.items():
            x = keep(t)
            S.append(dict(months=scope, version=k) | stats(P, x))
            Y[(scope, k)] = x.groupby("year").net.sum().round()
    S = pd.DataFrame(S)
    Y = pd.DataFrame(Y).fillna(0).astype(int)
    Y.loc["Total"] = Y.sum()
    Y.columns = [f"{a}: {b}" for a, b in Y.columns]
    print(S.to_string(index=False))
    print("\nby entry year\n", Y.to_string())
    # rulebook context: the fly in the condor's thin-credit months, rest as adopted
    R = []
    for k, v in VERSIONS.items():
        m = months(v, None, "credit")
        R.append(line(f"Fly {k} in the 300-pt condor months, rulebook otherwise", pick(m, m.tier == "thin", True)))
    m = months(15, 15)
    R.insert(0, line("Adopted rulebook (no fly)", pick(m, pd.Series(False, m.index), True)))
    R = pd.DataFrame(R)[["rule", "n 21-26", "fly 21-26", "net 21-26", "dd 21-26", "worst", "win", "pf", "losing_years", "slip05"]]
    print("\n", R.to_string(index=False))
    # trade by trade, every cycle 2021-26
    a = pd.read_excel(RB, "All months 2019-26")
    a["entry"] = pd.to_datetime(a.entry, format="%d-%b-%y").dt.date
    h, f15, f20 = T["Hold"].set_index("id"), T["TP 15%"].set_index("id"), T["TP 20%"].set_index("id")
    D = pd.DataFrame({"Expiry": [pd.Timestamp(e).strftime("%b-%Y") for e in h.expiry], "Entry": h.entry, "NIFTY": h.spot.round(), "VIX": h.vix.round(2),
                      "10-day move %": h.m10.round(2), "Filter": np.where(h.m10.abs() <= MOVE, "trade", "skip"), "Lot": h.lot,
                      "Sold strike": h.centre, "Hedges": [f"{c} CE / {p} PE" for c, p in zip(h.ce_wing, h.pe_wing)], "Credit (pts)": h.credit.round(2),
                      "Max loss Rs": (h.max_loss * h.lot).round(), "Target 15% (pts)": (0.15 * h.credit).round(1), "Target 20% (pts)": (0.20 * h.credit).round(1),
                      "TP15 exit": f15.exit, "TP15 reason": f15.why, "TP15 net Rs": f15.net.round(), "TP20 exit": f20.exit, "TP20 reason": f20.why,
                      "TP20 net Rs": f20.net.round(), "Hold exit": h.exit, "Hold net Rs": h.net.round(), "Worst open P&L Rs (hold)": h.worst_mark.round(),
                      "Best 15:16 mark % of credit": [round(max(p for d, p in c["path"]) / c["credit"] * 100, 1) for c in P if c["id"] in set(h.index)]})
    D = D.reset_index().rename(columns={"id": "Cycle"}).merge(a[["entry", "decision", "net_rs"]].rename(columns={"entry": "Entry", "decision": "Rulebook trade",
                                                                                                              "net_rs": "Rulebook net Rs"}), on="Entry", how="left")
    D = D.sort_values("Entry")
    print("\n", D[["Cycle", "Expiry", "10-day move %", "Filter", "Credit (pts)", "TP15 reason", "TP15 net Rs", "TP20 reason", "TP20 net Rs", "Hold net Rs",
                   "Best 15:16 mark % of credit", "Rulebook trade", "Rulebook net Rs"]].to_string(index=False))
    out = C.OUTPUT_DIR / "IF_full_period_2021_2026_tp15_tp20.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        S.to_excel(xl, sheet_name="Summary", index=False)
        R.to_excel(xl, sheet_name="Summary", index=False, startrow=len(S) + 3)
        Y.reset_index().rename(columns={"index": "entry year"}).to_excel(xl, sheet_name="By year", index=False)
        D.to_excel(xl, sheet_name="Trades", index=False)
        n = len(D) + 2
        ws = xl.sheets["Trades"]
        cols = {c.value: c.column_letter for c in ws[1]}
        for h_ in ("TP15 net Rs", "TP20 net Rs", "Hold net Rs", "Rulebook net Rs"):
            ws[f"{cols[h_]}{n}"] = f"=SUM({cols[h_]}2:{cols[h_]}{n - 1})"
            ws[f"{cols[h_]}{n + 1}"] = f'=SUMIF({cols["Filter"]}2:{cols["Filter"]}{n - 1},"trade",{cols[h_]}2:{cols[h_]}{n - 1})'
        ws[f"A{n}"], ws[f"A{n + 1}"] = "Total, every month", "Total, filter months"
        for wsn in ("Summary", "By year", "Trades"):
            w = xl.sheets[wsn]
            for c in w[1]:
                c.font, c.fill, c.alignment = Font(bold=True), PatternFill("solid", fgColor="D9E1F2"), Alignment(wrap_text=True, vertical="center")
            for col in w.columns:
                w.column_dimensions[col[0].column_letter].width = 13
        ws.column_dimensions[cols["Hedges"]].width, ws.column_dimensions[cols["Rulebook trade"]].width = 22, 30
        ws.freeze_panes, ws.row_dimensions[1].height = "C2", 45
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(ws.cell(1, c.column).value, str) and ws.cell(1, c.column).value.endswith("Rs"):
                    c.number_format = "#,##0;[Red]-#,##0"
                elif ws.cell(1, c.column).value in ("Entry", "TP15 exit", "TP20 exit", "Hold exit"):
                    c.number_format = "dd-mmm-yy"
            if row[0].row <= n - 1 and ws[f"{cols['Filter']}{row[0].row}"].value == "skip":
                for c in row:
                    c.font = Font(color="808080")
        xl.sheets["Summary"].column_dimensions["A"].width, xl.sheets["Summary"].column_dimensions["B"].width = 44, 12
    print("\nwritten", out)


if __name__ == "__main__":
    main()
