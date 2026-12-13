#!/usr/bin/env bash
# Weekly iron condor data, one timing after another (strike search, then the legs at 150 and 100-pt hedges). All steps of one run share
# one daily budget (BUDGET, default 4,800 of Breeze's 5,000 calls), so the script stops cleanly when today's calls are used up - run it
# again with the next day's token and it continues (everything already cached is skipped).
# Needs today's Breeze session: python shared/scripts/login_url.py, then BREEZE_SESSION in .env.
#   bash strategies/weekly_ic/scripts/download_all.sh                  (timings exp_exp mon_fri 13_6, in that order)
#   bash strategies/weekly_ic/scripts/download_all.sh mon_fri          (one timing)
set -uo pipefail
cd "$(dirname "$0")/../../.."
source .venv/bin/activate
if [[ $# -gt 0 ]]; then TIMINGS=("$@"); else TIMINGS=(exp_exp mon_fri 13_6); fi
LOG=$(mktemp)
left=${BUDGET:-4800}
used() { grep -o "API calls this run: [0-9]*" "$LOG" | tail -1 | grep -o "[0-9]*$" || echo 0; }
step() {   # step <description> <python args...>; returns 2 when the budget ran out
  (( left > 50 )) || { echo "Today's budget is used up - run again tomorrow with a new token."; return 2; }
  echo "=== $1 (budget $left) ==="; shift
  : > "$LOG"
  IC_CALL_LIMIT=$left python "$@" | tee "$LOG"; rc=${PIPESTATUS[0]}
  left=$(( left - $(used) ))
  [[ $rc -eq 2 ]] && { echo "Daily limit reached - run again tomorrow with a new token."; return 2; }
  [[ $rc -ne 0 ]] && { echo "Step failed (exit $rc) - see above."; exit $rc; }
  return 0
}
for t in "${TIMINGS[@]}"; do
  [[ -f data/weekly_ic/trade_sets/trades_$t.csv ]] || python strategies/weekly_ic/scripts/make_trades.py --timing "$t" | tail -2
  if [[ ! -f data/weekly_ic/strike_sets/strikes_$t.csv ]]; then
    step "$t: strike search" strategies/weekly_ic/scripts/select_strikes.py --timing "$t" || exit 0
  fi
  step "$t: candles 150 + 100-pt hedges" strategies/weekly_ic/scripts/download.py --timing "$t" || exit 0
done
echo "All requested timings downloaded ($left calls left today). Tell Claude 'weekly IC data downloaded'."
