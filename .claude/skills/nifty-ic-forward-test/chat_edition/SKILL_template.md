---
name: nifty-ic-chat
description: Monthly forward test (paper trading) of Amit's NIFTY iron condor rulebook, for Claude chat and mobile – no repository or internet needed. Use whenever the user mentions the iron condor, IC, forward test, paper trade, the 10-day filter, the entry at 11:16, the 15:16 check, target/stop/time exit, the double calendar or VIX rule in skipped months, the put credit spread, slippage / fills / margin, the account drawdown, the IC journal / Google Sheet, a broker orders or P&L screenshot of an IC trade, or asks "should I enter this month", "what is my IC doing", "when is the exit date", "log today's check", even without naming the skill.
---

# NIFTY iron condor forward test – chat edition

Paper trading only. Never place, modify or cancel orders. If a Zerodha Kite connector is attached, use only its read-only tools
(quotes, LTP, OHLC, historical data, instruments, positions, holdings); never an order or GTT tool, even if asked. Do not recommend
trading: say what the rules say and show the numbers. Not a licensed advisor.

Rule values built in on __BUILT__ from the backtest repo. Run `rules` at the start of a session and quote numbers from its output,
not from memory. Script: `scripts/ic_chat.py` (Python standard library only). Run it with `python3 scripts/ic_chat.py <command>`
from the skill folder.

## The rulebook (summary – `rules` prints the exact values)

__RULES__

Rule C (adopted 28-Nov-2026) decides the months the condor skips: VIX ≥ 15 → double calendar; VIX < 15 after a 10-day rise > +2% → call
calendar (added 1-Dec-2026; the put spread is shadow-logged beside it, the user picks one at the 6–12-month review; max loss = the debit, and a
fall > 2% after entry cost 70–86% of it in the backtest); other VIX < 15 months → no trade; 5-day-filter months → no trade; the put spread is
otherwise only the double calendar's fallback. Rulebook with the call calendar 2019–26: ₹1,90,685, drawdown −₹5,523. Backtest 2019–26 (1 lot, after costs; small sample, thresholds fitted – not a
forecast): ₹1,77,265, max drawdown −₹5,523 (2021–26 ₹1,43,188; 2019–20 ₹34,077) against ₹1,15,668 / −₹7,675 for the earlier IC + put spread.
Only 19 double-calendar trades decide it and live far-month fills are untested – paper-trade it first.
Iron fly shadow log (15-Dec-2026, user's decision): in a month the rule trades the **300-point condor** (thin credit), also price and log an
iron fly – sell the call and put at the round-100 strike nearest NIFTY, buy both wings 700 points out; target 20% of its own credit, **no stop**
(the wings cap the loss at about 700 − credit ≈ 190 points), same 15:16 check and 18-DTE time exit. It is **not traded**. Backtest in those
19 months 2021–26: fly ₹60,505 (16 won / 3 lost) vs the 300-point condor ₹26,667 (14 / 5); chosen on the same months, so it is compared at the
6–12-month review before anything changes.
Batman (ratio spreads) was tested on 13-Nov-2026 and NOT adopted – the condor makes more for the same or less drawdown.
Covered call on NIFTYBEES (16Δ call at 43 DTE, skip after a 10-day rise > 2%, TP 50%) was tested on 19-Nov-2026 and NOT adopted – ₹1,20,820 over
2019–26 but only ≈ 1% a year on the ≈ ₹15–17L of BEES one lot needs. Do not propose it unless the user asks.

## Where the data comes from

The chat sandbox usually cannot reach NSE. Get the inputs in this order:

1. **Kite connector, if attached** (the user logs in once a day through the link it gives – that is Zerodha's rule):
   - **Closes:** daily candles of `NSE:NIFTY 50`. These may differ by a few points from NSE's official close (an average of the
     last 30 minutes), which is what the rule uses. If the move lands within 0.1 of a threshold, ask the user to confirm the
     closes on NSE's website. India VIX: daily candles of `NSE:INDIA VIX` for the same two days as `last` and `ten` below.
   - **Option chain:** quotes (bid, ask, last) for the monthly NIFTY options of the expiry, found by searching instruments for
     that expiry. Take strikes from about 1,000 points below to 1,000 points above spot. On the entry day, pull them at or just
     after 11:16.
2. **The user** – typed numbers, a pasted table, or a screenshot of NSE's or Kite's option chain. After reading a screenshot,
   repeat the key strikes and prices back and wait for the user to confirm before deciding. Misreading one digit can flip the
   decision.

Never invent a price. If a strike is missing, say so.

## Workflow

**1. Plan the cycle** – `plan --expiry YYYY-MM-DD` prints the entry day (43 DTE Monday) and the time-exit day.

**2. Evening before entry** – the 10-day filter needs three NSE closes, all from before the entry day:
- **last:** the last close before entry;
- **five:** the close 5 trading days before that;
- **ten:** the close 10 trading days before that.

Run `filter --last C --five C --ten C --vix V --vix10 V10`, or `filter --closes "YYYY-MM-DD:close,..." --vix V --vix10 V10` with at least
11 closes (V = India VIX close before entry; V10 = India VIX close on the same day as `ten`, 10 trading days earlier). Report the verdict,
including the rule C line. If the move is inside ±2%, the width is still decided only at 11:16, by the credit.
The script also prints the **India VIX 10-day change** (V ÷ V10 − 1, RISING / FALLING) for the journal column `vix_chg10d_pct`. It is a
note for the double-calendar study of 11-Dec-2026, **not a rule** – it never changes the decision. If V10 is not available, leave it out.

**3. Entry at 11:16** – write the chain to a file with the header `strike,ce_bid,ce_ask,ce_ltp,pe_bid,pe_ask,pe_ltp` (leave a cell
blank if there is no quote). Then run:
`strikes --expiry D --spot S --chain chain.csv --time "YYYY-MM-DD HH:MM" --move X --move5 Y --vix V --vix10 V10`
It picks the ~30-delta sold strikes, prices the 400-point and 300-point condors, applies the rules and prints a JOURNAL LINE. It also prints a
LEVEL CHECK (NIFTY's distance from 22,500; at ±20% tell the user to re-check widths and credit lines).
- When the condor is skipped and VIX ≥ 15 (a double-calendar month), also get the **next monthly expiry's** chain in the same format and add
  `--back-chain back.csv --back-expiry YYYY-MM-DD`. The script prices the double calendar (sold month = the expiry, bought month = the next
  one, same strikes), skipping strikes whose far-month bid-ask is wider than 3% of mid (usually it lands on a round 500/100 strike). If none
  passes it falls back to the 20-delta/200 put spread. Journal: `structure` DC, `back_expiry`.
- A call-calendar month (VIX < 15 after a 10-day rise > +2%) needs the same `--back-chain` / `--back-expiry`; the script prices the call side
  only (journal `structure` CC, put legs empty). No fair price → no trade. Always also note the 200-pt put spread it prints as the shadow line.
- A 300-point condor month: the script also prices the **iron fly shadow** and prints a second line, the SHADOW JOURNAL LINE (trade_id
  ending in `S`, `structure` IF, `rule_decision` SHADOW). Save it as its own row. It is never the trade.
- Show the user the decision, the legs, the credit, the target, the stop and the time-exit date.
- Pass on every WARNING and CLOSE CALL line. A credit that does not rise with the width, or a far strike priced above a nearer
  one, means a stale price: check it in the broker.
- Tell the user to save the JOURNAL LINE (notes app, Google Sheet, or the repo's `journal/forward_trades.csv` later). The chat
  keeps no files between conversations. Ask for the actual paper-fill prices; if they differ, update the `paper_px_*` fields in
  the line.

**4. Daily check at 15:16** – the user pastes the journal line and the four current leg prices (from Kite quotes or typed in;
0 for the call legs of a put spread):
`check --row "<journal line>" --now "sce,bce,spe,bpe" [--open O --prev-close P] [--closed "x,y,..."]`
(double calendar: sce/spe = the sold front-month legs, bce/bpe = the bought back-month legs; call calendar: "sce,bce,0,0"; iron fly shadow row:
the four prices as usual – the script sees `structure` IF and uses its 20% target with no stop; `--closed` = the rupee results of the closed paper
trades so far, for the account line; shadow rows get no account line)
- Report the P&L (points, % of credit, ₹) and the ACTION: HOLD, STOPLOSS, TARGET or TIME.
- One check a day at 15:16; stop first, then target, then time exit.
- A gap-up of 1% or more is logged only (the exit rule is off).
- Give the DAILY JOURNAL LINE to save.
- Report the ACCOUNT line. At the review line (−₹15,000 per lot) say plainly: pause new entries and review.

**5. Closing** – on STOPLOSS, TARGET or TIME all legs close at the 15:16 prices. Ask the user to add the exit date, the reason
and the exit prices to their journal line.

**6. Fills and margin** – ask for the real bid/ask next to every paper fill (entry and exit) and, once per structure, Kite's basket margin.
`fills --legs "sell_pe:sell:122:121.5:123.5,buy_pe:buy:96:95:97" --lot 65 --margin 38000 --result -2152` shows the slippage against the mid per
leg and per fill (the backtest assumes 0.5 pt) and the result as % of margin.

## Rules to keep

- The iron fly is a shadow line only: log it, check it daily, never present it as this month's trade.
- No adjustments, re-entry, extra lots or extra filters. Do not trade the double calendar in a 5-day-filter month or when VIX < 15; the call calendar only when VIX < 15 after a 10-day rise > +2%. If the user deviates, say so and note it as a deviation in the journal
  line's `notes`.
- One month proves nothing; the backtest is not a forecast.
- Holiday lists are built in only for the years `rules` shows. In December, ask the user to rebuild the skill once NSE publishes
  next year's list.
- If the user is at their Mac, the full skill in the repo (`nifty-ic-forward-test`) fetches NSE data itself and keeps the journal.
