"""Rulebook CONDOR part (variant 3) at the 35-38 DTE entry (trade set w5) with time exit 18 / 14 / 11 DTE, vs the 43 -> 18 baseline.
Run: python strategies/iron_condor/analysis/w5_entry35_exit11_sim.py  -> output/iron_condor/w5_entry35_exit11.xlsx"""
import sys; sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3]))
import pandas as pd
from strategies.iron_condor.analysis import second_entry_sim as s2

def w5_rows(dte):
    W = pd.read_csv("data/iron_condor/reference/ic_trades_w5.csv").set_index("trade_id")
    s30 = pd.read_csv("data/iron_condor/strike_sets/strikes_d30_w5.csv")
    out = []
    for t in W.index:
        e = pd.Timestamp(W.entry_date[t]).date(); x = pd.Timestamp(W.expiry[t]).date()
        s = s30[s30.trade_id == t].set_index("opt_type").strike
        ce, pe = int(s.get("CE", W.sell_ce[t])), int(s.get("PE", W.sell_pe[t]))
        try: out.append(s2.run_rule(t, e, x, ce, pe, None, dte))
        except Exception as ex: out.append(dict(trade_id=t, entry=e, expiry=x, trade=f"error {ex}"))
    return pd.DataFrame(out)

def condors(df): return df[df.trade.astype(str).str.startswith("IC") & df.net.notna()]
def periods(df):
    y = pd.to_datetime(df.entry).dt.year
    return {"ALL": df, "2019-20": df[y < 2021], "2021-26": df[y >= 2021]}
res, sheets = [], {}
base = s2.A_rows(18); base = condors(base); base["entry"] = pd.to_datetime(base.entry)
for label, df in [("43->18 baseline (same simulator, 2021-26 only)", base)] + [(f"35->{d} DTE", condors(w5_rows(d))) for d in (18, 14, 11)]:
    sheets[label[:31].replace(">", "")] = df
    for p, g in periods(df).items():
        if len(g): res.append(dict(variant=label, period=p, **s2.stats(g)))
R = pd.DataFrame(res); pd.set_option("display.width", 200); print(R.to_string(index=False))
with pd.ExcelWriter("output/iron_condor/w5_entry35_exit11.xlsx") as w:
    R.to_excel(w, sheet_name="Summary", index=False)
    for k, v in sheets.items(): v.to_excel(w, sheet_name=k, index=False)
