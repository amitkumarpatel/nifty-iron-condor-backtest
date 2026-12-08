"""Robustness of the rulebook CONDOR (variant 3, 43 -> 18 DTE) to the entry minute and the daily check minute. Strikes stay as picked at 11:16
(strike sets); only the minute whose candle prices the entry / the check changes. Not for choosing a new minute – a big swing = a fragile result.
Run: python strategies/iron_condor/analysis/entry_check_time_robustness.py -> output/iron_condor/entry_check_time_robustness.xlsx"""
import sys; sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import pandas as pd
import shared.config as SC
from strategies.iron_condor import config as IC
from shared import spread_sim
from strategies.iron_condor.analysis import second_entry_sim as s2

def set_times(entry, check):
    for m in (SC, IC, spread_sim.C):
        m.ENTRY_TIME, m.CHECK_TIME = entry, check

COMBOS = [("11:16", "15:16"), ("10:30", "15:16"), ("11:00", "15:16"), ("11:30", "15:16"), ("12:00", "15:16"), ("13:00", "15:16"),
          ("11:16", "14:30"), ("11:16", "15:00"), ("11:16", "15:25"), ("11:00", "15:00"), ("11:30", "15:25")]
rows, sheets = [], {}
for e, c in COMBOS:
    set_times(e, c)
    d = s2.A_rows(18)
    d = d[d.trade.astype(str).str.startswith("IC") & d.net.notna()]
    y = pd.to_datetime(d.entry).dt.year
    st = s2.stats(d)
    rows.append(dict(entry=e, check=c, **st, net_2019_20=round(d[y < 2021].net.sum()), net_2021_26=round(d[y >= 2021].net.sum()),
                     ic400=int((d.trade == "IC 400").sum()), ic300=int((d.trade == "IC 300").sum()),
                     targets=int((d.reason == "TARGET").sum()), stops=int((d.reason == "STOPLOSS").sum())))
    sheets[f"{e.replace(':', '')}_{c.replace(':', '')}"] = d
    print(rows[-1], flush=True)
set_times("11:16", "15:16")
R = pd.DataFrame(rows); pd.set_option("display.width", 220); print(R.to_string(index=False))
with pd.ExcelWriter("output/iron_condor/entry_check_time_robustness.xlsx") as w:
    R.to_excel(w, sheet_name="Summary", index=False)
    for k, v in sheets.items(): v.to_excel(w, sheet_name=k, index=False)
