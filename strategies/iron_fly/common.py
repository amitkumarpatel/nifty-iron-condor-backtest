"""Iron fly helpers: monthly cycles and entry days."""
from datetime import timedelta

import pandas as pd

from shared.calendar import lot_size, shift_entry
from strategies.iron_fly import config as C


def load_cycles(entry="mon") -> pd.DataFrame:
    """Every monthly cycle 2019 - Nov-2026 (94): trade_id, entry_date, entry_time, expiry, lot, dte, period."""
    t = pd.concat([pd.read_csv(f) for f in C.CYCLE_FILES], ignore_index=True)
    rows = []
    for r in t.itertuples():
        d, x = pd.Timestamp(r.entry_date).date(), pd.Timestamp(r.expiry).date()
        if C.ENTRIES[entry]:
            d = shift_entry(d - timedelta(days=d.weekday()), C.ENTRIES[entry])
        rows.append(dict(trade_id=r.trade_id, entry_date=d, entry_time=C.ENTRY_TIMES[entry], expiry=x, lot=lot_size(x), dte=(x - d).days,
                         period="2019-20" if d.year < 2021 else "2021-26"))
    return pd.DataFrame(rows).sort_values("entry_date").reset_index(drop=True)
