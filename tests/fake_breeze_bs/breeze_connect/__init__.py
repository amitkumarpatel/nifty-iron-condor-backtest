"""Fake BreezeConnect for the weekly iron condor test: Black-Scholes prices (vol 13%, a little put skew) on a made-up NIFTY path.
Strikes ending in 350 and the 22450 call return no data (the 22450 call is a 150-pt hedge in Mar-2024 -> fallback). The numbers are NOT market data - only the pipeline is tested."""
import csv
import math
import os
from datetime import date, datetime, timedelta


def _missing() -> set:
    """Optional: FAKE_BS_MISSING = CSV (expiry,strike,right) of contracts that return no data (the weekly DC test's fallback case)."""
    f = os.environ.get("FAKE_BS_MISSING")
    if not f or not os.path.exists(f):
        return set()
    with open(f) as h:
        return {(r["expiry"], int(r["strike"]), r["right"]) for r in csv.DictReader(h)}


def _spot(d: date) -> float:
    return 22000 * (1 + 0.01 * math.sin(d.toordinal() / 5))


def _ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _bs(S, K, T, v, call):
    T = max(T, 1e-4)
    d1 = (math.log(S / K) + (0.065 + v * v / 2) * T) / (v * math.sqrt(T))
    d2 = d1 - v * math.sqrt(T)
    if call:
        return S * _ncdf(d1) - K * math.exp(-0.065 * T) * _ncdf(d2)
    return K * math.exp(-0.065 * T) * _ncdf(-d2) - S * _ncdf(-d1)


class BreezeConnect:
    def __init__(self, api_key):
        pass

    def generate_session(self, api_secret, session_token):
        pass

    def get_historical_data_v2(self, **p):
        f = datetime.strptime(p["from_date"][:16], "%Y-%m-%dT%H:%M")
        t = datetime.strptime(p["to_date"][:16], "%Y-%m-%dT%H:%M")
        days, d = [], f.date()
        while d <= t.date():
            if d.weekday() < 5:
                days.append(d)
            d += timedelta(days=1)
        if p["interval"] == "1day":
            return {"Success": [{"datetime": f"{x} 00:00:00", "close": _spot(x)} for x in days], "Error": None}
        cash = p.get("product_type") == "cash"
        if not cash:
            k, call = int(p["strike_price"]), p["right"] == "call"
            if k % 1000 == 350 or (call and k == 22450) or (p["expiry_date"][:10], k, p["right"]) in _missing():
                return {"Success": None, "Error": "No Data Found"}
            exp = datetime.strptime(p["expiry_date"][:10], "%Y-%m-%d").replace(hour=15, minute=30)
        out = []
        for x in days:
            S = _spot(x)
            m = datetime(x.year, x.month, x.day, 9, 15)
            while m <= datetime(x.year, x.month, x.day, 15, 29):
                if cash:
                    px = S
                else:
                    v = 0.13 + (0.02 if not call else -0.01) * min(abs(k - S) / S * 20, 1)
                    px = round(max(_bs(S, k, (exp - m).total_seconds() / 86400 / 365, v, call), 0.05), 2)
                out.append({"datetime": m.strftime("%Y-%m-%d %H:%M:%S"), "open": px, "high": px, "low": px, "close": px,
                            "volume": 1, "open_interest": 1})
                m += timedelta(minutes=1)
        return {"Success": out, "Error": None}
