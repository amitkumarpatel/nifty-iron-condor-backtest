#!/usr/bin/env bash
# Rulebook condor (400 / 300-pt hedges) at a 49-50 DTE entry (Monday 7 weeks before the expiry week, trade set w7) with exit 25 DTE, and a
# 56-57 DTE entry (Monday 8 weeks before, trade set w8) with exit 32 DTE. 2021-26 only. Needs today's Breeze session
# (python shared/scripts/login_url.py first). Restart-safe; the 5,000 calls/day limit may need two days.
#   bash strategies/iron_condor/analysis/download_w7_w8_entry49_56.sh
set -euo pipefail
cd "$(dirname "$0")/../../.."
source .venv/bin/activate
SS=data/iron_condor/strike_sets
run() { # run <trade-set> <strike-set> <exit-dte> [--dry-run]
  for h in 400 300; do echo "--- $1 hedge $h exit $3"; python strategies/iron_condor/scripts/download.py --trade-set "$1" --strike-set "$2" --hedge $h --exit-dte "$3" ${4:-}; done; }
echo "=== w7 (49-50 DTE -> 25): counts ==="; run w7 d30_w7 25 --dry-run
if [[ ! -f $SS/strikes_d30_w8.csv ]]; then
  echo "=== pick ~30-delta strikes for w8 (~1,300 API calls) ==="
  python strategies/iron_condor/scripts/select_strikes.py --trade-set w8 --ce-delta 0.30 --pe-delta 0.30 --around 3 --step 50 --name d30_w8
fi
echo "=== w8 (56-57 DTE -> 32): counts ==="; run w8 d30_w8 32 --dry-run
read -r -p "Download now? [y/N] " ok
[[ "$ok" == "y" || "$ok" == "Y" ]] || { echo "Stopped before downloading."; exit 0; }
run w7 d30_w7 25
run w8 d30_w8 32
echo "Done. Tell Claude 'w7 / w8 data downloaded'."
