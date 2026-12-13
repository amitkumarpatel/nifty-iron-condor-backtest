"""Weekly IC exp_exp: let legs EXPIRE on expiry day instead of closing them (user idea, 11-Dec-2026: saves exit orders and their costs).

Same trades as output/weekly_ic/WIC_exp_exp.xlsx, minute paths capped at width (intraday_stop.paths), same TP/SL grid as tp_sl_study.py.
Only trades that reach the TIME exit on expiry day change; a target or stop before that still closes all four legs with orders.
For those expiry-day time exits each leg is valued four ways:
  close     – engine as reported: all 4 legs bought / sold back at 15:16, costs as the engine (exit costs at ENTRY prices).
  close_px  – all 4 legs closed at 15:16, exit costs at the real 15:16 prices (the fair baseline for the next two).
  otm_exp   – legs out of the money at NSE's official close expire at 0 with no order; in-the-money legs are closed at 15:16 with an order.
  settle    – no exit order at all: OTM legs expire at 0, ITM legs are cash-settled at intrinsic value from the official close;
              STT 0.125% of intrinsic value on a long ITM leg (exercise STT), nothing on a short one.
Settlement risk is real: a leg OTM at 15:16 can finish ITM at the close (official close = last-30-minute average); that is in the numbers.
Entry costs always at entry prices (engine rule).

Run:  python strategies/weekly_ic/analysis/expiry_settle.py  -> output/weekly_ic/WIC_exp_exp_expiry_settle.xlsx"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shared.pricing import order_costs, price_at  # noqa: E402
from strategies.weekly_ic import config as C  # noqa: E402
from strategies.weekly_ic.analysis import intraday_stop as IS  # noqa: E402
from strategies.weekly_ic.analysis.tp_sl_study import BIG, MODES, SLS, TPS  # noqa: E402
from strategies.weekly_ic.report import stats  # noqa: E402

TIMING = "exp_exp"
STT_EXERCISE_PCT = 0.125


def legs_of(t):
    exp = pd.Timestamp(t.expiry).strftime("%Y-%m-%d")
    return [("SELL", "CE", t.sell_ce, IS.key(exp, t.sell_ce, "CE")), ("BUY", "CE", t.buy_ce, IS.key(exp, t.buy_ce, "CE")),
            ("SELL", "PE", t.sell_pe, IS.key(exp, t.sell_pe, "PE")), ("BUY", "PE", t.buy_pe, IS.key(exp, t.buy_pe, "PE"))]


def expiry_info(t, closes):
    """Per leg: entry price, 15:16 price on expiry day, intrinsic at the official close; and the three cost versions."""
    ent, exp = pd.Timestamp(t.entry).date(), pd.Timestamp(t.expiry).date()
    spot = closes.get(pd.Timestamp(exp))
    rows = []
    for side, opt, k, key in legs_of(t):
        p0 = price_at(key, ent, C.ENTRY_TIME)[0]
        p1 = price_at(key, exp, "15:16")[0]
        intr = max(0.0, (spot - k) if opt == "CE" else (k - spot))
        rows.append(dict(side=side, opt=opt, k=k, p0=p0, p1=p1, intr=intr))
    q = t.qty
    entry_cost = order_costs([(r["side"], r["p0"]) for r in rows], q, True)
    close_px_cost = entry_cost + order_costs([(r["side"], r["p1"]) for r in rows], q, False)
    itm = [r for r in rows if r["intr"] > 0]
    otm_cost = entry_cost + (order_costs([(r["side"], r["p1"]) for r in itm], q, False) if itm else 0.0)
    settle_cost = entry_cost + sum(r["intr"] * q * STT_EXERCISE_PCT / 100 for r in itm if r["side"] == "BUY")
    sgn = {"SELL": 1, "BUY": -1}   # P&L change when a leg's exit value drops from p1 to v: short gains (p1 - v), long loses
    d_otm = sum(sgn[r["side"]] * (r["p1"] - 0.0) for r in rows if r["intr"] == 0)
    d_settle = sum(sgn[r["side"]] * (r["p1"] - r["intr"]) for r in rows)
    return dict(spot_close=spot, n_otm=sum(r["intr"] == 0 for r in rows), close_px_cost=close_px_cost, otm_cost=otm_cost,
                settle_cost=settle_cost, d_otm=d_otm, d_settle=d_settle)


def main():
    IS.CAP = True
    closes = pd.read_csv(Path(__file__).resolve().parents[3] / "data/shared/nifty_daily.csv", parse_dates=["date"]).set_index("date")["close"]
    base = C.OUTPUT_DIR / f"WIC_{TIMING}.xlsx"
    summ, keep = [], {}
    for w in C.HEDGE_WIDTHS:
        B = pd.read_excel(base, f"Trades_h{w}").dropna(subset=["net"])
        cache = {t.trade_id: IS.paths(t) for t in B.itertuples()}
        info = {t.trade_id: expiry_info(t, closes) for t in B.itertuples()}
        print(f"h{w}: paths ready", flush=True)
        for mode, every in MODES.items():
            for tp in TPS:
                for sl in SLS:
                    out = []
                    for t in B.itertuples():
                        d, why, pnl, tm = IS.simulate(t, cache[t.trade_id], every, sl if sl else BIG, "intraday" if every else "close",
                                                      tp_pct=tp if tp else BIG)
                        on_exp = why == "TIME" and pd.Timestamp(d).date() == pd.Timestamp(t.expiry).date()
                        i = info[t.trade_id]
                        r = dict(trade_id=t.trade_id, entry=t.entry, exit=d, reason=why, credit=t.credit, cw_pct=t.cw_pct,
                                 max_loss_rs=t.max_loss_rs, note=t.note, slip_rs=t.slip_rs, expiry_exit=on_exp, n_otm=i["n_otm"] if on_exp else None)
                        g = pnl * t.qty
                        r["net_close"] = g - t.cost
                        r["net_close_px"] = g - (i["close_px_cost"] if on_exp else t.cost)
                        r["net_otm_exp"] = (g + i["d_otm"] * t.qty - i["otm_cost"]) if on_exp else g - t.cost
                        r["net_settle"] = (g + i["d_settle"] * t.qty - i["settle_cost"]) if on_exp else g - t.cost
                        out.append(r)
                    df = pd.DataFrame(out)
                    row = dict(width=w, check=mode, tp=tp or "none", sl=sl or "none", n=len(df), expiry_exits=int(df.expiry_exit.sum()))
                    yr = pd.to_datetime(df.exit).dt.year
                    for v in ("close", "close_px", "otm_exp", "settle"):
                        st = stats(df.assign(net=df[f"net_{v}"], gross=df[f"net_{v}"], cost=0))
                        row[f"net_{v}"] = int(round(df[f"net_{v}"].sum()))
                        if v in ("close", "settle"):
                            row[f"dd_{v}"], row[f"worst_{v}"], row[f"PF_{v}"] = st["max_dd"], st["worst"], st["PF"]
                    row["settle_2021_23"] = int(df.net_settle[yr <= 2023].sum())
                    row["settle_2024_26"] = int(df.net_settle[yr >= 2024].sum())
                    row["settle_minus_close_px"] = row["net_settle"] - row["net_close_px"]
                    row["settle_slip05"] = int(round(df.net_settle.sum() - (df.slip_rs * (1 - df.expiry_exit * 0.5)).sum()))
                    summ.append(row)
                    if (mode, tp, sl) in (("15:16", 50, 100), ("15:16", None, None), ("15:16", None, 100), ("15 min", None, 150)):
                        keep[(w, mode, tp, sl)] = df
    S = pd.DataFrame(summ)
    out = C.OUTPUT_DIR / f"WIC_{TIMING}_expiry_settle.xlsx"
    with pd.ExcelWriter(out) as xw:
        S.sort_values(["width", "check", "net_settle"], ascending=[True, True, False]).to_excel(xw, sheet_name="Grid", index=False)
        for (w, m, tp, sl), df in keep.items():
            df.round(0).to_excel(xw, sheet_name=f"h{w} {m.replace(':', '')} tp{tp or 'none'} sl{sl or 'none'}"[:31], index=False)
        pd.DataFrame({"note": [__doc__]}).to_excel(xw, sheet_name="Notes", index=False)
    pd.set_option("display.width", 250)
    cols = ["tp", "sl", "expiry_exits", "net_close", "net_close_px", "net_otm_exp", "net_settle", "dd_settle", "worst_settle", "PF_settle",
            "settle_2021_23", "settle_2024_26", "settle_slip05"]
    for (w, m), g in S.groupby(["width", "check"]):
        print(f"\n== h{w} check {m}: top 8 by net_settle")
        print(g.sort_values("net_settle", ascending=False).head(8)[cols].to_string(index=False))
    print(f"\nruns {len(S)}; settle > 0: {(S.net_settle > 0).sum()}; both periods > 0: {((S.settle_2021_23 > 0) & (S.settle_2024_26 > 0)).sum()}")
    print("->", out)


if __name__ == "__main__":
    main()
