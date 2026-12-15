#!/usr/bin/env python3
"""Offline iron fly test with the fake Breeze client: partial data is refused, download -> restart -> backtest -> Excel.
Writes only to a temporary folder.   Run from the project root:  python tests/iron_fly_smoke_test.py"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = "strategies/iron_fly/scripts/"


def run(cmd, env):
    r = subprocess.run([sys.executable] + cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"FAILED {cmd}\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}")
    return r.stdout


tmp = Path(tempfile.mkdtemp(prefix="fly_smoke_"))
(tmp / "data" / "shared").mkdir(parents=True)
for f in ("nifty_daily.csv", "india_vix_daily.csv", "nifty_trading_days.csv"):
    shutil.copy(ROOT / "data" / "shared" / f, tmp / "data" / "shared" / f)
env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "tests" / "fake_breeze"), str(ROOT)]), IC_DATA_DIR=str(tmp / "data"),
           IC_OUTPUT_DIR=str(tmp / "out"), IC_PAUSE_SEC="0", BREEZE_API_KEY="t", BREEZE_API_SECRET="t", BREEZE_SESSION="t")
assert "0 of 94 cycles priced" in run([S + "backtest.py"], env)
first = run([S + "download.py", "--entry", "mon"], env)
assert "Done." in first, first[-1500:]
assert "API calls this run: 0" in run([S + "download.py", "--entry", "mon"], env), "restart should skip cached data"
# a missing day must remove the trade, not shorten it
cache = tmp / "data" / "shared" / "cache"
before = run([S + "backtest.py"], env).split("entry fri")[0]
assert "'download'" not in before and "entry mon: 0 of" not in before, before
victim = sorted(d for d in cache.iterdir() if "2026-09" in d.name and d.name.endswith("CE") and len(list(d.iterdir())) > 5)[0]
sorted(victim.iterdir())[-1].unlink()
assert "'download': 1" in run([S + "backtest.py"], env).split("entry fri")[0]
assert (tmp / "out" / "iron_fly" / "IRONFLY_backtest_w1000.xlsx").exists()
shutil.rmtree(tmp)
print("iron fly smoke test OK")
