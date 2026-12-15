"""Iron fly settings (user's rules of 13-Dec-2026). Shared settings come from shared/config.py and are re-exported here.

Base rule: sell 1 lot at-the-money CE + PE, buy CE and PE 1,000 points away, next-month expiry; one check a day
at 15:16 (entry day included, stop before target); target = stop = 2% of the capital used; time exit 18 DTE.
Two entry days: "mon" = the condor's Monday at 11:16 (43 DTE for Tuesday expiries, 45 for the older Thursday ones) and
"fri" = the Friday before it (46 / 48 DTE), entered at 15:16 (user, 13-Dec-2026: "after 3 pm"; same candle as the daily check).
"""
import os

from shared.config import *            # noqa: F401,F403
from shared.config import ENTRY_TIME, ROOT, OUTPUT_ROOT, SHARED_DATA_DIR

STRATEGY   = "iron_fly"
OUTPUT_DIR = OUTPUT_ROOT / STRATEGY
REF        = ROOT / "data" / "iron_condor" / "reference"
CYCLE_FILES = [REF / f for f in ("ic_trades_2019_2020.csv", "ic_reference_trades.csv", "ic_trades_apr26.csv", "ic_trades_oct_nov26.csv")]

ENTRIES    = {"mon": 0, "fri": -3}     # calendar days from the condor's Monday
ENTRY_TIMES = {"mon": ENTRY_TIME, "fri": os.environ.get("FLY_FRI_TIME", "15:16")}   # entry minute
WING       = int(os.environ.get("FLY_WING", 1000))
CENTRE     = os.environ.get("FLY_CENTRE", "spot")      # spot | forward (round-100 strike nearest to NIFTY / to the future's price)
CENTRE_STEP = 100                      # round-100 strikes: the 50s trade thinly six weeks out
EXIT_DTE   = int(os.environ.get("FLY_EXIT_DTE", 18))
TP_PCT     = float(os.environ.get("FLY_TP", 2))        # % of the capital used
SL_PCT     = float(os.environ.get("FLY_SL", 2))
# Fallbacks when a leg has no price at the entry minute: next-nearest round strike for both sold legs, then a wing 50 / 100 pts nearer or further
CENTRE_SHIFTS = [0, 100, -100]
WING_SHIFTS   = [0, 100, -100, 50, -50]

# Capital used per trade = ESTIMATE (historical margins are not in the data): worst loss at expiry (wing - credit) + exposure margin of
# 2% of the contract value on each of the two sold lots. Replace with a real Kite basket margin when one is available.
EXPOSURE_PCT = 2.0


def capital_used(spot, lot, credit, wing=None):
    return ((wing or WING) - credit) * lot + 2 * EXPOSURE_PCT / 100 * spot * lot
