# Iron fly (monthly) - started 13-Dec-2026

**Status (13-Dec-2026): real prices downloaded, all-months backtest done, filters tested (Monday, 700 pts). Nothing adopted.**

## Results, every month, no filter (1 lot, after charges; net / max drawdown)

| 2021-26, 69 months | Monday 11:16, 1,000 pts | Monday 11:16, 700 pts | Friday 15:16, 1,000 pts | Friday 15:16, 700 pts |
|---|---|---|---|---|
| Target 2% / stop 2% (user's rule) | -10,209 / -18,033 | -14,350 / -19,963 | -34,716 / -41,168 | -20,536 / -25,473 |
| 4% / 4% | 26,236 / -26,968 | 21,727 / -27,105 | -25,659 / -57,809 | -24,151 / -45,471 |
| 10% / 10% | 53,660 / -38,395 | 45,452 / -17,428 | 4,015 / -47,282 | 18,453 / -30,832 |
| 15% / 15% | 88,609 / -31,302 | 70,350 / -14,230 | 29,654 / -51,424 | 36,715 / -21,633 |
| 20% / 20% | 140,081 / -22,258 | 64,810 / -15,528 | 86,327 / -32,159 | 33,762 / -21,633 |
| No target or stop, exit 18 DTE | 125,916 / -30,261 | 64,093 / -16,246 | 79,638 / -36,712 | 33,045 / -21,633 |
| same, 0.5-pt slippage (net) | 110,656 | 48,833 | 64,378 | 17,785 |
| same, 2019-20 | -12,963 / -41,118 | -16,194 / -35,768 | -23,062 / -52,162 | -19,923 / -45,015 |

Profit depends on how far NIFTY is from entry at the exit (Monday, 1,000 pts, no target or stop, 2021-26): within 1.5% 29 months +247,104;
1.5-3% 15 months +38,923; beyond 3% 25 months -160,112. Data checks: every leg traded within 15 minutes before entry; results re-run on
smoothed prices move by up to about 35,000 (2019-26 set), so small differences between settings mean nothing.

## Filters (Monday, 700-point hedges, target 15% / stop 15%; user chose this version on 13-Dec-2026)

| Filter | 2021-26: trades / net / max drawdown | 2019-20: trades / net / max drawdown |
|---|---|---|
| None | 69 / 70,350 / -14,230 | 23 / -28,873 / -41,368 |
| 10-day move within 2% | 37 / 108,024 / -7,617 | 13 / 18,048 / -26,725 |
| VIX >= 15 | 29 / 16,267 / -17,596 | 16 / -9,613 / -26,940 |
| VIX < 15 | 40 / 54,082 / -19,219 | 7 / -19,260 / -20,555 |
| Move within 2% and VIX >= 12 | 26 / 76,740 / -5,481 | 13 / 18,048 / -26,725 |

The 10-day filter helps in both periods; no VIX level does. Same 37 months, condor rule: 90,668 / -5,523 (P&L correlation 0.78).
`python strategies/iron_fly/analysis/filter_study.py` -> `output/iron_fly/filter_study_mon_w700.xlsx`.

## Fly in the condor's thin-credit months (13-Dec-2026, not adopted)

| Condor months, 2021-26 (37 trades) | Net | Max drawdown |
|---|---|---|
| Condor rule now (400-pt rich, 300-pt thin) | 90,668 | -5,523 |
| Fly when the 400-pt credit is 160-180 pts, 400-pt condor when >= 180 | 123,360 | -7,617 |
| Fly in every condor month | 108,024 | -7,617 |
| The reverse split | 75,332 | -5,902 |

Keep the 160-point credit floor: flies below it made the 2019-20 drawdown -23,592. The split was noticed on these same months and has only two
2019-20 trades to check it. `python strategies/iron_fly/analysis/fly_condor_combination.py` -> `output/iron_fly/fly_condor_combination.xlsx`.
Trade by trade: `python strategies/iron_fly/analysis/thin_months_trade_by_trade.py` (selected fly: target 20% of credit, no stop; `--tp/--sl/--base` for others) -> `output/iron_fly/IF_vs_IC300_trade_by_trade_tp20_slnone_credit.xlsx`.

Target 30% / stop 50% of the net credit (15-Dec-2026): with the 2% filter 37 / 108,234 / -6,827 (2019-20 14,711 / -22,197) = the same as holding to
18 DTE. The credit is ~510 of 700 points, so the maximum loss (~190 points) is smaller than a 50% stop (~255 points): the stop cannot fire.

## Target and stop as a % of the net credit (15-Dec-2026, not adopted)

Monday, 700-point hedges, 10-day move within 2%. The credit is ~510 of 700 points, so the maximum loss is only ~38% of the credit.

| Target / stop (% of credit) | 2021-26: net / max drawdown | 2019-20: net / max drawdown |
|---|---|---|
| **Target 20%, no stop (chosen)** | **115,239 / -6,827** | **20,786 / -22,197** |
| Target 15%, no stop | 100,960 / -6,827 | 22,004 / -17,077 |
| Target 30%, no stop | 108,234 / -6,827 | 14,711 / -22,197 |
| No target or stop (hold to 18 DTE) | 106,651 / -6,827 | 14,531 / -22,197 |
| No target, stop 20% | 87,731 / -8,516 | -7,643 |
| Target 15% / stop 15% of capital (earlier) | 108,024 / -7,617 | 18,048 / -26,725 |

Every credit-based stop cut profit and deepened the drawdown: stopped trades usually recovered, and the hedges already cap the loss.
`python strategies/iron_fly/analysis/tp_sl_credit_study.py` -> `output/iron_fly/tp_sl_credit_study_mon_w700.xlsx`.
Every cycle 2021-26, no stop: every month TP 15% 54,612 / TP 20% 70,762 / hold 64,093 (drawdown -16,246 each); with the 2% filter 100,960 / 115,239 / 106,651
(-6,827 each). Trade by trade: `python strategies/iron_fly/analysis/full_period_tp15_tp20.py` -> `output/iron_fly/IF_full_period_2021_2026_tp15_tp20.xlsx`.

## Why the condor in rich months and the fly in thin months (15-Dec-2026)

| 2021-26, fly = target 20% of credit, no stop | Rich months (18): 400-pt IC / fly | Thin months (19): 300-pt IC / fly |
|---|---|---|
| Net | 64,001 / 54,735 | 26,667 / 60,505 |
| Worst trade = max drawdown | -1,558 / -3,257 | -5,523 / -6,827 |
| Net ÷ average maximum loss | 5.5x / 5.6x | 2.9x / 5.2x |
| Break-even distance at expiry | 3.7% / 2.6% | 3.0% / 2.4% |
| Average VIX / NIFTY move to exit | 16.0 / 1.75% | 12.8 / 1.80% |

Same size of moves in both tiers; the difference is the price of OTM options. Rich: the condor is as efficient as the fly per rupee at risk, earns more, keeps a wider
break-even and has the smaller worst loss. Thin (low VIX): the 300-pt condor collects only ~140 points with strikes 2.3% away; the ATM fly collects ~500 points with almost
the same break-even. `python strategies/iron_fly/analysis/ic_vs_if_by_tier.py` -> `output/iron_fly/IC_vs_IF_by_credit_tier.xlsx`.

## Double calendar vs fly, 2021-26 (15-Dec-2026)

| Months (2021-26) | n | Double calendar | Fly (20% target, no stop) |
|---|---|---|---|
| Rule C DC months (VIX >= 15, condor skipped) | 13 | 52,521, 13 wins / 0 losses | -9,089, 7 wins / 6 losses |
| VIX >= 15 and 10-day move > 2% | 15 | 54,727 | -17,677 |
| VIX >= 15 and 10-day move <= 2% | 14 | 13,424 | 33,943 |
| VIX < 15 and 10-day move <= 2% | 23 | 3,159 | 81,296 |
| VIX < 15 and 10-day move > 2% | 14 | -32,617 | -18,148 |

Keep the DC in the DC months; the fly belongs to calm months. `python strategies/iron_fly/analysis/dc_vs_if_2021_2026.py` -> `output/iron_fly/DC_vs_IF_2021_2026.xlsx`.

**Forward test (15-Dec-2026, user's decision):** shadow-logged – not traded – in every month the condor rulebook trades the 300-point condor
(`FWD_IF_*` in `strategies/iron_condor/config.py`; the forward-test skill's `strikes` prices it and `check` follows it with the 20% target and no stop).

## Time exit 18 vs 11 vs 4 DTE (15-Dec-2026) – keep 18

Monday, 700-pt wings, target 20% of credit, no stop, |10-day move| <= 2%; the same 92 cycles priced at every exit day (11 DTE = the Friday 11 days before
a Tuesday expiry, 4 DTE = the Friday before it).

| Exit | 2021-26 net | Max drawdown | Daily-marked DD | Worst trade | 2019-20 net / DD |
|---|---|---|---|---|---|
| **18 DTE** | **1,15,239** | **-6,827** | -11,185 | -6,827 | **20,786 / -22,197** |
| 11 DTE | 1,22,790 | -14,951 | -18,864 | -10,057 | -3,173 / -33,562 |
| 4 DTE | 1,15,255 | -13,169 | -18,255 | -13,169 | -12,706 / -41,062 |

Holding past 18 DTE was a coin flip (18 -> 11: 26 trades better, 24 worse, net -1,294) with bigger swings; out of sample it lost.
`python strategies/iron_fly/analysis/exit_dte_study.py --dte 18 11 4` -> `output/iron_fly/exit_dte_study_mon_w700.xlsx`.

## Whole rulebook: today vs the fly in place of the 300-point condor (15-Dec-2026)

| Period | Version | Trades | Net | Max drawdown | Worst trade | With 0.5-pt slippage | % a year on Rs 1.5L |
|---|---|---|---|---|---|---|---|
| 2021-26 | today | 59 | 1,53,663 | -5,523 | -5,523 | 1,41,443 | 18.1 |
| 2021-26 | fly in the 19 300-pt months | 59 | 1,87,501 | -6,827 | -6,827 | 1,75,281 | 22.1 |
| 2019-26 | today | 74 | 1,90,685 | -5,523 | -5,523 | 1,74,715 | 16.6 |
| 2019-26 | fly in the 21 300-pt months | 74 | 2,32,029 | -6,827 | -6,827 | 2,16,059 | 20.3 |

`python strategies/iron_fly/analysis/rulebook_with_fly_summary.py` -> `output/iron_fly/rulebook_current_vs_fly_2019_2026.xlsx` (by year, by structure, the 21 months).

## Rules

Sell 1 lot at-the-money CE + PE (round-100 strike nearest to NIFTY at entry), buy CE + PE 1,000 points away, next-month expiry.
One check a day at 15:16 (entry day included, stop before target), time exit 18 DTE. Two entry days: the condor's Monday at 11:16 (43 DTE) and the
Friday before it at 15:16 (46 DTE; user's choice, after 3 pm); for the Thursday expiries up to Aug-2025 the same days are 45 and 48 DTE.

| Rule (fixed before the real prices were downloaded) | Months | Target / stop, % of capital |
|---|---|---|
| A - the user's rule | every month | 2 / 2 |
| B | skip if the NIFTY 10-day move is beyond ±2% | 2 / 2 |
| C - refined | same filter | 15 / 15 |
| D | C + the condor's minimum-credit test (400-pt condor >= 160 pts) | 15 / 15 |

Capital used is an estimate: (wing - credit) x lot + 2% of the contract value on each sold lot. Replace it with a Kite basket margin.

```bash
python strategies/iron_fly/scripts/download.py --dry-run               # count the calls (no login)
python strategies/iron_fly/scripts/download.py --wing 1000 700         # needs today's Breeze session; about 3,600 calls, restart-safe
python strategies/iron_fly/scripts/backtest.py [--wing 700] [--filter]   # -> output/iron_fly/IRONFLY_backtest_w1000.xlsx
python strategies/iron_fly/analysis/screen_rules.py                    # the screening on estimated prices
python tests/iron_fly_smoke_test.py                                    # offline test
```

Estimated prices (`analysis/smile_prices.py`): a curve fitted each day through the option prices already in the cache; against real
prices left out of the fit it is typically 1-2 points off (90% within 3-6). Screening output: `output/iron_fly/screen_estimated_prices.txt`.
