"""Overlay + benchmark comparison (18-Nov-2026, user request).

Question: what is the rulebook (IC + 20Δ put credit spread, 1 lot) worth on the user's real capital structure, and how does the
whole account compare with simple alternatives that need no options?

Capital per lot = Rs 1.5L = Rs 50k Liquidcase (pledged) + Rs 50k Nifty index fund (pledged) + Rs 50k cash. The options P&L comes from
the finished rulebook runs (output/iron_condor/combined_ic_plus_put20_spread.xlsx for 2021-26, ...rulebook_2019_2026... for 2019-20);
exit dates and daily 15:16 paths are re-simulated with shared/spread_sim.py on the cached candles. Collateral and benchmark returns
are modelled from NIFTY's NSE closes plus the ASSUMPTIONS below (editable). Run from the repo root:
    python strategies/iron_condor/analysis/overlay_benchmarks.py
Output: output/iron_condor/overlay_vs_benchmarks.xlsx
"""
import sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import numpy as np, pandas as pd
from strategies.iron_condor.analysis import rulebook_sim as R
from shared import spread_sim

OUT = ROOT / "output" / "iron_condor"

# ---------------- ASSUMPTIONS (edit here) ----------------
CAP = 150_000                                   # Rs per lot (user, 18-Nov-2026)
SPLIT = dict(liquid=50_000, index=50_000, cash=50_000)   # current plan
LIQUID_YIELD = {2018: .060, 2019: .059, 2020: .035, 2021: .032, 2022: .045, 2023: .065,
                2024: .066, 2025: .057, 2026: .051}  # Liquidcase-type 1-day-rate fund, net of expense (APPROXIMATE, not actual NAV)
INDEX_CARRY = 0.012                             # dividends minus fund expense, per year, added to the NIFTY price index (APPROXIMATE)
RBI = 0.0805                                    # user's baseline, flat, simple interest
TREND_SWITCH_COST = 0.001                       # 0.10% of the account per switch (APPROXIMATE)
SMA = 200
SLIPS = (0.0, 0.5)                              # points per leg per fill
LOT_NOW = 65

NIFTY = pd.read_csv(ROOT / "data/shared/nifty_daily.csv", parse_dates=["date"]).set_index("date").close.sort_index()


# ---------------- 1. rulebook trades (P&L from the finished runs, dates and paths re-simulated) ----------------
def trade_list():
    w21 = pd.read_excel(OUT / "combined_ic_plus_put20_spread.xlsx", "Trades")
    w21 = w21[(w21.in_totals == "yes") & w21.pnl_200.notna()]
    rows = []
    for _, r in w21.iterrows():
        s = r.structure_200
        kind = "IC400" if s.startswith("IC 400") else "IC300" if s.startswith("IC 300") else "PCS200"
        rows.append(dict(trade_id=int(r.trade_id), kind=kind, pnl=float(r.pnl_200), period="2021-26",
                         tp=0.60 if kind == "IC400" else 0.50))
    w19 = pd.read_excel(OUT / "rulebook_2019_2026_fallback_slippage_thin_credit.xlsx", "Trades 2019-26")
    w19 = w19[(w19.period == "2019-20") & w19.pnl200.notna() & ~w19.skip5.astype(bool) & (w19.trade_id != 2004)]  # 2004 untestable (29-Oct)
    for _, r in w19.iterrows():
        kind = "IC400" if r.struct == "IC 400-pt" else "IC300" if r.struct == "IC 300-pt" else "PCS200"
        rows.append(dict(trade_id=int(r.trade_id), kind=kind, pnl=float(r.pnl200), period="2019-20", tp=0.50))
    return pd.DataFrame(rows)


def resim(tr):
    """exit date, daily path, lot, fills of one trade (the finished run's P&L stays authoritative)."""
    t, kind = tr.trade_id, tr.kind
    e, x, spot, mv, mv5, ce, pe, p20 = R.month(t)
    q = R.lot_size(x)
    if kind.startswith("IC"):
        w = 400 if kind == "IC400" else 300
        r = R.condor(t, e, x, ce, pe, w, tr.tp); legs, cr, fills = r["legs"], r["cr"], 8
        tp_pts, sl_pts = tr.tp * cr, cr
    else:
        r = R.pcs(t, e, x, p20, 200); legs, cr, fills = r["legs"], r["cr"], 4
        tp_pts, sl_pts = 0.5 * cr, cr
    if t == 45:     # stale 26450 CE print (29-Oct-2026 correction): the corrected trade is a time exit, path not usable
        res = spread_sim.run(e, str(x), legs, q, exit_dte=18, detail=True); path = None
        sim_net = res["net"]
    else:
        res = spread_sim.run(e, str(x), legs, q, tp_pts=tp_pts, sl_pts=sl_pts, exit_dte=18, detail=True)
        sim_net = res["net"]
        path = pd.Series({pd.Timestamp(p["date"]): p["pnl_rs"] - res["cost"] for p in res["path"]})
    return dict(entry=pd.Timestamp(e), exit=pd.Timestamp(res["exit_day"]), qty=q, fills=fills, reason=res["reason"],
                sim_net=sim_net, path=path)


def build_trades():
    T = trade_list()
    extra = []
    for _, tr in T.iterrows():
        extra.append(resim(tr))
    X = pd.DataFrame(extra)
    T = pd.concat([T.reset_index(drop=True), X], axis=1)
    T["diff"] = T.pnl - T.sim_net
    return T.sort_values("entry").reset_index(drop=True)


# ---------------- 2. daily curves ----------------
def options_curve(T, idx, slip, lot_mode):
    """cumulative options P&L (Rs) on the trading days idx: realised at exit, marked at the 15:16 check while open."""
    cum = np.zeros(len(idx))
    for _, tr in T.iterrows():
        scale = (LOT_NOW / tr.qty) if lot_mode == "lot65" else 1.0
        slip_rs = slip * tr.fills * tr.qty
        final = (tr.pnl - slip_rs) * scale
        v = np.zeros(len(idx))
        v[idx >= tr.exit] = final
        inside = (idx >= tr.entry) & (idx < tr.exit)
        if inside.any():
            if tr.path is not None:
                p = tr.path.reindex(idx[inside].union(tr.path.index)).sort_index().ffill().reindex(idx[inside])
                v[inside] = (p.fillna(0.0).values - slip_rs) * scale
            else:
                v[inside] = 0.0
        cum += v
    return pd.Series(cum, index=idx)


def liquid_factor(idx):
    dd = pd.Series(idx, index=idx).diff().dt.days.fillna(0).values
    y = np.array([LIQUID_YIELD[d.year] for d in idx])
    return pd.Series(np.cumprod(1 + y * dd / 365), index=idx)


def index_factor(idx):
    dd = pd.Series(idx, index=idx).diff().dt.days.fillna(0).values
    carry = np.cumprod(1 + INDEX_CARRY * dd / 365)
    c = NIFTY.reindex(idx)
    return pd.Series((c / c.iloc[0]).values * carry, index=idx)


def bond_factor(idx):
    return pd.Series(1 + RBI * (idx - idx[0]).days / 365.0, index=idx)


def trend_value(idx, cap=CAP):
    """NIFTY above its 200-day average at the previous close -> hold the index, else the liquid fund."""
    c = NIFTY
    sig = (c > c.rolling(SMA).mean()).shift(1).fillna(False).astype(bool)
    pos = sig.reindex(idx).values
    yl = np.array([LIQUID_YIELD[d.year] for d in idx])
    dd = pd.Series(idx, index=idx).diff().dt.days.fillna(0).values
    cc = NIFTY.reindex(idx).values
    val = np.empty(len(idx)); val[0] = cap
    switches = 0
    for i in range(1, len(idx)):
        r_idx = cc[i] / cc[i - 1] - 1 + INDEX_CARRY * dd[i] / 365
        r_liq = yl[i] * dd[i] / 365
        r = r_idx if pos[i] else r_liq
        val[i] = val[i - 1] * (1 + r)
        if pos[i] != pos[i - 1]:
            val[i] *= 1 - TREND_SWITCH_COST; switches += 1
    return pd.Series(val, index=idx), switches, float(pos.mean())


# ---------------- 3. metrics ----------------
def metrics(v):
    years = (v.index[-1] - v.index[0]).days / 365.25
    v = pd.concat([pd.Series([float(CAP)], index=[v.index[0] - pd.Timedelta(days=1)]), v])   # every account starts at Rs 1.5L before the first day's P&L
    pnl = v.iloc[-1] - CAP
    peak = v.cummax(); dd = v - peak
    ye = v.groupby(v.index.year).last()
    prev = pd.concat([pd.Series([CAP]), ye.iloc[:-1]]).values
    yr = pd.Series((ye.values - prev) / CAP * 100, index=ye.index)
    roll = (v - v.shift(252)).dropna() / CAP * 100
    return dict(pnl_rs=round(pnl), avg_per_yr_pct=round(pnl / CAP / years * 100, 2), cagr_pct=round(((v.iloc[-1] / CAP) ** (1 / years) - 1) * 100, 2),
                max_dd_rs=round(dd.min()), max_dd_pct_of_cap=round(dd.min() / CAP * 100, 2), max_dd_pct_of_peak=round((dd / peak).min() * 100, 2),
                worst_year_pct=round(yr.min(), 2), worst_12m_pct=round(roll.min(), 2) if len(roll) else np.nan,
                calmar=round(pnl / CAP / years / abs(dd.min() / CAP), 2) if dd.min() < 0 else np.nan), yr


def scenarios(T, idx, slip, lot_mode):
    cap = CAP
    lf, xf, bf = liquid_factor(idx), index_factor(idx), bond_factor(idx)
    opt = options_curve(T, idx, slip, lot_mode)
    L, X, C = SPLIT["liquid"], SPLIT["index"], SPLIT["cash"]
    S = {}
    # with the options overlay
    S["O0 Condor+PCS only, collateral idle"] = cap + opt
    S["O1 CURRENT PLAN: 50k Liquidcase + 50k index fund + 50k idle cash + options"] = L * lf + X * xf + C + opt
    S["O2 100k Liquidcase + 50k idle cash + options"] = 2 * L * lf + C + opt
    S["O3 50k Liquidcase + 50k index fund + 50k cash in liquid fund + options"] = (L + C) * lf + X * xf + opt
    S["O4 150k all in liquid fund + options"] = cap * lf + opt
    # no options
    S["B0 RBI bond 8.05% on 1.5L (baseline)"] = cap * bf
    S["B1 Liquid fund on 1.5L"] = cap * lf
    S["B2 Nifty index fund on 1.5L (buy and hold)"] = cap * xf
    tv, sw, inpct = trend_value(idx, cap)
    S["B3 Trend-timed Nifty (200-DMA, liquid when out) on 1.5L"] = tv
    S["B4 Same collateral, NO options, cash in RBI bond"] = L * lf + X * xf + C * bf
    S["B5 Same collateral, NO options, cash idle"] = L * lf + X * xf + C
    return S, dict(trend_switches=sw, trend_in_market_pct=round(inpct * 100, 1)), opt


def main():
    T = build_trades()
    print("trades:", len(T), " 2021-26 sum:", round(T[T.period == '2021-26'].pnl.sum(), 1), " 2019-20 sum:", round(T[T.period == '2019-20'].pnl.sum(), 1))
    bad = T[T["diff"].abs() > 100]
    print("re-sim vs finished-run P&L differs by > Rs100 on:", [(int(a), round(b)) for a, b in zip(bad.trade_id, bad["diff"])])
    print("exit reasons:", T.reason.value_counts().to_dict())

    end = T.exit.max()
    windows = {"W1 2021-01-11 to 2026-09-11": pd.Timestamp("2021-01-11"), "W2 2019-01-14 to 2026-09-11 (incl. COVID)": pd.Timestamp("2019-01-14")}
    rows, yrows, eq = [], [], {}
    for wname, start in windows.items():
        Tw = T[T.entry >= start]
        idx = NIFTY.index[(NIFTY.index >= start) & (NIFTY.index <= end)]
        for slip in SLIPS:
            for lot_mode in ("actual", "lot65"):
                S, extra, opt = scenarios(Tw, idx, slip, lot_mode)
                for name, v in S.items():
                    m, yr = metrics(v)
                    rows.append(dict(window=wname, slip_pt=slip, lots=lot_mode, scenario=name, **m,
                                     **(extra if name.startswith("B3") else {})))
                    for y, val in yr.items():
                        yrows.append(dict(window=wname, slip_pt=slip, lots=lot_mode, scenario=name, year=y, ret_pct_of_cap=round(val, 2)))
                    if slip == 0.5 and lot_mode == "actual":
                        eq[(wname[:2], name[:2])] = v
    D = pd.DataFrame(rows); Y = pd.DataFrame(yrows)
    return T, D, Y, eq, end


if __name__ == "__main__":
    T, D, Y, eq, end = main()
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30); pd.set_option("display.max_colwidth", 80)
    cols = ["scenario", "pnl_rs", "avg_per_yr_pct", "cagr_pct", "max_dd_rs", "max_dd_pct_of_peak", "worst_year_pct", "worst_12m_pct", "calmar"]
    for w in D.window.unique():
        for slip in SLIPS:
            print(f"\n=== {w} | slippage {slip} pt | actual lots ===")
            print(D[(D.window == w) & (D.slip_pt == slip) & (D.lots == "actual")][cols].to_string(index=False))
    print("\ntrend:", D[D.scenario.str.startswith("B3")][["window", "trend_switches", "trend_in_market_pct"]].drop_duplicates().to_string(index=False))
    # ---- checks ----
    T1 = T[T.period == "2021-26"].sort_values("exit")
    cum = T1.pnl.cumsum(); print("\nCHECK realised-basis (exit order, 0 slip): net", round(cum.iloc[-1]), " max DD", round((cum - cum.cummax().clip(lower=0)).min()))
    idx1 = NIFTY.index[(NIFTY.index >= pd.Timestamp("2021-01-11")) & (NIFTY.index <= end)]
    o = options_curve(T[T.entry >= pd.Timestamp("2021-01-11")], idx1, 0.0, "actual"); pk = o.cummax().clip(lower=0); dd = o - pk
    t_dd = dd.idxmin(); t_pk = o[:t_dd].idxmax()
    print("CHECK daily-MTM options DD (0 slip):", round(dd.min()), "peak", t_pk.date(), "trough", t_dd.date(), "| first-day value", round(o.iloc[0]))
    mins = []
    for _, tr in T[T.entry >= pd.Timestamp("2021-01-11")].iterrows():
        if tr.path is not None and len(tr.path):
            mins.append((int(tr.trade_id), tr.kind, round(tr.path.min()), round(tr.pnl), tr.reason))
    print("CHECK deepest intra-trade 15:16 marks (trade, kind, worst mark, final, reason):", sorted(mins, key=lambda z: z[2])[:8])
    print("window end:", end.date())
    # workbook
    out = OUT / "overlay_vs_benchmarks.xlsx"
    A = pd.DataFrame({"assumption": [
        "Capital per lot Rs 1.5L = 50k Liquidcase (pledged) + 50k Nifty index fund (pledged) + 50k idle cash (user, 18-Nov-2026)",
        "Options P&L = finished rulebook runs: 2021-26 combined_ic_plus_put20_spread.xlsx (61 trades incl. trade 45 fix, lot fix), 2019-20 rulebook_2019_2026 sheet (20 trades, 2004 removed as untestable); exit dates and daily 15:16 paths re-simulated",
        "Slippage 0 or 0.5 pt per leg per fill (IC 8 fills, put spread 4); lots actual by expiry or all 65 (today's lot)",
        "Liquid fund yield by year (APPROXIMATE, not actual NAV): " + str(LIQUID_YIELD),
        f"Nifty index fund = NSE official close price index + {INDEX_CARRY*100:.1f}%/yr (dividends net of expense, APPROXIMATE)",
        f"RBI bond {RBI*100:.2f}% flat, simple interest (user's figure; the floating rate was 7.15-7.35% until mid-2023, so flat 8.05% flatters the bond)",
        f"Trend timing: NIFTY close above its {SMA}-day average at the previous close -> index fund, else liquid fund; {TREND_SWITCH_COST*100:.2f}% cost per switch. W2 starts in liquid until the first full {SMA}-day average (Jul-2019)",
        "avg_per_yr = profit / Rs 1.5L / years (the repo's convention, no compounding); cagr = ending value; drawdown on the daily account value (options marked at the 15:16 check)",
        "Idle cash earns 0%; the pledge haircut, margin calls and the SEBI cash / non-cash margin split are NOT modelled",
    ]})
    Tt = T.drop(columns=["path"]).copy()
    for c in ("entry", "exit"):
        Tt[c] = Tt[c].dt.date
    with pd.ExcelWriter(out) as xw:
        D.to_excel(xw, sheet_name="Summary", index=False)
        Y.pivot_table(index=["window", "slip_pt", "lots", "scenario"], columns="year", values="ret_pct_of_cap").reset_index().to_excel(xw, sheet_name="By year", index=False)
        Tt.to_excel(xw, sheet_name="Trades", index=False)
        A.to_excel(xw, sheet_name="Assumptions", index=False)
        for w in ("W1", "W2"):
            E = pd.DataFrame({k[1]: v for k, v in eq.items() if k[0] == w}).round(0)
            E.index.name = "date"; E.to_excel(xw, sheet_name=f"Equity {w} (0.5pt)")
    print("\nwritten", out)
