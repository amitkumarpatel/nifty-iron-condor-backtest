# NIFTY Options Strategies – Backtest Automation (iron condor; Batman next)

Replays a StockMock-backtested NIFTY monthly iron condor on real 1-minute option prices from the
**ICICI Direct Breeze API**, applies the exit rules exactly as specified, and produces an Excel
report that reconciles every trade against StockMock.

The goal is to verify the StockMock results independently, measure the impact of real costs and
slippage, and have a rule-based engine that can later be extended towards live trading.

Since 11-Nov-2026 the repository holds more than one strategy: shared code in `shared/`, one folder per strategy in
`strategies/` (`iron_condor/`, `batman/` – rules being finalised). See §2.

**The weekly strategies are on their own branch (note, 13-Dec-2026).** The weekly iron condor and the weekly double calendar are pushed to the
branch `weekly-ic-dc`, not `main`, and can be resumed there in future for further analysis: run `git switch weekly-ic-dc`, then start with
`strategies/weekly_ic/README.md` and `strategies/weekly_dc/README.md`; `git switch main` brings you back to the monthly work. Nothing from them
is adopted: on 2021 – Nov-2026 data neither was worth trading after charges and slippage.

---

## Quick start

First time (details in sections 3–5):

```bash
cd nifty-iron-condor-backtest
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env                 # add BREEZE_API_KEY and BREEZE_API_SECRET
python tests/smoke_test.py           # offline check that everything works (no API needed)

python shared/scripts/login_url.py                  # log in, put today's apisession value in .env (BREEZE_SESSION)
python shared/scripts/fetch_index_nse.py --from 2020-08-17 --to 2026-10-09   # NIFTY + India VIX official daily closes from NSE's website (no login)
python strategies/iron_condor/scripts/download.py                   # 1-minute option candles (~3,500 API calls, restart-safe)
python strategies/iron_condor/scripts/backtest.py                   # offline -> output/iron_condor/IC_backtest_report.xlsx
```

Every later session:

```bash
cd nifty-iron-condor-backtest
source .venv/bin/activate
python strategies/iron_condor/scripts/backtest.py                   # offline, uses the cached data
```

You only need a new session token (`python shared/scripts/login_url.py`) for commands that call the Breeze API:
`download.py`, `probe.py` and `select_strikes.py`. `backtest.py` and the smoke test never use it.

---

## 1. Strategy rules

| Item | Rule |
|---|---|
| Underlying | NIFTY, next-month (monthly) expiry |
| Entry filter | **Skip the month** if NIFTY moved more than **2.5%** (up or down) over the last **10 trading days**, measured at the close before entry (`SKIP_IF_10D_MOVE_PCT`, `TREND_LOOKBACK_DAYS`). Adopted 28-Sep-2026 – see §7 |
| Entry | **43 DTE** (the Monday six weeks before a Tuesday expiry; `ENTRY_DTE`, `EXPIRY_WEEKDAY`), **11:16** (close of the 1-minute candle labelled 11:16). Next trading day if that Monday is a holiday. Thursday expiries (before Sep-2025) were 42–45 DTE; if NSE changes the expiry day again, update both settings |
| Legs | Sell ~30-delta CE and PE (strikes from the StockMock report); buy CE and PE **300 points** further out (`HEDGE_WIDTH`; StockMock used 200). Changed from 200 on 27-Sep-2026 – see §7 |
| Check | Combined position checked **once a day at 15:16** – no intraday monitoring |
| Target | P&L ≥ **50%** of initial credit → exit all 4 legs |
| Stop-loss | Loss ≥ **100%** of initial credit → exit all 4 legs |
| Time exit | Last trading day on/before **expiry − 18 calendar days** (holiday/weekend/Muhurat session → previous trading day). Changed from 15 DTE on 27-Sep-2026 – see §7 |
| Optional: gap-up exit | **Off by default.** If on (`GAP_UP_EXIT_PCT` / `IC_GAP_UP_EXIT=1.0`): on a day NIFTY opens ≥ 1% above the previous close, exit all 4 legs at that day's 15:16 check (never on the entry day). Tested 2-Oct-2026 – see §7 |
| Sizing | **1 lot** at each expiry's NIFTY lot size (75 until the Jun-2021 expiry → 50 → 25 → 75 → 65, `LOT_SIZES`) |
| Not allowed | Adjustments, re-entry, quantity change, other entry filters |

Order of checks each day: stop-loss → target → time exit.

> **Note – 1% gap-up is an early warning (call side).** In 5 of the 7 trades where NIFTY later closed above
> the bought call – all 7 ended in a loss – NIFTY had first opened ≥ 1% above the previous close, 10 days to
> 3 weeks earlier. Exiting at the 15:16 check on such a gap-up day reduced the max drawdown from −₹7.5k to
> −₹5.5k and raised net profit from ₹66,052 to ₹68,023 (300-pt hedges, ±2.5% filter). The other 2 (trades 30,
> 52) were slow rallies with no 1% gap; there the late warning is NIFTY closing above the bought call.
> The rule is built in but **off by default** (`IC_GAP_UP_EXIT=1.0`); in the forward test it is noted, not acted on.

---

## 1b. Forward-test rule set (400-point condor when credit is rich – switched back from 600 on 18-Oct-2026)

**RULE C – adopted 28-Nov-2026 (user's decision) for the months the condor rule skips.** 5-day-filter months (10-day rise > +2.5% and last 5 days
≤ +1%) → no trade (unchanged). Otherwise India VIX (close before entry) **≥ 15 → double calendar**: sell the expiry month's ~30Δ call and put,
buy the same strikes in the next monthly expiry, target +50% / stop −100% of the debit, 15:16 check incl. the entry day, time exit at the front
expiry − 18 days, 1 lot; strikes = nearest 30Δ whose far-month bid-ask is ≤ 3% of mid, else another 0.20–0.40Δ strike (usually a round 500/100);
none → the 20Δ/200 put spread (fallback). **VIX < 15 after a 10-day rise > +2% → call calendar** (added 1-Dec-2026, user's decision: sell the expiry
month's ~30Δ call, buy the same strike next month, +50% / −100% of the debit, same strike search; no fair price → no trade; `FWD_CC_*`; backtest 10 tr
₹13,422 vs the put spread's ₹5,980, rulebook 2019–26 ₹1,90,685 / DD −₹5,523; max loss = the debit, a fall > 2% after entry costs 70–86% of it); **other
VIX < 15 months → no trade** (the put spread is shadow-logged in all VIX < 15 months). Config `FWD_DC_*`; tools `filter` (VIX + rule C
verdict), `strikes` (prices the double calendar from NSE's two chains), `check` (DC rows), `fills`, `account`. Backtest 2019–26 (VIX-centred strikes):
₹1,77,265 / max DD −₹5,523 (2019–20 ₹34,077 / −₹1,986; 2021–26 ₹1,43,188 / −₹5,523) vs IC + put spread ₹1,15,668 / −₹7,675. Caveats: 19 double-calendar
trades decide it (all won), far-month fills untested live, the stop never fired in the backtest. Also from 28-Nov-2026 (improvements 1, 6, 7):
journal columns `vix_entry`, `nifty_entry`, `margin_rs`, `back_expiry`, `exit_bidask_*` (and from 11-Dec-2026 `vix_chg10d_pct`, the India VIX 10-day
change printed by `filter` – a note, not a rule; last column); account drawdown review line ₹15,000 per lot
(`FWD_DD_REVIEW_RS`); NIFTY level check vs 22,500 at ±20% (`FWD_LEVEL_*`). Section 7 has the tests behind it.

**Iron fly shadow log – added 15-Dec-2026 (user's decision; logged, not traded).** In a month the rule trades the **300-point condor**, also price and
log an iron fly: sell the call and put at the round-100 strike nearest NIFTY at 11:16, buy both wings 700 points out; target 20% of its own credit,
no stop (the wings cap the loss at ≈ 700 − credit ≈ 190 points), same 15:16 check, 18-DTE exit and 1 lot; backtest fallback strikes. Config
`FWD_IF_*`; `strikes` prints the fly and its shadow row (`structure` IF), `check` handles it. Backtest in those 19 months 2021–26: fly ₹60,505
(16 W / 3 L) vs the 300-point condor ₹26,667 (14 W / 5 L); 2019–20 ₹10,725 vs ₹3,218 (2 months). The split was found on the same months – compare
at the 6–12-month review. Details: `strategies/iron_fly/README.md`.

This is the version being paper traded from the October-2026 cycle. It adds a credit test and wider hedges
to the rules of §1. Everything not listed here (Monday 11:16 entry, ~30-delta sold strikes, next-month expiry,
one check a day at 15:16, stop at 100% of credit, time exit at expiry − 18 days, 1 lot, fallback strikes) is
unchanged. Settings: `FWD_*` in `strategies/iron_condor/config.py`. `backtest.py` does **not** use them – its defaults stay the
earlier rule below, which is kept as the comparison.

**Two readings.** Evening before entry: NIFTY's 10-day move (NSE official closes). At 11:16: the net credit of
the **400-point** condor (sold ~30-delta call and put, hedges 400 points out). That same condor is the credit
test and, when the credit is rich, the trade.

| 10-day move | Credit of the 400-pt condor | Action | Profit target |
|---|---|---|---|
| within ±2% | 180 points or more (≥ 45% of width) | **400-point condor** | **60%** of credit |
| within ±2% | 160–180 points (40–45%) | **300-point condor** | 50% of credit |
| within ±2% | below 160 points (< 40%) | no condor (floor) → **put credit spread** (below) | 50% of its credit |
| beyond ±2% | any | no condor → **put credit spread** (below) | 50% of its credit |

**Put credit spread in the months the condor rule skips** (added 27-Oct-2026, user's decision; `FWD_PCS_*`):

| Condor skipped and … | Action |
|---|---|
| 10-day move above +2.5% **and** last 5 days +1% or less (rally has stalled) | **Skip the month** |
| anything else (strong rise, 2–2.5% band either way, a fall, thin credit) | **Sell the ~20-delta put, buy the put 200 points lower**; target 50% / stop 100% of its own credit; same entry, 15:16 check and 18-DTE exit |

| 2021–26, 1 lot, net | Put spread trades / net | Won–lost / max DD | Largest possible loss per lot (65) | Condor + put spread |
|---|---|---|---|---|
| **20Δ / 200-pt (chosen)** | 25 / ₹12,114 | 22–3 / −₹1,891 | ≈ ₹11,000 | 61 trades ₹97,843 / DD −₹5,523 |
| 20Δ / 300-pt (shadow log, review in 6–12 months) | 24 / ₹16,346 | 21–3 / −₹2,573 | ≈ ₹16,800 | 60 trades ₹102,075 / DD −₹5,523 |

  300 points earns more only by taking about 50% more risk per trade (profit ÷ largest loss 0.97× vs 1.10×) and
  breaks the 2–3% rule – the same reasoning as 400 vs 600 for the condor, so both widths are reviewed together
  (to switch: `FWD_PCS_WIDTHS = [300]`). The 300-point spread is priced and logged every time. Caveats: 5-day
  filter fitted on these 30 months, only 3 losers, about ₹485 per trade (fills matter); **2019–20 not yet tested
  at 20Δ** (a 30Δ preview lost in that period's thin-credit months). Files: `output/iron_condor/put20_credit_spread_all_skipped_filters.xlsx`,
  `output/iron_condor/combined_ic_plus_put20_spread.xlsx`.

- **A 400-point hedge on rich-credit months** ("variant 3"; user's decision 18-Oct-2026). The 600-point version
  (variant 6, chosen on 12-Oct) earns more in the backtest but its maximum loss, about ₹22,500 a lot, is 4.5–7.5%
  of a ₹3–5L account; the user's limit is 2–3%. 400 points keeps it near ₹13,600 (2.7% of ₹5L). **Review the
  width after 6–12 months of forward testing** (to log both, set `FWD_WIDE_WIDTHS = [400, 600]`).
- **One move limit, ±2%, for all widths** (11-Oct-2026).
- **60% target for the 400-point condor** (50% stays for the 300-point one).
- **Minimum-credit floor:** no condor of any width when the 400-point credit is below 160 points.
- **Backtest, 2021–26** (1 lot, net, NSE official closes; the same 36 months in every row, 17 rich + 19 at 300-pt):

  | Wide condor on rich months | Net P&L | Max drawdown | Worst trade | Win rate | Profit factor | With 0.5-pt slippage | Max possible loss on a rich-month trade (lot 65) |
  |---|---|---|---|---|---|---|---|
  | **400-pt (variant 3, chosen)** | ₹85,729 | −₹5,523 | −₹5,523 | 78% | 5.67 | ₹77,669 | about ₹13,600 |
  | 500-pt (variant 5, not chosen) | ₹100,287 | −₹5,523 | −₹5,523 | 81% | 6.47 | ₹92,227 | about ₹17,900 |
  | 600-pt (variant 6, review later) | ₹114,939 | −₹5,523 | −₹5,523 | 81% | 7.23 | ₹106,879 | about ₹22,500 |

  Earlier rule on the same data: 45 trades ₹66,052 / −₹7,527. Files: `output/iron_condor/six_variant_comparison.xlsx`,
  `output/iron_condor/nifty_hedge_400_500_600_rich_credit_trades.xlsx`.
- **What the table cannot show.** The drawdown is the same in all three rows because it comes from a 300-point
  trade (67). None of the 17 rich-credit months lost more than about ₹2,000, so the backtest never saw a wide
  condor go wrong; the last column is what one such month could cost. 2019–20 has only been run at 400 points
  (4 trades, +₹7,040).

> **Note – the earlier rule is kept as a shadow log.** "300-point condor whenever the 10-day move is within
> ±2.5%" (§1, the `backtest.py` default) was the version first selected for the forward test. Every month,
> also record what it would have done (trade or skip, and the 300-point condor's prices and daily P&L), so the
> two can be compared after a few months.

### Small print behind the final choice

Written for the 400-point version (variant 3); the months, readings and credit lines are the same for the 500 and
600-point versions, only the rupee figures of the 17 rich-credit trades differ. These are the details the backtest numbers above rest on. None changes the rule; each says how much to trust it.

**Months with no result**

- **December 2022 (trade 24) is missing: Breeze has no option data for it.** It would have been a trade: 10-day
  move −0.09%, StockMock credit 177.7 points (44.4% of width) → 300-point condor. StockMock's result for that
  condor is a loss of ₹1,925 before costs. Counting it, 2021–26 is about ₹83.5k, 2022 turns from +₹676 into a
  small losing year (about −₹1.5k), and the drawdown is about −₹5.8k (trades 22 and 24 are back to back).
- **May 2023 (trade 29) has no 400-point credit:** Breeze has no price for the call hedge at 11:16. No effect –
  its 10-day move was +2.23%, so the month is skipped anyway.
- **The April-2026 expiry (entry 16-Mar-2026) is not in the trade list.** No effect – the 10-day move was −9.2%.

**Readings that sit on the ±2% line**

- **The November 2023 stop-loss (trade 35) is skipped by a reading of +2.01%** – 0.01 above the line. Its credit
  was 41.6%, so at 2.00% it would have been a 300-point trade: −₹7,243, total about ₹78.5k, drawdown about −₹7.4k.
- **February 2024 (trade 38) also reads +2.01%.** Harmless: credit 47.9%, the 400-point condor made +₹126.
- **July 2024 (trade 43) reads +2.05%** and is skipped; it made +₹1,937 at 400 points.
- **Just inside:** April 2021 (trade 4, +1.96%, 400-point, +₹2,469) and July 2023 (trade 31, +1.96%, 300-point,
  +₹2,328).
- **The data source decides these.** The readings use NSE's official close (average of the last 30 minutes). With
  Breeze's last-traded close trade 35 read +1.99% and trade 31 +2.11%, and the same rule showed ₹76,284 with a
  −₹9,752 drawdown. The forward test uses NSE's official close, so live decisions follow the same source.

**Credits that sit on the 160-point floor or the 180-point line**

- **June 2023 (trade 30) is in by 0.2 of a point:** credit 160.2 points (40.05%). It is the second-largest loss
  (−₹3,731, 300-point).
- **July 2023 (trade 31)** is in at 162 points (40.5%), +₹2,328.
- **September 2024 (trade 45) is out at 158.6 points (39.6%)**, a +₹859 winner. Its call-hedge price at 11:16
  looks like a bad print, which lowered the credit.
- **May 2025 (trade 53) is the closest 400-point trade:** 45.7%, +₹3,645 (+₹2,400 at 300 points).
- **Trades 22 (44.4%) and 55 (44.5%) fall just under 45%**, so they run at 300 points. Both lost, and the
  narrower hedge made the losses smaller (−₹3,654 instead of −₹4,744; −₹2,178 instead of −₹2,678).
- **In 2019–20 the floor does most of the work:** only 4 of 23 months pass, because 400 points was a much wider
  hedge when NIFTY was at 9,000–12,000 (credit 30–39% of width). Those years barely test the rule.

**What widening the 300-point limit from ±1.5% to ±2% changed**

- Six more trades, +₹4,382 in total: winners 51 (+₹3,900), 58 (+₹3,077), 31 (+₹2,328), 40 (+₹908); losers 22
  (−₹3,654) and 55 (−₹2,178). Same drawdown and same worst trade.
- Profit factor falls from 7.49 to 5.67 and the win rate from 80% to 78%.

**What the rule does not fix**

- **The worst trade, August 2026 (trade 67, −₹5,523), passes every test:** move −0.07%, credit 43.6%, flat market
  at entry. Nothing known at entry separates it. It is the drawdown.
- **Thresholds were chosen on this data.** Four numbers (2%, 45%, 40%, 60% target) and about six trades a year.
  Treat the backtest as an upper bound and expect less live.
- **Costs are approximate (about ₹250 per condor) and there is no slippage** in the figures. With 0.5 point per
  leg: ₹77,669; with 1 point: ₹69,609.
- **The 400-point condor needs more margin and has a bigger maximum loss** (about 219 points against 154).
- **The engine has no setting for this rule.** The figures combine the no-filter 300-point and 400-point runs.

## 1a. Key lessons – read before testing anything new

All figures: Monday 11:16 entry, ~30Δ sold legs, 18-DTE exit, 50% target, 100% stop, net of costs, Feb-2021 to
Sep-2026. Details and tables for each point are in §7.

**The three things to remember**

1. **Call side: once NIFTY closes above the bought call (the hedge), the trade is a loser.** 7 of 7 such trades
   ended in a loss (−₹32.9k); with the ±2.5% filter 4 of 4 (−₹18.0k). A 1% gap-up is the *early* warning – it came
   first in 5 of those 7. The other 2 (trades 30, 52) were slow rallies with no gap.
2. **Put side: no rule separates losers from winners.** After NIFTY closed below the sold put, 20 of 28 trades
   still ended in profit; below the bought put it was 8 of 16. Every put-side exit tested roughly doubled the
   drawdown. Falls usually bounce – leave the put side to the stop-loss and the time exit.
3. **400-pt hedges earn more with a bigger drawdown – same strategy, more risk.** With the ±2.5% filter:
   300-pt ₹66,052 / max DD −₹7,527; 400-pt ₹83,114 / −₹9,814 (worst case per condor ≈ 154 vs 219 points). The 1%
   gap-up exit helps both: 300-pt ₹68,023 / −₹5,523; 400-pt ₹88,148 / −₹6,976.

**Already tested – no need to repeat**

| Idea | Result |
|---|---|
| ±2.5% 10-day filter | **Adopted.** ₹47.3k / −₹11.9k → ₹66.1k / −₹7.5k. ±3% is next best; ±2.75% and ±4% worse. The up-move (call) side does the work; only 3 trades ever started after a > 2.5% fall |
| 10Δ sold legs + 500-pt hedges in the months the filter skips | **No.** 11 of 21 months runnable (far call hedge has no price in the rest): 6 stop-losses, −₹15.2k vs −₹9.2k for 30Δ on the same months |
| Skipped month: re-check the filter the next Monday and enter then (delayed entry) | **No.** 12 months: 5 profit / 7 loss, −₹23.0k (original entry −₹19.7k, skipping ₹0) |
| Exit at 21 DTE (the common online rule) instead of 18, with the filter | **No.** ₹52.8k vs ₹66.1k, same drawdown; 18 DTE already exits on the Friday ≈ 20 DTE for Thursday expiries |
| 40Δ sold legs with 200 or 300-pt hedges | **No.** With filter ₹43.9k (300-pt) / ₹23.8k (200-pt) vs ₹66.1k; the 50% target is never reached and the stop cannot trigger |
| Same rules on 2019–2020 (years not used to choose the rules) | **Loses.** With filter −₹7.6k on 15 trades, max DD −₹18.8k; no filter −₹34.1k. Plan for ≈₹19k drawdown per lot |
| Credit/width filter: trade only if credit ≥ 48% of the 300-pt width | **Promising, not adopted.** Alone: ₹40.3k / DD −₹9.4k (2021–26), +₹5.9k in 2019–20. With the 10-day filter: ₹40.3k / DD −₹4.0k, 26 trades. Threshold is sharp (46–47% no benefit) |
| Two-tier rule: credit ≥ 48% with 10-day move within ±2.5%, or credit < 48% only if within ±1% | **Discarded by the user 8-Oct-2026.** On paper 2019–26: 41 trades ₹70.8k / DD −₹5.5k, but fitted – the 1% limit is a knife edge (1.25% lets the Feb-2020 stop back in) |
| 400-pt hedges with ±2.5% AND credit ≥ 46% of width | **Lowest drawdown found, not adopted.** 19 trades ₹52.6k / DD −₹3.0k (2021–26); stable for credit 45–46.5% and move limit 2–3%. About 3 trades a year; 2019–20 barely tests it |
| Switch hedge width by credit: 400-pt when credit ≥ 42% of 400, else 300-pt (inside ±2.5%) | **Promising, not adopted.** 2021–26: ₹84.6k / DD −₹7.4k (400-pt profit, 300-pt drawdown). 2019–20 still loses (−₹3.6k / −₹16.5k) because thin months are traded; skipping them instead gives 2019–26 ₹85.3k / −₹7.0k |
| Early exit of losing trades (loss stop at day N, NIFTY-move exit), lower/stepped target, extra hedge on a breach | **No.** All worse or no gain on 400-pt: breaches usually revert before the exit; 7 of the 10 worst trades were still flat or in profit at day 10 |
| Credit spread in skipped months (put spread after a rise, call spread after a fall; own TP 50%, SL 100% or 200%) | **No.** 2021–26: −₹11.2k (SL 100%) / −₹18.5k (SL 200%); 2019–26 about break-even. Put spread after a rise worked in 2019–23, lost in 2024–26; call spread after a fall is the wrong side |
| "Option C" (first version, 10-Oct-2026): 400-pt when 10-day move ≤ ±2% and credit ≥ 45% of width, else 300-pt when move ≤ ±1.5%, else skip | **Superseded 11-Oct-2026 by §1b (one ±2% limit for both widths, 160-pt floor).** Figures on Breeze closes: 2021–26: 32 trades ₹78.9k / DD −₹5.5k vs current ₹66.1k / −₹7.5k; 2019–26 ₹78.7k / −₹13.0k vs ₹58.5k / −₹18.8k. Three thresholds fitted on this data |
| 1% gap-up exit at 15:16 | **Helps** (optional, off by default). Gap-*down* exits are harmful. 1.25%/1.5% give ≈ same profit, keep more of 2024–26 (+₹3k) but lose the drawdown cut (−₹7.2k, trade 35) |
| Exit when NIFTY closes above the bought call | Small help alone; adds nothing once the gap-up exit is on |
| Exit day | 18–20 DTE best; 15–17 and 21+ worse |
| Stop-loss 50–80%, target 40–60% | All worse than 100% / 50% |
| Hedge width 200 / 300 / 400, mixed call/put widths | Same profit ÷ drawdown (≈ 8–9); mixed widths have the worst drawdown |
| 25-delta call | Mixed; thin strikes; not adopted |
| VIX filters, 5/20-day moves, 50/200-day averages, range, credit size | No reliable signal |
| Election / Budget / US-election filters | Elections: judgement call only. Budget months were all winners – never skip them |
| Shift strikes with the trend, close only the tested side, lock in profit | All worse or no drawdown benefit |
| Monthly iron fly (ATM sold, 1,000 / 700-pt hedges), every month, 2% target and stop | **No.** −₹10.2k / −₹14.4k (2021–26): 2% is daily noise. Wide or no target/stop, Monday: ₹126k / DD −₹30k (1,000 pts), ₹64k / −₹16k (700 pts), both lose in 2019–20. Monday beats Friday 15:16. With the ±2% 10-day filter the 700-pt Monday fly made ₹108k / DD −₹7.6k vs the condor rule's ₹90.7k / −₹5.5k in the same 37 months (2019–20 DD −₹26.7k); VIX level adds nothing; best exit = target 20% of the net credit, no stop (₹115k / −₹6.8k; every credit stop hurt); time exit at 11 or 4 DTE worse (drawdown ×2, 2019–20 negative) – keep 18 – see `strategies/iron_fly/README.md` |
| Entry day | Monday 11:16 best. Wednesday much worse. Previous-Friday 15:16 roll ≈ Monday only with the filter on live NIFTY, and it does not work with the gap-up exit |
| Collateral overlay (Liquidcase + index fund) and benchmarks (18-Nov-2026) | Rulebook ≈ 11%/yr vs bond 8.06%; plan with pledged collateral 17.3%/yr but DD −6.9% (index fund); liquid-only −3.75%. Trend-timed Nifty (200-DMA) lost to buy-and-hold. See §7 |
| Double calendar instead of the condor in the condor months (11-Dec-2026; all 37 months 2021–26) | **No – the DC's drawdown is far higher there.** IC ₹90.7k / closed DD −₹5.5k / daily-marked −₹8.0k / worst −₹5.5k vs DC ₹16.6k / −₹22.4k / −₹25.5k / worst −₹12.0k (15 losers vs 8; Sep-2026 DC −₹9.4k vs IC −₹5.5k). The DC's clean record in rule C (19 of 19 won) comes from the months it is used in (condor skipped, VIX ≥ 15); in calm months it loses on falls and on IV drops. Far-month entry prices are often hours old (18 of 37 DC entries) – re-priced at real trades DC ₹30.1k / −₹16.9k, same verdict. `strategies/double_calendar/analysis/ic_vs_dc_in_ic_months.py` |
| Double calendar only when India VIX is rising (user idea, 11-Dec-2026; DC in every month 2021–26, VIX close before entry vs 10 trading days earlier) | **VIX rising gives positive results in DC trades (user note, 13-Dec-2026); it does not beat the condor or the rulebook.** DC every month ₹38.7k / DD −₹24.9k → VIX rising 10 days 21 trades ₹65.8k / closed DD −₹4.7k / daily-marked −₹14.3k (2019–20: 5 tr +₹11.7k); VIX falling months lose −₹27k. But the drawdown cut rests on one trade (Mar-2026: VIX up over 5 days, down over 10) – lookbacks of 3–8 and 20 days keep the −₹18.6k loss; condor rule ₹90.7k / −₹5.5k / daily −₹8.0k. Inside the rulebook every 'VIX rising' version is ≤ the adopted ₹1,53,665 / −₹5,523. Logged in the forward test as journal column `vix_chg10d_pct` (not a rule). `strategies/double_calendar/analysis/dc_filter_study.py` |

---

## 2. Project structure

Reorganised 11-Nov-2026 so that more strategies can live in one repository: code every strategy needs is in
`shared/`, each strategy has its own folder under `strategies/` (rules, engine, entry scripts, analysis), and its
own data and report folders: `data/<strategy>/` and `output/<strategy>/`. Market data every strategy uses (the 1-minute
candle cache, index daily closes, the trading calendar) is in `data/shared/`, so a contract is never downloaded twice.

```
nifty-iron-condor-backtest/
├── README.md, CLAUDE.md, requirements.txt, .env.example, .gitignore
├── shared/                         # used by every strategy
│   ├── config.py                   # index table, folders, calendar & holidays, lot sizes, entry/check times,
│   │                               #   price rules, Breeze limits, costs
│   ├── breeze_client.py            # login (reads .env)
│   ├── breeze_data.py              # rate-limited API wrapper, trading calendar, index daily OHLC, candle fetch
│   ├── calendar.py                 # contracts, trading days, lot sizes, time-exit day, index moves, cache paths
│   ├── pricing.py                  # price at a minute (EXACT / FFILL / STALE / AFTER), trading costs
│   ├── spread_sim.py               # simulator for any 2–4 leg structure (target / stop / time exit)
│   ├── nse_index.py                # NSE official daily closes (NIFTY, BANKNIFTY, India VIX)
│   └── scripts/
│       ├── login_url.py            # prints today's Breeze login URL
│       └── fetch_index_nse.py      # official daily closes from NSE's website
├── strategies/
│   ├── iron_condor/                # the NIFTY iron condor (+ put credit spread rulebook)
│   │   ├── config.py               # condor rules, forward-test rule set (FWD_*), strike sets, fallback, paths
│   │   ├── common.py, engine.py, downloader.py, export.py, fallback.py, strikes.py, tradeset.py, probe.py, cli.py
│   │   ├── scripts/                # entry points: backtest, download, select_strikes, export_prices, make_trades, probe
│   │   └── analysis/               # research scripts: put-spread detail, rulebook simulator, second entry, downloads
│   └── batman/                     # Batman (unhedged ratio spreads): config, common, strikes, downloader, engine
│       └── scripts/                # select_strikes, download, backtest (see strategies/batman/README.md)
├── data/
│   ├── shared/                     # NOT committed: market data every strategy uses
│   │   ├── cache/                  #   1-minute option and spot candles, one CSV per contract per day
│   │   └── nifty_daily.csv, india_vix_daily.csv, banknifty_daily.csv, nifty_trading_days.csv
│   ├── iron_condor/
│   │   ├── reference/              # committed: StockMock exports, trade/leg lists (ic_reference_*, ic_trades_<set>)
│   │   └── strike_sets/            # strikes chosen by select_strikes.py
│   └── batman/reference/
├── output/                         # NOT committed: one folder per strategy – output/iron_condor/, output/batman/
├── docs/                           # summary_page.html (the published summary page), stockmock_validation.xlsx
├── .claude/skills/nifty-ic-forward-test/   # the condor forward-test skill (ic_tools.py)
└── tests/                          # smoke_test.py + fake_breeze (offline, no API)
```

Every entry script is run from the repository root, e.g. `python strategies/iron_condor/scripts/backtest.py`.
Paths in older notes (§7) were updated to this layout; `ic/` became `strategies/iron_condor/` (shared parts
in `shared/`), `data/reference/` became `data/iron_condor/reference/`, `output/` reports are in `output/iron_condor/`,
and the research scripts that lived in the git-ignored `output/scripts/` are now in `strategies/iron_condor/analysis/`.

---

## 3. Setup (one time)

### 3.1 Prerequisites
- Python 3.9 or newer (`python3 --version`)
- An ICICI Direct trading account with a Breeze API app (free)

### 3.2 Get the code and create a virtual environment

On macOS with Homebrew Python, `pip install` outside a virtual environment fails with
`externally-managed-environment` – always use the venv.

```bash
cd nifty-iron-condor-backtest
python3 -m venv .venv
source .venv/bin/activate          # prompt now starts with (.venv)
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Every new Terminal window: `cd` into the project and run `source .venv/bin/activate` again.

### 3.3 Create the Breeze API key
1. Go to https://api.icicidirect.com/apiuser/home and log in with your ICICI Direct credentials.
2. Register an app: any name, redirect URL `http://127.0.0.1`, and your public IP as the static IP
   (only order placement is IP-restricted; this project only reads historical data).
3. Open **View Apps** and note the **API key** and **Secret key**.

### 3.4 Create the `.env` file

```bash
cp .env.example .env
```

Edit `.env`:

```
BREEZE_API_KEY=your_api_key
BREEZE_API_SECRET=your_secret_key
BREEZE_SESSION=                 # filled daily, see section 4
```

`.env` is in `.gitignore` – never commit it and never paste its contents anywhere.

---

## 4. Daily login (session token)

Breeze requires a new session token every day (valid until midnight / 24 hours).

```bash
python shared/scripts/login_url.py
```

1. Open the printed URL, log in (user ID, password, OTP/TOTP).
2. The browser is redirected to something like `http://127.0.0.1/?apisession=12345678`
   ("can't connect" is normal).
3. Copy the number after `apisession=` into `BREEZE_SESSION` in `.env`.

If `BREEZE_SESSION` is empty, the scripts ask for it when they start.

---

## 5. Commands

Run every command from the project folder with the virtual environment active
(`source .venv/bin/activate`).

### 5.0 Command reference

| Command | What it does | Breeze API? | Output |
|---|---|---|---|
| `python tests/smoke_test.py` | Offline end-to-end test with a fake Breeze client (run after any code change) | No | console, temp folder |
| `python shared/scripts/login_url.py` | Prints today's Breeze login URL | No | console |
| `python strategies/iron_condor/scripts/probe.py [--trades 9 67] [--all]` | Checks that Breeze has the data and prices match StockMock | Yes (~64 calls) | `output/iron_condor/probe/` |
| `python strategies/iron_condor/scripts/download.py --index` | NIFTY and India VIX daily prices from Breeze – only fills days the files lack; the official closes come from `fetch_index_nse.py` (§5.3a) | Yes (a few calls) | `data/shared/nifty_daily.csv`, `data/shared/india_vix_daily.csv` |
| `python strategies/iron_condor/scripts/download.py [--trades ...]` | 1-minute candles for every leg, plus fallback strikes; restart-safe | Yes (~3,500 calls first time) | `data/shared/cache/` |
| `python strategies/iron_condor/scripts/backtest.py` | Replays all trades with the current rules | No | `output/iron_condor/IC_backtest_report.xlsx` |
| `python strategies/iron_condor/scripts/backtest.py --trades 1 9 23 --out output/iron_condor/x.xlsx` | Selected trades / separate report file | No | the `--out` file |
| `python strategies/iron_condor/scripts/export_prices.py [--trades ...] [--out file]` | Daily price of every leg of every trade, entry to exit (11:16 entry, 15:16 checks, day OHLC), incl. filter-skipped months | No | `output/iron_condor/IC_leg_prices.xlsx` |
| `python shared/scripts/fetch_index_nse.py --from 2026-09-01 --to 2026-10-09 [--replace]` | **Source of the NIFTY close used by the filter:** NSE's official daily closes for NIFTY and India VIX, merged into the daily files and the calendar (`--replace` overwrites days already there) | No (NSE website) | `data/shared/nifty_daily.csv`, `data/shared/india_vix_daily.csv` |
| `python strategies/iron_condor/scripts/make_trades.py --from 2019-01 --to 2020-12 --name 2019_2020` | Generate monthly trades for years without StockMock data (§5.3d) | No | `data/iron_condor/reference/ic_trades_<name>.csv`, `ic_legs_<name>.csv` |
| `python strategies/iron_condor/scripts/select_strikes.py --ce-delta 0.25 --name ce25` | Experiment: choose sold strikes by delta | Yes | `data/iron_condor/strike_sets/` |
| `python strategies/iron_condor/scripts/select_strikes.py --ce-delta 0.10 --pe-delta 0.10 --around 3 --step 100 --name d10` | Same, searching around a Black-Scholes estimate of the strike (few calls; for deltas far from 30) | Yes | `data/iron_condor/strike_sets/` |
| `python strategies/iron_condor/scripts/download.py --strike-set d10 --hedge 500 [--dry-run]` | Candles for a variant: sold strikes from a strike set, hedges N points out. `--dry-run` only counts the calls (no login) | Yes (no with `--dry-run`) | `data/shared/cache/` |
| `python strategies/iron_condor/scripts/backtest.py --strike-set d10 --hedge 500 [--filter off]` | Backtest a variant; report gets its own name | No | `output/iron_condor/IC_backtest_d10_h500[_nofilter].xlsx` |

### 5.0a Settings you can change per run (environment variables)

Put them in front of a command, e.g. `IC_TREND_FILTER=off python strategies/iron_condor/scripts/backtest.py --out output/iron_condor/nofilter.xlsx`.
Permanent changes go in `strategies/iron_condor/config.py` (condor rules) or `shared/config.py` (index, lot sizes, holidays, costs, entry/check times).

| Variable | Default | Effect |
|---|---|---|
| `IC_TREND_FILTER` | `2.5` | 10-day move limit in %; `off` disables the entry filter |
| `IC_HEDGE_WIDTH` | `300` | points between sold and bought strikes (200, 300 and 400 are downloaded) |
| `IC_HEDGE_WIDTH_CE`, `IC_HEDGE_WIDTH_PE` | = `IC_HEDGE_WIDTH` | different call / put hedge widths (e.g. CE 300, PE 400) |
| `IC_FALLBACK` | on | `off` disables the fallback strikes |
| `IC_GAP_UP_EXIT` | `off` | e.g. `1.0`: exit at 15:16 on a day NIFTY opens ≥ 1% above the previous close |
| `IC_CE_BREACH_EXIT` | `off` | `hedge` (or points above the sold call, e.g. `300`): exit at 15:16 on a day NIFTY closes at/above that level |
| `IC_STRIKE_SET` | – | use strikes from `data/iron_condor/strike_sets/strikes_<name>.csv` (select_strikes.py) |
| `IC_ENTRY_SHIFT` | `0` | experiment: shift the entry N calendar days from StockMock's Monday (2 = Wednesday, −3 = previous Friday; holidays move forward / back). Use with a strike set chosen on that day |
| `IC_ENTRY_TIME` | `11:16` | entry time, e.g. `15:16` for the Friday roll test (exit old and enter new at the same check) |
| `IC_EXIT_DTE` | `18` | time exit N calendar days before expiry (same as `--exit-dte N`) |
| `IC_TP` | `50` | profit target in % of credit, e.g. `40` (same as `--tp 40`) |
| `IC_INDEX` | `NIFTY` | index to work on: `NIFTY` or `BANKNIFTY` (same as `--symbol banknifty`); see §5.3e |
| `IC_DATA_DIR`, `IC_OUTPUT_DIR`, `IC_REF_DIR` | `data/`, `output/` (reports go to `output/<strategy>/`), `data/iron_condor/reference/` | alternative folders (used by the smoke test) |
| `IC_PAUSE_SEC` | `0.65` | pause between API calls (stays under 100 calls/min) |


### 5.1 Check that Breeze has the data (probe)
Fast check (~64 API calls) on a sample of 8 trades across 2021–2026: coverage, price match with
StockMock, and which candle label matches best.

```bash
python strategies/iron_condor/scripts/probe.py                                   # default sample
python strategies/iron_condor/scripts/probe.py --trades 9 67                     # specific trades
python strategies/iron_condor/scripts/probe.py --trades 67 --exit-override 67=2026-09-11   # test a different exit date
python strategies/iron_condor/scripts/probe.py --all                             # every trade (~536 calls)
```
Results: console summary + `output/iron_condor/probe/probe_results.csv` (raw responses in `output/iron_condor/probe/raw/`).

### 5.2 Download the data (first run)
```bash
python strategies/iron_condor/scripts/download.py
```
- Builds the NSE trading calendar from NIFTY daily candles.
- Downloads 1-minute candles for all 4 legs of all 67 trades, for every trading day from entry to
  the latest possible exit, plus the fallback strikes for legs with no price at entry
  (~3,500 API calls, 2 trading days per call, ~40 minutes).
- Run `python shared/scripts/fetch_index_nse.py` as well (section 5.3a) – the backtest needs NIFTY's official daily
  closes for the trend filter.
- Breeze allows 5,000 calls/day; the script stops at 4,800 to keep a margin.

### 5.3 Resume an interrupted download
Just run it again (with today's session token if the day changed):
```bash
python strategies/iron_condor/scripts/download.py
```
Already-downloaded contract-days are skipped. It also fetches the fallback strikes for trades with a
leg that has no usable entry price (entry day of the candidates first, then the chosen strikes).
Failed chunks are listed in
`output/iron_condor/download_errors.csv` and retried automatically on the next run.

### 5.3a NIFTY and India VIX daily prices (needed by the trend filter)
The filter uses **NSE's official closes** (the last-30-minute average NSE publishes as the day's close):
```bash
python shared/scripts/fetch_index_nse.py --from 2026-09-01 --to 2026-10-09 --replace    # NSE website, no login
```
`python strategies/iron_condor/scripts/download.py --index` (Breeze) only fills days the file does not have yet. Breeze's daily "close" is
the last traded index value, which differed from the official close by about 6 points on average and up to
245 points on single days in 2020–2024 (identical from 2025). Since 11-Oct-2026 the whole file holds NSE's
official values, the same source the forward-test skill reads, so backtest and live readings agree.
**Where each NIFTY number comes from**

| Number | Used for | Source | When it is available |
|---|---|---|---|
| NIFTY daily close (official) | 10-day move in the backtest (`data/shared/nifty_daily.csv`) | NSE daily index file `archives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv`, row "Nifty 50", column "Closing Index Value" – `fetch_index_nse.py` | Evening of each trading day |
| NIFTY daily close (official) | 10-day move in the forward test (`ic_tools.py filter`, `strikes`), previous close for the gap-up log (`check`) | The same NSE file, read live for the last 11 sessions | Evening of each trading day |
| NIFTY daily open | Gap-up reading in the backtest | Same NSE file, "Open Index Value" | Same |
| India VIX daily | Studies only (not in the rules) | Same NSE file, row "India VIX" | Same |
| NIFTY spot at 11:16 | Delta of the strikes in `select_strikes.py` | Breeze 1-minute candles | Needs a Breeze session |
| Option prices at 11:16 / 15:16 | Every trade's entry, daily check and exit in the backtest | Breeze 1-minute candles | Needs a Breeze session |
| Live option chain | `ic_tools.py strikes` in the forward test | NSE website option chain (lags a few minutes) | Market hours |

- The official close is NSE's average over the last 30 minutes of the session; it is the figure quoted as "the close".
  It is **not** the last traded value, which is what Breeze's daily candle gives.
- The 10-day move for an entry day uses the official close of the previous trading day and the official close 10
  trading days before that. Special sessions (Diwali Muhurat, a Budget-day Saturday/Sunday) count as trading days.
- If NSE's site cannot be reached, the forward-test `filter` falls back to `data/shared/nifty_daily.csv` and prints a warning.

The older Breeze command, kept for the days NSE's site cannot be reached:
```bash
python strategies/iron_condor/scripts/download.py --index
```
A handful of API calls. Adds any days missing from `data/shared/nifty_daily.csv` and `data/shared/india_vix_daily.csv`
(`config.INDEX_DAILY`); it never overwrites a day that is already there. To extend the files before
backtesting new months, use `fetch_index_nse.py` so the new days carry the official close.

### 5.3b Delta-based strikes (e.g. a 25-delta call)
```bash
python strategies/iron_condor/scripts/select_strikes.py --ce-delta 0.25 --name ce25      # API: NIFTY spot + candidate strikes on entry days
IC_STRIKE_SET=ce25 python strategies/iron_condor/scripts/download.py                      # API: full candles for the new strikes
IC_STRIKE_SET=ce25 python strategies/iron_condor/scripts/backtest.py --out output/iron_condor/IC_backtest_ce25.xlsx
```
`select_strikes.py` computes each candidate's Black-Scholes delta at 11:16 (NIFTY spot at that minute,
implied volatility from the option's own price, `RISK_FREE_RATE`, `DIV_YIELD`) and saves the strike
closest to the target in `data/iron_condor/strike_sets/strikes_<name>.csv` (plus every candidate in
`output/iron_condor/strike_selection_<name>.csv`). `--pe-delta` works the same way for puts.
`--trend-shift --with-delta 0.20 [--against-delta 0.35]` picks strikes only for the months beyond the
trend-filter limit: the leg on the trend side (CE after a rise, PE after a fall) at `--with-delta`, the
other leg at `--against-delta` (unchanged if omitted). `--range`/`--closer` widen the strike search;
`--dry-run` only counts the API calls; `--append` updates only the given `--trades` in an existing strike set. Experiment only – the adopted rule still skips these months. Hedges follow the new
sold strikes (`HEDGE_WIDTH`). Trades with no price at entry keep StockMock's strike (listed at the end).

### 5.3c Testing a variant: any sold delta, any hedge width
Three steps – choose the sold strikes, download their candles, backtest. The variant options work on
`download.py`, `backtest.py` and `export_prices.py` and need no environment variables:

| Option | Meaning | Same as |
|---|---|---|
| `--strike-set NAME` | sold strikes from `data/iron_condor/strike_sets/strikes_NAME.csv` | `IC_STRIKE_SET` |
| `--hedge N` | bought legs N points beyond the sold legs (200, 300, 400, 500 …) | `IC_HEDGE_WIDTH` |
| `--filter off` / `--filter 3` | switch the 10-day filter off or change its limit | `IC_TREND_FILTER` |
| `--entry-shift D` | enter D calendar days after the reference entry (next trading day if a holiday); also on `select_strikes.py`, so the strikes are chosen on that day | `IC_ENTRY_SHIFT` |

```bash
# 1. sold strikes at 10 delta (API, entry-day candles only)
python strategies/iron_condor/scripts/select_strikes.py --ce-delta 0.10 --pe-delta 0.10 --around 3 --step 100 --name d10 --dry-run
python strategies/iron_condor/scripts/select_strikes.py --ce-delta 0.10 --pe-delta 0.10 --around 3 --step 100 --name d10
# 2. candles for those strikes with 500-point hedges (API)
python strategies/iron_condor/scripts/download.py --strike-set d10 --hedge 500 --dry-run
python strategies/iron_condor/scripts/download.py --strike-set d10 --hedge 500
# 3. backtest (offline) -> output/iron_condor/IC_backtest_d10_h500_nofilter.xlsx
python strategies/iron_condor/scripts/backtest.py --strike-set d10 --hedge 500 --filter off
```
- `--around N` searches N strikes each side of a Black-Scholes estimate of the target-delta strike (from the
  entry spot and the implied volatility of StockMock's sold strike, both already cached) and extends the
  window up to 4 times if the target is outside it. For 10 delta this needs about 750 calls for all trades
  instead of about 4,100 with `--range 2000`. `--step 100` restricts the candidates to 100-point strikes,
  which are the liquid ones far from the money.
- One strike set serves several hedge widths: run steps 2–3 again with another `--hedge`.
- `--trades ...` limits every step to some trades (e.g. only the months the filter skips).
- Without `--out`, a variant report is named `IC_backtest_<set>_h<width>[_nofilter].xlsx`, so the main
  report is never overwritten. All other rules (11:16 entry, 15:16 check, TP 50%, SL 100%, 18 DTE) stay.

### 5.3d Testing other years (a generated trade set)
The reference trades start in Jan-2021 (StockMock). For earlier years the trades are generated with the same
pattern – one condor per monthly expiry, entered on the Monday six weeks before it – and the strikes are
picked from Breeze prices:

```bash
# 1. NIFTY + India VIX daily history from NSE's website (no login) -> filter, calendar, starting strikes
python shared/scripts/fetch_index_nse.py --from 2018-11-01 --to 2020-08-14
# 2. the trades: entry months Jan-2019 .. Dec-2020 -> data/iron_condor/reference/ic_trades_2019_2020.csv (+ legs)
python strategies/iron_condor/scripts/make_trades.py --from 2019-01 --to 2020-12 --name 2019_2020
# 3. ~30-delta sold strikes at 11:16 on each entry day (API)
python strategies/iron_condor/scripts/select_strikes.py --trade-set 2019_2020 --ce-delta 0.30 --pe-delta 0.30 --around 4 --name d30_2019_2020
# 4. candles (API), then the backtest (offline)
python strategies/iron_condor/scripts/download.py --trade-set 2019_2020 --strike-set d30_2019_2020 --dry-run
python strategies/iron_condor/scripts/download.py --trade-set 2019_2020 --strike-set d30_2019_2020
python strategies/iron_condor/scripts/backtest.py --trade-set 2019_2020 --strike-set d30_2019_2020
```
- `--trade-set NAME` (= `IC_TRADE_SET`) works on every script; the report is named
  `IC_backtest_<trade set>_<strike set>_h<width>.xlsx`. Trade id = YYMM of the entry month (1901 = Jan-2019).
- A generated set has no StockMock prices, so there is no reconciliation (status `NO REFERENCE`) and no
  StockMock fallback price at entry.
- `make_trades.py` was checked against the reference trades: it reproduces all 66 entry and expiry dates.
- `--entry-weeks N` enters on the Monday N weeks before the expiry week (default 6 = 43–45 DTE; 7 = 50–52 DTE);
  `--entry-dte N` enters exactly N calendar days before expiry. Example (entry one week earlier, exit at 25 DTE, 40% target):
  `make_trades.py --from 2021-01 --to 2026-08 --entry-weeks 7 --name w7`, then `select_strikes.py --trade-set w7 ...`,
  `download.py --trade-set w7 --strike-set d30_w7 --hedge 400 --exit-dte 25` and `backtest.py ... --exit-dte 25 --tp 40`.
- `fetch_index_nse.py` only adds days that are missing (use `--replace` to overwrite) and also extends the
  trading calendar. `download.py --index` now merges too, so it no longer drops earlier history.
- Lot size for expiries up to Jun-2021 is 75 (`LOT_SIZES`; NSE circular FAOP47854).

### 5.3e Another index: BANKNIFTY (added 11-Oct-2026)

The same engine and the same rules run on a second index. Add `--symbol banknifty` to any script (or set
`IC_INDEX=BANKNIFTY`). Without it everything works on NIFTY exactly as before – the NIFTY reports were compared
before and after the change and are identical.

**What is separate per index** (table `INDEXES` in `shared/config.py`):

| Item | NIFTY | BANKNIFTY |
|---|---|---|
| Breeze stock code | `NIFTY` | `CNXBAN` (confirmed by the probe, 11-Oct-2026) |
| Strike spacing | 50 | 100 |
| Default hedge width | 300 | 500 (the StockMock BANKNIFTY run) |
| Fallback strike shifts | −50, +50, −100, +100; hedge +50, +100 | −100, +100, −200, +200; hedge +100, +200 |
| Lot size by expiry | as before | 25 → 15 (from the Jul-2023 expiry) → 30 (Feb-2025) → 35 (Jul-2025) → 30 (Jan-2026) |
| Monthly expiry day (`make_trades.py` only) | Thursday, Tuesday from Sep-2025 | Thursday; Wednesday Mar–Dec 2024; Thursday; Tuesday from Sep-2025 (matches the report) |
| Reference trades | `data/iron_condor/reference/ic_reference_trades.csv`, `ic_reference_legs.csv` | `data/iron_condor/reference/banknifty_ic_reference_trades.csv`, `banknifty_ic_reference_legs.csv` |
| Generated trade sets | `ic_trades_<name>.csv` | `banknifty_ic_trades_<name>.csv` |
| Strike sets | `data/iron_condor/strike_sets/strikes_<name>.csv` | `data/iron_condor/strike_sets/banknifty/strikes_<name>.csv` |
| Candle cache | `data/shared/cache/NIFTY_<expiry>_<strike>` | `data/shared/cache/BANKNIFTY_<expiry>_<strike>` |
| Daily closes for the 10-day filter | `data/shared/nifty_daily.csv` | `data/shared/banknifty_daily.csv` (BANKNIFTY's own move) |
| Reports | `output/iron_condor/IC_backtest_report.xlsx` | `output/iron_condor/BANKNIFTY_IC_backtest_report.xlsx` (variants: `BANKNIFTY_IC_backtest_<set>_h<width>…`) |

**What is shared:** entry 11:16, one check at 15:16, stop 100% / target 50% of credit, 18-DTE time exit, the ±2.5%
10-day filter (measured on BANKNIFTY's own closes), the trading-day calendar, the Muhurat days and the cost model.
The forward-test rule set of §1b (`FWD_*`) and the Claude skill are NIFTY only.

```bash
python shared/scripts/fetch_index_nse.py --from 2018-10-01 --to 2026-10-09      # official closes: NIFTY, India VIX and BANKNIFTY (no login)
python strategies/iron_condor/scripts/probe.py --symbol banknifty --trades 1 2 3                # API: does Breeze have the option data? (needs the reference files)
python strategies/iron_condor/scripts/download.py --symbol banknifty --dry-run                  # count the calls first
python strategies/iron_condor/scripts/download.py --symbol banknifty                            # API
python strategies/iron_condor/scripts/backtest.py --symbol banknifty                            # offline -> output/iron_condor/BANKNIFTY_IC_backtest_report.xlsx
python strategies/iron_condor/scripts/backtest.py --symbol banknifty --hedge 900 --filter off   # variants work the same way
# without a StockMock report: generated trades + delta-picked strikes, as in section 5.3d
python strategies/iron_condor/scripts/make_trades.py --symbol banknifty --from 2021-01 --to 2026-08 --name bn
python strategies/iron_condor/scripts/select_strikes.py --symbol banknifty --trade-set bn --ce-delta 0.30 --pe-delta 0.30 --around 4 --name d30_bn
```

**StockMock BANKNIFTY report** (`data/iron_condor/reference/Banknifty IC backtesting_StockMock.xlsx`, validated 11-Oct-2026;
the two `banknifty_ic_reference_*.csv` files are built from it):

- 67 trades × 4 legs, the same 67 months as the NIFTY reference; entries 11:16, exits 15:16; leg P&L adds up to
  every trade's P&L. Overall ₹25,894 before costs, largest loss −₹10,836 (trade 62), 41 winners / 26 losers.
- Rules: ~30-delta sold strikes, hedges 500 points out, target 50%, time exit at 18 DTE. 58 time exits, 5 targets
  (6, 29, 39, 49, 54), 1 trade beyond −100% on the time-exit day (62, −154% of credit).
- Entry dates equal NIFTY's except trade 42 (18-Jun-2024 instead of 10-Jun: BANKNIFTY's expiry was Wed 31-Jul).
- **Three exits are one trading day before the 18-DTE day** – trades 24 (5-Jan-2023), 41 (6-Jun-2024), 42
  (11-Jul-2024). Marked `MANUAL`, so the engine's different exit day is an expected mismatch.
- **Two trades have hedges wider than 500 points** – 58 (call 600) and 61 (call and put 600). The engine moves
  them to 500 (fallback rule if a strike has no price).
- **Lot size differs for two trades** – StockMock used 25 for the Jul-2023 and Aug-2023 expiries (trades 30, 31);
  NSE's circular made it 15 from the July-2023 expiry. The engine uses 15; at those lots the StockMock total is
  ₹24,690.
- No trade for the April-2026 expiry, as in the NIFTY reference.

Probe 11-Oct-2026 (8 trades, 64 checks): Breeze returned data for all 64, every year 2021–2026; the engine's price
rule (exact minute, else last traded price) is within 2% of StockMock on 59 of 64. 13 checks had no candle at the
exact minute – BANKNIFTY monthly options six weeks out trade thinly in 2021–22 (trade 9: sold call last traded 41
minutes before 11:16).

**First BANKNIFTY backtest (11-Oct-2026; data downloaded, 0 trades without data;
`output/iron_condor/BANKNIFTY_IC_backtest_report.xlsx`, no-filter run `BANKNIFTY_IC_backtest_sm_h500_nofilter.xlsx`).**
Same rules as NIFTY: 30-delta, 500-point hedges, target 50%, stop 100%, 18-DTE exit, 1 lot.

| | Trades | Gross | Net of costs | Max drawdown (net) | Worst trade (net) | Win rate | Profit factor (net) |
|---|---|---|---|---|---|---|---|
| No filter | 67 | ₹26,060 | ₹8,291 | −₹12,043 | −₹8,866 | 57% | 1.13 |
| ±2.5% 10-day filter (BANKNIFTY's own move) | 37 | ₹21,185 | ₹11,709 | −₹12,256 | −₹5,024 | 57% | 1.39 |
| ±2% | 28 | ₹28,456 | ₹21,373 | −₹9,774 | −₹5,024 | 64% | 2.15 |
| ±1.5% | 20 | ₹31,131 | ₹26,124 | −₹6,439 | −₹5,024 | 80% | 3.84 |
| ±3% | 46 | ₹16,760 | ₹4,806 | −₹15,892 | −₹5,024 | 52% | 1.12 |

- **Engine vs StockMock (67 trades, no filter):** gross ₹26,060 against ₹24,690; 36 trades within 3 points, 55 within
  10, 60 within 20; same exit day and reason on 61. Differences: the three manual exits (24, 41, 42), trade 61
  (StockMock's hedges were 600 points), and the two stop-losses below.
- **Costs take most of the profit:** about ₹265 per condor against an average gross profit of ₹389 – ₹17,769 of
  the ₹26,060. BANKNIFTY's lot is small (15–35) while premiums are large, so the rupee profit per trade is small.
- **The stop and the target hardly ever act.** The credit averages 262 points = 52% of the 500-point width, so the
  largest possible loss (238 points) is about 93% of the credit: a stop at 100% of credit cannot be reached in 45
  of 67 trades. Only 6 trades reached the 50% target. Nearly every trade is a time exit.
- **Both engine stop-losses are bad prints, not real stops.** Trade 37 (29-Jan-2024) and trade 62 (9-Mar-2026)
  show the condor worth 557 and 517 points – more than the 500-point width, which is impossible. Deep
  in-the-money puts trade rarely and the two legs' last prices are from different moments. StockMock's own −361
  points for trade 62 is beyond the maximum loss for the same reason. With trade 37 held to its time exit as in
  StockMock: no filter ₹11,423 net; ±2.5% ₹14,841 net, drawdown −₹9,124. The NIFTY runs have no such day.
- **The filter skips far more months than on NIFTY** (30 of 67 at ±2.5%, against 21) because BANKNIFTY moves more.
  Tighter limits look better (±1.5%: 20 trades), but that is three or four trades a year, chosen after seeing the data.
- **Thin data in 2021–22:** 432 of the 487 non-exact prices are in those two years (83 older than 15 minutes).
- Compared with NIFTY on the same months (300-point, ±2.5%: ₹66,052 net, drawdown −₹7,527), BANKNIFTY with these
  rules earns about a fifth for a larger drawdown.
- **1,000-point hedges (12-Oct-2026) – the wider hedge does lift profit.** n / gross / net / net DD /
  worst / PF): data usable – 62 of 67 ran (2, 4, 24, 57, 66 no hedge price), 9 on fallback strikes, 0 days with value > width, credit 1.76× the
  500-pt credit (2 odd: 40 at 1.13×, 64 at 2.28×). No filter 62 / ₹48,358 / ₹32,471 / −₹18,505 / −₹14,421 (trade 62) / 1.35; ±3% 42 / ₹23,237 net /
  −₹21,610; ±2.5% 34 / ₹44,008 / ₹35,593 / −₹13,944 / −₹7,025 / 1.93; ±2% 26 / ₹51,983 / ₹45,623 / −₹10,171 / −₹6,746 / 2.86; ±1.5% 19 / ₹52,204 net /
  −₹3,993 / PF 7.10. Same 62 trades at 500-pt: ₹5,928 net → the wider hedge DOES lift profit (user's idea confirmed; 1,000 better on 42 of 62).
  Why: credit 457 pts = 46% of width (500-pt: 52%), so stop and target work again – 8 targets, 3 real stops at −105% (35, 48, 62);
  costs ≈ ₹256/condor are now 33% of gross instead of 68%. Cost of it: losses double (62 −₹8.9k → −₹14.4k; 48, 19, 35, 51, 16 each −₹3.5k →
  ≈ −₹7k), max loss/condor 543 pts ≈ ₹16.3k at lot 30. By year ±2.5%: 2021 +8.6k, 2022 −8.8k, 2023 +14.1k, 2024 +3.2k, 2025 +10.8k, 2026 +7.7k.
  0.5-pt slip ±2.5% ₹32,473. Versus NIFTY 300-pt ±2.5% (₹66,052 / −₹7,527): about half the profit with nearly twice the drawdown; 174+170
  of the 418 non-exact prices are 2021–22. ±1.5%/±2% look best but were picked after seeing the data (3–4 trades a year). Not adopted.
- **Not an alternative for NIFTY's skipped months (12-Oct-2026).** The two filters pick mostly the same months: 10-day
  moves correlate 0.81; at ±2.5% NIFTY passes 45 of 67, BANKNIFTY 36, both 32, NIFTY only 13, BANKNIFTY only 4 (23, 24, 33, 52), neither 17
  (at ±2%: 37 / 27 / both 21 / NIFTY only 16 / BANKNIFTY only 6). The 3 BANKNIFTY-only months with data made −₹3,483 at 1,000-pt (52 −₹3,401).
  Months the finalised NIFTY rule skips but BANKNIFTY ±2.5% passes: 11 tr −₹2,212. Trade P&L correlation NIFTY 300-pt vs BANKNIFTY 1,000-pt
  0.61 (62 months, no filter); both lose in 15 of NIFTY's 24 losing months; 7 of NIFTY's 10 worst months lose on BANKNIFTY too (62, 35, 19,
  16, 52, 22, 15); exceptions 67, 8, 30. Running both (each with its own ±2.5% filter): ₹101,644 / DD −₹17,607 (NIFTY ₹66,052 / −₹7,527 +
  BANKNIFTY ₹35,593 / −₹13,944); finalised NIFTY rule (400-pt) + BANKNIFTY ₹121,321 / −₹11,126. BANKNIFTY adds size, not diversification.
- **600-point hedges cannot be tested reliably (12-Oct-2026).** the hedge strikes do not trade.
  Far BANKNIFTY strikes six weeks out trade on round 500s; 75% of the sold strikes are on a round 500, so a 600-pt hedge lands on an odd
  hundred (e.g. 34600). Result: 23 of 67 trades had no hedge price at entry and did not run, 17 of the 44 that ran used fallback strikes,
  699 non-exact prices (244 stale > 15 min), and 14 of the 44 show an impossible credit (a wider hedge must collect more than the 500-pt
  condor: 8 collect less, 6 collect 1.5–2.5× as much, e.g. trade 41 credit 637 pts on a 600-pt width). Headline (unreliable): 44 tr net
  −₹8,791 / DD −₹23,334 no filter; ±2.5% 25 tr −₹3,317; the same 44 trades at 500-pt −₹8,159. Only 19 trades are clean (plausible credit, no
  fallback): 600-pt −₹21,355 vs 500-pt −₹19,246, 600 better on 8 – no sign that the wider hedge helps. Do NOT download 700-pt (same odd-strike
  problem). The testable wider hedge is 1,000 pts (lands on round 500s like the 500-pt run, which had 0 trades not run and 1 fallback).

### 5.4 Run the full backtest
Works offline from the cache – no API calls, no session token needed.
```bash
python strategies/iron_condor/scripts/backtest.py
```
Writes `output/iron_condor/IC_backtest_report.xlsx` and prints the summary and reconciliation.

### 5.5 Backtest selected trades only
```bash
python strategies/iron_condor/scripts/backtest.py --trades 1 9 23 --out output/iron_condor/selected_trades.xlsx
```

### 5.6 Test a rule variation
Edit `strategies/iron_condor/config.py`, then re-run with a separate output file so results don't overwrite each other:

| Change | Setting | Needs new download? |
|---|---|---|
| Target, e.g. 40% | `TP_FRACTION = 0.40` | No |
| Stop-loss, e.g. 150% | `SL_FRACTION = 1.50` | No |
| Entry/check time | `ENTRY_TIME`, `CHECK_TIME` | No (full days are cached) |
| Trend filter off / other threshold | `IC_TREND_FILTER=off` or `IC_TREND_FILTER=3` before the command (or `SKIP_IF_10D_MOVE_PCT`) | No – needs `data/shared/nifty_daily.csv` (`python strategies/iron_condor/scripts/download.py --index`) |
| Exit earlier, e.g. 21 DTE | `EXIT_DTE = 21` | No |
| Old rule, 15 DTE (StockMock's rule) | `EXIT_DTE = 15` | No – existing trades are cached up to their StockMock exit (~15 DTE) |
| Fallback strikes off | `IC_FALLBACK=off` before the command | No |
| Gap-up exit on | `IC_GAP_UP_EXIT=1.0` before the command (or `GAP_UP_EXIT_PCT = 1.0`) | No – needs `data/shared/nifty_daily.csv` |
| Hold longer, e.g. 7 DTE | `EXIT_DTE = 7` | **Yes** – run `python strategies/iron_condor/scripts/download.py` (fetches only the extra days) |
| Hedge width (default 300) | `HEDGE_WIDTH`, or `IC_HEDGE_WIDTH=200` before the command | 200 and 300 are already cached. Any other width: **yes** – `IC_HEDGE_WIDTH=<w> python strategies/iron_condor/scripts/download.py` (~1,300 calls), then `IC_HEDGE_WIDTH=<w> python strategies/iron_condor/scripts/backtest.py --out output/iron_condor/hedge<w>.xlsx`. Hedges other than 200 have no StockMock price, so the REF entry fallback does not apply to them |

```bash
python strategies/iron_condor/scripts/backtest.py --out output/iron_condor/tp40_sl150.xlsx
```
Remember to set `config.py` back afterwards (or commit variations on a separate git branch).

### 5.7 Cost and slippage sensitivity
In `shared/config.py`, adjust `COSTS` – e.g. `slippage_pts_per_leg = 0.5` (adverse 0.5 point per leg
per side). The Summary sheet shows gross and net-of-costs results side by side.

### 5.8 Add trades or a new StockMock export
Add rows to the two reference CSVs (same trade_id in both):

`data/iron_condor/reference/ic_reference_trades.csv`

| column | example | meaning |
|---|---|---|
| trade_id | 68 | unique number |
| entry_date | 2026-09-14 | entry day |
| entry_time | 11:16 | informational |
| expiry | 2026-10-27 | option expiry |
| sell_ce, buy_ce, sell_pe, buy_pe | 26000, 26200, 25000, 24800 | strikes |
| qty_stockmock | 65 | lot size in the StockMock report (info only – the engine uses `config.LOT_SIZES`) |
| ref_exit_date, ref_exit_reason, ref_pnl_pts, ref_pnl_rs | | StockMock results (can be blank) |
| ref_note | manual exit | free text; "manual" marks an expected mismatch |

`data/iron_condor/reference/ic_reference_legs.csv` – 4 rows per trade:
`trade_id, side (SELL/BUY), opt_type (CE/PE), strike, expiry, entry_dt, exit_dt, entry_px, exit_px`
(StockMock prices, used by the probe and as the entry fallback).

Then `python strategies/iron_condor/scripts/download.py` (fetches only the new data) and `python strategies/iron_condor/scripts/backtest.py`.

### 5.9 Offline smoke test (no API, no credentials)
Checks the whole pipeline with a fake Breeze client in a temporary folder:
```bash
python tests/smoke_test.py
```
Run it after changing the code. The fake prices are not market data.

---

### 5.10 Monthly routine (paper or live trading)
**Forward-test plan (400-point wide condor from 18-Oct-2026):** 1 lot for 3–6 months with the rule set
of §1b – Monday ~11:15–11:16 entry (~43 DTE), ~30Δ CE + PE sold; trade only when the 10-day move is within ±2%:
a 400-point condor (60% target) when its credit is at least 180 points, a 300-point condor (50% target) when that credit is 160–180 points, no condor below 160 points; stop at
−100% of credit, time exit at 18 DTE. In every month without a condor: a 20-delta put credit spread with a 200-point
hedge (50% target, 100% stop of its own credit), except after a 10-day rise above 2.5% whose last 5 days added
+1% or less (skip); the 300-point put spread is shadow-logged.
Every month also log what the earlier rule (300-point, ±2.5%) would have done, and note (not act on) the
condor's 15:16 P&L on every 1% gap-up day.

The project only reads historical data – it never places orders. Each month:

1. **Evening before the planned entry (43 DTE, the Monday six weeks before the Tuesday expiry):** check
   NIFTY's 10-day move (last close vs the close 10 trading days earlier) against the forward-test rule of §1b:
   within ±2% → trade (the 400-point credit at entry decides the width, or no condor below 160 points); beyond ±2% → no
   condor. With no condor, `filter` also prints the put credit spread verdict (5-day move check).
   `python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py plan --expiry YYYY-MM-DD` gives the entry and
   time-exit dates, `... ic_tools.py filter --entry-date YYYY-MM-DD --show` gives the reading from NSE's website
   (no Breeze login), with the verdict of both the forward-test rule and the earlier ±2.5% rule.
   NSE holidays for the entry/exit dates are kept in `NSE_HOLIDAYS` (`shared/config.py`); refresh them each
   January with `... ic_tools.py holidays --write`. Monthly expiries move to the previous trading day when the
   Tuesday is a holiday (Nov-2026 expiry = Mon 23-Nov).
2. **Entry at 11:16:** price the 400-point condor first (sell the ~30-delta CE and PE, hedges 400 points
   further out); its credit decides between the 400-point condor, the 300-point condor and no trade (§1b).
   `... ic_tools.py strikes --expiry YYYY-MM-DD` reads NSE's option chain, prices the 400-point and the
   300-point condor, applies the §1b table (credit of the 400-point condor against 180 / 160 points) and prints
   the decision, the legs with bid/ask, the credit, the target (60% or 50%), the stop and the maximum loss, plus
   what the earlier rule would do; when the condor is skipped it also prices the 20-delta put spread (200-point
   chosen, 300-point shadow) (NSE's chain lags a few minutes – confirm prices in the broker terminal). If a
   strike has no price, use the fallback rule (spread 50/100 points closer or further, else a
   350/400-point hedge).
3. **Every day at 15:16:** exit all 4 legs at −100% of the credit (stop) or at the target – +60% for a
   400-point condor, +50% for a 300-point one.
   Optional (paper trade it first): if NIFTY opened ≥ 1% above the previous close that day, exit
   at 15:16 too (gap-up exit, §7). Log every such day either way.
4. **Time exit:** 15:16 on the last trading day on/before expiry − 18 days.
5. Afterwards: add the trade to the two reference CSVs (section 5.8), `python strategies/iron_condor/scripts/download.py`,
   `python strategies/iron_condor/scripts/backtest.py`, and compare your fills with the backtest.

## 5a. Claude skill

The repo carries one Claude skill, `nifty-ic-forward-test`, in `.claude/skills/nifty-ic-forward-test/`
(`SKILL.md`, `scripts/ic_tools.py`, `assets/forward_trades_template.csv`). Claude Code loads it in sessions opened
in this folder when you mention the iron condor, the forward test, the 10-day filter or the 15:16 check. It runs
the monthly routine of §5.10 as a paper-trading workflow. The same commands can be run by hand:
`python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py <command>`.

**What Claude can do with it**

| You ask | What Claude does | Command |
|---|---|---|
| "What are the current rules?" | Prints the forward-test rule set (§1b) and the live values from `strategies/iron_condor/config.py` | `rules` |
| "Plan the November cycle" | Gives one entry date (the Monday six weeks before expiry) and the time-exit date, using the NSE holiday list in config; prints a note when the expiry is not a Tuesday and a warning when a year has no holiday list | `plan --expiry` |
| "Should I enter this month?" | Reads the last 11 NIFTY closes from NSE's website and reports the 10-day move with the forward-test verdict (trade / trade only if credit is rich / skip) and the earlier ±2.5% rule's verdict; uses `data/shared/nifty_daily.csv` only if NSE is unreachable | `filter --entry-date` |
| "Refresh the NSE holidays" | Shows NSE's F&O holiday list and what would change; with your agreement, writes it into `NSE_HOLIDAYS` in `shared/config.py` | `holidays [--write]` |
| "Which strikes for this expiry?" | Reads NSE's option chain, finds the strikes nearest 30 delta, prices the 400-point and 300-point condors (with the fallback rule), decides the width from the 400-point credit and the 10-day move, and prints bid/ask, credit, target, stop and maximum loss | `strikes --expiry` |
| "Log today's check" | Takes the four 15:16 leg prices and reports HOLD, TARGET, STOPLOSS, TIME or GAP_UP, with a 60% target for a 400-point condor and 50% for a 300-point one; fetches the previous close from NSE if it is not given; logs to `journal/forward_daily.csv` | `check --log` |
| "The trade is closed" | Prints the rows for the two backtest reference files; writes nothing until you agree | `export-ref` |

**Rules Claude follows under the skill**

- No orders: only read-only tools on a broker connector; it never places, modifies or cancels orders or GTTs.
- No recommendations: it reports what the rules and numbers say; the strikes and the decision to trade are yours.
- `strategies/iron_condor/config.py` and this README are the source of truth; it reads the values with `rules` each session.
- `holidays --write` is the only command that edits a config file (`shared/config.py`), and only after showing the difference.
- If NSE changes the expiry day it stops, because `ENTRY_DTE` and `EXPIRY_WEEKDAY` must be updated first.
- `journal/` is git-ignored, so the forward-test records stay on your machine (keep your own backup).

**What it does not do**

- It does not run on a schedule or send alerts; each check happens when you ask.
- It does not fetch the 15:16 leg prices or today's NIFTY open by itself; you give them, or Claude reads them from
  a read-only broker connector.
- NSE's website option chain lags a few minutes, and NSE can change or block these addresses.

## 6. The Excel report (`output/iron_condor/IC_backtest_report.xlsx`)

| Sheet | Contents |
|---|---|
| Summary | Engine gross vs engine net of costs vs StockMock: total P&L, win %, averages, max drawdown, streaks, profit factor, P&L in points, exit-reason counts, max concurrent positions, total costs, reconciliation counts, notes |
| Trades | One row per trade: dates, DTE, NIFTY 10-day move at the close before entry (`nifty_10d_move_pct`) and the filter result (`trend_filter`), strikes, entry/exit price of every leg, credit, TP/SL levels, P&L (points, % of credit, ₹ gross/net), costs, MFE/MAE at daily checks |
| Daily_MTM | Every 15:16 check: position value, P&L, action (HOLD/TARGET/STOPLOSS/GAP_UP/TIME/SKIP), price quality |
| Reconciliation | Engine vs StockMock per trade: MATCH / PNL DIFF / EXIT DIFF / SKIPPED (filter), with likely reason |
| Skipped | Months skipped by the trend filter, with NIFTY's 10-day move at the close before entry |
| Data_Quality | Every price that did not come from the exact-minute candle |

### Price quality flags

| Flag | Meaning |
|---|---|
| EXACT | close of the candle labelled with the exact minute |
| FFILL | last traded candle earlier that day (≤ 15 minutes old) |
| STALE | last traded candle earlier that day, > 15 minutes old |
| AFTER | no earlier trade that day; first candle after the target minute (slight look-ahead) |
| AFTER_TOO_LATE | entry leg's first trade came more than `MAX_AFTER_MIN_AT_ENTRY` (15) minutes after 11:16 – rejected (not knowable at entry) |
| (fallback) | a leg with no usable entry price: that side's spread moves to the nearest priced strikes – 50 closer, 50 further, 100 closer, 100 further – else the hedge widens by 50/100 points, i.e. 350/400 for 300-pt hedges (`FALLBACK_SHIFTS`, `FALLBACK_HEDGE_EXTRA`, `IC_FALLBACK=off`). Shown in the Trades sheet's `strike_note` column |
| BAD_PRICE | a hedge priced at or above its sold leg (a stray illiquid print): at entry the trade is skipped (BAD_ENTRY_PRICE); on a daily check that day is skipped; on the time-exit day the last consistent prices are used |
| REF | entry leg had no Breeze price; StockMock's entry price used |
| CARRY | forced time exit with no price that day; last known price carried forward |
| NO_TRADES | no candles that day (check skipped unless it is the time-exit day) |
| NOT_DOWNLOADED | cache file missing – run `download.py` |

### Reading the reconciliation
- **MATCH** – same exit day and reason, P&L within 3 points (`RECON_PNL_TOL_PTS`).
- **PNL DIFF** – same exit, P&L differs more (usually thin data or 1-minute timing).
- **EXIT DIFF** – different exit day/reason. The `expected?` column explains known cases:
  manual StockMock exit, different exit rule (StockMock used 15 DTE, the engine now uses 18 DTE
  – `REF_EXIT_DTE`), thin/missing prices, or P&L within 3% of the TP/SL level (tiny price
  differences can flip those).
- With 18 DTE most trades show EXIT DIFF by design. To check the engine against StockMock
  like-for-like, run with `EXIT_DTE = 15` and a separate `--out` file.

---

## 7. Known facts about the reference data

- **67 trades**, Feb-2021 to Sep-2026 expiries, all closed. StockMock gross: ₹35,258.
- **April-2026 cycle missing** – StockMock had no proper data for the strikes. Not traded.
- **Trade 23** – exited manually in StockMock at 17 DTE; the engine follows the rules and exits
  on 14-Dec-2022. Expected mismatch.
- **Trade 62** – (StockMock, 15 DTE) 15 DTE fell on a Sunday → exit Fri 13-Mar-2026 (17 DTE).
- **Trade 67** – 14-Sep-2026 was a holiday → exit Fri 11-Sep-2026 (18 DTE). The StockMock export
  had a blank exit time for this trade.
- **Muhurat sessions** (Diwali special ~1-hour session) are listed in `MUHURAT_DAYS` and treated
  as non-trading days: no 15:16 check and never a time-exit day (there is no 15:16 candle).
  With 18 DTE this moves trade 10 to Wed 3-Nov-2021 and trade 34 to Fri 10-Nov-2023.
  Add each new year's date once NSE announces it.
- **Why 18 DTE** (decided 27-Sep-2026 after testing 15–21 DTE, TP 30–70%, SL 50–100%): vs 15 DTE,
  net P&L ₹18,375 → ₹26,770, net max drawdown −₹17,878 → −₹9,286, no stop-loss hits, one condor
  at a time. 55 of 67 trades change (30 better, 25 worse); it mainly cuts the big time-exit losses.
  17 and 21 DTE were worse than 15, so treat the gain as promising, not proven – paper trade it.
  Adding a 50% SL or a 40% target on top made results worse.
- **Trade 9 (Sep-2021)** – thin data: far strikes traded rarely; expect fallback prices.
- **Lot sizes** (`config.LOT_SIZES`, by expiry): 50 up to May-2024; **25 from Jun-2024 to Jan-2025**
  (NSE cut the lot to 25 from 26-Apr-2024; the 75 lot applied only to contracts introduced from
  20-Nov-2024, so the Dec-2024 and Jan-2025 monthlies stayed at 25); 75 Feb–Dec 2025; 65 from Jan-2026.
  The original StockMock export used 50 for trades 41–48; the Summary's StockMock column now uses
  StockMock points × `LOT_SIZES` so both columns are on the same lot sizes.
- **18 DTE in practice**: with Thursday expiries (to Aug-2025) expiry − 18 days is a Sunday, so the
  time exit is the Friday before (20 DTE). With Tuesday expiries (from Sep-2025) it is 18 DTE.
- **Open positions**: with the 15-DTE exit two condors were often open together. With the 18-DTE
  exit the old condor is closed before the next entry (42–45 DTE in the backtest, 43 DTE going forward), so only **one** is open at a time.
- **Stop-loss vs maximum loss**: with 300-pt hedges the credit is ≈ 145 pts, so the max possible
  loss is ≈ 155 pts per condor (200-pt hedges: credit ≈ 103, max loss ≈ 97). With daily-only checks
  a loss can exceed 1× credit.
- **Why 300-pt hedges** (decided 27-Sep-2026; same 61 trades, 18 DTE, SL 100%, net of costs):
  P&L ₹23,108 → ₹38,581, max drawdown −₹9,286 → −₹11,860, largest loss −₹5,834 → −₹8,529.
  300 beat 200 at every exit DTE from 15 to 22 and in 5 of 6 years. Tested and rejected for 300:
  SL 50/60/75/80%, exit 15–17 and 19–30 DTE (18–20 DTE is the best range).
- **6 trades not run with 300-pt hedges** – 24, 30, 31, 33, 57: the 300-pt CE had no trades at all
  on the entry day (a real fill risk); 1: no Breeze data on the entry day for any leg (at 200 it
  used StockMock's entry prices). Results cover 61 trades.
- **Liquidity/slippage** matter more than any rule change: 1 pt slippage per leg cuts the 300-pt
  result to ≈ ₹11k (and turns 200-pt negative). Check real bid-ask on the 300-pt hedges at 11:16
  before trading live.
- **Reconciliation** with 300-pt hedges: every row differs from StockMock by design (label
  "hedges 300 pts vs StockMock 200 pts"). For a like-for-like check run
  `IC_HEDGE_WIDTH=200` with `EXIT_DTE = 15`.
- **Why the 10-day trend filter** (adopted 28-Sep-2026): losses come from trending months – 18 of
  23 losing trades happened when NIFTY moved more than 3.3% during the trade. Skipping entries after
  a > 2.5% 10-day move (either direction) removed 12 losers and 6 winners. Backtest: 60 → 42 trades,
  net ₹38,322 → **₹64,859**, max drawdown −₹11,860 → **−₹7,243**, win rate 62% → 74%, profit factor
  1.57 → 3.46. It helped in every year except 2022, held up on 2024–26 data it was not tuned on,
  any window of 8–12 days and threshold of 2–3.5% also beat no filter, and the user's independent
  StockMock run gave the same result (≈ ₹42.7k → ₹64.2k net, drawdown −₹12.9k → −₹7.2k).
- **Other filters tested on top of it and not adopted**: India VIX level/change, VIX minus realised
  volatility (looked good grouped, failed the 2024–26 test), 50/200-day averages, 5/20-day moves,
  daily range, credit size. An election-results rule (don't hold through general/major state
  results) helped slightly on 5 trades (+₹4.7k, largest loss −₹7.2k → −₹5.5k) – a judgement rule,
  not proven.
- **Gap-up exit** (tested 2-Oct-2026, built in, **off by default**; turn on with `IC_GAP_UP_EXIT=1.0`).
  Idea (user's): gap-ups create the big losses, so close the condor at 15:16 on a day NIFTY opens
  ≥ 1% above the previous close. Results with the ±2.5% filter, net of costs:

  | Rule | 300-pt net | 300-pt max DD | 400-pt net | 400-pt max DD |
  |---|---|---|---|---|
  | No gap exit (default) | ₹66,052 | −₹7,527 | ₹83,114 | −₹9,814 |
  | Gap-up ≥ 0.75% | ₹50,661 | −₹6,656 | ₹65,170 | −₹9,643 |
  | **Gap-up ≥ 1.0%** | **₹68,023** | **−₹5,523** | **₹88,148** | **−₹6,976** |
  | Gap-up ≥ 1.25% | ₹69,073 | −₹7,217 | ₹87,107 | −₹9,814 |
  | Gap-up ≥ 1.5% | ₹68,798 | −₹7,217 | ₹87,330 | −₹9,814 |
  | Gap-up ≥ 2.0% | ₹63,585 | −₹7,527 | ₹80,776 | −₹9,814 |
  | Gap-**down** ≥ 1.0% (for comparison) | ₹47,269 | −₹12,041 | ₹58,278 | −₹16,281 |
  | Gap either way ≥ 1.0% | ₹54,918 | −₹6,110 | ₹71,100 | −₹8,255 |

  - 300-pt, gap-up ≥ 1%: 14 early exits – 4 helped (+₹13.7k: trade 35 −₹7,243 → −₹897, trade 22
    −₹3,654 → +₹528, trade 15 −₹3,347 → −₹369), 10 trimmed winners (−₹11.7k). Same number of trades,
    so no extra slippage. Every year positive (2022: −₹3,307 → +₹1,477; 2023: ₹5,447 → ₹11,793).
  - Without the trend filter it also helps: 300-pt ₹47,298 / −₹11,860 → ₹58,874 / −₹5,874.
  - Gap level 1% vs 1.25% vs 1.5% by period (4-Oct-2026, 300-pt, filter; base 2021–23 ₹14,203 / 2024–26 ₹51,849):
    1% ₹21,333 / ₹46,689; 1.25% ₹19,270 / ₹49,803; 1.5% ₹19,150 / ₹49,648. In 2024–26 the 1% rule made 5 exits
    (−₹5,160): trade 56 ₹5,631 → ₹2,843 (gap 1.03%) and trade 43 ₹1,475 → ₹1,149 (1.24%) are saved by 1.25%;
    trade 61 ₹4,814 → ₹2,901 (4.69% gap) and trade 41 (3.58%) are cut at every level. No 2024–26 loss was avoided
    by any level. But 1.25%/1.5% lose the drawdown benefit: trade 35's first gap-up was 1.09% (15-Nov-23, exit
    −₹897); the next was 1.71% on 4-Dec-23, one day before the stop (−₹6,933). The whole 1% vs 1.25% choice
    rests on trades 35 (+₹6.0k for 1%) and 56/3 (+₹5.8k for 1.25%) – too few to tune; keep 1% as the level.
  - Gap-**downs** must not trigger an exit – those losses usually recovered; exiting doubles the
    drawdown.
  - Cautions: helps 2021–23 (₹14.2k → ₹21.3k, DD −₹7.5k → −₹3.7k) but slightly lowers 2024–26
    (₹51.8k → ₹46.7k); 0.75% is far worse and only 1.0% clearly cuts the drawdown; much of the gain
    is trade 35; cannot be checked against StockMock (needs daily prices on gap days).
  - Status: optional rule. Paper trade it: log every gap-up ≥ 1% while a condor is open and what a
    15:16 exit would have done. Reports with it on: `output/iron_condor/IC_backtest_gapup.xlsx`,
    `output/iron_condor/IC_backtest_hedge400_gapup.xlsx`.
- **Different call/put hedge widths** (tested 2-Oct-2026, not adopted; `IC_HEDGE_WIDTH_CE/PE`). With the ±2.5%
  filter, net of costs:

  | Hedges | Net | Max DD | Worst trade | Credit | Max loss/condor | 2021–23 | 2024–26 |
  |---|---|---|---|---|---|---|---|
  | **CE 300 / PE 300 (default)** | ₹66,052 | **−₹7,527** | −₹7,243 | 146 | 154 pts | ₹14,203 | ₹51,849 |
  | CE 300 / PE 400 | ₹72,533 | −₹10,935 | −₹8,584 | 163 | 237 pts | ₹11,882 | ₹60,651 |
  | CE 400 / PE 300 | ₹70,920 | −₹11,123 | −₹10,377 | 164 | 236 pts | ₹9,346 | ₹61,574 |
  | CE 400 / PE 400 | ₹83,114 | −₹9,814 | −₹9,814 | 181 | 219 pts | ₹14,944 | ₹68,170 |

  Mixed widths earn more than 300/300 but have the **largest** drawdowns: the wider side adds ~100 pts
  of risk while only ~17 pts of credit, so the worst case (≈ 237 pts) is bigger than even 400/400.
  The side that gets tested loses more – e.g. trade 11 (Nov-2021 fall): 300/300 −₹635 at the time exit,
  CE300/PE400 stopped out at −₹8,584. Both mixes are also weaker than 300/300 in 2021–23.
- **Close only the side under pressure** (tested 2-Oct-2026, not adopted). At the 15:16 check, if the call or
  put spread alone has lost ≥ X% of the total credit, close that spread and keep the other side; target,
  stop and time exit still apply to the whole trade. With the ±2.5% filter (300-pt): no rule ₹66,052 /
  DD −₹7,527; X = 40% ₹16,846 / −₹11,494; 50% ₹30,747 / −₹12,400; 60% ₹32,013 / −₹9,011; 70% ₹20,641 /
  −₹15,988; 80% ₹37,429 / −₹12,803; 100% ₹57,704 / −₹9,777. 400-pt hedges: same pattern. It trims the
  worst loss (to about −₹4.3k at 60%) but the tested side usually recovers after the close, and the
  remaining side then gets hit on the reversal (e.g. trade 61 +₹4,814 → −₹3,712, trade 51 +₹3,900 →
  −₹4,344). At 60%: 6 trades helped (+₹11.3k), 11 hurt (−₹45.3k).
- **Lock in profit** (tested 2-Oct-2026, not adopted). Once the trade has reached +A% of the credit at a 15:16
  check, exit later if it falls back to +B% (fixed floor) or T% below its peak (trailing). With the ±2.5% filter
  the **max drawdown never changes** (−₹7,527 at 300-pt, −₹9,814 at 400-pt) – the drawdown trades never reached
  +25%. Profit effect is small and patchy: 300-pt arm 25% / floor 5% ₹73,722 (+₹7.7k, 5 lock exits, mostly
  trade 67 −₹5,523 → −₹371 and trade 55), but arm 20% / floor 10% ₹59.4k and arm 30% / floor 10% ₹63.2k are
  worse than the base ₹66,052. Arm 25% was ≥ base for every floor (300 and 400-pt); gains are all in 2024–26.
- **Entry day** (tested 2-Oct-2026, not adopted; `IC_ENTRY_SHIFT`, `IC_ENTRY_TIME`, strike sets d30_*). ~30Δ CE/PE
  chosen on the entry day, 300-pt hedges, ±2.5% filter measured from that day:

  | Entry | Net | Max DD | Worst | Win | Sep-2025+ (Tuesday weekly expiry) |
  |---|---|---|---|---|---|
  | **Monday 11:16, StockMock strikes (current)** | **₹66,052** | **−₹7,527** | −₹7,243 | 73% | 9 tr, ₹29,165 |
  | Monday 11:16, 30Δ strikes (fair baseline) | ₹65,171 | −₹8,026 | −₹7,240 | 73% | 9 tr, ₹31,330 |
  | Wednesday 11:16 (43/41 DTE) | ₹27,653 | −₹16,280 | −₹10,298 | 61% | 11 tr, ₹24,765 |
  | Previous Friday 15:16 roll (48/46 DTE) | ₹52,881 | −₹11,179 | −₹11,179 | 71% | 10 tr, ₹17,250 |

  - Monday before a Tuesday weekly expiry does **not** hurt: Monday was the best entry in that period too.
  - Wednesday is worse for two reasons: on the 41 trades both filters take it makes ₹45.7k vs ₹61.8k
    (shorter hold, fewer targets), and measured from Wednesday the filter lets in 10 months that the
    Monday filter skips (−₹18.0k, incl. trade 62 −₹10.3k) – strong moves that paused for two days.
  - Friday roll: better in 2022–23 (₹7.5k / ₹13.0k vs −₹3.7k / ₹5.3k) but much worse in 2025–26
    (trade 50 −₹9.8k stop-loss; 2026 −₹0.9k); no sign of "free" weekend theta.
  - Why 2025–26 was weak for the Friday roll (₹18.0k vs Monday ₹46.9k): about ₹20k is the filter. Measured
    on Thursday's close it misses Friday's move, so it took trades 50 (−₹9.8k) and 62 (−₹11.2k) that the
    Monday check (on Friday's close) skips. Using NIFTY's live price at 15:16 on Friday for the 10-day
    move fixes most of it: Friday roll ₹64,015 / DD −₹7,458 (2025–26 ₹36.6k) – about equal to Monday.
    The remaining ~₹8.5k is the same 13 trades doing slightly worse (3 more days held, e.g. 53, 56, 67).
  - Without the 10-day filter (66 trades each): Monday 11:16 ₹45,814 / DD −₹11,488 (StockMock strikes ₹47,298 /
    −₹11,860) vs Friday 15:16 roll ₹36,464 / −₹12,011, worst trade −₹11,179. Friday better 2021–24, worse 2025–26.
  - With the 10-day filter + 1% gap-up exit (30Δ strikes): Monday 11:16 ₹65,679 / DD −₹5,550 (filter only ₹65,171 /
    −₹8,026); Friday 15:16 roll ₹51,225 / −₹7,458 (filter only ₹64,015 / −₹7,458). The gap-up exit suits Monday but
    hurts the Friday roll: weekend gap-ups trigger exits on the first Monday (trade 53 −₹3,795) and it trims more
    winners (12 hurt vs 3 helped). Monday + StockMock strikes + gap-up: ₹68,023 / −₹5,523.
- **Separate CE / PE filter limits** (3-Oct-2026). Up-move (CE side) limit drives the result; only 3 trades ever
  started after a 10-day fall > 2.5% (17, 46, 52). CE 2.5% / PE 2.5% ₹66,052 / −₹7,527; CE 3% / PE 2.5% ₹62,516 /
  −₹8,529 (trade 62 comes back). Removing trade 62 by hindsight makes CE 3% / PE 2.5% look best (₹71,045 / −₹7,243),
  but with the 1% gap-up exit applied to every trade both are equal (₹68,023 vs ₹68,159, DD −₹5,523), and a gap
  exit in both directions makes CE 3% worse (₹57,045 / −₹8,993). Kept 2.5% on both sides.
  Skipped months by side (4-Oct-2026, list in `output/iron_condor/filter_skipped_trades_CE_PE.xlsx`): after a rise > 2.5% – 18 trades,
  8 profit / 10 loss, −₹15,061 (6 lost on the call side as the rally continued, −₹17.3k; 4 on the put side after a reversal,
  −₹18.0k). After a fall > 2.5% – 3 trades (17, 46, 52), −₹3,694.
  Skipped months – 10-day move on the next 10 trading days (4-Oct-2026, output/iron_condor/skipped_trades_next_10day_move.xlsx): the reading is
  back inside ±2.5% after 1 day in 8 of 21, within 3 days in 13, within 8 days in all (median 2); average after a rise 3.75% →
  1.57% (day 5) → −0.33% (day 10). But it often leaves the band again (16, 48, 50 to the down side; 5, 19, 63 back up), and the 4
  reversal losers (62, 16, 48, 50) were all back inside within 1–2 days – "enter as soon as it is back inside" would re-take them.
  10Δ + 500-pt hedges in the filter-skipped months (5-Oct-2026, strike set d10, output/iron_condor/IC_backtest_d10_h500_nofilter.xlsx), NOT
  adopted: only 11 of 21 months could be run – in the other 10 the call hedge 500 pts beyond the 10Δ call had no price at 11:16
  (strikes 300+ pts beyond a 10Δ call mostly do not trade 6 weeks out; puts are fine). The 11 that ran: 5 target / 6 stop-loss,
  net −₹15,235 vs −₹9,185 for the 30Δ/300-pt condor on the same months. Credit only ≈50 pts (30Δ ≈141), so the 100% stop sits
  close: stops at 1.0–1.7× credit (−₹1.5k to −₹4.9k) against ≈₹1–1.8k per win. Not an alternative for skipped months.
  Delayed entry for skipped months tested 5-Oct-2026, NOT adopted (re-check the filter the next Monday, enter a fresh 30Δ/300-pt
  IC at 35–38 DTE if inside ±2.5%; strike set d30_nm, --entry-shift 7): 13 of 21 months qualify; 12 run (trade 20 not downloaded):
  5 profit / 7 loss, net −₹22,988 (same months at the original entry −₹19,742; skipping = ₹0). 3 stop-losses (62 −₹11.4k,
  12 −₹6.8k, 8 −₹6.5k); helped 50, 9, 16, hurt 12, 5, 62. A calm reading one week later does not make these months safe.
  Exit-DTE ladder WITH the ±2.5% filter (5-Oct-2026, 300-pt, 45 trades; net / max DD): 17 ₹64,819 / −₹11,416; 18 ₹66,052 / −₹7,527;
  19 ₹62,376 / −₹7,527; 20 ₹58,490 / −₹7,527; 21 ₹52,829 / −₹7,243; 22 ₹43,972 / −₹7,243; 23 ₹37,508 / −₹9,880; 25 ₹34,074 / −₹7,332.
  The popular "exit at 21 DTE" costs ₹13.2k for no drawdown gain: for Thursday expiries 18 DTE already means Friday = 20 DTE, and
  21 DTE is one day earlier (Thursday); for Tuesday expiries it is 3 trading days earlier. Fewer targets reached (11 → 4). Keep 18.
  "45 DTE entry" = what the backtest did with Thursday expiries (Monday = 45 DTE); 43 DTE is the same Monday for Tuesday expiries.
  40Δ sold legs tested 5-Oct-2026, NOT adopted (strike set d40, all 66 trades; output/iron_condor/IC_backtest_d40_h300[_nofilter].xlsx,
  IC_backtest_d40_h200[_nofilter].xlsx). With the ±2.5% filter, same 45 trades (net / max DD / win / PF): 30Δ+300 ₹66,052 / −₹7,527 /
  73% / 3.20; 40Δ+300 ₹43,912 / −₹6,186 / 69% / 2.64; 40Δ+200 ₹23,838 / −₹5,585 / 64% / 2.16 (30Δ+200 ₹42,911 / −₹4,695). No filter:
  40Δ+300 ₹23,673 / −₹12,171; 40Δ+200 −₹1,699 / −₹19,423 (30Δ+300 ₹47,298 / −₹11,860). 0.5-pt slippage: 40Δ+300 ₹34.4k, 40Δ+200 ₹14.3k.
  Why: credit is 203 of 300 pts (141 of 200), so the 50% target (≈100 pts) was never reached – 0 targets vs 11 – and the 100% stop
  is beyond the maximum loss, so it cannot trigger; every trade is a time exit. Worse in every year. TP/SL as % of credit do not
  fit 40Δ; a fair retest would need its own TP/SL (not done).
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
  User leans towards the two-tier rule (7-Oct-2026); not yet adopted in config – still fitted, see warning above.
  Trade 60's 18-Dec-2025 candles for the 200 and 400-pt hedges were downloaded 7-Oct-2026; 400-pt results unchanged.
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
  DATA-SOURCE FINDING 11-Oct-2026 (user cross-check): data/shared/nifty_daily.csv from Breeze (download.py --index, 1-day candles) is NOT NSE's
  official close – Breeze's daily close is the last traded index value, NSE's official close is the last-30-minute average.
  On the 134 dates behind the 67 filter readings: average gap 5.7 pts, max 40 pts (e.g. 10-Nov-2023 19,443.45 vs 19,425.35; 13-Nov-2023
  19,440.15 vs 19,443.55). 10-day move differs by 0.04 pts on average, max 0.24. Decisions that flip with NSE official closes:
  ±2.5% none (earlier rule and main report unchanged, 45 tr ₹66,052); ±2% three – trade 31 (2.11 → 1.96), 35 (1.99 → 2.01), 38 (1.94 → 2.01);
  ±1.5% one – trade 14 (1.41 → 1.60). Adopted forward-test rule (TP 50% basis): Breeze 31 tr ₹78,057 / −₹5,523; NSE 30 tr ₹77,931 /
  −₹5,523 (only trade 38 drops, +₹126). "±2% for both widths, credit 40–45% at 300-pt" variant: Breeze 37 tr ₹72,869 / −₹9,752; NSE
  36 tr ₹82,313 / −₹5,523 – because trade 35 (stop-loss) reads 2.01% and is skipped. So that variant's verdict hangs on 0.02 pts of
  one reading; do not treat ±2% vs ±1.5% for the 300-pt leg as settled. The forward-test skill already uses NSE official closes
  (live readings follow NSE, not Breeze). 2019–Aug-2020 rows in nifty_daily.csv are already NSE. TO DECIDE with the user: replace
  the Breeze rows by NSE official closes (python shared/scripts/fetch_index_nse.py --from 2020-08-17 --to <today> --replace; ~1,500 small files,
  no Breeze login) so backtest and forward test use the same source.
  FINAL FOUR-WAY COMPARISON on NSE official closes (11-Oct-2026; output/iron_condor/final_variant_comparison.xlsx; 1 lot, net; 400-pt trades with the
  60% target; n / net / max DD / worst / PF). 2021–26: no filter (300-pt) 66 / ₹47,298 / −₹11,860 / −₹8,529 / 1.67; ±2.5% (300-pt) 45 /
  ₹66,052 / −₹7,527 / −₹7,243 / 3.20; "±2% both" (400-pt if credit>=45%, 300-pt if 40–45%) 36 (17+19) / ₹85,729 / −₹5,523 / −₹5,523 / 5.67;
  ADOPTED (400-pt ±2% & >=45%, 300-pt ±1.5% & >=40%) 30 (17+13) / ₹81,346 / −₹5,523 / −₹5,523 / 7.49. 2019–20: −₹34,106 / −₹40,887; −₹7,579 /
  −₹18,795; both credit rules 4 tr +₹7,040 / −₹1,986. 2019–26: 89 / ₹13,192 / −₹42,721; 60 / ₹58,472 / −₹18,795; 40 / ₹92,768 / −₹5,523 (PF 5.56);
  34 / ₹88,386 / −₹5,523 (PF 7.09). The two credit rules differ by 6 trades with a 1.5–2% move: 51 +₹3,900, 58 +₹3,077, 31 +₹2,328,
  40 +₹908, 22 −₹3,654, 55 −₹2,178 = +₹4,382. Trade 35 (2.01%) is out of both by 0.01.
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
  ENTRY 50–52 DTE / EXIT 25 DTE / TP 40% RESULT (18-Oct-2026, 400-pt, 64 common expiries, output/iron_condor/entry50_exit25_tp40_400pt.xlsx; n / net / max DD / losing years) – NOT ADOPTED, do not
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
  FINALISED by the user 11-Oct-2026: "±2% both" (400-pt if credit>=45%, 300-pt if 40–45%, skip below 40%; `FWD_NARROW_MOVE_PCT` 1.5 → 2.0).
  Details behind it are listed in §1b "Small print": trade 24 (no Breeze data) would have been a 300-pt trade (move −0.09%, StockMock
  credit 177.7 pts = 44.4%, StockMock −₹1,925 gross) → 2021–26 ≈ ₹83.5k, 2022 ≈ −₹1.5k, DD ≈ −₹5.8k; trade 35 at 2.00% would give
  ≈ ₹78.5k / −₹7.4k; trade 30 passes the floor by 0.2 pt (40.05%, −₹3,731); trade 45 fails it at 39.6% (+₹859, odd hedge print).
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
  Up-side limit ladder with PE fixed at 2.5% (net / max DD): no gap exit – 2.5% ₹66,052 / −₹7,527; 3% ₹62,516 /
  −₹8,529; 3.5% ₹56,678 / −₹10,057. With the 1% gap-up exit – 2.5% ₹68,023; 3% ₹68,159; 3.5% ₹67,665, all −₹5,523
  (the gap-up exit rescues trades 62 and 19), but profit factor falls 4.88 → 3.64 → 3.28 and 6–10 more months are traded.
- **What happens after NIFTY crosses a strike** (3-Oct-2026, 300-pt hedges, all 66 trades, NIFTY daily close):
  - CE **hedge** crossed (close ≥ bought call): 7 trades, **all 7 ended in loss** (−₹32.9k; trades 8, 15, 19, 22, 30,
    35, 52). CE **sold** strike crossed: 20 trades, 15 losses / 5 profits.
  - PE sold strike crossed: 28 trades, 20 ended in **profit**; PE hedge crossed: 16 trades, 8 profit / 8 loss –
    falls usually recover, so there is no usable put-side exit point.
  - PE hedge crossed, split by the ±2.5% filter (4-Oct-2026): 9 traded months → 6 profit / 3 loss, +₹1,838 (losers 67
    −₹5,523, 55 −₹2,178, 11 −₹635; 7 of 9 were back above the bought put at exit); 7 skipped months → 2 profit / 5 loss,
    −₹16,500 (62, 16, 48, 50, 46). Losers are the ones still below the bought put on the exit day (7 of 7 lost; of the 9 that recovered above it, 8 made a profit).
  - Exit when NIFTY closes ≥ bought call (call side only), with the ±2.5% filter: ₹66,879 / DD −₹5,997 / worst
    −₹5,523 vs ₹66,052 / −₹7,527 / −₹7,243 – same profit, smaller drawdown (4 exits). Exiting already at the sold
    call costs ≈ ₹12k (trades that recover, e.g. 51, 58). Any put-side exit roughly doubles the drawdown.
  - Built in as an optional rule, off by default (`IC_CE_BREACH_EXIT=hedge`). Combined with the 1% gap-up exit it adds
    nothing: 300-pt with filter – none ₹66,052 / −₹7,527; gap-up ₹68,023 / −₹5,523; call-hedge cross ₹66,898 /
    −₹6,018; both ₹67,989 / −₹5,523. The gap-up exit closes the same rallies (35, 22, 15) earlier, leaving one extra
    exit (trade 30, no gain). With 400-pt hedges the hedge is rarely reached (1 exit, slightly worse: ₹81,190).
- Breeze vs StockMock prices: net credit typically within ~1.5 points; single deep-ITM legs can
  differ more but offset within the spread.

---

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `externally-managed-environment` on pip | Activate the venv (section 3.2) |
| `Breeze login failed` | Session token expired – section 4 |
| `Request Denied: The IP address used does not match...` | Your public IP changed; update the static IP of the app, or run from a machine/VM with a fixed IP |
| `WARNING: could not fetch NIFTY daily candles` | Calendar falls back to weekdays minus `EXTRA_HOLIDAYS` and `MUHURAT_DAYS`; add known holidays there |
| `Stopped at the daily call limit` | Run again tomorrow with a new session token; progress is saved |
| Many `No Data Found` | Check one file in `output/iron_condor/probe/raw/` (expiry/strike format) |
| `No downloaded data found` | Run `python strategies/iron_condor/scripts/download.py` before `backtest.py` |
| `data/shared/nifty_daily.csv not found` | Run `python shared/scripts/fetch_index_nse.py --from 2020-08-17 --to <today>` (or `IC_TREND_FILTER=off`) |
| Trades not run: `NOT_DOWNLOADED (run download.py)` | Some days or fallback strikes aren't downloaded yet – run `python strategies/iron_condor/scripts/download.py` |
| `Strike set '...' not found` | Run `select_strikes.py` for that name first, or unset `IC_STRIKE_SET` |
| `Operation not permitted` reading a file in Downloads | macOS privacy protection – copy the file into the project folder |

---

## 9. Git

```bash
git init
git add .
git status        # confirm .env, .venv/, data/shared/cache/ and output/iron_condor/ are NOT listed
git commit -m "Iron condor backtest automation: probe, downloader, engine"
git branch -M main
git remote add origin <your-repo-url>
git push -u origin main
```

Committed: code, README, reference CSVs, StockMock exports, strike sets, validation workbook.
Not committed (see `.gitignore`): `.env`, virtual environment, downloaded candles and NIFTY/VIX
files, reports, Breeze logs (`logs/`).
Before pushing, check `git status` – `.env` and `logs/` must never appear in the list.

---

## 10. Disclaimer

Backtests on historical data do not guarantee future results. Costs in `config.py` are
approximations – verify against your broker's contract notes. This is a research tool, not
investment advice.
