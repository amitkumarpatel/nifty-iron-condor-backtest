#!/usr/bin/env python3
"""
NIFTY iron condor forward test - CHAT EDITION (Claude chat / mobile).

Standalone: Python standard library only, no repository, no internet. The rule values are built in (CONFIG below,
written by chat_edition/build_chat_skill.py from the repo's strategies/iron_condor/config.py). The user (or a read-only
Kite connector) supplies the market data; every result ends with a journal line to copy, because a chat keeps no files.

Commands
  rules                                        rule set and built-in values
  plan    --expiry YYYY-MM-DD                  entry day and time-exit day
  filter  --last C --five C --ten C            10-day / 5-day move and the verdict (closes: last close before entry,
                                               5 and 10 trading days earlier); or --closes "d:c,d:c,..." (11+ closes)
          [--vix V --vix10 V10]                India VIX close before entry (rule C) and 10 trading days earlier (journal
                                               vix_chg10d_pct: a note, NOT a rule)
  strikes --expiry D --spot S --chain FILE     picks strikes from a pasted option chain, prices the condors / put spread,
          [--time "YYYY-MM-DD HH:MM"] [--move X --move5 Y] [--vix V --vix10 V10]   applies the rules, prints the journal line
  check   --row "<journal line>" --now "sce,bce,spe,bpe" [--date D] [--open O --prev-close P]
          (or --expiry D --entry-date D --strikes "sce,bce,spe,bpe" --entry-px "sce,bce,spe,bpe" instead of --row;
           leave the CE values 0 / empty for a put credit spread; --fly for an iron fly shadow row without --row)
Chain file: CSV with header strike,ce_bid,ce_ask,ce_ltp,pe_bid,pe_ask,pe_ltp (blank = no quote).
"""
import argparse
import csv
import datetime as dt
import io
import json
import math
import sys

# ---- BUILT-IN VALUES (generated - do not edit by hand; rebuild with build_chat_skill.py) ----
CONFIG = json.loads(r'''__CONFIG_JSON__''')
# ---- end of generated values ----

C = CONFIG
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
JOURNAL_COLS = C["journal_cols"]
MAX_SPREAD_FRACTION = 0.25


def d(s):
    return dt.date.fromisoformat(str(s).strip()[:10])


def holidays(extra=()):
    return {d(x) for x in C["holidays"] + C["muhurat_days"]} | {d(x) for x in extra}


def is_td(day, hol):
    return day.weekday() < 5 and day not in hol


def time_exit_date(expiry, hol):
    day = expiry - dt.timedelta(days=C["exit_dte"])
    while not is_td(day, hol):
        day -= dt.timedelta(days=1)
    return day


def lot_size(expiry):
    return next(q for last, q in C["lot_sizes"] if expiry <= d(last))


# ---- Black-Scholes (same as shared/options_math.py) ----
def _ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, vol, opt):
    r, q = C["risk_free_rate"], C["div_yield"]
    d1 = (math.log(S / K) + (r - q + vol * vol / 2) * T) / (vol * math.sqrt(T))
    d2 = d1 - vol * math.sqrt(T)
    if opt == "CE":
        return S * math.exp(-q * T) * _ncdf(d1) - K * math.exp(-r * T) * _ncdf(d2), math.exp(-q * T) * _ncdf(d1)
    return K * math.exp(-r * T) * _ncdf(-d2) - S * math.exp(-q * T) * _ncdf(-d1), -math.exp(-q * T) * _ncdf(-d1)


def implied_vol(px, S, K, T, opt):
    lo, hi = 0.01, 3.0
    if not bs(S, K, T, lo, opt)[0] < px < bs(S, K, T, hi, opt)[0]:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if bs(S, K, T, mid, opt)[0] < px else (lo, mid)
    return (lo + hi) / 2


# ---- rules ----
def wide_label():
    return " and ".join(f"{w}-pt" for w in C["fwd_wide_widths"])


def rule_lines():
    w, n = C["fwd_signal_width"], C["hedge_width"]
    rich, floor = C["fwd_wide_min_credit_pct"] * w / 100, C["fwd_min_credit_pct"] * w / 100
    pw = "/".join(map(str, C["fwd_pcs_widths"]))
    return [
        f"Entry Monday {C['entry_time']}, {C['entry_dte']} DTE before a {C['expiry_weekday']} expiry (next trading day if a holiday); "
        f"sold legs ~{C['target_delta']:.2f} delta.",
        f"Evening before: 10-day move = last NSE close before entry vs the close {C['lookback']} trading days earlier.",
        f"At {C['entry_time']}: credit test = net credit of the {w}-pt condor.",
        f"1. |move| <= {C['fwd_wide_move_pct']}% and credit >= {rich:.0f} pts ({C['fwd_wide_min_credit_pct']:.0f}% of {w}) -> "
        f"{wide_label()} condor, target {C['fwd_wide_tp']:.0%} of credit.",
        f"2. else |move| <= {C['fwd_narrow_move_pct']}% and credit >= {floor:.0f} pts ({C['fwd_min_credit_pct']:.0f}%) -> "
        f"{n}-pt condor, target {C['tp']:.0%}.",
        f"3. else (no condor): SKIP the month if the 10-day move > +{C['fwd_pcs_rise_pct']}% and the 5-day move <= +{C['fwd_pcs_min_5d_pct']}%.",
        f"4. else India VIX (close before entry) >= {C['dc_min_vix']:g} -> DOUBLE CALENDAR (rule C, adopted 28-Nov-2026): sell the expiry "
        f"month's ~{C['dc_delta']:.2f}-delta call and put, buy the same strikes in the next monthly expiry; target +{C['dc_tp']:.0%} / "
        f"stop -{C['dc_sl']:.0%} of the debit; far-month bid-ask must be <= {C['dc_max_spread_pct']:g}% of mid (else a "
        f"{C['dc_band'][0]:.2f}-{C['dc_band'][1]:.2f}-delta strike, usually a round 500/100); none -> put credit spread "
        f"~{C['fwd_pcs_delta']:.2f}-delta / {pw}-pt, target {C['fwd_pcs_tp']:.0%} of its credit (fallback).",
        f"5. else (VIX < {C['dc_min_vix']:g}) after a 10-day rise > +{C['cc_min_rise']:g}%"
        + (f" and 5-day > +{C['cc_min_5d']:g}%" if C.get("cc_min_5d") is not None else "")
        + f" -> CALL CALENDAR (group A, adopted 1-Dec-2026): sell the expiry month's ~{C['dc_delta']:.2f}-delta call, buy the same strike "
        f"in the next monthly expiry (same strike search / bid-ask gate); target +{C['cc_tp']:.0%} / stop -{C['cc_sl']:.0%} of the debit "
        f"(max loss = the debit); no fair price -> no trade; shadow-log the {pw}-pt put spread.",
        f"6. else (VIX < {C['dc_min_vix']:g}, no 10-day rise) -> NO TRADE; shadow-log the {pw}-pt put spread.",
        f"All: stop {C['sl']:.0%} of credit (calendars: of the debit), one check a day at {C['check_time']} incl. the entry day, "
        f"time exit on the last trading day on/before (front) expiry - {C['exit_dte']} days; 1 lot; no adjustments or re-entry.",
        f"Guards: pause and review at an account drawdown of Rs {C['dd_review_rs']:,.0f} per lot; re-check widths when NIFTY is "
        f"{C['level_review_pct']:g}% from {C['level_ref']:,.0f}. Record bid/ask next to every fill and the Kite basket margin.",
        f"Shadow log: earlier rule = {n}-pt condor if |move| <= {C['earlier_limit_pct']}%; the put spread in VIX < {C['dc_min_vix']:g} months.",
    ] + ([fly_text()] if C.get("if_shadow_widths") else [])


def fly_text():
    return (f"Shadow log in {'/'.join(map(str, C['if_shadow_widths']))}-pt condor months (15-Dec-2026, NOT traded): iron fly - sell the call and "
            f"put at the round-{C['if_step']} strike nearest NIFTY, buy both wings {C['if_wing']} pts out; target {C['if_tp']:.0%} of its credit, "
            + (f"stop {C['if_sl']:.0%}" if C.get("if_sl") is not None else "no stop (the wings cap the loss)") + ", same check and time exit.")


def fly_legs(chain, spot):
    """Iron fly for the shadow log: sold call + put at the round strike nearest NIFTY, wings if_wing points out. Same fallback as the
    backtest: next round centre (nearest to NIFTY first), then a wing if_wing_shifts nearer / further; a wing needs bid, ask and a price
    below its sold leg. Returns ([(leg, quote)] in sell_ce, buy_ce, sell_pe, buy_pe order, notes) or (None, notes)."""
    step, wing = C["if_step"], C["if_wing"]
    base, notes = int(round(spot / step) * step), []
    for s in sorted(C["if_centre_shifts"], key=lambda s: abs(base + s - spot)):
        k = base + s
        sold = {o: chain.get((k, o)) for o in ("CE", "PE")}
        if not all(q and q["px"] for q in sold.values()):
            notes.append(f"centre {k}: a sold leg has no price")
            continue
        legs = {"sell_ce": sold["CE"], "sell_pe": sold["PE"]}
        for opt, sgn, name in (("CE", 1, "buy_ce"), ("PE", -1, "buy_pe")):
            for w in C["if_wing_shifts"]:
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


def fwd_band(move):
    m, w = abs(move), C["fwd_signal_width"]
    rich, floor = C["fwd_wide_min_credit_pct"] * w / 100, C["fwd_min_credit_pct"] * w / 100
    if m <= C["fwd_narrow_move_pct"]:
        return (f"TRADE - width decided at {C['entry_time']} by the {w}-pt condor credit: >= {rich:.0f} pts -> {wide_label()}, "
                f"{floor:.0f}-{rich:.0f} pts -> {C['hedge_width']}-pt" + (" (+ iron fly shadow log)" if C['hedge_width'] in C.get("if_shadow_widths", []) else "")
                + f", below {floor:.0f} -> no condor (put spread check)")
    if m <= C["fwd_wide_move_pct"]:
        return f"TRADE ONLY IF RICH - {wide_label()} if the {w}-pt credit >= {rich:.0f} pts, else no condor (put spread check)"
    return f"NO CONDOR - 10-day move beyond +/-{C['fwd_wide_move_pct']}% (put spread check below)"


def fwd_decide(move, credit):
    m, w = abs(move), C["fwd_signal_width"]
    ratio = credit / w * 100
    if m <= C["fwd_wide_move_pct"] and ratio >= C["fwd_wide_min_credit_pct"]:
        return list(C["fwd_wide_widths"]), f"move {move:+.2f}% and credit {ratio:.1f}% >= {C['fwd_wide_min_credit_pct']:.0f}%"
    if m <= C["fwd_narrow_move_pct"] and ratio >= C["fwd_min_credit_pct"]:
        return [C["hedge_width"]], f"move {move:+.2f}%, credit {ratio:.1f}% (between {C['fwd_min_credit_pct']:.0f}% and {C['fwd_wide_min_credit_pct']:.0f}%)"
    if m > C["fwd_wide_move_pct"]:
        return [], f"move {move:+.2f}% beyond +/-{C['fwd_wide_move_pct']}%"
    return [], f"credit {ratio:.1f}% below the {C['fwd_min_credit_pct']:.0f}% floor" if ratio < C["fwd_min_credit_pct"] else \
        f"move {move:+.2f}% needs credit >= {C['fwd_wide_min_credit_pct']:.0f}%, it is {ratio:.1f}%"


def pcs_decide(move, move5):
    if move > C["fwd_pcs_rise_pct"] and move5 <= C["fwd_pcs_min_5d_pct"]:
        return False, f"10-day rise {move:+.2f}% but 5-day only {move5:+.2f}% (<= +{C['fwd_pcs_min_5d_pct']}%: rally stalled)"
    return True, f"10-day move {move:+.2f}%, 5-day {move5:+.2f}%"


def rule_c(move, move5, vix):
    ok, why = pcs_decide(move, move5)
    if not ok:
        return "SKIP", why
    if vix is None:
        return "VIX?", f"India VIX needed (DC if >= {C['dc_min_vix']:g}, else no trade) - {why}"
    if vix >= C["dc_min_vix"]:
        return "DC", f"VIX {vix:.2f} >= {C['dc_min_vix']:g} -> double calendar ({why})"
    m5 = C.get("cc_min_5d")
    if move > C["cc_min_rise"] and (m5 is None or move5 > m5):
        return "CC", f"VIX {vix:.2f} < {C['dc_min_vix']:g} after a 10-day rise {move:+.2f}% -> call calendar ({why}); shadow-log the put spread"
    return "NONE", f"VIX {vix:.2f} < {C['dc_min_vix']:g}, no 10-day rise > +{C['cc_min_rise']:g}% -> no trade ({why}); shadow-log the put spread"


def account_line(closed, open_rs=0.0):
    eq = peak = dd = 0.0
    for x in closed:
        eq += x
        peak = max(peak, eq)
        dd = min(dd, eq - peak)
    cur = min(0.0, eq + open_rs - peak)
    line = C["dd_review_rs"]
    m = (f"ACCOUNT: closed Rs {eq:+,.0f} ({len(closed)} trades), with this mark Rs {eq + open_rs:+,.0f}; drawdown now Rs {cur:,.0f} "
         f"({min(dd, cur) / C['capital_per_lot'] * 100:.1f}% of Rs {C['capital_per_lot']:,.0f} at worst); review line Rs -{line:,.0f}")
    if cur <= -line:
        m += "  -> REVIEW LINE REACHED: pause new entries and review"
    elif cur <= -0.75 * line:
        m += "  -> within 25% of the review line"
    return m


def tp_fraction(width):
    return C["fwd_wide_tp"] if width >= min(C["fwd_wide_widths"]) else C["tp"]


def near(x, line, tol):
    return abs(abs(x) - line) <= tol


# ---- commands ----
def cmd_rules(a):
    print(f"NIFTY IC forward test - chat edition, values built {C['built']} from the repo config")
    for line in rule_lines():
        print("  " + line)
    yrs = sorted({d(h).year for h in C["holidays"]})
    print(f"Lot size for a new expiry: {C['lot_sizes'][-1][1]}. NSE holiday lists built in for {yrs}.")
    if dt.date.today().year not in yrs or (dt.date.today().month == 12 and dt.date.today().year + 1 not in yrs):
        print("WARNING: holiday list may be missing the coming year - rebuild the skill after NSE publishes it.")


def cmd_plan(a):
    exp, hol = d(a.expiry), holidays(a.holiday)
    want = WEEKDAYS.index(C["expiry_weekday"][:3].title())
    nominal = exp + dt.timedelta(days=want - exp.weekday()) if exp.weekday() != want else exp
    en = nominal - dt.timedelta(days=C["entry_dte"])
    while not is_td(en, hol):
        en += dt.timedelta(days=1)
    ex = time_exit_date(exp, hol)
    print(f"expiry {exp} ({exp:%a}); lot size {lot_size(exp)}")
    if exp.weekday() != want:
        print(f"NOTE: expiry is a {exp:%a}, not a {C['expiry_weekday']} (holiday move?). Entry keeps the usual pattern.")
    print(f"entry {en} ({en:%a}) at {C['entry_time']} = {(exp - en).days} DTE")
    print(f"time exit {ex} ({ex:%a}) at {C['check_time']} (expiry - {C['exit_dte']} days, previous trading day if needed)")
    yrs = {d(h).year for h in C["holidays"]}
    if not {en.year, ex.year} <= yrs:
        print(f"WARNING: no NSE holiday list built in for {sorted({en.year, ex.year} - yrs)} - check NSE's holiday page.")
    print(f"evening before {en}: run filter with the last close before {en}.")


def vix_chg10(a):
    """India VIX change over 10 trading days in % (journal vix_chg10d_pct) - a note for the double-calendar study of
    11-Dec-2026, NOT a rule: --vix (close before entry) vs --vix10 (close 10 trading days before that); None if not given."""
    return None if (a.vix is None or not a.vix10) else (a.vix / a.vix10 - 1) * 100


def cmd_filter(a):
    if a.closes:
        pts = sorted((d(x.split(":")[0]), float(x.split(":")[1])) for x in a.closes.split(",") if x.strip())
        if len(pts) < C["lookback"] + 1:
            sys.exit(f"need {C['lookback'] + 1} closes (last close + {C['lookback']} before it); got {len(pts)}")
        pts = pts[-(C["lookback"] + 1):]
        last, five, ten = pts[-1][1], pts[-6][1], pts[0][1]
        print(f"closes used: last {pts[-1][0]} {last:.2f}, 5 days earlier {pts[-6][0]} {five:.2f}, "
              f"10 days earlier {pts[0][0]} {ten:.2f}")
    else:
        if a.last is None or a.ten is None:
            sys.exit("give --last and --ten (and --five), or --closes")
        last, five, ten = a.last, a.five, a.ten
    move = (last / ten - 1) * 100
    move5 = (last / five - 1) * 100 if five else None
    print(f"10-day move = {move:+.2f}%" + (f"   5-day move = {move5:+.2f}%" if move5 is not None else ""))
    print(f"FORWARD-TEST RULE: {fwd_band(move)}")
    if move5 is not None:
        k, why = rule_c(move, move5, a.vix)
        print(f"  if the condor is skipped (rule C): {dict(SKIP='SKIP THE MONTH', DC='DOUBLE CALENDAR', CC='CALL CALENDAR', NONE='NO TRADE', **{'VIX?': 'UNDECIDED'})[k]} - {why}")
    else:
        print("  rule C needs the 5-day move (--five) and India VIX (--vix)")
    print(f"earlier rule (shadow log): {'SKIP' if abs(move) > C['earlier_limit_pct'] else str(C['hedge_width']) + '-pt condor'}")
    for line in (C["fwd_wide_move_pct"], C["fwd_narrow_move_pct"], C["fwd_pcs_rise_pct"]):
        if near(move, line, 0.1):
            print(f"CLOSE CALL: the 10-day move is within 0.1 of {line}% - confirm both closes are NSE's OFFICIAL closes.")
            break
    vc = vix_chg10(a)
    if vc is not None:
        print(f"India VIX 10-day change = {vc:+.2f}% -> {'RISING' if vc > 0 else ('FALLING' if vc < 0 else 'FLAT')} "
              f"({a.vix:.2f} vs {a.vix10:.2f} 10 trading days earlier) - a note for the double-calendar study, NOT a rule")
    elif a.vix is not None:
        print("India VIX 10-day change: give --vix10 (VIX close 10 trading days before the last close) for the journal note")
    print(f"journal: filter_move_pct={move:.2f}" + (f", move_5d_pct={move5:.2f}" if move5 is not None else "")
          + (f", vix_entry={a.vix:.2f}" if a.vix is not None else "") + (f", vix_chg10d_pct={vc:.2f}" if vc is not None else ""))


def read_chain(path):
    text = open(path).read() if path != "-" else sys.stdin.read()
    rows = list(csv.DictReader(io.StringIO(text.strip())))
    def num(v):
        try:
            v = float(str(v).replace(",", "").strip())
            return v if v > 0 else 0.0
        except (TypeError, ValueError):
            return 0.0
    out = {}
    for r in rows:
        r = {k.strip().lower(): v for k, v in r.items() if k}
        k = int(float(r["strike"]))
        for opt in ("ce", "pe"):
            out[(k, opt.upper())] = dict(strike=k, opt=opt.upper(), bid=num(r.get(f"{opt}_bid")),
                                         ask=num(r.get(f"{opt}_ask")), last=num(r.get(f"{opt}_ltp")))
    return out


def price(q):
    bid, ask, last = q["bid"], q["ask"], q["last"]
    if bid > 0 and ask > 0:
        mid = (bid + ask) / 2
        if ask - bid <= MAX_SPREAD_FRACTION * mid:
            return mid, ""
        return (last, "WIDE bid-ask - last price") if bid <= last <= ask else (mid, "WIDE bid-ask")
    return (last, "NO BID/ASK - last price") if last > 0 else (None, "NO PRICE")


def cmd_strikes(a):
    exp = d(a.expiry)
    ts = dt.datetime.strptime(a.time, "%Y-%m-%d %H:%M") if a.time else dt.datetime.combine(dt.date.today(), dt.time(11, 16))
    T = (dt.datetime.combine(exp, dt.time(15, 30)) - ts) / dt.timedelta(days=365)
    spot, chain = a.spot, read_chain(a.chain)
    for q in chain.values():
        q["px"], q["flag"] = price(q)
        iv = implied_vol(q["px"], spot, q["strike"], T, q["opt"]) if q["px"] else None
        q["delta"] = abs(bs(spot, q["strike"], T, iv, q["opt"])[1]) if iv else None
    qty = lot_size(exp)
    print(f"expiry {exp}, {(exp - ts.date()).days} DTE, quotes at {ts:%d-%b-%Y %H:%M}, NIFTY {spot:.2f}, lot {qty}")
    away = (spot / C["level_ref"] - 1) * 100
    print(f"LEVEL CHECK: NIFTY is {away:+.1f}% from {C['level_ref']:,.0f}" + (f" - BEYOND +/-{C['level_review_pct']:g}%: re-check widths and "
          "credit lines" if abs(away) >= C["level_review_pct"] else f" (review at +/-{C['level_review_pct']:g}%)"))

    def best(opt, target):
        side = 1 if opt == "CE" else -1
        otm = [q for q in chain.values() if q["opt"] == opt and q["delta"] and (q["strike"] - spot) * side > 0]
        return min(otm, key=lambda q: abs(q["delta"] - target)) if otm else None

    def ok_pair(s_, b_):
        return s_ and b_ and s_["px"] and b_["px"] and b_["px"] < s_["px"]

    def spread(opt, target, width):
        side = 1 if opt == "CE" else -1
        b = best(opt, target)
        if b is None:
            return None, f"{opt}: no priced out-of-the-money strikes"
        tries = [(b["strike"], b["strike"] + side * width, "")]
        tries += [(b["strike"] + side * s, b["strike"] + side * (s + width), f"spread {abs(s)} pts {'closer' if s < 0 else 'further out'}")
                  for s in C["fallback_shifts"]]
        tries += [(b["strike"], b["strike"] + side * (width + e), f"hedge widened to {width + e}") for e in C["fallback_hedge_extra"]]
        for ks, kb, why in tries:
            s_, b_ = chain.get((ks, opt)), chain.get((kb, opt))
            if ok_pair(s_, b_):
                return (s_, b_), (f"{opt}: {b['strike']}/{b['strike'] + side * width} not usable -> {ks}/{kb} ({why})" if why else "")
        return None, f"{opt}: no usable hedge price near {b['strike']} ({width}-pt) - check the chain"

    def show(title, legs, width, tpf):
        print(f"\n{title}")
        print("  leg      strike   delta     bid     ask   price  note")
        for name, q in legs:
            dl = f"{q['delta']:.3f}" if q["delta"] else "  -  "
            print(f"  {name:8} {q['strike']:6d}  {dl}  {q['bid']:7.2f} {q['ask']:7.2f} {q['px']:7.2f}  {q['flag']}")
        cr = sum((q["px"] if n.startswith("sell") else -q["px"]) for n, q in legs)
        worst = sum((q["bid"] if n.startswith("sell") else -q["ask"]) for n, q in legs)
        wd = max(abs(legs[i][1]["strike"] - legs[i + 1][1]["strike"]) for i in range(0, len(legs), 2))
        print(f"  credit {cr:.2f} pts = {cr / width * 100:.1f}% of {width}; at bid/ask {worst:.2f} (slippage {cr - worst:.2f})")
        print(f"  target +{tpf * cr:.2f} pts ({tpf:.0%}), stop -{C['sl'] * cr:.2f}, max loss {wd - cr:.2f} pts; "
              f"Rs credit {cr * qty:,.0f}, Rs max loss {(wd - cr) * qty:,.0f}")
        return cr

    sig, narrow, wides = C["fwd_signal_width"], C["hedge_width"], C["fwd_wide_widths"]
    built = {}
    for w in sorted(set(wides + [narrow, sig])):
        ce, nce = spread("CE", C["target_delta"], w)
        pe, npe = spread("PE", C["target_delta"], w)
        built[w] = (None if not (ce and pe) else [("sell_ce", ce[0]), ("buy_ce", ce[1]), ("sell_pe", pe[0]), ("buy_pe", pe[1])],
                    [n for n in (nce, npe) if n])
    credits = {}
    for w, (legs, notes) in built.items():
        for n in notes:
            print(f"NOTE {w}-pt: {n}")
        if legs:
            credits[w] = sum((q["px"] if n.startswith("sell") else -q["px"]) for n, q in legs)
    ladder = [credits[w] for w in sorted(credits)]
    if any(x >= y for x, y in zip(ladder, ladder[1:])):
        print("WARNING: credit does not rise with width - a stale/bad price is likely; check the hedge strikes.")

    print("\n=== Decision ===")
    widths, move, move5 = None, a.move, a.move5
    if move is None:
        print("10-day move not given (--move) - decision left open.")
    elif sig not in credits:
        print(f"{sig}-pt condor cannot be priced - decide by hand from the broker chain.")
    else:
        widths, why = fwd_decide(move, credits[sig])
        print(f"10-day move {move:+.2f}%; {sig}-pt credit {credits[sig]:.2f} pts = {credits[sig] / sig * 100:.1f}% (credit test)")
        print(f"DECISION: {'NO CONDOR' if not widths else '+'.join(map(str, widths)) + '-pt condor'} - {why}")
        for line in (C["fwd_wide_min_credit_pct"], C["fwd_min_credit_pct"]) if abs(move) <= C["fwd_wide_move_pct"] else ():
            if abs(credits[sig] - line * sig / 100) <= 3:
                print(f"CLOSE CALL: credit within 3 pts of {line * sig / 100:.0f} - confirm the leg prices live.")
        print(f"earlier rule (shadow log): {'SKIP' if abs(move) > C['earlier_limit_pct'] else str(narrow) + '-pt condor'}")

    journal = dict(trade_id=f"FT{exp:%y%m}", entry_date=ts.date().isoformat(), entry_time=f"{ts:%H:%M}", expiry=exp.isoformat(), lot_qty=qty,
                   filter_move_pct="" if move is None else f"{move:.2f}", move_5d_pct="" if move5 is None else f"{move5:.2f}",
                   credit_400_pts=f"{credits.get(400, ''):.2f}" if 400 in credits else "",
                   credit_300_pts=f"{credits.get(300, ''):.2f}" if 300 in credits else "",
                   earlier_rule_decision="" if move is None else ("SKIP" if abs(move) > C["earlier_limit_pct"] else f"IC{narrow}"),
                   vix_entry="" if a.vix is None else f"{a.vix:.2f}", nifty_entry=f"{spot:.2f}",
                   vix_chg10d_pct="" if vix_chg10(a) is None else f"{vix_chg10(a):.2f}")
    for w, (legs, _) in built.items():
        if legs:
            role = "CHOSEN" if widths and w in widths else ("credit test" if w == sig else "shadow / not chosen")
            show(f"{w}-pt condor ({role})", legs, w, tp_fraction(w))
    chosen = None
    if widths:
        chosen = built[widths[0]][0]
        journal.update(structure="IC", hedge_width=widths[0], rule_decision=f"IC{widths[0]}")
    elif widths == [] or move is None:
        print("\n=== Condor skipped: rule C ===")
        kind = None
        if move is not None and move5 is not None:
            kind, why = rule_c(move, move5, a.vix)
            print(f"RULE C DECISION: {dict(SKIP='SKIP THE MONTH', DC='DOUBLE CALENDAR', CC='CALL CALENDAR', NONE='NO TRADE', **{'VIX?': 'UNDECIDED'})[kind]} - {why}")
        else:
            print("needs --move, --move5 and --vix")
        dc_legs = None
        cals = [o for o in (("DC", ("CE", "PE")), ("CC", ("CE",))) if kind in (o[0], "VIX?", None)]
        if cals and (not a.back_chain or not a.back_expiry):
            print("calendar: give --back-chain (next monthly expiry's chain, same CSV format) and --back-expiry to price it")
        elif cals:
            bk = d(a.back_expiry)
            back = read_chain(a.back_chain)
            for q in back.values():
                q["px"], q["flag"] = price(q)
            lo, hi = C["dc_band"]
            for tag, opts in cals:
                name = "Double calendar" if tag == "DC" else "Call calendar"
                legs, notes = {}, []
                for opt in opts:
                    side = 1 if opt == "CE" else -1
                    cand = sorted([q for q in chain.values() if q["opt"] == opt and q["delta"] and lo <= q["delta"] <= hi
                                   and (q["strike"] - spot) * side > 0], key=lambda q: abs(q["delta"] - C["dc_delta"]))
                    for i, f in enumerate(cand):
                        b = back.get((f["strike"], opt))
                        if not (b and b["px"] and b["bid"] > 0 and b["ask"] > 0 and f["bid"] > 0 and f["ask"] > 0 and b["px"] > f["px"]):
                            continue
                        wide = (b["ask"] - b["bid"]) / ((b["ask"] + b["bid"]) / 2) * 100
                        if wide > C["dc_max_spread_pct"]:
                            notes.append(f"{opt} {f['strike']}: far-month bid-ask {wide:.1f}% > {C['dc_max_spread_pct']:g}% - skipped")
                            continue
                        legs[opt] = (f, b)
                        if i:
                            notes.append(f"{opt}: nearest {C['dc_delta']:.2f}-delta strike {cand[0]['strike']} not fair in both months -> {f['strike']}")
                        break
                for n in notes:
                    print(f"NOTE: {n}")
                if len(legs) == len(opts):
                    cl = []
                    for o in opts:
                        cl += [(f"sell_{o.lower()}", legs[o][0]), (f"buy_{o.lower()}", legs[o][1])]
                    print(f"\n{name} ({'CHOSEN' if kind == tag else 'priced'}): sell {exp} / buy {bk}")
                    print("  leg      strike   delta     bid     ask   price  note")
                    for n, q in cl:
                        dl = f"{q['delta']:.3f}" if q.get("delta") else "  -  "
                        print(f"  {n:8} {q['strike']:6d}  {dl}  {q['bid']:7.2f} {q['ask']:7.2f} {q['px']:7.2f}  {q['flag']}")
                    debit = sum(legs[o][1]["px"] - legs[o][0]["px"] for o in opts)
                    worst = sum(legs[o][1]["ask"] - legs[o][0]["bid"] for o in opts)
                    tpf, slf = (C["dc_tp"], C["dc_sl"]) if tag == "DC" else (C["cc_tp"], C["cc_sl"])
                    print(f"  debit {debit:.2f} pts (at bid/ask {worst:.2f}, slippage {worst - debit:.2f}); Rs {debit * qty:,.0f}"
                          + (" = the maximum loss" if tag == "CC" else ""))
                    print(f"  target +{tpf * debit:.2f} pts ({tpf:.0%}), stop -{slf * debit:.2f} ({slf:.0%} of the debit)")
                    if tag == "CC":
                        print("  watch: a NIFTY fall of > 2% after entry cost 70-86% of the debit in the backtest - the stop rarely bites")
                    if kind == tag:
                        chosen = cl
                        if tag == "DC":
                            dc_legs = cl
                        journal.update(structure=tag, rule_decision=tag, back_expiry=bk.isoformat())
                else:
                    print(f"{name.lower()}: no strike passes the far-month bid-ask gate" + (
                        " -> FALLBACK: the put spread is the trade" if kind == tag == "DC" else
                        " -> NO TRADE this month (the put spread stays a shadow line)" if kind == tag == "CC" else ""))
        pcs_ok = kind == "DC" and dc_legs is None and bool(a.back_chain)
        for w in C["fwd_pcs_widths"] + C["fwd_pcs_alt_widths"]:
            pe, note = spread("PE", C["fwd_pcs_delta"], w)
            if not pe:
                print(f"{w}-pt put spread: {note}")
                continue
            if note:
                print(f"NOTE: {note}")
            role = ("CHOSEN (DC fallback)" if pcs_ok else "shadow log") if w in C["fwd_pcs_widths"] else "shadow log"
            cr = show(f"{w}-pt put spread ({role})", [("sell_pe", pe[0]), ("buy_pe", pe[1])], w, C["fwd_pcs_tp"])
            journal[f"pcs_credit_{w}_pts"] = f"{cr:.2f}"
            if w in C["fwd_pcs_widths"] and pcs_ok:
                chosen = [("sell_pe", pe[0]), ("buy_pe", pe[1])]
                journal.update(structure="PCS", hedge_width=w, rule_decision=f"PCS{w}")
        if kind in ("SKIP", "NONE") or (kind == "CC" and not chosen):
            journal.update(structure="", rule_decision="SKIP" if kind == "SKIP" else "NONE")
    fly_journal, fw = None, C.get("if_shadow_widths") or []
    if fw and (widths is None or (widths and set(widths) & set(fw))):      # iron fly shadow log in the 300-pt condor months (15-Dec-2026)
        rows_f, notes_f = fly_legs(chain, spot)
        wing = C["if_wing"]
        title = (f"IRON FLY - SHADOW LOG, NOT TRADED (wings {wing} pts)" if widths else
                 f"iron fly (wings {wing} pts) - shadow-log it only if the decision is the {'/'.join(map(str, fw))}-pt condor")
        if rows_f is None:
            print(f"\n{title}: cannot be priced - {'; '.join(notes_f)}")
        else:
            for n in notes_f:
                print(f"NOTE fly: {n}")
            print(f"\n{title}")
            print("  leg      strike   delta     bid     ask   price  note")
            for n, q in rows_f:
                dl = f"{q['delta']:.3f}" if q["delta"] else "  -  "
                print(f"  {n:8} {q['strike']:6d}  {dl}  {q['bid']:7.2f} {q['ask']:7.2f} {q['px']:7.2f}  {q['flag']}")
            qd = dict(rows_f)
            cr = qd["sell_ce"]["px"] + qd["sell_pe"]["px"] - qd["buy_ce"]["px"] - qd["buy_pe"]["px"]
            worst = qd["sell_ce"]["bid"] + qd["sell_pe"]["bid"] - qd["buy_ce"]["ask"] - qd["buy_pe"]["ask"]
            wmax = max(qd["buy_ce"]["strike"] - qd["sell_ce"]["strike"], qd["sell_pe"]["strike"] - qd["buy_pe"]["strike"])
            print(f"  credit {cr:.2f} pts; at bid/ask {worst:.2f} (slippage {cr - worst:.2f})")
            print(f"  target +{C['if_tp'] * cr:.2f} pts ({C['if_tp']:.0%} of credit), "
                  + (f"stop -{C['if_sl'] * cr:.2f}" if C.get("if_sl") is not None else "no stop")
                  + f", max loss {wmax - cr:.2f} pts; Rs credit {cr * qty:,.0f}, Rs target {C['if_tp'] * cr * qty:,.0f}, Rs max loss {(wmax - cr) * qty:,.0f}")
            if widths:
                fly_journal = dict(journal, trade_id=f"{journal['trade_id']}S", structure="IF", rule_decision="SHADOW", hedge_width=wing,
                                   notes=f"shadow: iron fly in a {widths[0]}-pt condor month (rule of 15-Dec-2026) - target "
                                         f"{C['if_tp']:.0%} of credit; no stop; not traded")
                for n, q in rows_f:
                    fly_journal[n] = q["strike"]
                    fly_journal[f"paper_px_{n}"] = f"{q['px']:.2f}"
                    fly_journal[f"bidask_{n}"] = f"{q['bid']:.2f}/{q['ask']:.2f}"
    if chosen:
        for n, q in chosen:
            journal[n] = q["strike"]
            journal[f"paper_px_{n}"] = f"{q['px']:.2f}"
            journal[f"bidask_{n}"] = f"{q['bid']:.2f}/{q['ask']:.2f}"
    print("\nThese are the strikes the rules point to, not an instruction to trade. Confirm live prices in the broker.")
    print("JOURNAL LINE (keep it; paste it back for the daily check):")
    print(",".join(JOURNAL_COLS))
    print(",".join(str(journal.get(c, "")).replace(",", ";") for c in JOURNAL_COLS))
    if fly_journal:
        print("SHADOW JOURNAL LINE - iron fly, NOT traded (keep it too; paste it back for its own daily check):")
        print(",".join(str(fly_journal.get(c, "")).replace(",", ";") for c in JOURNAL_COLS))


def floats(s, n=4):
    v = [float(x) if str(x).strip() else 0.0 for x in str(s).split(",")]
    if len(v) != n:
        sys.exit(f"expected {n} comma-separated values (sell_ce,buy_ce,sell_pe,buy_pe), got {s!r}")
    return v


def cmd_check(a):
    if a.row:
        line = a.row.strip()
        vals = next(csv.reader([line]))
        if vals and vals[0] == "trade_id":
            sys.exit("paste the data line, not the header")
        t = dict(zip(JOURNAL_COLS, vals + [""] * (len(JOURNAL_COLS) - len(vals))))
        exp, entry_day = d(t["expiry"]), d(t["entry_date"])
        strikes = [float(t[k] or 0) for k in ("sell_ce", "buy_ce", "sell_pe", "buy_pe")]
        e = [float(t[f"paper_px_{k}"] or 0) for k in ("sell_ce", "buy_ce", "sell_pe", "buy_pe")]
        tid = t.get("trade_id", "")
        cc = str(t.get("structure", "")).upper().startswith("CC")
        dc = str(t.get("structure", "")).upper().startswith("DC") or cc
        fly = str(t.get("structure", "")).upper().startswith("IF")
    else:
        if not (a.expiry and a.entry_date and a.strikes and a.entry_px):
            sys.exit("give --row, or --expiry --entry-date --strikes --entry-px")
        exp, entry_day, strikes, e, tid = d(a.expiry), d(a.entry_date), floats(a.strikes), floats(a.entry_px), ""
        cc = a.cc
        dc = a.dc or cc
        fly = a.fly and not dc
    today = d(a.date) if a.date else dt.date.today()
    now = floats(a.now)
    pcs = strikes[0] == 0 and not dc
    credit = e[0] + e[2] - e[1] - e[3]
    pnl = credit - (now[0] + now[2] - now[1] - now[3])
    if dc:
        debit = -credit
        credit, width, tpf = debit, 0, (C["cc_tp"] if cc else C["dc_tp"])   # P&L = value now - debit (same formula); % of the debit
    elif pcs:
        width, tpf = strikes[2] - strikes[3], C["fwd_pcs_tp"]
    else:
        width = max(strikes[1] - strikes[0], strikes[2] - strikes[3])
        tpf = C["if_tp"] if fly else tp_fraction(width)
    slf = ((C["cc_sl"] if cc else C["dc_sl"]) if dc else (C.get("if_sl") if fly else C["sl"]))   # iron fly: no stop
    tp, sl = tpf * credit, (None if slf is None else -slf * credit)
    ex = time_exit_date(exp, holidays(a.holiday))
    gap = (a.open / a.prev_close - 1) * 100 if (a.open and a.prev_close) else None
    gap_flag = gap is not None and gap >= 1.0
    action = "STOPLOSS" if (sl is not None and pnl <= sl) else "TARGET" if pnl >= tp else "TIME" if today >= ex else "HOLD"
    qty = lot_size(exp)
    kind = ("call calendar" if cc else "double calendar" if dc else "put credit spread" if pcs else
            f"iron fly, wings {width:.0f} pts (SHADOW LOG, not traded)" if fly else f"{width:.0f}-pt condor")
    print(f"{kind}, entry {entry_day}, (front) expiry {exp}, lot {qty}")
    print(f"{today}: {'debit' if dc else 'credit'} {credit:.2f}  P&L {pnl:+.2f} pts ({pnl / credit * 100:+.0f}% of {'debit' if dc else 'credit'}) = Rs {pnl * qty:+,.0f}")
    print(f"target {tp:+.2f} ({tpf:.0%}), " + (f"stop {sl:+.2f}" if sl is not None else f"no stop (max loss at expiry {width - credit:.2f} pts)")
          + f", time exit {ex}")
    if gap is not None:
        print(f"gap {gap:+.2f}% vs previous close; gap-up >= 1%: {'YES (log it - exit rule is OFF)' if gap_flag else 'no'}")
    print(f"ACTION: {action}" + ("  -> close all legs at the 15:16 prices" if action != "HOLD" else ""))
    closed = [float(x) for x in str(a.closed or "").split(",") if x.strip()]
    if fly or str(tid).endswith("S"):
        print("shadow line - not part of the account (no ACCOUNT line)")
    else:
        print(account_line(closed, pnl * qty) + ("" if a.closed else "  (pass --closed with the Rs results of the closed trades for the full account)"))
    print("DAILY JOURNAL LINE: date,trade_id,sell_ce,buy_ce,sell_pe,buy_pe,pnl_pts,pnl_pct_of_credit,action,gap_pct,gap_flag")
    print(",".join(map(str, [today, tid, *now, f"{pnl:.2f}", f"{pnl / credit * 100:.1f}", action,
                             "" if gap is None else f"{gap:.2f}", int(gap_flag)])))


def cmd_fills(a):
    """Slippage of paper fills vs the bid/ask mid: --legs "name:side:fill:bid:ask,..." (side = buy or sell for that fill)."""
    rows = []
    for item in a.legs.split(","):
        if not item.strip():
            continue
        name, side, fill, bid, ask = item.split(":")
        mid = (float(bid) + float(ask)) / 2
        cost = (float(fill) - mid) if side.lower() == "buy" else (mid - float(fill))
        rows.append((name, side, float(fill), mid, cost))
    print("  leg       side   fill      mid    cost pts (positive = paid away)")
    for r in rows:
        print(f"  {r[0]:9} {r[1]:4} {r[2]:8.2f} {r[3]:8.2f} {r[4]:+8.2f}")
    tot = sum(r[4] for r in rows)
    print(f"total {tot:+.2f} pts" + (f" = Rs {tot * a.lot:+,.0f}" if a.lot else "") +
          f"; per leg per fill {tot / max(len(rows), 1):+.2f} pts vs the backtest's {C['backtest_slip']:g}")
    if a.margin:
        print(f"margin Rs {a.margin:,.0f}" + (f"; result Rs {a.result:+,.0f} = {a.result / a.margin * 100:+.1f}% of margin" if a.result is not None else ""))


def main():
    ap = argparse.ArgumentParser(description="NIFTY IC forward test - chat edition")
    s = ap.add_subparsers(dest="cmd", required=True)
    s.add_parser("rules")
    x = s.add_parser("plan")
    x.add_argument("--expiry", required=True)
    x.add_argument("--holiday", action="append", default=[])
    x = s.add_parser("filter")
    x.add_argument("--last", type=float)
    x.add_argument("--five", type=float)
    x.add_argument("--ten", type=float)
    x.add_argument("--closes", help='"YYYY-MM-DD:close,..." - at least 11 closes ending with the last close before entry')
    x.add_argument("--vix", type=float, help="India VIX close before entry (rule C)")
    x.add_argument("--vix10", type=float, help="India VIX close 10 trading days before that (journal vix_chg10d_pct; not a rule)")
    x = s.add_parser("strikes")
    x.add_argument("--expiry", required=True)
    x.add_argument("--spot", type=float, required=True)
    x.add_argument("--chain", required=True, help="CSV file (or - for stdin)")
    x.add_argument("--time", help='"YYYY-MM-DD HH:MM" of the quotes (default today 11:16)')
    x.add_argument("--move", type=float)
    x.add_argument("--move5", type=float)
    x.add_argument("--vix", type=float, help="India VIX close before entry (rule C)")
    x.add_argument("--vix10", type=float, help="India VIX close 10 trading days before that (journal vix_chg10d_pct; not a rule)")
    x.add_argument("--back-chain", help="CSV of the NEXT monthly expiry's chain (for the double calendar)")
    x.add_argument("--back-expiry", help="that expiry, YYYY-MM-DD")
    x = s.add_parser("check")
    x.add_argument("--row")
    x.add_argument("--expiry")
    x.add_argument("--entry-date")
    x.add_argument("--strikes")
    x.add_argument("--entry-px")
    x.add_argument("--now", required=True)
    x.add_argument("--date")
    x.add_argument("--open", type=float)
    x.add_argument("--prev-close", type=float)
    x.add_argument("--holiday", action="append", default=[])
    x.add_argument("--dc", action="store_true", help="double calendar (when not using --row)")
    x.add_argument("--cc", action="store_true", help="call calendar (when not using --row); --now \"sce,bce,0,0\"")
    x.add_argument("--fly", action="store_true", help="iron fly shadow row (when not using --row): target 20%% of credit, no stop")
    x.add_argument("--closed", help='Rs results of the closed trades so far, "x,y,..." (account drawdown)')
    x = s.add_parser("fills")
    x.add_argument("--legs", required=True, help='"name:buy|sell:fill:bid:ask,..." one item per fill')
    x.add_argument("--lot", type=int)
    x.add_argument("--margin", type=float)
    x.add_argument("--result", type=float, help="trade result in Rs (for return on margin)")
    a = ap.parse_args()
    {"rules": cmd_rules, "plan": cmd_plan, "filter": cmd_filter, "strikes": cmd_strikes, "check": cmd_check, "fills": cmd_fills}[a.cmd](a)


if __name__ == "__main__":
    main()
