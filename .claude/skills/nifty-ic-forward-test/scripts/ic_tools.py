#!/usr/bin/env python3
"""Forward-test helpers for the NIFTY monthly iron condor.

Run from the repo root (the folder that contains strategies/ and shared/):

    python .claude/skills/nifty-ic-forward-test/scripts/ic_tools.py rules
    python .../ic_tools.py filter [--entry-date YYYY-MM-DD] [--source auto|nse|csv] [--closes-file F]
    python .../ic_tools.py plan --expiry YYYY-MM-DD [--holiday YYYY-MM-DD ...]
    python .../ic_tools.py holidays [--write]
    python .../ic_tools.py strikes --expiry YYYY-MM-DD [--delta 0.30] [--save FILE]
    python .../ic_tools.py check --trade-id N [--sce P --bce P] --spe P --bpe P
                                 [--date D] [--open X --prev-close Y] [--log]
                                 (put credit spread: journal row with sell_ce/buy_ce empty; leave out --sce/--bce;
                                  iron fly shadow row: structure IF, the same four prices - target 20% of credit, no stop)
    python .../ic_tools.py fills --trade-id N        (slippage of the paper fills vs the bid/ask mid, return on margin)
    python .../ic_tools.py account                    (closed trades, drawdown vs the review line, average slippage, margins)
    python .../ic_tools.py export-ref --trade-id N

All strategy numbers come from strategies/iron_condor/config.py (which re-exports shared/config.py), so the README/config stay the single
source of truth. Nothing here calls Breeze or Kite and nothing places orders.

NIFTY daily closes come from NSE's public daily index file (one small CSV per trading day,
https://archives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv); data/shared/nifty_daily.csv
is only a fallback when NSE cannot be reached. `holidays` and `strikes` read NSE's website too
(holiday list and option chain); both are read-only.
"""
import argparse
import csv
import datetime as dt
import http.cookiejar
import json
import re
import os
import sys
import time
import urllib.error
import urllib.request

REQUIRED = ["SKIP_IF_10D_MOVE_PCT", "TREND_LOOKBACK_DAYS", "HEDGE_WIDTH", "TP_FRACTION",
            "SL_FRACTION", "EXIT_DTE", "ENTRY_DTE", "EXPIRY_WEEKDAY", "ENTRY_TIME", "CHECK_TIME"]
OPTIONAL = ["GAP_UP_EXIT_PCT", "MUHURAT_DAYS", "EXTRA_HOLIDAYS", "NSE_HOLIDAYS"]
MONITOR = ["FWD_DC_MIN_VIX", "FWD_DC_DELTA", "FWD_DC_DELTA_BAND", "FWD_DC_TP_FRACTION", "FWD_DC_SL_FRACTION",
           "FWD_DC_MAX_SPREAD_PCT", "FWD_LEVEL_REF_NIFTY", "FWD_LEVEL_REVIEW_PCT", "FWD_CAPITAL_PER_LOT", "FWD_DD_REVIEW_RS",
           "FWD_BACKTEST_SLIP_PTS", "FWD_CC_MIN_RISE_PCT", "FWD_CC_MIN_5D_PCT", "FWD_CC_TP_FRACTION", "FWD_CC_SL_FRACTION",
           "FWD_IF_SHADOW_WIDTHS", "FWD_IF_WING", "FWD_IF_STEP", "FWD_IF_TP_FRACTION", "FWD_IF_SL_FRACTION",
           "FWD_IF_CENTRE_SHIFTS", "FWD_IF_WING_SHIFTS"]
FWD = ["FWD_SIGNAL_WIDTH", "FWD_WIDE_WIDTHS", "FWD_WIDE_MOVE_PCT", "FWD_WIDE_MIN_CREDIT_PCT", "FWD_NARROW_MOVE_PCT",
       "FWD_MIN_CREDIT_PCT", "FWD_WIDE_TP_FRACTION", "FWD_PCS_DELTA", "FWD_PCS_WIDTHS", "FWD_PCS_ALT_WIDTHS",
       "FWD_PCS_RISE_PCT", "FWD_PCS_MIN_5D_PCT", "FWD_PCS_TP_FRACTION"]
JOURNAL_TRADES = "journal/forward_trades.csv"
JOURNAL_DAILY = "journal/forward_daily.csv"
DAILY_COLS = ["date", "trade_id", "sell_ce", "buy_ce", "sell_pe", "buy_pe", "pnl_pts",
              "pnl_pct_of_credit", "action", "gap_pct", "gap_flag", "nifty_open", "prev_close"]
ENTRY_PX = ("paper_px_sell_ce", "paper_px_buy_ce", "paper_px_sell_pe", "paper_px_buy_pe")
EXIT_PX = ("exit_px_sell_ce", "exit_px_buy_ce", "exit_px_sell_pe", "exit_px_buy_pe")
NSE_INDEX_URL = "https://archives.nseindia.com/content/indices/ind_close_all_{:%d%m%Y}.csv"
NSE_INDEX_NAME = "nifty 50"
NSE_VIX_NAME = "india vix"
VIX_CSV = "data/shared/india_vix_daily.csv"
VIX_CHANGE_DAYS = 10            # journal column vix_chg10d_pct: India VIX change over 10 trading days - a note, NOT a rule
NSE_MAX_LOOKBACK_DAYS = 45      # calendar days searched for the trading days needed
NSE_TRIES = 3
NSE_HOME = "https://www.nseindia.com/option-chain"
NSE_HOLIDAY_API = "https://www.nseindia.com/api/holiday-master?type=trading"
NSE_CHAIN_INFO_API = "https://www.nseindia.com/api/option-chain-contract-info?symbol=NIFTY"
NSE_CHAIN_API = "https://www.nseindia.com/api/option-chain-v3?type=Indices&symbol=NIFTY&expiry={}"
NSE_HOLIDAY_SEGMENT = "FO"
NSE_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/126.0 Safari/537.36")
TARGET_DELTA = 0.30             # sold legs (README section 1)
MAX_SPREAD_FRACTION = 0.25      # bid-ask wider than this share of the mid price is flagged WIDE
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def load_config():
    sys.path.insert(0, os.getcwd())
    try:
        from strategies.iron_condor import config
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Cannot import strategies.iron_condor.config ({e}). Run this from the repo root.")
    missing = [n for n in REQUIRED + FWD if not hasattr(config, n)]
    if missing:
        sys.exit(f"strategies/iron_condor/config.py has no {missing}. Constant names changed? Update REQUIRED in ic_tools.py.")
    return config


def d(s):
    return dt.date.fromisoformat(str(s)[:10])


def as_dates(values):
    out = set()
    for v in values or []:
        try:
            out.add(d(v))
        except Exception:  # noqa: BLE001
            pass
    return out


def read_csv_rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def pick(row, *names):
    low = {k.strip().lower(): v for k, v in row.items()}
    for n in names:
        if n in low:
            return low[n]
    return None


def load_closes_csv(path="data/shared/nifty_daily.csv"):
    if not os.path.exists(path):
        sys.exit(f"{path} not found.")
    out = []
    for r in read_csv_rows(path):
        ds, cl = pick(r, "date", "datetime", "timestamp"), pick(r, "close")
        if ds and cl:
            out.append((d(ds), float(cl)))
    out.sort()
    return out


_NSE_FILES = {}                     # day -> NSE daily index file text (None = no file); one download per day per run


def nse_file(day):
    """NSE's daily index file for `day` (every index's close - NIFTY and India VIX come from the same file), or None if NSE
    has no file for that day (weekend, holiday, or today's file not published yet - it appears in the evening)."""
    if day in _NSE_FILES:
        return _NSE_FILES[day]
    req = urllib.request.Request(NSE_INDEX_URL.format(day), headers={"User-Agent": "Mozilla/5.0"})
    text = None
    for attempt in range(NSE_TRIES):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                text = r.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                break
            raise
        except OSError:                              # timeout / connection reset: try again
            if attempt == NSE_TRIES - 1:
                raise
            time.sleep(2)
    if text is not None and not text.lstrip().lower().startswith("index name"):
        text = None
    _NSE_FILES[day] = text
    return text


def nse_close(day, name=None):
    """Close of one index (default NIFTY 50; "india vix" for VIX) from NSE's daily index file; None if NSE has no file for
    that day (weekend, holiday, or today's file not published yet - it appears in the evening)."""
    name = name or NSE_INDEX_NAME
    text = nse_file(day)
    if text is None:
        return None
    for row in csv.DictReader(text.splitlines()):
        if (row.get("Index Name") or "").strip().lower() == name:
            return float(row["Closing Index Value"])
    return None


def load_closes_nse(before, count, name=None):
    """The last `count` NIFTY closes strictly before `before`, oldest first. Every calendar day is
    tried, so special sessions (Muhurat, a Saturday session) count as they do in the backtest data."""
    out, day = [], before
    for _ in range(NSE_MAX_LOOKBACK_DAYS):
        day -= dt.timedelta(days=1)
        c = nse_close(day, name)
        if c is not None:
            out.append((day, c))
            if len(out) == count:
                break
    return out[::-1]


def get_closes(before, count, source="auto", closes_file=None):
    """(closes, source used). `auto` = NSE website, else the local CSV with a warning."""
    if closes_file:
        return [c for c in load_closes_csv(closes_file) if c[0] < before][-count:], closes_file
    if source in ("auto", "nse"):
        try:
            closes = load_closes_nse(before, count)
        except Exception as e:  # noqa: BLE001
            closes, err = [], str(e)
        else:
            err = "no index files found"
        if len(closes) == count:
            return closes, "NSE daily index files"
        if source == "nse":
            sys.exit(f"Could not get {count} NIFTY closes from NSE ({err}).")
        print(f"WARNING: NSE not reachable ({err}); falling back to data/shared/nifty_daily.csv "
              "(refresh it with `python shared/scripts/fetch_index_nse.py`).")
    return [c for c in load_closes_csv() if c[0] < before][-count:], "data/shared/nifty_daily.csv"


def get_vix(before):
    """(India VIX close on the last day before `before`, its date, source) - NSE's daily file, else data/shared/india_vix_daily.csv."""
    try:
        v = load_closes_nse(before, 1, NSE_VIX_NAME)
        if v:
            return v[-1][1], v[-1][0], "NSE daily index files"
    except Exception:  # noqa: BLE001
        pass
    rows = [c for c in load_closes_csv(VIX_CSV) if c[0] < before]
    return (rows[-1][1], rows[-1][0], VIX_CSV) if rows else (None, None, "none")


def get_vix_change(before, source="auto", days=VIX_CHANGE_DAYS):
    """India VIX change over `days` trading days for an entry on `before` - journal column vix_chg10d_pct, a note for the
    double-calendar study of 11-Dec-2026, NOT a rule: the last VIX close before the entry day vs the close `days` trading days
    earlier (the same counting as the NIFTY 10-day move). Returns (pct, (date0, close0), (date1, close1), source) or None."""
    closes, src = [], ""
    if source in ("auto", "nse"):
        try:
            closes, src = load_closes_nse(before, days + 1, NSE_VIX_NAME), "NSE daily index files"
        except Exception:  # noqa: BLE001
            closes = []
    if len(closes) < days + 1:
        closes, src = [c for c in load_closes_csv(VIX_CSV) if c[0] < before][-(days + 1):], VIX_CSV
    if len(closes) < days + 1:
        return None
    (d0, c0), (d1, c1) = closes[0], closes[-1]
    return (c1 / c0 - 1) * 100, (d0, c0), (d1, c1), src


def mon(cfg, name, default):
    """Monitoring settings (FWD_DC_*, FWD_LEVEL_*, FWD_CAPITAL_PER_LOT, FWD_DD_REVIEW_RS ...) with a default if config lacks them."""
    return getattr(cfg, name, default)


def skip_month_decide(cfg, move, move5, vix):
    """Rule C (adopted 28-Nov-2026; group A call calendar 1-Dec-2026) for a month the condor rule skips:
    ('SKIP5' | 'DC' | 'CC' | 'NONE' | 'VIX?', reason). DC falls back to the put spread at entry when no strike pair has a fair price
    in both months; CC with no fair price -> no trade (`strikes` decides that). The put spread is shadow-logged in CC / NONE months."""
    ok, why = pcs_decide(cfg, move, move5)
    if not ok:
        return "SKIP5", why
    line = float(mon(cfg, "FWD_DC_MIN_VIX", 15.0))
    if vix is None:
        return "VIX?", f"India VIX not known - needed (DC if >= {line:g}, else no trade)"
    if vix >= line:
        return "DC", f"VIX {vix:.2f} >= {line:g} -> double calendar ({why})"
    rise, m5 = float(mon(cfg, "FWD_CC_MIN_RISE_PCT", 2.0)), mon(cfg, "FWD_CC_MIN_5D_PCT", None)
    if move > rise and (m5 is None or move5 > float(m5)):
        return "CC", (f"VIX {vix:.2f} < {line:g} after a 10-day rise {move:+.2f}% > +{rise:g}% -> call calendar ({why}); "
                      f"the put spread is shadow-logged")
    extra = f" or the last 5 days {move5:+.2f}% <= +{float(m5):g}%" if (m5 is not None and move > rise) else ""
    return "NONE", f"VIX {vix:.2f} < {line:g}, no 10-day rise > +{rise:g}%{extra} -> no trade ({why}); the put spread is shadow-logged"


def skip_month_text(cfg, move, move5, vix):
    k, why = skip_month_decide(cfg, move, move5, vix)
    return {"SKIP5": "SKIP the month (no trade)", "DC": "DOUBLE CALENDAR (put spread only if the DC has no fair price)",
            "CC": "CALL CALENDAR (no trade if it has no fair price)", "NONE": "NO TRADE", "VIX?": "UNDECIDED"}[k] + f" - {why}"


def holidays(cfg, extra):
    hol = (as_dates(getattr(cfg, "EXTRA_HOLIDAYS", [])) | as_dates(getattr(cfg, "MUHURAT_DAYS", []))
           | as_dates(getattr(cfg, "NSE_HOLIDAYS", [])))
    return hol | {d(h) for h in extra}


def is_td(day, hol):
    # Weekdays minus known holidays/Muhurat days (config NSE_HOLIDAYS, kept current by `holidays --write`).
    return day.weekday() < 5 and day not in hol


def time_exit_date(cfg, expiry, hol):
    day = expiry - dt.timedelta(days=int(cfg.EXIT_DTE))
    while not is_td(day, hol):
        day -= dt.timedelta(days=1)
    return day


def wide_widths(cfg):
    return [int(w) for w in cfg.FWD_WIDE_WIDTHS]


def wide_label(cfg):
    return " and ".join(f"{w}-pt" for w in wide_widths(cfg))


def fwd_text(cfg):
    """The forward-test rule set (strategies/iron_condor/config.py FWD_*), as plain lines."""
    w, n = int(cfg.FWD_SIGNAL_WIDTH), int(cfg.HEDGE_WIDTH)
    rich, floor = cfg.FWD_WIDE_MIN_CREDIT_PCT * w / 100, cfg.FWD_MIN_CREDIT_PCT * w / 100
    return [
        f"credit test: net credit of the {w}-pt condor at entry"
        + (" (also the condor traded when credit is rich)" if w in wide_widths(cfg) else " (the signal; it is priced, not traded)"),
        f"1. |10-day move| <= {cfg.FWD_WIDE_MOVE_PCT}% and that credit >= {rich:.0f} pts ({cfg.FWD_WIDE_MIN_CREDIT_PCT:.0f}% of {w})"
        f" -> {wide_label(cfg)} condor{'s (paper trade each)' if len(wide_widths(cfg)) > 1 else ''}, target {cfg.FWD_WIDE_TP_FRACTION:.0%} of credit",
        f"2. else |10-day move| <= {cfg.FWD_NARROW_MOVE_PCT}% and that credit >= {floor:.0f} pts ({cfg.FWD_MIN_CREDIT_PCT:.0f}%)"
        f" -> {n}-pt condor, target {cfg.TP_FRACTION:.0%} of credit",
        f"3. else (condor skipped): if the 10-day move is > +{cfg.FWD_PCS_RISE_PCT}% and the last 5 days added <= +{cfg.FWD_PCS_MIN_5D_PCT}% -> no trade",
        f"4. else India VIX (close before entry) >= {mon(cfg, 'FWD_DC_MIN_VIX', 15.0):g} -> double calendar: sell the expiry month's "
        f"~{mon(cfg, 'FWD_DC_DELTA', 0.30):.2f}-delta call and put, buy the same strikes in the next monthly expiry; target "
        f"+{mon(cfg, 'FWD_DC_TP_FRACTION', 0.5):.0%} / stop -{mon(cfg, 'FWD_DC_SL_FRACTION', 1.0):.0%} of the debit; strikes "
        f"{mon(cfg, 'FWD_DC_DELTA_BAND', (0.2, 0.4))[0]:.2f}-{mon(cfg, 'FWD_DC_DELTA_BAND', (0.2, 0.4))[1]:.2f} delta with far-month "
        f"bid-ask <= {mon(cfg, 'FWD_DC_MAX_SPREAD_PCT', 3.0):g}% of mid; none -> put credit spread ~{cfg.FWD_PCS_DELTA:.2f}-delta / "
        f"{'/'.join(map(str, cfg.FWD_PCS_WIDTHS))}-pt (target {cfg.FWD_PCS_TP_FRACTION:.0%} of its credit) as the fallback",
        f"5. else (VIX below {mon(cfg, 'FWD_DC_MIN_VIX', 15.0):g}) and a 10-day rise > +{mon(cfg, 'FWD_CC_MIN_RISE_PCT', 2.0):g}%"
        + (f" and last 5 days > +{mon(cfg, 'FWD_CC_MIN_5D_PCT', None):g}%" if mon(cfg, 'FWD_CC_MIN_5D_PCT', None) is not None else "")
        + f" -> CALL CALENDAR: sell the expiry month's ~{mon(cfg, 'FWD_DC_DELTA', 0.30):.2f}-delta call, buy the same strike in the next "
        f"monthly expiry (same strike search / bid-ask gate as the double calendar); target +{mon(cfg, 'FWD_CC_TP_FRACTION', 0.5):.0%} / "
        f"stop -{mon(cfg, 'FWD_CC_SL_FRACTION', 1.0):.0%} of the debit; no fair price -> no trade; shadow-log the put spread",
        f"6. else (VIX below {mon(cfg, 'FWD_DC_MIN_VIX', 15.0):g}, no 10-day rise) -> no trade; shadow-log the put spread",
        f"all: stop {cfg.SL_FRACTION:.0%} of credit (calendars: of the debit), one check a day at {cfg.CHECK_TIME} incl. the "
        f"entry day, time exit at (front) expiry - {cfg.EXIT_DTE} days, 1 lot",
        f"guards: pause and review if the account drawdown reaches Rs {mon(cfg, 'FWD_DD_REVIEW_RS', 15000):,} per lot; re-check widths "
        f"when NIFTY is {mon(cfg, 'FWD_LEVEL_REVIEW_PCT', 20.0):g}% from {mon(cfg, 'FWD_LEVEL_REF_NIFTY', 22500):,}",
        f"shadow-log every month: the earlier rule ({n}-pt condor if |10-day move| <= {cfg.SKIP_IF_10D_MOVE_PCT}%)",
    ] + ([fly_text(cfg)] if if_widths(cfg) else [])


def if_widths(cfg):
    """Condor widths whose months get the iron-fly shadow row (FWD_IF_SHADOW_WIDTHS; empty = off)."""
    return [int(w) for w in (mon(cfg, "FWD_IF_SHADOW_WIDTHS", []) or [])]


def fly_text(cfg):
    slf = mon(cfg, "FWD_IF_SL_FRACTION", None)
    return (f"shadow-log in {'/'.join(map(str, if_widths(cfg)))}-pt condor months (15-Dec-2026, NOT traded): iron fly - sell the call and put "
            f"at the round-{mon(cfg, 'FWD_IF_STEP', 100)} strike nearest NIFTY, buy both wings {mon(cfg, 'FWD_IF_WING', 700)} pts out; "
            f"target {mon(cfg, 'FWD_IF_TP_FRACTION', 0.2):.0%} of its credit, "
            + (f"stop {float(slf):.0%}" if slf is not None else "no stop (the wings cap the loss)")
            + ", same 15:16 check and time exit")


def fly_legs(cfg, chain, spot):
    """Iron fly for the shadow log (FWD_IF_*): sold call + put at the round strike nearest NIFTY, wings FWD_IF_WING points out.
    Same fallback as the backtest (strategies/iron_fly/engine.pick): the next round centre, nearest to NIFTY first, then a wing
    FWD_IF_WING_SHIFTS nearer / further. A wing needs a bid, an ask and a price below its sold leg.
    Returns ([(journal leg name, quote)] in sell_ce, buy_ce, sell_pe, buy_pe order, notes) or (None, notes)."""
    step, wing = int(mon(cfg, "FWD_IF_STEP", 100)), int(mon(cfg, "FWD_IF_WING", 700))
    base, notes = int(round(spot / step) * step), []
    for s in sorted(mon(cfg, "FWD_IF_CENTRE_SHIFTS", [0, 100, -100]), key=lambda s: abs(base + s - spot)):
        k = base + s
        sold = {o: chain.get((k, o)) for o in ("CE", "PE")}
        if not all(q and q["px"] for q in sold.values()):
            notes.append(f"centre {k}: a sold leg has no price")
            continue
        legs = {"sell_ce": sold["CE"], "sell_pe": sold["PE"]}
        for opt, sgn, name in (("CE", 1, "buy_ce"), ("PE", -1, "buy_pe")):
            for w in mon(cfg, "FWD_IF_WING_SHIFTS", [0, 100, -100, 50, -50]):
                q = chain.get((k + sgn * (wing + w), opt))
                if q and q["px"] and q["bid"] > 0 and q["ask"] > 0 and q["px"] < sold[opt]["px"]:
                    legs[name] = q
                    if w:
                        notes.append(f"{opt} wing {wing} pts out has no usable price -> {wing + w} pts ({q['strike']})")
                    break
            else:
                notes.append(f"centre {k}: no usable {opt} wing near {wing} pts")
                break
        if len(legs) == 4:
            if s:
                notes.append(f"centre moved {s:+d} pts to {k}: the nearest round strike had no price")
            return [(n, legs[n]) for n in ("sell_ce", "buy_ce", "sell_pe", "buy_pe")], notes
    return None, notes


def fwd_band(cfg, move):
    """What the 10-day move alone says the evening before entry."""
    m = abs(move)
    w = int(cfg.FWD_SIGNAL_WIDTH)
    rich, floor = cfg.FWD_WIDE_MIN_CREDIT_PCT * w / 100, cfg.FWD_MIN_CREDIT_PCT * w / 100
    if m <= cfg.FWD_NARROW_MOVE_PCT:
        return (f"TRADE - width decided at entry by the {w}-pt condor credit: >= {rich:.0f} pts -> {wide_label(cfg)}, "
                f"{floor:.0f}-{rich:.0f} pts -> {int(cfg.HEDGE_WIDTH)}-pt"
                + (" (+ iron fly shadow log)" if int(cfg.HEDGE_WIDTH) in if_widths(cfg) else "") + f", below {floor:.0f} pts -> skip")
    if m <= cfg.FWD_WIDE_MOVE_PCT:
        return f"TRADE ONLY IF RICH - {wide_label(cfg)} if the {w}-pt condor credit is >= {rich:.0f} pts at entry, else skip"
    return f"SKIP - 10-day move beyond +/-{cfg.FWD_WIDE_MOVE_PCT}%"


def fwd_decide(cfg, move, signal_credit):
    """(list of widths to trade - empty = skip, reason) under the forward-test rule set."""
    m, w = abs(move), int(cfg.FWD_SIGNAL_WIDTH)
    ratio = signal_credit / w * 100
    if m <= cfg.FWD_WIDE_MOVE_PCT and ratio >= cfg.FWD_WIDE_MIN_CREDIT_PCT:
        return wide_widths(cfg), f"move {move:+.2f}% within +/-{cfg.FWD_WIDE_MOVE_PCT}% and credit {ratio:.1f}% >= {cfg.FWD_WIDE_MIN_CREDIT_PCT:.0f}%"
    if m <= cfg.FWD_NARROW_MOVE_PCT and ratio >= cfg.FWD_MIN_CREDIT_PCT:
        return [int(cfg.HEDGE_WIDTH)], (f"move {move:+.2f}% within +/-{cfg.FWD_NARROW_MOVE_PCT}%, credit {ratio:.1f}% between "
                                        f"{cfg.FWD_MIN_CREDIT_PCT:.0f}% and {cfg.FWD_WIDE_MIN_CREDIT_PCT:.0f}%")
    if m > cfg.FWD_WIDE_MOVE_PCT:
        return [], f"move {move:+.2f}% beyond +/-{cfg.FWD_WIDE_MOVE_PCT}%"
    if ratio < cfg.FWD_MIN_CREDIT_PCT:
        return [], f"credit {ratio:.1f}% below the {cfg.FWD_MIN_CREDIT_PCT:.0f}% floor"
    return [], (f"move {move:+.2f}% between {cfg.FWD_NARROW_MOVE_PCT}% and {cfg.FWD_WIDE_MOVE_PCT}% needs credit >= "
                f"{cfg.FWD_WIDE_MIN_CREDIT_PCT:.0f}%, it is {ratio:.1f}%")


def pcs_decide(cfg, move, move5):
    """(trade?, reason) for the put credit spread in a month the condor rule skips."""
    if move > cfg.FWD_PCS_RISE_PCT and move5 <= cfg.FWD_PCS_MIN_5D_PCT:
        return False, (f"10-day rise {move:+.2f}% > +{cfg.FWD_PCS_RISE_PCT}% but last 5 days only {move5:+.2f}% "
                       f"(<= +{cfg.FWD_PCS_MIN_5D_PCT}%: rally has stalled)")
    if move > cfg.FWD_PCS_RISE_PCT:
        return True, f"10-day rise {move:+.2f}% and last 5 days {move5:+.2f}% > +{cfg.FWD_PCS_MIN_5D_PCT}%"
    return True, f"10-day move {move:+.2f}%, last 5 days {move5:+.2f}% (5-day check only after a rise > +{cfg.FWD_PCS_RISE_PCT}%)"


def pcs_text(cfg, move, move5):
    ok, why = pcs_decide(cfg, move, move5)
    w = "/".join(map(str, cfg.FWD_PCS_WIDTHS))
    return (f"PUT CREDIT SPREAD {cfg.FWD_PCS_DELTA:.2f}-delta / {w}-pt" if ok else "SKIP the month (no put spread)") + f" - {why}"


def tp_fraction(cfg, width):
    """60% for a wide condor (any width from the smallest in FWD_WIDE_WIDTHS up), TP_FRACTION otherwise."""
    return float(cfg.FWD_WIDE_TP_FRACTION) if width >= min(wide_widths(cfg)) else float(cfg.TP_FRACTION)


def cmd_rules(cfg, a):
    print("Forward-test rule set (strategies/iron_condor/config.py FWD_*):")
    for line in fwd_text(cfg):
        print("  " + line)
    print("\nConfig values:")
    for n in REQUIRED + FWD + MONITOR + OPTIONAL:
        v = getattr(cfg, n, "(not set)")
        if n in ("MUHURAT_DAYS", "EXTRA_HOLIDAYS", "NSE_HOLIDAYS") and hasattr(v, "__len__"):
            v = f"{len(v)} dates"
        print(f"{n:24} {v}")
    gap = getattr(cfg, "GAP_UP_EXIT_PCT", None)
    print("gap-up exit:", f"ON at >= {gap}%" if gap else "OFF (log-only)")


def cmd_filter(cfg, a):
    # Same definition as the backtest (strategies/iron_condor/common.py trend_moves): last close before the entry day
    # vs the close TREND_LOOKBACK_DAYS trading days earlier.
    n = int(cfg.TREND_LOOKBACK_DAYS)
    before = d(a.entry_date) if a.entry_date else dt.date.today() + dt.timedelta(days=1)
    closes, src = get_closes(before, n + 1, a.source, a.closes_file)
    if len(closes) <= n:
        sys.exit("Not enough NIFTY history for the lookback.")
    (d0, c0), (d1, c1) = closes[0], closes[-1]
    move = (c1 / c0 - 1) * 100
    move5 = (c1 / closes[-6][1] - 1) * 100
    lim = cfg.SKIP_IF_10D_MOVE_PCT
    verdict = "SKIP" if (lim and abs(move) > float(lim)) else "TRADE"
    print(f"source: {src}")
    print(f"NIFTY close {c1:.2f} on {d1} vs {c0:.2f} on {d0} ({n} trading days earlier)")
    print(f"10-day move = {move:+.2f}%")
    print(f"5-day move  = {move5:+.2f}% (vs {closes[-6][0]})")
    print(f"FORWARD-TEST RULE: {fwd_band(cfg, move)}")
    vix, vday, vsrc = get_vix(before) if a.source != "csv" else (None, None, "")
    if vix is None:
        rows = [c for c in load_closes_csv(VIX_CSV) if c[0] < before]
        vix, vday, vsrc = (rows[-1][1], rows[-1][0], VIX_CSV) if rows else (None, None, "none")
    print(f"India VIX {vix:.2f} on {vday} ({vsrc})" if vix is not None else "India VIX: not available")
    print(f"  if the condor is skipped (rule C): {skip_month_text(cfg, move, move5, vix)}")
    vc = get_vix_change(before, "csv" if a.source == "csv" else "auto")
    if vc is None:
        print(f"India VIX {VIX_CHANGE_DAYS}-day change: not available")
    else:
        pct, (e0, x0), (e1, x1), vcs = vc
        word = "RISING" if pct > 0 else ("FALLING" if pct < 0 else "FLAT")
        print(f"India VIX {VIX_CHANGE_DAYS}-day change = {pct:+.2f}% -> {word} ({x1:.2f} on {e1} vs {x0:.2f} on {e0}, "
              f"{VIX_CHANGE_DAYS} trading days earlier; {vcs})")
        print(f"  journal vix_chg10d_pct = {pct:.2f} - a note for the double-calendar study, NOT a rule (it changes no decision)")
        if e1 != d1:
            print(f"WARNING: latest VIX close ({e1}) and NIFTY close ({d1}) are from different days - check the data.")
    print(f"earlier rule (shadow log, {int(cfg.HEDGE_WIDTH)}-pt, limit +/-{lim}%): {verdict}")
    if a.entry_date:
        print(f"valid for an entry on {before} (closes before that day)")
        if (before - d1).days > 4:
            print(f"WARNING: latest close is {d1}, more than 4 days before the entry date - check the data.")
    else:
        print(f"valid for an entry on the next trading day after {d1}; on the entry day itself pass "
              "--entry-date so that day's own close is never used")
        if (dt.date.today() - d1).days > 4:
            print(f"WARNING: latest close is {d1} - stale data, do not judge on it.")
    if a.show:
        for day, c in closes:
            print(f"  {day} {day:%a}  {c:.2f}")


def entry_date(cfg, exp, hol):
    """(entry day, note). ENTRY_DTE calendar days before the normal expiry weekday of the expiry week,
    moved to the next trading day if that day is a holiday."""
    want = WEEKDAYS.index(str(cfg.EXPIRY_WEEKDAY)[:3].title())
    nominal, note = exp, ""
    if exp.weekday() != want:
        nominal = exp + dt.timedelta(days=want - exp.weekday())
        note = (f"expiry is a {exp:%a}, not a {cfg.EXPIRY_WEEKDAY}. If it was only moved for a holiday, the entry "
                f"below keeps the usual pattern. If NSE changed the expiry day, update ENTRY_DTE and "
                f"EXPIRY_WEEKDAY in shared/config.py first.")
    day = nominal - dt.timedelta(days=int(cfg.ENTRY_DTE))
    while not is_td(day, hol):
        day += dt.timedelta(days=1)
    return day, note


def cmd_plan(cfg, a):
    exp = d(a.expiry)
    hol = holidays(cfg, a.holiday)
    ex = time_exit_date(cfg, exp, hol)
    en, note = entry_date(cfg, exp, hol)
    print(f"expiry {exp} ({exp:%a})")
    if note:
        print(f"NOTE: {note}")
    print(f"entry: {en} ({en:%a}) at {cfg.ENTRY_TIME} = {(exp - en).days} DTE "
          f"(rule: {cfg.ENTRY_DTE} DTE for {cfg.EXPIRY_WEEKDAY} expiries; next trading day if a holiday)")
    print(f"time exit: expiry - {cfg.EXIT_DTE}d -> last trading day on/before = {ex} ({ex:%a}) at {cfg.CHECK_TIME}")
    print(f"hedge width {cfg.HEDGE_WIDTH} pts. Evening before entry: run `filter --entry-date {en}`.")
    known = {h.year for h in as_dates(getattr(cfg, "NSE_HOLIDAYS", []))}
    need = {en.year, ex.year, exp.year} - known
    if need:
        print(f"WARNING: no NSE holiday list in config for {sorted(need)} - run `holidays --write` "
              "(NSE publishes next year's list in December) or pass --holiday.")


def nse_session():
    """URL opener carrying NSE's cookies (its JSON APIs refuse requests without a page visit first)."""
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    op.addheaders = [("User-Agent", NSE_UA), ("Accept", "application/json, text/html"),
                     ("Accept-Language", "en-US,en;q=0.9"), ("Referer", NSE_HOME)]
    op.open(NSE_HOME, timeout=25).read()
    return op


def nse_json(op, url):
    for attempt in range(NSE_TRIES):
        try:
            with op.open(url, timeout=25) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except (OSError, ValueError):
            if attempt == NSE_TRIES - 1:
                raise
            time.sleep(2)


def cmd_holidays(cfg, a):
    try:
        rows = nse_json(nse_session(), NSE_HOLIDAY_API)[NSE_HOLIDAY_SEGMENT]
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Could not read NSE's holiday list ({e}). See "
                 "https://www.nseindia.com/resources/exchange-communication-holidays")
    new = {dt.datetime.strptime(r["tradingDate"], "%d-%b-%Y").date(): " ".join(r["description"].split())
           for r in rows}
    years = sorted({k.year for k in new})
    print(f"NSE trading holidays, {NSE_HOLIDAY_SEGMENT} segment, {years}: {len(new)} days")
    for k in sorted(new):
        print(f"  {k} {k:%a}  {new[k]}{'   (weekend)' if k.weekday() >= 5 else ''}")
    star = [k for k in new if "*" in new[k]]
    if star:
        print(f"NOTE: {', '.join(map(str, star))} is marked * by NSE (Muhurat trading). Check that it is in "
              "MUHURAT_DAYS in shared/config.py.")
    have = as_dates(getattr(cfg, "NSE_HOLIDAYS", []))
    add, gone = sorted(set(new) - have), sorted(k for k in have if k.year in years and k not in new)
    print(f"config NSE_HOLIDAYS: {len(have)} dates; new {len(add)}: {', '.join(map(str, add)) or '-'}; "
          f"no longer listed {len(gone)}: {', '.join(map(str, gone)) or '-'}")
    if not a.write:
        if add or gone:
            print("Run again with --write to update shared/config.py.")
        return
    # keep other years already in config, replace the years NSE just returned
    path = os.path.join("shared", "config.py")
    text = open(path).read()
    block = re.search(r"# NSE_HOLIDAYS_START\n.*?# NSE_HOLIDAYS_END", text, re.S)
    if not block:
        sys.exit("Markers # NSE_HOLIDAYS_START / # NSE_HOLIDAYS_END not found in shared/config.py.")
    old_notes = dict(re.findall(r'"(\d{4}-\d{2}-\d{2})",\s*#\s*\w{3}\s+(.*)', block.group(0)))
    keep = {k: old_notes.get(str(k), "") for k in have if k.year not in years}
    allh = {**keep, **new}
    lines = "".join(f'    "{k}",  # {k:%a} {allh[k]}\n' for k in sorted(allh))
    fetched = f"# fetched from NSE on {dt.date.today()} ({NSE_HOLIDAY_SEGMENT} segment, years {years})"
    text = text.replace(block.group(0), f"# NSE_HOLIDAYS_START\n{fetched}\nNSE_HOLIDAYS = [\n{lines}]\n# NSE_HOLIDAYS_END")
    open(path, "w").write(text)
    print(f"shared/config.py updated: NSE_HOLIDAYS now has {len(allh)} dates. Review `git diff shared/config.py`, "
          "run `python tests/smoke_test.py`, then commit.")


def leg_quote(q):
    """(price used, bid, ask, last, flag) for one option of NSE's chain. Price = mid of bid/ask; when the
    bid-ask is wide, the last traded price if it lies inside the bid-ask; with no bid/ask, the last price."""
    bid, ask, last = (q or {}).get("buyPrice1") or 0, (q or {}).get("sellPrice1") or 0, (q or {}).get("lastPrice") or 0
    if bid > 0 and ask > 0:
        mid = (bid + ask) / 2
        if (ask - bid) <= MAX_SPREAD_FRACTION * mid:
            return mid, bid, ask, last, ""
        if bid <= last <= ask:
            return last, bid, ask, last, "WIDE bid-ask - last traded price used"
        return mid, bid, ask, last, "WIDE bid-ask"
    if last > 0:
        return last, bid, ask, last, "NO BID/ASK - last traded price"
    return None, bid, ask, last, "NO PRICE"


def monthly_after(listed, exp):
    """The monthly expiry (last listed expiry of its month) of the first month after `exp`'s month; None if not listed."""
    ds = sorted(dt.datetime.strptime(x, "%d-%b-%Y").date() for x in listed)
    last = {}
    for x in ds:
        last[(x.year, x.month)] = x
    for (y, m), x in sorted(last.items()):
        if (y, m) > (exp.year, exp.month):
            return x
    return None


def price_dc(cfg, a, op, listed, exp, chain, spot, ts, saved, chosen, opts=("CE", "PE")):
    """Price the rule-C double calendar from NSE's chains (front = exp, back = next monthly). Returns True if a pair with a fair price
    in both months was found (far-month bid-ask <= FWD_DC_MAX_SPREAD_PCT of mid); prints legs, debit, target, stop; adds the legs to `saved`."""
    from shared.calendar import lot_size
    from strategies.iron_condor.strikes import bs, implied_vol
    bk = monthly_after(listed, exp)
    cc = tuple(opts) == ("CE",)
    title = ("Call calendar" if cc else "Double calendar") + (" - CHOSEN" if chosen else " (priced for reference)")
    fail = ("no trade (put spread stays a shadow line)" if cc else "the put spread")
    if bk is None:
        print(f"\n{title}: the next monthly expiry after {exp} is not listed yet - cannot price")
        return False
    try:
        rec2 = nse_json(op, NSE_CHAIN_API.format(f"{bk:%d-%b-%Y}"))["records"]
    except Exception as e:  # noqa: BLE001
        print(f"\n{title}: could not read the {bk} chain ({e}) - use broker quotes")
        return False
    T2 = (dt.datetime.combine(bk, dt.time(15, 30)) - ts) / dt.timedelta(days=365)
    back = {}
    for row in rec2["data"]:
        k = int(row["strikePrice"])
        for opt in ("CE", "PE"):
            px, bid, ask, last, flag = leg_quote(row.get(opt))
            back[(k, opt)] = dict(strike=k, opt=opt, px=px, bid=bid, ask=ask, last=last, flag=flag, delta=None)
    lo, hi = mon(cfg, "FWD_DC_DELTA_BAND", (0.20, 0.40))
    target, gate = float(mon(cfg, "FWD_DC_DELTA", 0.30)), float(mon(cfg, "FWD_DC_MAX_SPREAD_PCT", 3.0))
    legs, notes = {}, []
    for opt, out_ in [(o, 1 if o == "CE" else -1) for o in opts]:
        cand = sorted([q for q in chain.values() if q["opt"] == opt and q["delta"] and lo <= q["delta"] <= hi and (q["strike"] - spot) * out_ > 0],
                      key=lambda q: abs(q["delta"] - target))
        for i, f in enumerate(cand):
            b = back.get((f["strike"], opt))
            if not (b and b["px"] and b["bid"] > 0 and b["ask"] > 0 and f["bid"] > 0 and f["ask"] > 0 and b["px"] > f["px"]):
                continue
            wide = (b["ask"] - b["bid"]) / ((b["ask"] + b["bid"]) / 2) * 100
            if wide > gate:
                notes.append(f"{opt} {f['strike']}: far-month bid-ask {wide:.1f}% of mid > {gate:g}% - skipped")
                continue
            legs[opt] = (f, b, wide)
            if i:
                notes.append(f"{opt}: nearest-{target:.2f}-delta strike {cand[0]['strike']} has no fair two-month price -> {f['strike']}")
            break
    print(f"\n{title}: sell {exp} / buy {bk}, ~{target:.2f} delta (band {lo:.2f}-{hi:.2f}), far-month bid-ask gate {gate:g}%")
    for n in notes:
        print(f"NOTE: {n}")
    if len(legs) < len(opts):
        print("  no strike pair passes - " + (f"FALLBACK: {fail}" if chosen else f"would fall back to {fail}"))
        return False
    print("  leg       expiry      strike    delta      bid      ask    price   far bid-ask")
    rows = []
    for o in opts:
        rows += [(f"sell_{o.lower()}", exp, legs[o][0], ""), (f"buy_{o.lower()}", bk, legs[o][1], f"{legs[o][2]:.1f}%")]
    for name, x, q, w in rows:
        dl = f"{q['delta']:6.3f}" if q["delta"] else "     -"
        print(f"  {name:8} {x}  {q['strike']:6d}   {dl} {q['bid']:8.2f} {q['ask']:8.2f} {q['px']:8.2f}   {w} {q['flag']}")
    debit = sum(legs[o][1]["px"] - legs[o][0]["px"] for o in opts)
    worst = sum(legs[o][1]["ask"] - legs[o][0]["bid"] for o in opts)
    pre = "FWD_CC" if cc else "FWD_DC"
    qty, tpf, slf = lot_size(exp), float(mon(cfg, f"{pre}_TP_FRACTION", 0.5)), float(mon(cfg, f"{pre}_SL_FRACTION", 1.0))
    print(f"debit {debit:.2f} pts (buying at ask / selling at bid {worst:.2f}, slippage {worst - debit:.2f}); lot {qty} -> Rs {debit * qty:,.0f}"
          + (" = the maximum loss" if cc else ""))
    print(f"target +{tpf * debit:.2f} pts ({tpf:.0%} of debit), stop -{slf * debit:.2f} pts ({slf:.0%}); journal: structure "
          + (f"CC, sell_ce/buy_ce = {legs['CE'][0]['strike']}, PE legs empty" if cc else
             f"DC, sell_ce/buy_ce = {legs['CE'][0]['strike']}, sell_pe/buy_pe = {legs['PE'][0]['strike']}") + f", back_expiry {bk}")
    if cc:
        print("  watch: a NIFTY fall of > 2% after entry has cost 70-86% of the debit in the backtest - the stop rarely bites")
    saved += [("CC" if cc else "DC", (n, q)) for n, _x, q, _w in rows]
    return True


def cmd_strikes(cfg, a):
    from shared.calendar import lot_size
    from strategies.iron_condor.strikes import bs, implied_vol
    exp = d(a.expiry)
    tag = f"{exp:%d-%b-%Y}"
    try:
        op = nse_session()
        listed = nse_json(op, NSE_CHAIN_INFO_API).get("expiryDates", [])
        if tag not in listed:
            sys.exit(f"{tag} is not a listed NIFTY expiry. NSE lists: {', '.join(listed[:8])} ...")
        rec = nse_json(op, NSE_CHAIN_API.format(tag))["records"]
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Could not read NSE's option chain ({e}). Use read-only broker quotes instead.")
    spot = float(rec["underlyingValue"])
    ts = dt.datetime.strptime(rec["timestamp"], "%d-%b-%Y %H:%M:%S")
    T = (dt.datetime.combine(exp, dt.time(15, 30)) - ts) / dt.timedelta(days=365)
    chain = {}
    for row in rec["data"]:
        k = int(row["strikePrice"])
        for opt in ("CE", "PE"):
            px, bid, ask, last, flag = leg_quote(row.get(opt))
            iv = implied_vol(px, spot, k, T, opt) if px else None
            chain[(k, opt)] = dict(strike=k, opt=opt, px=px, bid=bid, ask=ask, last=last, flag=flag,
                                   delta=abs(bs(spot, k, T, iv, opt)[1]) if iv else None)
    age = (dt.datetime.now() - ts).total_seconds() / 60
    print(f"NSE option chain, expiry {exp} ({(exp - ts.date()).days} DTE), snapshot {ts:%d-%b-%Y %H:%M:%S}, NIFTY {spot:.2f}")
    if age > 10:
        print(f"WARNING: snapshot is {age:.0f} minutes old (market closed or NSE delay) - not entry prices.")
    ref, lim_pct = float(mon(cfg, "FWD_LEVEL_REF_NIFTY", 22500)), float(mon(cfg, "FWD_LEVEL_REVIEW_PCT", 20.0))
    away = (spot / ref - 1) * 100
    print(f"LEVEL CHECK: NIFTY {spot:,.0f} is {away:+.1f}% from the {ref:,.0f} the widths and credit lines were judged at"
          + (f" - BEYOND +/-{lim_pct:g}%: re-check widths / credit lines before trusting the 180/160-pt test" if abs(away) >= lim_pct
             else f" (review at +/-{lim_pct:g}%)"))

    def build(width, show):
        """Legs for one hedge width: {opt: (sold, hedge)}, notes; None if a side has no usable price."""
        legs, notes = {}, []
        for opt, out_ in (("CE", 1), ("PE", -1)):
            otm = [q for q in chain.values() if q["opt"] == opt and q["delta"] and (q["strike"] - spot) * out_ > 0]
            if not otm:
                sys.exit(f"No priced out-of-the-money {opt} strikes in the chain.")
            best = min(otm, key=lambda q: abs(q["delta"] - a.delta))
            if show:
                print(f"\n{opt} strikes near {a.delta:.2f} delta:")
                print("  strike   delta      bid      ask     last   note")
                for q in sorted(otm, key=lambda q: abs(q["delta"] - a.delta))[:5]:
                    print(f"  {q['strike']:6d}  {q['delta']:6.3f} {q['bid']:8.2f} {q['ask']:8.2f} {q['last']:8.2f}   "
                          f"{'<- closest' if q is best else ''} {q['flag']}")
            # README fallback: a hedge with no usable price (or priced >= the sold leg) moves the whole spread
            # by FALLBACK_SHIFTS (negative = closer to the money), else the hedge is widened.
            tries = [(best["strike"], best["strike"] + out_ * width, "")]
            tries += [(best["strike"] + out_ * s_, best["strike"] + out_ * (s_ + width),
                       f"spread {abs(s_)} pts {'closer' if s_ < 0 else 'further out'}") for s_ in cfg.FALLBACK_SHIFTS]
            tries += [(best["strike"], best["strike"] + out_ * (width + e), f"hedge widened to {width + e} pts")
                      for e in cfg.FALLBACK_HEDGE_EXTRA]
            for ks, kb, why in tries:
                s_, b_ = chain.get((ks, opt)), chain.get((kb, opt))
                if s_ and b_ and s_["px"] and b_["px"] and b_["bid"] > 0 and b_["ask"] > 0 and b_["px"] < s_["px"]:
                    legs[opt] = (s_, b_)
                    if why:
                        notes.append(f"{opt}: {best['strike']}/{best['strike'] + out_ * width} has no usable hedge "
                                     f"price -> {ks}/{kb} ({why})")
                    break
            else:
                return None, [f"{opt}: no usable hedge price for {best['strike']} or its fallback strikes ({width}-pt)"]
        return legs, notes

    def credit_of(legs):
        (sc, bc), (sp, bp) = legs["CE"], legs["PE"]
        return sc["px"] + sp["px"] - bc["px"] - bp["px"]

    def report(width, legs, notes, tp_frac, title):
        rows = [("sell_ce", legs["CE"][0]), ("buy_ce", legs["CE"][1]), ("sell_pe", legs["PE"][0]), ("buy_pe", legs["PE"][1])]
        print(f"\n{title} ({a.delta:.2f} delta sold, hedges {width} pts out):")
        print("  leg      strike    delta      bid      ask    price   note")
        for name, q in rows:
            dl = f"{q['delta']:6.3f}" if q["delta"] else "     -"
            print(f"  {name:8} {q['strike']:6d}   {dl} {q['bid']:8.2f} {q['ask']:8.2f} {q['px']:8.2f}   {q['flag']}")
        for n in notes:
            print(f"NOTE: {n}")
        (sc, bc), (sp, bp) = legs["CE"], legs["PE"]
        credit = credit_of(legs)
        worst = sc["bid"] + sp["bid"] - bc["ask"] - bp["ask"]          # sell at bid, buy at ask
        wmax = max(bc["strike"] - sc["strike"], sp["strike"] - bp["strike"])
        qty = lot_size(exp)
        print(f"credit {credit:.2f} pts = {credit / width * 100:.1f}% of width; selling at bid and buying at ask "
              f"{worst:.2f} pts (slippage {credit - worst:.2f} pts)")
        print(f"target +{tp_frac * credit:.2f} pts ({tp_frac:.0%}), stop -{float(cfg.SL_FRACTION) * credit:.2f} pts, "
              f"max loss at expiry {wmax - credit:.2f} pts; lot size {qty} -> credit Rs {credit * qty:,.0f}, "
              f"max loss Rs {(wmax - credit) * qty:,.0f}")
        return rows

    signal, narrow, wides = int(cfg.FWD_SIGNAL_WIDTH), int(cfg.HEDGE_WIDTH), wide_widths(cfg)
    legs_s, notes_s = build(signal, show=True)
    built = {w: ((legs_s, notes_s) if w == signal else build(w, show=False)) for w in wides + [narrow]}

    # 10-day move for the decision: closes before the snapshot day (NSE), unless given with --move
    if a.move is not None:
        move, move_src = a.move, "--move"
    else:
        n_ = int(cfg.TREND_LOOKBACK_DAYS)
        # during market hours: closes before today (the entry day); after the close the snapshot is a
        # preview for the next session, so that day's own close counts too
        before = ts.date() if ts.time() < dt.time(15, 30) else ts.date() + dt.timedelta(days=1)
        closes, move_src = get_closes(before, n_ + 1)
        move = (closes[-1][1] / closes[0][1] - 1) * 100 if len(closes) > n_ else None
        move5 = (closes[-1][1] / closes[-6][1] - 1) * 100 if len(closes) > n_ else None
    if a.move is not None:
        move5 = a.move5

    print("\n=== Forward-test decision ===")
    if move is None:
        print("10-day move not available - pass it with --move X.XX")
    else:
        print(f"10-day move {move:+.2f}% ({move_src})")
    widths = None                                   # None = undecided, [] = skip
    if legs_s is None:
        print(f"{signal}-pt condor cannot be priced: {'; '.join(notes_s)}")
        print("The credit test needs it - check the hedge strikes in the broker terminal and decide by hand.")
    elif move is not None:
        cw = credit_of(legs_s)
        widths, why = fwd_decide(cfg, move, cw)
        print(f"{signal}-pt condor credit {cw:.2f} pts = {cw / signal * 100:.1f}% of width (the credit test)")
        print(f"DECISION: {'SKIP' if not widths else ' and '.join(f'{w}-pt' for w in widths) + ' condor' + ('s' if len(widths) > 1 else '')}"
              f" - {why}")
    lim = cfg.SKIP_IF_10D_MOVE_PCT
    if move is not None and lim:
        print(f"earlier rule (shadow log): {'SKIP' if abs(move) > float(lim) else f'{narrow}-pt condor'} "
              f"(|10-day move| limit {lim}%)")

    saved = []
    if widths == [] or widths is None:               # condor skipped (or undecided): rule C (adopted 28-Nov-2026)
        print("\n=== Month the condor rule skips: rule C ===")
        before_v = ts.date() if ts.time() < dt.time(15, 30) else ts.date() + dt.timedelta(days=1)
        if a.vix is not None:
            vix, vsrc = a.vix, "--vix"
        else:
            vix, vday, vsrc = get_vix(before_v)
            vsrc = f"{vsrc}, {vday}"
        kind = None
        if move is None or move5 is None:
            print("10-day / 5-day move not known - pass --move and --move5")
        else:
            kind, why = skip_month_decide(cfg, move, move5, vix)
            print(f"5-day move {move5:+.2f}%; India VIX {'-' if vix is None else f'{vix:.2f}'} ({vsrc})")
            print(("RULE C DECISION: " if widths == [] else "(condor undecided) rule C would be: ") + skip_month_text(cfg, move, move5, vix))
        dc_ok = False
        if kind in ("DC", "VIX?", None):
            dc_ok = price_dc(cfg, a, op, listed, exp, chain, spot, ts, saved, chosen=(kind == "DC" and widths == []))
            if kind == "DC" and not dc_ok:
                print("DC FALLBACK: no strike pair has a fair price in both months -> the put spread below is the trade")
        if kind in ("CC", "VIX?", None):
            cc_ok = price_dc(cfg, a, op, listed, exp, chain, spot, ts, saved, chosen=(kind == "CC" and widths == []), opts=("CE",))
            if kind == "CC" and not cc_ok:
                print("CALL CALENDAR: no strike has a fair price in both months -> NO TRADE this month (log the put spread as shadow)")
        pcs_ok = kind == "DC" and not dc_ok and widths == []
        otm = [q for q in chain.values() if q["opt"] == "PE" and q["delta"] and q["strike"] < spot]
        best = min(otm, key=lambda q: abs(q["delta"] - cfg.FWD_PCS_DELTA)) if otm else None
        if best is None:
            print("No priced out-of-the-money puts in the chain.")
        for w in [int(x) for x in cfg.FWD_PCS_WIDTHS] + [int(x) for x in cfg.FWD_PCS_ALT_WIDTHS]:
            if best is None:
                break
            role = (" - CHOSEN (DC fallback)" if pcs_ok else " (shadow log)") if w in cfg.FWD_PCS_WIDTHS else " (shadow log)"
            pair, note = None, ""
            tries = [(best["strike"], best["strike"] - w, "")] + [
                (best["strike"] - s_, best["strike"] - s_ - w, f"spread {abs(s_)} pts {'closer' if s_ < 0 else 'further out'}")
                for s_ in cfg.FALLBACK_SHIFTS] + [(best["strike"], best["strike"] - w - e, f"hedge widened to {w + e} pts")
                                                  for e in cfg.FALLBACK_HEDGE_EXTRA]
            for ks, kb, why_ in tries:
                s_, b_ = chain.get((ks, "PE")), chain.get((kb, "PE"))
                if s_ and b_ and s_["px"] and b_["px"] and b_["bid"] > 0 and b_["ask"] > 0 and b_["px"] < s_["px"]:
                    pair, note = (s_, b_), why_
                    break
            if pair is None:
                print(f"\n{w}-pt put spread: no usable hedge price for {best['strike']} or its fallback strikes")
                continue
            s_, b_ = pair
            cr, worst = s_["px"] - b_["px"], s_["bid"] - b_["ask"]
            wd, qty = s_["strike"] - b_["strike"], lot_size(exp)
            print(f"\n{w}-pt put spread{role} ({cfg.FWD_PCS_DELTA:.2f} delta sold):")
            print("  leg      strike    delta      bid      ask    price   note")
            for name, q in (("sell_pe", s_), ("buy_pe", b_)):
                dl = f"{q['delta']:6.3f}" if q["delta"] else "     -"
                print(f"  {name:8} {q['strike']:6d}   {dl} {q['bid']:8.2f} {q['ask']:8.2f} {q['px']:8.2f}   {q['flag']}")
            if note:
                print(f"NOTE: PE: {best['strike']}/{best['strike'] - w} has no usable hedge price -> "
                      f"{s_['strike']}/{b_['strike']} ({note})")
            tpf = float(cfg.FWD_PCS_TP_FRACTION)
            print(f"credit {cr:.2f} pts ({cr / wd * 100:.1f}% of width); at bid/ask {worst:.2f} (slippage {cr - worst:.2f})")
            print(f"target +{tpf * cr:.2f} pts ({tpf:.0%}), stop -{float(cfg.SL_FRACTION) * cr:.2f} pts, max loss {wd - cr:.2f} pts; "
                  f"lot {qty} -> credit Rs {cr * qty:,.0f}, max loss Rs {(wd - cr) * qty:,.0f}")
            saved += [(f"PCS{w}", ("sell_pe", s_)), (f"PCS{w}", ("buy_pe", b_))]
    if legs_s is not None and signal not in wides:     # the signal condor is printed with the others when it is traded
        saved += [(signal, r) for r in report(signal, legs_s, notes_s, tp_fraction(cfg, signal),
                                              f"{signal}-pt condor (credit test only - not traded)")]
    for w in wides + [narrow]:
        legs_x, notes_x = built[w]
        if legs_x is None:
            print(f"\n{w}-pt condor cannot be priced: {'; '.join(notes_x)}")
            continue
        role = " - CHOSEN" if widths and w in widths else (" (shadow log / earlier rule)" if w == narrow else " (not chosen)")
        role += " - also the credit test" if w == signal else ""
        saved += [(w, r) for r in report(w, legs_x, notes_x, tp_fraction(cfg, w), f"{w}-pt condor{role}")]
    fw = if_widths(cfg)
    if fw and (widths is None or set(widths) & set(fw)):     # iron fly shadow log in the 300-pt condor months (15-Dec-2026)
        rows_f, notes_f = fly_legs(cfg, chain, spot)
        wing = int(mon(cfg, "FWD_IF_WING", 700))
        title = (f"IRON FLY - SHADOW LOG, NOT TRADED (wings {wing} pts)" if widths else
                 f"iron fly (wings {wing} pts) - shadow-log it only if the decision is the {'/'.join(map(str, fw))}-pt condor")
        if rows_f is None:
            print(f"\n{title}: cannot be priced - {'; '.join(notes_f)}")
        else:
            print(f"\n{title}:")
            print("  leg      strike    delta      bid      ask    price   note")
            for name, q in rows_f:
                dl = f"{q['delta']:6.3f}" if q["delta"] else "     -"
                print(f"  {name:8} {q['strike']:6d}   {dl} {q['bid']:8.2f} {q['ask']:8.2f} {q['px']:8.2f}   {q['flag']}")
            for n in notes_f:
                print(f"NOTE: {n}")
            q = dict(rows_f)
            cr = q["sell_ce"]["px"] + q["sell_pe"]["px"] - q["buy_ce"]["px"] - q["buy_pe"]["px"]
            worst = q["sell_ce"]["bid"] + q["sell_pe"]["bid"] - q["buy_ce"]["ask"] - q["buy_pe"]["ask"]
            wmax = max(q["buy_ce"]["strike"] - q["sell_ce"]["strike"], q["sell_pe"]["strike"] - q["buy_pe"]["strike"])
            tpf, qty = float(mon(cfg, "FWD_IF_TP_FRACTION", 0.2)), lot_size(exp)
            slf = mon(cfg, "FWD_IF_SL_FRACTION", None)
            print(f"credit {cr:.2f} pts; selling at bid and buying at ask {worst:.2f} pts (slippage {cr - worst:.2f} pts)")
            print(f"target +{tpf * cr:.2f} pts ({tpf:.0%} of credit), "
                  + (f"stop -{float(slf) * cr:.2f} pts" if slf is not None else "no stop")
                  + f", max loss at expiry {wmax - cr:.2f} pts; lot size {qty} -> credit Rs {cr * qty:,.0f}, target Rs {tpf * cr * qty:,.0f}, "
                  f"max loss Rs {(wmax - cr) * qty:,.0f}")
            if widths:
                print("journal: a shadow row - trade_id = the cycle id + 'S', rule_decision SHADOW, structure IF, hedge_width "
                      f"{wing}, the four strikes and 11:16 prices above; run the daily check for it too (target {tpf:.0%}, no stop)")
            saved += [(f"IF{wing}", r) for r in rows_f]
    print("\nThese are the strikes the rules point to, not an instruction to trade. NSE's website chain can lag "
          "a few minutes; confirm live prices in the broker terminal before paper-filling.")
    if a.save:
        os.makedirs(os.path.dirname(a.save) or ".", exist_ok=True)
        with open(a.save, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["snapshot", "expiry", "nifty", "move_10d", "decision_width", "width", "leg", "strike", "delta",
                        "bid", "ask", "price", "last", "note"])
            for wd, (name, q) in saved:
                w.writerow([ts, exp, spot, "" if move is None else f"{move:.2f}",
                            "" if widths is None else ("+".join(map(str, widths)) or "SKIP"), wd, name, q["strike"],
                            "" if not q["delta"] else f"{q['delta']:.4f}", q["bid"], q["ask"], f"{q['px']:.2f}",
                            q["last"], q["flag"]])
        print(f"saved to {a.save}")


def find_trade(tid):
    if not os.path.exists(JOURNAL_TRADES):
        sys.exit(f"{JOURNAL_TRADES} missing. Copy assets/forward_trades_template.csv there first.")
    for r in read_csv_rows(JOURNAL_TRADES):
        if r["trade_id"] == str(tid):
            return r
    sys.exit(f"trade_id {tid} not found in {JOURNAL_TRADES}")


def cmd_check(cfg, a):
    t = find_trade(a.trade_id)
    today = d(a.date) if a.date else dt.date.today()
    pcs = not str(t.get("sell_ce", "")).strip()      # put credit spread: no call legs in the journal row
    dc = is_dc(t) or is_cc(t)                        # calendars: buy_* = the same strikes in back_expiry (CC: call legs only)
    cc = is_cc(t)
    fly = is_if(t)                                   # iron fly shadow row: target FWD_IF_TP_FRACTION, no stop
    if cc:
        pcs = False
    if not cc and (a.spe is None or a.bpe is None):
        sys.exit("--spe and --bpe are needed (only a call calendar has no put legs)")
    a.spe, a.bpe = a.spe or 0.0, a.bpe or 0.0
    e = [float(t[k] or 0) for k in ENTRY_PX]
    credit = e[0] + e[2] - e[1] - e[3]
    now = [a.sce, a.bce, a.spe, a.bpe]
    to_close = now[0] + now[2] - now[1] - now[3]
    pnl = credit - to_close
    pct = pnl / credit * 100 if credit else float("nan")
    if dc:                                           # P&L = value now (long - short) - debit paid
        debit = -credit
        pnl, pct = (-to_close) - debit, ((-to_close) - debit) / debit * 100 if debit else float("nan")
        pre = "FWD_CC" if cc else "FWD_DC"
        width, tpf = 0.0, float(mon(cfg, f"{pre}_TP_FRACTION", 0.5))
        tp, sl = tpf * debit, -float(mon(cfg, f"{pre}_SL_FRACTION", 1.0)) * debit
    elif pcs:
        width, tpf = float(t["sell_pe"]) - float(t["buy_pe"]), float(cfg.FWD_PCS_TP_FRACTION)
    else:
        width = max(float(t["buy_ce"]) - float(t["sell_ce"]), float(t["sell_pe"]) - float(t["buy_pe"]))
        tpf = float(mon(cfg, "FWD_IF_TP_FRACTION", 0.2)) if fly else tp_fraction(cfg, width)   # 60% for the wide condor
    if not dc:
        slf = mon(cfg, "FWD_IF_SL_FRACTION", None) if fly else cfg.SL_FRACTION                 # iron fly: no stop
        tp, sl = tpf * credit, (None if slf is None else -float(slf) * credit)
    ex = time_exit_date(cfg, d(t["expiry"]), holidays(cfg, a.holiday))

    if a.open is not None and not a.prev_close:      # previous close from NSE when not given
        prev, _ = get_closes(today, 1)
        if prev:
            a.prev_close = prev[-1][1]
            print(f"previous close {a.prev_close:.2f} on {prev[-1][0]}")
    gap_pct = (a.open / a.prev_close - 1) * 100 if (a.open is not None and a.prev_close) else None
    gap_lim = getattr(cfg, "GAP_UP_EXIT_PCT", None)
    threshold = float(gap_lim) if gap_lim else 1.0  # log threshold when the rule is off
    gap_flag = gap_pct is not None and gap_pct >= threshold
    entry_day = today == d(t["entry_date"])
    gap_rule_on = bool(gap_lim) and not entry_day

    # README order: stop-loss -> target -> time exit; gap-up exit only if switched on.
    if sl is not None and pnl <= sl:
        action = "STOPLOSS"
    elif pnl >= tp:
        action = "TARGET"
    elif today >= ex:
        action = "TIME"
    elif gap_rule_on and gap_flag:
        action = "GAP_UP"
    else:
        action = "HOLD"

    if dc:
        print(f"trade {a.trade_id} on {today}: debit {debit:.2f}  value now {-to_close:.2f}  P&L {pnl:+.2f} pts ({pct:+.0f}% of debit)")
        print(f"{'call' if cc else 'double'} calendar (back expiry {t.get('back_expiry') or '?'}): target {tp:+.2f} ({tpf:.0%}), stop {sl:+.2f}, "
              f"time exit date {ex}")
    else:
        print(f"trade {a.trade_id} on {today}: credit {credit:.2f}  cost-to-close {to_close:.2f}  "
              f"P&L {pnl:+.2f} pts ({pct:+.0f}% of credit)")
        if fly:
            print(f"iron fly, wings {width:.0f} pts (SHADOW LOG, not traded): target {tp:+.2f} ({tpf:.0%} of credit), "
                  + (f"stop {sl:+.2f}" if sl is not None else f"no stop - max loss at expiry {width - credit:.2f} pts")
                  + f", time exit date {ex}")
        else:
            print(f"{width:.0f}-pt {'put credit spread' if pcs else 'condor'}: target {tp:+.2f} ({tpf:.0%}), stop {sl:+.2f}, time exit date {ex}")
    if gap_pct is not None:
        state = "ON" if gap_rule_on else "OFF - log only"
        print(f"gap {gap_pct:+.2f}% vs prev close; gap-up >= {threshold}%: {'YES' if gap_flag else 'no'} "
              f"(rule {state}{', entry day' if entry_day else ''})")
    print(f"ACTION: {action}")
    if not is_shadow(t):                             # account guard (improvement 6)
        qty = lot_of(t)
        closed = [(r, realised_rs(r)) for r in read_csv_rows(JOURNAL_TRADES) if r is not None and not is_shadow(r)
                  and r["trade_id"] != t["trade_id"] and realised_rs(r) is not None]
        print(account_line(cfg, [x for _, x in closed], pnl * qty))
    if a.log:
        os.makedirs("journal", exist_ok=True)
        new = not os.path.exists(JOURNAL_DAILY)
        with open(JOURNAL_DAILY, "a", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            if new:
                w.writerow(DAILY_COLS)
            w.writerow([today, a.trade_id, *now, f"{pnl:.2f}", f"{pct:.1f}", action,
                        "" if gap_pct is None else f"{gap_pct:.2f}", int(gap_flag),
                        "" if a.open is None else a.open, a.prev_close or ""])
        print(f"logged to {JOURNAL_DAILY}")


def is_dc(t):
    return str(t.get("structure", "")).strip().upper().startswith("DC")


def is_cc(t):
    return str(t.get("structure", "")).strip().upper().startswith("CC")


def is_if(t):
    return str(t.get("structure", "")).strip().upper().startswith("IF")


def is_shadow(t):
    return str(t.get("rule_decision", "")).strip().upper() in ("SHADOW", "SKIP", "NONE", "NO TRADE") or str(t.get("trade_id", "")).endswith("S")


def lot_of(t):
    try:
        return int(float(t.get("lot_qty") or 0)) or None
    except ValueError:
        return None


def fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def realised_pts(t):
    """Closed trade's P&L in points from the paper fills (None if not closed). IC / PCS: credit - cost to close; DC: exit value - debit."""
    if not str(t.get("exit_date", "")).strip():
        return None
    e = [fnum(t.get(k)) or 0.0 for k in ENTRY_PX]
    x = [fnum(t.get(k)) or 0.0 for k in EXIT_PX]
    return (e[0] + e[2] - e[1] - e[3]) - (x[0] + x[2] - x[1] - x[3])     # same formula: short-legs minus long-legs, entry minus exit


def realised_rs(t):
    p, q = realised_pts(t), lot_of(t)
    return None if p is None or q is None else p * q


def account_line(cfg, closed_rs, open_rs=0.0):
    """Account drawdown (closed trades in journal order, plus the open trade's mark) vs the pause-and-review line."""
    eq, peak, dd = 0.0, 0.0, 0.0
    for x in closed_rs:
        eq += x
        peak, dd = max(peak, eq), min(dd, eq - max(peak, eq))
    now = eq + open_rs
    cur = min(0.0, now - peak)
    line, cap = float(mon(cfg, "FWD_DD_REVIEW_RS", 15000)), float(mon(cfg, "FWD_CAPITAL_PER_LOT", 150000))
    worst = min(dd, cur)
    msg = (f"ACCOUNT: closed P&L Rs {eq:+,.0f} ({len(closed_rs)} trades), with this mark Rs {now:+,.0f}; drawdown now Rs {cur:,.0f}, "
           f"worst Rs {worst:,.0f} = {worst / cap * 100:.1f}% of Rs {cap:,.0f}; review line Rs -{line:,.0f}")
    if cur <= -line:
        msg += "  -> REVIEW LINE REACHED: pause new entries and review before the next cycle"
    elif cur <= -0.75 * line:
        msg += "  -> within 25% of the review line"
    return msg


def bidask(v):
    """'bid/ask' -> (bid, ask) or None."""
    try:
        b, k = str(v).replace(" ", "").split("/")
        return float(b), float(k)
    except ValueError:
        return None


def slippage(t):
    """[(leg, stage, fill, mid, cost pts)] - cost > 0 = paid away against the mid. Entry: sell legs sold, buy legs bought;
    exit: the reverse. Needs bidask_* / exit_bidask_* ('bid/ask') next to the fills."""
    out = []
    for i, leg in enumerate(("sell_ce", "buy_ce", "sell_pe", "buy_pe")):
        sell_first = leg.startswith("sell")
        for stage, px_col, ba_col, sells in (("entry", ENTRY_PX[i], f"bidask_{leg}", sell_first),
                                             ("exit", EXIT_PX[i], f"exit_bidask_{leg}", not sell_first)):
            fill, ba = fnum(t.get(px_col)), bidask(t.get(ba_col))
            if fill is None or ba is None or not fill:
                continue
            mid = (ba[0] + ba[1]) / 2
            out.append((leg, stage, fill, mid, (mid - fill) if sells else (fill - mid)))
    return out


def cmd_fills(cfg, a):
    """Slippage of one trade's paper fills against the bid/ask mid, and return on margin (improvement 1)."""
    t = find_trade(a.trade_id)
    sl = slippage(t)
    q = lot_of(t)
    if not sl:
        sys.exit("No fills with bid/ask yet: fill paper_px_* with bidask_* (entry) and exit_px_* with exit_bidask_* ('bid/ask').")
    print(f"trade {t['trade_id']} ({t.get('structure') or 'condor'}): fills vs mid")
    print("  leg      stage   fill      mid    cost pts")
    for leg, stage, fill, mid, c in sl:
        print(f"  {leg:8} {stage:5} {fill:8.2f} {mid:8.2f} {c:+8.2f}")
    tot = sum(c for *_, c in sl)
    ref = float(mon(cfg, "FWD_BACKTEST_SLIP_PTS", 0.5))
    print(f"total {tot:+.2f} pts" + (f" = Rs {tot * q:+,.0f} at lot {q}" if q else "") +
          f"; per leg per fill {tot / len(sl):+.2f} pts (backtest assumption {ref:g})")
    m, r = fnum(t.get("margin_rs")), realised_rs(t)
    if m:
        print(f"margin Rs {m:,.0f}" + (f"; result Rs {r:+,.0f} = {r / m * 100:+.1f}% of margin" if r is not None else ""))


def cmd_account(cfg, a):
    """Journal summary: closed paper trades, drawdown vs the review line, real slippage vs the backtest, margins (improvements 1 and 6)."""
    rows = [r for r in read_csv_rows(JOURNAL_TRADES)] if os.path.exists(JOURNAL_TRADES) else []
    real = [r for r in rows if not is_shadow(r)]
    closed = [(r, realised_rs(r)) for r in real if realised_rs(r) is not None]
    print(f"journal: {len(rows)} rows, {len(real)} traded, {len(closed)} closed with fills")
    for r, x in closed:
        print(f"  {r['trade_id']:>6} {r.get('structure') or 'condor':<10} {r['entry_date']} -> {r['exit_date']} "
              f"{r.get('exit_reason', ''):<9} Rs {x:+,.0f}")
    print(account_line(cfg, [x for _, x in closed]))
    sl = [c for r in real for *_, c in slippage(r)]
    ref = float(mon(cfg, "FWD_BACKTEST_SLIP_PTS", 0.5))
    if sl:
        avg = sum(sl) / len(sl)
        print(f"slippage: {len(sl)} leg-fills, average {avg:+.2f} pts per leg per fill vs the backtest's {ref:g}"
              + (" - WORSE than assumed: re-run the backtest at this slippage" if avg > ref else ""))
    else:
        print("slippage: no fills with bid/ask logged yet")
    ms = [(r.get("structure") or "condor", fnum(r.get("margin_rs"))) for r in real if fnum(r.get("margin_rs"))]
    for s_, m in ms:
        print(f"margin logged: {s_} Rs {m:,.0f}")
    if not ms:
        print("margin: none logged yet - note the Kite basket margin in margin_rs at entry")
    sh = [r for r in rows if is_shadow(r) and realised_pts(r) is not None and lot_of(r)]
    if sh:
        print(f"shadow lines closed: {len(sh)}, Rs {sum(realised_rs(r) for r in sh):+,.0f} (not in the account)")


def cmd_export_ref(cfg, a):
    t = find_trade(a.trade_id)
    if not str(t.get("sell_ce", "")).strip() or is_dc(t) or is_cc(t) or is_if(t):
        sys.exit("Put credit spread / calendar / iron fly - the backtest reference files hold condors only; keep it in the journal.")
    if any(not t.get(k) for k in ("exit_date", *EXIT_PX)):
        sys.exit("Fill exit_date and the four exit_px_* columns for this trade first.")
    e, x = [float(t[k]) for k in ENTRY_PX], [float(t[k]) for k in EXIT_PX]
    pnl = (e[0] + e[2] - e[1] - e[3]) - (x[0] + x[2] - x[1] - x[3])
    print("# append to data/iron_condor/reference/ic_reference_trades.csv")
    print("trade_id,entry_date,entry_time,expiry,sell_ce,buy_ce,sell_pe,buy_pe,qty_stockmock,"
          "ref_exit_date,ref_exit_reason,ref_pnl_pts,ref_pnl_rs,ref_note")
    print(f"{t['trade_id']},{t['entry_date']},{t['entry_time']},{t['expiry']},{t['sell_ce']},{t['buy_ce']},"
          f"{t['sell_pe']},{t['buy_pe']},{t.get('lot_qty', '')},{t['exit_date']},{t.get('exit_reason', '')},"
          f"{pnl:.2f},,forward test paper fills")
    print("\n# append to data/iron_condor/reference/ic_reference_legs.csv")
    print("trade_id,side,opt_type,strike,expiry,entry_dt,exit_dt,entry_px,exit_px")
    for (side, typ, key), i in zip([("SELL", "CE", "sell_ce"), ("BUY", "CE", "buy_ce"),
                                    ("SELL", "PE", "sell_pe"), ("BUY", "PE", "buy_pe")], range(4)):
        print(f"{t['trade_id']},{side},{typ},{t[key]},{t['expiry']},{t['entry_date']} {t['entry_time']},"
              f"{t['exit_date']} {cfg.CHECK_TIME},{e[i]},{x[i]}")
    print("\nPrint-only: review, then paste into the reference files yourself.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("rules")
    x = s.add_parser("filter")
    x.add_argument("--entry-date", help="planned entry day; closes before it are used (default: latest close)")
    x.add_argument("--source", choices=["auto", "nse", "csv"], default="auto")
    x.add_argument("--closes-file", help="CSV with date,close columns (e.g. saved from a broker connector)")
    x.add_argument("--show", action="store_true", help="list the closes used")
    x = s.add_parser("plan")
    x.add_argument("--expiry", required=True)
    x.add_argument("--holiday", action="append", default=[])
    x = s.add_parser("holidays")
    x.add_argument("--write", action="store_true", help="update NSE_HOLIDAYS in shared/config.py")
    x = s.add_parser("strikes")
    x.add_argument("--expiry", required=True)
    x.add_argument("--delta", type=float, default=TARGET_DELTA)
    x.add_argument("--move", type=float, help="10-day move in percent (default: worked out from NSE closes)")
    x.add_argument("--move5", type=float, help="5-day move in percent, with --move (for the put-spread check)")
    x.add_argument("--save", help="write the four legs with bid/ask to this CSV (e.g. journal/entry_quotes_N.csv)")
    x.add_argument("--vix", type=float, help="India VIX close before entry (default: NSE daily file)")
    x = s.add_parser("check")
    x.add_argument("--trade-id", required=True)
    for k in ("sce", "bce"):
        x.add_argument(f"--{k}", type=float, default=0.0, help="leave out for a put credit spread")
    for k in ("spe", "bpe"):
        x.add_argument(f"--{k}", type=float, default=None, help="needed except for a call calendar")
    x.add_argument("--date")
    x.add_argument("--open", type=float)
    x.add_argument("--prev-close", type=float)
    x.add_argument("--holiday", action="append", default=[])
    x.add_argument("--log", action="store_true")
    x = s.add_parser("fills")
    x.add_argument("--trade-id", required=True)
    s.add_parser("account")
    x = s.add_parser("export-ref")
    x.add_argument("--trade-id", required=True)
    a = p.parse_args()
    cfg = load_config()
    {"rules": cmd_rules, "filter": cmd_filter, "plan": cmd_plan, "holidays": cmd_holidays, "strikes": cmd_strikes,
     "check": cmd_check, "fills": cmd_fills, "account": cmd_account, "export-ref": cmd_export_ref}[a.cmd](cfg, a)


if __name__ == "__main__":
    main()
