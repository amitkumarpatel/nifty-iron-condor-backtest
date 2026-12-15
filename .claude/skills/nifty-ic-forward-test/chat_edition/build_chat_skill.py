#!/usr/bin/env python3
"""Build the chat edition of the forward-test skill (for Claude chat / mobile) from the repo config.

Run from the repo root:  python .claude/skills/nifty-ic-forward-test/chat_edition/build_chat_skill.py
Writes   .claude/skills/nifty-ic-forward-test/chat_edition/dist/nifty-ic-chat/  (SKILL.md + scripts/ic_chat.py)
and the upload file  .claude/skills/nifty-ic-forward-test/chat_edition/nifty-ic-chat.zip
Rebuild and re-upload whenever the rules, lot size or NSE holiday list change (e.g. each December).
"""
import csv
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
from strategies.iron_condor import config as c  # noqa: E402

TEMPLATE_JOURNAL = HERE.parent / "assets" / "forward_trades_template.csv"


def values():
    cols = next(csv.reader(open(TEMPLATE_JOURNAL)))
    return dict(
        built=dt.date.today().isoformat(),
        entry_time=c.ENTRY_TIME, check_time=c.CHECK_TIME, entry_dte=int(c.ENTRY_DTE), exit_dte=int(c.EXIT_DTE),
        expiry_weekday=str(c.EXPIRY_WEEKDAY), lookback=int(c.TREND_LOOKBACK_DAYS), target_delta=0.30,
        hedge_width=int(c.HEDGE_WIDTH), tp=float(c.TP_FRACTION), sl=float(c.SL_FRACTION),
        earlier_limit_pct=float(c.SKIP_IF_10D_MOVE_PCT),
        fwd_signal_width=int(c.FWD_SIGNAL_WIDTH), fwd_wide_widths=[int(w) for w in c.FWD_WIDE_WIDTHS],
        fwd_wide_move_pct=float(c.FWD_WIDE_MOVE_PCT), fwd_wide_min_credit_pct=float(c.FWD_WIDE_MIN_CREDIT_PCT),
        fwd_narrow_move_pct=float(c.FWD_NARROW_MOVE_PCT), fwd_min_credit_pct=float(c.FWD_MIN_CREDIT_PCT),
        fwd_wide_tp=float(c.FWD_WIDE_TP_FRACTION), fwd_pcs_delta=float(c.FWD_PCS_DELTA),
        fwd_pcs_widths=[int(w) for w in c.FWD_PCS_WIDTHS], fwd_pcs_alt_widths=[int(w) for w in c.FWD_PCS_ALT_WIDTHS],
        fwd_pcs_rise_pct=float(c.FWD_PCS_RISE_PCT), fwd_pcs_min_5d_pct=float(c.FWD_PCS_MIN_5D_PCT),
        fwd_pcs_tp=float(c.FWD_PCS_TP_FRACTION),
        dc_min_vix=float(c.FWD_DC_MIN_VIX), dc_delta=float(c.FWD_DC_DELTA), dc_band=[float(x) for x in c.FWD_DC_DELTA_BAND],
        dc_tp=float(c.FWD_DC_TP_FRACTION), dc_sl=float(c.FWD_DC_SL_FRACTION), dc_max_spread_pct=float(c.FWD_DC_MAX_SPREAD_PCT),
        cc_min_rise=float(c.FWD_CC_MIN_RISE_PCT), cc_min_5d=None if c.FWD_CC_MIN_5D_PCT is None else float(c.FWD_CC_MIN_5D_PCT),
        cc_tp=float(c.FWD_CC_TP_FRACTION), cc_sl=float(c.FWD_CC_SL_FRACTION),
        if_shadow_widths=[int(w) for w in (getattr(c, "FWD_IF_SHADOW_WIDTHS", []) or [])], if_wing=int(getattr(c, "FWD_IF_WING", 700)),
        if_step=int(getattr(c, "FWD_IF_STEP", 100)), if_tp=float(getattr(c, "FWD_IF_TP_FRACTION", 0.2)),
        if_sl=None if getattr(c, "FWD_IF_SL_FRACTION", None) is None else float(c.FWD_IF_SL_FRACTION),
        if_centre_shifts=[int(x) for x in getattr(c, "FWD_IF_CENTRE_SHIFTS", [0, 100, -100])],
        if_wing_shifts=[int(x) for x in getattr(c, "FWD_IF_WING_SHIFTS", [0, 100, -100, 50, -50])],
        level_ref=float(c.FWD_LEVEL_REF_NIFTY), level_review_pct=float(c.FWD_LEVEL_REVIEW_PCT),
        capital_per_lot=float(c.FWD_CAPITAL_PER_LOT), dd_review_rs=float(c.FWD_DD_REVIEW_RS), backtest_slip=float(c.FWD_BACKTEST_SLIP_PTS),
        fallback_shifts=[int(x) for x in c.FALLBACK_SHIFTS], fallback_hedge_extra=[int(x) for x in c.FALLBACK_HEDGE_EXTRA],
        lot_sizes=[[str(a), int(b)] for a, b in c.LOT_SIZES if str(a) >= "2025-01-01"],
        holidays=sorted(str(h) for h in getattr(c, "NSE_HOLIDAYS", [])),
        muhurat_days=sorted(str(h) for h in c.MUHURAT_DAYS if str(h) >= "2025-01-01"),
        risk_free_rate=float(c.RISK_FREE_RATE), div_yield=float(getattr(c, "DIV_YIELD", 0.0)),
        journal_cols=cols,
    )


def main():
    v = values()
    dist = HERE / "dist" / "nifty-ic-chat"
    if dist.exists():
        shutil.rmtree(dist)
    (dist / "scripts").mkdir(parents=True)
    script = (HERE / "ic_chat_template.py").read_text().replace("__CONFIG_JSON__", json.dumps(v, indent=1))
    (dist / "scripts" / "ic_chat.py").write_text(script)
    rules = subprocess.run([sys.executable, str(dist / "scripts" / "ic_chat.py"), "rules"], capture_output=True, text=True,
                           check=True).stdout.splitlines()[1:-1]
    md = (HERE / "SKILL_template.md").read_text().replace("__BUILT__", v["built"])
    md = md.replace("__RULES__", "\n".join("- " + r.strip() for r in rules if r.strip()))
    sec = (HERE / "sheet_section.md").read_text()
    sid = os.environ.get("IC_SHEET_ID", "").strip()
    url = f"https://docs.google.com/spreadsheets/d/{sid}/edit" if sid else "(not set yet - ask the user for the link once)"
    ncols = len(v["journal_cols"])
    def colname(n):
        r = ""
        while n:
            n, m = divmod(n - 1, 26); r = chr(65 + m) + r
        return r
    sec = (sec.replace("__SHEET_URL__", url).replace("__SHEET_ID__", sid or "UNKNOWN").replace("__N__", str(ncols))
           .replace("__FIRST__", v["journal_cols"][0]).replace("__LAST__", v["journal_cols"][-1]).replace("__LASTCOL__", colname(ncols)))
    (dist / "SKILL.md").write_text(md.rstrip() + "\n\n" + sec)
    zp = HERE / "nifty-ic-chat.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(dist.rglob("*")):
            if f.is_file():
                z.write(f, Path("nifty-ic-chat") / f.relative_to(dist))
    print(f"built {dist} and {zp} (values from config, {v['built']})")


if __name__ == "__main__":
    main()
