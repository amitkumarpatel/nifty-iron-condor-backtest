#!/usr/bin/env bash
# Rulebook condor at a 35-38 DTE entry (Monday 5 weeks before the expiry week) with a time exit at 11 DTE.
# Trade set w5 (data/iron_condor/reference/ic_trades_w5.csv, 93 trades, id = ENTRY month YYMM). Needs today's Breeze session
# (python shared/scripts/login_url.py first). Only the condor part of the rulebook (400 / 300-pt hedges); put spreads / DC are not part of this test.
#
#   bash strategies/iron_condor/analysis/download_w5_entry35_exit11.sh
#
# Restart-safe: cached data is skipped. If the daily limit (5,000) stops it, run the same command again tomorrow.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source .venv/bin/activate
SS=data/iron_condor/strike_sets
EXIT=11

if [[ ! -f $SS/strikes_d30_w5.csv ]]; then
  echo "=== Step 1: pick ~30-delta strikes at the 35-DTE entry (~1,400 API calls) ==="
  python strategies/iron_condor/scripts/select_strikes.py --trade-set w5 --ce-delta 0.30 --pe-delta 0.30 --around 3 --step 50 --name d30_w5
fi
echo "=== Step 2: candle calls needed (exit ${EXIT} DTE) ==="
for h in 400 300; do
  echo "--- hedge $h"; python strategies/iron_condor/scripts/download.py --trade-set w5 --strike-set d30_w5 --hedge $h --exit-dte $EXIT --dry-run | tail -1
done
read -r -p "Download now? [y/N] " ok
[[ "$ok" == "y" || "$ok" == "Y" ]] || { echo "Stopped before downloading."; exit 0; }
for h in 400 300; do
  echo "--- hedge $h"; python strategies/iron_condor/scripts/download.py --trade-set w5 --strike-set d30_w5 --hedge $h --exit-dte $EXIT
done
python strategies/iron_condor/scripts/download.py --trade-set w5 --index 2>/dev/null || true
echo "Done. Tell Claude 'w5 data downloaded'."
