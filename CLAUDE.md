# CLAUDE.md – project context for Claude Code

## What this project is
Backtest automation for a NIFTY monthly iron condor that was first backtested on StockMock.
The engine replays the same 67 trades (same entry dates, expiries and strikes as StockMock) on
real 1-minute option prices from the ICICI Direct Breeze API and reconciles every trade.
Owner: beginner-to-intermediate systematic options trader, ₹3–5L capital, conservative,
target ~1–1.5%/month, capital preservation first. Explain trading/code decisions plainly.

Full user documentation: README.md. Settings: `shared/config.py` (index table, folders, calendar/holidays, lot sizes, entry/check
times, price rules, Breeze limits, costs) and `strategies/<strategy>/config.py` (that strategy's rules; re-exports the shared values).

## Weekly iron condor and weekly double calendar – on the branch `weekly-ic-dc`, not on `main` (user note, 13-Dec-2026)
- This work (10–13 Dec-2026) is pushed to GitHub on the branch `weekly-ic-dc` and can be resumed there in future for further analysis. The user chose to keep it off `main`: do not merge it unless asked.
- To resume: `git switch weekly-ic-dc` (commit or stash other changes first), then read strategies/weekly_ic/README.md, strategies/weekly_dc/README.md and the two "Weekly …" sections of that
  branch's CLAUDE.md; `git switch main` goes back. Candles (data/shared/cache) and reports (output/weekly_ic, output/weekly_dc) are git-ignored, so they stay in this folder on both branches.
- Where it stopped: on 2021 – Nov-2026 data neither strategy is worth trading after charges and 0.5-pt slippage; nothing adopted, do not repeat those tests. Open leads, candidates only: weekly DC
  rules R4 / R7 and 'VIX up > 10% in 5 days'; weekly IC rules C1 / C8. Next step there: a 2019–20 out-of-sample run with the rules fixed in advance (needs Breeze downloads by the user).

## Strategy rules (do not change without the user's explicit request)
- Entry at 11:16 (close of the 1-min candle labelled 11:16); next-month expiry. Forward test: 43 DTE = the Monday six weeks
  before a Tuesday expiry (`ENTRY_DTE`, `EXPIRY_WEEKDAY` in config, set 4-Oct-2026 at the user's request; next trading day if a
  holiday). Backtest history was 42–45 DTE (Thursday expiries until Aug-2025). If NSE changes the expiry day, update both.
- Sell ~30-delta CE + PE (strikes from StockMock report), buy 300 pts further out on both sides
  (`HEDGE_WIDTH`; was 200 = StockMock; changed 27-Sep-2026 at the user's request)
- One combined check per day at 15:16 (close of candle labelled 15:16); no intraday monitoring
- Exit all 4 legs: SL if P&L <= -100% credit, else TP if P&L >= 50% credit, else time exit on
  the last trading day on/before expiry − 18 calendar days (was 15; changed 27-Sep-2026 at the
  user's request). StockMock reference used 15 DTE (`REF_EXIT_DTE`).
- 1 lot at each expiry's lot size (`config.LOT_SIZES`: 75 up to the Jun-2021 expiry (fixed 29-Oct-2026) → 50 → 25 for Jun-2024..Jan-2025 expiries → 75 →
  65; 25 confirmed from NSE circulars 28-Sep-2026); no adjustment, re-entry
- Entry filter (adopted 28-Sep-2026 at the user's request): skip the month if |NIFTY 10-day move| >
  2.5% at the close before entry (`SKIP_IF_10D_MOVE_PCT`, `IC_TREND_FILTER=off` to disable). No other filters.
- Optional gap-up exit (built in 2-Oct-2026, OFF by default, `GAP_UP_EXIT_PCT` / `IC_GAP_UP_EXIT=1.0`): exit all
  legs at 15:16 on a day NIFTY opens >= 1% above the prior close (not the entry day). User's call to switch on.
- NOTE (user, 3-Oct-2026): a 1% gap-up is the early call-side warning – 5 of the 7 trades where NIFTY later closed
  above the bought call (all 7 losses) had a >= 1% gap-up first; with the gap-up exit max DD −₹7.5k → −₹5.5k and
  profit ₹66,052 → ₹68,023 (300-pt, filter). Late warning: NIFTY closing above the bought call (trades 30, 52 had no gap).

## Forward-test rule set (ADOPTED 10-Oct-2026; wide condor = 400-pt (VARIANT 3) since 18-Oct-2026, user's decision; README §1b; `FWD_*` in config)
Used by the forward-test skill only – `backtest.py` defaults stay the earlier rule above (300-pt, ±2.5%), kept as the comparison.
- Evening before entry: 10-day move (NSE official closes). At 11:16: net credit of the 400-pt condor (30Δ sold legs, hedges 400 pts
  out) = the credit test (`FWD_SIGNAL_WIDTH` = 400) and, when rich, also the trade.
- |move| <= 2% AND that credit >= 180 pts (45% of 400) → 400-pt IC (`FWD_WIDE_WIDTHS` = [400], "variant 3"), **target 60%** of credit.
- |move| <= 2% AND credit 160–180 pts (40–45%) → 300-pt IC, target 50%.
- else skip. **Minimum-credit floor:** no IC of any width when the 400-pt credit is below 160 pts.
- Stop 100% of credit, 15:16 daily check, 18-DTE time exit, 1 lot, fallback strikes – unchanged.
- PUT CREDIT SPREAD in the condor-skipped months (ADOPTED 27-Oct-2026, user's decision; `FWD_PCS_*`): sell ~20Δ put, buy 200 pts lower,
  TP 50% / SL 100% of its own credit, same entry/check/exit; skip the month if 10-day move > +2.5% and last 5 days <= +1%. 300-pt
  hedge = shadow log (₹16.3k vs ₹12.1k 2021–26 but ≈ ₹16.8k vs ₹11.0k max loss/lot – beyond 2–3%); review with the condor width.
  Combined 2021–26 (corrected 29-Oct-2026: lot fix, trades 38/41/45): 61 of 68 cycles traded (37 IC + 24 PCS; 5 skipped by the 5-day filter,
  2 no Breeze data), ₹103,880 / DD −₹5,523 / PF 5.54 (300-pt PCS ₹109,510); 2019–20 20 tr ₹12,963; 2019–26 81 tr ₹116,843. PCS SIZE = 1 LOT (user
  decision 29-Oct-2026): 2 lots ≈ ₹22k max loss = 4.4–7.4% of ₹3–5L (2019–20 PCS DD −₹10.6k at 2 lots); revisit at the 6–12-month review. Tools: `filter`
  prints the 5-day move and the PCS verdict; `strikes` prices the 200/300 put spreads when the condor is skipped; `check` handles a
  journal row with empty CE legs; template has structure, move_5d_pct, pcs_credit_200/300_pts.
- RULE C (ADOPTED 28-Nov-2026, user's decision; README §1b; `FWD_DC_*`): in a month the condor skips – 5-day-filter skip → no trade; else India VIX (close
  before entry) >= 15 → DOUBLE CALENDAR (sell the expiry month's ~30Δ CE + PE, buy the same strikes in the next monthly expiry; TP +50% / SL −100% of the
  debit; far-month bid-ask <= 3% of mid else a 0.20–0.40Δ round strike; none → 20Δ/200 PCS fallback); VIX < 15 → NO TRADE (PCS shadow-logged), EXCEPT
  (ADOPTED 1-Dec-2026, user's decision, `FWD_CC_*`) VIX < 15 after a 10-day rise > +2% ("group A") → CALL CALENDAR (sell front ~30Δ CE, buy the same strike next
  monthly expiry, TP +50% / SL −100% of the debit, DC strike search; no fair price → no trade) with the 20Δ/200 PCS shadow-logged beside it; review at
  6–12 months which one to keep; `FWD_CC_MIN_5D_PCT` (5-day > +1%) built but OFF. Group A backtest CC 10 tr ₹13,422 vs PCS ₹5,980; rulebook ₹1,90,685 / DD −₹5,523;
  CC max loss = debit (≈ ₹12k at lot 65 on 1-Dec-2026). Backtest
  2019–26 ₹1,77,265 / DD −₹5,523 (old IC + PCS ₹1,15,668 / −₹7,675); 19 DC trades, all won – paper-trade it. Monitoring added the same day (improvements 1, 6, 7):
  journal columns vix_entry / nifty_entry / margin_rs / back_expiry / exit_bidask_*; `ic_tools.py fills` (slippage vs mid, return on margin) and `account`
  (closed trades, drawdown vs the ₹15,000-per-lot review line `FWD_DD_REVIEW_RS`, average slippage vs 0.5 pt, margins); `check` prints the account line and
  handles DC rows; `strikes` prints the NIFTY level check (22,500, warn at ±20%, `FWD_LEVEL_*`) and prices the DC from NSE's two chains. Chat edition rebuilt.
- NOTE: the earlier rule (300-pt IC whenever |move| <= 2.5%) is the SHADOW LOG – record every month what it would have done.
- IRON FLY SHADOW LOG (15-Dec-2026, user's decision; `FWD_IF_*`; README §1b): in every 300-pt condor month also price and log an iron fly – sell the
  round-100 call + put nearest NIFTY at 11:16, wings 700 pts out, target 20% of its credit, NO stop, same check / 18-DTE exit; NOT traded, not in the
  account. `strikes` prints it (backtest fallback strikes) and the shadow row (trade_id …S, structure IF, hedge_width 700); `check` handles IF rows
  (20% target, no stop); chat edition rebuilt. Backtest in those 19 months 2021–26 fly ₹60,505 vs 300-pt IC ₹26,667; review at 6–12 months.
- USER DECISIONS: 11-Oct-2026 one ±2% limit for all widths (was ±1.5% for 300-pt); 12-Oct-2026 first "variant 5 and 6 in place of variant 3", then the same
  day "finalise version 6" → 600-pt only on rich months (500-pt can be logged again via FWD_WIDE_WIDTHS = [500, 600]). Do not re-open
  thresholds or widths unless the user asks.
  18-Oct-2026: user switched the wide condor back to 400-pt – rule of thumb "maximum loss 2–3% of the account" (400-pt ≈ ₹13.6k/lot =
  2.7% of ₹5L; 600-pt ≈ ₹22.5k = 4.5–7.5% of ₹3–5L). REVIEW the width after 6–12 months of forward testing (≈ Apr–Oct 2027).
- Backtest 2021–26 (NSE closes, same 36 months = 17 rich + 19 at 300-pt; net / DD / PF / 0.5-pt slip): 400-pt (variant 3) ₹85,729 /
  −₹5,523 / 5.67 / ₹77,669; 500-pt (variant 5) ₹100,287 / −₹5,523 / 6.47 / ₹92,227; 600-pt (variant 6) ₹114,939 / −₹5,523 / 7.23 / ₹106,879.
  Max possible loss on a rich-month trade at lot 65 ≈ ₹13.6k / ₹17.9k / ₹22.5k – never tested: no rich month lost more than ≈ ₹2k.
  2019–20 only run at 400-pt (4 tr +₹7,040). 2019–26 at 400-pt: 40 tr ₹92,768 / −₹5,523.
- SMALL PRINT (README §1b, keep in mind when quoting the numbers): trade 24 (Dec-2022, no Breeze data) would have been a 300-pt trade
  (move −0.09%, StockMock credit 177.7 pts = 44.4%, StockMock −₹1,925 gross) → 2022 a small losing year, DD ≈ −₹5.8k. Trade 35 (Nov-2023
  stop) is skipped at +2.01%; at 2.00% it is a 300-pt trade −₹7,243 → DD −₹7.4k. Trade 38 also 2.01% (harmless); 43 at 2.05% (winner
  missed); 4 and 31 in at 1.96%. Floor: trade 30 in at 40.05% (−₹3,731), 31 at 40.5%, 45 out at 39.6% (+₹859, odd hedge print). 45% line:
  53 at 45.7% (wide), 22 / 55 at 44.4 / 44.5% (300-pt, smaller losses). Trade 67 passes everything (move −0.07%, 43.6%). Thresholds
  fitted; ≈6 trades a year.
- Tools (18-Oct-2026): ic_tools.py `strikes` prices the 400-pt condor (credit test and trade) and the 300-pt condor; `check` uses
  the 60% target for any condor >= 400 pts wide; journal template has credit_400/500/600/300_pts.
- Oct-2026 cycle (entry Mon 12-Oct-2026, expiry Mon 23-Nov-2026): 10-day move −2.35% → forward-test rule SKIPS; the earlier
  rule would TRADE the 300-pt IC → shadow-log it (time exit Thu 5-Nov-2026).

## Key lessons (user asked 3-Oct-2026 to keep these as notes – do not re-test; full list in README §1a)
- Call side: once NIFTY closes above the bought call the trade loses – 7/7 (with filter 4/4). 1% gap-up is the early
  warning (5 of those 7). Gap-up exit: 300-pt ₹68,023 / −₹5,523; 400-pt ₹88,148 / −₹6,976.
- Put side: no rule separates losers from winners (sold put crossed → 20/28 still profit); put-side exits double the DD.
- 400-pt hedges = more profit with a bigger drawdown (₹83,114 / −₹9,814 vs ₹66,052 / −₹7,527); gap-up exit helps both.
- 2019–2020 (out-of-sample, 7-Oct-2026): the same rules LOST money – with filter −₹7,579 on 15 trades, max DD −₹18,795 (lot 75);
  no filter −₹34,106. Expect a drawdown near ₹19k per lot; 2021–26 (₹66,052 / −₹7,527) was a kinder period.
- Overlay (18-Nov-2026, 5.66 yrs, 0.5-pt slip): rulebook alone 10.9%/yr vs RBI bond 8.06%; current plan (₹50k Liquidcase + ₹50k index fund + ₹50k idle cash + rulebook) 17.3%/yr, DD −6.9%
  – the drawdown is the index fund, not the options; all-liquid collateral 17.1% / −3.75%; idle ₹50k costs ≈ 2.1 pts. Daily-marked rulebook DD −₹8.9k (closed-trade −₹5.5k). Trend timing lost to buy-and-hold.
- When a test is finished, add its conclusion to README §1a/§7 so the user does not repeat it.

## Decisions already made (with the user)
- Price rule: exact-minute candle close. Fallback: last traded candle earlier that day
  (FFILL/STALE), then first candle after (AFTER), flagged in Data_Quality. Entry leg with no
  Breeze price → StockMock price (REF).
- Time exit rolls to the previous trading day when the exit-DTE date is a weekend/holiday
  (confirmed: trade 62 → 13-Mar-2026, trade 67 → 11-Sep-2026 because 14-Sep-2026 was a holiday).
- Diwali Muhurat sessions (`config.MUHURAT_DAYS`) are non-trading days for the strategy: no daily
  check, never a time-exit day. Add each new year's date when NSE announces it.
- 18 DTE chosen after tests (27-Sep-2026, 200-pt hedges, 67 trades): net ₹18.4k → ₹26.8k, net max DD −₹17.9k → −₹9.3k,
  1 condor at a time. Rejected: TP 40%, SL 50/75%, SL 50% + 18 DTE, TP 40% + SL 50%. No TP/SL/DTE
  value reduced the 18-DTE drawdown further. Result is sensitive (17 and 21 DTE worse) – paper trade.
- Cached candles: 200-pt legs cover entry → StockMock exit (~15 DTE); 300-pt hedges cover entry →
  max(18 DTE, StockMock exit). Earlier exits need no download.
- Final setup (27-Sep-2026): 300-pt hedges + 18 DTE + SL 100% + TP 50%. Net ₹38,581 on 61 trades,
  net max DD −₹11,860, largest loss −₹8,529 (200-pt, same trades: ₹23,108 / −₹9,286 / −₹5,834).
  Rejected for 300: SL 50/60/75/80%, exit DTE 15–17 and 21–30. Both widths best at 18–20 DTE.
- `HEDGE_WIDTH` (env `IC_HEDGE_WIDTH`, default 300; `REF_HEDGE_WIDTH` = 200 StockMock) moves both
  bought legs; 200 and 300 are cached, other widths need their own download.
- With 300-pt hedges trades 1, 24, 29, 30, 31, 33, 57 had no usable price at entry; the fallback rule now
  moves them to the nearest priced strikes (24 still has no data).
- Slippage is the biggest sensitivity: 1 pt/leg → 300-pt ≈ ₹11k net, 200-pt negative.
- Trade 23 was exited manually in StockMock → expected reconciliation mismatch.
- April-2026 cycle is not traded (StockMock had no data).
- Trade 9 (Sep-2021) has thin data – judge it using Data_Quality.
- NIFTY daily close for the 10-day filter = NSE's OFFICIAL close (last-30-minute average), from NSE's daily index file
  (archives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv, "Nifty 50" / "Closing Index Value") – backtest file
  data/shared/nifty_daily.csv via `fetch_index_nse.py`, forward test via ic_tools.py (same file, read live). Switched from Breeze daily
  candles (last traded value) on 11-Oct-2026 after the user's cross-check; `download.py --index` only fills missing days.
- Option-price data source: ICICI Breeze (free, exact strike+expiry, 1-min). Probe run confirmed coverage
  2022–2026 fully, 2021 mostly; prices within a few tenths of StockMock; net credit within ~1.5 pts.
- Costs modelled approximately in `config.COSTS` (~₹250 per condor); report gross and net.

## Layout
- REORGANISED 11-Nov-2026 (user request; README §2): `shared/` = code every strategy uses (`config.py`, `breeze_client.py`, `breeze_data.py`,
  `calendar.py`, `pricing.py`, `spread_sim.py`, `nse_index.py`; `shared/scripts/login_url.py`, `fetch_index_nse.py`). `strategies/<name>/` = one
  folder per strategy with its own `config.py` (`from shared.config import *` + rules), engine, `scripts/` (entry points) and `analysis/`.
  `strategies/iron_condor/`: `config.py`, `common.py`, `downloader.py`, `engine.py`, `export.py`, `fallback.py`, `probe.py`, `strikes.py`, `cli.py`,
  `tradeset.py`; scripts `backtest.py`, `download.py`, `select_strikes.py`, `export_prices.py`, `make_trades.py`, `probe.py`; analysis = the former
  git-ignored output/scripts (`pcs_trade_detail.py`, `rulebook_sim.py` (was p7), `second_entry_sim.py` (was p8), `pcs_lib.py`, download scripts).
  `strategies/batman/` = skeleton (rules being finalised). Data per strategy in `data/<name>/`; market data all strategies use in
  `data/shared/` (cache, daily index files, calendar; moved there 11-Nov-2026 at the user's request); reports in `output/<name>/`. Moved with git mv; NIFTY reports checked IDENTICAL before/after (main, 400-pt TP60 no filter,
  2019–20, BANKNIFTY, leg prices, put-spread workbook) and smoke test passes. Run every script from the repo root.
- Reference data (committed): `data/iron_condor/reference/ic_reference_trades.csv`, `ic_reference_legs.csv`,
  `stockmock_export.xlsx`; validation workbook in `docs/`
- Generated (git-ignored): `data/shared/cache/` (1-min candles, shared), `data/shared/nifty_trading_days.csv`, `output/` (`output/iron_condor/`, `output/batman/`)

## Batman strategy (strategies/batman/; rules agreed 11-Nov-2026, NOT backtested yet)
- Unhedged first: per side buy 1 lot ~20Δ, sell 2 lots ~16Δ (Black-Scholes at 11:16, distinct strikes); entry Monday 11:16 at 43 DTE (condor
  dates), every month (no filter); one 15:16 check incl. entry day, stop before target; TP / SL = +4% / −4% of the capital used by the trade (k × NIFTY × lot; corrected 13-Nov-2026, see entry below);
  time exit 18 DTE to start (to be tested); 2021–26 (68 cycles) + 2019–20. Margin estimate = MARGIN_K × NIFTY × lot, k calibrated from one live
  Kite basket margin – OPEN. Unlimited risk (one uncovered sold lot per side) – hedged variant (far wing) is the next test, then exit-DTE and
  the condor's 10-day filter. Settings in strategies/batman/config.py; notes in strategies/batman/README.md.
- 11-Nov-2026 user decisions: nearest-delta strikes (our Black-Scholes, option A), 2021–26 only (no 2019–20 yet), STATIC capital ₹2.5L →
  TP = SL = ₹10,000 every month (margin-scaled k = 0.159 set aside). StockMock sample (trade 66, 13-Jul-2026) reproduced on Breeze: +₹6,052
  vs +₹6,039; our 16Δ call = 25300 (StockMock 25200, both ≈ 0.16). Code built: strategies/batman/{common,strikes,downloader,engine}.py +
  scripts; shared/options_math.py (bs, implied_vol moved from the condor picker); shared/spread_sim.run(detail=True). Needs: select_strikes
  (~146 calls) + download --exit-dte 7 (~700 calls) by the user. A provisional run on cached strikes only (not final) showed a large
  drawdown (≈ −₹46k) with losses running past the ₹10k stop (8 stops, worst −₹23k, trade 35) – confirm after the real run.

UNHEDGED BATMAN 2021–26, FIRST RESULT (13-Nov-2026; strike set b20_16 picked by the user's run 13-Nov; per side buy 1 ~20Δ, sell 2 ~16Δ;
TP / SL ₹10,000 (4% of static ₹2.5L), 15:16 check, 18 DTE; output/batman/BATMAN_unhedged_backtest_report.xlsx): 66 tr (24 and 2603 no data) net ₹93,264 /
gross ₹115,895 / costs ₹22,632; 52 W / 14 L; 4 targets / 8 stops / 54 time exits; max DD −₹33,842; worst −₹23,258 (35, Nov-2023 rally); avg win ₹4,516 vs
avg loss −₹10,111; PF 1.66; 0.5-pt slip ₹71,544. All 8 stops ended beyond the ₹10k stop (−₹11.0k…−₹23.3k: 35, 62, 11, 52, 21, 14…) – one check a day
lets an uncovered short lot run. By year: 2021 +₹20.0k, 2022 −₹6.6k, 2023 +₹6.8k, 2024 +₹25.6k, 2025 +₹31.1k, 2026 +₹16.4k. Versus the condor rule (IC
₹90,667 / DD −₹5,523; rulebook ₹103,880 / −₹5,523): about the same profit for ≈ 6× the drawdown and 4× the worst trade. Sample trade 66 +₹6,149 vs
StockMock +₹6,039 (16Δ call 25300 vs 25200). Data downloaded to 7 DTE as well. Hedged variant (30Δ / +100 / +600) added 13-Nov – next.

UNHEDGED BATMAN EXIT-DTE LADDER (13-Nov-2026, same strikes and ₹10k TP/SL; output/batman/BATMAN_unhedged_backtest_report[_x<DTE>].xlsx; n / net / max DD /
worst / W-L / targets-stops-time / PF / 0.5-pt slip): 18 DTE 66 / ₹93,264 / −₹33,842 / −₹23,258 / 52-14 / 4-8-54 / 1.66 / ₹71,544; 15 ₹94,870 / −₹38,119 / 1.58;
12 ₹93,973 / −₹45,998 / 1.56; 10 ₹86,089 / −₹54,398 / 1.50; 7 ₹122,428 / −₹42,843 / 1.71 / ₹100,708. Every exit day: worst −₹23,258 (trade 35) and one losing
year; later exits add stops (8 → 12) and deepen the drawdown – the uncovered lot is the problem, not the exit day. Not adopted.

UNHEDGED BATMAN + ±2.5% 10-DAY FILTER (13-Nov-2026, user request; new option backtest.py --filter X, NSE closes; 22 months skipped, 45 trades;
output/batman/BATMAN_unhedged_backtest_report[_x<DTE>]_f2.5.xlsx; net / max DD / worst / W-L / PF / 0.5-pt slip, no filter in brackets): 18 DTE ₹99,973 /
−₹28,632 / −₹23,258 / 38-7 / 2.34 / ₹85,183 (₹93,264 / −₹33,842); 15 ₹120,451 / −₹26,796 / 2.56 (2 losing years); 12 ₹126,038 / −₹26,796 / 2.66;
10 ₹130,557 / −₹26,796 / 2.75; 7 ₹144,087 / −₹26,796 / −₹23,258 / 37-8 / 2.92 / ₹129,297. The filter removes the Feb-2026 (−₹18.9k) and Apr-2025
(−₹12.6k) stops and lifts profit at every exit day, but the drawdown stays ≈ −₹27k (5 stops remain: 35 at +2.01%, 11, 21, 14, 51 – all inside
±2.5%, all past −₹10k) and 2022 loses at every exit (−₹3.4k…−₹11.3k). Versus the condor rule (₹90,667 / −₹5,523): more profit, ≈ 5× the drawdown.

UNHEDGED BATMAN – ENTRY FILTERS TO CUT THE LOSERS (13-Nov-2026, user request; 66 trades 18 DTE / 7 DTE; n / net / max DD / worst). NO ROBUST FILTER.
The 11 big losers (< −₹5k) are 4–9% one-way moves AFTER entry (6 down, 5 up; move entry→exit avg −0.75% losers vs +1.0% winners) – same as the condor.
Known at entry, losers ≈ winners: VIX 15.7 vs 15.2, sold-leg IV 0.13 vs 0.13, put skew 0.05 vs 0.04, sold call 5.5% vs 5.6% above spot, sold put 4.9%
vs 4.9% below, 20-day move, 50-DMA, distance from the high, credit, condor C/W (corr with P&L all |r| <= 0.2). Filters, 18 DTE alone | with ±2.5%:
±2% 37 / ₹103,128 / −₹32,276 / −₹15,395; VIX not down >10% 47 / ₹99,451 / −₹23,258 | 36 / ₹87,995 / −₹23,258; VIX not down >8% 37 / ₹107,440 / −₹23,258;
VIX−RV>=1 46 / ₹111,889 / −₹21,244; C/W400>=45 34 / ₹91,286 / −₹28,545 | 24 / ₹84,668 / −₹19,547; credit>=120 pts | 22 / ₹71,438 / −₹13,237. Best-looking:
bought→sold CALL STRIKE GAP >= 150 pts & ±2.5% 30 / ₹119,107 / −₹11,791 / −₹11,791 (7 DTE ₹155,108 / −₹11,791) – REJECTED as an artifact of 50-pt strike
spacing: gap 150 had the MOST losers (8 of 23 vs 5 of 26 at 100), and the continuous versions (sold-call distance, call IV) separate nothing; it
works only by dropping 35, 11, 14, 62. Remaining stops still pass −₹10k (one check a day, uncovered lot). Verdict: filters cannot fix the unhedged
Batman; the condor rule (₹90,667 / −₹5,523) stays clearly better. Next: the hedged Batman (capped loss).

BATMAN TARGET/STOP = 4% OF CAPITAL USED PER TRADE (13-Nov-2026, user correction: not a fixed ₹10,000). Capital used = k × NIFTY at 11:16 × lot,
k from the user's StockMock samples: unhedged ₹2.5L / (24,141 × 65) = 0.159, hedged ₹1.9L / (24,147 × 65) = 0.121 (BATMAN_CAPITAL / --capital margin|static;
static = fixed ₹2.5L, the earlier runs, reports renamed …_static.xlsx). Unhedged capital ₹87k (2024, lot 25) … ₹310k (2025, lot 75), avg ₹1.80L →
target = stop avg ₹7,188 (₹3,493–12,401). Unhedged results with it (n / net / max DD / worst / W-L / targets-stops-time / PF): 18 DTE 66 / ₹102,835 /
−₹42,924 / −₹18,899 / 50-16 / 10-14-42 / 1.77; ±2.5% 45 / ₹117,592 / −₹24,340 / −₹15,395 / 2.99; 15 DTE ₹97,230 / −₹39,894 (±2.5% ₹113,587 / −₹24,206);
12 DTE ₹104,158 / −₹39,963 (±2.5% ₹119,878 / −₹24,206); 10 DTE ₹106,215 / −₹40,620 (±2.5% ₹124,262 / −₹24,206); 7 DTE ₹125,869 / −₹39,435 (±2.5% ₹132,867 /
−₹24,206). Smaller targets and stops = more targets and more stops; drawdown still 4–8× the condor rule's −₹5,523. Conclusion unchanged.

HEDGED BATMAN 2021–26 (13-Nov-2026; strike set h30_100_600 picked by the user's run; per side buy 1 ~30Δ, sell 2 at +100 pts, buy 1 wing at +600 from the
bought leg; 12 months on the next-nearest 30Δ strike (a leg unpriced), 64 run (24, 30, 53, 2603 no full strike set); target = stop = 4% of capital used
(0.121 × NIFTY × lot, avg ₹5.4k, ₹2.7k–9.4k); output/batman/BATMAN_hedged_backtest_report[_x<DTE>][_f<X>].xlsx; n / net / max DD / worst / W-L / PF /
0.5-pt slip). NO FILTER: 18 DTE 64 / ₹44,739 / −₹31,612 / −₹9,431 / 44-20 / 1.45 / ₹16,779; 15 ₹58,128 / −₹31,892; 12 ₹38,508 / −₹40,233; 10 ₹38,249 /
−₹44,280; 7 ₹34,145 / −₹39,301. ±2.5%: 18 43 / ₹77,418 / −₹18,370 / −₹7,473 / 3.12; 15 ₹93,314 / −₹16,938 / 3.22; 12 ₹82,233 / −₹18,129; 10 ₹89,708 / −₹17,869;
7 ₹74,556 / −₹16,819. ±2%: 18 35 / ₹78,667 / −₹12,077 / −₹7,473 / 4.42 / ₹62,947; 15 ₹88,179 / −₹10,644 / 4.09 / ₹72,459; 12 ₹76,691 / −₹12,333; 10 ₹83,899 /
−₹11,575; 7 ₹68,917 / −₹11,194. Every variant has 2022 as a losing year. Worst trades 62 −₹9.4k, 50 −₹9.3k, 52 −₹9.1k (the filters skip these), 11 −₹7.5k.
VERSUS THE FINALISED CONDOR RULE (±2% + credit test, 37 tr ₹90,667 / −₹5,523 / worst −₹5,523 / PF 5.94 / slip ₹82,307 / no losing year): the best hedged
Batman (±2%, 15 DTE – picked after seeing the results) makes about the same (₹88,179) with twice the drawdown (−₹10,644), a bigger worst trade (−₹7,473),
PF 4.09, more slippage cost (16 lots per trade vs 8) and higher margin (≈ ₹1.9L vs the condor's). Much better than the unhedged Batman; condor still
better. Sample month: our 30Δ strikes 24850/23750 vs StockMock's 24700/23700, credit ₹8,317 vs ₹9,107. Not adopted.

HEDGED BATMAN – LOSERS AND EXTRA FILTERS (13-Nov-2026, user request; no-filter runs, 18 and 15 DTE). 20 losers −₹98,907 (12 stops −₹4.8k…−₹9.4k)
vs 44 winners +₹143,646. Losers = 3–8.6% one-way moves after entry (both directions). At entry only the 10-day move differs (avg +1.53% vs +0.83%;
10 of 12 stops followed a 10-day RISE); VIX, VIX change, realised vol, VIX−RV, skew, strike distance, credit, condor C/W, 50-DMA, distance from high
all ≈ equal (|corr| <= 0.2). Filters, 18 DTE | 15 DTE (n / net / max DD; worst): ±2% 35 ₹78,667 −₹12,077 | ₹88,179 −₹10,644; ±1.5% 24 ₹64,203 −₹7,473 |
₹67,372 −₹7,473 (no losing year; DD = trade 11); up <= +1.5% only 33 ₹63,299 −₹9,057 | ₹65,269 −₹9,057; 10-day range <= 3% 35 ₹53,668 −₹9,271 | ₹71,589
−₹8,476; ±2% & 10-day range <= 3% 25 ₹52,959 −₹7,473; ±2% & rv20 <= 14 26 ₹62,705 −₹7,473; ±2% & C/W400 >= 45 (= the condor's rich months) 17 ₹53,830
−₹4,996 | ₹57,659 −₹4,996 – the 400-pt condor made ₹64,000 / −₹1,558 in those months; ±2% & credit >= 120 pts 21 ₹60,462 −₹8,898. VIX <= 18, VIX−RV, 5-day move:
worse. VERDICT: only the 10-day move matters; tightening it (±1.5%) or adding a calm-range filter brings the DD to ≈ −₹7.5k but cuts profit to ₹54–67k,
still below the condor rule (₹90,667 / −₹5,523). No filter makes the hedged Batman beat the condor on both profit and drawdown. Not adopted.

IC vs HEDGED BATMAN TRADE BY TRADE ON THE RICH MONTHS (13-Nov-2026, user request; ±2% & 400-pt C/W >= 45% = 18 months, Batman has 17 (53 no strikes);
output/batman/IC_vs_hedged_batman_rich_months.xlsx; n / net / W-L / avg win / avg loss / worst = max DD / PF). IC 400-pt TP60: 18 / ₹64,001 / 15-3 / ₹4,443 /
−₹879 / −₹1,558 / 25.3 (17 common ₹60,356). Batman 18 DTE: 17 / ₹53,829 / 16-1 / ₹3,677 / −₹4,996 (21, Sep-2022 −5.5% fall: IC +₹638) / 11.8; 15 DTE ₹57,659 /
15-2 / −₹4,996. IC better on 10 of 17. Batman wins: 42 (Jun-2024 election week, target in 3 days +₹2,717 vs IC −₹1,558), 7, 32 (NIFTY drifted 2–3.5%
towards a sold strike), 49, 4. IC wins: 21 (−₹5.6k gap), 3 (Batman target day 3 +₹5.1k vs IC +₹7.8k), 54, 10, 25. Credit 191 vs 138 pts; max loss
at expiry (400 − credit) avg ₹11.3k vs ₹14.3k per lot; Batman 8 lots / 16 fills vs 4 / 8; capital used avg ₹1.33L. By year 2022: IC +₹2.5k, Batman −₹3.8k.
Verdict: in the same months the condor makes more with a third of the worst loss; Batman not adopted.

WHEN IS THE HEDGED BATMAN BETTER THAN THE CONDOR? (13-Nov-2026, user question; 63 common months 2021–26, no filter, Batman 18 DTE vs IC 400-pt TP60;
Batman ₹41,332 vs IC ₹73,120, Batman better in 26 of 63). Only AFTER the fact: NIFTY move entry→exit 2–4% → Batman better in 10 of 16 (₹−279 vs ₹−8,111);
< 2% → IC better (22 of 32); > 4% → Batman loses more (−₹77k vs −₹52k). Fast IV collapse (trade 42, target day 3) – 1 case. NOT PREDICTABLE at entry:
corr of (Batman − IC) with every entry feature |r| <= 0.2 (VIX, VIX change, rv20, VIX−RV, 10/5/20-day move, 50-DMA, range, C/W, skew, strike distance); no
tercile of any feature where Batman beats the condor in total (falling VIX: Batman −₹12.3k vs IC +₹11.9k). Event months (7 budgets, 4 state elections,
India 2024, US 2024) ≈ identical (budgets ₹26.9k vs ₹27.3k). Verdict: no deployable 'Batman month'; do not re-test.

HEDGED BATMAN – EARLY STOP FROM THE PREVIOUS DAY'S 15:00–15:15 READING (13-Nov-2026, user idea; NOT ADOPTED, do not re-test). Rules on top of the
4% stop / target: exit at 15:16 when P&L at 15:00 (or the 15:00–15:15 average) <= −40/50/60/75% of the stop; same warning → exit next day 09:20;
NIFTY at 15:15 beyond a sold strike (+0/100/200) → exit. Simulator reproduces the engine (₹44,739 / ₹58,128). Every rule cuts profit and almost none
lowers the drawdown (n / net / DD, 18 DTE): no filter base 64 ₹44,739 −₹31,612 → warn 15:00 −50% ₹24,913 −₹30,748, others ₹3.8k–₹39k / −₹34.2k…−₹50.9k;
±2% base 35 ₹78,667 −₹12,077 → best ₹42,549 −₹10,954 (warn 15:00 −50%), others −₹11.3k…−₹16.5k at ₹31–57k; ±2% & C/W45 base 17 ₹53,830 −₹4,996 → every rule
₹44–50k / −₹6.4k…−₹8.8k (worse). 15 DTE the same. WHY: of the 13 stops (18 DTE, no filter) only 6 were below −50% of the stop the day before (16, 21,
48, 52, 62, 8) and those overshot little (−100…−111%, except 16 −147%); the big overshoots came in ONE day from a calm reading (11: −42% → −159%, 15:
−44% → −142%, 12: −22% → −114%, 50: −23% → −103%). And a warning hits recoverers: warn 15:00 −50% exits 22 trades, 8 of them base winners (+₹15.0k) –
early-exit total −₹79.3k vs −₹59.5k base for the same 22. Only intraday monitoring could cut the one-day jumps (not tested; breaks the one-check rule).

HEDGED BATMAN – VARIANTS TO CUT THE DRAWDOWN, CACHED-DATA PASS (13-Nov-2026, user request; simulator = shared/spread_sim, reproduces the engine; n / net /
max DD; no filter | ±2% | ±2% & C/W45; base 18 DTE 64 ₹44,739 −₹31,612 | 35 ₹78,667 −₹12,077 | 17 ₹53,830 −₹4,996). TARGET/STOP (% of capital): TP5 SL4 ≈ base
(₹45.7k | ₹80.9k −₹12,077 | ₹56.0k −₹4,996); TP3 SL4 ≈ base; tighter stops (SL 2–3%) much worse (more stops, same worst trade). WING +300 from the bought leg
(max loss ≈ 66 pts): credit 34 pts (126) → ₹−5.4k −₹15.0k | ₹15.6k −₹2,791 | ₹13.0k −₹734 – a smaller trade, not a better one (profit ÷ DD 5.6 vs 6.5 at ±2%).
Wing +400 / +500 only on the cached subsets (rich months: +500 9–10 tr ₹22.6k −₹744 vs +600 ₹26.2k −₹4,996; +400 12 tr ₹14.5k −₹1,837 vs ₹35.6k) – needs
downloads to judge (strike sets h30_100_400 / h30_100_500 created; 107 / 130 calls to 18 DTE, 128 / 162 to 15 DTE). SOLD +200 (41 cached tr): credit 33 pts,
profit cut like the +300 wing. ONE SIDE: call side alone in rich months 17 ₹28,294 −₹1,649 (put side ₹24,550 −₹10,623 – the put side is the drawdown there;
no filter the call side is worse); 'put side only after a 10-day rise > 0.5/1/1.5%' worse everywhere. Nothing tested so far beats the condor
(₹64,001 / −₹1,558 in the rich months; rule ₹90,667 / −₹5,523).

HEDGED BATMAN WITH A CLOSER WING – 600 / 500 / 400 PTS BEYOND THE BOUGHT LEG (13-Nov-2026; wing 400/500 downloaded by the user; variants hedged_w500 /
hedged_w400 in strategies/batman/config.py, strike sets h30_100_500 / _400; output/batman/BATMAN_hedged_wing_600_500_400.xlsx). Bad prints were common on the
odd far strikes (trade 54 26250 CE stuck at 165.9 for 4 days vs ≈ 70–100 either side; 45 26550 CE 157.4), so the comparison uses a bad-print rule for all
widths: wing >= the strike 50 pts closer or >= its sold leg → next wing strike at entry (14 of 64 trades at 500 and 400, 4 at 600), skip that day's check
later. n / net / max DD / worst / stops / PF / losing years / credit, 18 DTE. NO FILTER: 600 64 ₹44,629 −₹30,786 −₹9,431 13 1.45 2 130; 500 ₹45,771 −₹16,687
−₹9,060 6 1.78 1 103; 400 ₹30,972 −₹12,326 −₹6,681 1 1.70 1 74. ±2%: 600 35 ₹75,044 −₹12,077 −₹7,473 2 3.88 1; 500 ₹66,913 −₹5,816 −₹5,678 1 6.77 0; 400
₹44,533 −₹2,915 −₹2,306 0 6.73 1. ±2% & C/W45: 600 17 ₹54,490 −₹4,996; 500 ₹44,191 −₹744 (PF 51); 400 ₹30,972 −₹609. 15 DTE: ±2% 600 ₹87,153 −₹10,644; 500 ₹73,699
−₹5,844 (no losing year); 400 ₹45,058 −₹5,577; rich 500 ₹47,323 −₹2,484. The 500-pt wing is the best Batman found: same profit as 600 with no filter and half
the drawdown; with ±2% it gives up ₹8k for half the drawdown and no losing year (2022 +₹2.2k). Max loss per unit ≈ 300 − credit ≈ 196 pts (≈ ₹12.7k at lot 65).
VERSUS THE CONDOR: ±2% Batman-500 ₹66,913 / −₹5,816 vs the condor rule ₹90,667 / −₹5,523 (same drawdown, ₹24k less); rich months ₹44,191 / −₹744 vs the 400-pt
condor ₹64,001 / −₹1,558 (Batman better on drawdown, ₹20k less profit, 16 fills vs 8). Condor still the better trade; Batman-500 is the version to keep
if the Batman is ever revisited. Caveats: 14 trades on a fallback wing, the bad-print rule changes several results, wing chosen after seeing the data.

IC vs HEDGED BATMAN ON EQUAL RISK (18-Nov-2026, user point: different capital and IC uses 400/300 while HB uses one 500-pt wing). Same 35 months the condor
rule trades (30, 53 have no HB strikes); risk = maximum loss per trade at expiry (IC (width − credit) × lot; HB (wing − 200 − credit) × lot); n / net / DD / avg
max loss / avg return on max loss per trade / net ÷ avg max loss. ALL 35: IC ₹90,754 / −₹5,523 / ₹10,295 / 21.8% / 8.8×; HB-500 18 DTE ₹66,913 / −₹5,816 /
₹11,212 / 17.2% / 6.0×; 15 DTE ₹73,700 / 19.3% / 6.6×. HB scaled to the IC's average risk: ₹61.4k / −₹5.3k. 400-PT MONTHS (17): IC ₹60,355 / −₹1,558 / ₹11,263 /
26.9%; HB ₹44,190 / −₹744 / ₹10,201 / 24.9% (15 DTE 26.9%, DD −₹2,484) – about equal per rupee at risk. 300-PT MONTHS (18): IC ₹30,399 / −₹5,523 / ₹9,382 /
16.9%; HB wing 500 ₹22,723 / −₹5,678 / ₹12,166 / 10.0%; wing 400 ₹13,561 / −₹2,430 / ₹7,726 / 9.3%; wing 600 ₹20,557 / −₹8,249 / 5.6%. Tiered HB (500 rich,
400 thin) ₹57,751 / −₹3,050. The gap is in the thin-credit months: the condor earns ≈ 17% of its risk there, the HB 9–10% at any wing. Margin not
compared (IC margin never measured; HB estimate ₹1.45L avg from the StockMock ₹1.9L sample) – needs Kite basket margins for the three structures.

RETURN ON CAPITAL OF THE ADOPTED RULE (18-Nov-2026, user: capital per lot = ₹1.5L = ₹1L pledged + ₹50k cash in Groww). 2021–26 (11-Jan-2021 … 11-Sep-2026 =
5.66 yrs, 68 cycles), 1 lot, after costs, no compounding. IC only (variant 3): 37 tr ₹90,667 = ₹16,006/yr = 10.7%/yr = 0.89%/month; max DD −₹5,523 = 3.7%;
worst trade 3.7%; avg trade 1.6%. IC + 20Δ put spread: 61 tr ₹103,880 = ₹18,338/yr = 12.2%/yr = 1.02%/month; DD 3.7%. At today's lot 65 for every trade
(removes the lot 25–75 swings): IC 10.9%/yr, rulebook 12.5%/yr = 1.04%/month; by year 10.8 / 4.5 / 10.6 / 8.6 / 24.3 / 11.9% (2026 = 8 months). 0.5-pt slippage:
IC ₹82,307 = 9.7%/yr. 2019–20 (out of sample) rulebook ₹12,963 = 4.3%/yr. ₹1.5L is today's margin (lot 65, NIFTY ≈ 25–26k); earlier years needed
different margin. User target 1–1.5%/month: the rulebook sits at the bottom of it before slippage.
OVERLAY + BENCHMARKS (18-Nov-2026, user request; strategies/iron_condor/analysis/overlay_benchmarks.py -> output/iron_condor/overlay_vs_benchmarks.xlsx). Account = Rs 1.5L per lot =
₹50k Liquidcase + ₹50k Nifty index fund (both pledged) + ₹50k idle cash (user's current plan; RBI bonds cannot be pledged). Options P&L = the finished rulebook runs (61 tr ₹103,880
2021–26; 20 tr ₹13,005 2019–20 without the untestable 2004); exit dates and daily 15:16 marks re-simulated. ASSUMPTIONS (editable at the top of the script, APPROXIMATE): liquid-fund
yield by year (3.2% 2021 … 6.6% 2024, 5.1% 2026), index-fund dividend carry +1.2%/yr, trend-switch cost 0.1%; RBI bond 8.05% flat (the real floating rate was 7.15–7.35% until mid-2023,
so this flatters the bond); idle cash earns 0; pledge haircuts, margin calls and the SEBI cash / non-cash split NOT modelled. Window 11-Jan-2021 … 11-Sep-2026 (5.66 yrs), 0.5-pt
slippage, actual lots; avg/yr = profit ÷ ₹1.5L ÷ years (no compounding – overstates equity-heavy accounts, so CAGR is shown too); DD on the daily account value, % of peak.
  avg/yr | CAGR | max DD | worst 12 months: RBI bond 8.06 | 6.86 | 0 | +8.1%. RULEBOOK ALONE (collateral idle) 10.94 | 8.89 | −₹9,158 (−5.0%) | −0.1%.
  CURRENT PLAN + rulebook 17.29 | 12.81 | −₹12,733 (−6.9%) | +1.6%, every year positive (2021 +18.6, 2022 +6.4, 2023 +18.5, 2024 +13.5, 2025 +33.8, 2026 to Sep +7.2).
  Same collateral, NO options, cash in the bond 9.03 | 7.57 | −5.5% | +1.9% -> the options add +8.3 points a year over putting the cash in the bond.
  Nifty index fund on all ₹1.5L 12.87 | 10.15 | −16.6% (−₹43,500) | −9.8%. Trend-timed Nifty (200-day average, liquid fund when out) 6.54 | 5.72 | −19.2% | −21.7%.
  DECOMPOSITION of the current plan (₹146,918): options ₹92,990 (10.9 pts), Liquidcase ₹17,474 (2.1), index fund ₹36,453 (4.3), idle cash ₹0; ₹50k in the RBI bond would earn ₹22,800 (2.7).
  VARIANTS (same options): all ₹1.5L in the liquid fund 17.11 | 12.71 | −₹7,709 (−3.75%) | +4.5% (best drawdown per rupee); ₹1L liquid + ₹50k idle 15.06 | 11.50 | −4.1%; current plan with
  the idle cash in a liquid fund 19.35 | 13.96 | −6.5% | +3.1% (the idle ₹50k costs ≈ ₹3.1k/yr = 2.1 pts). The index-fund slice earned +6.7 pts a year over liquid on its ₹50k in this
  window but is the whole drawdown: the account's DD is the index fund's (no-options version −₹13.6k); the rulebook lost nothing while NIFTY fell 17% in 2022.
  DAILY-MARKED DD of the rulebook alone is −₹8,858 (4-Sep → 26-Oct-2023, no slippage), not the −₹5,523 (3.7%) of the closed-trade basis (reproduced): open condors dip (deepest 15:16 marks:
  trade 51 −₹6.1k [ended +₹3.9k], 67 −₹5.9k, 11 −₹5.8k, 58 −₹5.0k).
  2019–26 INCL. COVID (81 tr ₹116,885): rulebook alone 8.91 | 7.03 | −₹11,799 (−7.5%); CURRENT PLAN 17.05 | 11.53 | −₹21,405 (−12.8%) | −6.2%; all-liquid 15.19 | 10.60 | −4.6%;
  index fund 18.14 | 12.04 | −₹66,941 (−38.3%); trend 11.95 | 8.86 | −19.2%; bond 8.06 | 6.48; no-options same collateral 10.82 | 8.20 | −12.8%. The ₹50k index fund lost ₹22.3k (−38.3%) by 23-Mar-2020.
  At lot 65 for every trade (2021–26): current plan 17.32 | 12.83 | −₹14,321 (−7.9%); rulebook alone 10.97.
  CAVEAT – TAIL CORRELATION: Mar-2020 could not be priced (2003 no price, 2004 untestable), so the rulebook shows no loss in the crash month and the combined COVID drawdown is the index
  fund alone. If a condor / put spread took its maximum loss (₹13.6k / ₹11.1k at lot 65) in the same fall (index fund −35% ≈ −₹17.5k) the account would lose ≈ ₹31k ≈ 21% of ₹1.5L
  (illustration, not backtested), while margin rises with VIX and the pledged fund's value and haircut worsen.
  TREND TIMING: lost to buy-and-hold on return AND drawdown in 2021–26 (6.5 vs 12.9%/yr; 35 switches, 77% in the market; 2022 −10%, 2025 +3.6%); 2019–26 it halved the COVID drawdown (−19% vs −38%)
  but still earned less (11.95 vs 18.14). Only 8 years of NIFTY data (from Oct-2018, one crash); a fair test needs NSE history back to 2008 (not downloaded).
  VERDICT: the rulebook is the engine (≈ 11%/yr after slippage vs 8.06% for the bond, +8.3 points over the no-options account); the pledged index fund adds return AND equity risk that the
  condor does not hedge; Liquidcase-only collateral has the best drawdown per rupee. Open decisions (user): idle ₹50k into a liquid fund, size of the index-fund slice, pledge haircuts with Groww.

COVERED CALL ON NIFTY WITH NIFTYBEES (18-Nov-2026, user request; capital ignored; output/iron_condor/covered_call_niftybees_2021_2026.xlsx). Hold 65 NIFTY units
(≈ 6,500 NIFTYBEES, price index, no dividends) 11-Jan-2021 → 11-Sep-2026; each condor cycle (Monday 11:16, 43 DTE) sell 1 lot (65) of a ~30/20/16Δ call
(Batman strike sets); stop = NSE close >= sold strike → buy back at 15:16 (1-min spot not cached daily); optional TP 50%; time exit 18 or 7 DTE (no data to
expiry). CALLS ONLY (what pledging adds; n / net / DD on daily MTM / worst / stops): 16Δ 18 DTE TP50 + stop 67 / ₹1,00,756 / −₹31,195 / −₹16,736 / 2 (best);
16Δ 18 DTE stop ₹99,492 / −₹33,941; 20Δ 18 DTE stop ₹91,210 / −₹46,982; 30Δ 18 DTE hold ₹1,18,277 / −₹89,512 / −₹65,936 (trade 35); 30Δ + stop ₹71,789 / −₹65,694;
7-DTE exits and no stop are worse (DD −₹1.3–1.6L). The stop at the strike always lowers the call drawdown. Biggest losers = rallies (35 Nov-2023, 8, 19,
15, 41). TOTAL with NIFTYBEES: buy & hold ₹5,79,368 / DD −₹2,68,671 (NIFTY 14,485 → 23,398, CAGR 8.8%); best CC ₹6,80,124 / DD −₹2,55,600 (CAGR 10.1%). By year
(16Δ calls as % of the holding): 0.5 / 1.2 / −0.7 / 3.0 / 1.8 / 1.2%; the calls lose in strong-rally years (2023) and help in flat/falling ones (2026 −10.4% → −9.2%).
VERSUS THE CONDOR RULEBOOK (₹1,03,880 / −₹5,523 per lot): the call income alone is about the same profit with ≈ 6× the drawdown; with NIFTYBEES the drawdown is
the index's (≈ −₹2.6L per 65 units). A covered call does NOT give similar return with lower drawdown; it is an equity holding with a small yield (≈ +1.3%/yr).

COVERED CALL ADJUSTMENTS (19-Nov-2026, user request; cached data, calls only, 65 units, NSE close as the strike trigger; n / net / DD daily-marked / DD
closed trades / worst / stops / losing years). Base 16Δ TP50 + stop at strike 67 / ₹1,00,756 / −₹31,195 / −₹19,875 / −₹16,736 / 2 / 0. Earlier stop (NIFTY within 0.5 /
1% of strike): ₹94,246 / ₹70,157, DD −₹31.2k / −₹27.0k – worse. Premium stop (loss 1 / 2 / 3× premium): ₹44,836 / ₹52,025 / ₹85,253, DD −₹22.6k…−₹33.3k – worse.
Gap-up 1% exit: ₹93,164 / −₹25,731 / −₹18,112 (trade 41 −₹15.1k remains). No target: ₹99,492 / −₹33,941. SKIP AFTER A 10-DAY RISE (the rally losers 8, 15, 19, 35,
36): > 2.5% 49 / ₹81,560 / −₹22,975 / −₹16,736 (35 at +2.01% stays in); > 2% 42 / ₹95,235 / −₹18,180 / −₹7,239 / −₹7,239 / 0 / 0 (best; daily DD = trade 52 open,
Apr-2025, ended −₹4,485); > 1.5% 36 / ₹80,732; > 2% + gap-up exit ₹77,951 / −₹21,631 (worse). 30Δ CALL SPREADS (hedge +300 / +400, ref strikes) lose in 2021–26
with or without the stop (−₹14.2k…+₹5.8k, DD −₹49k…−₹72k): a hedged short call is the condor's call side alone and NIFTY drifted up. VERSUS THE CONDOR RULEBOOK
(₹1,03,880 / closed DD −₹5,523 / daily −₹8,858): best CC ₹95,235 / −₹7,239 / −₹18,180 – close on closed trades, about twice on daily marks; the 2% line is a knife
edge (trade 35 at +2.01%). PRACTICAL LIMIT: 1 lot needs 65 NIFTY units ≈ 6,500 NIFTYBEES ≈ ₹15–17L to be covered; with ₹1L of BEES the call is ≈ 94%
uncovered (naked-call margin, unlimited loss beyond the stop). Not adopted.

COVERED CALL WITH A ROLL (19-Nov-2026, user idea; 120 Breeze calls downloaded – next-month call chains on the roll days; scratch simulator; calls only, 65 units;
when NIFTY's NSE close >= sold strike: buy back at 15:16 AND sell a next-month call at the same delta, same rules, may roll again; that month's regular entry
skipped; legs / rolls / net / DD daily / DD closed / worst chain / losing years). 16Δ no filter: no roll 67 / 0 / ₹1,07,204 / −₹31,195 / −₹19,875 / −₹16,736 / 0;
ROLL 67 / 2 / ₹77,024 / −₹57,812 / −₹51,572 / −₹51,572 / 1 (trade 35: Dec-2023 20250 −₹16,736, rolled 21300 Jan-2024 hit again 15-Dec −₹34,836; no Feb strike
priced for a third roll). 16Δ + skip rise > 2%: no roll ever happens (₹1,01,683 / −₹18,180 / −₹7,239). 20Δ no filter: no roll ₹82,249 / −₹41,269 / −₹29,151; ROLL 6
rolls ₹48,108 / −₹70,012 / −₹62,181 (35 chain −₹58,427). 20Δ + skip rise > 2%: no roll ₹76,953 / −₹28,064 / −₹22,084; ROLL 3 rolls ₹79,878 / −₹26,306 / −₹22,084
(22, 30, 52 rolled calls each made +₹3.0–4.5k). Rolled calls win when the rally stops (15, 22, 30, 52: +₹3.0–4.5k) and lose big when it continues (35: the
rolled call was sold into the Dec-2023 rally). Without a filter the roll doubles the drawdown; with the filter it rarely fires and changes little.
(16Δ no-roll ₹1,07,204 here vs ₹1,00,756 before = trade 2603's call data was incomplete in the earlier runs – see the 16Δ filter/target entry.) NOT ADOPTED – keep buy-back at the strike, no roll.

COVERED CALL AT 12Δ (19-Nov-2026, user request; 282 Breeze calls; strike set data/iron_condor/strike_sets/strikes_cc12.csv via
strategies/iron_condor/analysis/covered_call_delta_download.py, 65 cycles, delta avg 0.120 (0.089–0.142), 6.3% above spot vs 5.6% for 16Δ; same 65 cycles for
both; calls only; n / net / DD daily / DD closed / worst / losing years). 16Δ TP50 + stop at strike 65 / ₹98,584 / −₹31,195 / −₹19,875 / −₹16,736 / 0; 12Δ ₹48,364 /
−₹44,105 / −₹33,693 / −₹32,045 / 1 – WORSE: credit 52 vs 74 pts and trade 35's 12Δ call was hit later, deeper into the Dec-2023 rally (−₹32,045). 12Δ + gap-up 1%
exit ₹61,627 / −₹18,137 / −₹11,345. WITH SKIP AFTER A 10-DAY RISE > 2% (40 tr): 16Δ ₹93,062 / −₹18,180 / −₹7,239; 16Δ no target ₹1,05,337 / −₹20,545 / −₹7,239 /
0 losing years (best profit); 12Δ ₹60,003 / −₹12,798 / −₹6,064; 12Δ no target ₹78,502 / −₹14,154 / −₹6,064. Profit ÷ daily DD ≈ 5.1 (16Δ) vs 4.7–5.5 (12Δ) – 12Δ is a
smaller trade, not a safer one; at 2.5% the filter keeps trade 35 and 12Δ falls to ₹33,350 / −₹37,940. 16Δ 7 DTE worse (₹61,264 / −₹39,913). Keep 16Δ + skip rise
> 2%; target 50% or none about equal (none +₹12k, DD −₹2.4k deeper). Versus the condor rulebook (₹1,03,880 / closed −₹5,523 / daily −₹8,858): same profit, DD
about 1.3× closed / 2.3× daily; full cover needs ≈ ₹15–17L of NIFTYBEES per lot.

COVERED CALL DELTA LADDER, LIKE FOR LIKE (19-Nov-2026; 64 cycles common to all four strike sets – 30 has no 30Δ set; calls only; net / DD daily / DD closed /
losing years; TP50 + stop at strike | skip rise > 2% TP50 | skip rise > 2% no target): 30Δ ₹44,938 / −₹83,077 / −₹74,749 / 3 | ₹46,641 / −₹80,051 | ₹72,095 / −₹81,722 (filter
does not save 30Δ); 20Δ ₹82,582 / −₹37,905 / −₹26,584 / 1 | ₹77,285 / −₹28,213 / −₹22,084 / 0 | ₹1,11,878 / −₹28,213 / −₹22,084 / 0; 16Δ ₹95,733 / −₹31,195 / −₹19,875 / 1 |
₹90,211 / −₹18,180 / −₹7,239 / 0 | ₹1,06,617 / −₹20,545 / −₹7,239 / 0; 12Δ ₹54,428 / −₹43,345 / −₹33,424 / 1 | ₹66,067 / −₹12,798 / −₹3,547 / 0 | ₹84,566 / −₹14,154 / −₹3,547 / 0
(without trade 30 in the common set). 16Δ = best balance; 20Δ no target the most profit with ≈ 3× the closed DD; 12Δ the smallest DD and profit.

COVERED CALL 16Δ – FILTERS, TARGETS, EXIT DAY (19-Nov-2026, user request; all 67 cycles; calls only; n / net / DD daily / DD closed / losing years / 2021–23 | 2024–26).
DATA FIX: trade 2603's 16Δ (and 20Δ) call had only its entry day cached until the roll download filled it → it is a +₹5,160 target, not −₹1,288; every 16Δ total run
before the roll test is ₹6,448 too low (16Δ TP50 stop ₹1,00,756 → ₹1,07,204). All four strike sets are complete now. FILTERS (TP 50%): none 67 / ₹1,07,204 / −₹31,195 /
−₹19,875 / 0 / ₹17.9k | ₹89.3k; rise10 <= 2% 42 / ₹1,01,683 / −₹18,180 / −₹7,239 / 0 / ₹32.7k | ₹69.0k; <= 1.5% ₹87,180; <= 2.5% ₹88,008 / −₹16,736 closed; 5-day <= 1 / 1.5%
₹82,073 / ₹91,850, DD −₹16,736; 20-day move, distance above the 50-DMA, distance from the 250-day high, VIX change – worse; VIX >= 13 44 / ₹96,328 / −₹18,180 / −₹7,239
(the rally losers 35, 8, 36 had VIX 11.4–13.0) but with no target ₹88,573 / −₹20,842 closed; rise10 <= 2 & rise5 <= 1.5 34 / ₹90,791 / −₹18,180 / −₹4,485 (smallest
closed DD). TARGET with rise10 <= 2: 30% ₹69,586; 40% ₹81,234; 50% ₹1,01,683; 60% ₹1,01,696; 70% ₹1,10,968; 80% ₹1,10,113; none ₹1,13,256 – all DD −₹7,239 closed (daily −₹18.2k
up to 50%, −₹20.5k above). EXIT DTE: 15 much worse (−₹35.9k closed), 21 worse (−₹10.4k). BEST: 16Δ, skip after a 10-day rise > 2%, no target (or 70%), stop at the strike,
18 DTE: 42 tr ₹1,13,256 / −₹20,545 daily / −₹7,239 closed / 0 losing years / ₹36.6k | ₹76.6k. Versus the condor rulebook ₹1,03,880 / −₹8,858 / −₹5,523: ≈ ₹9k more, DD
1.3× closed / 2.3× daily; 2% line set by trade 35 (+2.01%); two-thirds of the profit is 2024–26. Needs ≈ ₹15–17L of NIFTYBEES per lot. Not adopted (user's call).

COVERED CALL 'MONTH START TO END' (19-Nov-2026, user request; 602 Breeze calls; strike set data/iron_condor/strike_sets/strikes_cc16_m.csv via covered_call_delta_download.py
--month: current-month ~16Δ call (delta avg 0.162) sold at 11:16 on the first trading day after the previous monthly expiry, ≈ 30 DTE, only 4.3% above spot vs 5.6% for
16Δ at 43 DTE; output/iron_condor/covered_call_month_vs_current.xlsx; calls only; n / net / DD daily / DD closed / strike stops / losing years). EXIT AT EXPIRY: no target 66 /
₹1,028 / −₹54,736 / −₹54,258 / 18 / 2; + skip rise > 2% 47 / ₹327 / −₹33,791 / 13 / 3; TP 50% −₹40,904 / −₹71,791; TP 70% −₹21,911. Exit 3 DTE −₹7.6k…−₹44k; exit 7 DTE −₹10.6k…
−₹56.2k. 2021–23 loses −₹26k…−₹75k in every version. Versus CURRENT (43 → 18 DTE): 67 / ₹1,04,662 / −₹33,941 (no target); skip rise > 2% no target 42 / ₹1,13,256 / −₹20,545
/ −₹7,239 / 0 stops. WHY: at 30 DTE the 16Δ strike is closer (4.3%) and the trade is held through the last 2–4 weeks, when a 4% monthly rise (common) runs through it –
13–18 buy-backs vs 0–3; targets make it worse (they cap the winners that decay to zero while the losers stay). NOT ADOPTED – keep 43 → 18 DTE. Do not re-test.

COVERED CALL 16Δ – A1–A4 RULES + 2019–20 OUT OF SAMPLE (19-Nov-2026, user request; 2019–20 strike sets strikes_cc16/cc12/cc20_2019_2020.csv, 87 Breeze calls via
covered_call_delta_download.py --ref ic_trades_2019_2020.csv --ref-strikes strikes_d30_2019_2020.csv; output/iron_condor/covered_call_16d_rules_2019_2026.xlsx; calls only, 65 units
in both periods; n / net / DD daily / DD closed / losing years). BASE (skip 10-day rise > 2%): 2021–26 no target 42 / ₹1,13,256 / −₹20,545 / −₹7,239 / 0, TP 50% ₹1,01,683 /
−₹18,180 / −₹7,239 / 0; 2019–20 no target 16 / ₹6,011 / −₹24,916 / −₹21,647 / 1 (stops 1909 −₹13,436 = 20-Sep-2019 tax-cut rally, 1910 −₹8,211), TP 50% 16 / ₹19,137 /
−₹10,073 / −₹8,211 / 0 (1909 hit its target the day after entry – partly luck). No filter 2019–20: −₹27,348 / −₹16,834 – the filter matters. A1 soft band (12Δ for a 10-day rise
1.5–2.5% / 2–2.5% / 2–3% instead of skipping): 2021–26 ₹71k–₹1,02k, DD −₹32,045 closed (brings back trade 35 at 12Δ: −₹32,045) – WORSE; 2019–20 ≈ base. A2 delta by VIX (12Δ if
VIX < 13): 2021–26 ₹94,493 / −₹7,239 (no target) – less profit, same DD; with 20Δ when VIX >= 15 ₹76,900 / −₹22,084 – worse; 2019–20 ≈ base (+₹6k with the 20Δ tier, only 9
trades). A3 12Δ after a 10-day fall < −2%: 2021–26 ₹1,11,274 (no target) / ₹95,096 with TP 50% and the lowest daily DD −₹14,550; 2019–20 ₹2.6k / ₹16.1k – ≈ base, no gain.
A1+A2+A3 combined worse everywhere. A4 slippage (2 orders/trade): 0.5 pt −₹2.7k, 1 pt −₹5.5k over 42 trades (−₹1–2k on 16 trades 2019–20) – negligible. VERDICT: no rule
beats the base; TARGET 50% is the more robust choice (2019–26: TP 50% ₹1,20,820 vs no target ₹1,19,267, with much smaller 2019–20 DD −₹8.2k vs −₹21.6k). Rulebook condor +
put spread 2019–26 ₹1,16,843 / DD −₹5,523 for comparison. Keep: 16Δ, skip after a 10-day rise > 2%, TP 50%, buy back at the strike, 18 DTE. Do not re-test A1–A3.

USER DECISION 19-Nov-2026 – COVERED CALL NOT ADOPTED. Final CC rule (16Δ, 43 → 18 DTE, skip 10-day rise > 2%, TP 50%, buy back at the strike) 2019–26 by exit year (calls only,
lot 65): 2019 ₹6,394 / 2020 ₹12,743 / 2021 ₹12,198 / 2022 ₹5,522 / 2023 ₹14,931 / 2024 ₹26,879 / 2025 ₹21,683 / 2026 (to Sep) ₹20,469 = 58 tr ₹1,20,820, 55 wins, no losing
year, yield ≈ 0.5–1.9% (avg ≈ 1.3%) a year on 65 NIFTY units of BEES (₹7–17L). User: needs a full lot of BEES for ≈ 1%/yr – not worth the capital and risk; the condor
rulebook (₹1.5L margin, ≈ 11–12%/yr on it) stays the strategy. Do not propose covered calls again unless the user asks.

DOUBLE CALENDAR 2021–26, FIRST RESULT (19/26-Nov-2026, user request; strategies/double_calendar/, strike set data/double_calendar/strike_sets/strikes_dc30.csv,
2,323 Breeze calls; output/double_calendar/DC_backtest_dc30.xlsx). Rules v1: first trading day after the previous monthly expiry 11:16, sell front-month ~30Δ CE + PE
(≈ 30 DTE), buy the same strikes next month (≈ 60 DTE), 1 lot; 15:16 check incl. entry day; stop −25% of debit, target +25%, time exit front − 7 DTE. 65 of 68 cycles
(2101, 2212, 2301 no strike priced in both months). Debit avg 269 pts ≈ ₹14.6k. n / net / max DD / worst / W / targets / stops / PF / losing years: BASE 65 / ₹2,445 /
−₹36,478 / −₹10,574 / 34 / 26 / 21 / 1.02 / 2; TP15 SL25 ₹4,416 / −₹26,483; TP25 SL50 ₹27,188 / −₹35,156; TP50 SL50 ₹23,773 / −₹30,764; exit 10 DTE ₹21,446 / −₹30,963;
no TP/SL ₹26,653 / −₹30,807 / worst −₹21,748; TP25 no stop ₹43,088 / −₹35,200 (best profit). Filters on the base: ±2% 10-day 33 / ₹368 / −₹25,409; ±2.5% −₹7,552; VIX <= 15
−₹31,931; VIX <= 18 −₹11,566; VIX >= 13 44 / ₹20,275 / −₹17,631 (best DD); skip after a VIX fall > 10% ₹17,822 / −₹34,275. By year (base): 2021 +₹0.6k, 2022 +₹9.1k,
2023 +₹9.3k, 2024 +₹9.8k, 2025 −₹8.3k, 2026 −₹18.0k. Prices checked (EXACT candles): losers are real one-day moves – 2602 Budget 1-Feb-2026 (−2%: front put 185 → 423,
back 252 → 453, calendar 252 → 153, stopped, recovered to +32% two days later), 2504 Apr-2025 tariff crash; the front month's IV jumps more than the back's in a sharp
fall, so the put calendar collapses (term structure inverts) – VIX rising did NOT help. The 25% stop overshoots to −30…−45% with one check a day. P&L tracks the
entry→exit NIFTY move (|move| < 1% +₹22k; 1–2% −₹18k) and falls when VIX jumps > 15% (5 tr −₹16.2k). Report variant 'exit 3 DTE' removed – data only to 7 DTE.
VERSUS THE CONDOR RULEBOOK (₹1,03,880 / DD −₹5,523): every DC version makes far less with a 3–7× drawdown. 2019–20 not downloaded yet (≈ 1,100 calls).

DOUBLE CALENDAR – VIX >= 13 + TARGET 25% + NO STOP (26-Nov-2026, user request; same strike set dc30, 2021–26; n / net / max DD / worst / W / PF / losing years).
VIX >= 13, TP 25%, no stop 44 / ₹58,660 / −₹21,748 / −₹21,748 / 30 / 2.14 / 1 (2021 +₹13.7k, 2022 +₹9.2k, 2023 +₹4.4k, 2024 +₹12.7k, 2025 +₹24.0k, 2026 −₹5.3k). The whole DD is
trade 2603 (entry 25-Feb-2026, March-2026 fall NIFTY 25,483 → 22,513): put strike 25,200 went 2,700 pts in the money, the calendar's value fell below zero (back
put priced 90–140 pts under the front put – genuine for deep-ITM European puts: the later expiry discounts the strike more; thin back-month volume) → −₹21,748 at
the time exit, MORE than the ₹16.8k debit. A calendar can lose more than its debit when one side goes deep in the money. Neighbours: VIX >= 12 / 14 ₹51,537 / ₹37,121;
TP 15 / 35% (VIX >= 13, no stop) ₹40,761 / ₹65,839, DD −₹21,748; TP 25% + SL 50% VIX >= 13 ₹42,759 / −₹18,996, VIX >= 14 ₹48,749 / −₹16,702 / 0 losing years; no VIX
filter TP 15% no stop ₹46,659 / −₹21,748 / 0 losing years. Bumpy across neighbours and chosen after seeing the data. VERSUS THE CONDOR RULEBOOK (₹1,03,880 / −₹5,523):
the best DC makes ≈ 55% of the profit with ≈ 4× the drawdown. Not adopted.

EMA-BASED CREDIT SPREAD EVERY MONTH – OPTION C (26-Nov-2026, user request; strategies/iron_condor/analysis/ema_credit_spread_sim.py ->
output/iron_condor/ema_credit_spread_option_c.xlsx; strike set data/iron_condor/strike_sets/strikes_d20_all.csv = d20_skip/rest/icm + Batman 20Δ calls). Every condor cycle
(Monday 11:16, 43 DTE): NSE close before entry above BOTH its 20- and 50-day EMA → 20Δ put credit spread (200-pt); below both → 20Δ call credit spread (200-pt); in
between → skip. TP 50% / SL 100% of own credit, 15:16 check, 18 DTE, actual lots. 2021–26 states: 40 UP / 17 DOWN / 10 MIXED (n / net / max DD / worst / PF / losing
years): OPTION C 56 / ₹5,828 / −₹13,692 / −₹4,067 / 1.18 / 2 (puts above both 39 / ₹8,491 / −₹5,931; calls below both 17 / −₹2,663 / −₹8,771); puts only when above both
39 / ₹8,491; option A (20 EMA > 50 EMA → put, else call) 66 / ₹4,254 / −₹17,494 / 3 losing years; put spread every month 66 / ₹9,735 / −₹8,336; call spread every month 60 /
₹2,047 / −₹21,917; MIXED months put ₹2,338 / call ₹5,581 (10 / 9 tr). 2019–20 (states 17 / 4 / 3): option C 21 / ₹7,328 / −₹4,630 / 0 losing years (puts 17 / ₹7,191, calls
4 / ₹137); option A 22 / ₹9,905 / −₹4,487; puts every month ₹4,388; calls every month ₹7,536. Hedge 250 used where the 200-pt call hedge was not cached (39, 59);
some months have no priced spread (2021–26 CE: 2, 24, 29, 33, 43, 44, 58; PE: 24). VERDICT: the EMA trend does not pick the side – calls below both EMAs lose in
2021–26 (bounces) and the whole rule makes ₹5.8k in six years vs the condor rulebook's ₹1,03,880 / −₹5,523; the rulebook's own PCS (skipped months + 5-day filter,
24 tr ₹13,212 / −₹1,891) is better than any EMA version. A 20Δ/200 credit spread is a small trade (credit ≈ 30–40 pts); it cannot replace the condor. Not adopted.

EMA OPTION C RE-RUN WITH THE RULEBOOK FALLBACK (26-Nov-2026; 9 Breeze calls; prices only EXACT/FFILL at 11:16, hedge < sold, then spread −50/+50/−100/+100,
then hedge 250/300). 2021–26: option C 56 / ₹5,711 / −₹13,809 (puts 39 / ₹8,491; calls 17 / −₹2,780); option A ₹4,175 / −₹17,573; puts every month 66 / ₹9,864 / −₹8,207;
calls every month 65 / −₹1,581 / −₹21,704. 2019–20: option C 21 / ₹7,328 / −₹4,630; option A ₹11,028; puts every month ₹7,844. Only Dec-2022 (24) and trade 2's call
have no usable spread. Conclusion unchanged – not adopted.

EMA OPTION C WITH 30Δ CREDIT SPREADS (26-Nov-2026, user request; same script --delta 30 --width 200|300, strikes = the condor's 30Δ sold strikes (strikes_d30_ref.csv,
2019–20 d30_2019_2020), rulebook fallback, 45 Breeze calls; output/iron_condor/ema_credit_spread_option_c_d30_w200/_w300.xlsx; n / net / max DD / worst / PF / losing years).
30Δ/200: option C 2021–26 56 / ₹24 / −₹17,251 / −₹4,837 / 1.00 / 4 (puts above both 39 / −₹2,621; calls below both 17 / +₹2,645); option A −₹12,003 / −₹25,781; puts every month
−₹7,801; calls every month ₹3,861 / −₹24,041; 2019–20 option C 21 / ₹6,635 / −₹7,655. 30Δ/300: option C 2021–26 56 / ₹20,692 / −₹18,469 / −₹7,008 / 1.35 / 2 (puts ₹14,880,
calls ₹5,812 / DD −₹13,724); option A ₹5,642 / −₹28,611; puts every month ₹10,598 / −₹18,546; calls every month ₹1,949 / −₹39,091; 2019–20 option C ₹9,446 / −₹11,123 (2019 +₹8.9k,
2020 +₹0.5k). 30Δ is closer, so more stops: at 200 pts it is break-even, at 300 pts it earns ≈ ₹3.4k/yr with a ≈ ₹18k drawdown – worse per rupee of risk than 20Δ/200
and far behind the condor rulebook (₹1,03,880 / −₹5,523). Not adopted; the EMA side-picking idea is closed (20Δ and 30Δ, widths 200/300).

PUT SPREAD – MORE FILTERS ON THE RULEBOOK PCS (26-Nov-2026, user request; the official 20Δ/200 put spreads of the rulebook: 2021–26 24 tr ₹13,212 / DD −₹1,891 / 3 losers
(12 −₹1,891, 33 −₹1,680, 46 −₹968); 2019–20 16 tr ₹5,965 / −₹5,281 / 3 losers (2009 −₹4,487, 1907 −₹3,052, 1909 −₹2,334); features at the close before entry; 2021–26 |
2019–20 n / net / DD). RSI(14) <= 70 19 ₹9,155 | 14 ₹3,741; >= 45 21 ₹13,086 | 13 ₹5,741 −₹4,487; >= 55 14 ₹9,211 | 9 ₹4,377. Above 200-DMA 19 ₹8,543 | 13 ₹6,979; above 50-DMA 16
₹11,433 −₹1,680 | 11 ₹6,586 −₹4,487. VIX <= 20 ₹6,296 | ₹4,717; VIX >= 13 17 ₹10,115 | 15 ₹9,018 −₹4,487; >= 15 13 ₹9,230 | 10 ₹6,853. VIX vs its 20-day average (not > 5% below)
15 ₹10,284 −₹968 | 7 ₹3,313. VIX − RV20 >= 0 18 ₹10,663 −₹1,680 | 11 ₹7,796 −₹4,487. Entry-day gap >= −0.5% 22 ₹11,394 | 15 ₹8,299. Put skew (20Δ put IV − 20Δ call IV) >= 4 15
₹10,991 | 14 ₹7,976; >= 5 9 ₹9,075 / 0 DD | 10 ₹6,664. Credit / max loss >= 16% 17 ₹12,101 | 9 ₹3,036; >= 18% 8 ₹8,349 | 3 ₹3,963. Sold put >= 3.5% below spot 13 ₹11,532 / 0 DD |
13 ₹6,946 −₹4,487. Down days in last 5 <= 3 ₹12,381 | ₹5,847. VERDICT: no filter beats the base in BOTH periods by more than ≈ ₹0.5k (base 2019–26 ₹19,177; best
VIX >= 13 ₹19,133, gap >= −0.5% ₹19,693, VIX − RV >= 0 ₹18,459); the worst 2019–20 loser (2009, Sep-2020 −5.8% fall) passes every filter. Only 6 losers in 40 trades –
any filter would be fitted to 1–3 trades. Not adopted; keep the rulebook PCS (5-day filter only). Do not re-test these.

DOUBLE CALENDAR HELD TO THE FRONT EXPIRY – 'MONTH START TO MONTH END' (26-Nov-2026, user request; same entries/strikes dc30, 515 Breeze calls for the last week;
report --exit-dte 0 → output/double_calendar/DC_backtest_dc30_x0.xlsx, combinations output/double_calendar/DC_exit7_vs_expiry_combinations.xlsx; NOTE: the earlier DC run was
already month start → front − 7 DTE, not 43 → 18). n / net / max DD / worst / losing years, exit at expiry (exit 7 DTE in brackets): base TP25 SL25 65 / ₹15,520 / −₹35,729 /
−₹10,574 / 2 (₹2,445 / −₹36,478); TP15 SL25 ₹15,906 / −₹26,483; TP25 SL50 ₹46,370 / −₹39,536 (₹27,188); TP50 SL50 ₹65,809 / −₹37,663 (₹23,753); no TP/SL ₹58,216 / −₹51,508 /
worst −₹25,313 (₹26,633); TP25 no stop ₹44,341 / −₹54,814 (₹43,088); TP15 no stop 65 / ₹65,428 / −₹25,313 / 1 (₹46,659); TP35 no stop ₹42,113 / −₹52,219. WITH VIX >= 13 (44 tr):
no TP/SL ₹93,365 / −₹25,313 / 2; TP35 no stop ₹86,880 / −₹25,313; TP50 SL50 ₹85,187 / −₹20,644 / 1; TP25 no stop ₹80,657 / −₹25,313 / 1 (₹58,660 at 7 DTE); TP25 SL50 ₹66,917 /
−₹18,996 / 1; TP15 no stop ₹60,750. Filters on the base: ±2% ₹12,507 / −₹25,368; VIX <= 15 −₹38,212; VIX >= 13 ₹36,706 / −₹16,397. By year (base): 2021 +₹21.5k, 2022 +₹3.0k,
2023 +₹7.4k, 2024 +₹11.2k, 2025 −₹7.8k, 2026 −₹19.8k. Holding the last week adds ₹13–40k (the front month's fastest decay) but deepens the worst trade: 2603 (Mar-2026 fall)
−₹25,313 > its ₹16.8k debit, 2507 −₹17,604. Best versions ₹85–93k are about the condor rulebook's profit (₹1,03,880) with ≈ 4× its drawdown (−₹19k…−₹25k vs −₹5,523), a worst
trade ≈ 1.5× the debit, and settings picked after seeing the data; 2026 loses in most versions. 2019–20 not tested. Not adopted.

DOUBLE CALENDAR – FILTER FOR THE BIG LOSERS: FRONT-MONTH IV (26-Nov-2026, user request; held to the front expiry; output/double_calendar/DC_front_iv_filter.xlsx).
Front IV = average Black-Scholes IV of the two front-month ~30Δ legs at the 11:16 entry price. The big losers were low-premium entries before a fall: 2603 −₹25.3k (IV 11.3,
Mar-2026 −12%), 2601 −₹18.8k (8.7), 2507 −₹17.6k (11.9), 2410 −₹12.8k (10.9), 2310 −₹12.6k (11.1), 2308 −₹6.7k (10.4); P&L vs entry→expiry NIFTY move corr +0.38 (falls hurt). Other
features weak (|r| <= 0.29: rv20 +0.29, front IV +0.24, width +0.25, VIX +0.21; VIX >= 13 removes 2601/2507 but not 2603; VIX rise <= 15% removes 2603 only). FRONT IV LADDER
(n / net / max DD / worst / losing years), TP 50% + SL 50%, to expiry: none 65 / ₹65,809 / −₹37,663 / −₹18,996 / 2; >= 11 ₹72,587 / −₹19,632; >= 11.5 ₹89,909 / −₹19,632; >= 12 39 /
₹1,18,922 / −₹10,551 / 1; >= 12.5 38 / ₹1,23,402 / −₹10,551 / 0; >= 13 37 / ₹1,24,038 / −₹10,551 / 0; >= 13.5 ₹1,12,187; >= 14 ₹1,07,542; >= 15 ₹93,869 / 1. No TP/SL: >= 12.5 ₹1,07,866 /
−₹11,201 / 0. TP 25% + SL 50%: >= 12.5 ₹1,00,592 / −₹12,434 / worst −₹8,394 / 0. Base TP25 SL25: >= 12.5 ₹62,350 / −₹16,397. Exit 7 DTE TP50 SL50: >= 12.5 ₹69,072 / −₹16,702 / 0.
Plateau 12–13 (27 months skipped at 12.5). Remaining worst trades: 2406 −₹10,551 (election result 4-Jun-2024, stop), 2205 −₹8,394, 2207 −₹7,746. VERSUS THE CONDOR
RULEBOOK (₹1,03,880 / −₹5,523 / worst −₹5,523): DC front IV >= 12.5 + TP50 SL50 to expiry ≈ +₹20k profit for ≈ 2× the drawdown and worst trade; same 'sell only when
premium is rich' idea as the condor's credit test. FITTED on 2021–26 – the 2019–20 out-of-sample test (≈ 1,300 calls) is the next step before any decision. Not adopted yet.

DOUBLE CALENDAR 2019–20 OUT OF SAMPLE – FRONT-IV FILTER FAILS (26-Nov-2026, user request; strike set dc30_2019_2020, 955 Breeze calls; 17 of 22 cycles
(1906, 2004, 2005, 2006, 2012 no usable strikes); lot 75; held to the front expiry; output/double_calendar/DC_backtest_dc30_2019_2020_x0.xlsx and
DC_front_iv_filter_2019_2020.xlsx; n / net / max DD / worst / losing years). THE FITTED RULE (front IV >= 12.5 + TP 50% SL 50%): 15 / −₹16,238 / −₹26,702 / −₹11,273 / 1
(2021–26: 38 / ₹1,23,402 / −₹10,551 / 0). No filter TP50 SL50 17 / −₹18,857 / −₹26,702 / 2; no TP/SL −₹16,929 / −₹33,505 (IV >= 12.5 −₹18,346). The 2019–20 losers had
HIGH front IV: 2009 Sep-2020 fall −₹11,273 (IV 16.5), 2003 COVID −₹9,175 (20.6), 2011 Nov-2020 rally −₹6,258 (23.6), 1907 −₹6,719 (14.2), 1905 −₹5,388 (21.4) – the filter only
removes 1908 (11.9) and 2001 (10.7, a winner). Every IV line 11–14 is about equal to no filter. Other versions 2019–20: base TP25 SL25 ₹11,394 / −₹9,595 / 0; TP25 SL50
₹14,143 / −₹17,823; TP25 no stop ₹23,987 / −₹10,408; TP15 no stop 17 / ₹25,701 / −₹6,258 / worst −₹6,258 / 0 losing years (2021–26 the same version ₹65,428 / −₹25,313 / 1).
VERDICT: the front-IV filter was fitted to 2021–26 (low-IV entries before falls) and does not carry over – in 2019–20 the big losses came from high-IV months. TP50 SL50
loses out of sample. The only version positive in both periods is TP 15% no stop (2019–26 ≈ ₹91k, worst −₹25,313, DD ≈ −₹25k), still ≈ 4–5× the condor rulebook's
drawdown (2019–26 ₹1,16,843 / −₹5,523; 2019–20 rulebook ₹12,963). DOUBLE CALENDAR NOT ADOPTED; do not re-test the front-IV filter.

DOUBLE CALENDAR WITH A MONDAY ENTRY – A (43 → 11 DTE) AND B (36 → 4 DTE) (27-Nov-2026, user idea to cut the drawdown; DC_ENTRY_WEEKS = 6 / 5 = the Monday 6 / 5 weeks
before the expiry week (43 / 36 DTE for Tuesday expiries, 45 / 38 for Thursday), exit 'fri2' / 'fri1' = the Friday two weeks / one week before the expiry week
(11 / 4 DTE, Thursday expiries 13 / 6); ~30Δ front legs, same strikes in the next expiry; strike sets dc30_w6 / dc30_w5, 3,940 Breeze calls; output/double_calendar/
DC_monday_entry_A43_B36.xlsx; n / net / max DD / worst / losing years). A: only 48 of 68 months testable (no back-month price at ≈ 73 DTE in 20, mostly 2021–23).
B: 59 of 68. STOPS HURT in both (every SL 25/50% version loses or makes little: B TP25 SL25 −₹74,661 / −₹78,702). Best = small target, no stop:
  B TP 15% no stop: no filter 59 / ₹56,024 / −₹13,821 / −₹13,076 (2603, Mar-2026 fall) / 2; front IV >= 12 42 / ₹66,784 / −₹5,547 / −₹5,547 (2208) / 1 (2022 −₹0.4k);
    IV >= 12.5 / 13 / 13.5 / 14 / 15 ₹58,710 / ₹54,562 / ₹40,557 / ₹33,528 / ₹20,285, all DD −₹5,547 – a plateau from 12 up; IV >= 11.5 ₹61,957 / −₹13,076. VIX >= 13/14 worse
    (−₹18.9k / −₹13.1k). The IV filter removes 2603 −₹13.1k (IV 11.8), 2303 −₹9.8k (11.2), 2310 −₹9.2k (10.3), 2512 −₹5.8k (11.0) and nine small winners.
  B hold to 4 DTE, no TP/SL: 59 / ₹36,932 / −₹26,791; IV >= 12.5 37 / ₹54,025 / −₹12,175 / 0 losing years.
  A TP 25% no stop: no filter 48 / ₹48,764 / −₹22,344 / −₹22,161 (2603); IV >= 13.5 23 / ₹45,908 / −₹14,452; IV >= 14 20 / ₹74,714 / −₹4,895; VIX >= 14 23 / ₹77,837 / −₹4,895 –
    a CLIFF between 13.5 and 14 set by four trades (2404 −₹11.5k, 2503 −₹12.2k, 2411 −₹8.0k, 2501 −₹5.1k at IV 13.2–13.9); A TP 15% no stop IV >= 14 ₹45,297 / −₹4,895.
  Versus month-start DC held to expiry (TP15 no stop ₹65,428 / −₹25,313; IV >= 12.5 TP50 SL50 ₹1,23,402 / −₹10,551, which FAILED 2019–20): B without a filter halves the
  drawdown. Versus the condor rulebook (₹1,03,880 / −₹5,523): B TP15 no stop IV >= 12 has the same drawdown for ≈ ₹37k less; avg debit ≈ 237 pts ≈ ₹15.4k, a 15% target ≈ ₹2.3k.
  CAVEATS: IV line and TP chosen on 2021–26; the month-start IV filter failed out of sample (2019–20 losers had HIGH IV); no stop = a calendar can lose more than its
  debit; 2604 (Mar-2026 entry after the crash) has no B strikes. NEXT before any decision: 2019–20 out-of-sample run of B with the rule fixed in advance (TP 15%, no
  stop, front IV >= 12). Not adopted.

DOUBLE CALENDAR B (36 → 4 DTE) 2019–20 OUT OF SAMPLE – FAILS (27-Nov-2026, user request; strike set dc30_w5_2019_2020, 852 Breeze calls; 14 of 22 cycles (1906, 1910,
1912, 2004, 2005, 2006, 2008, 2010 no usable strikes); lot 75; sheets 'B 2019-20 …' in output/double_calendar/DC_monday_entry_A43_B36.xlsx; n / net / max DD / worst / losing
years). RULE FIXED IN ADVANCE (TP 15%, no stop, front IV >= 12): 13 / −₹6,034 / −₹21,850 / −₹12,676 / 1 (2021–26: 42 / ₹66,784 / −₹5,547). No filter 14 / −₹4,264 / −₹20,361.
Losers: 2003 (entry 17-Feb-2020, COVID crash, IV 12.8 – passes the filter) −₹12,676; 2007 (Jun-2020, IV 28.3) −₹7,685; 1908 (Aug-2019, IV 12.1) −₹5,900; the 11 others
+₹1.1k…+₹4.6k. Only IV >= 13 would have worked here (11 / ₹12,542 / −₹7,685) – a different line from 2021–26's 12, i.e. the line follows the sample. Hold to 4 DTE no TP/SL
14 / ₹14,872 / −₹20,361. 2019–26 with the fixed rule 55 trades ≈ ₹60.8k with a drawdown of at least −₹21.9k vs the condor rulebook ₹1,16,843 / −₹5,523. VERDICT: like the
month-start version, the IV filter does not carry over and a crash month with ordinary IV takes ≈ 8× the target. Double calendar (all versions: month start → 7 DTE /
expiry, Monday 43 → 11, Monday 36 → 4; TP/SL grids; IV / VIX / 10-day filters) NOT ADOPTED. Do not re-test the double calendar unless the user asks.

DOUBLE CALENDAR B – FILTER FITTED ON 2019–20, APPLIED TO 2021–26 (27-Nov-2026, user request: reverse walk-forward; TP 15% no stop, 36 → 4 DTE; features at entry: front /
back IV, term (back − front IV), put skew, VIX, VIX 10-day change, 10/5-day move, rv20, VIX − RV, distance from the 50-DMA, strike width; every single-feature line on
the 14 trades of 2019–20 (>= 8 kept) then applied unchanged to 2021–26; sheets 'B fit 1920 test 2126' / 'B features 2019-26' in DC_monday_entry_A43_B36.xlsx; n / net / max DD).
Correlation of every feature with P&L is near zero in BOTH periods (|r| <= 0.35 in 2019–20, <= 0.13 in 2021–26). Best 2019–20 lines and what they did in 2021–26: rv20 <= 15.2
8 / ₹9,453 / −₹5,900 → 43 / ₹44,480 / −₹16,837 (fails); VIX >= 13.9 → 32 / ₹25,881 / −₹13,076 (fails); 50-DMA >= −0.2% → −₹9,166; VIX − RV >= 0 → −₹15,578; front IV >= 13.9 → 28 / ₹35,209 /
−₹5,547; back IV >= 13.06 11 / ₹12,542 / −₹7,685 → 35 / ₹55,694 / −₹5,547. The IV family is the only one that holds: FRONT IV >= 13 2019–20 11 / ₹12,542 / −₹7,685; 2021–26 35 /
₹54,562 / −₹5,547; 2019–26 46 / ₹67,104 / −₹7,685 / 2 losing years (no filter 73 / ₹51,760 / −₹20,361). CAVEATS: the 2019–20 line is set by ONE trade (2003, COVID entry 17-Feb-2020,
front IV 12.83 vs line 13); 2007 (Jun-2020, IV 28) −₹7,685 stays in; 8 of 22 2019–20 months untested (incl. Apr–Jun 2020); no stop. Versus the condor rulebook 2019–26 ₹1,16,843 /
−₹5,523: ≈ ₹50k less with a deeper drawdown. Not adopted; the double calendar stays closed.

DOUBLE CALENDAR B vs THE CONDOR RULEBOOK, MONTH BY MONTH (27-Nov-2026, user question; DC B = Monday 36 → 4 DTE, TP 15% no stop; rulebook = IC variant 3 + 20Δ PCS;
joined on the expiry month; output/double_calendar/DC_B_vs_IC_rulebook_by_month.xlsx). Common months: 2021–26 54 → both win 40, rulebook win / DC lose 5, rulebook lose / DC
win 6, both lose 3, P&L correlation 0.16; 2019–20 13 → both win 11, both lose 1 (1908), rulebook win / DC lose 1 (2003 COVID: PCS +₹1,489, DC −₹12,676). Most months BOTH
win; the losses fall in different months: DC's big losses came in months the rulebook won or sat out (2303 IC +₹3,476 / DC −₹9,783; 2512 IC +₹5,298 / DC −₹5,830; 2603
rulebook skipped by the 5-day filter / DC −₹13,076; 2003; 2007 skipped / DC −₹7,685); rulebook losers where DC won are small (2108, 2112, 2201, 2309, 2407, 2411: DC +₹0.9–2.5k).
Both lost in 1908, 2211, 2310 (DC −₹9,166), 2508. Condor months 2021–26 (33): IC ₹88,474 vs DC ₹44,465. Put-spread months (21): DC ₹21,018 vs PCS ₹10,195, but 2019–20 (10) DC
−₹2,620 vs PCS +₹6,355 and DC worst −₹9.2k vs PCS −₹1.9k → do not swap the PCS for a DC. Running BOTH (2 positions, ≈ 2× capital; DD in month order): 2021–26 rulebook ₹1,03,880 /
−₹5,523; + DC B ₹1,59,904 / −₹13,076; + DC B IV>=13 ₹1,58,443 / −₹6,246; 2019–20 rulebook ₹13,005 / −₹5,281; + DC B ₹8,741 / −₹21,770; + DC B IV>=13 ₹25,547 / −₹9,672. Not adopted.

PUT SPREAD vs DOUBLE CALENDAR IN THE CONDOR-SKIPPED MONTHS (27-Nov-2026, user request: pick the DC in some non-condor months with a filter, drawdown ≈ the IC's;
DC B = Monday 36 → Friday 4 DTE, ~30Δ, TP 15%, no stop; output/double_calendar/PCS_vs_DC_in_condor_skipped_months.xlsx; whole rulebook net / DD (month order) 2019–20 | 2021–26;
base ₹13,005 / −₹5,281 | ₹1,03,880 / −₹5,523). DC in EVERY PCS month: ₹4,030 / −₹15,919 | ₹1,14,703 / −₹10,658; DC in the 5-day-skip months: ₹5,320 / −₹9,672 | ₹94,421 / −₹13,076 – no.
SWAP PCS → DC WHEN FRONT IV >= 13 (DC's own entry, 36 DTE): ₹20,313 / −₹4,487 (7 DC) | ₹1,17,376 / −₹5,780 (15 DC); 0.5-pt slippage on the 4 extra fills ₹19,263 | ₹1,15,946 /
−₹5,980. Plateau 13–14.5 in both periods (2021–26 ₹1,09.6–1,17.4k, DD −₹5,780 everywhere); 12.5 lets the COVID month in (2019–20 ₹6,149 / −₹14,662). Walk-forward: best line fitted on
2019–20 alone (back IV >= 13.03) → 2021–26 ₹1,15,395 / −₹5,780 (holds); best fitted on 2021–26 alone (VIX − RV <= 2.9, ₹1,23,955 / −₹5,523) → 2019–20 −₹1,622 / −₹16,647 (fails).
PRACTICAL VERSION (decided on the 43-DTE Monday when the PCS would be entered): VIX close >= 14 → no PCS, enter DC B the next Monday; else PCS: ₹20,313 / −₹4,487 (7) | ₹1,11,919 /
−₹5,780 (12); VIX >= 13.5 2019–20 ₹6,149 / −₹14,662. In the swapped months 2021–26 PCS ₹7,662 (worst −₹1,891) vs DC ₹21,158 (worst −₹5,547, 2208; 2202 −₹4,133); 2019–20 PCS ₹6,877 vs
DC ₹14,185 (all 7 won). CAVEATS: the 2019–20 gain rests on ONE month – COVID 2003 (front IV 12.83, VIX 13.6 at 43 DTE) sits just below both lines; with it in, 2019–20 is worse
than the PCS. 2021–26 gain (+₹8–13k over 6 years ≈ ₹1.5–2k/yr) is steady across lines. The DC has no stop and can lose more than its ≈ ₹15k debit; the PCS's max loss is fixed
(≈ ₹11k). Candidate for the SHADOW LOG only (note front IV / VIX in PCS months and what DC B would do); not adopted – user's decision.

DOUBLE CALENDAR 43 → 18 DTE, SAME TIMING AS THE CONDOR, 2019–26 (27-Nov-2026, user request; DC_ENTRY_WEEKS=6 (condor Monday), exit 18 DTE; strike sets dc30_w6 /
dc30_w6_2019_2020 (411 Breeze calls); only 48 of 68 months 2021–26 and 9 of 22 in 2019–20 testable – the ≈ 73-DTE back month had no 11:16 price in the rest;
output/double_calendar/DC_43_18_vs_rulebook_2019_2026.xlsx; n / net / max DD / worst). STOPS HURT again (TP25 SL25 48 / ₹7,159 / −₹49,375). DC ALONE, no filter: TP 25% no stop
2021–26 48 / ₹55,190 / −₹19,373 / −₹18,583 (2603, Mar-2026); 2019–20 9 / ₹2,662 / −₹7,382 (2003 COVID); TP 50% no stop ₹66,553 / −₹18,743 | ₹266 / −₹7,382. VIX >= 14 (close before entry):
TP 25% no stop 23 / ₹81,940 / −₹1,717 | 7 / ₹7,009 / −₹3,343; front IV >= 14 20 / ₹82,249 / −₹1,717 | 6 / ₹10,352 / −₹2,426; at 13.5 the 2021–26 DD is back to −₹12k…−₹14k (2404 IV 13.9 −₹12.0k,
2503 13.7 −₹8.5k, 2501 13.6 −₹7.7k) – cliff. SAME MONTHS AS THE RULEBOOK (TP 25% no stop, 2019–26): condor months 31 → IC ₹89,254 vs DC ₹40,008 (DC worst −₹12,035); put-spread months 21 →
PCS ₹10,009 vs DC ₹29,414 (DC worst −₹7,382, COVID 2003); 5-day-skip months 3 → DC −₹34,857 (2603 −₹18,583). SWAP PCS → DC 43 → 18 in the PCS months (same Monday decision; months without a DC
price stay PCS; rulebook base 2019–20 ₹13,005 / −₹5,281, 2021–26 ₹1,03,880 / −₹5,523): TP 50% no stop, always 21 DC: ₹13,942 / −₹9,368 | ₹1,37,047 / −₹5,523 | 2019–26 ₹1,50,989 / −₹9,368;
VIX >= 14 14 DC: ₹20,801 / −₹5,281 | ₹1,35,699 / −₹5,523 | ₹1,56,500 / −₹5,523; VIX >= 15 12 DC: ₹1,62,133 / −₹5,523; VIX >= 13.5 2019–20 DD −₹9,368 (2003 COVID VIX 13.8, DC −₹7,382 vs PCS
+₹1,489; 1904 VIX 14.9 −₹3,343). TP 25% no stop: always ₹1,36,290 / −₹9,368; VIX >= 14 ₹1,46,713 / −₹5,523. 2 pts slippage on each of the 4 extra fills: −₹1.2–3.2k per period. CAVEATS: 10 of 31
PCS months have no DC price (illiquid back month = real execution risk); the VIX line again sits just above the COVID month; DC has no stop (lost −₹18.6k in Mar-2026, a skip month) while the
PCS loss is capped (≈ ₹11k). CONCLUSION OF THE IC / DC / PCS STUDY: condor months → IC (clearly better than DC); 5-day-skip months → no trade (DC loses); put-spread months → PCS (capped,
tested) or DC 43 → 18 (more profit in 2021–26 every version, 2019–20 depends on the COVID month) – user's decision; candidate for the shadow log.

PUT SPREAD OR DC 43 → 18 IN THE PCS MONTHS – ENTRY FILTER (27-Nov-2026, user request; the 21 PCS months with a DC price (6 in 2019–20, 15 in 2021–26); DC TP 50% no stop; features at
the 43-DTE Monday; output/double_calendar/PCS_or_DC43_filter_in_PCS_months.xlsx; gain = DC − PCS in the months sent to the DC). DC always: 2019–20 +₹937 | 2021–26 +₹33,167. Correlation
with the DC advantage: front IV 0.48, VIX 0.47, VIX 10-day change 0.51, others weak. Fit on 2019–20 → best VIX >= 15.45 / front IV >= 13.43 → 2021–26 9 DC +₹33,080, every DC month a winner;
fit on 2021–26 → front IV >= 11.7 → 2019–20 +₹937 (keeps COVID). VIX LADDER (close before the PCS Monday): >= 14 4 DC +₹7,795 (1904 −₹3,343) | 10 DC +₹31,819; >= 14.5 4 +₹7,795 | 9 +₹33,080;
>= 15 3 DC +₹12,168 (all win) | 9 DC +₹33,080 (worst DC +₹365); >= 16–17 2 +₹10,455 | 8 +₹29,709; >= 18 1 | 6 +₹24,269. Plateau 15–17. VIX < 15 months sent to PCS include every DC loser:
2003 COVID (13.75, DC −₹7,382), 1904 (14.94, −₹3,343), 2411 (13.2, −₹4,708), 2310 (10.8, −₹2,758), 2312, 2107 – and one big DC winner (2401, 12.5, +₹8,440 vs PCS +₹564). WHOLE RULEBOOK with
'VIX >= 15 → DC, else PCS' (months without a DC price stay PCS): 2019–20 ₹25,173 / −₹5,281; 2021–26 ₹1,36,960 / −₹5,523; 2019–26 ₹1,62,133 / −₹5,523 (base ₹1,16,885 / −₹5,523); TP 25%
₹22,679 | ₹1,29,667. CAVEATS: 12 DC trades in 8 years; the line was read off these 21 months; 10 PCS months had no DC price (illiquid back month); the DC has no stop. Candidate rule for the
shadow log; not adopted – user's decision.

DC 43 → 18 IN EVERY MONTH WITH VIX > 15, 2019–26 (27-Nov-2026, user request; TP 50% no stop; VIX = close before the 43-DTE Monday; sheet 'VIX above 15 all months' in
output/double_calendar/DC_43_18_vs_rulebook_2019_2026.xlsx). 45 months had VIX > 15; only 24+1 had a DC price (21 none – the ≈ 73-DTE back month did not trade at 11:16, common in
high-VIX months). DC: 2019–26 25 / ₹98,245 / max DD −₹2,426 / worst −₹2,426 (Jun-2020) / 21 W–4 L / 8 targets / PF 13.96 / 0 losing years; 2019–20 6 / ₹7,937 / −₹2,426; 2021–26 19 / ₹90,307 /
−₹1,717. BUT Apr-2026 (entry 16-Mar-2026 after the crash) +₹20,493 looks like a bad print: P&L +₹3.5k → +₹20.9k on 2-Apr with NIFTY flat, back-month 22750 PE 971 vs front 584 (√time ratio
suggests ≈ 840) – without it 24 / ₹77,752. By rulebook month type (same months): condor months 11 → DC ₹23,748 vs IC ₹29,603 (DC worst −₹2,426, IC worst −₹3,654); PCS months 12 → DC ₹51,209 vs
PCS ₹5,961; other 2 (May-2020 no rulebook data +₹2,794; Apr-2026 +₹20,493 suspect). DC with VIX <= 15: 32 / −₹31,426 / −₹34,622 / worst −₹18,583 / 5 losing years. VIX separates the DC's
good and bad months in both periods; with VIX > 15 the IC is still a little better in condor months, the DC clearly better in PCS months. Crash month Apr-2020 (VIX 51.5) untestable.

DC 43 → 18 WITH A STRIKE FALLBACK, 2019–26 (27-Nov-2026, user request). DATA CHECK: NSE F&O bhavcopy (archives.nseindia.com, fo<DDMMMYYYY>bhav.csv.zip) for 13-May-2019, 15-Jun-2020,
8-Feb-2021, 17-Nov-2020 – every far-month strike Breeze had no candles for shows 0 contracts traded; the ≈ 73-DTE month trades on round strikes (500s, some 100s). Paid 1-min vendors
record the same trades – the gaps are real illiquidity, not a Breeze gap. FALLBACK (strategies/double_calendar, DC_FALLBACK=1, FALLBACK_DELTA 0.20–0.40, FALLBACK_STEP 100): a side with
no usable candidate moves to the nearest-30Δ 100-pt strike priced (EXACT/FFILL) in both months at 11:16; downloader fetches those back-month prices (666 Breeze calls). Testable months
57 → 81 of 90 (2021–26 65 of 68: 2212, 2301 still none; 2019–20 16 of 22); 11 trades on a fallback strike, 13 more months now priced on an ordinary candidate. Strike sets
dc30_w6_fb / dc30_w6_fb_2019_2020; output/double_calendar/DC_43_18_fallback_strikes_2019_2026.xlsx. TP 50% no stop (n / net / max DD / worst / losing years): ALL 2019–26 81 / ₹1,08,615 /
−₹23,504 / −₹18,583 (2603) / 0; fallback trades 11 / ₹30,387 / worst −₹1,805. VIX > 15: 2019–20 12 / ₹30,780 / −₹2,426; 2021–26 29 / ₹1,00,493 / −₹8,392 (May-2022, a 5-day-skip month) /
0; 2019–26 41 / ₹1,31,273 / −₹8,392 / PF 6.61. VIX <= 15: 40 / −₹22,658 / −₹30,700 / 3 losing years. Apr-2020 (COVID, VIX 51.5) now testable: DC +₹8,349 (target in 2 days, PE fallback 9000,
CE 0.44Δ); Apr-2026 +₹20,493 still suspect. RULEBOOK 'PCS month and VIX >= 15 → DC, else PCS': 2019–20 ₹42,464 / −₹5,281 (7 DC, incl. Apr-2020 +₹8,349 where the PCS was untestable);
2021–26 ₹1,53,577 / −₹5,523 (13 DC); VIX >= 14 ₹44,367 / −₹3,343 | ₹1,52,317 / −₹5,523; >= 16 ₹40,751 | ₹1,50,207 (base ₹13,005 / −₹5,281 | ₹1,03,880 / −₹5,523). PCS months with a DC
price 34 of 41: VIX >= 15 20 → PCS ₹10,465 vs DC ₹89,621 (every DC a winner, smallest +₹365); VIX < 15 14 → PCS ₹4,546 vs DC ₹2,588. TP 25%: rulebook swap ₹35,909 | ₹1,42,539. CAVEATS: 4
high-IV 2019–20 months got a 0.40–0.49Δ call (candidates centred on a 13% IV guess); 20 DC trades decide the rule; DC no stop. Not adopted yet – user's decision.

OCT-2026 AND NOV-2026 EXPIRIES PRICED (28-Nov-2026, user request; trade set oct_nov26 (make_trades --from 2026-09 --to 2026-10), strike set d20_oct_nov26, 123 Breeze
calls; NSE closes fetched to 27-Nov-2026; added as trades 68–69 to output/double_calendar/rulebook_IC_DC_PCS_2021_2026_trades.xlsx). Oct-2026 (entry Tue 15-Sep-2026, Mon
holiday; 10-day −3.22%, 5-day −2.09%, VIX 12.29 → no condor, PCS): sell 22650 / buy 22450 PE, credit 26.70, STOP 28-Sep (NIFTY 23,119 → 22,780), −₹2,152 net. Nov-2026
(entry Mon 12-Oct-2026; −2.35% / +0.44%, VIX 14.38 → PCS): sell 21500 / buy 21300 PE, credit 31.60, TARGET next day 13-Oct (NIFTY +1.6%), +₹934. With them the
rulebook (IC + DC if VIX >= 15 + PCS) 2021–26: 63 trades ₹1,52,360, 52 wins; max DD −₹7,675 (trade 67 −₹5,523 then trade 68 −₹2,152 in a row) – the old −₹5,523 no
longer holds once Sep/Oct-2026 are included. Dec-2026 cycle (entry 16-Nov-2026): 10-day +9.07%, 5-day +0.46% → 5-day-filter SKIP, no trade (journal is right). CORRECTION 28-Nov: a first reading of +9.62% / +2.48% (PCS/DC month) was
wrong – fetch_index_nse.py skipped the Sunday Muhurat session of 8-Nov-2026, which the backtest data and ic_tools count as a day; the row was added and the fetch now includes
weekend dates in MUHURAT_DAYS.

IC MONTHS vs DC 43 → 18 BY VIX (28-Nov-2026, user idea: replace the 300-pt IC with the DC when VIX > 15; DC fallback strike sets, TP 50% / 25% no stop; sheet 'IC months vs DC'
in output/double_calendar/DC_43_18_fallback_strikes_2019_2026.xlsx; 2019–26, months where both priced; IC net vs DC50 / DC25). 300-PT IC, VIX > 15: only 4 months (May-2019 21.0, Dec-2021 15.2,
Jul-2022 19.6, Nov-2022 18.8) – IC −₹1,178 vs DC50 −₹1,310 / DC25 +₹1,798, DC better in 2 of 4: no evidence either way. 300-pt IC, VIX <= 15: 15 months IC ₹34,668 (worst −₹3,731) vs DC50
₹19,076 (worst −₹9,732, Aug-2025) / DC25 ₹24,831. 400-PT IC, VIX > 15: 13 months IC ₹45,627 (worst −₹1,986) vs DC50 ₹24,240; VIX <= 15: IC ₹22,195 vs DC −₹14,650. The 300-pt tier is the
thin-credit tier, so VIX is mostly low there (17 of 21 months <= 15). VERDICT: no case for replacing any condor with the DC – the DC only beats the small 20Δ put spread in high-VIX
PCS months. Not adopted; do not re-test.

LOW-VIX PUT SPREADS AND A DC CATASTROPHE STOP (28-Nov-2026, user request, improvement items 2–3; output/double_calendar/rulebook_improvements_low_vix_pcs_and_dc_stop.xlsx; 2019–26,
94 months incl. Oct/Nov-2026; VIX = close before the 43-DTE Monday). ITEM 2: the put spreads in condor-skipped months with VIX < 15 made ₹1,878 on 19 trades (avg ₹99, 14 W,
worst −₹3,052; by VIX <12 ₹789, 12–13 −₹2,897, 13–14 ₹1,858, 14–15 ₹2,127). Whole rulebook (2019–20 | 2021–26 | 2019–26, net / DD): A now IC + PCS ₹13,005 / −₹5,281 | ₹1,02,663 / −₹7,675 |
₹1,15,668 / −₹7,675; B IC + DC(VIX >= 15) + PCS(< 15) ₹34,115 / −₹5,281 | ₹1,52,360 / −₹7,675 | ₹1,86,475 / −₹7,675; C IC + DC(>= 15) + NO TRADE below 15 ₹35,003 / −₹1,986 | ₹1,49,594 /
−₹5,523 | ₹1,84,598 / −₹5,523 (19 fewer trades, −₹1.9k, DD −₹7,675 → −₹5,523: Oct-2026 −₹2,152 is a low-VIX PCS); D IC + PCS only if VIX >= 15 (no DC) ₹1,13,790 / −₹5,523. With
1-pt slippage C beats B (₹1,54,758 vs ₹1,52,215). 'PCS only at VIX 13–15' ₹1,88,583 / −₹5,523 – fitted to the 12–13 losers, not used. ITEM 3a: DC catastrophe stop at 15:16
(% of debit): on the 19 trades the rule uses (PCS months, VIX >= 15) stops of 75–200% NEVER fire (all 19 won, worst +₹365); on all 81 DC months 75 / 100 / 125% fire 5 / 3 / 1 times
(₹99.4k / ₹99.4k / ₹106.9k vs ₹1,08,615 no stop; Mar-2026 −₹18,583 unchanged – it crossed −100% only at the end); 50% costs ₹37k. 'Exit when NIFTY closes 0–3% beyond a sold
strike' cuts the rule trades to ₹15–62k (exits recoverers); 4% = no change. VERDICT: C (no trade when VIX < 15) is simpler, same profit, smaller drawdown; a 100%-of-debit
stop is free insurance on the rule trades (caps the 'lose more than the debit' case). ITEM 3b done – see the next entry. Nothing adopted – user's decision.

ITEM 3b – VIX-CENTRED DC STRIKE SEARCH (28-Nov-2026, after the ICICIdirect maintenance; DC_IV_GUESS=vix: candidates centred with India VIX instead of a fixed 13% IV; strike sets
dc30_w6_fbv / dc30_w6_fbv_2019_2020, 273 Breeze calls; sheets 'Item 3b …' in output/double_calendar/rulebook_improvements_low_vix_pcs_and_dc_stop.xlsx). 20 months changed strikes; every pick
now inside 0.24–0.37Δ (old: 5 legs at 0.40–0.49Δ in high-VIX months). DC 43 → 18, TP 50%: the 19 trades the rule uses (PCS months, VIX >= 15) ₹81,272 → ₹73,939, still 19 of 19
winners (worst +₹365); all 81 DC months ₹1,08,615 → ₹76,537 (2506 ₹13,856 → ₹4,161, 2604 suspect print ₹20,493 → ₹7,696, 2406 ₹7,570 → ₹2,512; 2410 −₹7,891 → +₹254, 2205 −₹8,392 → −₹5,490).
Whole rulebook (2019–20 | 2021–26 | 2019–26, net / DD): C = IC + DC(VIX >= 15) + no trade below 15 ₹34,077 / −₹1,986 | ₹1,43,188 / −₹5,523 | ₹1,77,265 / −₹5,523 (old strikes ₹1,84,598);
B (PCS below 15) ₹1,79,143 / −₹7,675; now (IC + PCS) ₹1,15,668 / −₹7,675. 100%-of-debit stop: no change. VERDICT: the VIX ≥ 15 DC result holds with properly centred ~30Δ strikes –
about ₹7k less, same drawdown, all rule trades still winners; use the VIX-centred search (and its lower numbers) for any adoption. Nothing adopted – user's decision.

DC IN THE 5-DAY-SKIP MONTHS WITH VIX > 15 (28-Nov-2026, user question; VIX-centred DC 43 → 18, TP 50%). Seven 5-day-skip months 2019–26; three had VIX > 15: Nov-2019 (1912, VIX 15.9,
no DC price), Jun-2020 (2007, VIX 30.8, +₹3,828), May-2022 (2205, VIX 17.7, −₹5,490; old strikes −₹8,392; NIFTY 17,675 → 16,411, down at every check from day 2). The four low-VIX
skips lost as DCs (2501 −₹7,736, 2503 −₹8,538, 2603 −₹18,583; 2110 +₹5,185). Adding the DC in high-VIX skip months: 2019–26 ₹1,77,265 → ₹1,75,603 (2019–20 +₹3.8k, 2021–26 −₹5.5k),
DD unchanged −₹5,523. VERDICT: no – keep the 5-day skip as no trade in every month (2 priced cases, net −₹1.7k). Dec-2026 (VIX 15.5) is also a skip month → no trade.

RULE C ROBUSTNESS (28-Nov-2026, user request; adopted rulebook = IC + rule C, VIX-centred DC strikes; 2019 – Nov-2026, month-order DD; output/double_calendar/
rulebook_rule_c_robustness.xlsx; net / max DD). PERIODS: 2019–20 ₹34,077 / −₹1,986 (6 DC); 2021–23 ₹58,952 / −₹3,731 (9 DC); 2024–26 ₹84,236 / −₹5,523 (4 DC); no DC loser anywhere.
VIX LINE: 13 ₹1,70,849 / −₹9,368 (5 DC losers); 14 ₹1,80,034; 14.5 ₹1,74,861; 15 ₹1,77,265; 15.5 ₹1,71,903; 16 ₹1,69,019; 17 ₹1,62,976; 18 ₹1,53,331 – all −₹5,523 from 14 up
(plateau); no DC ₹97,707. DC TARGET: 25% ₹1,54,717; 35% ₹1,69,341; 50% ₹1,77,265; 75% / none ₹1,72,352 (all −₹5,523). DC STOP 75/100/150%: never fires in rule months (worst
intra-trade mark −37% of debit, 2201 / 2102; median −14%). EXIT 21 DTE ₹1,71,910 (1 small DC loser). SLIPPAGE 0.5 / 1 / 2 pt per leg per fill ₹1,62,345 / −₹5,783; ₹1,47,425 / −₹6,043;
₹1,17,585 / −₹6,563. WITHOUT THE BEST DCs: top 1 ₹1,69,335; top 3 ₹1,55,376; top 5 ₹1,43,795. RESHUFFLE (20,000 orders): median DD −₹5,523, 5% worst −₹9,254, 1% worst −₹11,240.
STRESS: one Mar-2026-type DC (−₹18,583) right after the worst condor → DD −₹24,106. VERDICT: robust across periods / VIX 14–18 / target 35–75% / slippage; the unseen
risk is a crash-month DC (rule C has no losing DC in the data). Summary page v30 robustness section rewritten.

RULE C NO-TRADE MONTHS – PATTERNS AND ALTERNATIVES (29-Nov-2026, user request; 26 no-trade months 2019 – Nov-2026 with a decision; output/double_calendar/
rule_c_no_trade_months_patterns.xlsx; alternatives = already-priced runs: 20Δ/200 and 30Δ/300 put / call credit spreads (EMA-study files, rulebook fallback), 300/400-pt
condors (no filter), DC 43 → 18 (VIX-centred), call debit spread (2021–26 skipped months)). PATTERN 1 – bigger moves: |NIFTY move| entry → 18-DTE exit > 4% in 32% of
the VIX < 15 no-trade months and 57% of the 5-day skips vs 7% of condor months (|move| avg 3.3% / 5.2% vs 2.1%) – selling premium there is riskier, so 'no trade' is a
sound default. PATTERN 2 – in low VIX the prior 10-day direction tended to continue. By sub-group (n / after-entry exit move / alternatives):
A low VIX after a 10-day rise > 2% (11: Apr-19, Jul-21, Sep-21, Dec-22, May-23, Jun-23, Oct-23, Dec-23, Jan-24, Aug-24, Oct-25): up 8 / down 3, avg +2.0%, max down −1.5%;
  PCS 20Δ/200 ₹5,980 10W/1L (only loser Oct-2023 −₹1,680); PCS 30Δ/300 ₹14,186 10W/1L; CCS 20Δ −₹6,965; IC300 −₹4,165; DC ₹7,684 5W/5L; CDS ₹11,819 4W/6L.
B low VIX after a fall (4: Aug-19, Nov-24, Oct-26, Nov-26): down 3 / up 1; PCS 20Δ −₹5,238 1W/3L; CCS 20Δ 2 priced +₹1,144.
C stalled rally = 5-day skip (7): down 4 / up 3, avg −1.5%, max down −4.2% (May-22, Jan-25, Mar-25, Mar-26 fell 3.5–8%); CCS 20Δ ₹1,200 5W/2L, 30Δ/300 ₹3,153; PCS 20Δ
  −₹6,486; IC300 −₹20,282; DC −₹31,334.
D low VIX, calm move, credit < 160 (4, all 2019–20): CCS 20Δ ₹5,097 4/4; too few, level-driven.
WHOLE RULEBOOK (2019–20 | 2021–26 | 2019–26 net / DD): rule C ₹34,076 / −₹1,986 | ₹1,43,187 / −₹5,523 | ₹1,77,263 / −₹5,523; + PCS 20Δ/200 in group A ₹35,105 | ₹1,48,138 |
₹1,83,243 / −₹5,523 (+₹6.0k, DD same); + PCS 30Δ/300 in A ₹1,91,449 / −₹5,523 (max loss ≈ ₹16.8k/lot, beyond 2–3%); + CCS 20Δ in C ₹1,78,463 (2019–20 DD −₹4,181); CCS 30Δ/300
in C ₹1,80,416 / −₹6,698. VERDICT: the only candidate is 'VIX < 15 and 10-day rise > 2% → 20Δ/200 put spread' (+₹6k, 11 trades, 1 loser) – item 2 lumped rises with falls
(the falls were the losers). Caveats: 10 of 11 A months are 2021–26 (one 2019–20 month), direction split read off the same data, put spread edge ≈ ₹540/trade before
slippage. CCS after a stalled rally: small and deepens 2019–20 DD. Not adopted – user's decision; candidate for the shadow log.

FOUR DIRECTIONAL ALTERNATIVES IN THE RULE C NO-TRADE MONTHS (29-Nov-2026, user request; groups from the pattern study: A = VIX < 15 after a 10-day rise > 2% (11),
B = VIX < 15 after a fall (4, 2 priced), C = 5-day skip / stalled rally (7); cached data only; output/double_calendar/rule_c_no_trade_months_four_alternatives.xlsx; n / net / W-L /
worst). GROUP A (baseline 20Δ/200 PCS ₹5,980 10W/1L): CALL CALENDAR (sell front ~30Δ call, buy same strike next month; TP 50% / SL 100% of debit) 10 / ₹13,422 / 7-3 / −₹3,552
(hold ₹15,024); CALL DEBIT SPREAD (buy condor 30Δ call, sell +300) TP50 SL50 11 / ₹11,077 / 7-4 / −₹3,221; TP100 SL50 ₹9,311 / 5-6; hold ₹21,951 / 5-6 / −₹5,174. GROUPS B+C (baseline
no trade; CCS 20Δ ₹1.2k in C): BEAR PUT DEBIT SPREAD (buy condor 30Δ put, sell −300) TP50 SL50 B 2 / ₹4,492, C 7 / −₹185; TP100 SL50 B ₹7,295, C ₹10,665 / 4-3; hold B ₹11,436, C ₹21,152 /
4-3 / −₹6,053 – the C winners are May-22, Jan-25, Mar-25, Mar-26 (falls 3.5–8%), the losers Dec-19, Jul-20 (+9.7% rally), Oct-21 → loses in 2019–20; PUT CALENDAR C 6 / −₹13,171 / 1-5
(front put IV jumps in falls – same as the DC), B −₹1,137. WHOLE RULEBOOK (2019–20 | 2021–26 | 2019–26 net / DD): rule C ₹34,076 / −₹1,986 | ₹1,43,187 / −₹5,523 | ₹1,77,263 / −₹5,523;
+ PCS 20Δ in A ₹1,83,243 / −₹5,523; + call calendar in A ₹37,022 | ₹1,53,663 | ₹1,90,685 / −₹5,523; + CDS TP50/SL50 in A ₹1,88,340 / −₹6,521; + CDS hold in A ₹1,99,214 / −₹7,329;
+ BPS TP100/SL50 in B+C ₹34,163 / −₹5,808 | ₹1,61,060 | ₹1,95,223 / −₹5,808; + BPS hold ₹2,09,851 / −₹8,613; call calendar A + BPS TP100/SL50 B+C ₹2,08,645 / −₹5,808. VERDICT: best
candidates = call calendar in group A (+₹13.4k over rule C, DD unchanged, 3 losers ≤ −₹3.6k, debit ≈ ₹6.9k) and bear put debit spread TP100 SL50 in stalled-rally months (+₹18k
but negative in 2019–20, 2019–20 DD −₹5.8k; its profit is the 2022/2025–26 falls). Put calendar rejected. 10 / 7 trades, chosen after seeing the data → shadow-log only; not adopted.

CALL CALENDAR IN EVERY MONTH 2019 – NOV-2026 (29-Nov-2026, user request: thinking of adding the call calendar to the rule for the group A months;
sell the front ~30Δ call (DC strike set dc30_w6_fbv, VIX-centred), buy the same strike next monthly expiry; Monday 11:16 43 DTE, 15:16 check, 18 DTE;
80 of 93 months priced; output/double_calendar/call_calendar_all_months_2019_2026.xlsx; n / net / W-L / worst / DD). TP 50% SL 100%: ALL 80 / ₹50,327 / 53-27 /
−₹10,694 / −₹23,042 (2019–20 16 / ₹27,344 / −₹4,213; 2021–26 64 / ₹22,983 / −₹23,042); hold 18 DTE ₹56,332 / −₹18,585; TP 25% ₹45,371 / 63-17 / −₹17,591.
It is a BULLISH trade: NIFTY entry → exit < −2% 12 tr 0 W −₹62,674; −2…0% 20 tr 9 W −₹9,965; 0…2% 16 tr 13 W +₹19,744; 2…4% 21 tr 20 W +₹73,012; > 4% 11 tr 11 W
+₹30,210 (corr with P&L +0.67; with VIX +0.15, 10-day move 0.00). By rulebook month (TP 50%): group A (low VIX after a rise > 2%) 10 / ₹13,422 / 7-3 / −₹3,552;
5-day skip 6 / −₹23,423 (−₹10,694); IC 400 months 20 / ₹6,823 / DD −₹17,497; IC 300 months 19 / ₹2,112; DC months (VIX >= 15) 19 / ₹51,286 / 18-1 (the full DC made more);
low-VIX fall 1 / −₹3,571; thin-credit 3 / ₹1,426. By VIX: 13–15 18 tr −₹20,919; <= 12 ₹1,732 / DD −₹20,444; >= 18 ₹57,787. Group A with TP 25%: 10 / ₹17,097 / 10-0 /
worst +₹844 (rule C + it 2019–26 ≈ ₹1,94,360 / DD −₹5,523) – target chosen after seeing the data. VERDICT: as an every-month trade the call calendar is weak
(₹50k with a −₹23k drawdown, 2023/2024/2026 losing years); it works only where NIFTY keeps rising, which group A happened to do (8 of 11 up). Group A
stays a shadow-log candidate (call calendar TP 50% vs 20Δ/200 PCS); a NIFTY fall after entry of > 2% costs ≈ the full debit (₹5–11k).

CALL CALENDAR – UPTREND FILTER (29-Nov-2026, user request: a filter for NIFTY to be in an uptrend for the month; 80 priced months 2019 – Nov-2026, TP 50% SL 100%;
23 measures at the close before entry; fit on 2021–26 → test 2019–20 and the reverse; sheets 'Trend filters' / 'Trades with features' in
output/double_calendar/call_calendar_all_months_2019_2026.xlsx; n / net / NIFTY up % / DD, 2021–26 | 2019–20). Base 64 / ₹22,983 / 55% / −₹23,042 | 16 / ₹27,344 / 81%.
CLASSIC TREND FILTERS FAIL in 2021–26 – after an 'uptrend' signal NIFTY rose LESS often than the 55% base (mean reversion; corr of every trend measure with the
next move is negative in 2021–26, positive or mixed in 2019–20): above 50-DMA 41 / ₹13,406 / 49% / −₹27,108; above 200-DMA 50 / −₹3,756 / 46%; 20 EMA > 50 EMA
₹11,550 / 47%; 50 > 200 EMA −₹4,721; 20-day move > 0 ₹10,527; RSI14 > 55 ₹18,076 / 45%; +DI > −DI & ADX > 20 −₹1,761; within 3% of the 250-day high ₹9,805 / 43%.
WHAT HOLDS IN BOTH PERIODS: 5-day move > +1% 26 / ₹50,827 / 62% / −₹6,104 | 10 / ₹16,244 / 90% / −₹4,294; > +1.3% 23 / ₹56,366 / −₹4,029 | 7 / ₹18,522 / −₹81;
> +1.5% ₹49,845 | ₹15,373; VIX >= 15 28 / ₹34,141 / −₹6,104 | ₹22,972; VIX 10-day change > −9% ₹63,472 / −₹10,157 | ₹20,362. 10-day > 2% & VIX < 15 INCLUDING the
5-day skips: 13 / −₹10,368 – the 5-day push is what separates. NOTE Nov-2025 (+₹14,937) is inflated by a back-month spike on 23-Oct-2025 (calendar 389 pts vs
250–270 on the days around; realistic target 12-Nov ≈ +₹7.4k) → the 5-day > 1% 2021–26 totals are ≈ ₹7.5k too high. GROUP A SPLIT: 5-day > +1% 7 / ₹14,369 /
6-1 (worst Oct-2023 −₹3,552; PCS 20Δ on the same 7 ₹3,468); 5-day <= +1% 3 / −₹947 (Jul-2021, Dec-2023, Aug-2024). Candidate (shadow log): group A AND 5-day move
> +1% → call calendar (else no trade); rule C + it 2019–26 ≈ ₹1,91,632 / DD −₹5,523. 7 trades; the 5-day line is the rulebook's existing one, not newly fitted.

PCS vs CALL CALENDAR IN GROUP A – MAXIMUM LOSS AND DRAWDOWN (29-Nov-2026, user thinking of replacing the PCS with the call calendar in the forward rule;
output/double_calendar/pcs_vs_call_calendar_group_A_max_loss_drawdown.xlsx). THEORETICAL MAX LOSS per lot at lot 65: PCS 20Δ/200 = 200 − credit ≈ 170 pts ≈ ₹11.0–11.4k
(credit 25–31 pts); call calendar = the debit ≈ ₹4.3k–14.1k, avg ₹8.2k, 2023+ ₹5.7k–10.6k (debit 66–217 pts) – on paper the calendar risks less. REALISED: PCS stop
(100% of credit ≈ ₹1.3–2.2k) caps it – group A worst −₹1,680 (Oct-2023, worst mark −₹1,570); all 43 PCS 20Δ/200 trades 2019–26 worst −₹4,487 (Sep-2020, −216% of credit),
full max loss never reached. Call calendar's −100%-of-debit stop is no real stop: group A worst −₹3,552 (Oct-2023), worst open mark −₹3,964 (Oct-2025, ended +₹3,065);
avg win ₹2,733 vs PCS ₹766; avg loss −₹1,905 (3) vs −₹1,680 (1). In all 80 priced months the 12 with NIFTY entry → exit < −2% lost avg 72% of the debit (avg −₹5,222,
worst −₹10,694 Mar-2026 = 86%; May-2022 −₹5,470, Mar-2025 −₹9,276). Tighter calendar stops do not fix it (all 80 months: SL 75% worst −₹10,156; SL 50% ₹23,011 / DD −₹31,119 /
worst −₹8,530; SL 35% ₹12,163 / worst −₹7,035) and change nothing in group A (SL 50%: ₹13,720, Oct-2023 −₹3,252). RULEBOOK DRAWDOWN (2019 – Nov-2026, month order, net / DD):
rule C ₹1,77,263 / −₹5,523; + PCS in all group A (11) ₹1,83,243 / −₹5,523; + call calendar in all group A (10) ₹1,90,685 / −₹5,523; + PCS in A & 5-day > 1% ₹1,81,394;
+ call calendar in A & 5-day > 1% (7) ₹1,91,632 / −₹5,523; also −₹5,523 with open marks; 2019–20 −₹1,986 in every version. STRESS (lot 65): rulebook worst −₹5,523 then a
calendar losing 86% of a ₹10.6k debit → ≈ −₹14.6k (at the ₹15k review line); a PCS at its realised worst (−216% of ≈ ₹1.9k credit) → ≈ −₹9.6k; a PCS full max loss (gap
through both strikes) → ≈ −₹16.6k. VERDICT: same backtest drawdown, the calendar ≈ ₹7.4k more profit, but its realistic bad-month loss is ≈ 2–4× the PCS's (₹5–9k vs ₹2–4k)
because a calendar loses its value gradually and the stop does not bite; group A happened to have no fall > 2% after entry. User's decision.

RULE C ROBUSTNESS WITH THE CALL CALENDAR (1-Dec-2026, user request; adopted rulebook = IC + DC (VIX >= 15) + CC (VIX < 15 after a 10-day rise > 2%); 2019 – Nov-2026,
month-order DD; sheet 'Checks 1-Dec (with CC)' in output/double_calendar/rulebook_rule_c_robustness.xlsx; net / DD). Base ₹1,90,685 / −₹5,523 (without CC ₹1,77,265).
PERIODS: 2019–20 ₹37,023 / −₹1,986 (1 CC); 2021–23 ₹62,760 / −₹5,044 (6 CC); 2024–26 ₹90,902 / −₹5,523 (3 CC); every expiry year positive (2023 weakest ₹13,935). VIX LINE (DC above, CC
below): 13 ₹1,83,487 / −₹9,368; 14 ₹1,91,655; 15 ₹1,90,685; 16 ₹1,82,770; 17 ₹1,80,815 – −₹5,523 from 14 up. CC RISE LINE: > 2% 10 CC ₹1,90,685; > 2.5% 5 CC ₹1,86,375; > 3% 2 CC
₹1,84,104 (all −₹5,523; lines below 2% change nothing – condor months). CC 5-DAY: > +1% 7 CC ₹1,91,633 (1 loser); > +1.5% ₹1,89,322. CC TARGET: 25% ₹1,94,362 (10/10 won, fitted); 35%
₹1,89,355; 50% ₹1,90,685; 75% ₹1,91,280; none ₹1,92,288; SL 50% ₹1,90,985 – DD −₹5,523 in all. CC EXIT: 15 DTE ₹1,90,350; 21 DTE ₹1,86,840. SLIPPAGE 0.5 / 1 / 2 pt: ₹1,74,715 /
−₹5,783; ₹1,58,745 / −₹6,444; ₹1,26,805 / −₹7,844. WITHOUT BEST CC: top 1 (2401) ₹1,86,066; top 3 (2401, 2510, 1904) ₹1,80,055 – the other 7 CC make ₹2,791; top 3 DC + top 3 CC
₹1,58,167. RESHUFFLE (20,000): median −₹5,717, 5% −₹9,503, 1% −₹11,837. CC worst marks: −64% (2310), −44% (2408), −32% (2510), −30% (2306), median −6%. STRESS: worst DD + a CC
losing 86% of ₹12k → −₹15,843 (review line); + Mar-2026 DC → −₹24,106; both −₹34,426. VERDICT: rulebook robust; the CC adds ≈ ₹13k with no backtest DD cost but rests on 3
months and 1 out-of-sample trade – keep the PCS shadow and decide at the review. Summary page v32 robustness section rewritten.

RULEBOOK + WEEKLY EXPIRY R18C (3-Dec-2026, user request; strategies/iron_condor/analysis/rulebook_plus_r18c.py -> output/iron_condor/rulebook_plus_weekly_R18C.xlsx;
rulebook = adopted rule C + CC, actual lots, as quoted; R18C = expiry repo trade list, lot 65, 0.25 pt; P&L on exit / expiry date; 2019 – Nov-2026; net / max DD / %/yr on capital).
A rulebook alone ₹1,90,685 / −₹5,523 / 16.7% on ₹1.5L. B R18C alone 407 tr ₹72,326 / −₹6,258 / 10.9% on ₹85k. C both every week ₹2,63,011 / −₹8,241 (3.5% of ₹2.35L) /
14.3% on ₹2.35L; monthly P&L correlation 0.04, both lost in 4 of 94 months. D R18C only on expiry days with no rulebook position open (133 of 407 days, mostly
skipped cycles): ₹2,07,263 / −₹7,966 / 17.7% on ₹1.5L (+₹16.6k = ₹2.1k/yr, DD 3.7% → 5.3%). E R18C only inside skipped cycles (76 days): ₹1,92,769 / −₹7,574 (+₹2.1k).
R18C on free days ₹125/trade (2020, 2021, 2025 negative) vs busy days ₹203/trade – the skipped cycles are the big-move months, bad for R18C too. VERDICT: R18C is
better as a separate, every-week strategy with its own ₹85k (C); filling only the rulebook's gaps adds little and deepens the drawdown. User's decision.

## Second index: BANKNIFTY (engine made index-aware 11-Oct-2026 at the user's request; README §5.3e)
- `--symbol banknifty` on any script (= `IC_INDEX=BANKNIFTY`); default NIFTY. Per-index values live in `INDEXES` in `shared/config.py`
  (breeze code, strike step, default hedge width, fallback shifts, lot sizes, expiry weekdays). Rules are shared.
- NIFTY must stay byte-identical: checked 11-Oct-2026 (main report, 2019–20 set, 400-pt no-filter, leg prices, make_trades output
  all identical before/after). Re-run that comparison after any further change to shared code.
- BANKNIFTY files: `data/iron_condor/reference/banknifty_ic_reference_trades.csv` / `_legs.csv`, `banknifty_ic_trades_<set>.csv`,
  `data/iron_condor/strike_sets/banknifty/`, cache `BANKNIFTY_<expiry>_<strike>`, `data/shared/banknifty_daily.csv` (NSE official closes, "Nifty Bank"),
  reports `output/iron_condor/BANKNIFTY_IC_backtest_*.xlsx`. Calendar, Muhurat days, costs shared.
- StockMock BANKNIFTY report validated 11-Oct-2026 (data/iron_condor/reference/Banknifty IC backtesting_StockMock.xlsx → the two
  banknifty_ic_reference_*.csv): 67 trades (same months as NIFTY), 30Δ, 500-pt hedges, TP 50%, 18-DTE exit; gross ₹25,894, worst
  −₹10,836 (trade 62, −154% of credit on the time-exit day), 41 W / 26 L. 58 time / 5 target (6, 29, 39, 49, 54). Three exits one
  trading day early (24, 41, 42 → MANUAL). Hedges 600 on trades 58 (CE) and 61 (both). Entry differs from NIFTY only for trade 42
  (18-Jun-2024). Lots: StockMock 25 for Jul/Aug-2023 expiries (30, 31) vs NSE 15 (circular FAOP56233) – engine uses 15
  (StockMock total at engine lots ₹24,690). Config set from it: hedge_width 500, ref_exit_dte 18; expiry weekdays confirmed.
- data/shared/banknifty_daily.csv fetched 11-Oct-2026 (NSE official, 1-Oct-2018..9-Oct-2026, 1,987 days = same dates as nifty_daily.csv).
  fetch_index_nse.py skips weekends, so the 7 special weekend sessions were added by hand with ic.nse_index.fetch_day – repeat for
  any new index. make_trades --symbol banknifty reproduces all 67 entry and expiry dates of the report.
- PREVIEW ONLY (StockMock P&L at engine lots, BANKNIFTY's own 10-day move; not an engine result): no filter 67 tr ₹24,690 / DD −₹10,836;
  ±2.5% 37 tr ₹23,031 / −₹6,080; ±2% 28 tr ₹30,130 / −₹5,277; ±3% 46 tr ₹18,848 / −₹9,406. Trade 62 reads +3.03% (skipped at 2.5 and 3).
- Probe 11-Oct-2026 (trades 1, 9, 20, 35, 48, 56, 62, 67): `CNXBAN` CONFIRMED, data 64/64, all years; exact-minute candle missing
  in 13 checks (2021–22 thin: trade 1 had 5 candles before 11:16, trade 9 sold CE stale 41 min); last-traded fallback within 2% of
  StockMock in 59/64; largest diffs ≈ 8–11 pts on 500–3,000-pt premiums (trade 48 both PE legs −9.75, cancels in the spread). Download ≈ 2,608 calls (`download.py --symbol banknifty`) – needs the user's session.
- FIRST BANKNIFTY BACKTEST 11-Oct-2026 (download complete; 30Δ, 500-pt, TP 50%, SL 100%, 18 DTE; README §5.3e; n / gross / net / net DD /
  PF net): no filter 67 / ₹26,060 / ₹8,291 / −₹12,043 / 1.13; ±2.5% 37 / ₹21,185 / ₹11,709 / −₹12,256 / 1.39; ±2% 28 / ₹28,456 / ₹21,373 /
  −₹9,774 / 2.15; ±1.5% 20 / ₹31,131 / ₹26,124 / −₹6,439 / 3.84; ±3% 46 / ₹4,806 net / −₹15,892. By year (±2.5%, net): 2021 +4.1k, 2022 −5.1k,
  2023 +6.6k, 2024 −2.9k, 2025 +2.6k, 2026 +6.5k. Engine vs StockMock (67, no filter): gross ₹26,060 vs ₹24,690; 36 within 3 pts, 55 within 10;
  same exit 61/67. Costs ≈ ₹265/condor = ₹17.8k of ₹26.1k gross (small lot 15–35, big premiums). Credit avg 262 pts = 52% of width → max
  loss ≈ 93% of credit, so the 100% stop is unreachable in 45/67 trades; only 6 targets → effectively a time-exit-only trade.
  The 2 engine stop-losses are BAD PRINTS: trade 37 (29-Jan-2024, condor value 557 > 500 width; stale deep-ITM 47200PE) and 62
  (9-Mar-2026, 517); StockMock's −361 pts on 62 is also beyond max loss. Trade 37 at its time exit: no filter ₹11,423 net; ±2.5% ₹14,841 /
  −₹9,124. NIFTY runs have 0 days with value > width. PROPOSED (not built, user to decide): sanity rule "condor value above its
  hedge width = bad print → skip that daily check". 432 of 487 non-exact prices are 2021–22. Versus NIFTY 300-pt ±2.5% (₹66,052 /
  −₹7,527) BANKNIFTY earns about a fifth with a larger drawdown under the same rules.
- BANKNIFTY 600-PT HEDGES (12-Oct-2026, output/iron_condor/BANKNIFTY_IC_backtest_sm_h600_nofilter.xlsx): NOT A USABLE TEST – the hedge strikes do not trade.
  Far BANKNIFTY strikes six weeks out trade on round 500s; 75% of the sold strikes are on a round 500, so a 600-pt hedge lands on an odd
  hundred (e.g. 34600). Result: 23 of 67 trades had no hedge price at entry and did not run, 17 of the 44 that ran used fallback strikes,
  699 non-exact prices (244 stale > 15 min), and 14 of the 44 show an impossible credit (a wider hedge must collect more than the 500-pt
  condor: 8 collect less, 6 collect 1.5–2.5× as much, e.g. trade 41 credit 637 pts on a 600-pt width). Headline (unreliable): 44 tr net
  −₹8,791 / DD −₹23,334 no filter; ±2.5% 25 tr −₹3,317; the same 44 trades at 500-pt −₹8,159. Only 19 trades are clean (plausible credit, no
  fallback): 600-pt −₹21,355 vs 500-pt −₹19,246, 600 better on 8 – no sign that the wider hedge helps. Do NOT download 700-pt (same odd-strike
  problem). The testable wider hedge is 1,000 pts (lands on round 500s like the 500-pt run, which had 0 trades not run and 1 fallback).
- BANKNIFTY 1,000-PT HEDGES (12-Oct-2026, output/iron_condor/BANKNIFTY_IC_backtest_sm_h1000_nofilter.xlsx; 30Δ, TP 50%, SL 100%, 18 DTE; n / gross / net / net DD /
  worst / PF): data usable – 62 of 67 ran (2, 4, 24, 57, 66 no hedge price), 9 on fallback strikes, 0 days with value > width, credit 1.76× the
  500-pt credit (2 odd: 40 at 1.13×, 64 at 2.28×). No filter 62 / ₹48,358 / ₹32,471 / −₹18,505 / −₹14,421 (trade 62) / 1.35; ±3% 42 / ₹23,237 net /
  −₹21,610; ±2.5% 34 / ₹44,008 / ₹35,593 / −₹13,944 / −₹7,025 / 1.93; ±2% 26 / ₹51,983 / ₹45,623 / −₹10,171 / −₹6,746 / 2.86; ±1.5% 19 / ₹52,204 net /
  −₹3,993 / PF 7.10. Same 62 trades at 500-pt: ₹5,928 net → the wider hedge DOES lift profit (user's idea confirmed; 1,000 better on 42 of 62).
  Why: credit 457 pts = 46% of width (500-pt: 52%), so stop and target work again – 8 targets, 3 real stops at −105% (35, 48, 62);
  costs ≈ ₹256/condor are now 33% of gross instead of 68%. Cost of it: losses double (62 −₹8.9k → −₹14.4k; 48, 19, 35, 51, 16 each −₹3.5k →
  ≈ −₹7k), max loss/condor 543 pts ≈ ₹16.3k at lot 30. By year ±2.5%: 2021 +8.6k, 2022 −8.8k, 2023 +14.1k, 2024 +3.2k, 2025 +10.8k, 2026 +7.7k.
  0.5-pt slip ±2.5% ₹32,473. Versus NIFTY 300-pt ±2.5% (₹66,052 / −₹7,527): about half the profit with nearly twice the drawdown; 174+170
  of the 418 non-exact prices are 2021–22. ±1.5%/±2% look best but were picked after seeing the data (3–4 trades a year). Not adopted.
- BANKNIFTY AS AN ALTERNATIVE IN NIFTY'S SKIPPED MONTHS (12-Oct-2026, user question) – NO. The two filters pick mostly the same months: 10-day
  moves correlate 0.81; at ±2.5% NIFTY passes 45 of 67, BANKNIFTY 36, both 32, NIFTY only 13, BANKNIFTY only 4 (23, 24, 33, 52), neither 17
  (at ±2%: 37 / 27 / both 21 / NIFTY only 16 / BANKNIFTY only 6). The 3 BANKNIFTY-only months with data made −₹3,483 at 1,000-pt (52 −₹3,401).
  Months the finalised NIFTY rule skips but BANKNIFTY ±2.5% passes: 11 tr −₹2,212. Trade P&L correlation NIFTY 300-pt vs BANKNIFTY 1,000-pt
  0.61 (62 months, no filter); both lose in 15 of NIFTY's 24 losing months; 7 of NIFTY's 10 worst months lose on BANKNIFTY too (62, 35, 19,
  16, 52, 22, 15); exceptions 67, 8, 30. Running both (each with its own ±2.5% filter): ₹101,644 / DD −₹17,607 (NIFTY ₹66,052 / −₹7,527 +
  BANKNIFTY ₹35,593 / −₹13,944); finalised NIFTY rule (400-pt) + BANKNIFTY ₹121,321 / −₹11,126. BANKNIFTY adds size, not diversification.
- The `FWD_*` forward-test rule and the skill are NIFTY only. Do not apply NIFTY-fitted thresholds to BANKNIFTY without a test.

## Chat edition of the forward-test skill (13-Nov-2026, user request: use it from Claude chat on mobile)
`.claude/skills/nifty-ic-forward-test/chat_edition/`: `ic_chat_template.py` + `SKILL_template.md` → `build_chat_skill.py` embeds the live
config values (rules, FWD_*, lot sizes, NSE holidays, Muhurat) → `nifty-ic-chat.zip` (committed; `dist/` git-ignored), uploaded by the user to
claude.ai. Standalone, stdlib only, no internet: data from the user (typed / pasted / screenshot) or a read-only Kite connector; prints journal
lines. REBUILD + tell the user to re-upload whenever the rules, lot size or holiday list change.

## Commands
```bash
source .venv/bin/activate
python tests/smoke_test.py      # offline end-to-end test (fake Breeze) – run after code changes
python shared/scripts/login_url.py             # daily Breeze login URL
python strategies/iron_condor/scripts/probe.py [--trades ..]   # data availability check (API)
python strategies/iron_condor/scripts/download.py              # fetch candles (API, restart-safe, ~3,100 calls)
python shared/scripts/fetch_index_nse.py --from YYYY-MM-DD --to YYYY-MM-DD [--replace]   # NIFTY + VIX OFFICIAL daily closes from NSE (no login)
python strategies/iron_condor/scripts/download.py --index      # Breeze daily OHLC – only fills days the files lack (not the official close)
python strategies/iron_condor/scripts/select_strikes.py --ce-delta 0.25 --name ce25   # delta-based sold strikes (API) -> IC_STRIKE_SET=ce25
python strategies/iron_condor/scripts/backtest.py [--trades ..] [--out path]   # offline, writes output/iron_condor/IC_backtest_report.xlsx
# variant options on download.py / backtest.py / export_prices.py (strategies/iron_condor/cli.py -> IC_STRIKE_SET / IC_HEDGE_WIDTH / IC_TREND_FILTER):
python strategies/iron_condor/scripts/select_strikes.py --ce-delta 0.10 --pe-delta 0.10 --around 3 --step 100 --name d10 [--dry-run]   # API, few calls
python strategies/iron_condor/scripts/download.py --strike-set d10 --hedge 500 [--dry-run]     # --dry-run: count calls only, no login
python strategies/iron_condor/scripts/backtest.py --strike-set d10 --hedge 500 --filter off    # -> output/iron_condor/IC_backtest_d10_h500_nofilter.xlsx
python strategies/iron_condor/scripts/export_prices.py [--trades ..] [--out path] # offline, daily leg prices -> output/iron_condor/IC_leg_prices.xlsx
```

## Rules for working in this repo
- NEVER read, print, edit or commit `.env`; never echo API keys, secrets or session tokens.
- NEVER place, modify or cancel orders. This project only reads historical data; do not add
  order-placement code unless the user explicitly asks, and even then ask before running it.
- Breeze limits: 100 calls/min, 5,000/day. Don't run `download.py`/`probe.py` casually –
  ask the user first (it needs today's session token and uses quota).
- Keep all tunable values in `shared/config.py` (shared) or `strategies/<name>/config.py` (rules); keep the entry scripts thin.
- A new strategy gets its own `strategies/<name>/` (config, engine, scripts, analysis), `data/<name>/` and `output/<name>/`; reuse `shared/`.
- Run `python tests/smoke_test.py` after any change to `strategies/iron_condor/`; update README.md when behaviour,
  commands or settings change.
- Small, reviewable commits with clear messages; don't rewrite git history.

## Current status / next steps
Done: data downloaded (200 + 300-pt hedges, NIFTY/VIX daily), rule variations tested, final setup
chosen (300-pt hedges, 18 DTE, SL 100%, TP 50%; net ₹38,322 on 60 trades, max DD −₹11,860), lot sizes
corrected, 15-DTE StockMock manual run reconciled (output/iron_condor/reconcile_manual300_vs_engine.xlsx).
Price sanity rules (28-Sep-2026): entry prices from trades >15 min after 11:16 rejected; a hedge priced
>= its sold leg is a bad print (skip trade at entry / skip that daily check). This dropped trade 29.
10-day trend filter ADOPTED and in the engine (28-Sep-2026): main report = 42 trades, net ₹64,859,
max DD −₹7,243, win 74%, PF 3.46; 21 months skipped (Skipped sheet). Study: output/iron_condor/trend_filter_study.xlsx.
Threshold re-test 1-Oct-2026 (current data, no-filter 66 trades ₹47.3k / DD −₹11.9k): ±1.5 ₹56.6k/−5.5k (27 tr),
±2.0 ₹59.0k/−9.9k, ±2.5 ₹66.1k/−7.5k, ±3 ₹58.3k/−8.5k, ±4 ₹47.9k/−14.7k, ±5 ₹47.5k/−13.9k. CAVEAT: 2021–23
alone picks ±3% (not 2.5), and ±3% ≈ no gain on 2024–26 (₹41.5k vs ₹41.2k); ±2.5 wins 2024–26 because trades
48/52/62 sit between 2.5–3%. Filter idea robust across 1.5–3.5% on the full period; exact 2.5 is partly
fitted – expect a smaller benefit live. Down-move limit: only 3 trades, no evidence (up≤2.5/down≥−2 +₹1.2k).
Tested on top of it, not adopted: VIX level/change, VIX − realised vol (failed 2024–26), 50/200-DMA,
5/20-day moves, range, credit size. Event filters tested 29-Sep-2026 (holding through the event date):
India election results alone skip 7 trades (2 losers/5 winners, ≈ ₹0, DD worse) – no use as a primary
filter; on top of ±2.5% +₹3.9k (all from trade 35) – judgement rule only. Union Budget months were all
winners (6/6 BT, 7/7 SM; skipping costs ≈ ₹18k) – do NOT avoid budgets. US election 2024 = trade 46,
already skipped by ±2.5%.
Tested 28-Sep-2026, not adopted: 30Δ put + 25Δ call (IC_STRIKE_SET=ce25; data/iron_condor/strike_sets/strikes_ce25.csv).
Mixed: +₹5.0k on the 55 common trades (helps 2021/23/24 rallies, hurts 2025–26) but 5 months had
no clean far-call price; full-set ₹36,593 vs ₹38,322 (with filter ₹56,250 vs ₹64,859).
Tested 29-Sep-2026, not adopted: trade the filter months with strikes shifted with the trend
(select_strikes.py --trend-shift; strike sets shiftA = 20Δ trend-side leg, shiftB = 20Δ trend side + 35Δ
other side; output/iron_condor/trend_shift_test.xlsx). Those months stay losing (normal −₹26.5k, A −₹27.2k, B −₹24.5k);
full strategy A ₹37.7k / DD −₹13.2k, B ₹40.4k / DD −₹12.8k vs skipping ₹64.9k / −₹7.2k. Cause: shifting
cuts the credit, so reversals hit the 100%-of-credit stop sooner (trade 50: −₹2.4k → −₹9.8k/−₹10.4k).
Gap-exit rule tested 1-Oct-2026, not adopted (exit all legs on a day NIFTY opens with |gap| >= G vs prior
close; at 15:16 or 09:20; optionally only if losing). Without the trend filter gap>=1.25% @15:16 helps
(₹47.3k/−11.9k → ₹54.7k/−9.9k; trade 62 −₹8.5k → −₹0.9k). With the adopted ±2.5% filter every variant cuts
profit (₹66.1k → ₹55–64.5k): 10 of 14 gap exits were trades that recovered; only gap>=1% lowers DD
(−7.5k → −6.1k) at −₹11k. Trade 62 is already skipped by the filter.
Entry filter + gap exit (gap>=1.25% @15:16) combos: ±3% ₹64.7k/−7.7k (52 tr); ±4% ₹64.5k/−7.7k; up>+4% only
₹62.8k/−7.7k; down<−2.5% or (up>+4% & VIX<15) ₹70.1k/−7.7k (60 tr) vs base ±2.5% ₹66.1k/−7.5k. Gap level is
very sensitive (1.0/1.5% much worse for most); combos win 2021–23, base wins 2024–26; with 0.5–1 pt/leg
slippage base is equal/best. Kept base ±2.5% (1 parameter vs 3–4).
400-pt hedges tested 2-Oct-2026 (IC_HEDGE_WIDTH=400, downloaded; output/iron_condor/IC_backtest_hedge400.xlsx,
output/iron_condor/hedge300_vs_400_trades.xlsx). With ±2.5% filter: 44 trades ₹83,114 / DD −₹9,814 / worst −₹9,814 /
win 75% / PF 3.17 vs 300-pt ₹66,052 / −₹7,527 / −₹7,243 / 73% / 3.20. Credit 181 vs 146, max loss/condor
219 vs 154 pts; better in 5 of 6 years (2022 worse). 0.5 pt slip: ₹73.8k vs ₹56.5k. Not adopted yet –
user's decision (more margin and bigger worst case); default stays 300.
Gap-UP exit tested 2-Oct-2026 (user idea; exit all legs at 15:16 on a day NIFTY opens >= G% above the prior
close). With ±2.5% filter: 300-pt G=1.0% ₹68,023 / DD −₹5,523 (base ₹66,052 / −₹7,527); 400-pt ₹88,148 / −₹6,976
(base ₹83,114 / −₹9,814). Every year positive (2022 −₹3.3k → +₹1.5k). G=1.25/1.5 also ≥ base on profit but DD only
−7.2k; G=0.75 much worse. Helps 2021–23 (₹14.2k→₹21.3k, DD −7.5k→−3.7k), slightly hurts 2024–26 (₹51.8k→₹46.7k).
Key trades 35 (+₹6.3k), 22, 15; 10 small winners trimmed. Gap-DOWN exits are harmful (DD −12k to −16k).
Built into the engine as an optional rule, OFF by default (engine reproduces the test exactly).
Gap-up level by period (4-Oct-2026, 300-pt, filter; 2021–23 / 2024–26): base ₹14.2k / ₹51.8k; 1% ₹21.3k / ₹46.7k; 1.25%
₹19.3k / ₹49.8k; 1.5% ₹19.2k / ₹49.6k. 1% costs 2024–26 ₹5.2k via trades 56 (gap 1.03%, −₹2.8k), 61 (4.69%, −₹1.9k), 43, 41;
1.25% saves only 56 and 43. No 2024–26 loss avoided at any level. 1.25/1.5% lose the DD cut (trade 35: 1.09% gap 15-Nov-23
→ −₹897; next gap 1.71% on 4-Dec → −₹6,933). 1% vs 1.25% hinges on trades 35 vs 56/3 – do not tune further; keep 1%.
Asymmetric hedges tested 2-Oct-2026, not adopted (IC_HEDGE_WIDTH_CE/PE): with ±2.5% filter CE300/PE400
₹72,533 / DD −₹10,935, CE400/PE300 ₹70,920 / −₹11,123 vs 300/300 ₹66,052 / −₹7,527 and 400/400 ₹83,114 / −₹9,814.
Wide side adds ~100 pts risk for ~17 pts credit (max loss ≈237 pts > 400/400's 219); trade 11 −₹635 → SL −₹8,584.
Close-one-side rule tested 2-Oct-2026, not adopted: close the call or put spread when it alone loses >= X% of
total credit. 300-pt with filter: X=40–100% gives ₹16.8k–₹57.7k (vs ₹66.1k) and DD −₹9.0k to −₹16.0k (vs −₹7.5k);
tested side usually recovers, remaining side gets hit on the reversal (60%: 6 helped +₹11.3k, 11 hurt −₹45.3k).
Lock-in-profit tested 2-Oct-2026, not adopted: fixed floor (arm A%, exit at B%) and trailing (T% below peak).
Max DD unchanged in every variant (−₹7,527 / −₹9,814). Best 300-pt arm 25%/floor 5% ₹73,722 (+₹7.7k, 5 exits,
mostly trade 67); neighbours mixed (arm 20/floor 10 ₹59.4k, arm 30/floor 10 ₹63.2k). Too few exits to trust.
Entry-day test set up 2-Oct-2026 (IC_ENTRY_SHIFT=2 Wed; Friday changed at user's request to the PREVIOUS Friday:
IC_ENTRY_SHIFT=-3 IC_ENTRY_TIME=15:16, 48/46 DTE, strike set d30_fri – roll: exit old + enter new at 15:16;
38/66 entries fall on the previous trade's exit Friday, 20 a week later, never overlapping; strike sets d30_s0/d30_s2/d30_s4 = ~30Δ CE+PE
chosen on that day by select_strikes.py --ce-delta 0.30 --pe-delta 0.30 --range 200 --closer 4). Entries were
Monday for 65/67 trades; only trades from Sep-2025 (12) had Tuesday weekly expiries (Thursday before).
Entry-day results (2-Oct-2026, all strikes ~30Δ after widening the search for 6 trades per test): Monday SM
₹66,052/−₹7,527; Monday 30Δ ₹65,171/−₹8,026 (validates strike method); Wednesday ₹27,653/−₹16,280; previous-
Friday 15:16 roll ₹52,881/−₹11,179. Sep-2025+ Tuesday-expiry period: Monday still best. Keep Monday 11:16.
Friday roll with the 10-day move on live 15:16 NIFTY (not prior close): ₹64,015 / −₹7,458 ≈ Monday; the weak 2025–26
was mainly the filter missing Friday's move (trades 50, 62).
No filter: Monday 30Δ ₹45,814/−₹11,488 vs Friday roll ₹36,464/−₹12,011 (Friday better 2021–24, worse 2025–26).
Filter + gap-up 1%: Monday 30Δ ₹65,679/−₹5,550 vs Friday roll ₹51,225/−₹7,458 (weekend gap-ups exit Friday trades on day 1).
CE/PE split filter (3-Oct-2026): with trade 62, CE2.5/PE2.5 best (₹66,052/−₹7,527); CE3/PE2.5 ₹62,516/−₹8,529. Without
trade 62 (hindsight) CE3/PE2.5 ₹71,045/−₹7,243 wins both periods (SM ₹67,407). Fair version – gap rule on ALL trades:
gap-up 1%: CE2.5/PE2.5 ₹68,023/−₹5,523 vs CE3/PE2.5 ₹68,159/−₹5,523 (equal, 6 more trades); gap up-or-down 1%: CE3/PE2.5
₹57,045/−₹8,993 (worse). PE-side limit only touches 3 trades (17, 46, 52). Kept 2.5/2.5.
Up-limit ladder (PE 2.5%): no gap exit 2.5% ₹66,052/−₹7,527, 3% ₹62,516/−₹8,529, 3.5% ₹56,678/−₹10,057; with gap-up 1%:
₹68,023 / ₹68,159 / ₹67,665, all −₹5,523 (PF 4.88 / 3.64 / 3.28). Looser up-limits only work WITH the gap-up exit.
Skipped months split (4-Oct-2026, 300-pt, output/iron_condor/filter_skipped_trades_CE_PE.xlsx): after a rise > 2.5% – 18 trades, 8 profit /
10 loss, −₹15,061: 6 lost on the call side as the rally continued (8, 19, 36, 9, 5, 28 = −₹17.3k), 4 on the put side on a
reversal (62, 16, 48, 50 = −₹18.0k). After a fall > 2.5% – 3 trades (17 +₹2,056, 46 −₹1,570, 52 −₹4,180), −₹3,694. No SL exits.
Skipped months – 10-day move on the next 10 trading days (4-Oct-2026, output/iron_condor/skipped_trades_next_10day_move.xlsx): the reading is
back inside ±2.5% after 1 day in 8 of 21, within 3 days in 13, within 8 days in all (median 2); average after a rise 3.75% →
1.57% (day 5) → −0.33% (day 10). But it often leaves the band again (16, 48, 50 to the down side; 5, 19, 63 back up), and the 4
reversal losers (62, 16, 48, 50) were all back inside within 1–2 days – "enter as soon as it is back inside" would re-take them.
Hedge width with ±2.5% filter (3-Oct-2026, output/iron_condor/IC_backtest_hedge200.xlsx): 200-pt ₹41,596 / DD −₹5,127 / worst −₹4,695 /
max loss ≈96 pts; 300-pt ₹66,052 / −₹7,527 / −₹7,243 / 154 pts; 400-pt ₹83,114 / −₹9,814 / −₹9,814 / 219 pts. Profit÷DD ≈ 8–9
for all three; 0.5-pt slippage: 200 ₹31.8k, 300 ₹56.5k, 400 ₹73.8k.
Strike-cross study (3-Oct-2026, 300-pt, 66 trades): CE hedge crossed → 7/7 losses; CE sold crossed → 15/20 losses; PE sold
crossed → 20/28 profits; PE hedge crossed → 8/16 profits. Call-side exit at NIFTY close >= bought CE (with filter):
₹66,879 / DD −₹5,997 / worst −₹5,523 (base ₹66,052 / −₹7,527); exit at sold CE costs ≈₹12k; PE-side exits double the DD.
Candidate adjustment (not adopted): exit when NIFTY closes above the CE hedge.
PE hedge crossed split by filter (4-Oct-2026): traded months 9 → 6 profit / 3 loss, +₹1,838 (67, 55, 11 lost); skipped months
7 → 2 / 5, −₹16,500. Loss only when NIFTY is still below the bought put at exit (7 of 7; 8 of 9 that recovered made a profit); no early signal.
Built in as optional `CE_BREACH_EXIT_PTS` / `IC_CE_BREACH_EXIT=hedge` (off by default). Combination test: 300-pt + filter –
gap-up ₹68,023/−₹5,523; CE cross ₹66,898/−₹6,018; both ₹67,989/−₹5,523 (CE cross redundant once gap-up is on; fires once,
trade 30). 400-pt: gap-up ₹88,148/−₹6,976; CE cross alone ₹81,190/−₹9,814; both = gap-up. Gap-up remains the one useful exit.
Summary web page: https://claude.ai/artifact/SHyqgqYkgyeEAg4FkPVwqm (republish on changes; shared by the user as "anyone with the link";
last republished 15-Dec-2026 (v38: iron fly section – rule, results 2021–26 / 2019–20, by credit tier vs the condor and the double calendar, whole rulebook with the fly in the 300-pt months, shadow log; header, short version, shadow-log row, next steps (next decision Mon 11-Jan-2027 for the 23-Feb-2027 expiry); v37 (8-Dec-2026): calendar + wing section (30Δ / 15Δ, wings 100/200/300, 43 / 35 DTE – not adopted), IC timing rows (35 → 18 / 11, 49 → 25, 56 → 32 DTE), entry/check-minute robustness incl. 15:00, quarterly-expiry feasibility, next steps (CW closed, 15:00 check decision); claude:search meta added; v36: R18C second shadow log – the hedge within 150 pts – in the forward-test table, short version and next steps, plus the 'cheaper sold calls are not safer' bullet; v35: wording fix (naked ₹2 and ₹3 calls); v34: R18C FORWARD TEST from Tue 8-Dec-2026 (user decision 5-Dec) – header, short-version note, R18C section rewritten: cards (2022–Nov-26
₹52,060 / −₹3,895; Tuesdays 65 tr ₹10,892 / −₹3,730, 2× ₹14,426 / −₹4,253; review line −₹8,500), forward-test settings table (entry / exit / 1 lot / ₹85–90k + ₹10k / 2× shadow /
journal / chat helper), notes on 1.5× vs 2×, slippage and the naked ₹2/₹3/₹5 calls (not adopted); the 3-Dec combination study kept below an h3; R18C now next step 2;
v33: weekly expiry R18C combined with the rulebook – section, short-version note, next step; v32: robustness rechecked with the call calendar; v31: call calendar in rule C group A – cards, chart line (₹153.7k), steps table, structure / year tables, adopted column, next steps; v30: robustness section rechecked for rule C; v29: headline cards, equity chart with a rule C line (axis to ₹160k) and a rule C column in the comparison table; v28) with the rule C section (adopted: DC when VIX >= 15, no trade below 15 in condor-skipped months; summary tables 2019–Nov-2026) and updated next steps; v27 (26-Nov) added the credit-spread follow-up section (EMA trend rule, extra PCS filters – nothing adopted); v26 added the double-calendar section (not adopted); v25 (19-Nov) added the covered-call section; before that (v24) the 500-pt-wing Batman table and the hedged Batman follow-up section (IC vs Batman trade by trade, filters, predictability, early stop) and the unhedged Batman section (after 29-Oct-2026 corrected figures (lot fix, trades 38/41/45, entry-day check; 'Corrections' section; variants 4–6 and the 400 vs 600 table re-run 29-Oct; walk-forward grid still pre-fix); source kept in docs/summary_page.html –
edit that file and publish it with the artifact url).
18-DTE StockMock manual run (data/iron_condor/reference/Iron condor sell 30delta and buy 300 points hedge with
18DTE exit_StockMock.xlsx) validated 28-Sep-2026 (output/iron_condor/manual18_data_check.xlsx,
output/iron_condor/reconcile_manual18_vs_backtest.xlsx): times, expiries, lot sizes, arithmetic all correct; trade 35
was closed manually on 4-Dec (rule exit = SL 5-Dec, corrected using Breeze 5-Dec prices). 59 same-strike
trades: 48 within 3 pts, 55 same exit; mismatches = borderline 50% targets (StockMock/Breeze within
<1 pt of the line) and thin 300-pt hedge prices. StockMock 67 trades ≈ ₹42.7k net (approx costs),
MDD −₹12.9k; with 10-day filter ≈ ₹64.2k, MDD −₹7.2k (backtest ₹64.9k / −₹7.2k) – filter confirmed.
Extra Apr-2026 cycle traded in StockMock (entry 16-Mar-26, PE hedge 400 pts) – not in the backtest.
Fallback rule used by the user when a strike has no price: nearest strike with a price, sold leg kept
near 30 delta (prefer 100 pts closer); hedge 300 pts, else next available (e.g. 400).

Variant workflow built 5-Oct-2026 (README §5.3c): any sold delta (select_strikes.py --around = search around a Black-Scholes
estimate, ~750 calls for 10Δ on all trades vs ~4,100) + any hedge width (--hedge). All three variant tests below are done.
40Δ sold legs tested 5-Oct-2026, NOT adopted (strike set d40, all 66 trades; output/iron_condor/IC_backtest_d40_h300[_nofilter].xlsx,
IC_backtest_d40_h200[_nofilter].xlsx). With the ±2.5% filter, same 45 trades (net / max DD / win / PF): 30Δ+300 ₹66,052 / −₹7,527 /
73% / 3.20; 40Δ+300 ₹43,912 / −₹6,186 / 69% / 2.64; 40Δ+200 ₹23,838 / −₹5,585 / 64% / 2.16 (30Δ+200 ₹42,911 / −₹4,695). No filter:
40Δ+300 ₹23,673 / −₹12,171; 40Δ+200 −₹1,699 / −₹19,423 (30Δ+300 ₹47,298 / −₹11,860). 0.5-pt slippage: 40Δ+300 ₹34.4k, 40Δ+200 ₹14.3k.
Why: credit is 203 of 300 pts (141 of 200), so the 50% target (≈100 pts) was never reached – 0 targets vs 11 – and the 100% stop
is beyond the maximum loss, so it cannot trigger; every trade is a time exit. Worse in every year. TP/SL as % of credit do not
fit 40Δ; a fair retest would need its own TP/SL (not done).
Delayed entry for skipped months tested 5-Oct-2026, NOT adopted (re-check the filter the next Monday, enter a fresh 30Δ/300-pt
IC at 35–38 DTE if inside ±2.5%; strike set d30_nm, --entry-shift 7): 13 of 21 months qualify; 12 run (trade 20 not downloaded):
5 profit / 7 loss, net −₹22,988 (same months at the original entry −₹19,742; skipping = ₹0). 3 stop-losses (62 −₹11.4k,
12 −₹6.8k, 8 −₹6.5k); helped 50, 9, 16, hurt 12, 5, 62. A calm reading one week later does not make these months safe.
Exit-DTE ladder WITH the ±2.5% filter (5-Oct-2026, 300-pt, 45 trades; net / max DD): 17 ₹64,819 / −₹11,416; 18 ₹66,052 / −₹7,527;
19 ₹62,376 / −₹7,527; 20 ₹58,490 / −₹7,527; 21 ₹52,829 / −₹7,243; 22 ₹43,972 / −₹7,243; 23 ₹37,508 / −₹9,880; 25 ₹34,074 / −₹7,332.
The popular "exit at 21 DTE" costs ₹13.2k for no drawdown gain: for Thursday expiries 18 DTE already means Friday = 20 DTE, and
21 DTE is one day earlier (Thursday); for Tuesday expiries it is 3 trading days earlier. Fewer targets reached (11 → 4). Keep 18.
"45 DTE entry" = what the backtest did with Thursday expiries (Monday = 45 DTE); 43 DTE is the same Monday for Tuesday expiries.
Calendar bug fixed 5-Oct-2026: download.py --trades rebuilt data/shared/nifty_trading_days.csv from the first selected trade, dropping
earlier days (then treated as holidays). build_calendar now merges with the existing file. Breeze daily data has gaps: calendar
lacked 18-Dec-2025, nifty_daily.csv lacked 1-Feb-2023 and 21-Jul-2025 (patched from NSE; trade 26 reading −0.27% → +1.36%, no
decision changed). Trade 60's 18-Dec-2025 candles downloaded 5-Oct-2026: main report unchanged
(45 trades / ₹66,052 / −₹7,527).
10Δ + 500-pt hedges in the filter-skipped months (5-Oct-2026, strike set d10, output/iron_condor/IC_backtest_d10_h500_nofilter.xlsx), NOT
adopted: only 11 of 21 months could be run – in the other 10 the call hedge 500 pts beyond the 10Δ call had no price at 11:16
(strikes 300+ pts beyond a 10Δ call mostly do not trade 6 weeks out; puts are fine). The 11 that ran: 5 target / 6 stop-loss,
net −₹15,235 vs −₹9,185 for the 30Δ/300-pt condor on the same months. Credit only ≈50 pts (30Δ ≈141), so the 100% stop sits
close: stops at 1.0–1.7× credit (−₹1.5k to −₹4.9k) against ≈₹1–1.8k per win. Not an alternative for skipped months.
2019–2020 OUT-OF-SAMPLE RUN (7-Oct-2026; trade set 2019_2020, strike set d30_2019_2020, lot 75; Breeze has the data;
output/iron_condor/IC_backtest_2019_2020_d30_2019_2020_h300[_nofilter].xlsx). Same rules (30Δ, 300-pt, TP 50%, SL 100%, 18 DTE).
With the ±2.5% filter: 15 trades, net −₹7,579, max DD −₹18,795, worst −₹11,002, win 67%, PF 0.76 (2019 −₹1,242, 2020 −₹6,337);
0 targets, 2 stop-losses: 2002 (entry 10-Feb-2020, COVID crash, −₹11,002) and 1907 (Jul-2019, NIFTY −6.3%, −₹9,478); 1903
(Mar-2019 rally +4.5%, −₹6,770). No filter: 23 trades −₹34,106 / DD −₹40,887 (2003 crash month −₹18,732; 2004 not run – no
price). The filter still helps (+₹26.5k) but does not make these years profitable. Gap-up 1% exit makes it worse (−₹9,808 /
DD −₹22,923). 2019–2026 with filter: 60 trades ₹58,472, max DD −₹18,795, win 72%, PF 1.95 (2021–26 alone: ₹66,052 / −₹7,527 /
PF 3.20). LESSON: plan for a drawdown of ≈₹19k per lot, not ₹7.5k; a fast 6–9% fall hits the stop even from a calm start.
Caveats: 300 pts ≈ 2.5–3.5% of NIFTY then (1.2% now); thinner 2019–20 option data (many FFILL/STALE prices).
2019–2020 four-way (7-Oct-2026, net / max DD / worst): no filter −₹34,106 / −₹40,887 / −₹18,732; gap-up 1% only −₹20,363 / −₹27,144 /
−₹9,478; ±2.5% filter −₹7,579 / −₹18,795 / −₹11,002; filter + gap-up −₹9,808 / −₹22,923 / −₹9,478. Gap-up alone helps (+₹13.7k) but
₹12.2k of that is the Mar-2020 crash month (2003: a 1.35% bounce on 18-Mar got it out early) – it worked as a crash exit, not as
a call-side rule. On the 15 filtered trades it costs ₹2.2k (1909: 2.38% gap on the 20-Sep-2019 tax-cut rally, +₹304 → −₹5,248).
2019–2020 with 400-pt hedges (7-Oct-2026, output/iron_condor/IC_backtest_2019_2020_d30_2019_2020_h400[_nofilter].xlsx; net / max DD / worst):
filter 400-pt −₹4,531 / −₹20,046 / −₹12,430 (PF 0.88) vs 300-pt −₹7,579 / −₹18,795 / −₹11,002 (PF 0.76); no filter 400-pt −₹22,170 /
−₹31,189 vs 300-pt −₹34,106 / −₹40,887 (the two no-filter runs differ in one month: 1905 / 2004). Same pattern as 2021–26: wider
hedges = bigger wins (+₹10.6k on 10 winners) and bigger losses (−₹7.6k on 5 losers; 1907 −₹9.5k → −₹12.4k). Still a losing period.
2019–2026 with filter: 300-pt 60 trades ₹58,472 / DD −₹18,795 / PF 1.95; 400-pt 59 trades ₹78,583 / DD −₹20,046 / PF 2.02.
Credit/width filter (user idea, 7-Oct-2026; trade only if net credit >= 48% of the 300-pt width = 144 pts; 300-pt, net / max DD /
worst / PF). 2021–26 (66 trades): no filter ₹47,298 / −₹11,860; ±2.5% 10-day 45 tr ₹66,052 / −₹7,527 / −₹7,243 / 3.20; credit>=48%
38 tr ₹40,295 / −₹9,434 / −₹5,345 / 2.49; BOTH 26 tr ₹40,271 / −₹4,003 / −₹3,731 / 4.72. 2019–20: 10-day −₹7,579 / −₹18,795; credit>=48%
5 tr +₹5,889 / −₹1,688; both 3 tr +₹3,801. 2019–26: 10-day 60 tr ₹58,472 / −₹18,795 / PF 1.95; credit>=48% 43 tr ₹46,184 / −₹9,434 /
2.61; both 29 tr ₹44,072 / −₹4,003 / 4.52. No stop-loss in 8 years with credit>=48%. Skips the 2019–20 losers (1903 36%, 1907 37%,
2002 39%) and 62/35/67 (47.1/46.2/47.0%). CAVEATS: threshold is sharp – 46% gives no benefit (DD −₹10.2k), 47% −₹10.2k, 49% −₹6.1k,
50% −₹4.6k (22 tr); the three big 2021–26 losers sit just under 48. On its own it is worse than the 10-day filter in 2021–26
(skips 19 filtered trades worth +₹25.8k incl. 6 targets). Ratio rises with VIX (corr 0.37) = sell only when premium is rich.
Not adopted yet – candidate to shadow-log in the forward test (credit/width at entry).
Credit/width at 47.5% (7-Oct-2026): ≈ same as 48%. 2021–26 alone 41 tr ₹41,320 / DD −₹10,209 (48%: 38 tr ₹40,295 / −₹9,434); with the
10-day filter 28 tr ₹40,101 / −₹4,712 / PF 3.77 (48%: 26 tr ₹40,271 / −₹4,003 / 4.72). Only trades 22 (47.58%, −₹3,654), 27 (47.63%,
+₹3,483) and 12 (47.88%, +₹1,195) change; 2019–20 identical (5 tr +₹5,889). 47.0% lets trade 62 (47.13%, −₹8,529) and 2006 back in.
The useful line is anywhere from 47.2% to 48% – decided by 3–4 trades; do not tune finer.
Credit/width split by side (7-Oct-2026; CE ratio = (sold CE − bought CE)/300, PE likewise; 2021–26 averages CE 26.4%, PE 22.1%), NOT
useful. A side's credit does not predict that side's result (correlation −0.01 CE, −0.04 PE). CE-only limits cut profit with no
DD gain (CE>=24%: ₹31.9k / −₹10.7k). PE-only looks good in 2021–26 (PE>=23%: 17 tr ₹20.8k / −₹4.6k) but loses in 2019–20 (−₹4.6k;
PE>=25% −₹10.9k). Two-sided grids over 2019–26: CE>=23 & PE>=21 ₹46.9k / −₹12.6k; CE>=25 & PE>=22 ₹42.3k / −₹9.3k; CE>=26 & PE>=22
₹37.8k / −₹6.1k – none beats the single total>=48% rule (₹46.2k / −₹9.4k) and neighbouring cells jump around. The 2019–20 put-side
losers (2002, 1907) had normal put credit and very low CALL credit (17.7%, 15.5%), so only the total caught them. Keep the total.
Second filter with credit/width (7-Oct-2026, search over 10-day move, 5/20-day moves, VIX level, VIX − realised vol; 300-pt; net / max
DD). AND-filters on top of credit>=48% do not add profit (best: & |10d|<=2.5% ₹40.3k / −₹4.0k in 2021–26). What adds profit is a
TWO-TIER rule that brings back thin-credit months only when the market is very calm:
  trade if (credit>=48% and |10d move|<=2.5%) OR (credit<48% and |10d move|<=1%).
2021–26: 34 tr ₹58,661 / −₹5,523 / PF 4.59 (10-day only 45 tr ₹66,052 / −₹7,527); 2019–20: 7 tr +₹12,122 / −₹1,688 (10-day only
−₹7,579 / −₹18,795); 2019–26: 41 tr ₹70,782 / −₹5,523 / PF 4.92, no stop-loss, no losing year, 0.5-pt slip ₹61.7k (10-day only
₹58,472 / −₹18,795 / ₹44.4k). Without the 2.5% cap on rich-credit trades: 55 tr ₹72,894 / −₹9,434.
WARNING – fitted after seeing all the data: the 1% limit is a knife edge. At 1.25% trades 1910 (−1.18%, −₹2.6k) and 2002 (−1.22%,
COVID stop −₹11.0k) come in and 2019–20 falls to −₹1.5k / DD −₹12.7k; at 1.5% 2021–26 rises to ₹66.3k. Credit line 47.25–50%
all similar. NOT adopted. Honest test = years never looked at (2017–18 if Breeze has them) or forward shadow-logging.
VIX level, VIX − realised vol, 5-day and 20-day moves as the second filter: no consistent gain in both periods.
Two-tier rule on 400-pt hedges, 2021–26 (7-Oct-2026, output/iron_condor/filter_comparison_2021_2026_hedge400.xlsx; net / max DD / PF): no filter
65 tr ₹61,439 / −₹14,946 / 1.68; ±2.5% 10-day 44 tr ₹83,114 / −₹9,814 / 3.17; two-tier 33 tr ₹74,434 / −₹6,976 / 4.64 (credit line
45% of the 400-pt width = the same richness as 48% of 300; using the 300-pt condor's 48% as the signal: 34 tr ₹76,228 / −₹6,976).
48% of 400 is too strict (two-tier 25 tr ₹64,970; credit alone 12 tr). Same picture as 300-pt (₹66,052 / −₹7,527 → ₹58,661 /
−₹5,523): ≈ ₹7–9k less profit, ≈ ₹2–3k less drawdown, 11 fewer trades, no stop-loss. 300-pt file: output/iron_condor/filter_comparison_2021_2026.xlsx.
User leaned towards the two-tier rule on 7-Oct-2026, then discarded it on 8-Oct-2026 (see below).
Trade 60's 18-Dec-2025 candles for the 200 and 400-pt hedges were downloaded 7-Oct-2026; 400-pt results unchanged (₹83,114).
300 vs 400-pt under each single filter (8-Oct-2026; net / max DD / worst / PF). 2021–26: 300 ±2.5% 45 tr ₹66,052 / −₹7,527 / −₹7,243 /
3.20; 400 ±2.5% 44 tr ₹83,114 / −₹9,814 / −₹9,814 / 3.17; 300 credit>=48% 38 tr ₹40,295 / −₹9,434 / −₹5,345 / 2.49; 400 credit>=46% 28 tr
₹49,944 / −₹10,102 / −₹6,954 / 3.32. 2019–20: 300 ±2.5% −₹7,579 / −₹18,795; 400 ±2.5% −₹4,531 / −₹20,046; 300 credit>=48% 5 tr +₹5,889 /
−₹1,688; 400 credit>=46% 3 tr −₹2,604 / −₹11,055 (2011: −₹9,068). 2019–26: 300 ±2.5% ₹58,472 / −₹18,795; 400 ±2.5% ₹78,583 / −₹20,046;
300 credit>=48% ₹46,184 / −₹9,434; 400 credit>=46% 31 tr ₹47,339 / −₹11,055. 400-pt DD is ≈ ₹1–2.5k (10–30%) deeper than 300-pt
under either filter; its worst trade ≈ 30% bigger (max loss/condor 219 vs 154 pts). Credit-only on 400 is not robust: 45%
−₹14,509 DD, 46% −₹10,102, 47% −₹6,074, and it did not hold in 2019–20 the way 48% on 300 did.
Both filters together (±2.5% AND credit/width), 2021–26 (8-Oct-2026; net / max DD / worst / PF): 300-pt & >=48% 26 tr ₹40,271 / −₹4,003 /
−₹3,731 / 4.72 (±2.5% alone 45 tr ₹66,052 / −₹7,527); 400-pt & >=46% 19 tr ₹52,633 / −₹2,989 / −₹1,558 / 13.9 (±2.5% alone 44 tr ₹83,114 /
−₹9,814). 400-pt line is sensitive: & >=45% 23 tr ₹58,379 / −₹4,407 (trade 15 at 45.6% comes in), & >=48% 8 tr ₹24,197 / −₹1,430.
Roughly 3 trades a year at 400-pt – tiny sample; not run on 2019–20 for 400-pt (300-pt both: 3 tr +₹3,801).
400-pt filter tuning (8-Oct-2026, user's pick = ±2.5% AND credit>=46% of 400; n / net / max DD; 2021–26 | 2019–20 | 2019–26):
±2.5 & 46%: 19 ₹52,633 −₹2,989 | 1 −₹1,986 | 20 ₹50,647 −₹2,989.   ±2.5 & 45%: 23 ₹58,379 −₹4,407 | 2 +₹3,821 | 25 ₹62,200 −₹4,407.
±2 & 45%: 18 ₹55,772 −₹1,558 | 2 +₹3,821 | 20 ₹59,593 −₹1,986.     ±2 & 46%: 17 ₹52,127 −₹1,558.   ±3 & 46%: 20 ₹55,045 −₹2,989.
Stable plateau: credit 45–46.5% × move limit 2–3% all give ₹52–58k with DD −₹1.6k to −₹4.4k (the only swing trade is 15: 45.6%,
+2.49%, −₹4,407). Beyond ±3% or below 45% the DD jumps to −₹7k…−₹15k. The UP limit is what matters (no up limit: DD −₹13k); the
down limit hardly matters. Gap-up exit on top: no gain (₹44.4k / −₹3.5k). Two-tier form (rich ±2.5 / thin ±1) at 46%: 30 tr
₹72,333 / −₹6,976 | 7 tr +₹18,831 | 37 tr ₹91,165 / −₹6,976, but thin ±1.25 lets 2002 in (2019–20 +₹2.7k / DD −₹14.1k) – same
knife edge as at 300-pt. CAVEATS: ≈3 trades a year, longest idle gap 11 months; in 2019–20 only 1–2 months pass because 400 pts
was a much wider hedge at NIFTY 9–12k (ratios 30–46%), so those years do not really test the rule. Not adopted.
USER DECISION 8-Oct-2026: the two-tier rule (thin credit allowed inside ±1%) is DISCARDED – not useful in the current NIFTY regime.
Do not propose it again. Goal now: lower the 400-pt drawdown and compare with the finalised 300-pt (±2.5% only).
400-pt drawdown ladder, 2021–26 (n / net / max DD / worst) vs 300-pt final 45 / ₹66,052 / −₹7,527 / −₹7,243: 400 ±2.5% only 44 /
₹83,114 / −₹9,814 / −₹9,814; + credit>=42% 36 / ₹75,635 / −₹6,976 / −₹6,976; + credit>=45% 23 / ₹58,379 / −₹4,407; + credit>=46% 19 /
₹52,633 / −₹2,989 / −₹1,558; ±2% + credit>=45% 18 / ₹55,772 / −₹1,558; ±2.5% + gap-up exit 44 / ₹88,148 / −₹6,976 (but 2019–20
−₹11,624 / −₹29,035); ±1.5% only 27 / ₹71,974 / −₹6,976. Credit line is bumpy between 41 and 45%: 41% −₹9,814 (trade 35 at 41.6%
still in), 42–43% −₹6,976, 44% −₹8,512 (25 tr ₹50,957), 45% −₹4,407. Floor without a >=44% line = trade 67 (43.6%, flat market,
−₹6,976). 2019–20: 400 ±2.5% −₹4,531 / −₹20,046; + credit>=42% 4 tr +₹9,675 / −₹1,986; >=45% 2 tr +₹3,821; >=46% 1 tr −₹1,986.
400-pt: credit>=42% vs gap-up exit (8-Oct-2026; user prefers 400-pt ±2.5% + credit>=42% as the comparable alternative to the 300-pt
final). The −₹9,814 drawdown of 400-pt ±2.5% is trade 35 (stop-loss), NOT trade 67; trade 67 (−₹6,976) is what remains after either
fix. Both fixes work by removing trade 35 (credit 41.6%; gap-up 1.09% on 15-Nov-23 → −₹1,179), so they are substitutes: 2021–26
credit>=42% 36 tr ₹75,635 / −₹6,976; gap-up 44 tr ₹88,148 / −₹6,976; both 36 tr ₹74,346 / −₹6,976 (no extra gain). 2019–20: credit>=42%
4 tr +₹9,675 / −₹1,986; gap-up 15 tr −₹11,624 / −₹29,035. 2019–26: credit>=42% 40 tr ₹85,309 / −₹6,976 / PF 4.35 vs gap-up 59 tr
₹76,524 / −₹29,035 vs 400 ±2.5% only ₹78,583 / −₹20,046 vs 300-pt final ₹58,472 / −₹18,795. Caveat: the 42% line is set by trade 35.
Switching hedge width by credit (user idea, 8-Oct-2026; all inside the ±2.5% filter; r4 = credit / 400-pt width; n / net / max DD;
2021–26 | 2019–20 | 2019–26). Always 300: 45 ₹66,052 −₹7,527 | 15 −₹7,579 −₹18,795 | 60 ₹58,472 −₹18,795. Always 400 (trade 29 at 300):
45 ₹85,711 −₹9,814 | 15 −₹4,531 −₹20,046 | 60 ₹81,180 −₹20,046.
SWITCH 400 if r4>=42% else 300: 45 ₹84,645 −₹7,424 [36×400, 9×300] | 15 −₹3,624 −₹16,459 | 60 ₹81,021 −₹16,459 – 400-pt profit with the
300-pt drawdown in 2021–26; lines 42–46% all give ₹80–85k / −₹7,424. 400 if r4>=42% else SKIP: 36 ₹75,635 −₹6,976 | 4 +₹9,675 −₹1,986 |
40 ₹85,309 −₹6,976. THREE-WAY 400 if r4>=45%, 300 if 42–45%, skip below 42%: 36 ₹72,249 −₹5,611 | 4 +₹7,040 | 40 ₹79,288 −₹5,611
(trade 67 at 300-pt −₹5,523 instead of −₹6,976). The thin months (r4<42%) traded at 300-pt: +₹9.0k in 2021–26 (incl. trade 35
−₹7,243), −₹13.3k in 2019–20 → they are what brings the −₹16k drawdown back. Why wider-when-rich works: 400 beats 300 by ₹13.8k
on the 19 months with r4>=46% (worst loss −₹1,558) but only by ₹1.1k on the 8 months below 42% (worst −₹9,814). Reverse rule
(300 when rich) and switching on the 300-pt ratio or on the 10-day move are worse. Signal must be r4, not r3. Not built in.
Ideas to add trades/profit to 400-pt ±2.5% & credit>=42% at similar DD (8-Oct-2026; base 2021–26 36 tr ₹75,635 / −₹6,976; 2019–26 40 tr
₹85,309 / −₹6,976). (1) Rich credit allowed a bigger 10-day move: only ">=48% at any move" helps (2021–26 40 tr ₹84,536 / −₹6,976;
2019–26 45 tr ₹102,661) but it is 5 trades and a knife edge – at 47% trade 16 (47.9%, −₹6,074) comes in → DD −₹10,481; with a
3.5–4% cap DD −₹13k to −₹20k. Not reliable. (2) Rich credit after a FALL only (>=46% & move < −2.5%): +1 trade, +₹2.9k, DD same –
too few (trade 17). After a RISE: DD −₹16k to −₹20k, never. (3) Profit target 60% instead of 50%: ₹79,261 / −₹6,976 (+₹3.6k, 4
targets instead of 11); 75% = no target ₹79,389 – small gain, DD unchanged, slower exits. (4) SIZING, not a filter: 2 lots when
credit>=46%, 1 lot at 42–46%: 2021–26 ₹128,267 / −₹6,976, 2019–26 ₹135,956 / −₹6,976 (worst rich-credit month −₹1,558 per lot;
at >=45% DD −₹10,488). Doubles margin and the theoretical max loss in those months – user's call. Not tested (need downloads):
a second index (BANKNIFTY/SENSEX), a second staggered condor per month.
Profit target on the finalised 300-pt ±2.5% (8-Oct-2026; 2021–26 net, DD −₹7,527 at every level): 50% ₹66,052 (11 targets); 55% ₹67,349
(7); 60% ₹65,004 (4); 65–75% ₹65,472 (1–0). 60% does NOT help at 300-pt (−₹1,048): four trades gain ₹0.5–1.3k each, but trades 26
and 60 miss the target and fall back (₹3,476 → ₹1,170; ₹4,183 → ₹1,902). 2019–20 unchanged at every level (no target was hit).
The target barely matters (range ₹65.0–67.3k); keep 50% for 300-pt. (400-pt + credit>=42%: 60% gave +₹3.6k.)
400-pt StockMock manual run VALIDATED 9-Oct-2026 (data/iron_condor/reference/IC sell 30delta and 400 points hedge with 50%TP, 100%SL and 18DTE
exit_StockMock.xlsx; output/iron_condor/reconcile_manual400_vs_backtest.xlsx). File checks all clean: 68 trades × 4 legs, entries 11:16, exits
15:16, expiries = reference, lot sizes = config.LOT_SIZES, leg P&L adds up, every exit obeys the rules (51 time / 16 target / 1 stop,
no early or late exit), hedges 400 pts except trade 29 CE 350 (18800/19150). StockMock 68 trades gross ₹79,003, MDD −₹12,235.
Engine vs StockMock on the 65 common trades: same exit reason 65/65, same exit day 64/65 (trade 31: SM target 7-Aug at 50.1%,
engine 9-Aug), same strikes 59/65; of those 49 within 3 pts and 56 within 5 pts, credit diff avg −0.04 pts. Gross ₹76,213 (SM) vs
₹77,145 (engine); with ±2.5% filter 44 trades ₹93,662 / DD −₹9,720 (SM) vs ₹93,568 / −₹9,540 (engine gross; net ₹83,114 / −₹9,814).
Strike differences = user's manual picks 50–100 pts from the reference sold strike: 13 (CE 18600 vs 18650), 33 (CE 20400 vs 20300),
37 (CE 22700 vs 22750), 38 (PE 21300 vs 21350), 45 (CE 26000 vs 26050), 46 (CE 25900 vs 26000). StockMock-only: 24 (−₹2,725, no
Breeze data), 29 (+₹3,863, engine has no 400/350-pt call hedge price at 11:16), Apr-2026 cycle (entry 16-Mar-26, +₹1,652, 10-day
move −9.2% → filtered anyway). 400-pt engine results confirmed.
StockMock 400-pt file revised by the user 9-Oct-2026 ("…_StockMock-2.xlsx", same folder): only two trades changed, both call
spreads moved to the engine's strikes – trade 37 (15-Jan-24) CE 22700/23100 → 22750/23150, P&L ₹2,936 → ₹2,650 (engine gross
₹2,565); trade 46 (14-Oct-24) CE 25900/26300 → 26000/26400, −₹1,547 → −₹1,778 (engine −₹1,661). Overall ₹79,003 → ₹78,486, MDD
unchanged −₹12,235. Reconciliation with -2: same strikes 61/65; 65 common gross ₹75,696 (SM) vs ₹77,145 (engine); with the ±2.5%
filter ₹93,376 (SM) vs ₹93,568 (engine). Remaining strike differences: 13, 33, 38, 45.
400-pt credit>=45% by 10-day limit (9-Oct-2026, 2021–26; n / net / max DD / worst): no 10-day filter 33 / ₹52,542 / −₹14,509 / −₹6,954;
±2.5% 23 / ₹58,379 / −₹4,407; ±2% 18 / ₹55,772 / −₹1,558; ±1.5% 13 / ₹44,805 / −₹1,558; ±1% 8 / ₹33,335 / −₹990 (7 winners, 1 loser,
₹4,167 per trade; none in 2022 or 2024). Tightening from ±2.5% to ±1% drops 15 trades worth +₹25,044 (4 losers incl. trade 15
−₹4,407, 11 winners) to save ₹3.4k of drawdown. 2019–20: 2 trades +₹3,821 at ±1% and at ±2.5%. Output: output/iron_condor/hedge400_credit45_trades.xlsx.
400-pt grid: credit line 40–47% × 10-day limit ±1–3.5% (9-Oct-2026; 2021–26 n / net / max DD, then 2019–26 net / DD). Two stable zones,
with a worse band between them (43–44%: ₹51–66k, DD −₹7.0k to −₹8.5k):
 ZONE A "more profit" – credit>=42% (41–43) with ±2–2.5%: 31–36 tr, ₹73–76k, DD −₹6,976 (floor = trade 67); 2019–26 ₹83–85k / −₹6,976.
 ZONE B "low drawdown" – credit>=45–46% with ±2–2.5%: 17–23 tr, ₹52–58k, DD −₹1,558 to −₹4,407; 2019–26 ₹50–62k / −₹2.0k to −₹4.4k.
   Best cell: 45% & ±2%: 18 tr ₹55,772 / −₹1,558 (2019–26 ₹59,593 / −₹1,986); 45% & ±2.25%: 21 / ₹58,259 / −₹2,989; 45% & ±2.5%: 23 /
   ₹58,379 / −₹4,407; 46% & ±2.5%: 19 / ₹52,633 / −₹2,989.
 Light option: credit>=40% & ±2.5%: 43 tr ₹82,714 / −₹9,814 (≈ no credit filter in 2021–26) but 2019–26 ₹92,389 / −₹9,814 vs ₹78,583 /
   −₹20,046, because it sits out the 2019–20 months with ratios 30–39%.
 Limits beyond ±3% or below 40% are worse everywhere; ±1–1.5% starves (≤13 trades in zone B). Differences inside a zone are 1–3
 trades (15, 35, 67) – pick the zone, not the cell. Not adopted; engine has no credit filter setting yet.
What the big 400-pt losers share (9-Oct-2026, 65 trades 2021–26, no filter). Ten worst: 62 −₹11,604, 35 −₹9,814, 8 −₹7,228, 67 −₹6,976,
19 −₹6,954, 16 −₹6,074, 30 −₹4,991, 52 −₹4,773, 22 −₹4,744, 15 −₹4,407 (7 call side, 3 put side; 5 of them pass ±2.5%: 35, 67,
30, 22, 15). The ONE common attribute is what NIFTY did AFTER entry: a one-way move of 4–7.7% by the exit (all ten). Size of the
entry→exit move vs result: |move| < 2% → 33 trades, 0 losers, +₹132.8k; >= 3% → 25 trades, 21 losers, −₹81.8k; >= 5% → 10 trades,
10 losers, −₹57.1k (correlation with P&L −0.83). Sold strikes sit ≈3% (call) and ≈2% (put) from spot, so a 4–5% move runs
through the 400-pt spread. Three patterns: (a) rebound rally after a correction, VIX 18–25, NIFTY 6–13% below its high (15, 19,
22, 52); (b) low-volatility grind to new highs, VIX 11–13 (8, 30, 35); (c) falls – with gap-downs (62, 16) or a slow drift
with no 1% day (67). NOTHING known at entry separates them sharply: 10-day move (5 of 10 beyond ±2.5%), credit < 45% (7 of 10),
VIX − realised vol (1.3 vs 2.3 for winners) only tilt the odds – which is what the two filters already use. VIX level, distance
from the high, 20-day move, strike distance: no difference between losers and winners.
Early exits / adjustments for losing trades tested 9-Oct-2026 on 400-pt (base ±2.5% 44 tr ₹83,114 / −₹9,814; ±2.5% & credit>=42% 36 tr
₹75,635 / −₹6,976), ALL NOT ADOPTED – do not re-test:
(1) Early loss stop at day N (P&L <= −10/−25/−40% of credit at day 3/5/8/10/12/15): worse in every case (e.g. day 10 & <= −25%:
    5 trades, 2 final losers, exiting costs ₹22.9k). 30 of 65 trades were at −25% at some point; 11 of them ended in profit.
(2) Early NIFTY-move exit (|move from entry| >= 2/2.5/3% at day 3–12): worse in every case (day 10 & >= 2.5%: 15 trades, only 3
    final losers, exiting costs ₹56k). An early move does not predict the final result.
(3) Lower or stepped profit target: flat TP 20/25/30/35/40% → ±2.5% ₹58.5k/72.5k/71.0k/70.7k/74.6k, DD unchanged −₹9,814; with
    credit>=42%: TP 25% ₹73,221 / −₹6,192 / worst −₹4,744, win 92%, 14 days held (trade 67 exits at +25% instead of −₹6,976) – costs
    ₹2.4k for ₹0.8k of DD. 300-pt: TP 20–40% ₹45–56k vs ₹66k. "50% then 25% after day 6–10" = same as flat 25%.
(4) Buy an extra hedge when NIFTY closes beyond the sold strike / mid-spread / hedge strike: −₹53k to −₹84k added over 65 trades
    (helps 62 +₹62.8k, 35 +₹22.7k but 30 of 46 crossings reverse and the extra option decays). Much worse.
Why reactions fail: breaches usually revert before the exit. Timing of the damage: 7 of the 10 worst trades were flat or in
profit at day 10 (67 was +28%); the loss came in the last 5–8 trading days. Trades that reached −75% of credit never recovered
(5 of 5) – only late confirmation. Untested (need downloads): rolling the untested side closer, re-centring the condor,
two half-size condors entered two weeks apart.
Direction after a strong 10-day move (10-Oct-2026; NIFTY, every Monday Nov-2018..Sep-2026 = 384 weeks; return over the next 18 trading
days ≈ the holding period). All weeks: avg +0.7%, up 60%, above −2% in 79%. After a RISE > 2.5% (99 weeks): avg +1.5%, up 68%, above
−2% in 84%, worst −9.1% → mild continuation, supports a PUT credit spread. After a FALL < −2.5% (46 weeks): avg +1.2%, median
+3.2%, up 67%, below +3% in only 50%, worst −22.7% → the market usually BOUNCES, so a CALL spread after a fall is the wrong side.
Splits after a rise (data-mined, treat as hints): VIX not down >10% in 10 days → up 87% / above −2% 92% (52 wks) vs VIX fell >10%
→ up 47% / 74% (47 wks); >4% above 50-DMA → 82% / 93% vs 55% / 75%; rise inside a 60-day downtrend → up 48% / 67%. Size of the rise,
200-DMA, distance from the high: no use. CAVEAT – the edge has faded: after-rise weeks up 80–86% in 2019–2023 but 50% (2024),
60% (2025), 14% (2026, 7 weeks). No reliable 20–30 day direction call exists; best statement = "after a rise NIFTY stayed above
−2% about 5 times in 6". Credit-spread rule (TP/SL etc.) still to be confirmed by the user; not backtested yet.
Credit spread in filter-skipped months TESTED 10-Oct-2026, NOT adopted (user idea: put spread after a 10-day rise > 2.5%, call spread
after a fall; same 30Δ sold strike and 300-pt hedge as the IC, entry 11:16, daily 15:16 check, TP 50% of the spread's own credit,
18-DTE exit; output/iron_condor/credit_spread_skipped_months.xlsx; n / net / max DD). USER RULE, SL 100%: 2021–26 21 tr −₹11,170 / −₹21,171;
2019–20 8 tr +₹13,157; 2019–26 29 tr +₹1,987 / −₹21,171 (PF 1.05). SL 200%: 2021–26 −₹18,454 / −₹31,885; 2019–26 −₹4,060 / −₹31,885.
By leg (SL 100%, 2019–26): PUT after a rise 24 tr +₹10,744 / −₹15,040 (17 targets, 6 stops; 2019–20 6 of 6 targets +₹15,783,
2021–26 18 tr −₹5,039; by entry year 2021–23 +₹3.7k, 2024–26 −₹8.7k); CALL after a fall 5 tr −₹8,757 (wrong side, as the direction
study said); put after a fall 5 tr +₹1,199; call after a rise 24 tr −₹14,586. SL 100% beats SL 200% everywhere (stops overshoot:
−₹2.8k to −₹7.0k on ≈₹1.6–2.6k wins). Average credit 65–80 pts on about the same margin as the full IC. Reversal months
(16, 50, 62, 48, 12, 33) are the losers. Skipping those months remains the better choice.
Credit spread in skipped months with a 200-pt hedge (10-Oct-2026, 2021–26, 30Δ sold strike, put spread after a rise, 18 trades; net /
max DD / worst): SL 100% −₹10,311 / −₹13,358 / −₹4,279 (9 targets, 8 stops, credit 46 pts) vs 300-pt −₹5,039 / −₹15,040 / −₹6,155 (11 / 6,
credit 65); SL 200% −₹10,594 / −₹18,489 vs 300-pt −₹13,069 / −₹26,500. User rule incl. call spread after a fall: 200-pt −₹14.4k (SL 100%)
/ −₹14.3k (SL 200%). Narrower hedge = smaller loss per trade but more stops (trades 1 and 13 flip from target to stop) and smaller
wins → worse total. PENDING (need the user's Breeze session): 100-pt hedge on the 30Δ strikes (67 calls); 25Δ strikes – strike set
d25_skip already selected offline (PE avg 143 pts further out, delta 0.249) – candles 173 calls (300-pt) + ≈136 (200) + ≈198 (100);
20Δ strikes: select_strikes --pe-delta 0.20 --ce-delta 0.20 --around 3 --name d20_skip (3 calls) + candles. Spread simulator is a
scratch script (not in the repo yet); move it into ic/ if the idea survives.
Credit spread in skipped months with a 400-pt hedge (10-Oct-2026; 30Δ sold strike; n / net / max DD / worst). PUT spread after a rise,
SL 100%: 2021–26 18 / −₹3,857 / −₹16,472 / −₹7,542 (11 targets, 6 stops, credit 82 pts); 2019–20 7 / +₹25,817 (7 of 7 targets); 2019–26
25 / +₹21,960 / −₹16,472 / PF 1.72. SL 200%: 2021–26 −₹14,484 / −₹31,618 / −₹14,923; 2019–26 +₹11,333 / −₹31,618. User rule (plus call
spread after a fall): SL 100% 2021–26 −₹11,786 / −₹24,401, 2019–26 +₹10,808; SL 200% 2021–26 −₹21,162 / −₹38,296. Width ladder,
put after a rise, SL 100%, 2021–26: 200-pt −₹10,311; 300-pt −₹5,039; 400-pt −₹3,857 – same 11 winners / 6 losers at 300 and 400,
wider only scales them. By year (400-pt): 2021 +₹4.7k, 2022 +₹2.7k, 2023 −₹0.2k, 2024 −₹3.7k, 2025 −₹4.6k, 2026 −₹2.8k. No width makes
2021–26 profitable; the whole 2019–26 gain is 2019–20. Not adopted.
USER PLAN 10-Oct-2026: deploy the 400-pt IC when |10d move| <= 2% AND credit >= 45% of the 400-pt width; otherwise a 300-pt IC under a
filter still to be chosen. Options for the 300-pt part (n (400/300) / net / max DD; 2021–26 | 2019–20 | 2019–26; r4 = 400-pt credit
ratio, r3 = 300-pt ratio): 400 rule only, rest skipped: 18 ₹55,772 −₹1,558 | 2 +₹3,821 | 20 ₹59,593 −₹1,986.
 + 300 on the rest inside ±2.5%: 45 (18/27) ₹80,784 −₹7,424 | 15 −₹6,258 −₹19,093 | 60 ₹74,525 −₹19,093 (3 losing years).
 + 300 on the rest inside ±2.5% & r4>=42%: 36 (18/18) ₹71,774 −₹5,523 | 4 +₹7,040 −₹1,986 | 40 ₹78,814 −₹5,523 (PF 4.71) ← best balance.
 + 300 inside ±2.5% & r4>=40%: 43 ₹77,329 −₹7,424 | 4 +₹7,040 | 47 ₹84,369 −₹7,424.   + 300 inside ±2%: 38 ₹73,727 −₹9,752 | 2019–26 −₹18,196 DD.
 + 300 inside ±2.5% & r3>=48%: 27 (18/9) ₹57,403 −₹3,820 | 3 +₹5,122 | 30 ₹62,525 −₹3,820.   r3>=45/46%: ₹61–63k / −₹9,752 (worse).
 + 300 inside ±1.5%: 32 ₹78,916 −₹5,523 | 9 −₹194 −₹12,988 | 41 ₹78,721 −₹12,988.
The 27 "remaining" ±2.5% months at 300-pt made +₹25,012 in 2021–26 (19 winners; losers 35 −₹7,243, 67 −₹5,523, 30, 22, 15, 55, 41, 11).
300-pt alone for reference: ±2.5% 45 ₹66,052 −₹7,527 | 2019–26 ₹58,472 −₹18,795; ±2.5% & r3>=48% 26 ₹40,271 −₹4,003 | 2019–26 ₹44,072 −₹4,003.
Awaiting the user's choice; nothing built into the engine yet.
OPTION C vs the current forward-test rule (10-Oct-2026; user prefers C on 2021–26, not yet adopted/built). C = 400-pt IC if |10d move|
<= 2% and credit >= 45% of the 400-pt width; else 300-pt IC if |10d move| <= 1.5%; else skip. Current = 300-pt IC if |10d| <= 2.5%.
2021–26: current 45 tr ₹66,052 / DD −₹7,527 / worst −₹7,243 / win 73% / PF 3.20 / 1 losing year / 0.5-pt slip ₹56,492;
C 32 tr (18×400 + 14×300) ₹78,916 / −₹5,523 / −₹5,523 / 81% / 7.30 / 0 losing years / slip ₹72,056. Where the +₹12,864 comes from: 18
trades moved to 400-pt +₹14,732 (16 of 18 better); 13 trades dropped (10-day move 1.5–2.5% without rich credit) made +₹1,866 in
total = 5 losers −₹17.7k (35, 22, 15, 55, 41) and 8 winners +₹19.6k; 14 trades unchanged. 2019–20: current −₹7,579 / −₹18,795; C 9 tr
−₹194 / −₹12,988 (still takes the Feb-2020 stop −₹11,002: move −1.22%). 2019–26: current 60 tr ₹58,472 / −₹18,795 / PF 1.95; C 41 tr
₹78,721 / −₹12,988 / PF 3.80. Caveats: 3 thresholds chosen on this data; trade 67 (−₹5,523) is in both; ≈5 trades a year.
Option C tweaks tested 10-Oct-2026 (n / net / max DD; 2021–26 | 2019–26). Base C: 32 ₹78,916 −₹5,523 | 41 ₹78,721 −₹12,988.
STABILITY: 400-pt move limit 1.75/2/2.25/2.5% with credit 45–46% and 300-pt limit 1.25–1.75% all give ₹70–89k / −₹5,523; the only
cliff is a 300-pt limit of ±2% (−₹9,752: lets in 22 and 55). 300-pt limit 1.25 ₹71.3k, 1.5 ₹78.9k, 1.75 ₹86.8k (adds 51, 58, 40) –
1.5 sits mid-plateau; keep it. Credit 44% adds a losing year (trade 22).
SIMPLER FORMS: one move limit ±1.5% for both widths 27 ₹67,950 −₹5,523 (−₹11k: drops rich-credit trades at 1.5–2%); one limit ±2%
₹73,727 −₹9,752; same months all at 400-pt 32 ₹82,940 −₹6,976 | ₹85,600 −₹14,068; all at 300-pt ₹64,184 −₹5,523.
SAFETY FLOOR (best tweak): no 300-pt trade when the 400-pt credit is below 40% of width (160 pts): 2021–26 31 ₹78,057 −₹5,523
(only trade 45 drops) but 2019–20 becomes 4 tr +₹7,040 (Feb-2020 stop had 35.4%) → 2019–26 35 ₹85,097 −₹5,523, no losing year.
Floors 38–41% all similar; 42% cuts 2021–26 to ₹70,664. TP 60% on the 400-pt trades only: ₹82,331 −₹5,523 (+₹3.4k); on both ₹79,532.
EASY FORM (same trades as C + floor), credit in points of the 400-pt condor: move <= 1.5%: >= 180 pts → 400-pt; 160–180 → 300-pt;
< 160 → skip. Move 1.5–2%: >= 180 pts → 400-pt, else skip. Move > 2%: skip. Not adopted/built yet – user to confirm.
Forward-test tools updated 10-Oct-2026: ic_tools.py `rules` prints the FWD rule set; `filter` gives the FWD verdict (trade / trade
only if rich / skip) plus the earlier rule's; `strikes` prices the 400-pt and 300-pt condors, decides the width from the 400-pt
credit and the 10-day move (or --move), shows target 60%/50%; `check` uses a 60% target when the journal row is a 400-pt condor.
Journal template gained rule_decision, hedge_width, credit_400_pts, credit_300_pts, earlier_rule_decision. The engine itself has
no FWD option – backtest numbers for the adopted set come from combining the 300/400-pt no-filter runs.
DATA-SOURCE FINDING 11-Oct-2026 (user cross-check): data/shared/nifty_daily.csv from Breeze (download.py --index, 1-day candles) is NOT NSE's
official close – Breeze's daily close is the last traded index value, NSE's official close is the last-30-minute average.
On the 134 dates behind the 67 filter readings: average gap 5.7 pts, max 40 pts (e.g. 10-Nov-2023 19,443.45 vs 19,425.35; 13-Nov-2023
19,440.15 vs 19,443.55). 10-day move differs by 0.04 pts on average, max 0.24. Decisions that flip with NSE official closes:
±2.5% none (earlier rule and main report unchanged, 45 tr ₹66,052); ±2% three – trade 31 (2.11 → 1.96), 35 (1.99 → 2.01), 38 (1.94 → 2.01);
±1.5% one – trade 14 (1.41 → 1.60). Adopted forward-test rule (TP 50% basis): Breeze 31 tr ₹78,057 / −₹5,523; NSE 30 tr ₹77,931 /
−₹5,523 (only trade 38 drops, +₹126). "±2% for both widths, credit 40–45% at 300-pt" variant: Breeze 37 tr ₹72,869 / −₹9,752; NSE
36 tr ₹82,313 / −₹5,523 – because trade 35 (stop-loss) reads 2.01% and is skipped. So that variant's verdict hangs on 0.02 pts of
one reading; do not treat ±2% vs ±1.5% for the 300-pt leg as settled. The forward-test skill already uses NSE official closes
(live readings follow NSE, not Breeze). 2019–Aug-2020 rows in nifty_daily.csv are already NSE. DONE 11-Oct-2026: data/shared/nifty_daily.csv and india_vix_daily.csv
now hold NSE official values for Aug-2020..9-Oct-2026 incl. the weekend special sessions (fetch_index_nse.py --replace; Breeze
backup only in the session scratchpad). Breeze vs NSE by year: avg gap 2020 9.7 / 2021 11.5 / 2022 12.3 / 2023 8.0 / 2024 4.9 pts
(max 245), 2025–26 identical. download.py --index now only fills days the file lacks (never overwrites). Re-run with NSE closes:
main report unchanged (45 tr ₹66,052 / −₹7,527; 400-pt ±2.5% 44 tr ₹83,114 / −₹9,814); every trade's own P&L unchanged; readings
that crossed a line: 14 (1.41 → 1.60), 31 (2.11 → 1.96), 35 (1.99 → 2.01), 38 (1.94 → 2.01). Rule results on NSE closes (2021–26, n /
net / DD): adopted, TP 60% on 400: 30 ₹81,346 −₹5,523; adopted TP 50%: 30 ₹77,931; no floor: 31 ₹78,790; 300-pt limit 1.25%: 27 ₹70,276;
1.75%: 32 ₹84,909 −₹5,523; ±2% both: 36 ₹82,313 (TP 60%: ₹85,729) −₹5,523; ±2.25% both: 39 ₹77,133 −₹7,424; ±2.5% both: 43 ₹77,804
−₹7,424. NOTE: all filter/threshold studies above this entry (dated up to 10-Oct-2026) used Breeze closes; anything decided at
the ±1.5% or ±2% line by trades 14, 31, 35 or 38 should be re-read with that in mind. Working table: scratch sw_nse.pkl.
FINAL FOUR-WAY COMPARISON on NSE official closes (11-Oct-2026; output/iron_condor/final_variant_comparison.xlsx; 1 lot, net; 400-pt trades with the
60% target; n / net / max DD / worst / PF). 2021–26: no filter (300-pt) 66 / ₹47,298 / −₹11,860 / −₹8,529 / 1.67; ±2.5% (300-pt) 45 /
₹66,052 / −₹7,527 / −₹7,243 / 3.20; "±2% both" (400-pt if credit>=45%, 300-pt if 40–45%) 36 (17+19) / ₹85,729 / −₹5,523 / −₹5,523 / 5.67;
ADOPTED (400-pt ±2% & >=45%, 300-pt ±1.5% & >=40%) 30 (17+13) / ₹81,346 / −₹5,523 / −₹5,523 / 7.49. 2019–20: −₹34,106 / −₹40,887; −₹7,579 /
−₹18,795; both credit rules 4 tr +₹7,040 / −₹1,986. 2019–26: 89 / ₹13,192 / −₹42,721; 60 / ₹58,472 / −₹18,795; 40 / ₹92,768 / −₹5,523 (PF 5.56);
34 / ₹88,386 / −₹5,523 (PF 7.09). The two credit rules differ by 6 trades with a 1.5–2% move: 51 +₹3,900, 58 +₹3,077, 31 +₹2,328,
40 +₹908, 22 −₹3,654, 55 −₹2,178 = +₹4,382. Trade 35 (2.01%) is out of both by 0.01.
500-PT HEDGES ON THE 17 RICH-CREDIT MONTHS (11-Oct-2026, user idea; NIFTY, the months the §1b rule trades at 400-pt: |10d move| <= 2%
and 400-pt credit >= 45%; stop 100%; 500-pt hedges downloaded for all 67 months; output/iron_condor/nifty_hedge500_vs_400_rich_credit_trades.xlsx;
net / max DD / worst / win / targets). 400-pt TP 50% ₹55,646 / −₹1,558 / −₹1,558 / 82% / 6; 400-pt TP 60% ₹59,061 / same / 3;
500-pt TP 50% ₹70,204 / −₹1,815 / −₹1,815 / 88% / 7; 500-pt TP 60% ₹73,619 / same / 3. 500 beats 400 on 15 of 17 trades (+₹14.6k);
credit 224.5 vs 191.5 pts, maximum loss per condor 275.5 vs 208.5 pts (+32%). Whole §1b rule with 500 instead of 400 on those
months: 36 tr ₹100,287 (TP 60%) / DD −₹5,523 vs ₹85,729 / −₹5,523 (the drawdown is trade 67, a 300-pt trade). Only 1 of the 17 needed
a fallback strike (53); over all 67 months 6 did, all on the call side. CAVEATS: these 17 months contain only 3 losers, the
largest −₹1,815, so the test says nothing about a bad month at 500-pt – over all 66 months with no filter 500-pt is ₹71,053 /
DD −₹16,938 / worst −₹15,031 (400-pt ₹61,439 / −₹14,946 / −₹11,604). More margin. 2019–20 not run at 500-pt. Not adopted – user's call.
FIVE-WAY COMPARISON incl. 500-pt (11-Oct-2026, NIFTY 2021–26, NSE closes, net; output/iron_condor/five_variant_comparison_500pt.xlsx; n / net / max DD /
worst / PF / 0.5-pt slip). (1) no filter 300-pt 66 / ₹47,298 / −₹11,860 / −₹8,529 / 1.67 / ₹33,318. (2) ±2.5% 300-pt 45 / ₹66,052 / −₹7,527 /
−₹7,243 / 3.20 / ₹56,492. (3) FINALISED §1b (±2%; 400-pt TP 60% if credit>=45%, 300-pt if 40–45%) 36 / ₹85,729 / −₹5,523 / −₹5,523 / 5.67 /
₹77,669. (4) ±2%, 500-pt TP 50% on ALL months with credit>=40% 36 / ₹110,219 / −₹9,515 / −₹9,515 (trade 30) / 4.68 / ₹102,159. (5) ±2%; 500-pt
TP 60% if credit>=45%, 300-pt if 40–45% 36 / ₹100,287 / −₹5,523 / −₹5,523 / 6.47 / ₹92,227. Credit ratio = 400-pt condor's in all three.
(4) vs (5): the 19 thin-credit months make ₹40,015 at 500-pt vs ₹26,668 at 300-pt (15 better), but the 4 losers grow: 30 −₹3,731 →
−₹9,515 (stop-loss; fallback call strikes, credit only 142 pts), 67 −₹5,523 → −₹8,527, 22 −₹3,654 → −₹5,794, 55 −₹2,178 → −₹2,880. No losing
year in 3, 4, 5. 500-pt max loss/condor ≈ 289 pts (≈ ₹18.8k at lot 65). 2019–20 not run at 500-pt. Nothing adopted – user's call.
VARIANT 5 TWEAKS (11-Oct-2026; user prefers variant 5 = ±2%, 500-pt TP 60% if 400-pt credit>=45%, 300-pt if 40–45%: 36 tr ₹100,287 / DD −₹5,523;
all from cached data; net / max DD) – NOTHING beats it at the same drawdown, do not re-test: target on the 500-pt trades 50% ₹96,872,
60% ₹100,287, 70% or none ₹100,953 (all −₹5,523). Credit line for 500-pt: >=42/43% ₹109k / −₹8,527 (trade 67 goes to 500-pt); >=44% ₹97,444 /
−₹5,794 + a losing year (trade 22); >=44.5% ₹99,585; >=46% ₹97,974; >=47% ₹92,533. Three tiers 500/400/300: 400-pt for 42–45% or 43–45% ₹103.5–104.3k /
−₹6,976 + losing year; 400-pt for the whole 40–45% tier ₹108,973 / −₹6,976 + losing year. Move limit for the 500-pt trades: ±1.75% ₹95,268; ±2.25%
₹103,210 / −₹5,523 (adds trades 38 and 43, readings 2.01 and 2.05); ±2.5% ₹105,507 / −₹6,211 + losing year (15, 41). Floor 38–39% ₹101,146 (adds 45);
41% ₹98,613; 42% ₹87,489. Plateau: credit line 44.5–46%, move limit 2–2.25%. Untested (needs downloads): 600-pt on the 17 rich months
(349 calls; all 67 months 1,259), 500-pt in 2019–20. Sizing (2 lots in rich months) is the user's call, not a filter.
600-PT HEDGES ON THE 17 RICH-CREDIT MONTHS (11-Oct-2026, NIFTY; only those 17 months downloaded at 600-pt; output/iron_condor/
nifty_hedge_400_500_600_rich_credit_trades.xlsx; net / max DD / targets; TP 50% | TP 60%): 400-pt ₹55,646 | ₹59,061 / −₹1,558; 500-pt ₹70,204 |
₹73,619 / −₹1,815; 600-pt ₹84,392 | ₹88,271 / −₹2,045 (7 | 4 targets, 0 stops, win 88%). Each extra 100 pts adds ≈ ₹14.6k on these months
(600 beats 500 on 16 of 17; trade 42 −₹1,815 → −₹2,045). Credit 191.5 / 224.5 / 254.1 pts; MAX LOSS per condor 208.5 / 275.5 / 345.9 pts
(≈ ₹13.6k / ₹17.9k / ₹22.5k at lot 65). Whole §1b-style rule with 600-pt on the rich months + 300-pt on the 40–45% months: 36 tr ₹114,939
(TP 60%) / DD −₹5,523 / PF 7.23 (500-pt ₹100,287; 400-pt ₹85,729). Only 2 of 17 on fallback strikes (44, 53; call spread 50 pts closer);
92 non-exact daily prices vs 69 at 500-pt. CAVEAT: the gain is linear in width because none of these 17 months had a real loss – the test
cannot show the cost of a bad month; the wider the hedge the closer this is to a short strangle. Not adopted – user's call.
SIX-WAY SUMMARY (11-Oct-2026, NIFTY 2021–26, net; output/iron_condor/six_variant_comparison.xlsx): adds (6) ±2%, 600-pt TP 60% if 400-pt credit>=45%,
300-pt if 40–45%: 36 tr ₹114,939 / DD −₹5,523 / worst −₹5,523 / win 81% / PF 7.23 / 0.5-pt slip ₹106,879, no losing year – to the five above
(₹47,298; ₹66,052; ₹85,729; ₹110,219 / −₹9,515; ₹100,287).
GAP-UP vs THE BIG LOSERS, re-checked for the variant-6 rule (12-Oct-2026, user observation "Nov-2023 and Feb-2026 lost because of >1% gap-ups").
Trade 35 (Nov-2023): yes – gap-ups 1.09% (15-Nov) and 1.65% (4-Dec), call-side stop. Trade 62 (Feb-2026): NO – it was a fall with three
gap-DOWNS (−2.06% 2-Mar, −1.92% 4-Mar, −2.38% 9-Mar); its only gap-up (1.05% on 10-Mar) was a bounce after the damage; put-side loss.
All 66 months at 300-pt, no filter: a >=1% gap-up during the trade 21 tr / 7 losers / −₹2,708; only gap-downs 11 tr / 6 losers / −₹1,425;
no 1% gap 34 tr / 11 losers / +₹51,430 – months with any 1% gap make nothing. Ten worst: gap-up came first in 35, 19, 22, 15; gap-downs
in 62, 16, 8, 52; no gap at all in 67 and 30. Inside the 36 months of the forward-test rule: 9 had a gap-up, only 1 lost (22). Gap-up 1%
exit ON TOP of variant 6: ₹103,851 / DD −₹5,523 vs ₹114,939 / −₹5,523 → costs ₹11.1k (saves 22 +₹4.2k; cuts winners 3, 14, 56, 4, 61, 21,
18). The ±2% filter already skips the gap-up losers 35, 19, 15, 16. Gap-up exit stays OFF; keep logging gap-up days in the journal.
BAND 2–2.5% AT 300-PT WITH AN EARLY EXIT (13-Oct-2026, user idea: trade the months with a 10-day move of 2–2.5% at 300-pt and find an early
exit for trade 35). The 8 band trades (2, 6, 15, 29, 35, 38, 41, 43) make −₹2,595 at 300-pt (35 −₹7,243, 15 −₹3,347, 41 −₹1,285). Early exits
applied to the band trades only (band total / trades changed): gap-up >=1% → 15:16 exit +₹5,748 / 5 (35 −₹960 on 15-Nov-23, 15 −₹367; costs
2, 43, 41 ≈ ₹0.3k each); NIFTY +2% above the entry-day close +₹4,516 / 4; NIFTY close >= sold CE − 100 +₹4,205 / 4; close >= sold CE or
loss >= 30% of credit +₹1,180 / 3 (35 −₹4,058); loss >= 50% −₹770; gap-up >=1.5%, loss >= 75%, close >= bought CE ≈ no help (35 exits at −₹5.1k
to −₹6.9k); "loss >= 25% by day 5" never fires. Trade 35's path: −10% of credit on the 15-Nov gap day, −14% to −26% for two weeks, −54% on
29-Nov (close above the sold call), −96% on the 4-Dec gap (1.65%), stop 5-Dec – no loss-based signal before 29-Nov.
Variant 6 + band at 300-pt (n / net / DD): no extra rule 44 / ₹112,344 / −₹7,243 (worse, a losing year); + gap-up 1% exit on the band only
44 / ₹120,687 / −₹5,523 (with the 40% credit floor, i.e. without trade 29: 43 / ₹118,091); + NIFTY +2% exit 44 / ₹119,455 / −₹5,523.
The same exits applied to EVERY month cost money (inside ±2%, 37 trades at 300-pt, base ₹68,646: gap-up 1% ₹62,660; sold CE ₹50,561; loss 30%
₹37,459; NIFTY +2% ₹39,231) – so they are only usable as a band-only rule. 2019–20 has one band trade (1903, +2.28%, −₹6,770): no 1% gap-up,
so the exit does not save it; only the credit floor would (credit 36% of the 300-pt width). VERDICT: gain ≈ ₹3–6k over 6 years from 7–8
trades, resting on trades 35 and 15; a rule chosen to catch one known trade. Not adopted – candidate to shadow-log (band month → note the
300-pt condor and the first 1% gap-up day).
C/W INSIDE THE MONTHS BEYOND ±2.5% (13-Oct-2026, user question; 21 months, 400-pt, TP 50%, total −₹21,675, 9 W / 12 L): C/W does NOT separate
winners from losers – correlation with P&L 0.21, winners average 46.0% vs losers 43.9%, and the bands alternate: <40% 0 W / 2 L −₹8,116;
40–42% 1 / 1 +₹3,676; 42–44% 0 / 3 −₹19,007 (36, 52, 62); 44–45% 3 / 1 +₹7,608; 45–47% 2 / 2 −₹5,920; 47–48.5% 0 / 2 −₹8,818 (16, 50); >=48.5%
3 / 1 +₹8,901 (5, 13, 17, 63). Cumulative: >=45% 10 tr −₹5,837; >=46% −₹2,689; >=47% +₹83; >=48% 4 tr +₹8,901 / worst −₹1,673 – the only
positive cut, and it is the known knife edge (trade 16 at 47.9% = −₹6,074; same finding as 8-Oct "rich credit at any move"). 2019–20 beyond
±2.5% (8 months, 400-pt): only 2004 is >= 48% (50.4%, +₹8,450); 2011 at 46.0% −₹9,068, 2007 at 45.9% +₹2,771. Not adopted; do not re-test.
50-DTE ENTRY / 25-DTE EXIT / TP 40% TEST (user request 16-Oct-2026, on the 400-pt C/W variants; 400-pt data downloaded, 300-pt not). User chose
the Monday seven weeks before the expiry week (52 DTE for Thursday expiries, 50 for Tuesday) over exact 50 DTE (would be Wednesdays).
Trade set w7 (make_trades --entry-weeks 7; 68 trades incl. the Apr-2026 expiry; entries 7 days before the reference, 8 for 2208/2504);
strike set d30_w7 to select (~1,300 calls); candles 400-pt ≈ 1,700 calls, 300-pt hedges ≈ 850 more (for the 300-pt tier). New per-run
settings IC_EXIT_DTE / --exit-dte and IC_TP / --tp (defaults 18 / 50; NIFTY reports byte-identical before/after, checked 16-Oct-2026).
Note: holding period 52→25 = 27 days ≈ current 45→18; TP 40% and exit 21+ DTE were each worse on the current timing.
RESULT (18-Oct-2026, 400-pt, 64 common expiries, output/iron_condor/entry50_exit25_tp40_400pt.xlsx; n / net / max DD / losing years) – NOT ADOPTED, do not
re-test: the requested timing (Monday 7 weeks before = 50–52 DTE, exit 25 DTE, TP 40%, SL 100%) is much worse under every filter. ±2.5% & C/W>=42%:
38 / ₹50,978 / −₹7,491 / 2 vs current (43–45 → 18 DTE, TP 50%) 36 / ₹75,635 / −₹6,976 / 1. ±2% & C/W>=45%: 20 / ₹43,505 / −₹6,557 / 2 vs 17 / ₹55,646 /
−₹1,558 / 0. ±2.5% only: 45 / ₹36,448 / −₹13,433 / 3 vs 44 / ₹83,114 / −₹9,814 / 1. No filter: ₹10,332 / −₹20,275 vs ₹59,670 / −₹14,946.
Which part does the damage (±2.5% only, 400-pt): TP 50 → 40 at the current timing −₹8.5k (₹74,648); exit 18 → 25 DTE at the current entry
−₹37.4k (₹45,692, 0 targets, 14 days held); entry a week earlier with exit 25 ₹39,726 – the extra early week adds nothing. The profit is
made between 25 and 18 DTE. Earlier strikes are also thinner (14 trades on fallback strikes vs 2; 563 non-exact prices vs 378; 4 not run).
Credit a little higher (187.5 vs 180.2 pts, C/W 46.9% vs 45.0%). TP 60% at the current timing ₹88,104 (±2.5%) – same as found before.
RISK/REWARD 400-pt vs 600-pt on the forward-test rule (18-Oct-2026, output/iron_condor/risk_reward_400_vs_600.xlsx; 17 rich-credit months, TP 60%, rest of the
rule 300-pt): whole rule ₹85,729 vs ₹114,939, both DD −₹5,523 (trade 67, 300-pt). Rich months: net ₹59,061 vs ₹88,271; W/L 14/3 vs 15/2; avg win
₹4,407 vs ₹6,068, avg loss −₹879 vs −₹1,372; worst −₹1,558 vs −₹2,045. Per condor: credit 191.5 vs 254.1 pts, C/W 47.9% vs 42.3%, max loss 208.5 vs
345.9 pts (₹13,554 vs ₹22,485 at lot 65), credit÷max loss 0.92 vs 0.74; a 100% stop = credit ≈ ₹12,446 vs ₹16,515 at lot 65. Profit ÷ average
max loss 5.2× vs 4.7× (per rupee at risk 400 is slightly better); wins needed to repay one stop ≈ 2.8 vs 2.7, one max loss ≈ 3.1 vs 3.7.
Worst intra-trade dip (MAE) only 37% (400, trade 21) / 34% (600) of max loss – no rich month came near a stop. 600 = more absolute profit,
same efficiency or slightly worse per rupee at risk, ≈ 1.7× the worst case and the margin. User's call; config holds 600 (variant 6).
TREND-BIASED IC IN THE FILTER-SKIPPED MONTHS – RE-CHECKED 21-Oct-2026 (user asked again; same as the 29-Sep test, now with NSE closes and
the current engine; 300-pt; 21 months beyond ±2.5%, 19 with data): normal condor −₹18,755 (19 common −₹17,527); A = trend-side leg moved
out to 20Δ −₹27,207; B = trend side 20Δ + other side moved in to 35Δ −₹24,482. Whole strategy: skip ₹66,052 / −₹7,527; trade normal
₹47,298 / −₹11,860; A ₹38,844 / −₹13,187; B ₹41,570 / −₹12,779. Shifting cuts the credit (≈145 → 89–121 pts) so reversals hit the stop
sooner (50: −₹2.4k → −₹9.8k / −₹10.4k; 48, 16, 8 stops). Helps the continued rallies (5, 36, 46, 28) but not enough. Do not re-test;
400-pt version would need 141–201 calls and has the same mechanics.
20Δ SOLD + 500-PT HEDGES IN THE FILTER-SKIPPED MONTHS (21-Oct-2026, user idea; strike set d20_skip, deltas 0.18–0.21; 20 of 21 months ran (1 no
price), 4 on fallback strikes, 0 days with value > width; output/iron_condor/skipped_months_20delta_500pt.xlsx) – NOT ADOPTED, do not re-test, and 15Δ
not worth downloading. 20 tr −₹42,030 / 10 W / 10 L / worst −₹10,622 vs the normal 30Δ/300-pt on the same months −₹19,358 / 8 W / 12 L.
After a rise 17 tr −₹33,552 (30Δ −₹15,664); after a fall 3 tr −₹8,478 (−₹3,694). Exits 7 stop / 6 target / 7 time. Credit 121 vs 144 pts
but max loss 379 pts (≈ ₹24.6k at lot 65) – credit ÷ max loss 0.32. More winners, much bigger losers: stops at −100% to −147% (62, 52, 50,
19, 8, 9, 36). Whole strategy: skip ₹66,052 / −₹7,527; add 30Δ/300 ₹46,694 / −₹11,860; add 20Δ/500 ₹24,023 / −₹22,305.
20Δ / 500-PT IN SKIPPED MONTHS WITH TIGHTER STOPS (21-Oct-2026; output/iron_condor/skipped_months_20delta_500pt_stops.xlsx; 20 trades): SL 100% −₹42,029
(7 stops); SL 75% −₹37,286 (10 stops, worst −₹9,182); SL 50% −₹31,253 (11 stops, worst −₹9,182) vs 30Δ/300-pt SL 100% −₹19,357. Whole strategy
(45 months inside ±2.5% at 300-pt + these): SL 50% ₹34,799 / DD −₹18,648 vs skipping ₹66,052 / −₹7,527. Tighter stops cut the big losers
(52 −₹10.3k → −₹5.9k, 62 −₹10.6k → −₹6.4k, 19, 8) but stop out a winner (12 +₹2.3k → −₹5.2k) and with one check a day the stop overshoots
(50: −94% of credit at the 50% stop). Still far worse than skipping. Not adopted; do not re-test.
DIRECTIONAL STRUCTURES IN THE FILTER-SKIPPED MONTHS (21-Oct-2026, user request: credit spread vs hedged ratio spread, risk 3–4% of capital;
2021–26, 21 months beyond ±2.5%, 1 lot, 11:16 entry, 15:16 check, 18-DTE exit; scratch simulator on cached candles, costs approximate;
output/iron_condor/skipped_months_credit_vs_ratio_spread.xlsx) – NEITHER ADOPTED. Credit spread (put spread after a rise, call spread after a fall, 30Δ
sold, TP 50% / SL 100% of its own credit; reproduces the 10-Oct test): 200-pt 21 tr −₹14,341 / DD −₹17,356, max loss ≈ ₹9.9k (lot 65); 300-pt
−₹11,129 / DD −₹21,075, max loss ≈ ₹15.2k; put-after-rise only 300-pt 18 tr −₹5,024 (2021 +₹3.8k … 2025 −₹10.8k). Hedged ratio spread =
broken-wing 1×2×1 in the direction of the move (after a rise: +1 CE 30Δ, −2 CE 20Δ, +1 CE 20Δ+500; mirror with puts after a fall): only 16
of 21 run (no far-call price in 1, 8, 13, 19, 23), 16 tr −₹10,368 / DD −₹12,780 / worst −₹5,371 (33), debit ≈ 30 pts, max loss avg ₹11.5k,
up to ₹19.7k (28: 200-pt inner gap); every trade a time exit – at 18 DTE the structure has barely moved (P&L −103 … +49 pts); a TP of 25% of
max profit never fired. A ratio/butterfly earns in the last 2 weeks, which the 18-DTE exit gives away (holding longer needs data to
expiry – not downloaded). Call broken-wing after a fall ("bounce"): 3 tr +₹509. Normal 30Δ/300 IC on the same months −₹18,755. Skipping = ₹0.
HEDGED RATIO SPREAD HELD TO EXPIRY IN THE SKIPPED MONTHS (21-Oct-2026; data to expiry downloaded for 16 months; broken-wing 1×2×1 in the
direction of the move: +1 30Δ, −2 20Δ, +1 20Δ±500; output/iron_condor/skipped_months_ratio_spread_to_expiry.xlsx; n=16, net / W-L / worst / DD):
exit 18 DTE −₹10,368 / 6-10 / −₹5,371 / −₹12,780; 7 DTE −₹9,173; 3 DTE +₹2,296 / DD −₹8,868; EXPIRY +₹18,089 / 4-12 / −₹5,971 / −₹13,108;
expiry + TP 50% of max profit +₹11,313 / DD −₹7,796; expiry + TP 25% −₹4,892; expiry + TP50 + SL 50% of max loss +₹7,006. By year (expiry):
2021 +₹16.2k, 2022 −₹5.3k, 2023 +₹1.2k, 2024 −₹1.1k, 2025 +₹12.1k, 2026 −₹4.9k. LOTTERY-LIKE: the 4 winners are the months NIFTY finished within
≈200 pts of the sold strikes (57 +₹17.0k, 5 +₹13.2k, 28 +₹8.2k, 9 +₹4.2k = +₹42.7k); the other 12 lose about the debit (−₹0.5k…−₹3.1k; 33
−₹6.0k with a 115-pt debit) because the move reversed. The max-loss case (finish beyond the far hedge) never happened. Theoretical max
loss avg ₹11.5k, up to ₹19.7k (28, 200-pt inner gap). Whole strategy (45 months ±2.5% at 300-pt + these at expiry): ₹84,141 / DD −₹14,566
vs skipping ₹66,052 / −₹7,527. NOT ADOPTED yet: 16 trades, profit from 3–4 of them, exit chosen after seeing the results, 2019–20 not
tested (8 skipped months; needs data). Candidate to shadow-log in the forward test.
RATIO SPREAD TO EXPIRY – TRADE BY TRADE (21-Oct-2026, output/iron_condor/ratio_spread_trade_by_trade.xlsx): result is decided by where NIFTY finishes.
Near the sold strikes (±200 pts) 4 tr +₹42,656 (57, 5, 28, 9 – NIFTY carried on 2.8–6.5% in the direction; sold strikes were 3.5–6.6% away);
past the sold strike towards the hedge 1 tr −₹450 (46); never reached the bought strike (move stalled or reversed) 11 tr −₹24,117, each
≈ the entry debit + costs (−₹670…−₹3,135; 33 −₹5,971 because its 500-pt inner gap made the debit 115 pts). Max-loss zone (beyond the far
hedge) never reached. Trades 36 and 12 were near the sold strike mid-trade (+5.4%, +4.6%) but reversed by expiry. After a RISE (call
version) 13 tr +₹23,654; after a FALL (put version) 3 tr −₹5,565 – the market bounced (52 +8.8%), as the direction study said. Entry VIX
and the 10-day move do not separate winners from losers; winners had cheaper entries (debit avg 17 vs 34 pts).
PUT CREDIT SPREAD AFTER A RISE WITH A 20Δ SOLD PUT (23-Oct-2026, user request; 18 skipped months after a 10-day rise > 2.5%, 2021–26; TP 50% /
SL 100% of own credit, 18 DTE; all 18 ran; output/iron_condor/put_spread_20delta_vs_30delta_skipped_months.xlsx; net / W-L / max DD / worst / PF):
20Δ 200-pt −₹3,286 / 12-6 / −₹7,765 / −₹3,210 / 0.75; 20Δ 300-pt −₹2,657 / 12-6 / −₹9,548 / −₹4,607 / 0.84; vs 30Δ 200-pt −₹10,238 / 10-8 /
−₹13,253; 30Δ 300-pt −₹5,024 / 12-6 / −₹14,970. Drawdown about halves and the total loss shrinks, but it is still a loss: credit only 30 / 42
pts (sold put 3.9% below spot vs 2.2% for 30Δ) against a max loss of 170 / 258 pts (≈ ₹11.1k / ₹16.8k at lot 65) – credit ÷ max loss 0.18 /
0.16; average win ₹807 / ₹1,190 vs average loss −₹2,161 / −₹2,823. Same 6 losers at both widths (12, 16, 33, 48, 50, 62 – the reversal
months), stops overshoot to −102%…−202% of credit. By entry period 2021–23 +₹2.3k / +₹4.2k, 2024–26 −₹5.6k / −₹6.8k. 0.5-pt slippage per leg
→ −₹5.2k / −₹4.6k. Not adopted; improvement ideas (VIX/50-DMA condition, lower target, NIFTY-level stop) still to revisit.
PUT SPREAD AFTER A RISE – FILTERS TO SKIP REVERSALS AND EARLY EXITS (23-Oct-2026, user request; 18 months 2021–26; 20Δ 200 / 20Δ 300 / 30Δ 300;
output/iron_condor/put_spread_filters_and_exits.xlsx; n / net / W-L / DD). Base TP50 SL100: 20Δ200 −₹3,286 / 12-6 / −₹7,765; 20Δ300 −₹2,657 / −₹9,548; 30Δ300
−₹5,024 / −₹14,970. All 6 losers (12, 16, 33, 48, 50, 62) came after a 10-day rise in which VIX FELL 9.6–24.5% and NIFTY was barely above its
50-DMA (avg +0.6% vs +3.5% for winners); their last-5-day move was small (avg +0.7% vs +2.5%) = the rally had already stalled.
ENTRY FILTERS (TP50 SL100): VIX not down >10% in 10 days → 8 tr, 7-1: 20Δ200 +₹3,821 / −₹1,568; 20Δ300 +₹6,827 / −₹1,206; 30Δ300 +₹8,252 / −₹2,774.
5-day move > +1% → 13 tr, 11-2: +₹5,469 / −₹1,891; +₹8,383 / −₹2,573; +₹12,672 / −₹3,630 (best balance of trades and result). 5-day > +1.5% 12 tr
+₹4,626 / +₹7,159 / +₹10,795. NIFTY > 50-DMA by >2% 7 tr 6-1; >4% 6 tr 6-0; 60-day move > +2% 7 tr 6-1; 20-day move > +2% no help. VIX > −5% or
50-DMA > 4%: 6 tr all winners (knife edge, tiny). EXITS (no filter): lower target + 50% stop helps – TP40 SL50 20Δ200 +₹3,224 / −₹1,848, 20Δ300
+₹4,001 / −₹2,724; TP30 SL50 30Δ300 +₹4,244 / −₹4,347; SL 75% is worse than 50% and 100%; NIFTY-level exits (close below entry −2/−3%, below the
sold put) only trim the 30Δ DD (−₹15.0k → −₹6.5k…−₹9.7k) with no profit; gap-down 1% exit much worse. COMBINED: mv5>1 + TP40 SL50 20Δ300 13 tr
+₹6,471 / −₹1,799; 30Δ300 +₹7,783 / −₹2,493 (TP50 SL100 with mv5>1 is as good). 2019–20 CHECK (30Δ put spread, 5 rise months, all 5 targets: 300-pt
+₹13,155, 400-pt +₹16,856): no losers there, so the filters only cut winners (VIX filter keeps 3, −₹5.2k; mv5>1 keeps 3; 50-DMA>2% keeps all 5).
CAVEATS: 18 trades / 6 losers, thresholds read off the same data; VIX filter passes 0 of 4 rise months in 2025–26. Not adopted – best
candidates to shadow-log: 5-day move > +1% at entry (and/or VIX not down >10%), 20Δ or 30Δ sold put, 300-pt hedge.
PUT CREDIT vs CALL DEBIT vs HEDGED RATIO on the 13 months that pass "5-day move > +1%" (27-Oct-2026, user request; 2021–26, strikes from the
reference 30Δ call and the d20_skip 20Δ legs; output/iron_condor/filtered13_put_spread_vs_call_debit_vs_ratio.xlsx; n / net / W-L / DD / avg max risk per lot at 65):
PUT CREDIT 20Δ/300 TP50 SL100 13 / +₹8,383 / 11-2 / −₹2,573 / ₹16.7k; 30Δ/300 +₹12,672 / 11-2 / −₹3,630 / ₹15.4k. CALL DEBIT (buy 30Δ CE, sell 20Δ CE,
debit ≈ ₹5.4k at lot 65, max ₹7.5k): hold to 18 DTE +₹10,765 / 7-6 / −₹7,195; TP 100% of debit / SL 50% +₹1,815 / 5-8; TP 50% / SL 50% +₹13,301 /
9-4 / −₹5,664 (profit ÷ risk 2.47 vs 0.50–0.83 for the put spreads); hold to expiry +₹18,476 / 6-7 / −₹9,875. HEDGED RATIO (+1 30Δ, −2 20Δ, +1 20Δ+500
calls; only 8 of 13 have a far-call price): 18 DTE +₹282; to expiry +₹25,420 / 3-5 / −₹4,950 (57 +₹14.3k, 5 +₹13.2k, 28 +₹8.2k); to expiry TP 50%
+₹12,504. VERDICT: none lowers the DRAWDOWN below the put spread (−₹2.6k / −₹3.6k) – the put spread wins often and small; the call debit spread
risks a third as much per trade (≈ ₹5.4k vs ₹16.7k), so its result per rupee at risk is much better and its worst case fits a 2% limit even
at ₹3L, but it wins less often and its DD is larger in rupees. The ratio is a 3-winner lottery on 8 trades. All fitted on 13 trades;
TP/SL for the debit spread chosen after seeing results. Not adopted – shadow-log candidates.
PUT vs CALL CREDIT SPREAD IN ALL MONTHS THE FORWARD-TEST RULE SKIPS (27-Oct-2026, user request; 2021–26; skipped = |10-day move| > 2% or 400-pt
C/W < 40%: 30 months; 30Δ sold, 300-pt hedge, TP50 SL100, 18 DTE; output/iron_condor/skipped_months_put_vs_call_credit_spread.xlsx; n / net / W-L / DD):
PUT spread in every skipped month 30 / +₹7,936 / 22-8 / −₹10,659 (worst −₹6,129); CALL spread 30 / −₹18,738 / 17-13 / −₹30,722; normal 300-pt IC
−₹20,491. By reason: rise > 2.5% (18) PCS −₹5,024 / CCS −₹2,576 (calls win the reversal months 12, 16, 33, 48, 50, 62 and lose the continuations);
move 2–2.5% up (7) PCS +₹8,946 / 6-1 vs CCS −₹5,207; fall < −2.5% (3) PCS +₹2,226 (bounce) vs CCS −₹6,105; move −2…−2.5% (1, trade 41) PCS +₹974;
C/W < 40% (1, trade 45) PCS +₹814 / CCS −₹2,602. Direction-matched (PCS after rise, CCS after fall) −₹3,617; against the move −₹7,185. Put spread
in all skipped months + the 5-day filter (skip rise > 2.5% months whose last-5-day move <= +1%): 25 / +₹25,632 / 21-4 / −₹3,630; filter on every
rise > 2%: 21 / +₹19,323 / −₹3,630. Credit avg PCS 65 / CCS 80 pts; max loss ≈ ₹15.3k / ₹14.3k at lot 65 (3–5% of ₹3–5L). Added to the variant-3
forward rule (₹85,729): +PCS ≈ ₹93.7k; +PCS with 5-day filter ≈ ₹111.4k (combined drawdown not computed). CAVEATS: 5-day filter fitted on these
months; 2019–20 put spreads after a rise all won (no test of the filter); NIFTY's upward drift in 2021–26 favours puts. Not adopted.
PUT CREDIT vs CALL DEBIT SPREAD IN ALL 30 FORWARD-RULE SKIPPED MONTHS (27-Oct-2026, user request; 2021–26; PCS = sell 30Δ put / buy 300 lower,
TP50 SL100; CDS = buy 30Δ call / sell call 300 higher, debit ≈ 80 pts ≈ ₹5.2k at lot 65 (max ₹7.3k); 18 DTE; output/iron_condor/skipped_months_put_credit_vs_
call_debit.xlsx; n / net / W-L / DD / worst). ALL 30: PCS +₹7,936 / 22-8 / −₹10,659 / −₹6,129; CDS hold +₹17,799 / 13-17 / −₹15,478 / −₹5,678; CDS TP50
SL50 +₹7,504 / 16-14 / −₹5,825 / −₹3,319; CDS TP100 SL50 +₹11,472 / 12-18 / −₹8,077. By reason: rise > 2.5% (18) PCS −₹5,024 / CDS hold +₹1,603 /
TP50-SL50 +₹286 (DD −₹8.0k); rise 2–2.5% (7) PCS +₹8,946 / 6-1 vs CDS hold +₹11,844 / 3-4 (35 +₹10.5k); falls (4) CDS better (bounces: 52 +₹6.0k).
With the 5-day filter on rise > 2.5% (25 tr): PCS +₹25,632 / 21-4 / −₹3,630; CDS hold +₹30,413 / 12-13 / −₹6,667; TP100 SL50 +₹17,355 / −₹5,245.
PCS = higher win rate and the lowest drawdown in rupees, but ≈ ₹15.3k at risk per trade; CDS = about a third of the risk per trade (fits 2%
of ₹3L), wins less than half the time, profit per rupee at risk far higher (filtered: CDS ≈ 5.9× its average risk vs PCS ≈ 1.7×). Not adopted.
20Δ PUT CREDIT SPREAD vs CALL DEBIT SPREAD HELD TO 18 DTE (27-Oct-2026, user's two candidates; 20Δ puts only exist for the 18 rise > 2.5% months;
output/iron_condor/put20_credit_vs_call_debit_hold18.xlsx; n / net / win / DD / worst / PF / risk per lot at 65). 18 rise months: PCS 20Δ/200 −₹3,286 / 67% /
−₹7,765 / −₹3,210 / 0.75 / ₹11.1k; PCS 20Δ/300 −₹2,657 / −₹9,548 / ₹16.8k; CDS (buy 30Δ call, sell +300) +₹1,603 / 44% / −₹17,356 / −₹5,678 / 1.05 /
₹5.2k. 13 months with the 5-day filter: PCS 20Δ/200 +₹5,469 / 85% / −₹1,891 / −₹1,891 / 2.53; PCS 20Δ/300 +₹8,383 / 85% / −₹2,573 / 2.71; CDS +₹14,217 /
54% / −₹6,004 / −₹5,174 / 1.94. CDS profit is concentrated in 2021 (+₹14.0k of +₹14.2k; 2025–26 −₹2.7k) while PCS 20Δ is positive in 2025–26
(+₹1.9k / +₹2.9k). Avg win/loss: PCS 20Δ/200 ₹822 / −₹1,786; CDS ₹4,199 / −₹2,530. Not run yet: 20Δ PCS in the other 12 skipped months (2–2.5%
band, falls, C/W < 40%) – needs 20Δ put strikes for 9 months + hedges for 12.
20Δ PUT CREDIT SPREAD IN ALL 30 FORWARD-RULE SKIPPED MONTHS (27-Oct-2026; strikes d20_skip + d20_rest (9 new months); 200 and 300-pt hedges;
trade 41 has no 300-pt hedge price; output/iron_condor/put20_credit_spread_all_skipped_filters.xlsx; n / net / W-L / DD / worst; TP50 SL100 unless stated).
No filter: 200-pt 30 / +₹3,359 / 23-7 / −₹6,318 / −₹3,210; 300-pt 29 / +₹5,306 / −₹7,895. 5-DAY FILTER (skip rise > 2.5% months whose last 5 days
added <= +1%): 200-pt 25 / +₹12,114 / 22-3 / −₹1,891 / −₹1,891, every year positive (2021 +₹2.6k, 2022 +₹4.5k, 2023 +₹1.0k, 2024 +₹0.9k, 2025 +₹2.2k,
2026 +₹0.9k); 300-pt 24 / +₹16,346 / 21-3 / −₹2,573. By group (200-pt, filtered): rise > 2.5% 13 tr +₹5,469; rise 2–2.5% 7 tr +₹5,020; falls 4 tr +₹1,274;
C/W < 40% 1 tr +₹351. Filter on every rise > 2% (also the band): 21 tr +₹9,355 / −₹1,891 (worse – band months with a small 5-day move won).
Other filters (200-pt): VIX <= 20 −₹2,107 (no); VIX <= 22 +₹993; VIX not down >10% 18 tr +₹8,699 / −₹2,536; above 50-DMA 20 tr +₹7,571 / −₹1,838;
sold put below 20-day low 9 tr −₹5,132 (no); spread credit >= 15% of width 12 tr +₹6,835 (300-pt only 4 tr). ON TOP of the 5-day filter: + VIX not
down >10% 16 tr +₹9,625 / DD −₹968 (fewest losses, fewer trades); + above 50-DMA 17 tr +₹10,335 / −₹1,680; + VIX <= 22 22 tr +₹9,748; + credit >= 15%
11 tr +₹8,673 / 11-0. Exits: TP40 SL50 helps only without a filter (200-pt +₹7,122 / −₹2,380); with the 5-day filter it lowers profit (₹9,066).
Risk per lot (65): 200-pt ≈ ₹11.1k (3.7% of ₹3L, 2.2% of ₹5L), 300-pt ≈ ₹16.9k. Candidate for the shadow log: 20Δ/200 put spread in every skipped
month, skipping rise > 2.5% months with 5-day move <= +1%. Not adopted (fitted on 30 months; 2019–20 not tested at 20Δ).
PUT CREDIT SPREAD IN THE 2019–20 FORWARD-RULE SKIPPED MONTHS – 30Δ PREVIEW (27-Oct-2026; cached data; 20Δ needs strike selection + candles).
2019–20: the forward rule skips 20 of 24 months – 13 of them only because the 400-pt C/W was < 40% (thin credit; in 2021–26 only 1 such month).
30Δ sold put, TP50 SL100, 18 DTE, lot 75 (output/iron_condor/put30_spread_2019_2020_skipped_months.xlsx; n / net / W-L / DD / worst): 300-pt 18 / +₹1,639 / 13-5 /
−₹15,388 / −₹8,306; 400-pt 16 / +₹4,184 / −₹12,630 / −₹10,580. Rise > 2.5% months 5 / +₹13,155 / 5-0 (300-pt); all OTHER skipped months 13 / −₹11,516 /
8-5 / DD −₹23,185 – stops 1907, 1908, 2002, 2003 (COVID), 2009. The 5-day filter only removes two winners (1911, 2006) → 16 / −₹3,548 / DD −₹20,575.
WARNING for the "put spread in every skipped month" idea: the thin-credit (C/W < 40%) and non-rise months were the losers in 2019–20.
COMBINED: FORWARD-RULE IC + 20Δ PUT SPREAD IN ITS SKIPPED MONTHS (27-Oct-2026, 2021–26, 1 lot, net, one position per month – they never overlap;
IC = variant 3 (400-pt TP 60% if C/W >= 45%, 300-pt if 40–45%, |move| <= 2%); PCS = 20Δ put spread TP50 SL100 18 DTE in the other months, skipping
rise > 2.5% months with 5-day move <= +1% (9, 16, 48, 50, 62); output/iron_condor/combined_ic_plus_put20_spread.xlsx; n / net / W-L / max DD / worst / PF):
IC only 36 / ₹85,729 / 28-8 / −₹5,523 / −₹5,523 / 5.67. + PCS 200-pt 61 / ₹97,843 / 50-11 / −₹5,523 / −₹5,523 / 5.27. + PCS 300-pt (41 no price) 60 /
₹102,075 / 49-11 / −₹5,523 / 5.18. The put spreads add ₹12.1k / ₹16.3k without deepening the drawdown (still trade 67); every year positive (2022:
IC +₹0.7k, PCS +₹4.5k / +₹6.5k). CAVEAT: 5-day filter fitted on these months; 2019–20 not tested at 20Δ (30Δ preview lost in thin-credit months).
20Δ PUT CREDIT SPREAD IN THE 2019–20 FORWARD-RULE SKIPPED MONTHS (27-Oct-2026; strike set d20_2019_2020, deltas 0.18–0.22; lot 75; TP50 SL100,
18 DTE; output/iron_condor/put20_credit_spread_2019_2020_skipped_months.xlsx; n / net / W-L / DD / worst). 20 skipped months; not run: 2003 (Mar-2020 crash, no
price), 1905 and 2004 at 200-pt (no hedge price; fallback not simulated). 5-DAY FILTER (removes 1911, 2006 – both winners): 200-pt 15 / +₹2,795 /
12-3 / −₹5,280 / −₹4,487; 300-pt 17 / +₹9,285 / 14-3 / −₹7,028 / −₹6,349. No filter: 200-pt 17 / +₹5,064; 300-pt 19 / +₹12,529. Losers: 1907
(Jul-19, −3.1% fall, −₹3,052 / −₹4,169), 1909 (Sep-19, −3.4% in 3 days, −₹2,334 / −₹3,210), 2009 (Sep-20, −5.8%, −₹4,487 / −₹6,349; stops at −112…−212%
of credit). By group (200-pt, filtered): rise > 2.5% 4 / +₹4,789 / 4-0; C/W < 40% 9 / +₹29 / 7-2; move 2–2.5% 2 / −₹2,023. Feb-2020 (2002) took its
target on 12-Feb, before the COVID fall (30Δ: −₹5,694 stop). 30Δ preview on the same months: 300-pt 18 / +₹1,639 / DD −₹15,388 → 20Δ is much safer.
Combined with the 4 forward-rule condors (+₹7,040): 200-pt 19 tr +₹9,835 / DD −₹5,280 (2019 +₹2.3k, 2020 +₹7.5k); 300-pt 21 tr +₹16,325 / DD −₹7,028.
Risk per lot at 75: ≈ ₹13.0k (200) / ₹19.6k (300). On top of 5-day: above 50-DMA 11 tr +₹6,586 (200); VIX not down >10% 7 tr +₹863 – no help.
VERDICT: the 20Δ/200 put spread with the 5-day filter stays profitable out of sample (small, +₹2.8k), with a drawdown inside the 2021–26 condor's
−₹5.5k; thin-credit calm months are about break-even. Caveat: the crash month 2003 could not be priced (30Δ lost −₹5,315 there).
WHOLE RULEBOOK 2019–26 – FALLBACK, SLIPPAGE, THIN-CREDIT PUT SPREADS (28-Oct-2026, points 2–4 of the improvement list; condor = variant 3, put spread
20Δ TP50 SL100 with the 5-day filter; new module shared/spread_sim.py = the put-spread simulator; output/iron_condor/rulebook_2019_2026_fallback_slippage_thin_credit.xlsx).
(2) FALLBACK STRIKES for put spreads (move the spread −50/+50/−100/+100, then widen the hedge +50/+100): reproduces every earlier result within ₹0.5 and
adds 1905 (200-pt → 300-pt hedge, +₹3,171), 2004 (spread 100 pts out, 7700/7500, +₹3,737), 41 at 300-pt (100 closer, +₹551). 2003 (Mar-2020 crash) still
has no price except the sold put – untestable. Rulebook, 200-pt put spread (n / net / DD / worst / PF): 2021–26 61 / ₹97,843 / −₹5,523 / −₹5,523 / 5.27;
2019–20 21 (4 IC + 17 PCS) / ₹16,742 / −₹5,281 / −₹4,487 / 2.41; 2019–26 82 / ₹114,585 / −₹5,523 / 4.30, no losing year. 300-pt: 2021–26 ₹102,625;
2019–20 ₹16,324 / −₹7,028; 2019–26 ₹118,949 / −₹7,028.
(3) SLIPPAGE per leg per fill (condor 8 fills, put spread 4): 0.5 pt → 2021–26 ₹87,353 / DD −₹5,783 (300-pt ₹92,135); 2019–26 ₹100,345; 1 pt → ₹76,863 /
−₹6,043; 2019–26 ₹86,105. No losing year at 1 pt. Break-even slippage: condor ≈ 5.0 pts/leg, put spread 2.2 (200-pt) / 2.6 (300-pt) – the put spread
loses ≈ 20% of its profit per 0.5 pt. Live NSE quote (27-Oct, Dec expiry): the 20Δ/200 spread's half bid-ask ≈ 1.3 pts/leg, so crossing the spread on
entry and exit would take most of its edge → use limit orders near mid for the put spread.
(4) NO PUT SPREAD IN THIN-CREDIT-ONLY MONTHS (|move| <= 2%, 400-pt C/W < 40%): 10 months (9 in 2019–20, +₹29; trade 45 +₹351). 200-pt: 2019–26 72 tr
₹114,204 / −₹5,523 / PF 5.09 vs base 82 tr ₹114,585 / PF 4.30; 2019–20 DD −₹5,281 → −₹3,052; with 0.5-pt slip it is +₹1.0k better (₹101,364 vs ₹100,345).
Same profit, 10 fewer trades, smaller 2019–20 drawdown. CAVEAT: 9 of the 10 months are 2019–20, where C/W < 40% came mostly from the fixed 400-pt width
being wide at NIFTY 10–12k (the %-width question), not from cheap premium. Dropping a PCS when credit was low for a big-move month (e.g. 8, 28, 1910) is NOT
the same rule and was not adopted. Not adopted – user's call.
USER DECISION 28-Oct-2026: NO credit (C/W < 40%) filter on the put spread – 9 of the 10 affected months are 2019–20, where the low ratio came from the fixed
400-pt width at NIFTY 10–12k. The put spread trades in every condor-skipped month except the 5-day-filter skips. Do not propose it again.
PUT SPREAD TARGET × EXIT DTE WITH THE 5-DAY FILTER (28-Oct-2026, point 5; 20Δ, SL 100%, fallback strikes; 2021–26 25 tr + 2019–20 17 tr = 42;
output/iron_condor/put_spread_target_exitdte_5day_2019_2026.xlsx; net 2021–26 / DD 2021–26 | net 2019–20 / DD 2019–20 | 2019–26 net). 200-pt, 18 DTE: TP 30% ₹8,234 /
−₹1,891 | ₹7,077 / −₹4,487 | ₹15,311; TP 40% ₹11,234 / −₹1,891 | ₹10,501 / −₹4,487 | ₹21,735 (hold 7.8 days); TP 50% ₹12,114 / −₹1,891 | ₹9,702 / −₹5,281 |
₹21,816 (10.7 days); TP 60% ₹10,245 / −₹4,384 | ₹21,305; TP 70% ₹20,771; no target ₹13,895 / −₹4,384 | ₹10,797 | ₹24,692 (time exit only, 22.6 days).
21 DTE ≈ ₹1k less at every target; 25 DTE much worse (₹8–14k). 300-pt, 18 DTE: TP 40% ₹22,973; TP 50% ₹26,181 (best); TP 60% ₹15,840 / DD −₹6,119 (2021–26);
no target ₹25,440 / −₹6,119. VERDICT: keep TP 50% and 18 DTE. TP 40% ≈ the same at 200-pt (−₹81 over 8 years, smaller 2019–20 DD, 3 days shorter) –
equivalent alternative; above 50% the 2021–26 DD more than doubles (trades held into the late losses). Do not re-test.
PUT SPREAD SOLD DELTA 15 / 20 / 25 (28-Oct-2026, point 6; condor-skipped months, 5-day filter, TP50 SL100, 18 DTE, fallback strikes; output/iron_condor/
put_spread_15_20_25_delta_2019_2026.xlsx; net 2021–26 / DD | net 2019–20 / DD | 2019–26). 15Δ/200 −₹316 / −₹3,090 | +₹6,595 / −₹3,665 | ₹6,279 (credit 21 pts,
6 stops in 23); 15Δ/300 ₹10,374 / −₹2,152 | ₹1,951 / −₹6,400 | ₹12,325. 20Δ/200 ₹12,114 / −₹1,891 | ₹9,702 / −₹5,281 | ₹21,816; 20Δ/300 ₹16,896 / −₹2,573 |
₹9,284 / −₹7,028 | ₹26,181. 25Δ/200 ₹14,892 / −₹2,358 | ₹5,513 / −₹9,756 | ₹20,405; 25Δ/300 ₹29,338 / −₹2,999 (PF 7.6) | −₹1,764 / −₹18,552 | ₹27,575.
VERDICT: 20Δ is the only delta that is solid in BOTH periods; 15Δ collects too little (stops at the same rate), 25Δ/300 is the best 2021–26 result but loses
out of sample with a −₹18.6k drawdown. Keep 20Δ/200. Do not re-test.
WALK-FORWARD OF THE RULEBOOK THRESHOLDS (28-Oct-2026, point 1; 900 rules = 10-day limit 1.5–2.5% × rich line 43–47% × floor 36–42% × put-spread rise
2/2.5/3% × 5-day limit 0.5/1/1.5%; every month's condor 400 (TP60; 2019–20 TP50) / condor 300 / 20Δ-200 put spread priced; output/iron_condor/
walk_forward_rulebook_thresholds.xlsx). ALL 900 rules are profitable in every period (2021–23, 2024–26, 2019–20); grid medians 2021–26 ₹88.1k / DD −₹5.5k,
2019–20 ₹18.8k. Fit on 2021–23 → best rule (1.75%, 43%, 42%) makes ₹60.6k / −₹7.0k in 2024–26 vs the adopted rule ₹68.2k / −₹5.5k (adopted beats 81% of the
grid there); fit on 2024–26 → ₹28.5k / −₹4.9k in 2021–23 vs adopted ₹29.7k / −₹3.7k (beats 98%); fit on 2021–26 → ₹28.1k in 2019–20 vs adopted ₹16.7k (beats 32%,
because a lower floor turns the 2019–20 thin-credit months into 300-pt condors – the %-width effect). Re-optimising does NOT beat the adopted thresholds out of
sample: the result comes from the structure, not the exact numbers. One-at-a-time (2021–26 / 2019–20): move limit 1.5% ₹87.6k, 1.75–2% ₹98k, 2.25–2.5% DD
−₹9.1k (trade 35 enters) – the only cliff; rich 43% ₹101.8k but DD −₹7.0k; floor 36–40% same in 2021–26, 42% ₹84.1k; rise 2/2.5/3% and 5-day 0.5/1/1.5%
within ±₹3k. Put spread in the 40 condor months instead of the condor: +₹4.0k (2021–26, 36 tr, DD −₹9.2k) vs condors ₹85.7k → condor is right in calm months.
VERDICT: thresholds robust; keep them. Do not re-test.
HEDGE WIDTHS AS A % OF NIFTY (28-Oct-2026, point 7, user idea; whole rulebook re-simulated with shared/spread_sim.py incl. per-side fallback; widths =
% × NIFTY at entry rounded to 100 (min 100); A = calibrated to the 2021–26 average NIFTY 20,530 (wide 1.95% / normal 1.46% / put spread 0.97%), B = to
today's 22,500 (1.78 / 1.33 / 0.89%); output/iron_condor/percent_width_hedges_2019_2026.xlsx; n / net / DD / worst / PF). Same simulator, fixed 400/300/200: 2021–26 61 /
₹97,350 / −₹5,503 / 5.26 (engine ₹97,843 – simulator validated); 2019–20 21 / ₹16,700 / −₹5,281; 2019–26 ₹114,050. % A: 2021–26 ₹84,192 / −₹6,959 / 4.07;
2019–20 19 / +₹406 / −₹11,452 (a losing year); 2019–26 ₹84,598 / −₹11,452. % B: 2021–26 ₹83,242 / −₹5,503; 2019–20 −₹830 / −₹11,452; 2019–26 ₹82,412.
WHAT HAPPENS: the C/W ratio does become level-independent (median 45–48% in both periods vs 45% / 37% with fixed widths), so in 2019–20 the credit test
now passes and 7–8 thin-credit months switch from put spread to a 200-pt condor – those condors made less (2002 Feb-2020 −₹6,902 vs put spread +₹1,489;
1910 −₹2,553). In 2021–23 the widths shrink to 200–300 pts, and narrower hedges earn less (same as the 200/300/400 ladder). VERDICT: % widths cost ₹13–14k
in 2021–26 and ≈ ₹16k in 2019–20 and double the drawdown – NOT adopted; keep fixed 400/300/200. The level question stays real: re-check widths at the
6–12-month review or if NIFTY moves more than ≈ 20% from 22,500 (credit/width drifts with the level). Do not re-test.
APR-2026 EXPIRY PUT SPREAD (28-Oct-2026; entry Mon 16-Mar-2026, expiry 28-Apr, time exit 10-Apr; trade set apr26, strike set d20_apr26). Filter: 10-day
move −9.20%, 5-day −5.31% → no condor; a fall, so the 5-day check does not apply → the rule TRADES the 20Δ/200 put spread. NOT TESTABLE on Breeze data:
on 16-Mar only round strikes traded (22000, 22300, 22400 PE); the picked put is 22000 at 0.24Δ (the ~20Δ strikes 21600–21950 had no trades); the
200/300-pt hedges 21800/21700 had NO trades until 23-Mar, and 23-Mar shows an impossible 22000/21800 spread value of 354 pts on a 200-pt width (bad
print). Rough indication only (entry on 24-Mar instead, 22000/21800 ≈ 45 pts credit): worst mark 30-Mar ≈ −51% of credit (NIFTY low close 22,331 stayed
above 22,000), target reached ≈ 8-Apr as NIFTY rallied to 24,051 → probably a ≈ +₹2k winner, but it rests on thin, partly bad prints. Kept OUT of all
totals (rulebook stays 61 tr ₹97,843 for 2021–26). Live lesson: after a crash far puts trade only on round 100/500 strikes – use the chain's bid/ask.
SECOND ENTRY TWO WEEKS LATER, EXIT 18 DTE (28-Oct-2026, point 8 part 1; trade set w4 = Monday 4 weeks before the expiry week, 28–31 DTE, 90 trades,
id = expiry YYMM; strike sets d30_w4 / d20_w4; full rulebook applied at the second entry with its own 10-day / 5-day readings and 400-pt credit test;
1 lot each; shared/spread_sim.py; output/iron_condor/second_entry_2weeks_18dte.xlsx; n / net / DD / worst / PF; DD in exit-date order). Second entry alone: 2021–26 59 /
+₹3,680 / −₹22,197 / −₹4,189 / 1.10 (2 losing years); 2019–20 22 / +₹919 / −₹14,652. At 29 DTE the 400-pt credit is thinner (C/W median 41.8% vs 44.3%), so
60 of 81 become put spreads (2021–26: 39 tr −₹2,056) and only 21 condors (2021–26: 20 tr +₹5,735 / DD −₹6,707; all time exits – 11 days is too short for a
target). Combined A + B, 2021–26: all 120 tr ₹101,030 / DD −₹10,287 vs A alone 61 tr ₹97,350 / −₹5,503; B condor only 81 tr ₹103,085 / −₹10,287; 2019–20 A+B
₹17,618 / −₹15,203 vs A ₹16,700 / −₹5,281. 0.5-pt slippage on B's extra fills (≈ ₹5k on its 20 condors) removes the gain. VERDICT: about +₹4–6k over six years
for twice the drawdown, twice the margin in overlapping weeks and 20–60 more trades – NOT adopted. Part 2 (exit 7 DTE) below.
SECOND ENTRY TWO WEEKS LATER, EXIT 7 DTE (28-Oct-2026, point 8 part 2; same w4 entries and rulebook, time exit at 7 DTE instead of 18; normal entry A
unchanged at 18 DTE; output/iron_condor/second_entry_2weeks_7dte.xlsx; n / net / DD / worst / PF). Second entry alone: 2021–26 59 / +₹44,127 / −₹20,213 / −₹11,247 / 1.87
(18 DTE: +₹3,680); 2019–20 22 / +₹11,010 / −₹13,295. By structure 2021–26: 400-pt condors 7 tr +₹35,890 (4 targets, held ≈ 21 days); 300-pt condors 13 tr
+₹2,543 incl. two stops near the full max loss (2510 −₹11,247, 2603 −₹11,198) and 2609 −₹6,840; put spreads 39 tr +₹5,694 (DD −₹12.4k alone). Combined A + B:
2021–26 120 tr ₹141,477 / DD −₹14,748 / worst −₹11,247 / PF 2.92 vs A alone ₹97,350 / −₹5,503 / 5.26; 2019–20 ₹27,710 / −₹13,846 vs ₹16,700 / −₹5,281; slippage
0.5 pt ₹122.4k / −₹15.3k, 1 pt ₹103.4k / −₹15.9k (A: ₹86.9k / ₹76.4k). Hindsight subset 'B only when it is a 400-pt condor': 2021–26 68 tr ₹133,240 / −₹5,503
(7 trades, 6 winners; 2019–20 had none, so untested out of sample). WHY: the profit comes from holding through 18 → 7 DTE (the last-two-weeks gamma zone
the 18-DTE rule avoids) – more targets, but the losers run to max loss (worst trade doubles, DD ≈ 2.7×). The normal entry was never tested below 17 DTE
(no data), so part of the gain may simply be 'exit later', not 'second entry'. VERDICT: big extra profit (+₹44k) for a ≈ ₹15k drawdown, ₹11k single
losses and two positions for two weeks – NOT adopted (fails the 2–3%-max-loss rule of thumb at ₹3–5L). Candidate to shadow-log: the 400-pt condor at the
second entry held to 7 DTE.
TRADE 45 DATA CORRECTION (29-Oct-2026, user check; entry 16-Sep-2024, Oct-2024 expiry): the 26450 CE (400-pt call hedge) shows 114.65 at 11:16 – a stale
quote with zero volume on 16 and 17 Sep, priced above the nearer 26400 CE (102.00). With it the 400-pt credit is 158.55 = 39.6% → below the floor → put
spread (+₹351). Realistic 26450 CE = 92.75 (midway 26400 CE 102.00 / 26500 CE 83.50, both heavily traded) → credit 180.45 = 45.1% → 400-pt IC, TP 60%: worst
−48% on 27-Sep, time exit 11-Oct +46.45 pts, net ₹942 (300-pt IC would be ₹854; 0.45 pt above the 45% line). output/iron_condor/combined_ic_plus_put20_spread.xlsx
updated (Changes sheet): COMBINED IC + PCS 200 2021–26 61 tr ₹97,843 → ₹98,434 (37 IC + 24 PCS), IC + PCS 300 ₹102,075 → ₹102,510, DD unchanged −₹5,523.
Other quoted rulebook totals (₹97,843, 2019–26 ₹114,585 etc.) are BEFORE this fix (+₹591). The engine's bad-print rule only catches a hedge priced >= its
own sold leg; a hedge priced above a nearer strike or with zero volume is not caught (proposed check, not built).
TRADE 38 300-PT PCS CORRECTION (29-Oct-2026; Mar-2024 expiry, alternative column only): 20650 PE showed 114.50 at 11:16 (stale, zero volume/OI, above
20750 PE 104.00) → credit 29.60 < the 200-pt spread's 40.10. Realistic 91.15 (midway 20700 / 20600 PE) → credit 52.95, target 19-Feb, net ₹1,216 (was ₹787).
COMBINED IC + PCS 300 2021–26 → ₹102,939; official IC + PCS 200 unchanged ₹98,434.
LOT SIZE FIX (29-Oct-2026, user check, NSE circular NSE/FAOP/47854 of 31-Mar-2021): NIFTY's lot was 75 for every contract expiring up to the
Jun-2021 expiry; 50 only from the Jul-2021 expiry. config.LOT_SIZES had 50 from the Feb-2021 expiry (StockMock's quantity) → trades 1–5 (Feb–Jun 2021
expiries) were a third too small. Fixed in the lot table, now shared/config.py (75 up to 2021-06-24). All five were winners, so 2021–26 profits rise, drawdowns unchanged:
main report 300-pt ±2.5% 45 tr ₹66,052 → ₹69,855 / DD −₹7,527 / PF 3.32; 400-pt ±2.5% ₹83,114 → ₹87,879 / −₹9,814; no filter 300-pt ₹47,298 → ₹50,851 /
−₹11,860; 400-pt ₹61,439 → ₹66,440 / −₹14,946. Forward rule (output/iron_condor/combined_ic_plus_put20_spread.xlsx, also incl. the trade 38/45 price fixes): IC only
37 tr ₹90,667; COMBINED IC + PCS 200 61 tr ₹103,880 / DD −₹5,523 / PF 5.54; IC + PCS 300 ₹108,959. Put spreads (output/iron_condor/pcs_trade_details.xlsx): 2021–26
200-pt 24 tr ₹13,212, 300-pt ₹18,842 (incl. trade 41 on fallback strikes). Trade by trade at 75: 1 PCS ₹1,109 → ₹1,711; 2 PCS ₹664 → ₹1,043; 3 IC 400
₹5,146 → ₹7,814; 4 IC 400 ₹2,469 → ₹3,798; 5 PCS ₹843 → ₹1,312. ALL 2021–26 totals quoted in the entries above this one used lot 50 for those five
months – add roughly ₹3–5.5k (depending on which of 1–5 a rule trades) when comparing. 2019–20 unchanged. Old reports kept in output/iron_condor/pre_lotfix/.
ENTRY-DAY CHECK FIX IN shared/spread_sim.py (29-Oct-2026, user check): the put-spread simulator started its daily 15:16 checks the day AFTER entry; the
engine (strategies/iron_condor/engine.py) checks the entry day too. Fixed (entry <= day <= time exit). Re-run of output/iron_condor/pcs_trade_details.xlsx: no 2021–26 trade changes; in
2019–20 only 2004 (Apr-2020, COVID) changes – and its put prices are unusable (7800 PE 9 trades / 7700 PE 3 trades on 13-Apr-2020, 7700 priced above 7800,
7800 196 → 280 intraday with NIFTY flat; only 8000/7500 traded normally). 2004 is now NOT TESTABLE and out of the totals (its earlier +₹3,737 at 200-pt
rested on the same prints). Put spreads 2019–20: 200-pt 16 tr ₹5,965 / DD −₹5,281 (was 17 tr ₹9,702); 300-pt 16 tr ₹7,278 / −₹7,028. So the 2019–20 /
2019–26 rulebook totals quoted above (e.g. 2019–20 ₹16,742, 2019–26 ₹114,585) include ≈ +₹3.7k from 2004 that should be removed. Studies run with the
old simulator (points 7 and 8) did not check entry days – re-run them before relying on small differences.
VARIANTS 3–6 RE-RUN WITH THE 29-OCT CORRECTIONS (29-Oct-2026, user request; output/iron_condor/variants_400_500_600_corrected.xlsx; 2021–26, ±2%, 400-pt credit test; n /
net / max DD / worst / W-L / PF / 0.5-pt slip). Lot 75 for Feb–Jun 2021 (trades 3, 4 are rich months) and trade 45 now rich – its far call hedge was stale at
every width (400-pt 26450 CE 114.65 → 92.75; 500-pt 26550 CE 157.40 from one 09:29 trade, above 26500 → 73.80 = midway 26500/26600, stale 16–19 Sep; 600-pt
26650 CE 44.05 zero volume, below 26700 → 58.33, stale 16–17 Sep); credits 180.45 / 214.1 / 245.5, nets ₹942 / ₹1,229 / ₹1,541 (the engine's raw 500-pt run
books an impossible −₹4,363 stop). 18 rich + 19 at 300-pt = 37 condors. (3) 400 when rich 37 / ₹90,667 / −₹5,523 / −₹5,523 / 29-8 / 5.94 / ₹82,307; (4) 500 on all
37 / ₹116,055 / −₹9,515 / −₹9,515 / 30-7 / 4.88 / ₹107,695; (5) 500 when rich 37 / ₹106,462 / −₹5,523 / 6.81 / ₹98,102; (6) 600 when rich 37 / ₹122,477 / −₹5,523 /
7.63 / ₹114,117 (before: ₹85,729 / ₹110,219 / ₹100,287 / ₹114,939). Rich months 400 vs 600: ₹64,000 vs ₹95,809, W/L 15/3 vs 16/2, avg win ₹4,442 vs ₹6,160, avg
loss −₹879 vs −₹1,372, worst −₹1,558 vs −₹2,045, credit 190.9 vs 253.6, max loss 209.1 vs 346.4 pts (≈ ₹13.6k vs ₹22.5k at lot 65), credit ÷ max loss 0.91 vs
0.73, rich profit ÷ avg max loss 5.5× vs 5.0×. Same picture as before; summary page updated. Version B estimate (600 + 300-pt PCS) ≈ ₹1.41L.
Future (user idea, not built): 45-DTE short strangle, TP 50% / SL 100% – separate entry script per strategy (e.g.
backtest_strangle.py) reusing strategies/iron_condor/engine.py with a 2-leg leg builder; note unlimited risk and much higher margin than the IC.

Action items:
1. Done: 18-DTE StockMock run reconciled; 10-day filter adopted and built in.
2. Decide on the election-results rule (checklist only, or optional engine setting).
3. Fallback-strike rule built in (1-Oct-2026, strategies/iron_condor/fallback.py, FALLBACK_SHIFTS −50/+50/−100/+100 then hedge
   350/400; strike_note column). Matches the user's StockMock picks for trades 1, 29, 30, 57; 31 and 33
   differ (StockMock availability / user moved toward 30Δ); 24 has no Breeze data. Downloaded 1-Oct-2026.
   Main report now 45 trades (29, 30, 31 on fallback strikes), net ₹66,052, max DD −₹7,527, win 73%, PF 3.20;
   no-filter 66 trades ₹47,298 / −₹11,860.
4. Paper trade 3–6 months; record real fills and bid-ask of the 300-pt hedges at 11:16; check margin.
5. Done 1-Oct-2026: public repo https://github.com/amitkumarpatel/nifty-iron-condor-backtest (branch main).
   Commit identity (repo-local): amit <1357109+amitkumarpatel@users.noreply.github.com>. User chose to publish
   everything incl. StockMock .xlsx files and this file. Pushing needs the user's PAT (no gh CLI) – run
   `git push` in the user's Terminal; never ask for or handle the token.
6. Review the summary web page (link above).
7. Returns (~₹11.6k/yr with filter) are far below the 1–1.5%/month target – sizing is the user's call.
8. FORWARD-TEST PLAN – SUPERSEDED 10-Oct-2026 by the "Forward-test rule set" section near the top (the list below is now
   the shadow-log rule). Original plan (user's conclusion, 3-Oct-2026), 1 lot, 3–6 months:
   - Skip the month if |NIFTY 10-day move| > 2.5% (close before entry vs close 10 trading days earlier).
   - Monday ~11:15–11:16 entry, ~43 DTE (Tuesday expiries), next-month expiry.
   - Sell ~30Δ CE + PE, buy hedges 300 pts further out (fallback rule if a strike has no price).
   - Exit all legs at the 15:16 check: SL −100% of credit, TP +50%, else time exit at expiry − 18 days.
   - CE-side risk: on any day NIFTY opens >= 1% higher, check and note the condor P&L at 15:16 (gap-up
     exit stays OFF in the engine; shadow-log only). Record bid/ask/fills/margin per leg.
   - Later: same rules with 400-pt hedges (backtest ₹83,114 / DD −₹9,814; with gap-up exit ₹88,148 / −₹6,976).
9. NEW (2-Oct-2026): partial automation in Zerodha + trade journal. Planned scope, in order:
   a. Signal helper (read-only): evening check of the 10-day move, entry-day strike picks (~30Δ sold,
      300-pt hedges, fallback rule), stop/target levels, 18-DTE exit date, daily 15:16 P&L check and
      gap-up flag – alerts only.
   b. Journal: one row per trade/leg (planned vs actual price, bid/ask, slippage, margin, exit reason,
      gap-up shadow result), comparable with export_prices.py output.
   c. Order assistance (later, only if the user asks): prepare the 4-leg order for the user to confirm
      in Kite; never place, modify or cancel orders without explicit per-order confirmation. Hedges
      (buy legs) first, sold legs second; limit orders. Check Kite Connect API terms/costs first.
   Keep it separate from the backtest code (e.g. a live/ package) and keep secrets in .env.
   Started 4-Oct-2026: skill `.claude/skills/nifty-ic-forward-test/` (SKILL.md + scripts/ic_tools.py: rules, filter, plan,
   check, export-ref; journal/ CSVs). `filter` reads NIFTY closes from NSE's daily index files
   (archives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv; no login), falls back to data/shared/nifty_daily.csv with a
   warning; `--closes-file` for Kite-connector data. Kite MCP: read-only tools only.
   Added 4-Oct-2026: `holidays [--write]` (NSE F&O holiday list -> `NSE_HOLIDAYS` block in shared/config.py, forward-test calendar
   only; refresh each January) and `strikes --expiry` (NSE option chain -> ~30Δ sold strikes, 300-pt hedges with the fallback
   rule, bid/ask, credit, target/stop). NSE chain lags a few minutes; user confirms strikes and prices. 2026-11-08 (Sunday
   Muhurat) added to MUHURAT_DAYS. Nov-2026 monthly expiry is Mon 23-Nov (24-Nov holiday) -> entry Mon 12-Oct-2026.

CALENDAR + WING ("CW", strategies/calendar_wing/, rules from the user 5-Dec-2026; PRELIMINARY – 50-pt strikes; round-100 run pending a download). Per side: SELL 2 front-month ~30Δ, BUY 1 front-month
WING pts further out (100 first, 200 next), BUY 1 back-month (next monthly expiry, ≈ 71–80 DTE) at the SAME strike as the sold leg; entry = condor Monday 11:16 (43 DTE), 15:16 check incl. entry day,
time exit 18 DTE; sold / back strikes reused from the double-calendar set dc30_w6_fbv (+ 2019–20), 1 lot-set, 78 of 81 cycles priced (2004–2006 not). NET DEBIT, not credit: avg 162 pts (₹10.5k at lot 65;
Black-Scholes check 150–310 pts), model max profit at the 18-DTE exit avg 72 pts (₹4.7k, 0.43 × debit), model worst case avg −349 pts (≈ ₹20k per set) – max loss is NOT capped at the debit. TP/SL base:
CW_MODE = maxprofit (Black-Scholes peak at the exit date, each leg at its own entry IV) | debit | rupees | capital (needs CW_MARGIN_K from a real margin sample). Commands: download.py --dry-run
(--wing 200), backtest.py (--wing, --mode, --tp, --sl); output/calendar_wing/CW_backtest_w100.xlsx. n / net / max DD (exit order) / worst, ALL 2019–26 (2019–20 | 2021–26 split in the xlsx):
USER RULE maxprofit TP 50% SL 100% 78 / −₹27,230 / −₹56,249 / −₹8,867 / PF 0.78 / 5 losing years (43 targets +₹88.1k, 20 stops −₹113.5k, 15 time exits −₹1.8k; stops overshoot to 1.4 × the stop
because one check a day); no stop ₹12,619 / −₹21,774; hold to 18 DTE with no TP/SL ₹49,534 / −₹21,774 / PF 1.41 (2019–20 +₹8.1k, 2021–26 +₹41.4k); debit TP50 SL100 ₹33,420 / −₹32,011.
POST-HOC (chosen after seeing the data, treat as hints): maxprofit TP 100% no stop ₹70,386 / −₹21,774 / PF 1.67 (both periods +); rupees TP ₹5,000 / SL ₹10,000 ₹85,724 / −₹19,891 / 0 losing years
(≈ 5% / 10% of ₹1L capital); rupees TP ₹7,500 / SL ₹15,000 ₹54,682 / −₹25,831. FILTER: user rule + VIX >= 15 (rule C's line) 38 / ₹23,895 / −₹11,801 / PF 1.68, 2019–20 +₹12.0k / 2021–26 +₹11.9k;
±2% 10-day filter worse (−₹29,132). SLIPPAGE kills it: 8 fills per side × 2 → 0.5 pt/leg ≈ −₹36k over 78 trades (user rule −₹63.6k; hold-only would lose ≈ the same). Worst trades 2602 (Feb-2026 fall)
−₹8.9k, 2003 −₹8.7k, 2503 −₹8.5k, 2603 −₹7.8k (stops); day-0 stops (2507, 2309) come from the back-month entry print (2507 24450 PE back 426 at 11:16 vs 347 at 15:16 with NIFTY flat) – the
back-month 11:16 prints are noisy, a real fill would be at bid/ask. VERSUS the rulebook ₹1,90,685 / −₹5,523 and the plain double calendar 43→18 (all 81 months TP 50% no stop ₹76,537): the wing version
makes less than the plain DC (hold-only ₹49.5k) with a similar drawdown – the credit-spread leg cuts the debit ≈ 22% but adds a short-gamma leg. Not adopted. Round-100 sold strikes (user 5-Dec: 50-pt
strikes illiquid, far month especially): code built (CW_STEP=100, default), needs ≈ 230 entry-day + ≈ 350–1,000 candle Breeze calls (download.py --dry-run) – NOT run; 200-pt wing needs ≈ 120 calls on 50-pt strikes.
CW ON ROUND-100 STRIKES (5-Dec-2026, data downloaded; 77 of 81 cycles – 2306, 2004–2006 have no usable round strike; output/calendar_wing/CW_backtest_w100.xlsx / _w200.xlsx; n / net / max DD, 2019–26).
USER RULE (maxprofit TP 50% SL 100%): wing 100 ₹1,320 / −₹29,370 / PF 1.01; wing 200 ₹22,636 / −₹26,355 / PF 1.19. Hold 18 DTE no TP/SL: 100 ₹75,760 / −₹19,495; 200 ₹93,107 / −₹22,428.
Post-hoc: maxprofit TP 100% no stop 100 ₹80,901 / 200 ₹105,620 (DD −₹19.5k / −₹22.4k); rupees TP ₹5k / SL ₹10k 100 ₹88,025 / −₹15,771, 200 ₹1,01,243 / −₹17,612; user rule + VIX >= 15 (38 tr) 100 ₹45,037 / −₹10,106 / PF 2.63,
200 ₹48,461 / −₹13,381 (both periods positive). Slippage 0.5 pt/leg: user rule 100 −₹34,640, 200 −₹13,324. Round strikes lifted every result vs 50-pt strikes. Still far from the rulebook (₹1.9L / −₹5.5k). Not adopted.
CW ENTRY FILTERS, WING 200, 43 DTE, ROUND-100 STRIKES (5-Dec-2026, user request: a filter to skip the losers as in the condor; strategies/calendar_wing/analysis/filter_study.py (all single-feature lines, walk-forward,
permutation) and filter_prespecified.py (lines fixed in advance, luck test, plain DC in the same months); output/calendar_wing/CW_filter_study_w200.xlsx / CW_filter_prespecified_w200.xlsx; rule A = user rule maxprofit TP50 SL100
(77 tr ₹22,636 / −₹26,355), B = hold to 18 DTE (₹93,107 / −₹22,428), C = maxprofit TP100 no stop (₹105,620 / −₹22,428); n / net / max DD / worst, ALL | 2019–20 | 2021–26 net).
THE CONDOR'S FILTERS DO NOT TRANSFER: |10-day move| <= 2% A 44 / ₹15,355 / −₹12,079 (2019–20 −₹5.6k), <= 2.5% ₹20,596; B ₹83.7k / ₹77.0k (less than no filter); 5-day move <= +1.5% worse (A −₹2.8k); credit-test analogues (max profit ÷ debit,
÷ model worst case) 2019–20 negative / no help (they are proxies for VIX: VIX >= 15 months avg 1.28 vs 0.83). The losers are NOT the big 10-day-move months: 11 of the 17 rule-A losers (< −₹3k) had VIX 10.6–14.5 – calm-market
months followed by a fall (2603 Mar-2026 −₹22.4k hold, 2003 COVID, 2508, 2503, 2404, 2602) plus 2021–22 bear months (2210, 2201, 2205, 2112). ONLY VOLATILITY LEVEL WORKS, in both periods and all three rules (collinear: VIX / front IV / sold-strike distance,
corr 0.82–0.95): VIX (close before entry) >= 15 – A 38 / ₹48,461 / −₹13,381 / −₹6,345 / PF 2.44 | +₹12,043 | +₹36,419 (stops 18 → 4); B 38 / ₹100,230 / −₹11,192 / −₹9,110 / PF 4.74 | +₹16,633 | +₹83,597; C ₹100,105 / −₹11,192.
Plateau VIX >= 14 / 16 / 17 / 18: A ₹53,564 / ₹42,133 / ₹46,731 / ₹54,055 (DD −₹12.1k / −₹10.1k / −₹10.1k / −₹4.8k at 24 tr); VIX >= 13 does NOT work (₹25,378 / −₹18,452); front IV >= 14 A ₹60,382 / −₹10,060 / PF 3.11 (n 39).
Luck test (random subsets of the same size, one pre-fixed line): VIX >= 15 p = 0.017 (A) / 0.020 (B); IC lines p 0.09–0.44. BUT the scan of ~300 lines is NOT significant (best-of-all gain ₹37.7k vs ₹47.4k = 95th percentile of shuffled P&L, p = 0.27), walk-forward fits
pick unrelated features and test mixed, and VIX >= 15 is rule C's own line (from the same 2019–26 months) – not independent evidence. 38 trades ≈ 5 a year; by entry year (A): 2019 −₹2.3k, 2020 +₹14.4k, 2021 −₹0.9k, 2022 +₹0.1k, 2023 +₹2.5k (1 tr), 2024 +₹6.3k,
2025 +₹13.4k, 2026 +₹15.1k – 2021–22 break-even. Remaining losers inside VIX >= 15 are 2021–22 bear months (2210 −₹6.3k, 2201, 2205, 2112) and 1905. VERSUS THE PLAIN DOUBLE CALENDAR in the same 38 VIX >= 15 months (43 → 18 DTE, TP 50% no stop, all priced): ₹87,774 /
worst −₹5,490 vs calendar + 200-pt wing ₹48,461 (rule A) or ₹100,230 (hold) with worst −₹6.3k / −₹9.1k – the wing adds nothing over the DC that rule C already trades. Drawdown with the filter −₹11–13k per lot-set, 2× the rulebook's. Slippage ≈ ₹470 per trade per 0.5 pt (~₹18k over 38 trades).
Not adopted; candidate = 'VIX >= 15' if the CW is ever forward-tested.
CW AT 35 DTE (5-Dec-2026, user request: entry Monday 5 weeks before the expiry week = 36 DTE for Tuesday expiries (35–38 over the history), back month ≈ 64 DTE (64–73); CW_ENTRY_WEEKS=5, files with suffix _e5;
81 of 90 cycles (no round strike: 1905, 1906, 1912, 2004, 2005, 2212, 2301, 2307, 2604); exit still 18 DTE; output/calendar_wing/CW_backtest_w100_e5.xlsx / _w200_e5.xlsx, CW_filter_prespecified_w*_e5.xlsx) – WORSE THAN 43 DTE, NOT ADOPTED.
n / net / max DD, 2019–26 (43-DTE in brackets). USER RULE (maxprofit TP50 SL100): wing 100 −₹64,930 / −₹71,859 / PF 0.56 / 7 losing years (₹1,320); wing 200 −₹53,779 / −₹64,234 / PF 0.67 (₹22,636); both periods negative (2019–20 −₹17.2k, 2021–26 −₹36.6k / −₹47.8k);
stops 26 / 25 (18 / 18), avg days held 10 (13), model max profit 61 / 72 pts (73 / 88). HOLD to 18 DTE no TP/SL: wing 100 ₹25,864 / −₹31,827 (₹75,760 / −₹19,495); wing 200 ₹40,297 / −₹29,474 (₹93,107 / −₹22,428). Best post-hoc: wing 200 debit TP 50% no stop ₹44,327 / −₹31,863
(both periods +); wing 100 rupees TP ₹5k / SL ₹10k ₹24,813 / −₹24,303. VIX >= 15: user rule 40 tr wing 100 −₹7,313, wing 200 −₹5,016 (43 DTE ₹45,037 / ₹48,461) – the filter no longer rescues the rule (only VIX >= 17–18 are positive, 21–25 tr ₹6.7–18k); hold + VIX >= 15 wing 200 ₹53,861 /
−₹16,552 / PF 2.28 (43 DTE ₹100,230 / −₹11,192), wing 100 ₹48,025 / −₹13,359. IC |10-day| filter hurts again (A −₹73k / −₹70k). Slippage 0.5 pt/leg: user rule −₹103k / −₹92k. Why (likely): the profit is made in the last weeks before the 18-DTE exit – the same pattern as the condor's 50-DTE test
(entering a week later gives 17 days instead of 25 for the shorts to decay, strikes ~30Δ sit closer at 35 DTE so more stops, and the smaller model max profit makes the max-profit TP/SL tighter relative to day noise). Keep 43 DTE if the CW is ever forward-tested; do not re-test other entry weeks.
CW AT 35 DTE ENTRY, 11 DTE TIME EXIT (6-Dec-2026, user request; CW_ENTRY_WEEKS=5 CW_EXIT_DTE=11 / --exit-dte 11, files …_e5_x11.xlsx; extra candles downloaded by the user; same 81 cycles; holding ≈ 24 days like 43 → 18) – WORSE, NOT ADOPTED.
n / net / max DD, 2019–26 (35 → 18 in brackets). USER RULE: wing 100 −₹62,864 / −₹71,731 / PF 0.66 (−₹64,930), wing 200 −₹36,625 / −₹74,221 / PF 0.82 (−₹53,779); stops 23 / 23; model max profit 90 / 111 pts. HOLD to 11 DTE no TP/SL: wing 100 ₹6,623 / −₹69,473
(₹25,864 / −₹31,827), wing 200 ₹11,854 / −₹91,523 (₹40,297 / −₹29,474) – holding the last week triples the drawdown (short gamma: 2022 −₹27k / −₹33k, 2023 −₹19k, 2026 −₹16k / +₹15k). Best post-hoc: wing 200 debit TP 50% no stop ₹13,531 / −₹80,496; 2019–20 positive
(+₹26k) but 2021–26 negative in every wing-100 variant. VIX >= 15 does NOT rescue it: user rule 40 tr wing 100 −₹12,587 / −₹39,056, wing 200 ₹230 / −₹46,108; hold + VIX >= 15 ₹18,994 / −₹36,070 (100), ₹22,651 / −₹45,595 (200); only VIX >= 18 (21 tr) is clearly positive
(₹19,056 / ₹13,179, DD −₹8.7k / −₹12.1k). IC |10-day| <= 2% worse again. Slippage 0.5 pt/leg: −₹101k / −₹75k. SUMMARY OF CW TIMINGS (wing 200, user rule | hold, 2019–26): 43 → 18 ₹22,636 | ₹93,107 (VIX >= 15: ₹48,461 | ₹100,230) is the only timing that works; 35 → 18 −₹53,779 | ₹40,297;
35 → 11 −₹36,625 | ₹11,854. The CW is not adopted at any timing; do not re-test entry / exit days.

RULEBOOK CONDOR AT 35 DTE ENTRY, EXIT 18 / 14 / 11 DTE (6-Dec-2026, user request; trade set w5 = Monday 5 weeks before the expiry week (35–38 DTE), strike set d30_w5, 400 / 300-pt hedges;
variant-3 condor rule only (|10d| <= 2%, 400-pt C/W >= 45% -> 400-pt TP 60%, 40–45% -> 300-pt TP 50%, SL 100%); strategies/iron_condor/analysis/w5_entry35_exit11_sim.py ->
output/iron_condor/w5_entry35_exit11.xlsx; n / net / max DD / worst / PF / losing years, ALL 2019–26). BASELINE 43 -> 18 same simulator 40 / ₹96,214 / −₹5,503 / 5.73 / 0.
35 -> 18: 35 / ₹15,685 / −₹11,331 / 1.34 / 4 (2021–26 ₹1,699); 35 -> 14: ₹12,340 / −₹28,835 (2021–26 −₹7,076); 35 -> 11: 35 / ₹14,992 / −₹30,843 / 1.20 / 4 (2021–26 −₹1,353).
Same verdict as the 50-DTE test and the CW timings: the profit is made in the 43 -> 36 DTE weeks' theta plus the 25 -> 18 window; a later entry earns ≈ 1/6 of the profit with 2–5× the
drawdown, and holding to 11 DTE adds drawdown, not profit. NOT ADOPTED; do not re-test entry or exit days for the condor.

RULEBOOK CONDOR AT 49–50 → 25 DTE AND 56–57 → 32 DTE (8-Dec-2026, user request; trade sets w7 (Monday 7 weeks before the expiry week) / w8 (8 weeks, ids = EXPIRY YYMM because two
entries can share an entry month), strike sets d30_w7 / d30_w8, 400 / 300-pt hedges; variant-3 condor rule only, 2021–26; strategies/iron_condor/analysis/w7_w8_entry49_56_sim.py ->
output/iron_condor/w7_w8_entry49_56.xlsx; n / net / max DD / worst / PF / losing years). BASELINE 43 -> 18 36 / ₹89,216 / −₹5,503 / 5.87 / 0. 49–50 -> 25: 32 / ₹62,800 / −₹6,523 /
−₹6,523 / 3.31 / 1 (2022 −₹2.9k; 28 time exits, 4 targets, 0 stops). 56–57 -> 32 (complete data, re-run 8-Dec): 25 / ₹28,238 / −₹11,636 / −₹7,074 / 2.19 / 2 (2021 −₹1.2k, 2026 −₹8.6k; 24 time exits, 1 target).
Together with the 35-DTE tests (35 -> 18 ₹15,685, 35 -> 11 ₹14,992) and the 50 -> 25 TP40 test: 43 -> 18 is clearly the best timing; every shift earlier or later loses profit and adds
drawdown. NOT ADOPTED. Far-month / quarterly IC feasibility (bhavcopy 2022–24): next quarterly (≈110–136 DTE) trades only on 500s with large OI; ≥ 227 DTE too thin – not tested.

ENTRY / CHECK MINUTE ROBUSTNESS (8-Dec-2026, user request; rulebook condor variant 3, 43 -> 18 DTE, 2019–26 reference months, strikes as picked at 11:16, only the pricing minute
changes; strategies/iron_condor/analysis/entry_check_time_robustness.py -> output/iron_condor/entry_check_time_robustness.xlsx; n / net / max DD / PF / losing years). 11:16 & 15:16
40 / ₹96,214 / −₹5,503 / 5.73 / 0. Entry 10:30 ₹97,133; 11:00 ₹1,01,262; 11:30 ₹1,00,774; 12:00 ₹98,253; 13:00 ₹1,07,835 (22 × 400-pt – the credit tier moves); check 14:30 ₹92,191;
15:00 ₹94,074; 15:25 ₹95,257; 11:00/15:00 ₹99,529; 11:30/15:25 ₹99,896. Every combination ₹92–108k, DD −₹5.4k…−₹5.9k, 0 stops, no losing year. ROBUST – the result does not depend
on the exact minute; 11:16 sits mid-range (no reason to change it, and do not pick a 'best' minute). A few minutes late or early live is harmless.
15:00 ENTRY (8-Dec-2026, user request; same method, output/iron_condor/entry_check_time_1500.xlsx): entry 15:00 / check 15:00 40 / ₹1,06,301 / −₹5,791 / PF 7.59 / 0 losing years;
entry 15:00 / check 15:16 ₹1,07,962 / −₹5,420 / 7.85 (11:16 / 15:16 ₹96,214 / −₹5,503). Same pattern as 13:00 (22 × 400-pt: the credit tier moves) – inside the robust range,
strikes still the 11:16 ~30Δ picks (a 15:00 pick could differ). Not a reason to move the entry.

IC vs DOUBLE CALENDAR IN THE CONDOR MONTHS, TRADE BY TRADE (11-Dec-2026, user: 'DC should have the higher drawdown'; strategies/double_calendar/analysis/ic_vs_dc_in_ic_months.py ->
output/double_calendar/IC_vs_DC_in_IC_months_2021_2026.xlsx; the 37 rulebook condor months 2021–26; DC = rule C's DC in the same month (43 → 18, TP 50% / SL 100%, strike set dc30_w6_fbv;
Sep-2026 = dc30_w6_fbv_2609, 24 Breeze calls 11-Dec-2026 – downloader run with ic_trades_oct_nov26.csv added to DC EXPIRY_FILES). n / net / closed DD / daily-marked DD / worst):
IC 37 / ₹90,668 / −₹5,523 / −₹8,044 / −₹5,523 (29 W) vs DC 37 / ₹16,584 / −₹22,382 / −₹25,520 / −₹12,035 (22 W, 15 L, PF 1.30). Sep-2026 (trade 67): DC −₹9,412 (worst mark −80% of the
₹13.0k debit, NIFTY −3.7%) vs IC −₹5,523. IC better in 25 of 37; both won 19, IC won / DC lost 10, IC lost / DC won 3, both lost 5; corr 0.20. VIX < 15 (23): IC ₹51,340 / −₹5,523 vs DC ₹3,159 /
−₹19,812; VIX >= 15 (14): IC ₹39,328 / −₹3,654 vs DC ₹13,425 / −₹4,332. 400-pt months (18): IC ₹64,001 / −₹1,558 vs DC ₹7,210 / −₹15,916; 300-pt months (19): IC ₹26,667 / −₹5,523 vs DC ₹9,374 /
−₹9,732. DC by NIFTY move entry → exit: < −2% 5 tr −₹25.8k (IC −₹4.2k); −2…−1% −₹4.6k; ±1% +₹7.3k; > +2% 11 tr +₹31.7k (IC ₹10.5k). DC worst marks reach −52…−80% of the debit in 9 months;
worst trades Apr-2024 −₹12,035 (IV drop, NIFTY +0.8%), Aug-2025 −₹9,732 (−2.9% fall), Sep-2026 −₹9,412. DC debit avg ₹13.2k (₹5.3–23.3k) vs IC max loss avg ₹10.6k (capped).
STALE PRICES: Breeze writes zero-volume candles, so 'EXACT' 11:16 prices can be hours old – 18 of 37 DC entries had a leg (mostly the far month) not traded in the 15 min before 11:16 (8 with no
trade at all before 11:16) vs 6 of 37 IC entries. Volume-aware re-pricing (nearest real trade that day): IC ₹88,874 / −₹5,523 / −₹8,953; DC ₹30,051 / −₹16,853 / −₹19,716 – same verdict. Rule C's
own DCs (19, 2019–26) were priced on fresh legs (only Mar-2024, May-2026 stale) and stay 19 of 19 winners (₹73,937; volume-aware ₹75,383); their closed DD is 0 but the DAILY-MARKED DD is
−₹7,856 (worst marks −40% of debit, Feb-2021 / Jan-2022; −32% Mar-2024) ≈ the IC's −₹8,044. VERDICT: the user is right for the condor months; the DC's low backtest drawdown is a property of
the months rule C picks (high VIX, condor skipped), not of the structure. Do not replace condors with DCs; do not re-test.

DC FILTER STUDY – 'VIX IS RISING' (11-Dec-2026, user idea: the DC beats the IC with a VIX-rising filter; strategies/double_calendar/analysis/dc_filter_study.py ->
output/double_calendar/DC_filter_study_2021_2026.xlsx; DC = rule C's DC (43 → 18, TP 50 / SL 100, VIX-centred strikes) in EVERY cycle 2021–26 (66 priced; 2212, 2301 none) + 16 in 2019–20;
features at the close before entry / 11:16 IVs; n / net / closed DD / daily-marked DD). No filter 66 / ₹38,692 / −₹24,877 / −₹31,832. USER FILTER (VIX close above its close 10 trading days
earlier) 21 / ₹65,822 / −₹4,708 / −₹14,312, PF 10.5, 2021–23 ₹22.8k, 2024–26 ₹43.1k, 2019–20 5 / ₹11,664 / −₹3,818; volume-aware ₹69,873 / −₹4,708; 0.5-pt slip ₹61,142; random-subset luck p 0.005 (net)
/ 0.023 (DD). VIX falling 10 days 45 / −₹27,130 / −₹44,824. 5-day version 29 / ₹65,992 / −₹18,583. LOOKBACK (threshold 0): 3–8 and 20 days keep the Mar-2026 loss (DD −₹18,583; profit ₹23.6–51.3k); 9–15
days DD −₹2.5k…−₹4.7k (15 days 35 / ₹95,507 / −₹4,708 / daily −₹12,536 – picked after the ladder); threshold −2…+10% plateau (DD −₹4,708). The DD cut = excluding ONE trade: 2603 (entry
16-Feb-2026, VIX +11.3% over 5 days, −12.0% over 10, DC −₹18,583). Mechanism: VIX 10-day change vs term spread (back − front IV) corr −0.33 – after a VIX rise the front month is rich, the calendar
is cheap. VIX >= 15 alone (rule C's line) 29 / ₹68,151 / −₹5,490 / −₹11,345, 2019–20 12 / ₹22,899. SCAN 196 filters (quantile thresholds, n >= 15): 44 beat the unfiltered DC on net and DD,
0 beat the condor rule (₹90,668 / −₹5,523) on both; best (5-day NIFTY move >= +1.33%, 22 / ₹67,111 / −₹3,644) is no better than chance – permutation p 0.22. Walk-forward fits fail (2021–23 →
2024–26 DD −₹16k). VERSUS THE IC: DC + VIX rising (10 d) has ~₹25k less profit, a similar closed DD and ~1.8× the daily-marked DD (−₹14.3k vs −₹8.0k). INSIDE THE RULEBOOK (2021–26, adopted
₹1,53,665 / −₹5,523): DC if VIX rising 10 d instead of VIX >= 15 ₹1,30,215; VIX >= 15 OR rising ₹1,49,923 / −₹5,556; AND ₹1,33,956; DC replaces the condor when rising ₹1,38,521 / −₹7,148 (IC better in
those 7 months: ₹29.9k vs DC ₹14.7k); OR rising incl. 5-day skips ₹1,55,108 (+₹1.4k, one-trade effect); 15-day versions worse. Of the 21 VIX-rising months 8 are already rule C DCs (₹32.8k). VERDICT:
the user is right that VIX direction matters for the DC, but it does not make the DC better than the condor and adds nothing to the rulebook. Not adopted; logged in the forward test since 11-Dec-2026
as journal column vix_chg10d_pct (LAST column, after notes, so old journal lines / a sheet header stay aligned; ic_tools `filter` prints it from NSE's
daily file, same day-count as the NIFTY 10-day move incl. Muhurat sessions; chat edition `--vix10`, zip rebuilt). Not a rule. Do not re-test.
NOTE (user, 13-Dec-2026): VIX is rising filter is giving +ve results in DC trades – 2021–26: 21 trades, net ₹65,822 / DD −₹4,708, vs 66 trades, ₹38,692 / −₹24,877 for the DC every month;
2019–20 also positive (5 trades, ₹11,664). It compares the monthly DC with itself, not with the condor. In the WEEKLY double calendar (branch `weekly-ic-dc`) the same filter still lost (129 trades, net −₹39,849).

IRON FLY, EVERY MONTH, NO FILTER (13-Dec-2026, user request; strategies/iron_fly/, README there; 3,360 Breeze calls; output/iron_fly/IRONFLY_backtest_w1000.xlsx / _w700.xlsx; report.py --filter adds the 10-day-filter
blocks; tests/iron_fly_smoke_test.py). Sell round-100 ATM CE + PE (nearest NIFTY at entry), wings 1,000 or 700 pts; Monday 11:16 (43 DTE) vs the previous Friday 15:16 (46 DTE); 15:16 check, 18 DTE; TP / SL = % of capital used,
capital = ESTIMATE (wing − credit) × lot + 2% of contract value per sold lot (avg ≈ ₹68k at 1,000, ₹56k at 700; ≈ ₹85k / ₹74k at lot 65) – replace with a Kite basket margin. 1 lot, 2021–26 69 months (24 no data), net / max DD.
MONDAY 1,000: user's rule TP2 SL2 −₹10,209 / −₹18,033; 4/4 ₹26,236 / −₹26,968; 10/10 ₹53,660 / −₹38,395; 15/15 ₹88,609 / −₹31,302; 20/20 ₹140,081 / −₹22,258; no TP/SL ₹125,916 / −₹30,261 (worst −₹22,985, Nov-2026 expiry; 0.5-pt
slip ₹110,656). MONDAY 700: −₹14,350; ₹21,727; ₹45,452 / −₹17,428; ₹70,350 / −₹14,230; ₹64,810 / −₹15,528; none ₹64,093 / −₹16,246 (worst −₹12,455). FRIDAY 1,000: −₹34,716 / −₹41,168; 15/15 ₹29,654 / −₹51,424; 20/20 ₹86,327 /
−₹32,159; none ₹79,638 / −₹36,712. FRIDAY 700: −₹20,536; 15/15 ₹36,715 / −₹21,633; none ₹33,045. 2019–20 no TP/SL: −₹13.0k / −₹16.2k / −₹23.1k / −₹19.9k, DD −₹36k…−₹52k – all four lose. 2% IS NOISE: ≈ 23 pts, trades last 3 days, stop
overshoots to −4.0% on average vs +2.4% on targets. MONDAY BEATS FRIDAY at both widths (P&L corr ≈ 0.9). Result = |NIFTY move| entry → exit: < 1.5% 29 months +₹247k, 1.5–3% 15 +₹39k, > 3% 25 −₹160k. 2025 alone is ₹85k of ₹126k.
Max loss per lot at 65 ≈ ₹22.6k (1,000) / ₹11.4k (700). Unfiltered condor for comparison 400-pt ₹66,440 / −₹14,946. Real vs smoothed prices: totals move up to ≈ ₹20–35k → do not read small differences between TP/SL settings.
PREVIEW WITH THE CONDOR'S |10d| <= 2% (same 37 months, filter fitted on them): Monday 700 15/15 ₹108,024 / −₹7,617, none ₹106,651 / −₹6,827; Monday 1,000 15/15 ₹155,094 / −₹15,230, none ₹193,595 / −₹9,672 (2019–20 DD −₹22k…−₹71k)
vs the condor rule ₹90,667 / −₹5,523. User will choose the filter next. Not adopted.

IRON FLY MONDAY 43 DTE, 700-PT WINGS – 10-DAY MOVE AND VIX FILTERS (13-Dec-2026, user decision to continue with this version; strategies/iron_fly/analysis/filter_study.py -> output/iron_fly/filter_study_mon_w700.xlsx;
TP 15% / SL 15% of capital; n / net / max DD, 2021–26 | 2019–20). No filter 69 / ₹70,350 / −₹14,230 | 23 / −₹28,873 / −₹41,368. 10-DAY MOVE: ±1% 17 / ₹60,667 / −₹7,617; ±1.5% ₹88,747 / −₹10,874; ±1.75% ₹101,170 / −₹10,874; ±2% 37 /
₹108,024 / −₹7,617 (daily-marked −₹11,975, PF 5.79, 0.5-pt slip ₹99,664, 1 losing year 2022 −₹1.1k) | 13 / ₹18,048 / −₹26,725; ±2.25% ₹103,254 / −₹8,282; ±2.5% ₹95,494 / −₹14,158; ±3% ₹87,837. Both sides needed (rise > 2% 25 tr
−₹18,382; fall < −2% 7 tr −₹19,292). Random same-size subsets beat it < 0.1% of the time (net), 0.6% (DD) – but the line came from the condor on the SAME months. VIX LEVEL: no useful line – >= 13 ₹31,793, >= 15 ₹16,267 / −₹17,596,
>= 18 −₹3,237; < 15 ₹54,082 / −₹19,219; < 18 ₹73,587; < 25 ₹73,902; luck p 0.1–0.9; the opposite of the calendar (high VIX does NOT help the fly). BOTH: ±2% & VIX >= 12 26 / ₹76,740 / −₹5,481 (drops only trade 30 among the big
losers), ±2% & VIX < 18 30 / ₹93,703 / −₹7,617 – less profit, no real DD gain. Exits with ±2%: 10/15 to none all ₹104–109k / −₹6.8k…−₹7.6k; TP2 SL2 ₹13,223. 2019–20 losers with the filter: 2002 −₹13.1k (COVID), 1910 −₹10.8k, 1909 −₹10.4k.
VERSUS THE CONDOR RULE, SAME 37 MONTHS: fly ₹108,024 / −₹7,617 vs IC ₹90,668 / −₹5,523; P&L corr 0.78, fly better in 20 of 37, both win 26, both lose 6 → a substitute, not diversification. Condor's thin-credit 300-pt months (19): fly ₹59,359 (worst −₹7.6k)
vs IC ₹26,667 (−₹5.5k); rich 400-pt months (18): fly ₹48,665 vs IC ₹64,000 (seen after the fact – not a tested rule). Fly max loss at lot 65 avg ₹12.3k, up to ₹17.0k. Not adopted.

IRON FLY IN THE CONDOR'S THIN-CREDIT MONTHS (13-Dec-2026, user request; strategies/iron_fly/analysis/fly_condor_combination.py -> output/iron_fly/fly_condor_combination.xlsx; fly = Monday, 700-pt, TP15 SL15; condor months only, 2021–26 37 tr,
net / DD | 2019–20 4 tr). A condor rule ₹90,668 / −₹5,523 | ₹7,040 / −₹1,986. C FLY WHEN THE 400-PT CREDIT IS 40–45%, 400-PT CONDOR WHEN >= 45% ₹123,360 / −₹7,617 / PF 7.74 / 1 losing year (2022 −₹2.2k) / slip ₹115,000 | ₹16,339 / −₹1,986 (fly in only 2).
B fly in all 37 ₹108,024 / −₹7,617; D reverse (fly in rich, 300-pt in thin) ₹75,332 / −₹5,902; G 400-pt condor in thin months too ₹99,355 / −₹6,976; E = C + fly in calm months with credit < 40% (9 months, all 2019–20) 2019–20 ₹19,900 / −₹23,592 → keep the
160-pt floor. Whole adopted rulebook with C: 2021–26 ₹153,663 → ₹186,355, DD −₹5,523 → −₹7,617; 2019–20 ₹37,022 → ₹46,321. Thin months (19): fly better in 13; 2021–23 ₹14.5k vs ₹4.4k, 2024–26 ₹44.8k vs ₹22.3k; credit line 44–46% plateau (₹121–123k), 42–43.5%
₹104–111k. Random choice of 19 months matches the net 0.1% of the time, the drawdown 87% (no DD benefit). DD = trade 30 (Jun-2023, credit 40.05%, fly stop −₹7,617). Fly max loss in thin months ≈ ₹13.1k at lot 65 ≈ the 400-pt condor's ₹13.6k (300-pt ≈ ₹10k).
CAVEAT: split noticed on the same 37 months; 2 out-of-sample trades. Candidate for the shadow log in thin months; not adopted – user's decision.

IRON FLY TP 30% / SL 50% OF THE NET CREDIT (15-Dec-2026, user request; Monday, 700-pt, cached data; 2021–26 n / net / DD / daily DD | 2019–20 net / DD). |10d| <= 2%: 37 / ₹108,234 / −₹6,827 / −₹11,185 / 3 targets
0 stops | 13 / ₹14,711 / −₹22,197 (TP15 SL15 of capital ₹108,024 / −₹7,617; no TP/SL ₹106,651 / −₹6,827). No filter ₹65,190 / −₹16,731. Thin-month combination ₹123,570 / −₹6,827; whole rulebook ₹186,565 / −₹6,827. WHY it equals
'hold': the credit is ≈ 510 pts on a 700-pt fly, so max loss ≈ 190 pts while a 50% stop is ≈ 255 pts – the stop can only fire when the credit < 467 pts (never in the filtered months);
the 30% target (≈ 153 pts ≈ ₹10k at lot 65) needs NIFTY pinned near the sold strike (3 of 37). Grid TP 20–50% × SL 30–100%: ₹105.9–115.2k, DD −₹6.8k / −₹7.6k – flat. Same lesson as the
40Δ condor: % of credit does not fit a structure whose credit is most of the width. Not adopted.

IRON FLY TARGET / STOP AS % OF THE NET CREDIT – GRID (15-Dec-2026, user: "choose a better TP and SL based on credit received"; strategies/iron_fly/analysis/tp_sl_credit_study.py ->
output/iron_fly/tp_sl_credit_study_mon_w700.xlsx; Monday, 700-pt, |10d| <= 2%; target 10–40% / none × stop 10–35% / none; 2021–26 37 tr, 2019–20 13). Credit avg 510 pts (439–562), max loss avg 190 pts
= 38% of credit (25–60%); P&L at the 18-DTE exit avg 10% of credit; highest 15:16 mark median 16%, max 35% → targets above 30% hardly fire, stops above ~35% cannot. STOPS ALL HURT (no target;
2021–26 net / DD | 2019–20 net): SL 10% ₹73,114 / −₹9,819 | −₹16,613; 15% ₹82,500 / −₹8,516 | −₹15,214; 20% ₹87,731 / −₹8,516 | −₹7,643; 25% ₹98,159 / −₹8,047 | −₹7,643; 30% ₹105,861 / −₹7,617 | ₹8,133; none
₹106,651 / −₹6,827 | ₹14,531. SL 15% stopped 10 trades 2019–26: −₹73.2k vs −₹19.3k if held (6 recovered) – the 700-pt hedges already cap the loss. TARGETS (no stop; 2021–26 net / DD | 2021–23 | 2024–26 |
2019–20 net / DD | estimated prices 2021–26 / 2019–20): 10% ₹76,150; 15% ₹100,960 / −₹6,827 | ₹26,489 | ₹74,472 | ₹22,004 / −₹17,077 | ₹100,220 / ₹24,227; 20% ₹115,239 / −₹6,827 | ₹35,765 | ₹79,474 |
₹20,786 / −₹22,197 | ₹97,334 / ₹17,707; 25% ₹107,877 | 2019–20 ₹9,937; 30% ₹108,234 | ₹14,711; hold ₹106,651 / −₹6,827 | ₹31,565 | ₹75,086 | ₹14,531 / −₹22,197 | ₹97,679 / ₹11,039. Walk-forward: best on
2021–23 = TP 20% → 2024–26 +₹4.4k, 2019–20 +₹6.3k over hold; best on 2019–20 = TP 15% → 2021–26 −₹5.7k. CHOSEN: TARGET 20% OF THE NET CREDIT (≈ 102 pts ≈ ₹6.6k at lot 65), NO STOP (max loss ≈ 190 pts
≈ ₹12.3k at lot 65, up to ₹17.0k – the role the condor's 100% stop plays): 2021–26 37 / ₹115,239 / −₹6,827 / daily −₹11,185 / win 81% / PF 7.49 / 14 targets / 1 losing year (2022 −₹1.1k) / 0.5-pt slip ₹106,879;
2019–20 13 / ₹20,786 / −₹22,197 (worst 2002, Feb-2020 COVID, −₹17,077 vs −₹13,121 with the 15%-of-capital stop). Beats 15% of capital (₹108,024 / −₹7,617 | ₹18,048 / −₹26,725) on all four and needs
no margin estimate. Gain over holding is small and rests on 3 trades that touched +20% then lost (2009 +₹9.7k, 67 +₹8.8k, 7 +₹6.4k vs 8 trimmed winners −₹13.9k) – inside the price noise (real vs
estimated ≈ ₹18k). Thin-month combination ₹124,506 / −₹6,827 (fly ₹60,505 vs 300-pt IC ₹26,667, 13 of 19); whole rulebook ₹187,501 / −₹6,827. Not adopted – user's decision.

IRON FLY TP 15% vs 20% OF THE CREDIT, EVERY CYCLE 2021–26 (15-Dec-2026, user request; strategies/iron_fly/analysis/full_period_tp15_tp20.py -> output/iron_fly/IF_full_period_2021_2026_tp15_tp20.xlsx
(trade by trade with the rulebook's trade per month); Monday, 700-pt, no stop; 69 cycles by entry year (Dec-2022 entry no data); n / net / closed DD / daily DD / win / targets / PF / losing years /
0.5-pt slip). EVERY MONTH: TP15 69 / ₹54,612 / −₹16,246 / −₹17,806 / 64% / 29 / 1.50 / 3 / ₹39,352; TP20 ₹70,762 / −₹16,246 / −₹17,806 / 64% / 17 / 1.65 / 1 / ₹55,502; hold ₹64,093 / −₹16,246 / −₹22,092 /
61% / 1.57 / 2; worst −₹12,455 (Nov-2026 expiry). |10d| <= 2% (37): TP15 ₹100,960 / −₹6,827 / −₹11,185 / 81% / 21 / 6.69 / 1 / ₹92,600; TP20 ₹115,239 / −₹6,827 / −₹11,185 / 81% / 14 / 7.49 / 1 / ₹106,879;
hold ₹106,651 / 76% / 5.90. By entry year with the filter (TP15 / TP20 / hold): 2021 ₹15.2k / ₹18.3k / ₹11.9k; 2022 −₹1.1k all; 2023 ₹12.4k / ₹18.5k / ₹20.8k; 2024 ₹12.1k / ₹14.2k / ₹14.6k; 2025 ₹40.9k /
₹40.8k / ₹44.8k; 2026 ₹21.5k / ₹24.5k / ₹15.7k. TP20 beats TP15 in 14 of 37 months, TP15 in 2 (Aug-2025 +₹5.5k, Jul-2026), 21 equal – 15% trims too many winners. TP20 vs hold: 4 better (Sep-2026
+₹8.8k, Aug-2021 +₹6.4k), 6 worse (Aug-2023 −₹2.8k …), 27 equal; hold wins 2023–25. Filter-skipped months (32): TP20 −₹44,478 (Nov-2026 −₹12,455, Dec-2023 −₹11,507, Mar-2026 −₹9,702, Sep-2021 −₹8,436)
→ the filter is essential. Rulebook with the fly in the 300-pt condor months: TP15 ₹183,135, TP20 ₹187,501, hold ₹184,983, all DD −₹6,827 (no fly ₹153,663 / −₹5,523). Keep TP 20%.

IC vs IRON FLY BY CREDIT TIER – WHY 400-PT IC IN RICH MONTHS AND THE FLY IN THIN MONTHS (15-Dec-2026, user question; strategies/iron_fly/analysis/ic_vs_if_by_tier.py ->
output/iron_fly/IC_vs_IF_by_credit_tier.xlsx; fly = Monday 700-pt, TP 20% of credit, no stop; 2021–26). RICH (400-pt credit >= 180 pts, 18 months): VIX 16.0, |NIFTY move| entry → exit 1.75%; IC400 ₹64,001 /
15 W / worst = DD −₹1,558 vs fly ₹54,735 / 14 W / −₹3,257; avg max loss ₹11,541 vs ₹9,786 → net ÷ avg max loss 5.5× vs 5.6× (equal efficiency); IC break-even 3.66% away vs fly 2.58%; IC better in calm
months too (< 1%: ₹30.5k vs ₹26.4k; 1–2%: ₹29.9k vs ₹24.9k). THIN (160–180 pts, 19 months): VIX 12.8, |move| 1.80% (same as rich); IC300 ₹26,667 / 14 W / −₹5,523 vs fly ₹60,505 / 16 W / −₹6,827; avg max loss
₹9,256 vs ₹11,539 → 2.9× vs 5.2×; IC300 sold strikes only 2.32% away, credit 140 pts; fly break-even 2.35%, credit 499 pts; fly better < 1% (₹39.5k vs ₹25.7k), 1–2% (₹24.5k vs ₹14.8k), > 3% (−₹4.4k vs
−₹13.5k – mostly Sep-2026, fly target before the fall); IC400 in thin months ₹35,354 – still far below the fly. The tier is a volatility tier: rich OTM premium → condor; cheap OTM premium → the ATM fly
harvests more decay for a similar break-even. corr(400-pt credit ratio, fly − IC) −0.33. 2019–20 (2 + 2 months): rich IC ₹3,822 vs fly ₹1,970; thin IC ₹3,218 vs fly ₹10,725 (same direction, tiny).
Split noticed on the same months – candidate for the shadow log only. Trade by trade in the 300-pt condor months (thin_months_trade_by_trade.py -> IF_vs_IC300_trade_by_trade_tp20_slnone_credit.xlsx):
2021–26 IC 14 W / 5 L vs fly 16 W / 3 L; fly better in 13 of 19; both won 13, fly won / IC lost 3 (Dec-2021, Aug-2025, Sep-2026), IC won / fly lost 1 (Dec-2024, −₹117), both lost 2 (Nov-2022,
Jul-2023 – the fly lost more: −₹5,481 / −₹6,827 vs −₹3,654 / −₹3,731); fly targets 9 vs IC 6; 2019–20 both won both (fly ₹10,725 vs ₹3,218).

DOUBLE CALENDAR vs IRON FLY 2021–26 (15-Dec-2026, user request; strategies/iron_fly/analysis/dc_vs_if_2021_2026.py -> output/iron_fly/DC_vs_IF_2021_2026.xlsx; DC = rule C's DC 43 → 18,
TP 50% / SL 100% of debit, VIX-centred strikes (every-month trades from dc_filter_study.py, match the rulebook in all 13 DC months); fly = Monday 700-pt, TP 20% of credit, no stop, 18 DTE;
entry years 2021–26). A) THE 13 RULE C DC MONTHS (VIX 15.5–25.4, all |10d| > 2%): DC 13 W / 0 L ₹52,521 (worst +₹365) vs fly 7 W / 6 L −₹9,089 (worst −₹6,448, DD −₹14,768); DC better in 11
(fly only Mar-2021, Sep-2022); fly lost in Jun-2021, Apr-2022, Aug-2022, Mar-2024, Jun-2024, May-2025 (NIFTY moved 3.0–7.7% after entry) while the DC still won → keep the DC there.
B) EVERY MONTH BOTH PRICED (66): DC ₹38,692 / DD −₹24,877 vs fly ₹79,414 / −₹16,246, monthly P&L correlation −0.01. MAP (n / DC / fly): VIX >= 15 & |10d| > 2% 15 / ₹54,727 (14 W) / −₹17,677 → DC;
VIX >= 15 & |10d| <= 2% 14 / ₹13,424 / ₹33,943 (rich condor months – the 400-pt IC is better still); VIX < 15 & |10d| <= 2% 23 / ₹3,159 / ₹81,296 → fly (thin condor months); VIX < 15 & |10d| > 2% 14 /
−₹32,617 / −₹18,148 → no trade. Own filters: DC VIX >= 15 29 / ₹68,151 / −₹5,490; fly |10d| <= 2% 37 / ₹115,239 / −₹6,827. Confirms the rulebook's split: DC in high-VIX skipped months, condor or fly in calm months.

IRON FLY TIME EXIT 18 vs 11 vs 4 DTE (15-Dec-2026, user request; 1,125 Breeze calls (candles to 4 DTE, 0 errors); strategies/iron_fly/analysis/exit_dte_study.py ->
output/iron_fly/exit_dte_study_mon_w700.xlsx; Monday 700-pt; 11 DTE = the Friday 11 days before a Tuesday expiry (13 for Thursday expiries), 4 DTE = the Friday before (6); the same
92 cycles priced at every exit day; |10d| <= 2%, n / net / closed DD / daily DD / worst / PF). 2021–26 (37): TP 20% of credit, no stop: 18 ₹1,15,239 / −₹6,827 / −₹11,185 / −₹6,827 / 7.49;
11 ₹1,22,790 / −₹14,951 / −₹18,864 / −₹10,057 / 3.45; 4 ₹1,15,255 / −₹13,169 / −₹18,255 / −₹13,169 / 2.71. Hold: 18 ₹1,06,651 / −₹6,827; 11 ₹1,11,669 / −₹16,348; 4 ₹1,17,010 / −₹18,056 / daily
−₹28,431. 2019–20 (13): TP 20% 18 ₹20,786 / −₹22,197; 11 −₹3,173 / −₹33,562; 4 −₹12,706 / −₹41,062; hold 18 ₹14,531; 11 ₹8,219; 4 ₹14,021 / −₹33,304. Every month 2021–26 TP 20%: 18 ₹70,762 /
−₹16,246; 11 ₹43,850 / −₹44,936; 4 ₹98,093 / −₹37,901 (2019–20 −₹13,356 / −₹54,913 / −₹93,654). Holding 18 → 11 DTE (filter months 2019–26, 50 tr): 26 better / 24 worse, net −₹1,294; 18 → 4:
27 / 23, +₹9,848 – a coin flip with bigger swings (worst: Feb-2019 entry −₹16.6k / −₹18.6k, Sep-2019 −₹13.4k, Dec-2025 entry −₹19.1k at 4 DTE). Best-looking 11 DTE TP 20% + SL 25% of credit
₹1,31,838 / −₹9,813 in 2021–26 but 2019–20 −₹3,773 / −₹37,555 – fitted. Rulebook with the fly in the 300-pt months: 18 ₹1,87,501 / −₹6,827; 11 ₹1,75,991 / −₹10,057; 4 ₹1,58,802 / −₹13,169.
VERDICT: keep 18 DTE – later exits add targets but the losers run deeper (worst trade ×1.5–2, drawdown ×2) and 2019–20 turns negative; same as the condor (the profit is made before
18 DTE). Not adopted; do not re-test.

RULEBOOK NOW vs FLY IN PLACE OF THE 300-PT CONDOR (15-Dec-2026, user request; strategies/iron_fly/analysis/rulebook_with_fly_summary.py ->
output/iron_fly/rulebook_current_vs_fly_2019_2026.xlsx; fly = Monday 700-pt, TP 20% of credit, no stop, 18 DTE, swapped into all 21 300-pt months (19 in 2021–26); periods
by entry year, closed-trade DD in exit order; n / net / max DD / worst / win % / PF / 0.5-pt slippage / % a year on ₹1.5L). 2021–26: now 59 / ₹1,53,663 / −₹5,523 /
−₹5,523 (Sep-2026 IC300) / 81% / 7.38 / ₹1,41,443 / 18.1%; with fly 59 / ₹1,87,501 / −₹6,827 / −₹6,827 (Jul-2023 fly) / 85% / 10.02 / ₹1,75,281 / 22.1%. 2019–26: now 74 /
₹1,90,685 / −₹5,523 / 84% / 8.32 / ₹1,74,715 / 16.6%; with fly 74 / ₹2,32,029 / −₹6,827 / 86% / 11.19 / ₹2,16,059 / 20.3%. 2019–20 ₹37,022 → ₹44,529 (DD −₹1,986 both; 2 flies).
Swapped months: condor ₹29,885 (16 W / 5 L) → fly ₹71,229 (18 / 3), fly better in 15 of 21; by entry year the fly version is ahead every year except 2022 (−₹2.9k). Risk:
fly max loss avg ₹11.5k (max ₹15.4k) in 2021–26 vs the 300-pt condor's ₹9.3k (₹12.5k); at lot 65 ≈ ₹13.6k vs ₹10.4k; 2019–20 flies ₹21–23k at lot 75 (700 pts was wide for
the credit at NIFTY 11–12k). Fly worst open marks −₹8.7k (Feb-2020 expiry, ended +₹7.3k), −₹8.3k (Apr-2025, +₹3.7k), −₹7.9k (Jul-2023, −₹6.8k). Split found on the same 2021–26
months – the fly stays a shadow log until the 6–12-month review.

CALENDAR + WING 15Δ SOLD, 300-PT WING (8-Dec-2026, user request; CW_DELTA=0.15 CW_WING=300, delta band 0.09–0.21, round-100 strikes, 43 → 18 DTE, 2 sold lots per side; 61 of 81 cycles priced
(20 without a usable 15Δ round strike); output/calendar_wing/CW_backtest_w300_d15.xlsx; n / net / max DD / worst / losing years). Debit avg 102 pts, model max profit 51 pts, model worst case −456 pts.
User rule (maxprofit TP 50% SL 100%) 61 / −₹36,885 / −₹42,605 / −₹6,819 / 5; TP 50% no stop −₹11,687 / −₹22,044; best variant TP 25% no stop +₹1,712 / −₹15,276 / 3; hold to 18 DTE −₹11,046 / −₹23,914;
+ VIX >= 15 25 tr +₹229 / −₹13,694; |10d| <= 2% −₹17,513; 0.5-pt slippage −₹64,405. Worse than 30Δ in every version: the profit ceiling is tiny against the worst case. NOT ADOPTED.
