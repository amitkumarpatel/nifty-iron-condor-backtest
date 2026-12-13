#!/usr/bin/env python3
"""Offline end-to-end test of the weekly double calendar (strategies/weekly_dc): weekly IC trades + strikes (Mon->Fri) -> weekly DC download
-> restart -> backtest, with the Black-Scholes fake Breeze (tests/fake_breeze_bs). The first cycle's bought call is made unavailable so the
fallback strike is used. Real calendar and index closes are copied into a temporary folder; your data/ and output/ are untouched.
Run from the project root:  python tests/weekly_dc_smoke_test.py"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(cmd, env):
    print("$", " ".join(cmd))
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout, r.stderr)
        sys.exit(f"FAILED: {' '.join(cmd)}")
    return r.stdout


def main():
    tmp = Path(tempfile.mkdtemp(prefix="wdc_smoke_"))
    (tmp / "data" / "shared").mkdir(parents=True)
    for f in ("nifty_trading_days.csv", "nifty_daily.csv", "india_vix_daily.csv"):
        shutil.copy(ROOT / "data" / "shared" / f, tmp / "data" / "shared" / f)
    miss = tmp / "missing.csv"
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "tests" / "fake_breeze_bs"), str(ROOT)]),
               IC_DATA_DIR=str(tmp / "data"), IC_OUTPUT_DIR=str(tmp / "out"), IC_PAUSE_SEC="0", FAKE_BS_MISSING=str(miss),
               BREEZE_API_KEY="test", BREEZE_API_SECRET="test", BREEZE_SESSION="test")
    W, D = "strategies/weekly_ic/scripts/", "strategies/weekly_dc/scripts/"
    run([sys.executable, W + "make_trades.py", "--timing", "mon_fri", "--from", "2024-03-01", "--to", "2024-03-31"], env)
    run([sys.executable, W + "select_strikes.py", "--timing", "mon_fri"], env)
    first = run([sys.executable, "-c", "from strategies.weekly_dc.common import cycles; c = cycles()[0]; print(c.back, c.ce, c.trade_id)"], env)
    back, ce, tid = first.split()
    miss.write_text(f"expiry,strike,right\n{back},{ce},call\n")         # the first cycle's bought call has no data -> fallback strike
    out = run([sys.executable, D + "download.py"], env)
    assert "candle calls" in out and "fallback: 1 side(s)" in out, out
    out = run([sys.executable, D + "download.py", "--dry-run"], env)
    assert " 0 candle calls" in out, "restart should skip cached data: " + out
    out = run([sys.executable, D + "backtest.py"], env)
    import pandas as pd
    f = tmp / "out" / "weekly_dc" / "WDC_mon_fri_b2.xlsx"
    assert f.exists(), f
    tr = pd.read_excel(f, "Trades")
    ok = tr.dropna(subset=["net"])
    assert len(ok) >= 3 and (ok.debit > 0).all() and ((ok.back - ok.front).astype("timedelta64[ns]").dt.days.between(12, 15)).all(), tr
    r = tr[tr.trade_id == int(tid)].iloc[0]
    assert "CE strike" in str(r.note) and r.ce != int(ce), f"cycle {tid} should use a fallback call strike: {r.to_dict()}"
    assert set(ok.reason) <= {"TARGET", "STOPLOSS", "TIME"}, ok.reason
    out2 = run([sys.executable, D + "backtest.py", "--tp", "25", "--sl", "50"], env)
    assert (tmp / "out" / "weekly_dc" / "WDC_mon_fri_b2_tp25_sl50.xlsx").exists(), out2
    print(out[-1200:])
    print(f"\nWEEKLY DC SMOKE TEST PASSED  (temp files in {tmp})")


if __name__ == "__main__":
    main()
