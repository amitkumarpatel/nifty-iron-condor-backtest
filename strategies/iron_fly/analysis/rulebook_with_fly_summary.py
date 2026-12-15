"""Current rulebook vs the same rulebook with the iron fly in place of the 300-pt condor trades, 2021-26 and 2019-26.

Current rulebook = the adopted trade list (output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx: 400-pt / 300-pt condor,
double calendar, call calendar, put spread as the DC fallback, no trade). Fly = Monday 11:16, round-100 strike nearest NIFTY, 700-pt wings,
target 20% of the net credit, no stop, 18-DTE time exit (strategies/iron_fly), swapped in for every 300-pt condor month.
1 lot, after charges, no slippage unless stated; periods by entry year (the Dec-2020 entry belongs to 2019-20, as in the rulebook file);
drawdown on closed trades in exit order. Slippage 0.5 pt per leg per fill: 8 fills for condors / fly / double calendar, 4 for the
call calendar and the put spread.
Run:  python strategies/iron_fly/analysis/rulebook_with_fly_summary.py   -> output/iron_fly/rulebook_current_vs_fly_2019_2026.xlsx"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis.fly_condor_combination import dd, months  # noqa: E402

CAPITAL = 150_000          # Rs per lot (user, 18-Nov-2026: Rs 1L pledged + Rs 50k cash)
PERIODS = (("2021-26", 2021, 2026), ("2019-26", 2019, 2026), ("2019-20", 2019, 2020))


def fills(decision, fly):
    return 8 if fly else 4 if ("call calendar" in decision or "put spread" in decision) else 8


def series(m, swap):
    """Traded months in exit order: structure, net, lot, exit; swap=True puts the fly in the 300-pt condor months."""
    thin = (m.tier == "thin") & m.fly.notna()
    use = m.rb.notna() | (thin & swap)
    fly = thin & swap
    d = pd.DataFrame(dict(entry=m.entry, expiry=m.expiry_month, year=m.year, structure=np.where(fly, "iron fly (700, TP 20%)", m.decision),
                          net=np.where(fly, m.fly, m.rb), exit=m.fly_exit.where(fly, m.rb_exit), lot=m.fly_lot.where(fly, m.lot), fly=fly))[use]
    d["fills"] = [fills(s, f) for s, f in zip(d.structure, d.fly)]
    return d.dropna(subset=["net", "exit"]).sort_values("exit").reset_index(drop=True)


def stats(d, name, period, a, b):
    x = d[d.year.between(a, b)]
    s = x.net
    loss = -s[s < 0].sum()
    yrs = (x.exit.max() - pd.Timestamp(x.entry.min())).days / 365.25
    worst_i = s.idxmin()
    slip = (0.5 * x.fills * x.lot).sum()
    return {"version": name, "period": period, "trades": len(x), "of which fly": int(x.fly.sum()), "net Rs": round(s.sum()),
            "max drawdown Rs": round(dd(s)), "worst trade Rs": round(s.min()), "worst trade": f"{x.structure[worst_i]}, {x.expiry[worst_i]}",
            "won": int((s > 0).sum()), "lost": int((s <= 0).sum()), "win %": round((s > 0).mean() * 100),
            "profit factor": round(s[s > 0].sum() / loss, 2) if loss else np.inf,
            "losing entry years": int((x.groupby("year").net.sum() < 0).sum()), "net with 0.5-pt slippage Rs": round(s.sum() - slip),
            "years": round(yrs, 2), "Rs per year": round(s.sum() / yrs), "% a year on Rs 1.5L": round(s.sum() / yrs / CAPITAL * 100, 1),
            "net / max drawdown": round(s.sum() / -dd(s), 1) if dd(s) else np.inf}


def main():
    pd.set_option("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 40)
    m = months(20, None, "credit", 18)
    cur, fly = series(m, False), series(m, True)
    thin = m[(m.tier == "thin")]
    assert thin.fly.notna().all(), "a 300-pt month has no fly price"
    S = pd.DataFrame([stats(d, n, p, a, b) for p, a, b in PERIODS for n, d in (("current rules", cur), ("fly in place of 300-pt condor", fly))])
    print(S.drop(columns=["years"]).to_string(index=False))
    # by entry year
    Y = pd.DataFrame({"current rules": cur.groupby("year").net.sum(), "with the fly": fly.groupby("year").net.sum()}).round()
    Y["difference"] = Y["with the fly"] - Y["current rules"]
    Y.loc["2021-26"] = Y.loc[2021:2026].sum()
    Y.loc["2019-26"] = Y.loc[[y for y in Y.index if isinstance(y, (int, np.integer))]].sum()
    print("\nby entry year\n", Y.to_string())
    # by structure (2019-26 and 2021-26)
    rows = []
    for p, a, b in PERIODS[:2]:
        for n, d in (("current rules", cur), ("fly in place of 300-pt condor", fly)):
            x = d[d.year.between(a, b)]
            for s_, g in x.groupby("structure"):
                rows.append(dict(period=p, version=n, structure=s_, trades=len(g), won=int((g.net > 0).sum()), lost=int((g.net <= 0).sum()),
                                 net=round(g.net.sum()), worst=round(g.net.min())))
    B = pd.DataFrame(rows)
    print("\nby structure\n", B.to_string(index=False))
    # the swapped months
    T = thin[["entry", "expiry_month", "trade_id", "vix", "move_10d_pct", "rb", "fly", "why", "worst_mark", "max_loss", "fly_lot"]].copy()
    T.columns = ["entry", "expiry", "trade_id", "VIX", "10-day move %", "300-pt condor Rs", "fly Rs", "fly exit", "fly worst open mark Rs",
                 "fly max loss (pts)", "lot"]
    T["fly minus condor Rs"] = T["fly Rs"] - T["300-pt condor Rs"]
    T["fly max loss Rs"] = (T["fly max loss (pts)"] * T["lot"]).round()
    T = T.sort_values("entry").round(2)
    print("\nswapped months: condor", round(T["300-pt condor Rs"].sum()), "fly", round(T["fly Rs"].sum()),
          "| fly better in", int((T["fly minus condor Rs"] > 0).sum()), "of", len(T))
    # drawdown episodes: where each version's max drawdown sits
    for n, d in (("current", cur), ("with fly", fly)):
        c = d.net.cumsum()
        dd_s = c - np.maximum.accumulate(np.maximum(c, 0))
        i = int(dd_s.idxmin())
        j = int((c[:i + 1]).idxmax()) if (c[:i + 1] > 0).any() else 0
        print(f"{n}: max DD {dd_s[i]:,.0f} from {d.exit[j].date()} to {d.exit[i].date()}: "
              + ", ".join(f"{s_} {e} {v:,.0f}" for s_, e, v in zip(d.structure[j + 1:i + 1], d.expiry[j + 1:i + 1], d.net[j + 1:i + 1])))
    out = C.OUTPUT_DIR / "rulebook_current_vs_fly_2019_2026.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        pd.DataFrame([[__doc__.split("Run:")[0].strip()]]).to_excel(xl, sheet_name="Summary", index=False, header=False)
        S.to_excel(xl, sheet_name="Summary", index=False, startrow=2)
        Y.reset_index(names="entry year").to_excel(xl, sheet_name="By year", index=False)
        B.to_excel(xl, sheet_name="By structure", index=False)
        T.to_excel(xl, sheet_name="300-pt months swapped", index=False)
        for n, d in (("Trades current", cur), ("Trades with fly", fly)):
            e = d.copy()
            e["cumulative Rs"] = e.net.cumsum().round()
            e["drawdown Rs"] = (e.net.cumsum() - np.maximum.accumulate(np.maximum(e.net.cumsum(), 0))).round()
            e["exit"] = e.exit.dt.date
            e.round(2).to_excel(xl, sheet_name=n, index=False)
        for ws in xl.sheets.values():
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = 16
            ws.column_dimensions["A"].width = 30
    print("written", out)


if __name__ == "__main__":
    main()
