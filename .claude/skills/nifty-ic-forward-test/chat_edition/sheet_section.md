## Journal in Google Sheets (Claude only)
The user's journal is the Google Sheet __SHEET_URL__ (spreadsheet id `__SHEET_ID__`), tab `Journal`: row 1 holds the journal columns in the
script's order (`__FIRST__ ... __LAST__`, __N__ columns, A to __LASTCOL__), one row per cycle (shadow rows have a trade_id ending in `S`). Tabs `Summary`
and `Guide` are formulas and help - never write to them, never change row 1, never delete rows. If the id is UNKNOWN / not set, ask the user for the sheet link once.
- **Write every journal line to the sheet** with the Google Sheets connector, without being asked: after `strikes` (entry decision, including SKIP rows),
  after the fills, after each `check` that closes a trade (exit date, reason, exit prices), and for shadow rows. Split the line on commas into __N__
  values (pad with ""); numbers as numbers, empty fields as "".
- **Which row:** read `Journal!A:__LASTCOL__` first. A row with the same trade_id is this trade: overwrite it with `update_values` on
  `Journal!A<row>:__LASTCOL__<row>`. Otherwise `append_values` to `Journal!A1`.
- **Check it:** read the row back and tell the user "sheet updated, row N" with trade_id, structure, strikes, fills and result. Still show the journal line.
- **Screenshots (broker orders / positions / P&L, e.g. Groww or Kite):** read each leg's side, strike, expiry, quantity, price and time. Show what you read in
  one short list and let the user correct it. Then: entry screenshot -> put the fills into `paper_px_*` (or the real-fill columns), bid/ask if visible, `lot_qty`,
  `margin_rs` if shown; exit screenshot -> `exit_date`, `exit_reason` (from the rule, not guessed), `exit_px_*`. Check the strikes and widths against the rule's
  pick and say plainly if they differ (write "DEVIATION: ..." in `notes`). Never place or change an order.
- **`account`:** read the closed rows from the sheet, write them as CSV with the header to a file, and run the script's account command on it.
- If the Google Sheets connector is not available, say so in one line ("turn on the Google Sheets connector for this chat") and give the journal line to paste
  (Data > Split text to columns, comma).
