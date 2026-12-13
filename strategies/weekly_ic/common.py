"""Weekly iron condor helpers: weekly expiries, lot size, trade/strike set files, spot fetch, Black-Scholes time."""
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from strategies.weekly_ic import config as C
from shared.calendar import contract_key, cache_file, load_calendar, iso   # noqa: F401 (re-exported)


def calendar_end() -> date:
    p = Path(C.CALENDAR_CSV)
    if not p.exists():
        raise SystemExit(f"{p} missing - the trading calendar is needed (strategies/iron_condor/scripts/download.py builds it).")
    return date.fromisoformat(pd.read_csv(p).date.max())


def weekly_expiries(days: list) -> list:
    """Weekly expiry days inside `days`: the scheduled weekday of each week (EXPIRY_WEEKDAYS: Thursday until Aug-2025, Tuesday from
    Sep-2025), moved back to the previous trading day on a holiday."""
    ds, out = set(days), []
    d = days[0] - timedelta(days=days[0].weekday())
    while d <= days[-1]:
        wd = next(w for lm, w in C.EXPIRY_WEEKDAYS if (d + timedelta(days=3)).strftime("%Y-%m") <= lm)
        x = d + timedelta(days=wd)
        while x not in ds and x >= d:
            x -= timedelta(days=1)
        if x >= d and x in ds:
            out.append(x)
        d += timedelta(days=7)
    return out


def weekly_lot(expiry: date) -> int:
    if expiry.isoformat() in C.WEEKLY_LOT_OVERRIDES:
        return C.WEEKLY_LOT_OVERRIDES[expiry.isoformat()]
    return next(q for lm, q in C.WEEKLY_LOT_SIZES if expiry <= date.fromisoformat(lm))


def years(day: date, expiry: date) -> float:
    """Time to expiry (15:30) from the 11:16 entry, in years."""
    return (datetime.combine(expiry, datetime.strptime("15:30", "%H:%M").time())
            - datetime.combine(day, datetime.strptime(C.ENTRY_TIME, "%H:%M").time())) / timedelta(days=365)


def trades_file(timing: str) -> Path:
    return C.TRADE_SETS_DIR / f"trades_{timing}.csv"


def strikes_file(timing: str) -> Path:
    return C.STRIKE_SETS_DIR / f"strikes_{timing}.csv"


def load_trades(timing: str) -> pd.DataFrame:
    f = trades_file(timing)
    if not f.exists():
        raise SystemExit(f"{f} not found - run strategies/weekly_ic/scripts/make_trades.py --timing {timing} first.")
    t = pd.read_csv(f)
    for c in ("entry_date", "exit_date", "expiry"):
        t[c] = pd.to_datetime(t[c]).dt.date
    return t


def load_strikes(timing: str) -> dict:
    """{trade_id: {"CE": strike, "PE": strike}} from the strike set (empty if not picked yet)."""
    f = strikes_file(timing)
    if not f.exists():
        return {}
    s = pd.read_csv(f).dropna(subset=["strike"])
    out = {}
    for r in s.itertuples():
        out.setdefault(int(r.trade_id), {})[r.opt_type] = int(r.strike)
    return {k: v for k, v in out.items() if {"CE", "PE"} <= set(v)}


def leg(expiry: date, strike: int, opt: str) -> SimpleNamespace:
    exp = expiry.isoformat()
    return SimpleNamespace(expiry=exp, opt_type=opt, strike=int(strike), key=contract_key(exp, strike, opt))


def last_trade_minutes(key: str, day: date, hhmm: str):
    """Minutes from the last 1-minute candle WITH VOLUME at or before hh:mm that day to hh:mm (Breeze also writes zero-volume candles that
    repeat an old price, so an 'exact' candle can be hours old). None = nothing traded before hh:mm that day, or the day is not cached.
    Same definition as strategies/double_calendar/analysis/ic_vs_dc_in_ic_months.py."""
    f = cache_file(key, day)
    if not f.exists():
        return None
    df = pd.read_csv(f, usecols=["datetime", "volume"])
    if not len(df):
        return None
    t = pd.Timestamp(f"{day} {hhmm}")
    d = pd.to_datetime(df.datetime.str[:16])
    m = d[(df.volume > 0).values & (d <= t).values]
    return int((t - m.max()).total_seconds() // 60) if len(m) else None


def traded(key: str, day: date):
    """Real trades (candles with volume > 0) of one contract-day as a price series; None if the day is not downloaded (never cached, so a
    later download is seen)."""
    return _read_traded(key, day) if cache_file(key, day).exists() else None


@lru_cache(maxsize=200_000)
def _read_traded(key: str, day: date) -> pd.Series:
    d = pd.read_csv(cache_file(key, day), usecols=["datetime", "close", "volume"])
    d = d[d.volume > 0]
    return pd.Series(d.close.astype(float).values, index=pd.to_datetime(d.datetime.str[:16])).sort_index()


def real_price(key: str, day: date, hhmm: str, before_min: int, after_min: int):
    """Price of the last REAL trade at or before hh:mm within before_min minutes, else the first within after_min minutes after it.
    -> (price or None, quality). Breeze fills untraded minutes with placeholder candles (zero volume) that can carry a fake price."""
    s = traded(key, day)
    if s is None:
        return None, "NOT_DOWNLOADED"
    t = datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time())
    b = s[(s.index <= t) & (s.index >= t - timedelta(minutes=before_min))]
    if len(b):
        return float(b.iloc[-1]), ("EXACT" if b.index[-1] == t else "FFILL")
    a = s[(s.index > t) & (s.index <= t + timedelta(minutes=after_min))]
    if len(a):
        return float(a.iloc[0]), "AFTER"
    return None, "NO_RECENT_TRADE"


def held_days(t) -> list:
    """Trading days from entry to exit (both included) - the days a trade is checked."""
    return [d for d in load_calendar(t.entry_date, t.exit_date) if t.entry_date <= d <= t.exit_date]


def chunks(lg, days) -> list:
    """Uncached days of a leg, in pairs (one API call per pair)."""
    need = [d for d in days if not cache_file(lg.key, d).exists()]
    return [need[i:i + 2] for i in range(0, len(need), 2)]


def fetch_spot_day(api, day: date):
    """NIFTY 1-minute index candles of one day into the cache (C.SPOT_KEY)."""
    r = api.hist(interval="1minute", from_date=iso(datetime(day.year, day.month, day.day, 9, 15)),
                 to_date=iso(datetime(day.year, day.month, day.day, 15, 30)),
                 stock_code=C.BREEZE_CODE, exchange_code="NSE", product_type="cash")
    df = pd.DataFrame(r.get("Success") or [])
    f = cache_file(C.SPOT_KEY, day)
    f.parent.mkdir(parents=True, exist_ok=True)
    cols = ["datetime", "open", "high", "low", "close"]
    if len(df):
        df["datetime"] = df["datetime"].astype(str).str[:19]
        df = df[[c for c in cols if c in df.columns]]
    else:
        df = pd.DataFrame(columns=cols)
    df.to_csv(f, index=False)


class Fetcher:
    """Breeze calls with one shared counter; logs in on first use. DAILY_LIMIT -> progress is kept, SystemExit."""
    def __init__(self, dry=False):
        self.dry, self.api = dry, None

    @property
    def calls(self):
        return self.api.calls if self.api else 0

    def _api(self):
        if self.api is None:
            from shared.breeze_client import connect
            from shared.breeze_data import Api
            self.api = Api(connect())
        return self.api

    def run(self, spot_days=(), legs=()):
        """spot_days: dates; legs: [(leg, [day, day])]."""
        if self.dry or (not spot_days and not legs):
            return
        from shared.breeze_data import fetch_chunk
        from shared.pricing import candles
        api = self._api()
        try:
            for d in sorted(set(spot_days)):
                fetch_spot_day(api, d)
            errors = 0
            for n, (lg, days) in enumerate(legs, 1):
                st, msg = fetch_chunk(api, lg, days)
                if st == "ERROR":
                    errors += 1
                    print(f"  error {lg.key} {days[0]}: {msg}")
                    if "session" in msg.lower() or "unauthor" in msg.lower():
                        raise SystemExit("Breeze session problem - generate a new token (shared/scripts/login_url.py) and run again.")
                    if errors >= 20:   # e.g. Breeze's own 5,000/day cap reached by an earlier run today
                        print(f"20 errors in a row after {api.calls} calls - stopping (Breeze's daily cap reached, or the API is down). "
                              "Progress saved; run again tomorrow with a new token.")
                        raise SystemExit(2)
                else:
                    errors = 0
                if n % 200 == 0:
                    print(f"  {n}/{len(legs)} calls", flush=True)
        except RuntimeError as e:
            if str(e) != "DAILY_LIMIT":
                raise
            print(f"Stopped at the daily call limit ({C.DAILY_CALL_LIMIT}) after {api.calls} calls - progress saved; run again "
                  "tomorrow with a new token.")
            raise SystemExit(2)
        finally:
            candles.cache_clear()
