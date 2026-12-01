"""Trade-by-trade list of the ADOPTED rulebook (iron condor + rule C, 28-Nov-2026; group A call calendar 1-Dec-2026), 2019 – Nov-2026,
one row per monthly cycle.

Condor months: the finished condor backtests (400-pt TP 60% / 300-pt TP 50%; 2019-20 400-pt TP 50%). Condor-skipped months: 5-day-filter skip ->
no trade; India VIX (close before entry) >= 15 -> double calendar 43 -> 18 DTE, TP 50%, VIX-centred ~30-delta strikes with the fallback (strike sets
dc30_w6_fbv / dc30_w6_fbv_2019_2020); no DC price -> the 20-delta / 200-pt put spread (fallback); VIX < 15 after a 10-day rise > +2% -> call
calendar (the DC's call strike sold in the front month, bought in the back month; TP +50% / SL -100% of the debit; no price -> no trade);
other VIX < 15 months -> no trade. The put spread is shown as the shadow line in every VIX < 15 month.

Run from the repo root:  python strategies/double_calendar/analysis/rule_c_trade_list.py
Writes output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx
"""
import os
import sys

sys.path.insert(0, os.getcwd())
import numpy as np
import pandas as pd

from strategies.double_calendar import config as C
from strategies.double_calendar.engine import run, legs_of, key
from shared import config as SC
from shared.calendar import lot_size, contract_key, load_calendar, time_exit_day
from shared.pricing import price_at, order_costs

OUT = C.OUTPUT_DIR / "rulebook_final_ruleC_trades_2019_2026.xlsx"
VIX = pd.read_csv("data/shared/india_vix_daily.csv", parse_dates=["date"]).set_index("date").close
ND = pd.read_csv("data/shared/nifty_daily.csv", parse_dates=["date"]).set_index("date").close
IMP = "output/double_calendar/rulebook_improvements_low_vix_pcs_and_dc_stop.xlsx"
D = lambda x: pd.Timestamp(x).strftime("%d-%b-%y") if pd.notna(x) else ""


def moves(e):
    c = ND[ND.index < pd.Timestamp(e)]
    return round((c.iloc[-1] / c.iloc[-11] - 1) * 100, 2), round((c.iloc[-1] / c.iloc[-6] - 1) * 100, 2)


def call_calendar(s, tp=0.5, sl=1.0, xd=18):
    """Group A call calendar: sell the front-month call at the DC strike, buy the same strike in the back month. None if not priced."""
    k, e, fr, bk = int(s.ce), s.entry_date.date(), s.front_expiry.date(), s.back_expiry.date()
    kf, kb = contract_key(str(fr), k, "CE"), contract_key(str(bk), k, "CE")
    pf, pb = price_at(kf, e, SC.ENTRY_TIME)[0], price_at(kb, e, SC.ENTRY_TIME)[0]
    if not pf or not pb or pb <= pf:
        return None
    deb, q = pb - pf, lot_size(fr)
    cal = load_calendar(e, fr)
    reason, val, xday = "TIME", None, time_exit_day(fr, cal, xd)
    for d in [c for c in cal if e <= c <= xday]:
        a, b = price_at(kf, d, SC.CHECK_TIME)[0], price_at(kb, d, SC.CHECK_TIME)[0]
        if a is None or b is None:
            continue
        val, xd_ = b - a, d
        if val - deb <= -sl * deb:
            reason, xday = "STOPLOSS", d
            break
        if val - deb >= tp * deb:
            reason, xday = "TARGET", d
            break
    if val is None:
        return None
    fills = [("SELL", pf), ("BUY", pb)]
    cost = order_costs(fills, q, True) + order_costs(fills, q, False)
    return dict(k=k, fr=fr, bk=bk, pf=pf, pb=pb, debit=deb, qty=q, exit=xday, reason=reason, net=(val - deb) * q - cost)


def ic_legs(R):
    return f"sell {int(R.SCE_strike)} CE / {int(R.SPE_strike)} PE, buy {int(R.BCE_strike)} CE / {int(R.BPE_strike)} PE"


def main():
    months = pd.read_excel(IMP, "Months 2019-26").set_index("ym")
    # condor details
    T = pd.read_excel("output/iron_condor/combined_ic_plus_put20_spread.xlsx", "Trades")
    ref = pd.read_csv("data/iron_condor/reference/ic_reference_trades.csv", parse_dates=["expiry"])[["trade_id", "expiry"]]
    T = T.merge(ref, on="trade_id")
    T["ym"] = T.expiry.dt.strftime("%y%m").astype(int)
    T = T.set_index("ym")
    I3 = pd.read_excel("output/iron_condor/IC_backtest_h300_nofilter_lotfix.xlsx", "Trades").set_index("trade_id")
    I4 = pd.read_excel("output/iron_condor/IC_backtest_h400_tp60_nofilter_lotfix.xlsx", "Trades").set_index("trade_id")
    J3 = pd.read_excel("output/iron_condor/IC_backtest_2019_2020_d30_2019_2020_h300_nofilter.xlsx", "Trades").set_index("trade_id")
    J4 = pd.read_excel("output/iron_condor/IC_backtest_2019_2020_d30_2019_2020_h400_nofilter.xlsx", "Trades").set_index("trade_id")
    R19 = pd.read_excel("output/iron_condor/rulebook_2019_2026_fallback_slippage_thin_credit.xlsx", "Trades 2019-26")
    R19 = R19[R19.period == "2019-20"]
    e19 = pd.read_csv("data/iron_condor/reference/ic_trades_2019_2020.csv", parse_dates=["expiry"]).set_index("trade_id").expiry
    R19["ym"] = [int(e19[t].strftime("%y%m")) for t in R19.trade_id]
    R19 = R19.set_index("ym")
    PC = pd.read_excel("output/iron_condor/pcs_trade_details.xlsx", "Trades")
    PC = PC[PC.official == "yes"].copy()
    PC["ym"] = pd.to_datetime(PC.expiry).dt.strftime("%y%m").astype(int)
    PC = PC.set_index("ym")
    S = pd.concat([pd.read_csv(C.STRIKE_SETS_DIR / f"strikes_{n}.csv", parse_dates=["entry_date", "front_expiry", "back_expiry"])
                   for n in ("dc30_w6_fbv_2019_2020", "dc30_w6_fbv")]).set_index("id")

    rows = []
    for ym, m in months.iterrows():
        e = pd.Timestamp(m.entry) if "entry" in m and pd.notna(m.get("entry")) else None
        if ym in T.index:
            e = pd.Timestamp(T.loc[ym, "entry"])
        elif ym in R19.index:
            e = pd.Timestamp(R19.loc[ym, "entry"])
        m10, m5 = moves(e)
        base = dict(expiry_month=pd.Timestamp(f"20{ym // 100:02d}-{ym % 100:02d}-01").strftime("%b-%Y"), ym=ym,
                    period="2019-20" if ym <= 2101 else "2021-26", entry=D(e), move_10d_pct=m10, move_5d_pct=m5,
                    vix=round(float(m.vix), 2), cw400_pct=m.get("cw400", np.nan) if "cw400" in m else np.nan)
        if m.kind == "IC":
            if ym in T.index:
                st = str(T.loc[ym, "structure_200"]); w = 400 if "400" in st else 300
                R = (I4 if w == 400 else I3).loc[T.loc[ym, "trade_id"]]; tp = "60%" if w == 400 else "50%"
                base["cw400_pct"] = T.loc[ym, "cw400"]
            else:
                w = 400 if "400" in str(R19.loc[ym, "struct"]) else 300
                R = (J4 if w == 400 else J3).loc[R19.loc[ym, "trade_id"]]; tp = "50%"
                base["cw400_pct"] = R19.loc[ym, "cw400"]
            credit = 180.45 if (ym in T.index and T.loc[ym, "trade_id"] == 45) else R.credit
            rows.append(dict(base, decision=f"{w}-pt iron condor", why="|10-day| <= 2% and 400-pt credit " + (">= 180 pts" if w == 400 else "160-180 pts"),
                             legs=ic_legs(R), back_expiry="", lot=int(R.qty), entry_pts=round(credit, 2), target=tp, stop="100% of credit",
                             exit=D(R.exit_date), exit_reason=R.exit_reason, net_rs=round(m.pnl),
                             note="trade 45: stale 26450 CE print corrected (raw credit 158.55)" if (ym in T.index and T.loc[ym, "trade_id"] == 45) else ""))
        elif m.kind == "skip":
            rows.append(dict(base, decision="no trade", why="5-day filter: 10-day rise > 2.5% and last 5 days <= +1%", net_rs=0))
        elif m.kind == "PCS":
            if m.vix < 15 and m10 > 2:
                x = call_calendar(S.loc[ym]) if ym in S.index else None
                shadow = f"shadow: 20-delta / 200-pt put spread Rs {m.pnl:,.0f}"
                if x is None:
                    rows.append(dict(base, decision="no trade", why=f"condor skipped, VIX {m.vix:.2f} < 15 after a 10-day rise > 2%: call calendar has no price",
                                     net_rs=0, note=shadow))
                else:
                    rows.append(dict(base, decision="call calendar", why=f"condor skipped, VIX {m.vix:.2f} < 15 after a 10-day rise {m10:+.2f}% (group A)",
                                     legs=f"sell {x['fr']:%d-%b-%y} {x['k']} CE @ {x['pf']:.2f}; buy {x['bk']:%d-%b-%y} {x['k']} CE @ {x['pb']:.2f}",
                                     back_expiry=D(x["bk"]), lot=int(x["qty"]), entry_pts=round(-x["debit"], 2), target="+50% of debit",
                                     stop="-100% of debit", exit=D(x["exit"]), exit_reason=x["reason"], net_rs=round(x["net"]),
                                     note=f"max loss = debit Rs {x['debit'] * x['qty']:,.0f}; {shadow}"))
            elif m.vix < 15:
                rows.append(dict(base, decision="no trade", why=f"condor skipped, VIX {m.vix:.2f} < 15 (rule C)", net_rs=0,
                                 note=f"old rule's put spread would have made Rs {m.pnl:,.0f} (shadow)"))
            elif ym in S.index:
                s = S.loc[ym]; r = type("R", (), dict(id=ym, **s.to_dict()))()
                x = run(r, 50, 100, 18, detail=True)
                fr, bk = s.front_expiry.date(), s.back_expiry.date()
                px = [price_at(key(xp, k, o), r.entry_date.date(), C.ENTRY_TIME)[0] for _, xp, k, o in legs_of(r)]
                rows.append(dict(base, decision="double calendar", why=f"condor skipped, VIX {m.vix:.2f} >= 15 (rule C)",
                                 legs=f"sell {fr:%d-%b-%y} {int(s.ce)} CE + {int(s.pe)} PE @ {px[0]:.2f} / {px[1]:.2f}; buy {bk:%d-%b-%y} same strikes @ {px[2]:.2f} / {px[3]:.2f}",
                                 back_expiry=D(bk), lot=int(x["qty"]), entry_pts=round(-x["debit"], 2), target="+50% of debit", stop="-100% of debit",
                                 exit=D(x["exit"]), exit_reason=x["reason"], net_rs=round(x["net"]),
                                 note=(f"strike fallback ({s.note}); " if isinstance(s.note, str) and s.note else "")
                                      + f"sold-month delta CE {s.ce_delta:.2f} / PE {s.pe_delta:.2f}; old rule's put spread Rs {m.pnl:,.0f}"))
            else:
                p = PC.loc[ym] if ym in PC.index else None
                rows.append(dict(base, decision="put spread (DC fallback)", why=f"condor skipped, VIX {m.vix:.2f} >= 15, no fair double-calendar price",
                                 legs="" if p is None else f"sell {int(p.sold_strike)} PE, buy {int(p.bought_strike)} PE",
                                 lot=None if p is None else int(p.lot), entry_pts=None if p is None else round(p.credit_pts, 2),
                                 target="50% of credit", stop="100% of credit", exit="" if p is None else D(p.exit_date),
                                 exit_reason="" if p is None else p.exit_reason, net_rs=round(m.pnl)))
        else:
            rows.append(dict(base, decision="no data", why="no usable Breeze prices", net_rs=0))
    F = pd.DataFrame(rows).sort_values("ym").reset_index(drop=True)
    F.insert(0, "no", range(1, len(F) + 1))
    c = F.net_rs.cumsum()
    F["cumulative_rs"] = c
    F["drawdown_rs"] = c - c.cummax().clip(lower=0)
    tr = F[~F.decision.isin(["no trade", "no data"])].copy()
    tr["kind"] = tr.decision.str.replace(r"^\d+-pt ", "", regex=True)
    tr["year"] = 2000 + tr.ym // 100

    def summ(x):
        cc = x.net_rs.cumsum()
        return pd.Series(dict(trades=len(x), net_rs=x.net_rs.sum(), winners=int((x.net_rs > 0).sum()),
                              worst_rs=x.net_rs.min(), best_rs=x.net_rs.max(),
                              max_dd_rs=float((cc - cc.cummax().clip(lower=0)).min())))
    by_period = pd.concat({p: summ(tr[tr.period == p]) for p in ("2019-20", "2021-26")} | {"2019-26": summ(tr)}, axis=1).T
    by_kind = tr.groupby("decision").apply(summ)
    by_year = tr.groupby("year").apply(summ)[["trades", "net_rs", "winners", "worst_rs"]]
    no_trade = F[F.decision.isin(["no trade", "no data"])].why.str.replace(r"VIX [\d.]+ < 15", "VIX < 15", regex=True).value_counts().rename("months")
    rules = pd.DataFrame({"Rule (adopted rulebook, rule C from 28-Nov-2026, group A call calendar from 1-Dec-2026)": [
        "Entry: Monday 6 weeks before the expiry week, 11:16 (43 DTE for Tuesday expiries; next trading day if a holiday). Evening before: 10-day and 5-day NIFTY moves (NSE official closes) and India VIX close.",
        "1. |10-day move| <= 2% and 400-pt condor credit >= 180 pts -> 400-pt iron condor (~30-delta sold, hedges 400 pts out), target 60% / stop 100% of credit.",
        "2. |10-day move| <= 2% and credit 160-180 pts -> 300-pt iron condor, target 50% / stop 100% of credit.",
        "3. Condor skipped and 10-day rise > +2.5% with last 5 days <= +1% -> no trade.",
        "4. Condor skipped, VIX >= 15 -> double calendar: sell the expiry month's ~30-delta call and put, buy the same strikes in the next monthly expiry; target +50% / stop -100% of the debit. Strikes: nearest 30-delta with far-month bid-ask <= 3% of mid, else a 0.20-0.40-delta strike (usually a round 500/100); none -> 20-delta / 200-pt put spread (target 50% / stop 100% of its credit).",
        "5. Condor skipped, VIX < 15 after a 10-day rise > +2% (group A) -> call calendar: sell the expiry month's ~30-delta call, buy the same strike in the next monthly expiry (same strike search as the double calendar); target +50% / stop -100% of the debit; no fair price -> no trade. The 20-delta / 200-pt put spread is shadow-logged.",
        "6. Condor skipped, VIX < 15, no 10-day rise > +2% -> no trade (the put spread is shadow-logged).",
        "Every trade: one check a day at 15:16 incl. the entry day (stop, then target, then time exit); time exit on the last trading day on/before (front) expiry - 18 days; 1 lot; no adjustment or re-entry.",
        "Guards: pause and review at an account drawdown of Rs 15,000 per lot; re-check widths when NIFTY is 20% from 22,500.",
        "Backtest notes: 1 lot at each expiry's lot size, approximate costs, no slippage; drawdown in month order. 2019-20 condors used a 50% target. Apr-2026 cycle not in the condor backtest. Thresholds chosen on this data - an upper estimate."]})
    with pd.ExcelWriter(OUT) as w:
        rules.to_excel(w, sheet_name="Rules", index=False)
        F.drop(columns=["ym"]).to_excel(w, sheet_name="All months 2019-26", index=False)
        tr.drop(columns=["ym", "kind", "year"]).to_excel(w, sheet_name="Trades only", index=False)
        by_period.to_excel(w, sheet_name="Summary", startrow=0)
        by_kind.to_excel(w, sheet_name="Summary", startrow=len(by_period) + 3)
        no_trade.to_frame().to_excel(w, sheet_name="Summary", startrow=len(by_period) + len(by_kind) + 6)
        by_year.to_excel(w, sheet_name="By expiry year")
    print(by_period.to_string()); print(by_kind.to_string()); print(by_year.to_string()); print(no_trade.to_string())
    print(f"saved {OUT}")


if __name__ == "__main__":
    main()
