"""Iron fly (Monday, 700-pt wings, TP15 / SL15) in the condor's thin-credit months, 400-pt condor in the rich ones.

Condor and rulebook trades = the finished adopted-rulebook list (output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx); fly = this
strategy's engine on real prices. Credit tier = the rulebook's own test (400-pt condor credit: rich >= 45%, thin 40-45%, below 40% no condor).
Run:  python strategies/iron_fly/analysis/fly_condor_combination.py   -> output/iron_fly/fly_condor_combination.xlsx"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.engine import paths, run  # noqa: E402

RB = C.ROOT / "output/double_calendar/rulebook_final_ruleC_trades_2019_2026.xlsx"
WF = C.ROOT / "output/iron_condor/walk_forward_rulebook_thresholds.xlsx"


def dd(x):
    c = np.cumsum(np.asarray(x, float))
    return float((c - np.maximum.accumulate(np.maximum(c, 0))).min()) if len(c) else 0.0


def months(tp=15, sl=15, base="cap", exit_dte=18):
    """One row per cycle: rulebook trade, credit ratio, fly result."""
    a = pd.read_excel(RB, "All months 2019-26")
    a["entry"] = pd.to_datetime(a.entry, format="%d-%b-%y").dt.date
    a["rb_exit"] = pd.to_datetime(a["exit"], format="%d-%b-%y", errors="coerce")
    a["rb"] = a.net_rs.where(a.rb_exit.notna())
    w = pd.read_excel(WF, "Months")
    w["entry"] = pd.to_datetime(w.entry).dt.date
    w.loc[w.trade_id == 45, "r4"] = 45.1                       # corrected stale hedge print (CLAUDE.md, 29-Oct-2026)
    f = run(paths("mon", 700, last_dte=exit_dte)[0], tp, sl, base=base, exit_dte=exit_dte)
    f["fly_exit"] = pd.to_datetime(f["exit"])
    m = a[["entry", "expiry_month", "decision", "lot", "rb", "rb_exit", "move_10d_pct", "vix"]].merge(w[["entry", "trade_id", "r4", "ic3", "ic4"]], on="entry", how="left")
    m = m.merge(f[["entry", "net", "fly_exit", "why", "m10", "max_loss", "lot", "worst_mark"]].rename(columns={"net": "fly", "lot": "fly_lot"}), on="entry", how="left")
    m["year"] = [e.year for e in m.entry]
    m["calm"] = m.m10.fillna(m.move_10d_pct).abs() <= 2
    m["ic"] = m.decision.str.contains("iron condor")
    m["tier"] = np.select([m.ic & m.decision.str.contains("400"), m.ic, m.calm], ["rich", "thin", "below 40%"], "not calm")
    return m


def pick(m, fly, rest=False):
    """P&L series with the fly in months `fly` (mask) and the condor in the other condor months; rest=True keeps the rulebook's other trades."""
    fly = fly & m.fly.notna()
    use = m.ic | (m.rb.notna() if rest else False)
    d = pd.DataFrame(dict(id=m.trade_id, year=m.year, net=np.where(fly, m.fly, m.rb), exit=m.fly_exit.where(fly, m.rb_exit), fly=fly,
                          lot=m.fly_lot.where(fly, m.lot)))[fly | use]
    return d.dropna(subset=["net", "exit"]).sort_values("exit")


def line(name, d):
    o = dict(rule=name)
    for tag, x in (("21-26", d[d.year >= 2021]), ("19-20", d[d.year < 2021])):
        l = -x.net[x.net < 0].sum()
        o |= {f"n {tag}": len(x), f"fly {tag}": int(x.fly.sum()), f"net {tag}": round(x.net.sum()), f"dd {tag}": round(dd(x.net))}
        if tag == "21-26":
            o |= dict(worst=round(x.net.min()), win=f"{(x.net > 0).mean():.0%}", pf=round(x.net[x.net > 0].sum() / l, 2) if l else np.inf,
                      losing_years=int((x.groupby("year").net.sum() < 0).sum()), slip05=round(x.net.sum() - (4 * x.lot).sum()))
    o["dd 19-26"] = round(dd(d.net))
    return o


def main():
    pd.set_option("display.width", 260, "display.max_columns", 40)
    m = months()
    h = months(None, None)
    t, none = m.tier, pd.Series(False, m.index)
    rules = [("A condor rule (now)", none), ("B fly in every calm month", m.calm), ("C fly in thin months, 400-pt condor in rich", t == "thin"),
             ("D the reverse: fly in rich, 300-pt condor in thin", t == "rich"), ("E = C + fly in calm months with credit < 40%", t.isin(["thin", "below 40%"])),
             ("F fly in every condor month", m.ic)]
    S = pd.DataFrame([line(n, pick(m, k)) for n, k in rules] + [line("C, fly without target / stop", pick(h, h.tier == "thin"))])
    x = pick(m, none)
    x["net"] = np.where(t[x.index] == "thin", m.ic4[x.index], x.net)
    S = pd.concat([S, pd.DataFrame([line("G no fly: 400-pt condor in thin months too", x)])])
    W = pd.DataFrame([line(n, pick(m, k, True)) for n, k in rules if n[0] in "ACE"] + [line("C, fly without target / stop", pick(h, h.tier == "thin", True))])
    L = []
    for c in (42, 43, 43.5, 44, 44.5, 45, 46, 47, 48, 50):
        L.append(line(f"fly when credit < {c}%", pick(m, m.ic & (m.r4 < c))))
    L = pd.DataFrame(L)
    Y = pd.DataFrame({n[:1]: pick(m, k).groupby("year").net.sum().round() for n, k in rules})
    # is the tier split better than giving the fly the same number of condor months at random?
    q = m[m.ic & m.fly.notna() & (m.year >= 2021)].sort_values("rb_exit")
    k, rng = int((q.tier == "thin").sum()), np.random.default_rng(5)
    r = [np.where(np.isin(np.arange(len(q)), rng.choice(len(q), k, replace=False)), q.fly, q.rb) for _ in range(20000)]
    real = np.where(q.tier == "thin", q.fly, q.rb)
    print(f"tier split vs {k} random months: net beaten by {np.mean([v.sum() >= real.sum() for v in r]):.1%}, drawdown by {np.mean([dd(v) >= dd(real) for v in r]):.1%}")
    thin = m[(t == "thin")][["trade_id", "entry", "r4", "rb", "ic4", "fly", "max_loss", "fly_lot", "worst_mark", "why"]].copy()
    thin["fly_better_by"] = thin.fly - thin.rb
    thin["fly_max_loss_rs"] = thin.max_loss * thin.fly_lot
    for n, b in (("condor months only", S), ("whole adopted rulebook (with DC / CC / PCS months)", W), ("credit line", L), ("by entry year", Y), ("thin months", thin.round(1))):
        print(f"\n{n}\n{b.to_string(index=n == 'by entry year')}")
    d = (m.fly - m.rb)[m.ic & (m.year >= 2021)].dropna()
    print("\ncorrelation of (fly - condor) with the credit ratio:", round(d.corr(m.r4[d.index]), 2))
    for a, b in ((2021, 2023), (2024, 2026)):
        z = m[m.ic & m.year.between(a, b)]
        print(a, b, z.groupby("tier")[["rb", "ic4", "fly"]].sum().round().to_dict("index"))
    with pd.ExcelWriter(C.OUTPUT_DIR / "fly_condor_combination.xlsx") as xl:
        for n, b in (("Condor months", S), ("Whole rulebook", W), ("Credit line", L), ("By year", Y.reset_index()), ("Thin months", thin), ("All months", m)):
            b.to_excel(xl, sheet_name=n, index=False)


if __name__ == "__main__":
    main()
