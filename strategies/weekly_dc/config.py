"""Weekly double calendar settings (rules agreed with the user 11-Dec-2026; NOT adopted - being tested). A SEPARATE strategy from the weekly
iron condor and from the monthly double calendar: own folder, reports, summary page and (later) skill. It reads the weekly IC's trade set
and ~30-delta sold strikes (data/weekly_ic/, never written here) and uses shared/ for the candle cache, calendar, closes, lot table, price
rule and costs.

Rules (user, 11-Dec-2026):
  timing = the weekly IC's best timing, Monday 11:16 -> Friday 15:16 ("mon_fri": best in the base run, the TP/SL grid and the ₹1L rupee test);
           next trading day / previous trading day on holidays; sold week = the first weekly expiry after that Friday (Tuesday expiries
           8 -> 4 DTE, Thursday expiries 10 -> 6)
  legs   = SELL the sold week's ~30-delta call and put (the weekly IC's strikes, picked from 11:16 prices), BUY the same strikes in the weekly
           expiry BACK_WEEKS later (2 = two weeks later, +14 days); one lot each - the sold week's lot for all four legs (equal quantity)
  exits  = one check a day at 15:16 incl. the entry day: stop if P&L <= -SL_PCT% of the net debit, else target if P&L >= +TP_PCT%,
           else time exit at 15:16 on the exit day (Friday)
  first run: no filter. A TP/SL grid, the ₹500-net target and entry filters (VIX >= 15, VIX rising, feature scan) follow from the same data.
Fallback: a side with no usable 11:16 price in BOTH weeks at the IC strike (or with the bought leg not dearer than the sold leg) moves both
legs of that side by FALLBACK_SHIFTS (outward sense, as the condor: CE + / PE -, so -50 = 50 pts closer to the money), first that works.
Margin: no expiry-day problem - the trade is closed on Friday, before the sold week's expiry (on expiry day NSE removes the calendar benefit).
"""
from shared.config import *            # noqa: F401,F403  (shared settings, re-exported)
from shared.config import DATA_DIR, OUTPUT_ROOT

STRATEGY   = "weekly_dc"
OUTPUT_DIR = OUTPUT_ROOT / STRATEGY                       # output/weekly_dc/
IC_DATA    = DATA_DIR / "weekly_ic"                       # trade set + sold strikes come from the weekly IC (read only)

TIMINGS    = {"mon_fri": "Monday 11:16 -> Friday 15:16, sold week = first weekly expiry after that Friday"}
TIMING     = "mon_fri"
BACK_WEEKS = 2                    # bought legs: the weekly expiry this many weeks after the sold week (user: two weeks later)
SOLD_DELTA = 0.30                 # the weekly IC's sold strikes (for the notes only)
TP_PCT     = 50.0                 # target, % of the net debit (monthly DC rule C exits)
SL_PCT     = 100.0                # stop, % of the net debit
FALLBACK_SHIFTS = [-50, 50, -100, 100]
MIN_COVER  = 0.9                  # both legs of a side need candles on >= 90% of the days held
SLIP_PTS   = 0.5                  # slippage per leg per fill for the report's slippage line (8 fills per trade)
PRICE_RULE = __import__("os").environ.get("WDC_PRICE_RULE", "volume")   # volume (default) | candle (engine rule: candle close, also zero-volume)
# volume rule (12-Dec-2026): the bought week is thin - Breeze fills untraded minutes with a placeholder price (e.g. 960 on a 250 call), so prices come
# only from candles WITH VOLUME: entry = last real trade <= ENTRY_FRESH_MIN before 11:16, else first real trade <= ENTRY_FRESH_MIN after;
# 15:16 check = last real trade <= CHECK_FRESH_MIN before 15:16 (else first <= ENTRY_FRESH_MIN after), otherwise that day's check is skipped
ENTRY_FRESH_MIN = 15
CHECK_FRESH_MIN = 60
STALE_TRADE_MIN = 15             # data flag only: an entry leg with no real trade (volume > 0) in the 15 min up to 11:16 is "stale"

# Capital-based exits (user, 12-Dec-2026): target = +CAP_TP_PCT% / stop = -CAP_SL_PCT% of the capital one trade needs, on the MTM before charges
# (what the broker shows), checked at 15:16. 0.5% a week ~ 2% a month. Capital = margin ESTIMATE + the debit paid, scaled with NIFTY and lot:
#   MARGIN_ELM_PCT% extreme-loss margin on EACH sold leg (2% of notional for index options) + MARGIN_SPAN_PCT% of notional for SPAN after the calendar
#   benefit (assumption) + the net debit.  ~ Rs95k at NIFTY 25,700, lot 65. Calibrate both % with a Kite basket margin of the four legs.
CAP_TP_PCT = 0.5
CAP_SL_PCT = 1.0
MARGIN_ELM_PCT = 2.0
MARGIN_SPAN_PCT = 1.0
