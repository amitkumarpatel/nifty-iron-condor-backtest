"""Double calendar settings (strategy agreed with the user 19-Nov-2026, NOT adopted – forward-test candidate against the condor rulebook).
Shared settings (folders, calendar, holidays, lot sizes, price rules, Breeze limits, costs, ENTRY_TIME / CHECK_TIME) come from
shared/config.py and are re-exported here.

Version 1 rules:
  entry  = first trading day after the previous monthly expiry, 11:16 (front month ≈ 28–30 DTE)
  legs   = sell the front-month ~30Δ call and ~30Δ put, buy the SAME strikes in the next monthly expiry (≈ 58–60 DTE); 1 lot each
  exits  = one check a day at 15:16 incl. the entry day: stop if P&L <= −SL_PCT of the net debit, else target if P&L >= +TP_PCT,
           else time exit on the last trading day on/before front expiry − EXIT_DTE days
"""
import os
from pathlib import Path

from shared.config import *            # noqa: F401,F403
from shared.config import ROOT, OUTPUT_ROOT, DATA_DIR

STRATEGY   = "double_calendar"
OUTPUT_DIR = OUTPUT_ROOT / STRATEGY                       # output/double_calendar/
STRIKE_SETS_DIR = DATA_DIR / STRATEGY / "strike_sets"     # data/double_calendar/strike_sets/strikes_<name>.csv

SHORT_DELTA = float(os.environ.get("DC_DELTA", 0.30))    # front-month delta of both strikes (Black-Scholes at 11:16)
TP_PCT      = float(os.environ.get("DC_TP", 25))         # target, % of the net debit
SL_PCT      = float(os.environ.get("DC_SL", 25))         # stop, % of the net debit
EXIT_DTE    = os.environ.get("DC_EXIT_DTE", "7")         # time exit: front expiry − N calendar days (previous trading day if needed);
#                                                           "fri1" = Friday of the week before the expiry week (4 DTE for Tuesday expiries),
#                                                           "fri2" = the Friday a week earlier (11 DTE); previous trading day if a holiday
ENTRY_WEEKS = int(os.environ.get("DC_ENTRY_WEEKS", 0))   # 0 = first trading day after the previous monthly expiry (version 1);
#                                                           N = Monday N weeks before the expiry week (6 = 43 DTE like the condor, 5 = 36 DTE;
#                                                           next trading day if a holiday) – user idea 27-Nov-2026
STRIKE_SET  = os.environ.get("DC_STRIKE_SET", f"dc{int(round(SHORT_DELTA * 100))}")
# Fallback (user request 27-Nov-2026): far-month NIFTY options six weeks out trade mainly on round strikes (NSE bhavcopy: 0 contracts on
# the strikes nearest 30Δ in many high-VIX months). When no candidate has a usable 11:16 price in BOTH months, a side may move to any
# 100-point strike whose front-month delta is inside FALLBACK_DELTA and that traded in both months (nearest SHORT_DELTA wins).
FALLBACK        = os.environ.get("DC_FALLBACK", "0") == "1"
# First IV guess that centres the candidate strikes: "0.13" (fixed, the original runs) or "vix" (India VIX close before entry, user request
# 28-Nov-2026 – in high-VIX months the 13% guess centred the search too close, giving 0.40-0.49Δ calls).
IV_GUESS        = os.environ.get("DC_IV_GUESS", "0.13")
FALLBACK_DELTA  = (0.20, 0.40)
FALLBACK_STEP   = 100
SEARCH_AROUND = 4                                         # candidate strikes each side of the Black-Scholes estimate (50-pt steps)

# monthly expiries come from the condor's trade lists (2019 .. 2026)
EXPIRY_FILES = [ROOT / "data/iron_condor/reference" / f for f in
                ("ic_trades_2019_2020.csv", "ic_reference_trades.csv", "ic_trades_apr26.csv", "ic_trades_w4.csv")]
