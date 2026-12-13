# Weekly double calendar (NIFTY) – separate strategy, being tested

Rules agreed with the user on 11-Dec-2026. **Not adopted.** Kept apart from the monthly condor, the monthly double calendar
(`strategies/double_calendar`) and the weekly iron condor (`strategies/weekly_ic`): own folder, own reports (`output/weekly_dc/`), and
later its own summary page and skill. It **reads** the weekly IC's trade set and sold strikes (`data/weekly_ic/`, never written here) and
uses `shared/` for the candle cache, calendar, index closes, lot table, price rule and costs.

## Rules (settings in `config.py`)

| Item | Rule |
|---|---|
| Timing | The weekly IC's best timing, **Monday 11:16 → Friday 15:16** (best in the base run −₹52.3k, the TP/SL grid −₹2.8k and the ₹1L rupee test −₹31.8k). Holiday Monday → next trading day; holiday Friday → previous trading day. |
| Sold legs | The **sold week** = the first weekly expiry after that Friday (Tuesday expiries 8 → 4 DTE; Thursday expiries 10 → 6). Sell its **~30Δ call and put** – the weekly IC's strikes, picked from 11:16 prices. |
| Bought legs | The **same strikes** in the weekly expiry **two weeks later** (+14 days; 12–15 days in holiday weeks). |
| Size | 1 lot; the sold week's lot for all four legs (equal quantity – 10 weeks around a lot change have a different lot in the bought week, noted). |
| Check | One check a day at **15:16, including the entry day**. Stop before target. |
| Exits (first run) | **Target +50% / stop −100% of the net debit** (the monthly DC's rule-C exits), else time exit Friday 15:16. |
| Filters | **None** in the first run. Then: TP/SL grid, the "₹500 + charges + slippage" target, entry filters (VIX ≥ 15, VIX rising, feature scan with walk-forward) – all from the same data. |
| Fallback | If a side has no usable 11:16 price in both weeks at the IC strike (or the bought leg is not dearer than the sold one), both legs of that side move 50 pts closer, 50 further, 100 closer, 100 further – first that works. |
| Costs | `shared/pricing.order_costs`, 8 orders (entry at entry prices, exit at exit prices); slippage line 0.5 pt per leg per fill. |
| Data flag | `entry_stale_legs` / `entry_stale`: entry legs with no real trade (volume > 0) in the 15 minutes up to 11:16. Breeze writes a candle every minute even with zero volume, so an "exact" 11:16 price can be hours old – the monthly DC study found 18 of 37 entries with a stale leg (mostly the far month). Flag only; the price rule is unchanged. |

Debit = bought legs − sold legs at 11:16. P&L at a check = (bought − sold at 15:16) − debit.

**Margin / capital.** Closed on Friday, before the sold week's expiry, so the expiry-day rules (no calendar benefit, +2% extreme-loss
margin on short options) do not apply. Rough estimate for one lot at lot 65: 2% extreme-loss margin on each sold leg (≈ ₹66.8k) + a small
SPAN after the calendar benefit + the debit paid ≈ ₹75–85k; the exact figure = the four legs in a Kite basket → margin. Capital assumed
₹90k–1L as for the weekly IC.

**Price rule (12-Dec-2026, after the first run):** prices come only from candles **with volume**. Entry needs a real trade within 15 min of
11:16 (else the fallback strikes, else the week is skipped); a 15:16 check uses each leg's last real trade within 60 min before 15:16 (else that day's
check is skipped). Reason: the two-weeks-out legs are thin and Breeze fills untraded minutes with a placeholder price – e.g. 7-Apr-2025, 30-Apr 22550 CE
"960" all day with zero volume (a real price ≈ 250). `WDC_PRICE_RULE=candle` gives the old engine rule (report `..._candle.xlsx`).

## Data

The sold-week legs are already cached by the weekly IC download; the bought-week legs are new: **1,518 Breeze calls** (308 weeks,
2021 – Nov-2026; fallback strikes add a few calls after the first pass). Needs a fresh Breeze session token.

## Commands (from the repository root)

```bash
python strategies/weekly_dc/scripts/download.py --dry-run     # count calls, no login
python strategies/weekly_dc/scripts/download.py               # restart-safe; uses the shared daily call budget
python strategies/weekly_dc/scripts/backtest.py               # -> output/weekly_dc/WDC_mon_fri_b2.xlsx
python strategies/weekly_dc/scripts/backtest.py --tp 25 --sl 50   # other exits -> ..._tp25_sl50.xlsx (never overwrites the base file)
python tests/weekly_dc_smoke_test.py                          # offline end-to-end test (Black-Scholes fake Breeze)
python strategies/weekly_dc/analysis/vix_rising_filter.py     # VIX-rising filter study -> output/weekly_dc/WDC_vix_rising_filter.xlsx
python strategies/weekly_dc/analysis/capital_tp_sl.py         # target / stop as % of capital -> output/weekly_dc/WDC_capital_tp_sl.xlsx
python strategies/weekly_dc/analysis/intraday_stop.py         # the same with the stop watched during the day -> output/weekly_dc/WDC_intraday_stop.xlsx
python strategies/weekly_dc/analysis/fixed_rs_intraday.py     # fixed rupee target / stop, stop intraday -> output/weekly_dc/WDC_fixed_rs_intraday.xlsx
python strategies/weekly_dc/analysis/rule_search.py           # every filter x exit x side the data allow -> output/weekly_dc/WDC_rule_search.xlsx
python strategies/weekly_dc/analysis/candidate_checks.py      # stress tests of the rules it found -> output/weekly_dc/WDC_candidate_checks.xlsx
python strategies/weekly_dc/analysis/ic_rich_vs_dc_vix.py     # condor in rich-credit weeks vs calendar in VIX weeks -> output/weekly_dc/WEEKLY_IC_rich_vs_DC_vix.xlsx
```

## Results (12-Dec-2026, 2021 – Nov-2026, all after charges; "after slip" = 0.5 pt per leg per fill, 8 fills)

- **Candle rule (placeholder prices):** 292 trades, net −₹2,39,150, worst −₹44,754 (7-Apr-2025: bought 22550 CE booked at the placeholder 960) – not usable;
  117 entries had a stale bought leg. Kept as `output/weekly_dc/WDC_mon_fri_b2_candle.xlsx`.
- **Volume rule, complete data (re-run 12-Dec-2026 after the user downloaded the volume-rule fallback strikes):** 278 of 308 weeks entered (127 on a
  fallback strike; 30 weeks without a real-traded pair at any tried strike). TP 50% / SL 100% of debit: gross −₹26,323, costs −₹69,176 (≈ ₹249 a trade),
  **net −₹95,499, after slip −₹1,56,819**, DD −₹1.15L, worst −₹15,641 (13-Apr-2026, after the March fall), win 53%, 5 targets / 1 stop / 272 time exits;
  **every year loses** (2021 −₹0.2k, 2022 −₹7.7k, 2023 −₹13.1k, 2024 −₹27.8k, 2025 −₹17.7k, 2026 −₹29.0k). Debit avg 204 pts ≈ ₹11.2k.
  (Before the fallback data: 197 tr, net −₹64,200 – the 81 added weeks lost ≈ ₹31k more.)
- **Other exits** (net / after slip): TP 25 / SL 50 −₹86,975 / −₹1,48,295; TP 25 no stop −₹92,506; TP 15 no stop −₹1,06,866; no TP/SL −₹98,279 / −₹1,59,599;
  stop 50% only −₹92,748. Gross −₹18k … −₹38k on 278 trades in every version – no edge even before costs; four days is too short.
- **Why it loses:** NIFTY move entry → exit < 1%: 120 tr +₹88,974 net (win 68%); 1–2%: 83 tr −₹20,574; > 2%: 75 tr −₹1,63,899 (win 28%).
- **VIX ≥ 15** (the monthly rule C line, fixed in advance): 112 tr, gross +₹36,786, net +₹7,747, after slip −₹17,193, DD −₹33.1k (2021–23 −₹18.4k, 2024–26
  +₹1.2k after slip); VIX < 15: 166 tr −₹1,39,626 after slip.
- **VERDICT:** the weekly double calendar (Mon → Fri, +2-week bought legs) is not tradeable: loses before costs, −₹1.57L after costs and slippage, every year
  negative, and the bought week is thin (real fills would be worse than 0.5 pt). Not adopted; do not re-test. Untested: bought legs one week later
  (≈ 1,400 calls) – same 4-day holding, same cost problem.

### VIX-rising filter (12-Dec-2026, user request; `analysis/vix_rising_filter.py` → `output/weekly_dc/WDC_vix_rising_filter.xlsx`)

VIX rising = India VIX close before entry above its close N trading days earlier. **Pre-declared main version: N = 10** (the monthly DC study's line).
Complete data, volume price rule, after charges; "after slip" = 0.5 pt per leg per fill; luck p = random weeks of the same number.

| Filter (exit TP 50 / SL 100) | Trades | Net | After slip | Max DD | 2021–23 / 2024–26 after slip | Luck p |
|---|---|---|---|---|---|---|
| No filter | 278 | −₹95,499 | −₹1,56,819 | −₹1.73L | −₹48.4k / −₹1,08.4k | – |
| **VIX rising 10 days (main)** | 129 | −₹39,848 | −₹68,288 | −₹78.0k | −₹21.0k / −₹47.3k | 0.43 |
| VIX rising 1 / 3 / 5 / 15 / 20 days | 105–142 | −₹44.6k … +₹2.0k | −₹70.7k … −₹20.9k | | | 0.05–0.60 |
| VIX rising 10 d AND VIX ≥ 15 | 64 | −₹7,195 | −₹21,215 | −₹32.2k | −₹2.8k / −₹18.4k | 0.26 |
| VIX ≥ 15 alone | 112 | +₹7,746 | −₹17,193 | −₹33.1k | −₹18.4k / +₹1.2k | 0.03 |
| VIX jump > 10% in 5 days (found in the scan) | 46 | +₹39,299 | +₹28,919 | −₹6.4k | +₹4.8k / +₹24.1k | 0.002 |

- **The pre-declared filter fails:** "VIX higher than 10 days ago" halves the loss only by trading half the weeks – per trade it is no better than random
  (luck p 0.43–0.60 with every exit). Every plain "rising" lookback loses after slippage. Other exits (TP 25 / SL 50, hold, SL 50 only) give the same picture.
- **The one positive lead is a sharp VIX JUMP, not a rise:** VIX up more than 7.5–12.5% in 5 days (or > 10–12.5% in 3 days) is positive after slippage
  on a plateau (5-day > 7.5% 61 tr +₹22.2k; > 10% 46 tr +₹28.9k; > 12.5% 35 tr +₹18.8k), and the best of the 49 lines scanned beats shuffled P&L (p 0.009).
  Same mechanism as the monthly study: after a VIX jump the front week is rich and the calendar is cheap.
- **But it is thin:** 46 trades (≈ 8 a year), profit by entry year 2021 −₹5.1k, 2022 +₹9.3k, 2023 +₹0.7k (2 tr), 2024 −₹4.3k, 2025 +₹8.3k, 2026 +₹20.1k – 70% of
  it in 2026; walk-forward picked on 2021–23 chooses "20-day > 7.5%" and loses −₹42k on 2024–26 (picked on 2024–26 → 5-day > 10%, +₹4.8k on 16 trades in
  2021–23). ≈ ₹4.9k a year ≈ 5% on ₹1L at 0.5-pt slippage, ≈ ₹3k a year at 1 pt – below the 8% bond, on the thinnest legs of the book.
- **VERDICT:** VIX rising does not rescue the weekly DC (not adopted). "VIX jumped > 10% in 5 days" is a candidate for the shadow log only (note it in the
  journal; decide after 6–12 months), not a rule.

### Target / stop as a share of capital (12-Dec-2026, user rule; `analysis/capital_tp_sl.py` → `output/weekly_dc/WDC_capital_tp_sl.xlsx`)

Rule: **target +0.5%, stop −1% of the capital one trade needs** (0.5% a week ≈ 2% a month), on the MTM before charges, at the 15:16 check incl. the entry
day; else time exit Friday. Weekly trades never overlap, so one trade uses the whole capital. **Capital = margin estimate**, scaled with NIFTY and lot:
2% extreme-loss margin on each sold leg + 1% of notional for SPAN after the calendar benefit (assumption) + the debit (`config.py` CAP_* / MARGIN_*;
check against a Kite basket). Average ₹69.6k (2021 ₹60k, 2022 ₹53k, 2023 ₹55k, 2024 ₹48k at lot 25, 2025 ₹1.08L at lot 75, 2026 ₹94k) → median target
₹282, stop ₹565.

- **Result:** 278 trades, gross **+₹17,283** (the first positive gross of any weekly DC version), charges −₹69,361 → **net −₹52,078, after slip −₹1,13,398**,
  DD −₹1.14L, worst −₹5,780, win 50%, 188 targets / 84 stops / 6 time exits, held 1.9 days on average; **every year loses** (2021 −₹1.8k … 2026 −₹26.4k net).
- **Why:** the target is about the size of the charges (≈ ₹249 a trade). With one check a day both exits overshoot: target trades average +₹763 gross / +₹515 net,
  stop trades −₹1,491 gross (≈ 180% of the stop) / −₹1,744 net. 119 of 278 trades exit on the entry day itself – the thresholds sit inside the day's noise.
- **Neighbours** (target 0.25–1% × stop 0.5–2%, plus none): gross +₹0.3k … +₹20.1k with a target, negative without one; **0 of 25 positive after charges**
  (best target 0.25% / stop 2% −₹49,297 net); every cell has 5–6 losing years.
- **With the VIX filters:** VIX ≥ 15 112 tr net −₹8,212 / after slip −₹33,152; VIX up > 10% in 5 days 46 tr net +₹1,726 / after slip −₹8,653 (with the debit-based
  target 50% it was +₹28,919 after slip – the small capital target cuts the winners); VIX rising 10 days −₹26,986 net.
- **VERDICT:** a 0.5% / 1% capital target and stop makes the weekly DC trade often and small, and costs swallow it – worse than the debit-based exits after
  slippage on the filtered set. Not adopted.

### Stop watched during the day (12-Dec-2026, user rule; `analysis/intraday_stop.py` → `output/weekly_dc/WDC_intraday_stop.xlsx`)

Same target (+0.5% of capital) and stop (−1%), but the stop is checked every 1 / 5 / 15 minutes from 11:17 on the entry day to 15:16 on Friday; the target at
15:16 (main) or also during the day (variant). Intraday price = each leg's last REAL trade; a minute counts only if all four legs traded in the last 15 minutes
(the bought week is thin – stale prices would fire false stops). Exit at that minute's prices; charges recomputed. The 15:16-only run reproduces the earlier
result (−₹52,076 vs −₹52,078). 278 trades, after charges / after 0.5-pt slippage:

| Version | Net | After slip | Max DD | Targets / stops | Stop trade avg (gross) | Worst |
|---|---|---|---|---|---|---|
| Stop at 15:16 only (previous run) | −₹52,076 | −₹1,13,396 | −₹1.14L | 188 / 84 | −₹1,491 (≈ 180% of the stop) | −₹5,780 |
| Stop every 1 min, target 15:16 | −₹1,19,960 | −₹1,81,280 | −₹1.81L | 122 / 155 | −₹878 (113%) | −₹3,347 |
| Stop every 5 min, target 15:16 | −₹1,11,366 | −₹1,72,686 | −₹1.73L | 133 / 144 | −₹954 | −₹3,347 |
| Stop every 15 min, target 15:16 | −₹83,177 | −₹1,44,497 | −₹1.45L | 151 / 126 | −₹1,022 | −₹3,911 |
| Stop + target every 1 min | −₹47,194 | −₹1,08,514 | −₹1.09L | 199 / 79 | −₹891 | −₹3,347 |
| Stop + target every 15 min | −₹51,274 | −₹1,12,594 | −₹1.13L | 193 / 85 | −₹1,053 | −₹3,911 |

- **An intraday stop alone makes it worse:** it removes the overshoot (stop trades −₹1,491 → −₹878, worst −₹5.8k → −₹3.3k) but stops almost twice as many weeks
  (84 → 155), many of which would have recovered by 15:16 – the same finding as the weekly IC intraday stop.
- **Stop and target both intraday** is the best version (−₹47,194 net, about ₹4.9k better than 15:16), but the target then fills near its trigger: target trades
  +₹466 gross ≈ ₹216 after ≈ ₹250 charges ≈ ₹0 after slippage. 256 of 278 trades end on the entry day. Every year loses in every version.
- **With the VIX filters:** VIX ≥ 15 −₹18.4k … −₹58.2k net; VIX up > 10% in 5 days −₹6.1k … −₹26.0k net – all negative.
- **VERDICT:** watching the stop during the day does not rescue the 0.5% / 1% capital rule; the target is too small for the charges. Not adopted.

### Fixed rupee target / stop, stop watched during the day (12-Dec-2026, user request; `analysis/fixed_rs_intraday.py` → `output/weekly_dc/WDC_fixed_rs_intraday.xlsx`)

Main rule = the user's weekly rule: **target ₹500 NET** (MTM trigger = ₹500 + that trade's charges + 0.5-pt slippage ≈ ₹1,000) and **stop ₹1,000 MTM**, same
rupees every week. Stop checked every 1 or 15 minutes (last real trade of each leg, all four traded within 15 minutes) and at 15:16; target at 15:16 or also
intraday. Grid: net targets ₹250–1,500 × stops ₹1,000–3,000. 278 trades, after charges / after 0.5-pt slippage:

| Main rule ₹500 net / ₹1,000 stop | Net | After slip | Max DD | Targets / stops / time |
|---|---|---|---|---|
| Both at 15:16 only | −₹55,090 | −₹1,16,410 | −₹1.18L | 125 / 88 / 65 |
| Stop every 1 min, target 15:16 | −₹1,55,204 | −₹2,16,524 | −₹2.19L | 81 / 171 / 26 |
| Stop + target every 1 min | −₹67,326 | −₹1,28,646 | −₹1.29L | 143 / 128 / 7 |
| Stop every 15 min, target 15:16 | −₹97,949 | −₹1,59,269 | −₹1.62L | 104 / 136 / 38 |
| Stop + target every 15 min | −₹45,447 | −₹1,06,767 | −₹1.09L | 148 / 110 / 20 |

- **Every version of the main rule loses, every year.** The intraday stop again stops out weeks that would recover (stop trades ≈ −₹1,200 to −₹1,400 each).
- **With the VIX filters:** VIX ≥ 15 at 15:16 only +₹2,771 net / −₹22,169 after slip; VIX up > 10% in 5 days at 15:16 only +₹9,736 net / −₹644 after slip
  (46 tr); with an intraday stop both are negative (−₹3.2k … −₹70k net).
- **Grid:** 2 of 100 settings positive after charges, 0 after slippage. Best: ₹250 net target / ₹3,000 stop, both checked every minute: +₹13,682 net, −₹47,638
  after slip, win 83% (231 small targets vs 29 stops of ≈ −₹3,300). A big stop with a small target – and it assumes fills at the last traded price in a thin
  bought week.
- **VERDICT:** fixed rupee exits with an intraday stop do not make the weekly DC tradeable. Across all exit rules tested (debit %, capital %, fixed rupees;
  15:16 or intraday) it never beats charges plus slippage. Not adopted; do not re-test exits.

### Is there ANY rule that works? (12-Dec-2026, user request; `analysis/rule_search.py` → `WDC_rule_search.xlsx`, `analysis/candidate_checks.py` → `WDC_candidate_checks.xlsx`)

**Search:** both sides / call side only / put side only × target 10–75% or none × stop 25–100% or none × exit Wed / Thu / Fri × no filter or one entry
feature above / below a line (VIX level and 1–20-day change, NIFTY 5/10/20-day move, realised vol, VIX − RV, gap, sold-leg IV, term structure =
bought-week IV − sold-week IV, skew, cheapness, strike distance, DTE, expiry weekday) = 169,560 rules with ≥ 40 trades. Engine reproduced exactly
(278 / −₹95,499 / −₹1,56,819). All results after charges and 0.5-pt slippage per leg per fill unless stated.

- **Plain weekly DC (no filter): loses with every exit** (best −₹62,898). Put side alone: every exit loses. Call side alone, exit Wed: +₹12,392, but
  2024–26 −₹24,423.
- **Screens** (positive after slippage → both 2021–23 and 2024–26 → 1-pt slippage → ≤ 2 losing years → neighbouring lines): 29,583 → 16,147 → 13,234 →
  11,455 → 10,774 rules (9,276 call side, 1,462 both sides, 36 put side). On shuffled weeks only ≈ 2,400–2,700 pass the first three screens (95%: 4,800),
  and the best rule (₹63,246) beats the best of the shuffled searches (median ₹43k, 95% ₹54k; p 0.003 random order, 0 of 257 circular shifts) → the
  entry features carry real information in 2021–26.
- **But the search itself does not walk forward well:** rules good in 2021–23 were positive in 2024–26 only 32% of the time (avg −₹15k); the best
  2021–23 rule (call side, Fri, put-strike distance ≥ 0.8%) lost ₹46,528 in 2024–26. Picking on 2024–26 and scoring 2021–23: 72% positive.

**The two families that survive every check** (lines fixed on 2021–23 only; neighbours, 15-minute price freshness and exit staleness checked):

| Rule | Trades | After 0.5 pt | 1 pt | 2 pt | 2021–23 / 2024–26 | Max DD | Worst | Losing years |
|---|---|---|---|---|---|---|---|---|
| R4 CALL calendar only, sold call IV ≥ 14.56% (2021–23 median), exit Wed, TP 75% / SL 50% of debit | 119 (20/yr) | +₹60,843 | +₹47,553 | +₹20,973 | +₹34,154 / +₹26,689 | −₹7,633 | −₹3,819 | 1 (2024 −₹3.0k) |
| R7 DOUBLE calendar, term ≤ −0.44 vol pts (sold week's IV above the bought week's; 2021–23 30% line), exit Thu, TP 50% / SL 100% | 91 (15/yr) | +₹49,705 | +₹29,625 | −₹10,535 | +₹18,091 / +₹31,614 | −₹12,186 | −₹9,941 | 2 |
| R3 double calendar after a VIX jump ≥ 10% in 5 days (earlier lead), Fri, TP 50 / SL 100 | 46 | +₹28,916 | +₹18,536 | −₹2,224 | +₹4,813 / +₹24,103 | −₹6,379 | −₹4,947 | 2 |
| R9 the original weekly DC (no filter, Fri, TP 50 / SL 100) | 278 | −₹1,56,816 | | | −₹48,412 / −₹1,08,404 | −₹1.73L | −₹15,901 | 6 |

- R4 by year +₹18.8k / +₹10.7k / +₹4.7k / −₹3.0k / +₹11.3k / +₹18.4k; neighbours (sold IV line 12.5–17 × exit Wed/Thu/Fri × 4 exit rules) 116 of 120 positive,
  97 positive in both halves; with the original exit (TP 50 / SL 100, Fri) +₹44,346. 15-minute freshness at the checks +₹57,555. It is partly a BULLISH
  trade: weeks NIFTY rose +₹65,050, fell −₹4,207 (falls > 1%: 24 trades −₹15.3k; corr with the NIFTY move +0.30). Avg capital (margin estimate, one
  side) ≈ ₹34.7k → ≈ 30%/yr in the backtest (≈ ₹10k a year per lot).
- R7 by year +₹2.8k / +₹16.4k / −₹1.1k / −₹2.7k / +₹31.0k / +₹3.3k (2025 is most of it); neighbours (term line −1.0…+0.2) 73 of 84 positive – the textbook
  line term ≤ 0 is too loose (Fri −₹20,278, Wed +₹22,943 but −₹10,537 at 1 pt); exit Fri +₹24,117. Not directional (corr −0.15). Capital ≈ ₹69k → ≈ 12%/yr.
- **Why not tradeable yet:** both families were picked after searching 170k rules on the same six years (only the lines were set on 2021–23); the
  call-side rule leans on NIFTY's rise in 2021–26; the bought week is thin (break-even slippage ≈ 3 pts per leg per fill for R4, ≈ 1.7 for R7; live
  bid-ask unknown); the margin is an estimate; there is no out-of-sample period (weekly data start in 2021).
- **VERDICT:** the plain weekly DC is not tradeable. R4 (call calendar in high-IV weeks, Wednesday exit) and R7 (double calendar when the sold week's IV
  is clearly above the bought week's) are the only candidates – NOT adopted. Next: a 2019–20 out-of-sample run with the rules fixed exactly as above
  (needs 2019–20 weekly strikes and candles from Breeze), then paper trading.

### Condor in rich-credit weeks vs calendar in rising-VIX or VIX > 15 weeks (12-Dec-2026, user request; `analysis/ic_rich_vs_dc_vix.py` → `WEEKLY_IC_rich_vs_DC_vix.xlsx`)

Like for like: both Monday 11:16 → Friday 15:16, the same sold strikes and weeks, 1 lot, real-trade prices, TP 50 / SL 100 (of credit / debit). Filters fixed in advance: condor =
credit ≥ 45% of the hedge width (the monthly rulebook's "rich" line); calendar = VIX close before entry above its close 10 trading days earlier, OR above 15. The calendar rows reproduce
`WDC_vix_rising_filter.xlsx` exactly.

| Mon→Fri, 2021 – Nov-2026 | Weeks | Before costs, per trade | Costs, per trade | After all costs | 2021–23 / 2024–26 | Max DD | Worst week |
|---|---|---|---|---|---|---|---|
| Condor 150-pt, every week | 306 | +₹7 | ₹444 | −₹1,33,947 | −₹72,130 / −₹61,817 | −₹1,35,885 | −₹6,379 |
| **Condor 150-pt, rich credit** | 210 | +₹183 | ₹446 | **−₹55,358** | −₹32,640 / −₹22,719 | −₹57,584 | −₹6,027 |
| Calendar, every week | 278 | −₹95 | ₹469 | −₹1,56,819 | −₹48,420 / −₹1,08,399 | −₹1,72,687 | −₹15,901 |
| **Calendar, VIX rising OR > 15** | 177 | +₹113 | ₹476 | **−₹64,266** | −₹36,556 / −₹27,710 | −₹80,135 | −₹15,901 |
| Calendar, VIX > 15 only | 112 | +₹328 | ₹482 | −₹17,193 | −₹18,368 / +₹1,175 | −₹33,062 | −₹15,901 |
| Calendar, VIX rising only | 129 | −₹55 | ₹474 | −₹68,289 | −₹20,983 / −₹47,306 | −₹77,957 | −₹15,901 |

- **Both filters pick better weeks, neither pays the costs.** Rich credit lifts the condor from +₹7 to +₹183 a trade before costs (luck p 0.005), VIX > 15 the calendar from −₹95 to +₹328
  (p 0.03), but charges + 0.5-pt slippage are ≈ ₹450–480 a trade. VIX > 15 alone is +₹7,747 after charges and breaks even at ≈ 0.16 pt of slippage per leg.
- **"Or VIX rising" makes the calendar worse:** the 65 weeks it adds (VIX rising but ≤ 15) lose ₹47,073. A rise over 10 days alone is no better than random weeks (p 0.43).
- **Head to head they tie.** Weeks when both filters say yes (137): condor −₹34,880, calendar −₹31,223, condor better in 79; worst week −₹6,027 vs −₹15,901. On about the same number of
  weeks (condor's richest 30%, 108 weeks, vs VIX > 15, 112 weeks): −₹20,621 vs −₹17,193. Rich credit but no VIX week (52): condor −₹15,343, calendar −₹63,354.
- **The same bet twice:** weekly P&L correlation 0.62. Held to Friday, both earn when NIFTY moves < 1% (condor +₹67,019, calendar +₹50,440) and give it all back in the third of weeks with a
  move > 2% (−₹1,10,235 / −₹1,05,783). Using both – calendar in VIX weeks, else the condor if rich – loses ₹84,745; holding both at once ₹1,19,625.
- **Other exits and lines:** TP 25 / SL 50, hold to Friday and ₹500 net / ₹1,000 lose too (condor −₹49.6k…−₹55.5k, calendar −₹55.9k…−₹67.0k). Condor: all timings and widths, credit lines 40–55% and
  the richest 50–20% of weeks – 15 of 240 settings are above zero after costs, all either ≤ 7 trades or at most +₹2,256 with a losing half. Calendar: 9 of 124, all of them "VIX up more than
  5 / 10 / 15% in 5 days".
- **The VIX-jump lead again** (VIX up > 10% in 5 trading days): calendar 46 trades +₹28,919, both halves positive (+₹4,812 / +₹24,107), DD −₹6,379. Not a rule yet: without its best five trades
  +₹101; with the ₹500 / ₹1,000 exits −₹644; 70% of it in 2026; the rule search did not carry over between halves. The Mon→Fri condor in the same weeks +₹13,838, but the condor's other two
  timings lose ₹23–29k with that filter, so it is not a general "calm after a VIX jump" effect.
- **Why the same ideas work monthly:** the monthly condor rule earns ≈ ₹2,700 a trade before costs against ≈ ₹470 of costs (credit ≈ ₹9,300); the weekly rich-credit condor earns ₹183 against ₹446
  (credit ≈ ₹4,000). The edge is ≈ 15 times smaller, the costs are the same.
- **VERDICT:** neither is tradeable. The calendar with VIX > 15 alone came closest; the two structures are equally good (or bad) in the same weeks, and the condor has the much smaller worst week.
  Not adopted.
