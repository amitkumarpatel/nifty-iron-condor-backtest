"""Rulebook CONDOR part (variant 3) at a 49-50 DTE entry (w7, exit 25 DTE) and a 56-57 DTE entry (w8, exit 32 DTE), 2021-26, vs 43 -> 18.
Run: python strategies/iron_condor/analysis/w7_w8_entry49_56_sim.py -> output/iron_condor/w7_w8_entry49_56.xlsx"""
import sys; sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import pandas as pd
from strategies.iron_condor.analysis import second_entry_sim as s2

def rows(ts, dte):
    W = pd.read_csv(f"data/iron_condor/reference/ic_trades_{ts}.csv").set_index("trade_id")
    s30 = pd.read_csv(f"data/iron_condor/strike_sets/strikes_d30_{ts}.csv")
    out = []
    for t in W.index:
        e = pd.Timestamp(W.entry_date[t]).date(); x = pd.Timestamp(W.expiry[t]).date()
        s = s30[s30.trade_id == t].set_index("opt_type").strike
        ce, pe = int(s.get("CE", W.sell_ce[t])), int(s.get("PE", W.sell_pe[t]))
        try: out.append(s2.run_rule(t, e, x, ce, pe, None, dte))
        except Exception as ex: out.append(dict(trade_id=t, entry=e, expiry=x, trade=f"error {ex}"))
    return pd.DataFrame(out)

def ics(df):
    if "net" not in df: df = df.assign(net=float("nan"), exit=pd.NaT, reason=None)
    return df[df.trade.astype(str).str.startswith("IC") & df.net.notna()]
base = s2.A_rows(18); base = base[pd.to_datetime(base.entry).dt.year >= 2021]
runs = [("43->18 baseline", ics(base)), ("49-50 -> 25 DTE (w7)", ics(rows("w7", 25))), ("56-57 -> 32 DTE (w8)", ics(rows("w8", 32)))]
res = []
for label, df in runs:
    res.append(dict(variant=label, **s2.stats(df)))
    errs = rows  # noqa
R = pd.DataFrame(res); pd.set_option("display.width", 200); print(R.to_string(index=False))
for label, df in runs[1:]:
    print(label, "by year:", df.groupby(pd.to_datetime(df.exit).dt.year).net.sum().round(0).to_dict(), "| reasons:", df.reason.value_counts().to_dict(), "| IC400/300:", df.trade.value_counts().to_dict())
with pd.ExcelWriter("output/iron_condor/w7_w8_entry49_56.xlsx") as w:
    R.to_excel(w, sheet_name="Summary", index=False)
    for (label, df), n in zip(runs, ["base", "w7_x25", "w8_x32"]): df.to_excel(w, sheet_name=n, index=False)
