# Weekly iron condor (strategies/weekly_ic)

A separate strategy from the monthly condor (user request, 10-Dec-2026). It has its own trade sets, strike sets, reports, summary page (to come) and,
later, its own forward-test skill. It shares only the plumbing in `shared/`: the 1-minute candle cache, trading calendar, NSE index closes,
lot tables, price rule and costs. **Status: being tested, nothing adopted.**

## Rules being tested

- Sell the ~30Δ call and put of a NIFTY weekly expiry at 11:16. Delta is Black-Scholes from each option's own 11:16 price and NIFTY at 11:16.
- Buy the hedges **150 pts** or **100 pts** further out. Each width is run on its own.
- One check a day at 15:16, including the entry day. Stop at −100% of the credit, else target at +50%, else time exit (`WIC_TP` / `WIC_SL` or `--tp` / `--sl`).
- 1 lot at the weekly lot size (`WEEKLY_LOT_SIZES` in `shared/config.py`).
- **First runs (user, 10-Dec-2026):** every week, no credit test and no entry filter. Filters and credit lines come only after these.
- Fallback: when a side has no usable 11:16 price (or the hedge is priced at or above its sold leg), the spread moves −50 / +50 / −100 / +100.
  If that fails, the hedge widens +50 / +100. Every leg must have candles on at least 90% of the days held.

## Timings (`TIMINGS` in `config.py`; days not fixed yet)

| timing | entry (11:16) | expiry traded | exit (15:16) | DTE |
|---|---|---|---|---|
| `mon_fri` | Monday (next trading day if a holiday) | first weekly expiry after that Friday | Friday of the same week (previous trading day if a holiday) | Tue expiries 8 → 4, Thu expiries 10 → 6 |
| `exp_exp` | first trading day after a weekly expiry | the next weekly expiry | that expiry day | 6 → 0 |
| `13_6` | first trading day after a weekly expiry | the expiry after next | the day after the expiry in between | 13 → 6 |

Weekly expiries are Thursday until Aug-2025 and Tuesday from Sep-2025; a holiday moves an expiry to the previous trading day.
For 2021 – Nov-2026 the list matches the expiry-day repo's StockMock-checked list on all 307 expiries. Trade id = entry date as YYMMDD.

## Commands (run from the repository root)

```bash
python strategies/weekly_ic/scripts/make_trades.py --timing exp_exp            # data/weekly_ic/trade_sets/trades_exp_exp.csv
python strategies/weekly_ic/scripts/select_strikes.py --timing exp_exp --dry-run
bash strategies/weekly_ic/scripts/download_all.sh                              # all timings: strikes + candles, one shared daily budget
python strategies/weekly_ic/scripts/backtest.py [--timing exp_exp mon_fri 13_6] # output/weekly_ic/WIC_<timing>.xlsx
python tests/weekly_ic_smoke_test.py                                           # offline end-to-end test (fake Breeze)
python strategies/weekly_ic/analysis/rule_search.py                            # every timing x width x structure x exit x filter -> output/weekly_ic/WIC_rule_search.xlsx
python strategies/weekly_ic/analysis/pair_filter_search.py                     # condor with every PAIR of entry filters -> output/weekly_ic/WIC_pair_filter_search.xlsx
python strategies/weekly_ic/analysis/candidate_checks.py                       # stress tests of the rules it found -> output/weekly_ic/WIC_candidate_checks.xlsx
```

Breeze cost, 2021 – Nov-2026: about 3,000 calls for the strike search and 4,500–4,900 for the candles of each timing.
That is ≈ 21,000 calls for all three timings, about 4–5 days of the 5,000/day limit. `download_all.sh` stops cleanly when the day's budget is used.

## Results

**exp_exp (day after an expiry → next expiry, 6 → 0 DTE), 2021 – Nov-2026, 309 weeks, every week, no filter (10-Dec-2026;
`output/weekly_ic/WIC_exp_exp.xlsx`).** Every trade was priced on exact 11:16 candles and no fallback was needed.

| hedge | net | gross | costs | W / L | max DD | worst | PF | targets / stops / time | losing years | 0.5-pt slip | credit | avg max loss |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 150 | −₹63,883 | +₹1,354 | ₹65,237 | 180 / 129 | −₹86,708 | −₹7,729 | 0.87 | 159 / 94 / 56 | 6 of 6 | −₹1,33,063 | 65 pts (43% of width) | ₹4,759 |
| 100 | −₹72,968 | −₹7,176 | ₹65,792 | 167 / 142 | −₹90,590 | −₹5,242 | 0.81 | 158 / 79 / 72 | 6 of 6 | −₹1,42,148 | 48 pts (48%) | ₹2,927 |

- Before costs it breaks even (150) or loses (100). Costs are ≈ ₹211 a week (8 fills), and the 0.5-pt slippage case doubles the loss. Every year loses at both widths.
- Stops overshoot: with one 15:16 check a day the median stop exits at −119% (150) / −112% (100) of the credit. An average stop (−₹4.6k / −₹3.2k)
  wipes out about two targets (+₹2.6k / +₹1.9k). 100-pt time exits on expiry day are also losers (72 trades, −₹1.2L net).
- **Intraday stop (user idea, 10-Dec-2026; `analysis/intraday_stop.py --cap`, `output/weekly_ic/WIC_exp_exp_intraday_stop_capped.xlsx`)** does NOT help.
  Stop checked every 60 / 30 / 15 / 5 / 1 min on the 1-minute closes; each spread's value is capped at its width, because stale far-hedge prints
  otherwise show impossible losses and false stops (47 / 55 trades dipped past the maximum loss uncapped). The intraday checks cut the overshoot
  (median stop −118% → −102% of credit) and the worst week (150: −₹7.4k → −₹6.0k; 100: −₹4.7k → −₹4.3k), but they stop out more weeks that would have
  recovered by 15:16 (150-pt: 92 → 114 stops). Net / max DD, 150-pt: 15:16 only −₹60.8k / −₹83.7k; every 60 min −₹60.8k / −₹80.2k; every 15 min −₹98.5k / −₹107k;
  every 1 min −₹95.5k / −₹105k. 100-pt: 15:16 only −₹70.9k / −₹88.6k; every 30 min −₹65.3k / −₹83.6k; every 1 min −₹82.0k / −₹98.8k. Best of the grid: 100-pt, every 15 min, SL 100%,
  target also intraday −₹58.1k / −₹71.3k. SL 50% / 75% / 150% are no better. The problem is no edge before costs, not the stop.
**mon_fri (Monday 11:16 → Friday 15:16 on the first weekly expiry after that Friday, 8 → 4 DTE on Tuesday expiries, 10 → 6 on Thursday), 308 weeks
(the 30-Nov-2026 week had no strikes), every week, no filter (11-Dec-2026; `output/weekly_ic/WIC_mon_fri.xlsx`).**

| hedge | net | gross | costs | W / L | max DD | worst | PF | targets / stops / time | losing years | 0.5-pt slip | credit | avg max loss |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 150 | −₹52,349 | +₹15,684 | ₹68,034 | 162 / 146 | −₹74,589 | −₹6,113 | 0.78 | 21 / 11 / 276 | 5 of 6 | −₹1,21,229 | 71 pts (47%) | ₹4,424 |
| 100 | −₹64,679 | +₹4,020 | ₹68,699 | 152 / 156 | −₹70,538 | −₹4,556 | 0.62 | 14 / 6 / 288 | 6 of 6 | −₹1,33,559 | 50 pts (50%) | ₹2,785 |

- Four trading days are too short for the 50% target: 90% of trades are time exits, and the average time exit is flat (−0.4 pts at 150).
  Gross is ₹51 a week (150) / ₹13 (100) against ≈ ₹221 of costs. Only 2022 at 150-pt is positive (+₹223).
- Intraday stop (`intraday_stop.py --timing mon_fri --cap`, `WIC_mon_fri_intraday_stop_capped.xlsx`; net / max DD): 150-pt 15:16 only −₹53.8k / −₹74.6k;
  SL 100% every 60 / 15 / 1 min −₹54.7k / −₹56.0k / −₹56.0k (≈ no change, few stops); target checked intraday too (15 min) −₹32.5k / −₹69.0k (gross +₹35.6k,
  still below costs); every 15 min SL 50% −₹37.8k / −₹59.4k (best DD). 100-pt: 15:16 only −₹65.6k; every 15 min SL 100% −₹72.5k; + intraday TP −₹55.8k.
  Nothing reaches break-even after costs.

**TARGET / STOP STUDY (11-Dec-2026, user: "the monthly TP 50% / SL 100% is not right for weeklies"; `analysis/tp_sl_study.py --timing <t>`,
`output/weekly_ic/WIC_<timing>_tp_sl_study.xlsx`; spread values capped at width).**

How far a weekly trade moves (median, % of credit; best = MFE, worst = MAE):

| timing / hedge | best at a 15:16 check | best intraday | worst at 15:16 | worst intraday | trades reaching +50% at 15:16 | ending (no TP/SL) |
|---|---|---|---|---|---|---|
| Mon→Fri 150 | +22% | +30% | −10% | −26% | 7% | +11% |
| Mon→Fri 100 | +20% | +28% | −10% | −26% | 5% | +9% |
| exp→exp 150 | +58% | +81% | −41% | −76% | 51% | +34% |
| exp→exp 100 | +53% | +76% | −46% | −82% | 51% | +11% |

Mon→Fri rarely reaches the monthly 50% target in 4 days, so a realistic target is 20–30%. Exp→exp swings both ways by more than half the credit in
expiry week, so a tight stop is hit by weeks that recover.

Grid: TP 10 / 15 / 20 / 25 / 30 / 35 / 40 / 50 / 60 % / none × SL 50 / 75 / 100 / 150 / 200 / 300 % / none, checked at 15:16 or every 15 min (both
target and stop), 2 widths × 2 timings = 560 runs.
- **NOT ONE RUN IS PROFITABLE AFTER COSTS**, and none is positive in both 2021–23 and 2024–26. Before costs Mon→Fri is positive in 278 of 280 runs,
  so there is a small edge, but it is smaller than the costs: at best ₹212 a week gross against ≈ ₹221 of costs (₹160 of it is brokerage, 8 orders × ₹20).
- Best Mon→Fri: 150-pt, every 15 min, TP 30% / SL 50%: net −₹2,773 (gross +₹65,259), max DD −₹33,789, worst −₹4,311, PF 0.99; 2021–23 −₹15.5k, 2024–26 +₹12.8k;
  with 0.5 pt slippage −₹71.7k. SL 50% is the best stop for every target; TP 10–30% are all close (−₹2.8k…−₹11.1k), TP 50%+ clearly worse.
  At 15:16 only: TP 10% / SL 50% −₹24.0k, TP 20% / SL 50% −₹26.9k. 100-pt is worse everywhere (best −₹34.6k).
- Best exp→exp: 150-pt, 15:16, no target, SL 100% −₹19.5k / DD −₹73.2k; 15 min, no target, SL 150% −₹22.6k. Tight targets / stops hurt here.
- Walk-forward (best on one period → result on the other): every fit loses on the other period; e.g. Mon→Fri 150 15 min fitted on 2024–26 (TP 30 / SL 50,
  +₹12.8k) → 2021–23 −₹15.5k; exp→exp 150 15 min fitted on 2021–23 (TP 30 / SL 150, +₹6.1k) → 2024–26 −₹46.1k.
- Engine re-run with TP 25% / SL 50% (15:16 check; `WIC_<timing>_tp25_sl50.xlsx`; net / gross / max DD / worst / PF / T-S-time):
  Mon→Fri 150 −₹25,980 / +₹42,054 / −₹50,033 / −₹5,509 / 0.88 / 133-50-125; 100 −₹46,526 / +₹22,172 / −₹52,570; exp→exp 150 −₹1,07,638 / −₹42,401 / −₹1,10,479 /
  0.71 / 191-111-7; 100 −₹87,478. Better than TP 50 / SL 100 for Mon→Fri (−₹52.3k → −₹26.0k), much worse for exp→exp.
- VERDICT: changing the target and stop does not make the weekly condor profitable. A realistic weekly setting is TP 20–30% / SL 50% (Mon→Fri), but the
  trade's whole edge is about the size of its costs. Untested: letting worthless legs expire on expiry day (saves exit orders on exp→exp).

**LETTING LEGS EXPIRE ON EXPIRY DAY (exp_exp only, 11-Dec-2026, user idea; `analysis/expiry_settle.py`, `output/weekly_ic/WIC_exp_exp_expiry_settle.xlsx`;
same TP/SL grid, capped paths).** Only trades still open at the 15:16 time exit on expiry day change. Versions: close all 4 legs at 15:16 (real 15:16 prices
for costs) / OTM legs (at NSE's official close) expire at 0 with no order, ITM legs closed / no exit order at all – OTM at 0, ITM cash-settled at intrinsic value,
0.125% STT on a long ITM leg.
- Saving ≈ ₹79 a trade (all settle) / ₹60 (OTM expire) vs closing at 15:16 – the 4 exit orders' brokerage + GST, minus the few points the long hedges would
  have fetched. On expiry day 124 of 309 trades had all 4 legs OTM, 101 had 3, 84 had 2. Settlement risk: 4 trades lost > ₹500 vs closing (moves after 15:16).
- It helps only versions that hold to expiry (no target). Net, 150-pt (close at 15:16 → all settle | OTM expire): 15:16, no TP, SL 100% −₹17,689 → −₹3,073 | +₹1,676;
  15:16, no TP/SL −₹35,213 → −₹10,927; every 15 min, no TP, SL 150% −₹21,841 → +₹700 (DD −₹52.6k, PF 1.00). 100-pt best −₹39.7k. Versions with a target change little
  (most trades close before expiry day).
- 1 run of 280 is positive (+₹700), none in both periods (every hold version: 2021–23 −₹13k…−₹23k, 2024–26 +₹11k…+₹23k). With 0.5 pt slippage −₹36k…−₹48k.
- VERDICT: letting legs expire removes about a third of the cost and brings the best hold-to-expiry versions to break-even before slippage, with a ≈ −₹50–60k
  drawdown per lot. Not a tradable edge.

**13_6 (day after a weekly expiry 11:16 → expiry after next, exit the day after the expiry in between, 13 → 6 DTE), 308 weeks, every week, no filter
(11-Dec-2026; `output/weekly_ic/WIC_13_6.xlsx`; 32 / 10 trades on fallback strikes at 150 / 100).**

| hedge | TP / SL | net | gross | costs | max DD | worst | PF | targets / stops / time | losing years | 0.5-pt slip |
|---|---|---|---|---|---|---|---|---|---|---|
| 150 | 50 / 100 | −₹73,213 | −₹3,971 | ₹69,242 | −₹88,792 | −₹6,454 | 0.71 | 21 / 8 / 279 | 6 of 6 | −₹1,42,093 |
| 100 | 50 / 100 | −₹64,292 | +₹5,536 | ₹69,828 | −₹75,133 | −₹4,516 | 0.64 | 18 / 2 / 288 | 6 of 6 | −₹1,33,172 |
| 150 | 25 / 50 | −₹32,794 | +₹36,447 | ₹69,242 | −₹44,452 | −₹5,272 | 0.85 | 149 / 57 / 102 | 6 of 6 | −₹1,01,674 |
| 100 | 25 / 50 | −₹44,002 | +₹25,826 | ₹69,828 | −₹53,084 | −₹3,730 | 0.72 | 141 / 50 / 117 | 5 of 6 | −₹1,12,882 |

- Moves like Mon→Fri (median best +24% / worst −14% of credit at 15:16; only 8% reach +50%): a 13-DTE condor decays slowly in its first week.
- TP/SL grid (`WIC_13_6_tp_sl_study.xlsx`, 280 runs): none profitable after costs (gross > 0 in 256), none positive in both periods; walk-forward fits lose on the
  other period. Best: 150-pt, 15 min, TP 20% / no stop −₹6,547 / DD −₹30.0k; 150-pt, 15:16, TP 15% / SL 50% −₹6,559 / DD −₹30.7k / PF 0.96 (0.5-pt slip −₹75.4k).
  Gross at most ₹204 a week vs ≈ ₹225 of costs.
- Intraday stop (`WIC_13_6_intraday_stop_capped.xlsx`): worse – 150-pt 15:16 only −₹62.9k (capped), every 15 min SL 100% −₹91.2k, with intraday TP −₹73.8k; SL 50% −₹92.1k.
- Letting legs expire does not apply (13_6 exits the day after the interim expiry, before its own expiry).

**ALL THREE TIMINGS – VERDICT (11-Dec-2026).** Every timing, width and TP/SL combination loses after costs (840 grid runs). Before costs the shorter
timings (Mon→Fri, 13→6) make a small profit at a 15–30% target and a 50% stop, at most ≈ ₹200–210 a week, but a weekly condor costs ≈ ₹220 a week
(8 orders, ₹160 brokerage), and slippage of 0.5 pt per leg adds ≈ ₹225 more. The best results are break-even (Mon→Fri −₹2.8k, 13→6 −₹6.5k, exp→exp with legs
left to expire +₹0.7k) with ₹30–53k drawdowns per lot, and no version is positive in both 2021–23 and 2024–26. The weekly IC has no tradable edge in this
form; a credit test or filters would have to roughly double the gross per trade to pay for slippage.

**RUPEE TARGET AND STOP – 0.5% / 1% OF CAPITAL (11-Dec-2026, user request; `analysis/capital_tp_sl.py` → `output/weekly_ic/WIC_capital_tp_sl.xlsx`).**
Capital ₹90,000 or ₹1,00,000 (the user's figure) → target ₹450 / ₹500, stop ₹900 / ₹1,000 on the MTM P&L before charges. *Static* = the same
rupees every week whatever the lot (75 → 50 → 25 → 75 → 65); *scaled* = capital × (NIFTY × lot) / (NIFTY today × 65). At lot 65 the ₹500 target
≈ 7.7 pts ≈ 10–14% of the credit and the ₹1,000 stop ≈ 20–28%. Checks at 15:16, every 15 min or every minute (target and stop both).

- **Margin estimate** (one lot, lot 65, NIFTY ≈ 25,700, rules since Nov-2024): SPAN ≈ wing × lot (₹6.5k at 100 pts, ₹9.8k at 150) + 2% extreme-loss
  margin on each sold leg (2 × ≈ ₹33.4k) ≈ **₹73–77k**; on expiry day another 2% per sold leg, hedged or not (≈ ₹1.4L – only exp→exp holds on expiry
  day). ₹90k–1L = margin + a cushion. Exact figure: the four legs in a Kite basket → margin. (A Dec-2025 SEBI proposal to cut the ELM on hedged
  positions to 0.5–1% was not confirmed.)

| Static ₹1L (TP ₹500 / SL ₹1,000) | 15:16 | every 15 min | every minute |
|---|---|---|---|
| Mon→Fri 150 | −₹31,841 (DD −₹50.5k) | −₹46,347 | −₹46,982 |
| Mon→Fri 100 | −₹44,722 | −₹54,024 | −₹52,148 |
| exp→exp 150 | −₹1,21,030 | −₹54,472 | −₹50,400 |
| exp→exp 100 | −₹1,09,982 | −₹69,989 | −₹66,468 |
| 13→6 150 | −₹36,737 (DD −₹37.3k) | −₹37,497 | −₹38,382 |
| 13→6 100 | −₹35,603 (DD −₹36.1k) | −₹42,622 | −₹52,248 |

- All 72 runs (3 timings × 2 widths × 3 checks × ₹90k / ₹1L × static / scaled) lose: −₹28k (scaled Mon→Fri 100 at 15:16; 13→6 150 every minute
  −₹29.3k) … −₹1.24L, i.e. −5…−20% a year on the capital; 59 are positive before charges; 0.5-pt slippage −₹97k…−₹1.9L. ₹90k ≈ ₹1L. Almost every
  year loses in every run (the few positive years are mostly 2025). exp→exp with one 15:16 check is the worst (a small stop overshoots in expiry week).
- Neighbours (TP 0.25–1% × SL 0.5–2% of ₹1L, 288 runs): none profitable; best 13→6 150-pt every minute TP ₹750 / SL ₹2,000 −₹22,134. Wider stops do
  better – the ₹1,000 stop cuts trades that recover. The rupee rule is worse than the best %-of-credit exits (Mon→Fri −₹2.8k, 13→6 −₹6.5k).
- Why it cannot work: at lot 65 a target nets ≈ ₹500 − ₹220 charges = ₹280 (≈ ₹20 after 0.5-pt slippage, ≈ ₹260 for 8 fills), a stop ≈ −₹1,220
  (−₹1,480) → break-even win rate ≈ 81% (≈ 99% with slippage); actual 59–73%.
- **Filters** on the user's rule (static ₹1L; 20 entry features – VIX level / 5- and 10-day change, NIFTY 5/10/20-day move, realised vol, VIX − RV,
  distance from the 20-day average, opening gap, credit, credit ÷ width, strike distance, DTE – × quantile lines ≥ / ≤, at least 20% of the weeks kept;
  18 sets × 280 rules): some are positive before slippage (best +₹5–15k on 62–94 trades), only 2 of 5,040 after 0.5-pt slippage; walk-forward 2021–23 →
  2024–26 negative in 17 of 18 sets; the shuffle test is significant (p < 0.05) in 4 sets only, all CREDIT filters (credit or credit ÷ width ≥ the 70% line).
- **Credit filter on the %-of-credit grid** (part 3, 1,296 runs, weeks with credit ÷ width ≥ the 50% / 70% line): the one lead. 13→6 150-pt, 15:16,
  TP 15% / SL 75% of credit, credit ÷ width ≥ 50.2% (≈ 30% of weeks, credit ≈ 78 pts): 94 tr +₹38,078 / +₹16,938 after slippage / DD −₹5,259 / worst
  −₹3,391 / PF 2.57 / win 80% (73 targets, 1 stop); by year 2021 +₹9.1k, 2022 +₹13.5k, 2023 −₹2.4k (2 tr), 2024 +₹7.3k, 2025 +₹11.6k, 2026 −₹1.1k. But only
  TP 15% works (TP 25% −₹0.2k after slippage) and out of sample (line from 2021–23 = 49.7%, tested on 2024–26) 59 tr +₹12,624 / −₹636 after slippage.
  exp→exp 150-pt every 15 min TP 50 / SL 50, credit ÷ width ≥ 45.9%: 95 tr +₹30,435 / +₹10,175 after slippage, out of sample +₹9,748 after slippage – but
  only 9 of 108 TP/SL settings are positive after slippage and it holds into expiry day (≈ ₹1.4L margin). Mon→Fri 150-pt ≥ 48.7%: best +₹485 after slippage.
  At best ≈ ₹2–3k a year (2–3% on ₹1L) after slippage, fitted – below the RBI bond's 8%.
- **Target that clears costs** (part 4, user's point: target = ₹500 + that trade's charges + 0.5-pt slippage, so a target exit nets ≈ ₹500; trigger
  ≈ ₹920–1,000 at lot 65 ≈ 15 pts; stop ₹1,000 / ₹2,000; sheet "Net Rs500 target"). Results after charges AND slippage: no filter 0 of 36 runs > 0
  (best −₹1.0L); credit filter (C/W >= the 70% line) positive before slippage (+₹7–20k) but 0 of 36 after it (best 13→6 150-pt 15:16 SL ₹2,000:
  +₹20,417 before, −₹723 after, DD −₹7.9k); 2024–26 with the line from 2021–23: 1 of 36 > 0 (Mon→Fri 150-pt 15:16 +₹2,012 on 63 tr). A bigger target
  is reached less often (≈ half the filtered trades) – raising it does not fix the cost problem.
- **VERDICT:** the rupee target / stop makes the weekly IC worse, and no filter makes it tradable. The only signal is "trade the credit-rich weeks" (the
  monthly credit test); too thin to trade. Not adopted.
- Data note: 3 entries with a credit at or above the wing width (bad prints: Mon→Fri 150-pt 220307, 260323; 13→6 100-pt 210226) are left out of this
  study; the earlier reports above include them (engine net +₹13.6k / +₹5.0k) – their verdicts do not change.

### Rich credit AND a calm market – the monthly rulebook's two filters (12-Dec-2026)

User request: trade only the weeks with a **rich credit** and **no trend**. Script `analysis/rich_calm_filter.py` →
`output/weekly_ic/WIC_rich_calm_filter.xlsx` (cached data, all three timings, both widths, the 3 bad-print entries left out).

- **Filters** (known at the 11:16 entry): rich credit = credit ÷ hedge width (C/W) ≥ a line (50 / 60 / 70 / 80% quantile of that set's weeks);
  calm = |NIFTY 10-day move| ≤ 1–3% (NSE closes, the monthly rule's measure) or |5-day move| ≤ 0.75–2%.
- **Exits fixed in advance:** A = TP 50% / SL 100% of credit (monthly rule); B = TP 25% / SL 50%; C = no target / stop; D = ₹500 + charges +
  slippage target, ₹1,000 stop (the ₹1L rule). All at the 15:16 check. Every number below is **after charges and 0.5-pt slippage** unless stated.
- **Pre-declared rule P** (written down before the results): |10-day move| ≤ 2% AND C/W ≥ the 2021–23 median of that set – the monthly ±2% and
  "the richer half". It keeps 84–101 of ≈ 308 weeks (≈ 15 a year).

| Set (weeks kept by P) | A TP50/SL100 | B TP25/SL50 | C hold | D ₹500 net / SL ₹1k | Best before slippage |
|---|---|---|---|---|---|
| Mon→Fri 150 (89) | −₹21,161 | −₹16,230 | −₹21,084 | −₹14,383 | +₹5,957 (D) |
| Mon→Fri 100 (84) | −₹24,912 | −₹18,107 | −₹24,783 | −₹19,242 | +₹1,113 (B) |
| Exp→exp 150 (101) | +₹2,559, DD −₹65.7k | −₹39,085 | +₹8,226, DD −₹80.9k | −₹44,867 | +₹31,726 (C) |
| Exp→exp 100 (89) | −₹30,085 | −₹33,296 | −₹29,004 | −₹50,459 | −₹8,544 (C) |
| 13→6 150 (84) | −₹45,469 | −₹37,022 | −₹48,782 | −₹35,087 | −₹15,407 (D) |
| 13→6 100 (91) | −₹52,006 | −₹44,380 | −₹53,521 | −₹40,896 | −₹19,856 (D) |

For comparison, with no filter every set loses −₹95k … −₹1.93L after slippage.

- **P cuts the loss by 60–87%, but 22 of 24 combinations still lose after slippage.** The two that make money (Exp→exp 150, A and C) lost in each of
  2021, 2022 and 2023 (−₹12…−₹17k a year); all of the profit is 2024–26, mostly 2025 (+₹28k / +₹44k). Their drawdowns are −₹66k / −₹81k.
  Before slippage, P is about break-even in Mon→Fri: −₹70 … +₹70 a trade, against ≈ ₹230 a trade of slippage plus ≈ ₹220 of charges.
- **Most of the gain comes from the credit filter, not the move filter.** In calm weeks the loss per trade shrinks from the poorest to the richest fifth of
  C/W (Mon→Fri 150, A: −₹836 → −₹210 a trade; D: −₹706 → +₹26).
  The 10-day move does not separate the rich weeks: for Mon→Fri 150 the worst bucket is a 0 … +1% move (−₹728 a trade), against −₹306 after a rise
  of more than 2%. "Calm only" loses about the same per trade as no filter; it only trades fewer weeks of a trade that loses every week.
  13→6 is not helped by either filter: P is no better than random weeks (luck p 0.59–0.92).
- **Luck test (P against random weeks of the same number):** p ≈ 0.05–0.11 for Mon→Fri, 0.05–0.19 for Exp→exp 150 (0.19–0.47 at 100 pts) – somewhat better than chance, but measured
  against a base that loses heavily.
- **Most selective cells** (in sample, ≥ 30 trades): C/W in the top 20–30% and |10-day move| ≤ 1.5–2% keeps 30–42 trades (≈ 5–7 a year).
  - Best: Exp→exp 150, C/W ≥ 45.9% & |10d| ≤ 1.5%, A: +₹18,941, DD −₹9.5k (2021–23 −₹2.0k, 2024–26 +₹21.0k) ≈ 3%/yr on ₹1L.
  - Mon→Fri 150 at best: +₹811 (D). 13→6 150 at best: +₹2,608 (C).
  - Against chance: no better than the best of the same number of random filters (data-mining p 0.06–0.56; only rule D on Exp→exp gets p 0.02–0.05).
  - Neighbouring cells: mostly 0–1 of 4 positive (Exp→exp 150 A/C 3 of 4) – knife edges.
- **Walk-forward** (cell and its lines picked on one half, scored on the other; 48 tests): 13 positive.
  - Picked on 2021–23, scored on 2024–26: 11 of 24 positive, largest +₹8,042 (Exp→exp 150 A, 44 trades, DD −₹22.0k).
  - Picked on 2024–26, scored on 2021–23: 2 of 24 positive (+₹1,627 on 3 trades, +₹669).
- **Stale prints – not the cause:** entry legs with no real trade in the 15 minutes up to 11:16 – no week in Mon→Fri and Exp→exp, 1–2 of ≈ 308 in 13→6.
  The rich credit is real, not a stale hedge print.
- **VERDICT:** rich credit plus a calm market is the right direction – the same idea as the monthly credit test – and the credit side carries it. But
  it does not make the weekly IC tradeable after costs and slippage. At best it is break-even before slippage in Mon→Fri; the few positive cells are
  small (≈ 3%/yr on ₹1L, below the 8% bond) and come from 2024–26. Not adopted; do not re-test.

### Is there ANY rule that works? (12-Dec-2026, user request)

Scripts: `analysis/rule_search.py` → `WIC_rule_search.xlsx`; `analysis/pair_filter_search.py` → `WIC_pair_filter_search.xlsx`; `analysis/candidate_checks.py` →
`WIC_candidate_checks.xlsx`. All results after charges; "after slip" = 0.5 pt per leg per fill.

**Search:** 3 timings × 150 / 100-pt wings × 5 structures (iron condor, call spread only, put spread only, the spread with / against the 10-day trend) ×
144 exits (target 10–75% or none × stop 50–200% or none × planned exit or 1–2 days earlier) × every entry filter (VIX level / changes, NIFTY moves, realised
vol, VIX − RV, 20/50-day average, 250-day high, gap, entry-morning move, credit ÷ width, sold-leg IV, skew, strike distance) = 1,955,088 rules with ≥ 40
trades (390,960 of them condors). Then every PAIR of those filters on the condor: 64.7 million more.

**Prices:** real trades only (volume > 0; Breeze fills untraded minutes with placeholder prices), each spread capped at its width, entries with a credit above the
width dropped. With the engine's candle rule all six base runs reproduce exactly. The stricter prices change little (−₹5.4k to +₹2.0k); the Mon→Fri 150-pt base moves from
−₹52,349 to −₹65,527 because two impossible entries (7-Mar-2022, 23-Mar-2026; +₹13,564 together) are dropped.

1. **Without a filter the condor loses with every exit.** 0 of 864 settings are positive even before slippage: best −₹13,024, −₹81,904 after slip (13→6, 150-pt, TP 15 / SL 50).
2. **With one filter the best condor rules are what luck gives.** Best ₹53,973 after slip vs a typical best of ≈ ₹47,000 for the same search on shuffled weeks
   (p 0.23–0.29). 60 condor rules pass every screen (positive after slip, in both halves, at 1-pt slippage, ≤ 2 losing years, neighbouring lines) vs 31–39 on shuffled weeks
   (p 0.25–0.35). All 60 are Exp→exp 150-pt, from three filters: flat skew, rich put credit, VIX up the day before (C6, C7, C8 below).
3. **With two filters the same.** Best ₹78,454 vs ≈ ₹79,000–80,000 on shuffled weeks (p 0.53–0.56).
4. **The rules do not carry over.** Condor rules good in 2021–23 were positive in 2024–26 10% of the time (avg −₹12,178); good in 2024–26 → 2021–23 10% (avg −₹16,387).
   With pairs 19% and 13%.
5. **One-sided spreads:** only the PUT spread passes the screens more often than luck (4,538 rules vs ≈ 975 on shuffled weeks, p < 0.01; 3,959 of them Mon→Fri). Call spreads
   and spreads with / against the trend are within luck. Without a filter 0 of 3,456 one-sided settings are positive in both halves after slip.

**The strongest families, filter lines fixed on 2021–23 only** (so 2024–26 is a partial out-of-sample check – the families themselves were picked on all years):

| Rule | Trades | After 0.5 pt | 1 pt | 2 pt | 2021–23 / 2024–26 | Max DD | Verdict |
|---|---|---|---|---|---|---|---|
| C1 PUT spread, Mon→Thu, sold put IV ≥ 15.8%, TP 75 / SL 100 | 119 | +₹34,052 | +₹20,182 | −₹7,558 | +₹16,400 / +₹17,652 | −₹10,144 | holds – but not a condor |
| C2 the full CONDOR with the C1 filter, TP 50 / SL 100 | 119 | −₹35,270 | −₹63,010 | −₹1,18,490 | −₹20,125 / −₹15,145 | −₹38,444 | fails |
| C3 13→6 CALL spread, VIX − RV ≤ 3.1, SL 150 | 180 | +₹30,874 | +₹10,524 | −₹30,176 | +₹7,668 / +₹23,206 | −₹16,833 | fragile (17% of neighbours positive) |
| C4 Exp→exp PUT spread, NIFTY ≥ +0.4% by 11:16, SL 75 | 96 | +₹44,250 | +₹33,310 | +₹11,430 | +₹20,652 / +₹23,598 | −₹15,193 | fragile (33%; 2025 = +₹28k) |
| C5 Exp→exp spread against the 10-day move, rich credit | 225 | +₹21,884 | −₹3,216 | −₹53,416 | −₹3,551 / +₹25,435 | −₹41,334 | fails |
| C6 Exp→exp CONDOR, flat skew, TP 25, exit a day early | 84 | +₹12,660 | −₹7,240 | −₹47,040 | −₹1,085 / +₹13,745 | −₹13,542 | fails |
| C7 Exp→exp CONDOR, rich put credit, SL 75 | 157 | +₹34,222 | −₹918 | −₹71,198 | −₹20,691 / +₹54,913 | −₹37,443 | fails (2025 only) |
| C8 Exp→exp CONDOR, VIX up ≥ 1.7% the day before entry, SL 50, no target | 68 | +₹44,647 | +₹29,567 | −₹593 | +₹7,866 / +₹36,781 | −₹20,624 | holds – but pays less than the bond |

- **C8, the only condor rule that holds in both halves.** Sell the condor the morning after a weekly expiry on which VIX rose, hold to the next expiry. Not a one-line fluke: every
  line from +1% to +5% is positive in both halves (+₹25k…+₹55k). Against it: ₹33,256 of the ₹44,647 came in 2026 and 2021 (−₹9,554) and 2024 (−₹9,840) lost; it works only held to
  expiry (a day earlier +₹12k, two days −₹29k) and only in this timing (Mon→Fri −₹20k, 13→6 −₹24k); the engine's TP 50 / SL 100 gives +₹18.8k with 4 losing years; the best five trades
  are half the profit. It ties up ≈ ₹1.0 lakh of margin (estimate – doubled on expiry day) → ≈ ₹7.6k a year = 7.6%, below the 8.05% bond, with a ₹20.6k drawdown. One line looks strong
  (p 0.002), its filter family p 0.04, the whole condor search p ≈ 0.3 – after a search this wide it cannot be told from luck.
- **C1 is not an iron condor** – it is the put side alone, a bullish trade: weeks NIFTY rose +₹71,080, fell −₹37,028 (correlation 0.76). By year +₹12.3k /
  +₹2.1k / +₹2.0k / −₹1.8k / +₹2.2k / +₹17.3k. With the engine's exits (Fri, TP 50 / SL 100) +₹26,850; with 100-pt wings +₹17,299; the same spread in low put-IV
  weeks −₹46,206. It breaks even at ≈ 1.7 pts of slippage per leg per fill. Margin (estimate) ≈ ₹31k per lot → ≈ ₹5.8k a year. It trades 99 of the same 119 weeks as
  the weekly DC candidate R4 (call calendar in high-IV weeks; P&L correlation 0.46) – two versions of the same "after a volatile week NIFTY holds up" bet.
- **VERDICT:** the weekly iron condor has no rule worth trading. Unfiltered it always loses; filtered, the best rules are no better than luck, and the one that holds in both halves earns
  less than the bond. C1 and C8 are candidates only – NOT adopted. The only fair further test is data the search has not seen: 2019–20 weekly prices or paper trading.
- Not covered: three or more filters together, other sold deltas, wings other than 100 / 150.

### Rich-credit condor against the weekly double calendar (12-Dec-2026, user request)

Full table in `strategies/weekly_dc/README.md` (last section) and `output/weekly_dc/WEEKLY_IC_rich_vs_DC_vix.xlsx`. Mon→Fri 150-pt condor with credit ≥ 45% of the width: 210 weeks, +₹183 a trade before
costs, ₹446 of costs, −₹55,358 after all costs; the calendar in VIX > 15 weeks −₹17,193 (112), in "VIX rising or > 15" weeks −₹64,266 (177). In the 137 weeks both filters pick they tie
(−₹34,880 vs −₹31,223). Richer lines (richest 30%: −₹20,621; 20%: −₹24,395) and the other timings do not turn positive in both halves. Neither is tradeable.
