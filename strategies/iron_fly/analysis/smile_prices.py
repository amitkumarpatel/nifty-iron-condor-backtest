"""Estimated option prices from the strikes already in the candle cache (no Breeze calls).

For one expiry, day and minute every cached option that really traded in the last MAX_AGE minutes (volume > 0) gives an implied
volatility. A smooth curve (cubic in log-moneyness) is fitted through them together with the forward price; any strike can then be
priced. Used to SCREEN iron-fly rules before downloading; results are estimates, not a backtest.
Run:  python strategies/iron_fly/analysis/smile_prices.py     (builds the fits and prints the accuracy check)
"""
import collections
import math
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shared.calendar import index_closes, load_calendar, time_exit_day  # noqa: E402
from strategies.iron_fly import config as C  # noqa: E402
from strategies.iron_fly.common import load_cycles  # noqa: E402

MAX_AGE = 20


def ndtr(x):
    """Normal distribution function (Abramowitz-Stegun 26.2.17, error < 1e-7: below 0.01 points here); scipy is not installed."""
    a = np.abs(x)
    t = 1 / (1 + .2316419 * a)
    p = np.exp(-a * a / 2) / math.sqrt(2 * math.pi) * t * (.319381530 + t * (-.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
    return np.where(x >= 0, 1 - p, p)


QUOTES, FITS = C.OUTPUT_DIR / "smile_quotes.pkl", C.OUTPUT_DIR / "smile_fits.pkl"


def yrs(day, hhmm, expiry):
    h, m = map(int, hhmm.split(":"))
    return (datetime(expiry.year, expiry.month, expiry.day, 15, 30) - datetime(day.year, day.month, day.day, h, m)) / timedelta(days=365)


def black(F, K, T, v, call):
    sd = v * math.sqrt(T)
    d1 = np.log(F / K) / sd + sd / 2
    df = math.exp(-C.RISK_FREE_RATE * T)
    c = df * (F * ndtr(d1) - K * ndtr(d1 - sd))
    return np.where(call, c, c - df * (F - K)), df * F * np.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi) * math.sqrt(T)


def iv(px, F, K, T, call):
    lo, hi = np.full(len(K), .02), np.full(len(K), 2.0)
    for _ in range(32):
        mid = (lo + hi) / 2
        up = black(F, K, T, mid, call)[0] < px
        lo, hi = np.where(up, mid, lo), np.where(up, hi, mid)
    v = (lo + hi) / 2
    return np.where((v < .025) | (v > 1.9), np.nan, v)


def fit_at(F, K, T, call, px, deg=3):
    """Weighted robust polynomial of IV on x = ln(K/F)/sqrt(T); returns (rms price error, coefs, scale, used)."""
    v = iv(px, F, K, T, call)
    x = np.log(K / F) / math.sqrt(T)
    ok = ~np.isnan(v)
    if ok.sum() < 6:
        return None
    w = np.where(ok, black(F, K, T, np.where(ok, v, .15), call)[1], 0)
    for _ in range(3):
        co = np.polyfit(x[ok], v[ok], deg if ok.sum() >= 9 else 2, w=w[ok])
        e = np.where(np.isnan(v), 0, (np.polyval(co, x) - np.nan_to_num(v)) * w)
        s = max(1.4826 * np.median(np.abs(e[ok])), .4)
        new = ~np.isnan(v) & (np.abs(e) < 4 * s)
        if (new == ok).all() or new.sum() < 6:
            break
        ok = new
    # capped error over ALL quotes, so the forward search cannot win by throwing quotes away
    ee = np.where(np.isnan(v), 8, np.minimum(np.abs(e), 8))
    return float(np.sqrt(np.mean(ee ** 2))), co, ok, (x[ok].min(), x[ok].max())


def fit(q, T, guess):
    """q: array rows (K, is_call, price). Returns dict(F, co, rms, n, xlo, xhi) or None."""
    if len(q) < 8 or q[:, 1].sum() < 3 or (1 - q[:, 1]).sum() < 3:
        return None
    K, call, px = q[:, 0], q[:, 1] == 1, q[:, 2]
    near = np.abs(K / guess - 1) < .13
    K, call, px = K[near], call[near], px[near]
    best, centre, width = None, guess, .02
    for n, shrink in ((21, 6), (13, 6), (9, 6)):
        for F in centre * (1 + np.linspace(-width, width, n)):
            r = fit_at(F, K, T, call, px)
            if r and (best is None or r[0] < best[1][0]):
                best = (F, r)
        if best is None:
            return None
        centre, width = best[0], width / shrink
    F, r = best
    return dict(F=F, co=r[1], rms=r[0], n=int(r[2].sum()), xlo=r[3][0], xhi=r[3][1], T=T)


def price(f, K, opt):
    x = np.clip(math.log(K / f["F"]) / math.sqrt(f["T"]), f["xlo"] - .03, f["xhi"] + .03)
    v = max(float(np.polyval(f["co"], x)), .04)
    return float(black(f["F"], np.array([float(K)]), f["T"], v, np.array([opt == "CE"]))[0][0])


def condor_credit(f, spot, delta=.30, width=400):
    """Net credit (points) of the rulebook's credit-test condor (~30-delta sold legs, 400 pts wide) on a fitted curve."""
    if not f:
        return float("nan")
    tot = 0
    for o, sgn, ks in (("CE", 1, range(int(spot // 50 * 50), int(spot * 1.15), 50)), ("PE", -1, range(int(spot * .85 // 50 * 50), int(spot) + 50, 50))):
        k = min(ks, key=lambda k: abs(abs(price(f, k + 5, o) - price(f, k - 5, o)) / 10 - delta))
        tot += price(f, k, o) - price(f, k + sgn * width, o)
    return tot


def quotes():
    """{(expiry, day, hhmm): rows (K, is_call, price)} for every cached, really traded option."""
    if QUOTES.exists():
        return pd.read_pickle(QUOTES)
    keys = collections.defaultdict(list)
    for k in os.listdir(C.CACHE_DIR):
        m = re.match(r"NIFTY_(\d{4}-\d\d-\d\d)_(\d+)(CE|PE)$", k)
        if m:
            keys[m[1]].append((int(m[2]), m[3], k))
    need = collections.defaultdict(set)
    for ent in C.ENTRIES:
        for r in load_cycles(ent).itertuples():
            cal = load_calendar(r.entry_date, r.expiry)
            need[r.expiry.isoformat()] |= {d for d in cal if r.entry_date <= d <= time_exit_day(r.expiry, cal, C.EXIT_DTE)}
    out = collections.defaultdict(list)
    for n, (exp, days) in enumerate(sorted(need.items())):
        for K, o, k in keys.get(exp, []):
            for d in days:
                p = C.CACHE_DIR / k / f"{d}.csv"
                if not p.exists():
                    continue
                df = pd.read_csv(p)
                if not len(df) or "volume" not in df:
                    continue
                df = df[df.volume > 0]
                mins = df.datetime.str[11:13].astype(int) * 60 + df.datetime.str[14:16].astype(int)
                for hhmm in (C.ENTRY_TIME, C.CHECK_TIME):
                    t = int(hhmm[:2]) * 60 + int(hhmm[3:])
                    s = df[(mins <= t) & (mins >= t - MAX_AGE)]
                    if len(s):
                        out[exp, d, hhmm].append((K, o == "CE", float(s.close.iloc[-1])))
        print(f"\r  reading cache {n + 1}/{len(need)}", end="", flush=True)
    out = {k: np.array(v, float) for k, v in out.items()}
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(out, QUOTES)
    return out


def fits():
    if FITS.exists():
        return pd.read_pickle(FITS)
    cl, out = index_closes(), {}
    for (exp, d, hhmm), q in quotes().items():
        x = pd.Timestamp(exp).date()
        T = yrs(d, hhmm, x)
        out[exp, d, hhmm] = fit(q, T, cl[:str(d)].iloc[-1] * math.exp(.06 * T))
    pd.to_pickle(out, FITS)
    return out


def accuracy(sample=400, seed=1):
    """Hold out one real quote (near the money, or ~1,000 pts out), refit without it, compare."""
    qs, rng = quotes(), np.random.default_rng(seed)
    cl, ks, rows = index_closes(), list(qs), []
    for i in rng.permutation(len(ks)):
        exp, d, hhmm = ks[i]
        q = qs[ks[i]]
        s = cl[:str(d)].iloc[-1]
        T = yrs(d, hhmm, pd.Timestamp(exp).date())
        off = q[:, 0] - s
        for tag, m in (("ATM CE", (q[:, 1] == 1) & (abs(off) < 150)), ("ATM PE", (q[:, 1] == 0) & (abs(off) < 150)),
                       ("+1000 CE", (q[:, 1] == 1) & (abs(off - 1000) < 150)), ("-1000 PE", (q[:, 1] == 0) & (abs(off + 1000) < 150))):
            j = np.flatnonzero(m)
            if len(j):
                j = rng.choice(j)
                f = fit(np.delete(q, j, 0), T, s * math.exp(.06 * T))
                if f:
                    rows.append((tag, d.year < 2021, q[j, 2], price(f, q[j, 0], "CE" if q[j, 1] else "PE") - q[j, 2]))
        if len(rows) > 4 * sample:
            break
    e = pd.DataFrame(rows, columns=["leg", "y1920", "px", "err"])
    return e.groupby(["y1920", "leg"]).agg(n=("err", "size"), avg_price=("px", "mean"), bias=("err", "mean"), median_abs=("err", lambda v: v.abs().median()),
                                  p90_abs=("err", lambda v: v.abs().quantile(.9))).round(2)


if __name__ == "__main__":
    f = fits()
    g = [v for v in f.values() if v]
    print(f"\n{len(g)} of {len(f)} day/minute curves fitted; median rms {np.median([v['rms'] for v in g]):.2f} pts")
    print(accuracy())
