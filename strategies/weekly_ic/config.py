"""Weekly iron condor settings (user request 10-Dec-2026). A SEPARATE strategy from the monthly condor (strategies/iron_condor):
own trade sets, strike sets, reports, summary page and (later) skill. Only the 1-minute candle cache, calendar, index closes,
lot tables, price rule and costs are shared (shared/). NOT adopted - being tested.

Structure: sell the ~SOLD_DELTA call and put of a weekly expiry at 11:16, buy the call HEDGE pts higher and the put HEDGE pts lower;
1 lot at the weekly lot size (shared/config.py WEEKLY_LOT_SIZES). One check a day at 15:16 incl. the entry day: stop if P&L <=
-SL_PCT% of the credit, else target if P&L >= TP_PCT%, else time exit on the timing's exit day at 15:16.
First runs (user, 10-Dec-2026): each hedge width on its own, every week, NO credit test and NO filters.

Timings (TIMINGS, one trade set each; the user has not fixed the days yet):
  mon_fri  entry Monday 11:16 (next trading day if a holiday), exit Friday 15:16 of the same week (previous trading day if a holiday);
           expiry = the first weekly expiry after that Friday (Tuesday expiries: 8 -> 4 DTE; Thursday expiries: 10 -> 7 DTE)
  exp_exp  entry 11:16 on the first trading day after a weekly expiry, on the NEXT weekly expiry, held to its expiry day (exit 15:16
           that day): 6 -> 0 DTE
  13_6     entry as exp_exp but on the expiry AFTER next; exit the day after the expiry in between (13 -> 6 DTE; one condor at a time)
"""
import os

from shared.config import *            # noqa: F401,F403  (shared settings, re-exported)
from shared.config import _IDX, OUTPUT_ROOT, DATA_DIR

STRATEGY        = "weekly_ic"
OUTPUT_DIR      = OUTPUT_ROOT / STRATEGY                     # output/weekly_ic/
TRADE_SETS_DIR  = DATA_DIR / STRATEGY / "trade_sets"         # data/weekly_ic/trade_sets/trades_<timing>.csv
STRIKE_SETS_DIR = DATA_DIR / STRATEGY / "strike_sets"        # data/weekly_ic/strike_sets/strikes_<timing>.csv

TIMINGS = {
    "mon_fri": "Monday 11:16 -> Friday 15:16, first weekly expiry after that Friday",
    "exp_exp": "day after a weekly expiry 11:16 -> next weekly expiry day 15:16",
    "13_6":    "day after a weekly expiry 11:16, expiry after next -> day after the expiry in between 15:16",
}
FIRST_ENTRY = "2021-01-01"        # default period (user, 10-Dec-2026: 2021 - Nov-2026 first, 2019-20 later as out-of-sample)
LAST_ENTRY  = "2026-11-30"

SOLD_DELTA   = float(os.environ.get("WIC_DELTA", 0.30))      # Black-Scholes delta at 11:16 from the option's own price
HEDGE_WIDTHS = [150, 100]                                    # each width is run on its own
TP_PCT       = float(os.environ.get("WIC_TP", 50))           # % of the credit
SL_PCT       = float(os.environ.get("WIC_SL", 100))          # % of the credit

# strike search: candidates SEARCH_AROUND strikes either side of a Black-Scholes estimate (spot at 11:16, India VIX close before entry
# scaled by the skew factors), extended up to MAX_EXTEND_ROUNDS times while the target delta is not bracketed
SEARCH_AROUND     = 2
MAX_EXTEND_ROUNDS = 4
CE_VOL_FACTOR, PE_VOL_FACTOR = 0.85, 1.15     # OTM calls trade below India VIX, OTM puts above (same as the monthly make_trades)
# fallback when a side has no usable 11:16 price (or the hedge is priced >= the sold leg): move the whole spread -50/+50/-100/+100,
# then widen the hedge +50/+100 (same order as the monthly condor); every leg needs candles on >= MIN_COVER of the days held
FALLBACK_SHIFTS      = _IDX["fallback_shifts"]
FALLBACK_HEDGE_EXTRA = _IDX["fallback_hedge_extra"]
MIN_COVER            = 0.9
SLIP_PTS             = 0.5                    # slippage per leg per fill for the report's slippage line
# real-trade price rule of analysis/rule_search.py (same minutes as the weekly DC): entry = last real trade (volume > 0) within ENTRY_FRESH_MIN
# before 11:16, else the first within ENTRY_FRESH_MIN after; 15:16 check = last real trade within CHECK_FRESH_MIN (else the check is skipped)
ENTRY_FRESH_MIN      = 15
CHECK_FRESH_MIN      = 60
