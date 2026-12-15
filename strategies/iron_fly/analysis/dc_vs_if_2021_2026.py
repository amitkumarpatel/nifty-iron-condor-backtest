"""Double calendar vs iron fly, 2021-26 (entry year), trade by trade.
DC = rule C's double calendar (Monday 11:16, 43 -> 18 DTE, ~30-delta, TP +50% / SL -100% of the debit, VIX-centred strikes); its every-month
trades come from strategies/double_calendar/analysis/dc_filter_study.py (output/double_calendar/DC_filter_study_2021_2026.xlsx).
Fly = the selected iron fly (same Monday 11:16, 700-pt wings, target 20% of the net credit, no stop, 18 DTE), run in every month.
A: the 13 months the rulebook deployed the DC (VIX >= 15, condor skipped).  B: every month both priced, by month type, VIX and 10-day move.
Run:  python strategies/iron_fly/analysis/dc_vs_if_2021_2026.py   -> output/iron_fly/DC_vs_IF_2021_2026.xlsx"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis.fly_condor_combination import RB  # noqa: E402
from strategies.iron_fly.engine import CL, paths, run  # noqa: E402

DCF = C.ROOT / "output/double_calendar/DC_filter_study_2021_2026.xlsx"


def dd(s):
    c = np.cumsum(np.asarray(s, float))
    return round(float((c - np.maximum.accumulate(np.maximum(c, 0))).min())) if len(c) else 0


def side(x, col, exitcol):
    s = x.sort_values(exitcol)[col].dropna()
    lo = -s[s < 0].sum()
    return dict(trades=len(s), wins=int((s > 0).sum()), losses=int((s < 0).sum()), win_pct=round((s > 0).mean() * 100) if len(s) else 0,
                net=round(s.sum()), avg_win=round(s[s > 0].mean()) if (s > 0).any() else 0, avg_loss=round(s[s < 0].mean()) if (s < 0).any() else 0,
                worst=round(s.min()) if len(s) else 0, max_dd=dd(s), pf=round(s[s > 0].sum() / lo, 2) if lo else np.inf)


def h2h(x):
    d, f = x.dc_net, x.fly_net
    return dict(months=len(x), fly_better=int((f > d).sum()), dc_better=int((d > f).sum()), both_won=int(((d > 0) & (f > 0)).sum()),
                fly_won_dc_lost=int(((f > 0) & (d <= 0)).sum()), dc_won_fly_lost=int(((d > 0) & (f <= 0)).sum()), both_lost=int(((d <= 0) & (f <= 0)).sum()),
                fly_minus_dc=round((f - d).sum()), corr=round(d.corr(f), 2) if len(x) > 2 else None)


def main():
    pd.set_option("display.width", 280, "display.max_columns", 40, "display.max_colwidth", 60)
    dc = pd.read_excel(DCF, "DC trades + features")
    dc["entry"] = pd.to_datetime(dc.entry).dt.date
    a = pd.read_excel(RB, "All months 2019-26")
    a["entry"] = pd.to_datetime(a.entry, format="%d-%b-%y").dt.date
    f = run(paths("mon", 700)[0], 20, None, base="credit")
    m = f.merge(dc[["entry", "strikes", "debit_rs", "reason", "exit", "net", "worst_mark_rs"]].rename(
        columns={"strikes": "dc_strikes", "debit_rs": "dc_debit_rs", "reason": "dc_reason", "exit": "dc_exit", "net": "dc_net", "worst_mark_rs": "dc_worst_mark"}),
        on="entry", how="left").merge(a[["entry", "decision", "net_rs"]].rename(columns={"decision": "rulebook", "net_rs": "rulebook_net"}), on="entry", how="left")
    m = m[(m.year >= 2021) & (m.year <= 2026)].copy()
    m["fly_net"] = m.net.round()
    m["dc_exit"] = pd.to_datetime(m.dc_exit)
    m["fly_exit"] = pd.to_datetime(m.exit)
    m["move_pct"] = [(float(CL[:str(pd.Timestamp(d).date())].iloc[-1]) / s - 1) * 100 for d, s in zip(m.fly_exit, m.spot)]
    m["month_type"] = np.select([m.rulebook.str.contains("double calendar", na=False), m.rulebook.str.contains("iron condor", na=False)],
                                ["DC month (rule C)", "condor month"], "other skipped month")
    chk = m[m.month_type == "DC month (rule C)"]
    bad = chk[(chk.dc_net.round() - chk.rulebook_net).abs() > 1]
    print("rule C DC months 2021-26:", len(chk), "| DC net from the study matches the rulebook in", len(chk) - len(bad), "| mismatches:", bad[["id", "dc_net", "rulebook_net"]].to_dict("records"))
    both = m[m.dc_net.notna() & m.fly_net.notna()]
    print("every month 2021-26: fly priced", int(m.fly_net.notna().sum()), "| DC priced", int(m.dc_net.notna().sum()), "| both", len(both))
    # A: the rule C DC months, trade by trade
    A = chk.sort_values("entry")
    TA = pd.DataFrame({"Expiry": [pd.Timestamp(e).strftime("%b-%Y") for e in A.expiry], "Entry": A.entry, "VIX": A.vix.round(2), "10-day move %": A.m10.round(2),
                       "NIFTY move entry -> exit %": A.move_pct.round(2), "DC strikes": A.dc_strikes, "DC debit Rs": A.dc_debit_rs.round(), "DC exit": A.dc_exit.dt.date,
                       "DC exit reason": A.dc_reason, "DC net Rs": A.dc_net.round(), "Fly strikes": [f"sell {c} CE + PE, buy {x} CE / {y} PE" for c, x, y in zip(A.centre, A.ce_wing, A.pe_wing)],
                       "Fly credit (pts)": A.credit.round(2), "Fly exit": A.fly_exit.dt.date, "Fly exit reason": A.why, "Fly net Rs": A.fly_net,
                       "Fly max loss Rs": (A.max_loss * A.lot).round()})
    TA["Fly minus DC Rs"] = TA["Fly net Rs"] - TA["DC net Rs"]
    TA["Result"] = np.select([(TA["DC net Rs"] > 0) & (TA["Fly net Rs"] > 0), TA["DC net Rs"] > 0, TA["Fly net Rs"] > 0], ["both won", "DC won, fly lost", "fly won, DC lost"], "both lost")
    print("\nA. rule C DC months\n", TA.drop(columns=["DC strikes", "Fly strikes", "Entry"]).to_string(index=False))
    # B: every month both priced
    rows, hh = [], []
    groups = [("A. rule C DC months", chk), ("every month (both priced)", both)] + [(f"type: {k}", g) for k, g in both.groupby("month_type")] + \
             [("VIX >= 15", both[both.vix >= 15]), ("VIX < 15", both[both.vix < 15]), ("|10-day| <= 2%", both[both.m10.abs() <= 2]), ("|10-day| > 2%", both[both.m10.abs() > 2])] + \
             [(f"VIX {'>= 15' if hv else '< 15'} & |10-day| {'<= 2%' if calm else '> 2%'}", both[(both.vix >= 15) == hv][(both[(both.vix >= 15) == hv].m10.abs() <= 2) == calm])
              for hv in (True, False) for calm in (True, False)]
    for name, g in groups:
        rows.append(dict(group=name, side="DC") | side(g, "dc_net", "dc_exit"))
        rows.append(dict(group=name, side="Fly") | side(g, "fly_net", "fly_exit"))
        hh.append(dict(group=name) | h2h(g))
    S, H = pd.DataFrame(rows), pd.DataFrame(hh)
    own = [("DC with its rule C filter (VIX >= 15)", both[both.vix >= 15], "dc_net", "dc_exit"), ("DC every month (both priced)", both, "dc_net", "dc_exit"),
           ("Fly with its filter (|10-day| <= 2%)", m[m.m10.abs() <= 2], "fly_net", "fly_exit"), ("Fly every month", m, "fly_net", "fly_exit")]
    O = pd.DataFrame([dict(version=n) | side(g, c, e) for n, g, c, e in own])
    print("\n", O.to_string(index=False), "\n\n", S.to_string(index=False), "\n\n", H.to_string(index=False))
    TB = both.sort_values("entry")[["id", "entry", "month_type", "rulebook", "vix", "m10", "move_pct", "dc_reason", "dc_net", "why", "fly_net"]].rename(columns={"why": "fly_reason"}).round(2)
    TB["fly_minus_dc"] = TB.fly_net - TB.dc_net
    with pd.ExcelWriter(C.OUTPUT_DIR / "DC_vs_IF_2021_2026.xlsx", engine="openpyxl") as xl:
        pd.DataFrame([["DC = rule C's double calendar 43 -> 18 DTE, TP 50% / SL 100% of debit; fly = Monday 700-pt, target 20% of credit, no stop, 18 DTE. "
                       "1 lot, after charges; 2021-26 by entry year."]]).to_excel(xl, sheet_name="Summary", index=False, header=False)
        O.to_excel(xl, sheet_name="Summary", index=False, startrow=2)
        H.to_excel(xl, sheet_name="Summary", index=False, startrow=len(O) + 5)
        S.to_excel(xl, sheet_name="Summary", index=False, startrow=len(O) + len(H) + 8)
        TA.to_excel(xl, sheet_name="DC months trade by trade", index=False)
        TB.to_excel(xl, sheet_name="Every month", index=False)
        for n in ("DC months trade by trade", "Every month"):
            ws = xl.sheets[n]
            for c in ws[1]:
                c.font, c.fill, c.alignment = Font(bold=True), PatternFill("solid", fgColor="D9E1F2"), Alignment(wrap_text=True, vertical="center")
            for col in ws.columns:
                h = str(col[0].value)
                ws.column_dimensions[col[0].column_letter].width = 44 if "strikes" in h or h == "rulebook" else 12
                for q in col[1:]:
                    if h.endswith("Rs") or h.endswith("_net") or h == "fly_minus_dc":
                        q.number_format = "#,##0;[Red]-#,##0"
            ws.freeze_panes = "C2"
        ws = xl.sheets["Summary"]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 14
        ws.column_dimensions["A"].width = 40


if __name__ == "__main__":
    main()
