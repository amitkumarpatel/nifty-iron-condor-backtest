"""Iron fly vs the 300-pt condor, trade by trade, in the months the rulebook deployed the 300-pt condor (|10-day move| <= 2%, 400-pt credit 160-180 pts).
Fly default = the selected rule: Monday 11:16, 700-pt wings, target 20% of the net credit, no stop (15-Dec-2026).
Run:  python strategies/iron_fly/analysis/thin_months_trade_by_trade.py [--tp 20] [--sl none] [--base credit|cap]
      -> output/iron_fly/IF_vs_IC300_trade_by_trade_<rule>.xlsx"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis.fly_condor_combination import RB, dd  # noqa: E402
from strategies.iron_fly.engine import CL, paths, run  # noqa: E402


def opt(x):
    return None if str(x).lower() == "none" else float(x)


def build(tp, sl, base):
    a = pd.read_excel(RB, "All months 2019-26")
    a["entry"] = pd.to_datetime(a.entry, format="%d-%b-%y").dt.date
    a = a[a.decision.str.contains("300-pt iron condor")]
    P = paths("mon", 700)[0]
    m = a.merge(run(P, tp, sl, base=base), on="entry", how="left", suffixes=("", "_f"))
    close = lambda d: float(CL[:str(pd.Timestamp(d).date())].iloc[-1])
    k = m.legs.str.extract(r"sell (\d+) CE / (\d+) PE, buy (\d+) CE / (\d+) PE").astype(float)
    ic_exit = pd.to_datetime(m["exit"], format="%d-%b-%y")
    T = pd.DataFrame({"Period": np.where(pd.to_datetime(m.entry).dt.year >= 2021, "2021-26", "2019-20"), "Expiry": m.expiry_month, "Entry": m.entry,
                      "Lot": m.lot, "NIFTY 11:16": m.spot.round(), "VIX": m.vix, "10-day move %": m.move_10d_pct, "400-pt credit % of width": m.cw400_pct,
                      "IC strikes": m.legs, "IC credit (pts)": m.entry_pts, "IC exit": ic_exit.dt.date, "IC exit reason": m.exit_reason,
                      "IC net Rs": m.net_rs.round(), "IC max loss Rs": ((k[2] - k[0]) - m.entry_pts) * m.lot,
                      "Fly strikes": [f"sell {c:.0f} CE + PE, buy {a_:.0f} CE / {b:.0f} PE" for c, a_, b in zip(m.centre, m.ce_wing, m.pe_wing)],
                      "Fly credit (pts)": m.credit.round(2), "Fly target (pts)": (m.credit * tp / 100).round(1) if tp and base == "credit" else None,
                      "Fly exit": pd.to_datetime(m["exit_f"]).dt.date, "Fly exit reason": m.why_f, "Fly days held": m.days, "Fly net Rs": m.net.round(),
                      "Fly max loss Rs": (m.max_loss * m.lot_f).round(), "Fly worst open P&L Rs": m.worst_mark.round(),
                      "NIFTY move to IC exit %": [round((close(d) / s - 1) * 100, 2) for d, s in zip(ic_exit, m.spot)]})
    T["Fly minus IC Rs"] = T["Fly net Rs"] - T["IC net Rs"]
    T["Better"] = np.where(T["Fly minus IC Rs"] > 0, "Fly", np.where(T["Fly minus IC Rs"] < 0, "IC", "Same"))
    ic_w, f_w = T["IC net Rs"] > 0, T["Fly net Rs"] > 0
    T["Result"] = np.select([ic_w & f_w, ~ic_w & f_w, ic_w & ~f_w], ["both won", "fly won, IC lost", "IC won, fly lost"], "both lost")
    return T.sort_values("Entry").reset_index(drop=True)


def summary(T):
    rows = []
    for name, x in (("2021-26", T[T.Period == "2021-26"]), ("2019-20", T[T.Period == "2019-20"]), ("2019-26", T)):
        for who, c, e in (("300-pt IC", "IC net Rs", "IC exit"), ("Iron fly", "Fly net Rs", "Fly exit")):
            s = x[c]
            rows.append({"Period": name, "Strategy": who, "Trades": len(s), "Wins": int((s > 0).sum()), "Losses": int((s < 0).sum()),
                         "Win rate %": round((s > 0).mean() * 100), "Net Rs": round(s.sum()), "Average win Rs": round(s[s > 0].mean()),
                         "Average loss Rs": round(s[s < 0].mean()) if (s < 0).any() else 0, "Best Rs": round(s.max()), "Worst Rs": round(s.min()),
                         "Max drawdown Rs": round(dd(x.sort_values(e)[c])), "Average max loss Rs": round(x[c.replace("net", "max loss")].mean())})
    S = pd.DataFrame(rows)
    H = []
    for name, x in (("2021-26", T[T.Period == "2021-26"]), ("2019-20", T[T.Period == "2019-20"]), ("2019-26", T)):
        H.append({"Period": name, "Months": len(x), "Fly better": int((x.Better == "Fly").sum()), "IC better": int((x.Better == "IC").sum()),
                  "Both won": int((x.Result == "both won").sum()), "Fly won, IC lost": int((x.Result == "fly won, IC lost").sum()),
                  "IC won, fly lost": int((x.Result == "IC won, fly lost").sum()), "Both lost": int((x.Result == "both lost").sum()),
                  "Fly minus IC Rs": round(x["Fly minus IC Rs"].sum())})
    return S, pd.DataFrame(H)


def save(T, S, H, out, rule):
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        pd.DataFrame([[f"Months the rulebook deployed the 300-pt iron condor. Fly rule: {rule}. 1 lot, after charges; backtest, not live fills."]]).to_excel(
            xl, sheet_name="Summary", index=False, header=False)
        S.to_excel(xl, sheet_name="Summary", index=False, startrow=2)
        H.to_excel(xl, sheet_name="Summary", index=False, startrow=len(S) + 5)
        T.to_excel(xl, sheet_name="Trades", index=False)
        sm, ws = xl.sheets["Summary"], xl.sheets["Trades"]
        for r in (3, len(S) + 6):
            for c in sm[r]:
                if c.value is not None:
                    c.font, c.fill, c.alignment = Font(bold=True), PatternFill("solid", fgColor="D9E1F2"), Alignment(wrap_text=True)
        for col in sm.columns:
            sm.column_dimensions[col[0].column_letter].width = 13
        for row in sm.iter_rows(min_row=4):
            for c in row:
                if isinstance(c.value, (int, float)) and abs(c.value) >= 1000:
                    c.number_format = "#,##0;[Red]-#,##0"
        for c in ws[1]:
            c.font, c.fill, c.alignment = Font(bold=True), PatternFill("solid", fgColor="D9E1F2"), Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[1].height, ws.freeze_panes = 45, "D2"
        cols = {c.value: c.column_letter for c in ws[1]}
        for h, l in cols.items():
            ws.column_dimensions[l].width = 44 if "strikes" in h else 12
            for q in ws[l][1:]:
                if h.endswith("Rs"):
                    q.number_format = "#,##0;[Red]-#,##0"
                elif h in ("Entry", "IC exit", "Fly exit"):
                    q.number_format = "dd-mmm-yy"
        colour = {"Fly": "E2EFDA", "IC": "FCE4D6", "Same": "FFFFFF", "both won": "E2EFDA", "both lost": "FCE4D6", "fly won, IC lost": "DDEBF7", "IC won, fly lost": "FFF2CC"}
        for h in ("Better", "Result"):
            for q in ws[cols[h]][1:]:
                q.fill = PatternFill("solid", fgColor=colour.get(q.value, "FFFFFF"))
        n = len(T) + 2
        ws[f"A{n}"] = "Total"
        for h in ("IC net Rs", "Fly net Rs", "Fly minus IC Rs"):
            ws[f"{cols[h]}{n}"] = f"=SUM({cols[h]}2:{cols[h]}{n - 1})"
            ws[f"{cols[h]}{n}"].number_format, ws[f"{cols[h]}{n}"].font = "#,##0;[Red]-#,##0", Font(bold=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tp", default="20")
    ap.add_argument("--sl", default="none")
    ap.add_argument("--base", default="credit", choices=["credit", "cap"])
    a = ap.parse_args()
    tp, sl = opt(a.tp), opt(a.sl)
    of = "credit" if a.base == "credit" else "capital"
    rule = f"Monday 11:16, 700-pt hedges, target {lab(tp)} of {of}, stop {lab(sl, of)}, time exit 18 DTE"
    T = build(tp, sl, a.base)
    S, H = summary(T)
    pd.set_option("display.width", 300, "display.max_columns", 40, "display.max_colwidth", 50)
    print(T[["Period", "Expiry", "IC strikes", "IC credit (pts)", "IC exit reason", "IC net Rs", "Fly strikes", "Fly credit (pts)", "Fly exit reason",
             "Fly days held", "Fly net Rs", "NIFTY move to IC exit %", "Fly minus IC Rs", "Result"]].to_string(index=False))
    print("\n", S.to_string(index=False), "\n\n", H.to_string(index=False))
    tag = f"tp{lab(tp).rstrip('%')}_sl{lab(sl).rstrip('%')}_{a.base}"
    out = C.OUTPUT_DIR / f"IF_vs_IC300_trade_by_trade_{tag}.xlsx"
    save(T, S, H, out, rule)
    print("\nwritten", out)


def lab(x, of=""):
    return "none" if x is None else f"{x:g}%" + (f" of {of}" if of else "")


if __name__ == "__main__":
    main()
