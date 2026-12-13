"""Weekly double calendar cycles: the weekly IC's trade set and sold strikes (data/weekly_ic/, read only) plus the bought legs' expiry
BACK_WEEKS weekly expiries after the sold week. Helpers (calendar, weekly expiries, lot table, cache, Breeze fetcher) are the weekly IC's."""
from datetime import date, timedelta
from types import SimpleNamespace

from strategies.weekly_dc import config as C
from strategies.weekly_ic.common import (Fetcher, cache_file, calendar_end, chunks, held_days, last_trade_minutes, leg,  # noqa: F401
                                         load_calendar, load_strikes, load_trades, weekly_expiries, weekly_lot)


def expiry_list() -> list:
    """Weekly expiries from Nov-2020 to 60 days past the trading calendar (beyond it: weekdays, so no holiday shift)."""
    return weekly_expiries(load_calendar(date(2020, 11, 1), calendar_end() + timedelta(days=60)))


def cycles(timing: str = None, back_weeks: int = None) -> list:
    """One cycle per weekly IC trade that has picked strikes: entry/exit/sold week from the IC trade set, back = BACK_WEEKS expiries later."""
    timing = timing or C.TIMING
    bw = C.BACK_WEEKS if back_weeks is None else back_weeks
    T, S = load_trades(timing), load_strikes(timing)
    xs = expiry_list()
    pos = {x: i for i, x in enumerate(xs)}
    out = []
    for t in T.itertuples():
        if t.trade_id not in S or t.expiry not in pos or pos[t.expiry] + bw >= len(xs):
            continue
        bk = xs[pos[t.expiry] + bw]
        out.append(SimpleNamespace(trade_id=t.trade_id, entry_date=t.entry_date, exit_date=t.exit_date, front=t.expiry, back=bk,
                                   ce=S[t.trade_id]["CE"], pe=S[t.trade_id]["PE"], qty=t.qty, qty_back=weekly_lot(bk),
                                   dte_entry=t.dte_entry, back_dte_entry=(bk - t.entry_date).days, vix_prev=t.vix_prev,
                                   prev_close=t.prev_close))
    return out
