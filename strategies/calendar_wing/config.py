"""Calendar + wing ("CW") strategy – rules agreed with the user 5-Dec-2026, NOT backtested yet when written.

Per side (call and put), at the condor's entry (Monday 11:16, 43 DTE, front = next-month expiry of the condor):
  SELL 2 lots of the front-month ~30Δ option  (strikes = the double-calendar VIX-centred strike set, reused: its candles are cached)
  BUY  1 lot of the front-month option WING points further out (the "wing"; 100 first, 200 next)
  BUY  1 lot of the SAME strike as the sold leg in the next monthly expiry (back month, ≈ 71–80 DTE)
One check a day at 15:16 (entry day included); exits all 6 legs; time exit on the last trading day on/before front expiry − 18 days.

The net premium is a DEBIT (≈ 150–300 pts), so TP / SL cannot be a % of "credit". TP_SL_MODE says what the % refer to:
  maxprofit : % of the model maximum profit at the time-exit date (Black-Scholes, every leg at its own entry IV, spot grid ±15%)  <- user's rule, 5-Dec-2026
  debit     : % of the net debit paid
  capital   : % of the capital used  (MARGIN_K × NIFTY × lot; MARGIN_K must be set from a real margin sample)
"""
import os

ENTRY_WEEKS = int(os.environ.get("CW_ENTRY_WEEKS", 6))   # 6 = Monday 43 DTE (condor timing); 5 = Monday 36 DTE (user 5-Dec-2026: "35 DTE", back month ≈ 64 DTE)
os.environ["DC_ENTRY_WEEKS"] = str(ENTRY_WEEKS)            # the reused double-calendar cycle builder reads this
os.environ.setdefault("DC_IV_GUESS", "vix")   # the reused double-calendar strike candidates were centred with India VIX (must be set before its config loads)

from shared.config import *            # noqa: F401,F403
from shared.config import ROOT, OUTPUT_ROOT, DATA_DIR

STRATEGY   = "calendar_wing"
OUTPUT_DIR = OUTPUT_ROOT / STRATEGY
SUFFIX     = ("" if ENTRY_WEEKS == 6 else f"_e{ENTRY_WEEKS}") + ("" if float(os.environ.get("CW_DELTA", 0.30)) == 0.30 else f"_d{round(float(os.environ['CW_DELTA']) * 100)}")        # output / wings file suffix for a non-default entry timing
STRIKE_SETS_DIR = DATA_DIR / STRATEGY / "strike_sets"
DC_STRIKE_SETS_DIR = DATA_DIR / "double_calendar" / "strike_sets"   # the sold / back strikes are reused from the double calendar

BASE_SETS   = os.environ.get("CW_SETS", "dc30_w6_fbv,dc30_w6_fbv_2019_2020").split(",")   # 2021-26 and 2019-20 (out of sample)
WING        = int(os.environ.get("CW_WING", 100))
TP_SL_MODE  = os.environ.get("CW_MODE", "maxprofit")
TP_PCT      = float(os.environ.get("CW_TP", 50))
SL_PCT      = float(os.environ.get("CW_SL", 100))
EXIT_DTE    = int(os.environ.get("CW_EXIT_DTE", 18))
EXIT_SUFFIX = "" if EXIT_DTE == 18 else f"_x{EXIT_DTE}"        # output suffix of the filter studies for another time exit
MARGIN_K    = float(os.environ.get("CW_MARGIN_K", 0))    # capital used = MARGIN_K × NIFTY × lot; 0 = unknown (capital mode unavailable)
SOLD_LOTS   = 2
# Strike grid for the SOLD strike (and so the wing and the back-month leg): 100 = round-hundred strikes only (user 5-Dec-2026: 50-pt strikes are
# illiquid, far-month legs especially); 50 = the double-calendar strike set as it is.
STEP        = int(os.environ.get("CW_STEP", 100))
SOLD_DELTA  = float(os.environ.get("CW_DELTA", 0.30))        # 0.15 = user variant 6-Dec-2026 (sell 15Δ, 300-pt wing)
DELTA_BAND  = (0.20, 0.40) if SOLD_DELTA == 0.30 else (SOLD_DELTA - 0.06, SOLD_DELTA + 0.06)                  # a round strike must have its own-IV delta inside this band
N_RANKED    = 4                              # round strikes per side (nearest 30Δ by a Black-Scholes estimate) whose entry candles are fetched
# wing fallback when the exact wing strike has no usable 11:16 price: wing + these offsets, in this order (wing stays >= STEP)
WING_FALLBACK = (-100, 100) if STEP >= 100 else (-50, 50, -100, 100)
