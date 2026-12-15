---
name: nifty-ic-forward-test
description: Run the monthly forward test (paper trading) of the NIFTY iron condor from the nifty-iron-condor-backtest repo. Use whenever the user mentions the iron condor, IC, forward test, paper trade, monthly entry, the 10-day trend filter, the double calendar or VIX rule for skipped months, slippage / fills / margin, the account drawdown, the 15:16 check, target/stop/time exit, gap-up logging, or asks "should I enter this month", "should I trade a Batman or a covered call instead", "what is my IC position doing", "when is the exit date", or "log today's check", even if they don't name the skill. Also use to add a finished forward trade back into the backtest reference files for reconciliation.
---

# NIFTY monthly iron condor: forward test

This skill runs the routine in README section 5.10 ("Monthly routine") of the repo. It is a **paper-trading** workflow. The repo only reads historical data and never places orders, and this skill keeps it that way.

## Source of truth

Repository layout (since 11-Nov-2026): shared code in `shared/`, the condor in `strategies/iron_condor/` (entry scripts in
`strategies/iron_condor/scripts/`, research scripts in `strategies/iron_condor/analysis/`), condor data in `data/iron_condor/`, reports in
`output/iron_condor/`. Run every command from the repository root. The Batman strategy (`strategies/batman/`, reports in
`output/batman/`) was backtested on 13-Nov-2026 and NOT adopted – see "Batman: tested, not adopted" below. This skill paper-trades the
condor rulebook only.

The rules change often (hedge width, exit DTE and the filter were all revised within one week). So:

1. Run `python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py rules` at the start of every session. It prints the live values from `strategies/iron_condor/config.py` (which re-exports `shared/config.py`).
2. For anything not covered by those values, read **README section 1 (Strategy rules)** and **section 7** in the repo.
3. If this file and `config.py`/README disagree, `config.py`/README win. Tell the user about the mismatch.

Do not quote strategy numbers from memory. Take them from the `rules` output. The decision table below is a reading aid; it does not replace that check.

## The rule set being forward-tested (README section 1b)

Adopted on 10-Oct-2026, finalised on 11-Oct-2026 (one ±2% limit for all widths) and set to a **400-point condor on rich-credit months** on 18-Oct-2026, from the October-2026 cycle. A 600-point condor makes more profit in the backtest, but the user chose 400 points because of the lower risk: its largest possible loss stays within 2–3% of the account. The width is to be reviewed after 6–12 months of forward testing (around April–October 2027). On 27-Oct-2026 the user added a **20-delta put credit spread with a 200-point hedge** for the months the condor rule skips (section "Put credit spread in the skipped months" below); a 300-point hedge makes more profit but is kept as a shadow line for the same reason as 600 points. The numbers below are the values at adoption; `rules` prints the live ones from `strategies/iron_condor/config.py` (`FWD_*`). If they differ, the `rules` output wins and the user should be told.

### RULE C – adopted 28-Nov-2026 (replaces step 3 below for the months the condor skips)

| Step | Condition | Trade | Target / stop |
|---|---|---|---|
| 1 | 10-day move within ±2% and 400-pt credit ≥ 180 pts | 400-pt iron condor (unchanged) | 60% / 100% of credit |
| 2 | 10-day move within ±2% and credit 160–180 pts | 300-pt iron condor (unchanged) | 50% / 100% of credit |
| 3 | Condor skipped, 10-day rise > +2.5% and 5-day move ≤ +1% | **No trade** (unchanged) | – |
| 4 | Condor skipped, **India VIX ≥ 15** (close before entry) | **Double calendar**: sell the expiry month's ~30Δ call and put, buy the **same strikes in the next monthly expiry** | **+50% / −100% of the debit** |
| 5 | Condor skipped, **VIX < 15** and a **10-day rise > +2%** ("group A", added 1-Dec-2026) | **Call calendar**: sell the expiry month's ~30Δ call, buy the **same strike in the next monthly expiry**; no fair price → no trade. The 20Δ/200 put spread is **shadow-logged** | **+50% / −100% of the debit** |
| 6 | Condor skipped, **VIX < 15**, no 10-day rise > +2% | **No trade** (the 20Δ/200 put spread is shadow-logged) | – |

- Double calendar strikes: nearest 30Δ (sold month) whose far-month leg has a fair price – bid-ask ≤ 3% of mid; otherwise another strike in
  0.20–0.40Δ (in practice a round 500/100 strike). If no pair passes → the **20Δ/200 put spread is the trade** (fallback, as in the backtest).
- Same entry (Monday 11:16, 43 DTE), 15:16 check incl. the entry day, time exit at the **front** expiry − 18 days, 1 lot.
- Why: in the condor-skipped months the 20Δ put spread earned ≈ ₹99 a trade when VIX < 15 (19 trades 2019–26) but the double calendar won
  all 19 high-VIX months it was tested in. Backtest 2019–26 (VIX-centred strikes): **₹1,77,265, drawdown −₹5,523** (2019–20 ₹34,077 / −₹1,986;
  2021–26 ₹1,43,188 / −₹5,523) vs the old IC + put spread ₹1,15,668 / −₹7,675. Caveats: only 19 double-calendar trades decide it, live fills in
  the far month are untested (paper-trade them first), and the stop was never hit in the backtest. README section 7, "LOW-VIX PUT SPREADS …" and "ITEM 3b".
- Call calendar (step 5, adopted 1-Dec-2026, user's decision): same strike search and 3% far-month gate as the double calendar, call side only.
  Backtest 2019–26 in these months: 10 trades ₹13,422, 7 won, worst −₹3,552 (Oct-2023) vs the put spread ₹5,980, 10 of 11 won; rulebook ₹1,90,685 /
  drawdown −₹5,523. **Maximum loss = the debit** (≈ ₹8k at lot 65 in the backtest, ≈ ₹12k at today's prices), and a NIFTY fall of more than 2% after
  entry has cost 70–86% of it – the −100% stop rarely bites. Log the put spread beside it every such month; choose between them at the 6–12-month
  review. The last 5 days > +1% condition (`FWD_CC_MIN_5D_PCT`, off) improved the backtest slightly (7 trades ₹14,369) – note `move_5d_pct`.
- Config: `FWD_DC_MIN_VIX`, `FWD_DC_DELTA`, `FWD_DC_DELTA_BAND`, `FWD_DC_TP_FRACTION`, `FWD_DC_SL_FRACTION`, `FWD_DC_MAX_SPREAD_PCT`;
  `FWD_CC_MIN_RISE_PCT`, `FWD_CC_MIN_5D_PCT`, `FWD_CC_TP_FRACTION`, `FWD_CC_SL_FRACTION`.
- Guards (improvements 6–7): pause and review if the account drawdown (closed paper trades plus the open mark) reaches **₹15,000 per lot**
  (`FWD_DD_REVIEW_RS`, 10% of ₹1.5L – the user may change it); `strikes` prints NIFTY's distance from **22,500** and warns at ±20%
  (`FWD_LEVEL_*`) – then re-check widths and credit lines. `check` prints the account line every day.

### Iron fly shadow log – 300-point condor months (added 15-Dec-2026, user's decision)

In a month the rule trades the **300-point condor** (step 2: thin credit, 160–180 points), also price and log an **iron fly**. It is a shadow
line: **never traded**, never part of the account.

| Rule | Value |
|---|---|
| Legs | sell the call and the put at the **round-100 strike nearest NIFTY** at 11:16; buy the call **700 points** higher and the put 700 points lower |
| Fallback | as in the backtest: the next round centre (nearest to NIFTY first), then a wing 100 further / 100 nearer / 50 further / 50 nearer; a wing needs a bid, an ask and a price below its sold leg |
| Target / stop | **+20% of its own net credit; no stop** – the wings cap the loss at about 700 − credit ≈ 190 points (≈ ₹12k at lot 65, up to ≈ ₹17k) |
| Check, exit, size | same as the condor: 15:16 check incl. the entry day, time exit at expiry − 18 days, 1 lot |
| Config | `FWD_IF_SHADOW_WIDTHS` = [300], `FWD_IF_WING`, `FWD_IF_STEP`, `FWD_IF_TP_FRACTION`, `FWD_IF_SL_FRACTION` (None), `FWD_IF_CENTRE_SHIFTS`, `FWD_IF_WING_SHIFTS` |

Why: in the 19 months 2021–26 the rule traded at 300 points, the fly made ₹60,505 (16 won / 3 lost, worst −₹6,827) against the 300-point condor's
₹26,667 (14 / 5, worst −₹5,523); 2019–20 two months ₹10,725 vs ₹3,218. In the rich-credit months the 400-point condor stays better, and in the
double-calendar months the fly lost (strategies/iron_fly/README.md). The split was noticed on the same months – compare the logged fly with the
condor at the 6–12-month review before changing anything.

The sections below describe the 27-Oct-2026 put-spread rule; under rule C the put spread is only the fallback (step 4) or a shadow line (steps 5–6).

### Combined rulebook at a glance (condor + put spread, 27-Oct-2026; figures corrected 29-Oct-2026) – superseded for steps 3–4 by rule C above

Every month is one of four outcomes, decided by three readings: the 10-day move and the 5-day move (`filter`, evening before entry) and the 400-point condor credit (`strikes`, 11:16).

| Step | Condition | Trade | Target |
|---|---|---|---|
| 1 | 10-day move within ±2% and 400-pt credit ≥ 180 pts (≥ 45%) | Iron condor, ~30Δ sold, **400-pt** hedges | 60% of credit |
| 2 | 10-day move within ±2% and credit 160–180 pts (40–45%) | Iron condor, **300-pt** hedges | 50% of credit |
| 3 | Otherwise, unless step 4 applies | Put credit spread: sell ~20Δ put, buy the put **200 pts** lower | 50% of its credit |
| 4 | 10-day rise > +2.5% and 5-day move ≤ +1% | Skip the month | – |

For every trade: entry Monday 11:16 at 43 DTE; one check at 15:16 (stop, then target, then time exit); stop at 100% of the trade's own credit; time exit at expiry − 18 days; 1 lot, one position at a time, no adjustment.

| | Version A – traded (lower risk) | Version B – shadow / review (more profit) |
|---|---|---|
| Condor on rich-credit months | 400-pt | 600-pt |
| Put spread | 20Δ / 200-pt | 20Δ / 300-pt (priced and logged every put-spread month) |
| Largest possible loss per lot (65) | condor ≈ ₹13,600 · put spread ≈ ₹11,000 | ≈ ₹22,500 · ≈ ₹16,800 |

Backtest 2021–26, net, no slippage (`output/iron_condor/combined_ic_plus_put20_spread.xlsx`; includes the 29-Oct corrections – see "Data corrections" below):

| Year | Condor | Put spread 200 | **Total (traded)** | Put spread 300 | Total (300 shadow) |
|---|---|---|---|---|---|
| 2021 | ₹13,620 | ₹4,089 | **₹17,709** | ₹5,550 | ₹19,171 |
| 2022 | ₹676 | ₹4,530 | **₹5,206** | ₹6,492 | ₹7,168 |
| 2023 | ₹11,201 | ₹1,018 | **₹12,219** | ₹1,456 | ₹12,657 |
| 2024 | ₹9,135 | ₹500 | **₹9,635** | ₹1,028 | ₹10,163 |
| 2025 | ₹39,122 | ₹2,209 | **₹41,331** | ₹2,954 | ₹42,076 |
| 2026 (to Aug) | ₹16,914 | ₹867 | **₹17,781** | ₹1,362 | ₹18,276 |
| **Total** | **37 tr ₹90,667** | **24 tr ₹13,212** | **61 tr ₹1,03,880** | 24 tr ₹18,842 | 61 tr ₹1,09,510 |

- 2021–26 has 68 monthly cycles: 61 traded (37 condors, 24 put spreads; the same 61 for both versions – May-2024's 300-pt put spread runs on fallback strikes), 5 skipped by step 4 (entries Sep-21, Apr-22, Dec-24, Feb-25, Feb-26) and 2 without usable Breeze data (Dec-22 entry, which would have been a 300-pt condor, StockMock ≈ −₹1,925; Mar-26 entry, a put spread, indicative ≈ +₹2.2k on a week-late entry).
- Combined: 50 W / 11 L (82%), max drawdown −₹5,523 (Aug-26 condor), profit factor 5.54, about ₹1,530 a month = 0.3–0.5% a month on ₹3–5L. With 0.5 pt slippage per leg about ₹93k, with 1 pt about ₹82k.
- Version B with the 600-pt condor is not backtested as a combined set (estimate ≈ ₹1.41L: 600-pt condor rule ₹1,22,477 + 300-pt put spreads ₹18,842). Review both widths together after 6–12 months (about Apr–Oct 2027), with real fills and margin.
- Shadow logs: the 300-pt put spread; the earlier rule (300-pt condor whenever |10-day move| ≤ 2.5%); the condor's 15:16 P&L on every 1% gap-up day.
- Next decision: Monday 14-Dec-2026 for the 25-Jan-2027 expiry (`filter --entry-date 2026-12-14` on the evening of Friday 11-Dec).

### Two readings

| When | Reading | How to get it |
|---|---|---|
| Evening before entry | NIFTY's 10-day move: last close against the close 10 trading days earlier | `filter --entry-date YYYY-MM-DD` |
| 11:16 on the entry day | Net credit of the **400-point** condor: sold ~30-delta call and put, hedges 400 points further out. This condor is the credit test and, when the credit is rich, the trade | `strikes --expiry YYYY-MM-DD` |

### Decision table

| 10-day move | Credit of the 400-point condor | Decision | Profit target |
|---|---|---|---|
| within ±2% | 180 points or more (45% of width or more) | **400-point condor** | 60% of credit |
| within ±2% | 160 to 180 points (40% to 45%) | **300-point condor** | 50% of credit |
| within ±2% | below 160 points (below 40%) | no condor (minimum-credit floor) → **put credit spread** rule below | 50% of its credit |
| beyond ±2% | any | no condor → **put credit spread** rule below | 50% of its credit |

What the evening reading already tells the user:

- within ±2%: a trade is expected; the credit at entry decides the width (or a skip, if it is under the floor).
- beyond ±2%: no condor this month; the put credit spread rule decides (`filter` prints its verdict too).

### Put credit spread in the skipped months (adopted 27-Oct-2026)

| Reading (evening before entry) | Decision |
|---|---|
| Condor skipped, 10-day move above +2.5% **and** the last 5 days added +1% or less (the rally has stalled) | **Skip the month**: nothing traded |
| Condor skipped, any other case (rise with a strong last 5 days, move 2–2.5% either way, any fall, credit under the floor) | **Put credit spread**: sell the ~20-delta put, buy the put **200 points** lower |

| Rule | Value |
|---|---|
| Entry, daily check, time exit, size | same as the condor: Monday 11:16, 15:16 check, expiry minus 18 days, 1 lot |
| Profit target | 50% of the spread's own credit |
| Stop-loss | minus 100% of the spread's own credit |
| Fallback strikes | same rule as the condor (move the spread, then widen the hedge) |
| Shadow line | price and log the same sold put with a **300-point** hedge every time |
| Config | `FWD_PCS_DELTA`, `FWD_PCS_WIDTHS` = [200], `FWD_PCS_ALT_WIDTHS` = [300], `FWD_PCS_RISE_PCT`, `FWD_PCS_MIN_5D_PCT`, `FWD_PCS_TP_FRACTION` |

Backtest 2021–26 (1 lot, net, the 30 months the condor rule skips; `output/iron_condor/put20_credit_spread_all_skipped_filters.xlsx`, `output/iron_condor/combined_ic_plus_put20_spread.xlsx`):

| | 200-point (chosen) | 300-point (shadow; review in 6–12 months) |
|---|---|---|
| Put spread trades / net | 24 / ₹13,212 | 24 / ₹18,842 |
| Won–lost / max drawdown / worst | 21–3 / −₹1,891 / −₹1,891 | 21–3 / −₹2,573 / −₹2,573 |
| Average credit | 30 points (≈ ₹2,000 a lot) | 42 points |
| Largest possible loss per lot (65) | ≈ ₹11,000 (2.2% of ₹5L, 3.7% of ₹3L) | ≈ ₹16,800 (3.4% of ₹5L, 5.6% of ₹3L) |
| Profit ÷ average largest loss | 1.20× | 1.12× |
| Condor + put spread | 61 trades ₹1,03,880, DD −₹5,523 | 61 trades ₹1,09,510, DD −₹5,523 |

Why 200 and not 300: 300 points makes about ₹5.6k more over six years, but only because each trade carries about 50% more risk; per rupee at risk it is slightly worse, and its largest loss breaks the 2–3% rule. Same reasoning as 400 vs 600 for the condor; review both widths together.

Small print: the 5-day filter was chosen on these 30 months; only 3 put spreads lost, so the stop is barely tested; the profit per trade is small (≈ ₹550), so fills matter. 2019–20 out of sample (lot 75, 5-day filter, corrected 29-Oct): 200-point 16 trades +₹5,965, 13–3, drawdown −₹5,281; 300-point 16 trades +₹7,278, drawdown −₹7,028. Losers Jul-19, Sep-19 and Sep-20 (falls of 3–6%). Mar-2020 (no price) and Apr-2020 (only a few odd trades on the put strikes) could not be tested. With the 4 condors of those years: 20 trades +₹12,963, drawdown −₹5,281 (200-point). Leg-by-leg detail of every put spread: `output/iron_condor/pcs_trade_details.xlsx`.

**Size (user decision, 29-Oct-2026): 1 lot.** The put spread needs about half the margin of the 400-point condor, but 2 lots would carry a largest possible loss of about ₹22,000 (7.4% / 5.5% / 4.4% of ₹3L / ₹4L / ₹5L) – outside the 2–3% limit, like the 600-point condor. Backtest at 2 lots: 2021–26 rulebook ₹1,17,094 with the same −₹5,523 drawdown, but 2019–20 put-spread drawdown −₹10,562 and worst trade −₹8,974. Revisit at the 6–12-month review with real fills; 2 lots fit 3% only from an account of about ₹7.4L. If the user asks again, give these numbers; sizing is the user's call.

### Same for both widths

| Rule | Value |
|---|---|
| Entry | Monday, 11:16, next-month expiry (43 DTE for Tuesday expiries) |
| Sold strikes | ~30 delta call and put; fallback rule if a strike has no price |
| Stop-loss | P&L at or below minus 100% of the credit |
| Daily check | once, at 15:16; order is stop-loss, then target, then time exit |
| Time exit | last trading day on or before expiry minus 18 days |
| Size | 1 lot; no adjustment, no re-entry |
| Gap-up exit | off; log every day NIFTY opens 1% or more above the previous close |

### Config names behind the table

| Value | Setting in `strategies/iron_condor/config.py` (shared values such as times, lot sizes and holidays live in `shared/config.py`) |
|---|---|
| 400 points: the credit-test condor | `FWD_SIGNAL_WIDTH` |
| 400 points: the condor traded on rich-credit months (a list; add 600 to paper trade both) | `FWD_WIDE_WIDTHS` |
| ±2% for the wide condor | `FWD_WIDE_MOVE_PCT` |
| 45% of width (180 points) | `FWD_WIDE_MIN_CREDIT_PCT` |
| ±2% for the 300-point condor (was ±1.5% until 11-Oct-2026) | `FWD_NARROW_MOVE_PCT` |
| 40% of width (160 points) | `FWD_MIN_CREDIT_PCT` |
| 60% target | `FWD_WIDE_TP_FRACTION` |
| 300 points, 50% target, 100% stop, 18 days | `HEDGE_WIDTH`, `TP_FRACTION`, `SL_FRACTION`, `EXIT_DTE` |

### Shadow log: the earlier rule

The earlier rule is kept for comparison: a 300-point condor whenever the 10-day move is within ±2.5% (`SKIP_IF_10D_MOVE_PCT`), 50% target, same stop and exits. Every month, also record what it would have done.

| Forward-test decision | Earlier rule | What to log |
|---|---|---|
| 300-point condor | 300-point condor | One row; both rules agree |
| 400-point condor | 300-point condor | The real 400-point row, plus a shadow row for the 300-point condor |
| Skip | 300-point condor | A skip row, plus a shadow row for the 300-point condor |
| Skip | Skip | A skip row only |

A shadow row holds the 300-point condor's strikes and 11:16 prices and has `shadow` in `notes`. Run the daily `check` for it too, so its exit and P&L can be compared later.

### Backtest of this rule set

1 lot, net of costs, NSE official closes for the 10-day move, 60% target on the 400-point trades. The first table is the rule being forward-tested; the second compares hedge widths on the same months. Files: `output/iron_condor/variants_400_500_600_corrected.xlsx` (29-Oct, with the corrections), older `output/iron_condor/six_variant_comparison.xlsx`, `output/iron_condor/risk_reward_400_vs_600.xlsx`.

| Period | Trades (400 / 300) | Net P&L | Max drawdown | Worst trade | Win rate | Profit factor |
|---|---|---|---|---|---|---|
| 2021–26 | 37 (18 / 19) | ₹90,667 | −₹5,523 | −₹5,523 | 78% | 5.94 |
| 2019–20 | 4 (2 / 2) | ₹7,040 | −₹1,986 | −₹1,986 | 75% | 4.54 |
| 2019–26 | 41 (20 / 21) | ₹97,707 | −₹5,523 | −₹5,523 | 78% | 5.8 |

Earlier rule (shadow log) on the same data: 2021–26 45 trades, ₹69,855, drawdown −₹7,527; 2019–26 60 trades, ≈ ₹62,300, drawdown −₹18,795.

| Condor on the 18 rich-credit months (2021–26, same 37 trades in total) | Net P&L | Max drawdown | Profit factor | Largest possible loss on one rich-month trade (lot 65) |
|---|---|---|---|---|
| **400-point (chosen)** | ₹90,667 | −₹5,523 | 5.94 | about ₹13,600 |
| 500-point (not chosen) | ₹1,06,462 | −₹5,523 | 6.81 | about ₹17,900 |
| 600-point (more profit, more risk; review in 6–12 months) | ₹1,22,477 | −₹5,523 | 7.63 | about ₹22,500 |

The drawdown is identical because it comes from a 300-point trade. No rich-credit month in the backtest lost more than about ₹1,600 at 400 points (about ₹2,000 at 600), so the last column has never been tested. 2019–20 was only run at 400 points.

### Why 400 points and not 600: risk to reward

600 points gives the better profit in the backtest. 400 points is chosen because its risk is lower. The two trade the same months; only the 17 rich-credit trades differ.

| On the 17 rich-credit months | 400-point (chosen) | 600-point |
|---|---|---|
| Net P&L | ₹59,061 | ₹88,271 |
| Winners / losers | 14 / 3 | 15 / 2 |
| Average win / average loss | ₹4,407 / −₹879 | ₹6,068 / −₹1,372 |
| Average credit | 191.5 points | 254.1 points |
| Largest possible loss per condor | 208.5 points, about ₹13,600 | 345.9 points, about ₹22,500 |
| Loss at the 100% stop (= the credit) | about ₹12,400 | about ₹16,500 |
| Credit ÷ largest possible loss | 0.92 | 0.74 |
| Six-year profit ÷ largest possible loss | 5.2× | 4.7× |
| Largest loss as % of ₹3L / ₹4L / ₹5L | 4.5% / 3.4% / 2.7% | 7.5% / 5.6% / 4.5% |
| Account needed to stay within 3% / 2% | about ₹4.5L / ₹6.8L | about ₹7.5L / ₹11.2L |

- The 600-point condor collects 33% more credit but can lose 66% more. Per rupee at risk it is slightly worse, so the extra profit is a bigger trade, not a better one.
- The user's rule is that one trade's largest possible loss stays within 2–3% of the account. 600 points breaks it anywhere in ₹3–5L; 400 points meets it from about ₹4.5L.
- The 300-point middle tier can lose about ₹10,400 a lot (2.1% of ₹5L).

### Small print behind the numbers

Quote these whenever the user asks how reliable the backtest is. README section 1b has the same list.

**Months with no result**

| Month | Why it is missing | Effect |
|---|---|---|
| December 2022 (trade 24) | Breeze has no option data | It would have been a 300-point trade (move −0.09%, StockMock credit 177.7 points = 44.4%). StockMock shows a loss of ₹1,925 before costs. Counting it: 2021–26 about ₹83.5k, 2022 a small losing year (about −₹1.5k), drawdown about −₹5.8k |
| May 2023 (trade 29) | No Breeze price for the 400-point call hedge at 11:16 | None: move +2.23%, skipped anyway |
| April-2026 expiry (entry 16-Mar-2026) | Not in the trade list | None: move −9.2%, skipped anyway |

**Readings on the ±2% line**

| Trade | 10-day move | What happened |
|---|---|---|
| 35 (November 2023, stop-loss) | +2.01% | Skipped by 0.01. At 2.00% it is a 300-point trade losing ₹7,243: total about ₹78.5k, drawdown about −₹7.4k |
| 38 (February 2024) | +2.01% | Skipped; harmless (+₹126 at 400 points) |
| 43 (July 2024) | +2.05% | Skipped; a +₹1,937 winner missed |
| 4 (April 2021) | +1.96% | Traded, 400-point, +₹2,469 |
| 31 (July 2023) | +1.96% | Traded, 300-point, +₹2,328 |

The data source decides these. With Breeze's last-traded close, trade 35 read +1.99% and trade 31 +2.11%, and the same rule showed ₹76,284 with a −₹9,752 drawdown. Use NSE's official close only.

**Credits on the 160-point floor and the 180-point line**

| Trade | Credit (% of 400) | What happened |
|---|---|---|
| 30 (June 2023) | 160.2 points (40.05%) | In by 0.2 of a point; second-largest loss, −₹3,731 |
| 31 (July 2023) | 162 points (40.5%) | In; +₹2,328 |
| 45 (September 2024) | 158.6 points (39.6%) | Out; a +₹859 winner. The call-hedge price looks like a bad print |
| 53 (May 2025) | 45.7% | Closest 400-point trade; +₹3,645 (+₹2,400 at 300 points) |
| 22 and 55 | 44.4% and 44.5% | Just under 45%, so 300-point; both lost, and less than at 400 points |

**What the rule does not fix**

- The worst trade, August 2026 (trade 67, −₹5,523), passes every test: move −0.07%, credit 43.6%. It is the drawdown.
- 2019–20 barely tests the rule: only 4 of 23 months pass the credit floor.
- The four numbers (2%, 45%, 40%, 60% target) were chosen on this data, and the rule trades about six times a year. Treat the backtest as an upper bound.
- No slippage is included: with 0.5 point per leg 2021–26 is ₹77,669; with 1 point ₹69,609.
- Maximum loss per lot (lot 65): about ₹13,600 for the 400-point condor and ₹10,400 for the 300-point one. The user's limit is 2–3% of the account, so a rich-credit trade needs an account of about ₹4.5L or more. Say so if the account or the lot size changes.
- If the user asks about going back to 600 points, give both sides: more profit in the backtest, but a largest possible loss of about ₹22,500 a lot, outside the 2–3% limit for ₹3–5L. The agreed plan is to review the width after 6–12 months of forward testing, with real fills and margin.
- Widening the 300-point limit from ±1.5% to ±2% added six trades worth +₹4,382 (four winners; losers 22 and 55), with the same drawdown.

### Robustness checks (28-Oct-2026)

Run on the whole rulebook (condor + 20-delta / 200-point put spread), including 2019–20, which the rules were never fitted on. None of them changed a rule. The walk-forward, delta, target and reshuffle rows were measured before the 29-Oct corrections; their conclusions do not depend on them. Files: `output/iron_condor/walk_forward_rulebook_thresholds.xlsx`, `output/iron_condor/put_spread_15_20_25_delta_2019_2026.xlsx`, `output/iron_condor/put_spread_target_exitdte_5day_2019_2026.xlsx`, `output/iron_condor/rulebook_2019_2026_fallback_slippage_thin_credit.xlsx`.

| Check | Result | Verdict |
|---|---|---|
| Whole rulebook 2019–26 (corrected 29-Oct) | 81 trades, ₹1,16,843, max drawdown −₹5,523, no losing year; 2019–20 alone 20 trades +₹12,963 | Holds out of sample |
| Drawdown to plan for | Reshuffling the 80 trades into 20,000 random orders: median worst drawdown −₹6.8k, 1 in 10 −₹11.1k, 1 in 20 −₹12.9k, 1 in 100 −₹16.8k; about 1 path in 4 has a losing year | Plan for about −₹12–13k a lot, not −₹5.5k |
| Walk-forward (900 threshold versions: 10-day limit 1.5–2.5%, rich line 43–47%, floor 36–42%, rise 2–3%, 5-day limit 0.5–1.5%) | All 900 profitable in 2021–23, 2024–26 and 2019–20. Fit 2021–23 → 2024–26: best-fitted ₹60.6k vs current ₹68.2k; fit 2024–26 → 2021–23: ₹28.5k vs current ₹29.7k | Re-optimising does not help; keep the thresholds |
| One threshold at a time | Each step moves 2021–26 by about ±₹3–5k, except a 10-day limit of 2.25–2.5%, which lets in the Nov-2023 stop-loss (drawdown −₹5.5k → −₹9.1k) | ±2% is the line not to widen |
| Sold-put delta | 2019–26: 15Δ ₹6.3k, 20Δ ₹21.8k, 25Δ ₹20.4k; 25Δ/300 best in 2021–26 (₹29.3k) but −₹1.8k with a −₹18.6k drawdown in 2019–20 | 20Δ is the only delta solid in both periods |
| Put-spread target and exit day | Target 40% ≈ 50% (₹21.7k vs ₹21.8k); 60% or more doubles the 2021–26 drawdown; 21 or 25 DTE earn less than 18 | Keep 50% and 18 DTE |
| Slippage per leg (corrected 29-Oct) | 0.5 pt: 2021–26 ₹93.0k; 1 pt: ₹82.1k (drawdown −₹6.0k), still no losing year. Break-even: condor ≈ 5 pts/leg, put spread ≈ 2.2 pts/leg. The live half bid-ask of the 20Δ/200 spread was ≈ 1.3 pts/leg (27-Oct) | Put spread needs limit orders near mid |
| Put spread instead of the condor in calm months | ₹4.0k on the 36 condor months of 2021–26 (drawdown −₹9.2k) vs ₹85.7k for the condors | The condor is right in calm months |
| Fallback strikes for the put spread | Adds May-19 and May-24 (300-pt); everything else unchanged. Mar-2020 (no prices) and Apr-2020 (a few odd trades on the put strikes) untestable | Apply the same fallback rule live |

How to use this live:

- **Stop-test levels to suggest** (the user decides): a drawdown beyond about ₹13,000 a lot, or average slippage above 1 point per leg. Average slippage above about 2 points per leg on the put spread means it no longer earns.
- **Log the put spread's fill against its mid price** at entry and exit. That is the number that decides whether it is worth trading.
- If the user wants to change a threshold, point to the walk-forward: re-fitted thresholds did worse on new data than the current ones. Widening the 10-day limit beyond ±2% is the one change with a known cost.
- **Robust is not the same as safe.** No rich-credit condor and few put spreads lost much in eight years, the March-2020 crash could not be tested for the put spread, and the out-of-sample evidence is 21 trades. The forward test is the real test.
- **User decision (28-Oct-2026):** no credit filter on the put spread. 9 of the 10 thin-credit months were 2019–20, where the fixed 400-point width made the ratio low. Do not propose it again.

### Data corrections (29-Oct-2026) and what they mean live

A leg-by-leg check of the backtest found four problems; all figures above include the fixes.

| Fix | What was wrong | Live lesson |
|---|---|---|
| Lot size, Feb–Jun 2021 expiries | The backtest used 50; NSE kept 75 until the Jun-2021 expiry (circular FAOP47854). Lot table fixed (now `shared/config.py`) | The lot that counts is the contract's own lot (NSE changes apply by expiry). Take it from the broker's contract details |
| Sep-2024 entry | The 400-pt call hedge (and the 500/600-pt ones) showed old quotes with zero volume, priced above a nearer strike → credit 158.6 (put spread). Realistic 180.45 = 45.1% → 400-pt condor (+₹942) | A stale far-strike price can flip the decision at the 160 / 180 lines. Use live bid/ask; compare with the neighbouring strikes |
| Mar-2024 expiry, 300-pt put spread | The 20650 PE was an old quote, so the 300-pt spread "collected" less than the 200-pt one | Same check: a wider spread must collect more |
| Entry-day 15:16 check | The put-spread simulator skipped the entry day's 15:16 check (the condor engine had it). No 2021–26 trade changed; Apr-2020's put prices turned out to be unusable | Run `check` at 15:16 on the entry day too – a target or stop can hit the same afternoon |

Files: `output/iron_condor/pcs_trade_details.xlsx` (every put spread, legs, volumes, daily path), `output/iron_condor/combined_ic_plus_put20_spread.xlsx` (Changes sheet), `output/iron_condor/variants_400_500_600_corrected.xlsx`.

### Batman: tested, not adopted (13-Nov-2026)

A Batman is a call ratio spread plus a put ratio spread. Both versions were backtested on 2021–26 with the condor's entry rules: Monday 11:16 at
43 DTE, a 15:16 check, target = stop = 4% of the capital the trade uses. Neither replaces the condor rule (37 trades, ₹90,667, drawdown −₹5,523).
Details: README §7, `strategies/batman/README.md`, summary page section "Even in its best months the hedged Batman trails the condor".

- **Unhedged** (per side buy 1 ~20Δ, sell 2 ~16Δ; one sold lot uncovered): 18 DTE ₹1,02,835 / DD −₹42,924 / worst −₹18,899; with ±2.5% ₹1,17,592 /
  −₹24,340. No entry filter or exit day fixes the drawdown, which is 4–8× the condor's.
- **Hedged** (per side buy 1 ~30Δ, sell 2 at +100, buy 1 wing at +600 from the bought leg): no filter ₹44,739 / −₹31,612; ±2% ₹78,667 / −₹12,077
  (15 DTE ₹88,179 / −₹10,644). Its best filter is the condor's own rich-month test (±2% and 400-pt credit ≥ 45%): 17 trades ₹53,829 / −₹4,996. In
  those same months the 400-pt condor made ₹64,001 / −₹1,558 and did better in 10 of 17 (`output/batman/IC_vs_hedged_batman_rich_months.xlsx`).
- **Not predictable:** the Batman beats the condor only when NIFTY moves 2–4% by the exit. Nothing known at entry predicts that – every entry
  feature has |correlation| ≤ 0.2, and budget and election months come out level.
- **Earlier stop** from the previous day's 15:00–15:15 reading, or NIFTY beyond a sold strike: cuts profit and does not lower the drawdown. The big
  overshoots come in one day from a calm reading.

If the user asks to trade a Batman instead of, or alongside, this month's condor, show these numbers. Treat it as a separate decision outside this
forward test, log it in `notes` as a deviation if they do it anyway, and do not re-run these tests unless asked.

### Covered call: tested, not adopted (19-Nov-2026)

The idea: hold NIFTYBEES and sell 1 lot of a NIFTY call each month on the condor's dates. Tested on 2021–26 plus 2019–20. Figures are for the sold calls only,
1 lot of 65 (README §7; summary page section "Covered call on NIFTYBEES"; `output/iron_condor/covered_call_*.xlsx`).

- **Best rule:** ~16Δ call at 43 DTE; skip the month after a 10-day rise above 2%; 50% target; buy back when NIFTY closes at the strike; 18-DTE time
  exit. 2019–26: 58 trades, ₹1,20,820, no losing year, booked drawdown −₹8,211. By year 2019–26: ₹6.4k / 12.7k / 12.2k / 5.5k / 14.9k / 26.9k / 21.7k /
  20.5k (2026 to Sep), i.e. ≈ 0.5–1.9% a year on the BEES held.
- **Didn't help:** 30Δ / 20Δ / 12Δ, earlier or premium-based stops, a call spread, rolling to next month, delta switching by VIX or after falls, a
  softer filter, and the current-month call from month start to expiry (₹1k / −₹55k drawdown).
- **User decision (19-Nov-2026):** not adopted. One lot needs ≈ ₹15–17L of NIFTYBEES (65 NIFTY units) for ≈ 1% a year; with less, most of the call
  is naked. Do not propose it again unless the user asks. If the user asks about it, show these numbers and treat it as a separate decision outside
  this forward test.

### What to do with this live

- When the 10-day reading is within about 0.1 of ±2%, say so and show the two closes used.
- When the 400-point credit is within a few points of 160 or 180, say so and let the user confirm the leg prices before deciding.
- If a hedge is priced oddly against its neighbouring strike, flag it as a possible bad print; it can move the credit across the floor (see "Data corrections" – the backtest had two such months).
- Check the credit ladder before deciding: the 300, 400 (and 500/600 if logged) condor credits, and the 200/300 put-spread credits, must rise with the width. A wider spread collecting less, or a far strike priced above a nearer one, means a stale price – use bid/ask or the neighbouring strikes.
- The credit is only known at 11:16, so an evening reading inside ±2% is not yet a decision on the width.
- Do not present the backtest results as what to expect.

## Hard rules

- **Never place, modify or cancel orders.** If a Zerodha Kite MCP is connected, use read-only tools only (for example `get_ltp`, `get_quotes`, `get_ohlc`, `get_historical_data`, `get_positions`). Never call `place_order`, `modify_order`, `cancel_order` or any GTT tool, even if asked mid-session. If the user wants to go live, that is a separate decision they make outside this skill.
- The strategy allows **no adjustments, re-entry, quantity change or extra entry filters**. If the user wants to deviate, say so and log it as a deviation in `notes`. Do not quietly do it.
- Do not give a recommendation to trade. State what the rules say and what the numbers are.
- Never paste or print `.env` contents or the Breeze session token.

## Files

- `journal/forward_trades.csv`: one row per forward-test trade. Create it by copying `assets/forward_trades_template.csv` if missing.
- `journal/forward_daily.csv`: one row per daily check, created by `check --log`.
- `chat_edition/`: the chat/mobile version of this skill (no repo, no internet; the user or a read-only Kite connector supplies
  closes and quotes). Rebuild after any change to the rules, lot size or holiday list (each December):
  `python .claude/skills/nifty-ic-forward-test/chat_edition/build_chat_skill.py` → `chat_edition/nifty-ic-chat.zip`, then ask the user to
  re-upload it in claude.ai (Settings → Capabilities → Skills). Its journal lines use the same columns as `forward_trades.csv`.
- Run all commands from the repo root. `journal/` is in `.gitignore` (the repo is public), so the journal stays on this machine and is never committed.

## Workflow

### 1. Planning a cycle: `plan`

```
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py plan --expiry YYYY-MM-DD
```

Shows the entry date and the time-exit date (expiry minus the configured exit DTE, moved back to the previous trading day on holidays, weekends and Muhurat sessions). The calendar uses the NSE holiday list in `shared/config.py` (`NSE_HOLIDAYS`). If `plan` warns that a year has no holiday list, refresh it first (below), or pass a known holiday as `--holiday YYYY-MM-DD`.

Holiday list:

```
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py holidays            # show NSE's list and what would change
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py holidays --write    # update NSE_HOLIDAYS in shared/config.py
```

It reads the F&O trading holidays from NSE's website. Run it without `--write` first and show the user the difference. `--write` edits `shared/config.py`, so do it only when the user agrees, then run `python tests/smoke_test.py` and commit. Refresh it each January (NSE publishes the next year's list in December) and after any special holiday announcement. A date NSE marks `*` is a Muhurat session: tell the user it must also be in `MUHURAT_DAYS`.

Monthly expiries move to the previous trading day when the Tuesday is a holiday, so take the expiry date from NSE's listed expiries (the `strikes` command rejects a date that is not listed and prints the listed ones).

The entry date is `ENTRY_DTE` calendar days before expiry (`shared/config.py`). NIFTY monthly expiries have been on Tuesday since Sep-2025, so the entry is 43 DTE: the Monday six weeks before expiry. If that Monday is a holiday, the entry moves to the next trading day (42 DTE). The old 42-45 DTE window belonged to Thursday expiries and is no longer used.

If `plan` prints a NOTE that the expiry is not on the configured weekday, find out why before going on:

- The expiry was moved for a holiday: keep the entry date `plan` prints (the usual Monday).
- NSE changed the expiry day: stop and tell the user. `ENTRY_DTE` and `EXPIRY_WEEKDAY` in `strategies/iron_condor/config.py` (and the README rule) must be updated first, and that is the user's decision.

### 2. Evening before entry: `filter`

```
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py filter --entry-date YYYY-MM-DD --show
```

Prints NIFTY's 10-day move and two verdicts:

- **FORWARD-TEST RULE:** `TRADE` (width decided at entry by the credit), `TRADE ONLY IF RICH` (the wide condor only if the 400-point credit reaches the rich line at entry, else skip; not used while both move limits are ±2%) or `SKIP`.
- **earlier rule (shadow log):** TRADE or SKIP.

It also prints the 5-day move, India VIX (NSE's daily index file, "India VIX" row; fallback `data/shared/india_vix_daily.csv`) and, on the line "if the condor is skipped (rule C)", the verdict: SKIP the month (5-day filter), DOUBLE CALENDAR (VIX ≥ 15), CALL CALENDAR (VIX < 15 after a 10-day rise > +2%) or NO TRADE.

It then prints the **India VIX 10-day change**: the VIX close before the entry day against the VIX close 10 trading days earlier (the same two days as the NIFTY 10-day move), in %, with RISING / FALLING. Record it in the journal column `vix_chg10d_pct` on every row of the cycle (trade, skip and shadow rows). It is a note for the double-calendar study (11-Dec-2026: the DC did much better in VIX-rising months, but still worse than the condor) – **not a rule**: never let it change the decision or suggest trading on it.

Report all of them. When the forward-test rule says SKIP for the condor, the rule C verdict decides; when that says SKIP or NO TRADE, the month is skipped: record a journal row with a note so the skip is visible later. If the earlier rule would have traded, it still needs its shadow row at entry time.

Where the closes come from:

- **Default: NSE's website.** The script reads NSE's public daily index file (one small CSV per trading day, `ind_close_all_DDMMYYYY.csv`) for the last 11 sessions and takes the "Closing Index Value" of the "Nifty 50" row. That is NSE's official close (the last-30-minute average), the same figure the backtest file now holds; it is not the last traded value a broker's daily candle may show. No login and no Breeze token are needed. The file for a day appears in the evening, so run the check after about 18:30, or on the entry morning.
- **Cross-check or alternative: Kite connector.** If a Zerodha Kite MCP is connected, `get_historical_data` (NIFTY 50, daily) is a read-only second source. Save its `date,close` rows to a CSV and pass `--closes-file <path>`. A broker's daily close can differ from NSE's official close by several points; if the two disagree near a limit, the NSE figure decides.
- **Fallback: `data/shared/nifty_daily.csv`.** Used only when NSE cannot be reached, and the script prints a WARNING. The file holds NSE official closes up to the last `python shared/scripts/fetch_index_nse.py` run; check its last date before trusting the result. `--source nse` or `--source csv` forces one source.

Always pass `--entry-date` so that only closes before the entry day are used, the same as the backtest. Report the two closes and dates the script printed. If it warns that the latest close is stale, do not judge the result.

### 3. Entry at 11:16

The rules call for ~30-delta sold CE and PE and bought legs `HEDGE_WIDTH` points further out, with the README fallback if a strike has no price. The script works this out from NSE's option chain:

```
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py strikes --expiry YYYY-MM-DD --save journal/entry_quotes_N.csv
```

It prints the five strikes nearest 0.30 delta on each side (Black-Scholes delta from the bid-ask mid, the same method as the backtest's `select_strikes.py`), then prices the 400-point condor (the credit test, and the trade when the credit is rich) and the 300-point condor, and prints:

- the **forward-test decision**: 400-point condor, 300-point condor or SKIP, with the reason (10-day move and the 400-point credit as points and as a percentage of width);
- what the **earlier rule** would do, for the shadow log;
- for each width: the four legs with bid and ask, the credit at those prices and at bid/ask, the target (60% for the 400-point condor), the stop and the maximum loss. The 400-point block is both the credit test and the trade.

It always prints a **LEVEL CHECK** line: NIFTY's distance from 22,500, with a warning at ±20% (re-check widths and credit lines before trusting the 180/160-point test).

When the condor decision is SKIP it prints the **rule C** block: the 5-day move, India VIX (`--vix X` overrides), the decision, and:

- for a double-calendar month: the four legs – `sell_ce` / `sell_pe` in the expiry month, `buy_ce` / `buy_pe` at the same strikes in the next monthly expiry (read from NSE's chain for that expiry) – with bid, ask, the far-month bid-ask as % of mid, the debit at mid and at bid/ask, the target (+50%) and stop (−100% of the debit). Strikes whose far-month bid-ask is wider than 3% are skipped (NOTE lines); in practice it lands on a round 500/100 strike. If no pair passes it says FALLBACK and the 200-point put spread below is the trade;
- for a call-calendar month: `sell_ce` in the expiry month and `buy_ce` at the same strike in the next monthly expiry, with the far-month bid-ask, the debit (= the maximum loss), target (+50%) and stop (−100% of the debit). If no strike passes the 3% gate it says NO TRADE this month (the put spread stays a shadow line);
- the 20-delta put spreads (200-point and 300-point) – CHOSEN only as the double-calendar fallback, otherwise shadow log.

The 10-day and 5-day moves are worked out from NSE closes before the entry day; `--move X.XX --move5 Y.YY` override them. If a hedge has no usable price the README fallback is applied and noted. If the 400-point condor cannot be priced at all, the credit test cannot be made: say so and let the user decide from broker quotes.

Limits to state when reporting it:

- NSE's website chain lags the market by a few minutes, and outside market hours it is the last snapshot (the script warns when it is more than 10 minutes old). Run it at about 11:16 on the entry day. Earlier runs are a preview only.
- A strike flagged WIDE has an unreliable price and delta. Show the neighbouring strikes from the table so the user can prefer a liquid one.
- The script points to the strikes the rules give. The user decides the strikes and confirms prices in the broker terminal.

Then:

- Use read-only Kite quotes if available to confirm bid, ask and LTP for all four legs. Otherwise use the script's output or ask the user.
- Flag a hedge whose bid-ask spread is wide or whose price is at or above its sold leg (the README calls out BAD_PRICE and the slippage risk on the 300-pt hedges).
- Write the trade row: strikes, `paper_px_*` (the paper fills, using the 11:16 prices), `bidask_*`, `filter_move_pct`, `rule_decision` (400 / 300 / SKIP), `hedge_width`, `credit_400_pts`, `credit_300_pts` and `earlier_rule_decision` (`credit_500_pts` and `credit_600_pts` stay empty unless those widths are added to `FWD_WIDE_WIDTHS`).
- A double calendar row: `structure` = DC, `sell_ce` = `buy_ce` = the call strike, `sell_pe` = `buy_pe` = the put strike, `expiry` = the sold (front) expiry, `back_expiry` = the bought expiry, `paper_px_*` = the four prices (buy legs at the back-month prices), `hedge_width` empty. Every row: `vix_entry`, `vix_chg10d_pct` (from `filter`), `nifty_entry`, and `margin_rs` = Kite's basket margin for the position (ask the user once per structure).
- A call calendar row: `structure` = CC, `sell_ce` = `buy_ce` = the call strike, `sell_pe` / `buy_pe` and their prices empty, `expiry` = the sold (front) expiry, `back_expiry` = the bought expiry, `paper_px_sell_ce` / `paper_px_buy_ce` = the two prices, `move_5d_pct` filled. Daily `check`: `--sce` front price, `--bce` back price, no put prices.
- A put credit spread row (rule C fallback, or a shadow row in a VIX < 15 month – including every call-calendar month – with `rule_decision` = SHADOW): leave `sell_ce` / `buy_ce` and their prices empty, fill `sell_pe` / `buy_pe`, `structure` = PCS, `hedge_width` = 200, `move_5d_pct`, `pcs_credit_200_pts` and `pcs_credit_300_pts`. For a condor row, `structure` = IC.
- If the earlier rule would have acted differently (traded when this rule skips, or a 300-point condor when this rule takes the 400-point condor), add the shadow row for its 300-point condor.
- A 300-point condor month: `strikes` also prints the **IRON FLY – SHADOW LOG** block (four legs with bid/ask, credit, target, maximum loss). Add a
  shadow row: `trade_id` = the cycle id + `S`, `rule_decision` = SHADOW, `structure` = IF, `hedge_width` = 700, `sell_ce` = `sell_pe` = the centre
  strike, `buy_ce` / `buy_pe` = the wings, `paper_px_*` and `bidask_*` from that block, plus the cycle's filter / VIX columns. (No other shadow row
  is needed in such a month: the earlier rule also trades the 300-point condor.)

Paper fills are optimistic. Always record real bid and ask (`bidask_*` as "bid/ask") at entry and `exit_bidask_*` at exit next to the fills, so `fills` and `account` can measure the real slippage against the backtest's 0.5 pt per leg (improvement 1).

### 4. Daily check at 15:16: `check`

The first check is on the entry day itself (15:16), as in the backtest engine.

```
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py check --trade-id N \
  --sce <sold CE> --bce <bought CE> --spe <sold PE> --bpe <bought PE> \
  --open <NIFTY open today> --prev-close <previous close> --log
```

Prices are the 15:16 prices of the four legs. For a double calendar pass `--sce` / `--spe` = the sold (front-month) legs and `--bce` / `--bpe` = the bought (back-month) legs: the script sees `structure` = DC and uses P&L = value now − debit, target +50% and stop −100% of the debit. For a put credit spread leave out `--sce` / `--bce`: the script sees the empty call legs in the journal row and uses the spread's own 50% target and 100% stop. For the iron fly shadow row pass its four prices as usual: the script sees `structure` = IF and uses the 20% target with no stop (and prints no account line, as for every shadow row). The script reads the hedge width from the journal row and uses the matching profit target (60% for a condor 400 points wide or more). It prints credit, P&L, the target and stop levels and one action:

| Action | Meaning |
| --- | --- |
| STOPLOSS | exit all four legs |
| TARGET | exit all four legs |
| TIME | last trading day on/before expiry minus exit DTE: exit all four legs |
| GAP_UP | only when `GAP_UP_EXIT_PCT` is set in config, and never on the entry day |
| HOLD | do nothing |

After the action it prints an **ACCOUNT** line (improvement 6): closed paper P&L from the journal, the account drawdown including today's mark, and the review line (₹15,000 per lot). At the line it says REVIEW LINE REACHED: tell the user plainly and suggest pausing new entries until they review.

The order is stop-loss, then target, then time exit. Checks are once a day at 15:16 with no intraday monitoring. A loss can therefore exceed 100% of credit. Report it as it is.

Pass `--open` every day while a condor is open (`--prev-close` is optional: without it the script takes the previous close from NSE), even with the gap-up exit off. The README asks to log every gap-up at or above the threshold and what a 15:16 exit would have done. Gap-downs must **not** trigger an exit.

### 5. Closing a trade

When an exit action fires and the user has exited, fill `exit_date`, `exit_reason` and the four `exit_px_*` columns in `forward_trades.csv`. Then run:

```
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py export-ref --trade-id N
```

(For a put credit spread or a double calendar it stops with a message: the backtest reference files hold condors only, so those stay in the journal.)

### 6. Fills, margin and the account: `fills`, `account` (improvements 1 and 6)

```
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py fills --trade-id N
python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py account
```

`fills` compares each paper fill with the bid/ask mid at entry and exit (cost in points per leg; positive = paid away), totals it in rupees and per leg per fill against the backtest's 0.5 pt, and shows the result as % of `margin_rs`. `account` lists the closed traded rows, the account drawdown against the review line, the average real slippage (with a warning when it is worse than 0.5 pt – then the backtest should be re-run at that slippage), the margins logged per structure, and the shadow lines' total. Run `account` at each cycle's entry and after every exit. For a condor it prints the rows for `data/iron_condor/reference/ic_reference_trades.csv` and `data/iron_condor/reference/ic_reference_legs.csv`. It does not write to them. Show the output, and append only if the user agrees. After that follow README section 5.8 and 5.10, step 5: `python strategies/iron_condor/scripts/download.py`, then `python strategies/iron_condor/scripts/backtest.py`, and compare the forward fills with the backtest's prices for the same trade. `qty_stockmock` is informational only, and the engine uses `config.LOT_SIZES`.

## Reporting style

Keep answers short and numeric. For a check, give: action, P&L in points and as a percent of credit, distance to target and stop, days to the time exit. For a review across trades, show the daily and trade journals as a table, and separate paper P&L from backtest P&L for the same dates.

## Known gaps

- The 10-day filter follows the README: last close before the entry day versus the close 10 trading days earlier, either direction. If the README definition changes, update `cmd_filter` in the script.
- The forward-test rule set lives only in the skill script and `strategies/iron_condor/config.py`. `backtest.py` still runs the earlier rule, so after a trade is exported for reconciliation the backtest's 300-point result is the shadow comparison, not a check of a 400-point trade unless it is run with `--hedge 400`.
- The rule's thresholds were chosen on backtest data and it trades about five times a year. Do not present its backtest results as what to expect.
- NSE's index file URL (`NSE_INDEX_URL` in the script) can change or be blocked. If the script falls back to the local CSV more than once, tell the user so the source can be fixed.
- Today's NIFTY open for the gap-up log is not in NSE's file until the evening. Take it from a read-only Kite quote or ask the user.
- `plan` treats weekdays as trading days except the holidays in config (`NSE_HOLIDAYS`, `EXTRA_HOLIDAYS`, `MUHURAT_DAYS`), because `data/shared/nifty_trading_days.csv` only covers past dates. A holiday announced after the last `holidays --write` is missed until it is refreshed.
- NSE's holiday and option-chain addresses are unofficial website endpoints and can change or be blocked. If `holidays` or `strikes` fails, say so and fall back to NSE's holiday page or broker quotes; do not guess.
- Forward-test sample sizes are tiny. One month proves nothing, so do not draw conclusions about the strategy from a single cycle.
