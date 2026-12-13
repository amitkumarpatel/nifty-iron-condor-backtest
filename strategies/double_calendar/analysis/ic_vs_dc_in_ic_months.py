"""Iron condor vs double calendar, trade by trade, in the months the rulebook trades the CONDOR (2021-26, user request 11-Dec-2026).

Condor = the rulebook's condor trades (variant 3: 400-pt TP 60% when the 400-pt credit >= 180 pts, 300-pt TP 50% at 160-180 pts, SL 100%,
18 DTE; output/iron_condor/combined_ic_plus_put20_spread.xlsx, incl. the trade 38/45 corrections and the lot fix). Daily 15:16 marks from the
engine's Daily_MTM sheets (IC_backtest_h400_tp60_nofilter_lotfix / IC_backtest_h300_nofilter_lotfix).
Double calendar = rule C's DC in the SAME months: same Monday 11:16 entry (43 DTE), sell the front-month ~30-delta CE + PE, buy the same
strikes in the next monthly expiry, TP +50% / SL -100% of the debit, one 15:16 check incl. the entry day, time exit 18 DTE, 1 lot;
VIX-centred strikes with the fallback (strike set dc30_w6_fbv; Sep-2026 in dc30_w6_fbv_2609, picked the same way). For contrast: rule C's own DC trades (condor skipped, VIX >= 15).

Two price rules:
  booked       = the engines' rule: close of the candle labelled 11:16 / 15:16 (Breeze writes a candle every minute, also with zero volume,
                 so a contract that has not traded for hours still shows an 'exact' price).
  volume-aware = if the contract has not traded in the 15 minutes up to the check, use its nearest REAL trade (volume > 0) that day,
                 before or after; if it did not trade at all that day, keep the carried price (flagged). Applied to every leg of both
                 structures, entry and every 15:16 check (the condor re-run through its own engine; trade 45 keeps its manual correction).
Drawdowns: closed trades in month order (the rulebook convention) and daily-marked (open trade marked at each 15:16 check, its costs
charged up front).
Run from the repo root:  python strategies/double_calendar/analysis/ic_vs_dc_in_ic_months.py
Writes output/double_calendar/IC_vs_DC_in_IC_months_2021_2026.xlsx
"""
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from functools import lru_cache

sys.path.insert(0, os.getcwd())
import numpy as np
import pandas as pd

import shared.pricing as SP
from shared.calendar import cache_file, contract_key

OUT = "output/double_calendar/IC_vs_DC_in_IC_months_2021_2026.xlsx"
FRESH_MIN = 15
RULE_C = "output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx"
REP = {400: ("60", "output/iron_condor/IC_backtest_h400_tp60_nofilter_lotfix.xlsx"),
       300: ("50", "output/iron_condor/IC_backtest_h300_nofilter_lotfix.xlsx")}
ORIG_PRICE_AT = SP.price_at


@lru_cache(maxsize=None)
def _raw(key, day):
    f = cache_file(key, day)
    if not f.exists():
        return None
    df = pd.read_csv(f)
    if not len(df):
        return None
    df["t"] = pd.to_datetime(df.datetime.str[:16])
    return df[["t", "close", "volume"]]


def last_trade_age(key, day, hhmm):
    """Minutes since the last candle with volume > 0 at or before hh:mm that day (None = no trade before hh:mm that day)."""
    df = _raw(key, day)
    if df is None:
        return None
    tgt = datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time())
    b = df[(df.volume > 0) & (df.t <= tgt)]
    return None if not len(b) else int((tgt - b.t.iloc[-1]).total_seconds() // 60)


def vol_price_at(key, day, hhmm):
    """Volume-aware price: the booked price if the contract traded within FRESH_MIN minutes up to hh:mm, else its nearest real trade
    that day (either side); no trade that day -> the booked (carried) price."""
    p = ORIG_PRICE_AT(key, day, hhmm)
    df = _raw(key, day)
    if p[0] is None or df is None:
        return p
    tgt = datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time())
    tr = df[df.volume > 0]
    if not len(tr):
        return p
    b = tr[tr.t <= tgt]
    if len(b) and tgt - b.t.iloc[-1] <= timedelta(minutes=FRESH_MIN):
        return float(b.close.iloc[-1]), p[1], int((tgt - b.t.iloc[-1]).total_seconds() // 60)
    i = (tr.t - tgt).abs().idxmin()
    return float(tr.close[i]), p[1], int((tgt - tr.t[i]).total_seconds() // 60)


def ic_rerun(width, ids, out):
    """Condor engine re-run with the volume-aware price rule (separate process: the config reads its settings at import)."""
    tp = REP[width][0]
    sys.argv = ["backtest.py", "--hedge", str(width), "--tp", tp, "--filter", "off", "--trades", *map(str, ids), "--out", out]
    from strategies.iron_condor.cli import preset
    preset("IC_backtest")
    import strategies.iron_condor.engine as E
    E.price_at = vol_price_at
    E.main()


def dd(x):
    c = pd.Series(list(x), dtype=float).cumsum()
    return float((c - c.cummax().clip(lower=0)).min()) if len(c) else 0.0


def daily_dd(items):
    """items: [(net, cost, [(day, gross mark)])] in order -> max drawdown of the daily-marked equity (open trade marked, costs up front)."""
    eq, closed = [], 0.0
    for net, cost, path in items:
        eq += [closed + g - cost for _, g in path]
        closed += net
        eq.append(closed)
    s = pd.Series(eq, dtype=float)
    return float((s - s.cummax().clip(lower=0)).min()) if len(s) else 0.0


def stats(name, nets, items):
    n = pd.Series(list(nets), dtype=float)
    win, loss = n[n > 0], n[n <= 0]
    return dict(structure=name, trades=len(n), net_rs=round(n.sum()), winners=len(win), losers=len(loss),
                avg_win_rs=round(win.mean()) if len(win) else 0, avg_loss_rs=round(loss.mean()) if len(loss) else 0,
                worst_trade_rs=round(n.min()), best_trade_rs=round(n.max()), max_dd_closed_rs=round(dd(n)),
                max_dd_daily_marked_rs=round(daily_dd(items)) if items is not None else None,
                profit_factor=round(win.sum() / -loss.sum(), 2) if loss.sum() < 0 else None)


def main():
    from strategies.double_calendar import config as C
    import strategies.double_calendar.engine as DE
    VIX = pd.read_csv("data/shared/india_vix_daily.csv", parse_dates=["date"]).set_index("date").close
    ND = pd.read_csv("data/shared/nifty_daily.csv", parse_dates=["date"]).set_index("date").close

    T = pd.read_excel("output/iron_condor/combined_ic_plus_put20_spread.xlsx", "Trades")
    T = T[T.structure_200.str.startswith("IC") & (T.in_totals == "yes")].copy()
    ref = pd.read_csv("data/iron_condor/reference/ic_reference_trades.csv", parse_dates=["expiry"])[["trade_id", "expiry"]]
    T = T.merge(ref, on="trade_id")
    T["ym"] = T.expiry.dt.strftime("%y%m").astype(int)
    T["width"] = np.where(T.structure_200.str.contains("400"), 400, 300)
    T = T.sort_values("ym").reset_index(drop=True)
    S = pd.concat([pd.read_csv(C.STRIKE_SETS_DIR / f"strikes_{n}.csv", parse_dates=["entry_date", "front_expiry", "back_expiry"])
                   for n in ("dc30_w6_fbv_2019_2020", "dc30_w6_fbv", "dc30_w6_fbv_2609")
                   if (C.STRIKE_SETS_DIR / f"strikes_{n}.csv").exists()]).set_index("id")   # 2609 = Sep-2026, downloaded 11-Dec-2026

    # ---- condor: booked (engine reports) and volume-aware (engine re-run) ----
    IC = {}
    tmp = tempfile.mkdtemp()
    for w in (400, 300):
        IC["booked", w] = (pd.read_excel(REP[w][1], "Trades").set_index("trade_id"), pd.read_excel(REP[w][1], "Daily_MTM"))
        out = os.path.join(tmp, f"ic_vol_{w}.xlsx")
        ids = T[T.width == w].trade_id.tolist()
        subprocess.run([sys.executable, __file__, "--ic-run", str(w), out, *map(str, ids)], check=True, capture_output=True)
        IC["vol", w] = (pd.read_excel(out, "Trades").set_index("trade_id"), pd.read_excel(out, "Daily_MTM"))

    def ic_trade(t, rule):
        R, DM = IC[rule, t.width][0].loc[t.trade_id], IC[rule, t.width][1]
        m = DM[DM.trade_id == t.trade_id]
        if t.trade_id == 45:                      # manual correction of the stale 26450 CE (29-Oct-2026) - same in both rules
            R, m = IC["booked", 400][0].loc[45], IC["booked", 400][1][IC["booked", 400][1].trade_id == 45]
            credit, net = 180.45, t.pnl_200
        else:
            credit = R.credit
            net = t.pnl_200 if rule == "booked" else R.net_pnl
        q = int(R.qty)
        path = [(d.date(), (credit - v) * q) for d, v in zip(pd.to_datetime(m.day), m.value) if pd.notna(v)]
        cost = (credit - R.exit_value) * q - net if rule == "booked" or t.trade_id == 45 else R.costs
        return dict(R=R, credit=credit, net=net, cost=cost, q=q, path=path)

    # ---- double calendar runs ----
    def dc_trade(ym, rule):
        if ym not in S.index:
            return None
        s = S.loc[ym]
        r = type("R", (), dict(id=ym, **s.to_dict()))()
        DE.price_at = ORIG_PRICE_AT if rule == "booked" else vol_price_at
        x = DE.run(r, 50, 100, 18, detail=True)
        DE.price_at = ORIG_PRICE_AT
        if x is None:
            return None
        e = r.entry_date.date()
        legs = DE.legs_of(r)
        x["px"] = [ORIG_PRICE_AT(DE.key(xp, k, o), e, C.ENTRY_TIME)[0] for _, xp, k, o in legs]
        x["age"] = [last_trade_age(DE.key(xp, k, o), e, C.ENTRY_TIME) for _, xp, k, o in legs]
        x["s"] = s
        x["path2"] = [(d, g) for d, g, _ in x["path"]]
        return x

    def age_txt(a):
        return "no trade yet" if a is None else f"{a} min"

    rows = []
    for _, t in T.iterrows():
        b, v = ic_trade(t, "booked"), ic_trade(t, "vol")
        R = b["R"]
        e = pd.Timestamp(t.entry)
        ex = pd.Timestamp(t.expiry).date()
        ic_age = [last_trade_age(contract_key(str(ex), int(k), o), e.date(), "11:16")
                  for k, o in ((R.SCE_strike, "CE"), (R.BCE_strike, "CE"), (R.SPE_strike, "PE"), (R.BPE_strike, "PE"))]
        maxloss = (t.width - b["credit"]) * b["q"] + b["cost"]
        row = dict(trade=int(t.trade_id), expiry_month=t.expiry.strftime("%b-%Y"), entry=e.strftime("%d-%b-%y"),
                   vix_entry=round(float(VIX[VIX.index < e].iloc[-1]), 2), move_10d_pct=t.move,
                   ic_structure=f"IC {t.width}-pt", lot=b["q"],
                   ic_legs=f"{int(R.SCE_strike)}/{int(R.BCE_strike)} CE, {int(R.SPE_strike)}/{int(R.BPE_strike)} PE",
                   ic_credit_pts=round(b["credit"], 2), ic_max_loss_rs=round(maxloss),
                   ic_exit=pd.Timestamp(R.exit_date).strftime("%d-%b-%y"), ic_reason=R.exit_reason, ic_net_rs=round(b["net"]),
                   ic_worst_mark_rs=round(min(g for _, g in b["path"]) - b["cost"]),
                   ic_entry_staleness=", ".join(f"{n} {age_txt(a)}" for n, a in zip(("sCE", "bCE", "sPE", "bPE"), ic_age)
                                                if a is None or a > FRESH_MIN),
                   ic_net_volaware_rs=round(v["net"]), ic_reason_volaware=v["R"].exit_reason)
        row["_ic"] = (b, v)
        x, y = dc_trade(int(t.ym), "booked"), dc_trade(int(t.ym), "vol")
        if x is None:
            row["dc_note"] = "no double-calendar price"
        else:
            s = x["s"]
            n0, n1 = ND.get(pd.Timestamp(x["entry"])), ND.get(pd.Timestamp(x["exit"]))
            row.update(dc_legs=f"{int(s.ce)} CE / {int(s.pe)} PE: sell {s.front_expiry:%b}, buy {s.back_expiry:%b}",
                       dc_entry_px=f"front {x['px'][0]:.1f} / {x['px'][1]:.1f}, back {x['px'][2]:.1f} / {x['px'][3]:.1f}",
                       dc_debit_pts=round(x["debit"], 2), dc_debit_rs=round(x["debit"] * x["qty"]),
                       dc_exit=x["exit"].strftime("%d-%b-%y"), dc_reason=x["reason"], dc_net_rs=round(x["net"]),
                       dc_worst_mark_rs=round(min(g for _, g in x["path2"]) - x["cost"]),
                       dc_worst_pct_of_debit=round(100 * (min(g for _, g in x["path2"]) - x["cost"]) / (x["debit"] * x["qty"]), 1),
                       dc_entry_staleness=", ".join(f"{n} {age_txt(a)}" for n, a in zip(("front CE", "front PE", "back CE", "back PE"), x["age"])
                                                    if a is None or a > FRESH_MIN),
                       dc_net_volaware_rs=round(y["net"]) if y else None, dc_reason_volaware=y["reason"] if y else None,
                       nifty_move_entry_to_dc_exit_pct=round((n1 / n0 - 1) * 100, 2) if n0 and n1 else None,
                       better=("IC" if b["net"] > x["net"] else "DC"), dc_minus_ic_rs=round(x["net"] - b["net"]),
                       dc_note=(f"strike fallback ({s.note})" if isinstance(s.note, str) and s.note else ""))
            row["_dc"] = (x, y)
        rows.append(row)

    F = pd.DataFrame(rows)
    both = F[F.dc_net_rs.notna()]

    def items(sub, which, rule):
        k = 0 if rule == "booked" else 1
        out = []
        for _, r in sub.iterrows():
            z = r["_ic" if which == "IC" else "_dc"][k]
            if which == "IC":
                out.append((z["net"], z["cost"], z["path"]))
            else:
                out.append((z["net"], z["cost"], z["path2"]))
        return out

    blocks = []
    for rule, icn, dcn in (("booked", "ic_net_rs", "dc_net_rs"), ("volume-aware", "ic_net_volaware_rs", "dc_net_volaware_rs")):
        rk = "booked" if rule == "booked" else "vol"
        L = [stats(f"[{rule}] IC, all {len(F)} condor months", F[icn], items(F, "IC", rk)),
             stats(f"[{rule}] IC, the {len(both)} months with a DC price", both[icn], items(both, "IC", rk)),
             stats(f"[{rule}] DC, the same {len(both)} months", both[dcn], items(both, "DC", rk))]
        for lab, cond in (("VIX < 15", both.vix_entry < 15), ("VIX >= 15", both.vix_entry >= 15)):
            sub = both[cond]
            L += [stats(f"[{rule}] IC, {lab} ({len(sub)} months)", sub[icn], items(sub, "IC", rk)),
                  stats(f"[{rule}] DC, {lab} ({len(sub)} months)", sub[dcn], items(sub, "DC", rk))]
        for lab in ("IC 400-pt", "IC 300-pt"):
            sub = both[both.ic_structure == lab]
            L += [stats(f"[{rule}] IC, {lab} months ({len(sub)})", sub[icn], items(sub, "IC", rk)),
                  stats(f"[{rule}] DC, {lab} months ({len(sub)})", sub[dcn], items(sub, "DC", rk))]
        blocks += L

    # ---- rule C's own DC trades (condor skipped, VIX >= 15), both price rules ----
    rc = pd.read_excel(RULE_C, "Trades only")
    rc = rc[rc.decision == "double calendar"].copy()
    rc["ym"] = pd.to_datetime(rc.expiry_month, format="%b-%Y").dt.strftime("%y%m").astype(int)
    RC = []
    for _, r in rc.iterrows():
        x, y = dc_trade(int(r.ym), "booked"), dc_trade(int(r.ym), "vol")
        RC.append(dict(expiry_month=r.expiry_month, period=r.period, entry=r.entry, vix_entry=r.vix, legs=r.legs,
                       dc_debit_rs=round(x["debit"] * x["qty"]), dc_net_rs=round(x["net"]), dc_reason=x["reason"],
                       dc_worst_mark_rs=round(min(g for _, g in x["path2"]) - x["cost"]),
                       dc_worst_pct_of_debit=round(100 * (min(g for _, g in x["path2"]) - x["cost"]) / (x["debit"] * x["qty"]), 1),
                       dc_entry_staleness=", ".join(f"{n} {age_txt(a)}" for n, a in zip(("front CE", "front PE", "back CE", "back PE"), x["age"])
                                                    if a is None or a > FRESH_MIN),
                       dc_net_volaware_rs=round(y["net"]), dc_reason_volaware=y["reason"],
                       rulebook_net_rs=r.net_rs, _x=(x, y)))
    RC = pd.DataFrame(RC)
    for per in ("2021-26", "2019-26"):
        sub = RC if per == "2019-26" else RC[RC.period == "2021-26"]
        blocks += [stats(f"[booked] DC where the rulebook uses it (condor skipped, VIX >= 15), {per}", sub.dc_net_rs,
                         [(z[0]["net"], z[0]["cost"], z[0]["path2"]) for z in sub._x]),
                   stats(f"[volume-aware] DC where the rulebook uses it, {per}", sub.dc_net_volaware_rs,
                         [(z[1]["net"], z[1]["cost"], z[1]["path2"]) for z in sub._x])]
    summ = pd.DataFrame(blocks)

    B = both.assign(year=both.expiry_month.str[-4:])
    by_year = B.groupby("year").agg(months=("trade", "size"), ic_net_rs=("ic_net_rs", "sum"), dc_net_rs=("dc_net_rs", "sum"),
                                    ic_worst_rs=("ic_net_rs", "min"), dc_worst_rs=("dc_net_rs", "min"),
                                    ic_volaware_rs=("ic_net_volaware_rs", "sum"), dc_volaware_rs=("dc_net_volaware_rs", "sum")).round(0)
    cross = pd.crosstab(np.where(both.ic_net_rs > 0, "IC won", "IC lost"), np.where(both.dc_net_rs > 0, "DC won", "DC lost"))
    cols = ["trade", "expiry_month", "vix_entry", "nifty_move_entry_to_dc_exit_pct", "ic_structure", "ic_net_rs", "ic_worst_mark_rs",
            "dc_net_rs", "dc_net_volaware_rs", "dc_worst_mark_rs", "dc_worst_pct_of_debit", "dc_reason", "dc_entry_staleness"]
    worst = pd.concat([both.nsmallest(8, "dc_net_rs").assign(list="8 worst DC months")[["list"] + cols],
                       both.nsmallest(8, "ic_net_rs").assign(list="8 worst IC months")[["list"] + cols]])
    readme = pd.DataFrame({"Iron condor vs double calendar in the condor months, 2021-26 (11-Dec-2026)": [
        "Months = the 37 months the rulebook trades the iron condor (|10-day move| <= 2% and 400-pt credit >= 160 pts).",
        "IC = the rulebook's condor in that month (400-pt TP 60% or 300-pt TP 50%, SL 100% of credit, 18-DTE time exit), net after approximate costs.",
        "DC = rule C's double calendar in the SAME month: same Monday 11:16 entry (43 DTE), sell the expiry month's ~30-delta call + put, buy the same strikes in the next monthly expiry, TP +50% / SL -100% of the debit, one 15:16 check incl. the entry day, 18-DTE time exit, 1 lot (VIX-centred strikes, strike set dc30_w6_fbv).",
        "Sep-2026 (trade 67, the condor's worst trade -Rs 5,523): DC strikes and candles downloaded 11-Dec-2026 (strike set dc30_w6_fbv_2609, 24 Breeze calls).",
        "worst_mark = lowest 15:16 mark during the trade, after costs. Max drawdown: closed trades in month order, and daily-marked (open trade marked at every 15:16 check).",
        "IC max loss is capped: (width - credit) x lot + costs. The DC's debit is NOT a cap: a calendar can lose more than its debit when one side goes deep in the money (Mar-2026: -Rs 18,583 on a Rs 16.8k debit).",
        f"PRICE CHECK: Breeze writes a candle every minute even with zero volume, so the engines' 'exact' 11:16 / 15:16 price can be hours old. entry_staleness lists legs that had not traded in the {FRESH_MIN} minutes up to 11:16 ('no trade yet' = none that day before 11:16). The far month of the DC is the thin leg.",
        f"[volume-aware] lines re-price every leg of both structures at its nearest real trade that day when the booked price is more than {FRESH_MIN} minutes old (no trade all day -> booked price kept). Trade 45 keeps its manual correction.",
        "No slippage. Both structures have 4 legs = 8 fills per trade; the far month's bid-ask is wider."]})
    with pd.ExcelWriter(OUT) as w:
        readme.to_excel(w, sheet_name="Read me", index=False)
        summ.to_excel(w, sheet_name="Summary", index=False)
        F.drop(columns=["_ic", "_dc"], errors="ignore").to_excel(w, sheet_name="Trade by trade", index=False)
        by_year.to_excel(w, sheet_name="By year")
        cross.to_excel(w, sheet_name="Win-loss crosstab")
        worst.to_excel(w, sheet_name="Worst months", index=False)
        RC.drop(columns=["_x"]).to_excel(w, sheet_name="Rule C DC trades", index=False)
    pd.set_option("display.width", 260)
    print(summ.to_string(index=False))
    print(F[["trade", "expiry_month", "vix_entry", "ic_structure", "ic_net_rs", "ic_net_volaware_rs", "ic_worst_mark_rs", "dc_debit_rs",
             "dc_net_rs", "dc_net_volaware_rs", "dc_worst_mark_rs", "dc_reason", "nifty_move_entry_to_dc_exit_pct", "dc_entry_staleness",
             "ic_entry_staleness"]].to_string(index=False))
    print(by_year.to_string()); print(cross.to_string())
    print(RC.drop(columns=["_x", "legs"]).to_string(index=False))
    print("corr IC vs DC", round(both.ic_net_rs.corr(both.dc_net_rs), 2))
    print(f"saved {OUT}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--ic-run":
        ic_rerun(int(sys.argv[2]), [int(i) for i in sys.argv[4:]], sys.argv[3])
    else:
        main()
