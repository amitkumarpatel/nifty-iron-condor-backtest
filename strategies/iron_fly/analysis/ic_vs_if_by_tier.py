"""Condor vs iron fly by the rulebook's credit tier (condor months, |10-day move| <= 2%).
Rich tier = 400-pt condor credit >= 180 pts (45% of width) -> rulebook trades the 400-pt condor (TP 60%).
Thin tier = 160-180 pts (40-45%) -> rulebook trades the 300-pt condor (TP 50%). Fly = Monday 11:16, 700-pt wings, target 20% of credit, no stop.
Why one wins in each tier: VIX, NIFTY move to exit, break-even distance, targets, P&L by move size.
Run:  python strategies/iron_fly/analysis/ic_vs_if_by_tier.py   -> output/iron_fly/IC_vs_IF_by_credit_tier.xlsx"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.analysis.fly_condor_combination import RB, dd, months  # noqa: E402
from strategies.iron_fly.engine import CL, paths, run  # noqa: E402


def main():
    pd.set_option("display.width", 260, "display.max_columns", 40)
    m = months(20, None, "credit")
    f = run(paths("mon", 700)[0], 20, None, base="credit")[["entry", "spot", "centre", "credit", "max_loss", "lot", "pts"]].rename(
        columns={"credit": "if_credit", "max_loss": "if_max_loss_pts", "lot": "if_lot", "pts": "if_pts"})
    a = pd.read_excel(RB, "All months 2019-26")
    a["entry"] = pd.to_datetime(a.entry, format="%d-%b-%y").dt.date
    m = m.merge(f, on="entry", how="left").merge(a[["entry", "legs", "entry_pts", "exit_reason"]], on="entry", how="left")
    m = m[m.ic & m.fly.notna()].copy()
    k = m.legs.str.extract(r"sell (\d+) CE / (\d+) PE, buy (\d+) CE / (\d+) PE").astype(float)
    m["width"] = k[2] - k[0]
    m["ic_be_up_pct"] = (k[0] + m.entry_pts - m.spot) / m.spot * 100          # break-even at expiry
    m["ic_be_dn_pct"] = (m.spot - (k[1] - m.entry_pts)) / m.spot * 100
    m["if_be_up_pct"] = (m.centre + m.if_credit - m.spot) / m.spot * 100
    m["if_be_dn_pct"] = (m.spot - (m.centre - m.if_credit)) / m.spot * 100
    m["ic_sold_dist_pct"] = ((k[0] - m.spot) / m.spot * 100 + (m.spot - k[1]) / m.spot * 100) / 2
    m["ic_max_loss_rs"] = (m.width - m.entry_pts) * m.lot
    m["if_max_loss_rs"] = m.if_max_loss_pts * m.if_lot
    close = lambda d: float(CL[:str(pd.Timestamp(d).date())].iloc[-1])
    m["move_pct"] = [(close(d) / s - 1) * 100 for d, s in zip(m.rb_exit, m.spot)]      # entry 11:16 -> the condor's exit close
    m["abs_move"] = m.move_pct.abs()
    m["fly_minus_ic"] = m.fly - m.rb
    m["ic_target"] = m.exit_reason.eq("TARGET")
    m["if_target"] = m.why.eq("TARGET")
    rows = []
    for (per, tier), g in m.groupby([np.where(m.year >= 2021, "2021-26", "2019-20"), "tier"]):
        rows.append(dict(period=per, tier=tier, months=len(g), vix=round(g.vix.mean(), 1), abs_move_pct=round(g.abs_move.mean(), 2),
                         months_move_over_2pct=int((g.abs_move > 2).sum()), ic=g.decision.iloc[0], ic_credit_pts=round(g.entry_pts.mean()),
                         ic_sold_strikes_away_pct=round(g.ic_sold_dist_pct.mean(), 2), ic_break_even_pct=round(((g.ic_be_up_pct + g.ic_be_dn_pct) / 2).mean(), 2),
                         if_credit_pts=round(g.if_credit.mean()), if_break_even_pct=round(((g.if_be_up_pct + g.if_be_dn_pct) / 2).mean(), 2),
                         ic_net=round(g.rb.sum()), if_net=round(g.fly.sum()), ic300_net=round(g.ic3.sum()), ic400_net=round(g.ic4.sum()),
                         ic_win=int((g.rb > 0).sum()), if_win=int((g.fly > 0).sum()), ic_targets=int(g.ic_target.sum()), if_targets=int(g.if_target.sum()),
                         ic_worst=round(g.rb.min()), if_worst=round(g.fly.min()), ic_dd=round(dd(g.sort_values("rb_exit").rb)), if_dd=round(dd(g.sort_values("fly_exit").fly)),
                         ic_avg_max_loss=round(g.ic_max_loss_rs.mean()), if_avg_max_loss=round(g.if_max_loss_rs.mean()),
                         ic_net_per_max_loss=round(g.rb.sum() / g.ic_max_loss_rs.mean(), 1), if_net_per_max_loss=round(g.fly.sum() / g.if_max_loss_rs.mean(), 1),
                         fly_better=int((g.fly_minus_ic > 0).sum())))
    S = pd.DataFrame(rows)
    print(S.T.to_string())
    b = m[m.year >= 2021].copy()
    b["move"] = pd.cut(b.abs_move, [0, 1, 2, 3, 99], labels=["< 1%", "1-2%", "2-3%", "> 3%"])
    B = b.groupby(["tier", "move"], observed=True).agg(months=("rb", "size"), ic=("rb", "sum"), fly=("fly", "sum")).round()
    B["fly_minus_ic"] = B.fly - B.ic
    print("\nP&L by NIFTY move entry -> exit, 2021-26\n", B.to_string())
    print("\ncorrelation of credit tier ratio with (fly - IC):", round(b.fly_minus_ic.corr(b.r4), 2))
    T = m.sort_values("entry")[["trade_id", "expiry_month", "entry", "tier", "vix", "r4", "decision", "legs", "entry_pts", "exit_reason", "rb", "ic3", "ic4",
                                 "centre", "if_credit", "why", "fly", "fly_minus_ic", "move_pct", "ic_sold_dist_pct", "ic_be_up_pct", "ic_be_dn_pct", "if_be_up_pct", "if_be_dn_pct",
                                 "ic_max_loss_rs", "if_max_loss_rs"]].round(2)
    with pd.ExcelWriter(C.OUTPUT_DIR / "IC_vs_IF_by_credit_tier.xlsx") as xl:
        S.T.to_excel(xl, sheet_name="By tier", header=False)
        B.to_excel(xl, sheet_name="By move")
        T.to_excel(xl, sheet_name="Months", index=False)


if __name__ == "__main__":
    main()
