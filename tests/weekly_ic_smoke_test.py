#!/usr/bin/env python3
"""Offline end-to-end test of the weekly iron condor (strategies/weekly_ic): trades -> strikes -> download -> restart -> backtest,
with a Black-Scholes fake Breeze (tests/fake_breeze_bs). Real calendar and index closes are copied into a temporary data folder;
your real data/ and output/ are untouched.   Run from the project root:  python tests/weekly_ic_smoke_test.py"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = "strategies/weekly_ic/scripts/"


def run(cmd, env):
    print("$", " ".join(cmd))
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout, r.stderr)
        sys.exit(f"FAILED: {' '.join(cmd)}")
    return r.stdout


def main():
    tmp = Path(tempfile.mkdtemp(prefix="wic_smoke_"))
    (tmp / "data" / "shared").mkdir(parents=True)
    for f in ("nifty_trading_days.csv", "nifty_daily.csv", "india_vix_daily.csv"):
        shutil.copy(ROOT / "data" / "shared" / f, tmp / "data" / "shared" / f)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "tests" / "fake_breeze_bs"), str(ROOT)]),
               IC_DATA_DIR=str(tmp / "data"), IC_OUTPUT_DIR=str(tmp / "out"), IC_PAUSE_SEC="0",
               BREEZE_API_KEY="test", BREEZE_API_SECRET="test", BREEZE_SESSION="test")
    per = ["--from", "2024-03-01", "--to", "2024-03-31"]
    for timing in ("exp_exp", "mon_fri", "13_6"):
        run([sys.executable, S + "make_trades.py", "--timing", timing] + per, env)
        out = run([sys.executable, S + "select_strikes.py", "--timing", timing], env)
        assert "trades with both sides: " in out, out
        out = run([sys.executable, S + "download.py", "--timing", timing], env)
        assert "candle calls" in out, out
        out = run([sys.executable, S + "download.py", "--timing", timing, "--dry-run"], env)
        assert " 0 candle calls" in out, "restart should skip cached data: " + out
    out = run([sys.executable, S + "backtest.py"], env)
    import pandas as pd
    for timing in ("exp_exp", "mon_fri", "13_6"):
        f = tmp / "out" / "weekly_ic" / f"WIC_{timing}.xlsx"
        assert f.exists(), f
        sm = pd.read_excel(f, "Summary").dropna(subset=["width"])
        assert set(sm.width) == {150, 100} and (sm.n > 0).all(), sm
        st = pd.read_csv(tmp / "data" / "weekly_ic" / "strike_sets" / f"strikes_{timing}.csv")
        assert st.delta.between(0.22, 0.38).all(), st
    tr = pd.read_excel(tmp / "out" / "weekly_ic" / "WIC_exp_exp.xlsx", "Trades_h150")
    assert tr.note.fillna("").str.contains("CE spread").any(), "the missing 22450 call should move a call spread (fallback)"
    print(out[-1500:])
    print(f"\nWEEKLY IC SMOKE TEST PASSED  (temp files in {tmp})")


if __name__ == "__main__":
    main()
