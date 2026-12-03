# IV Crusher

Earnings-volatility calendar-spread scanner (sell front-month, buy back-month call, same strike,
the day before earnings). Data from Yahoo (yfinance), the Yahoo earnings calendar and Finviz.
Paper trading only so far. SYSTEM_DOCS.md is the full system reference (last verified 2026-12-03).

## Status

- The Schwab Trader API application is **pending**. `MIGRATION_PLAN.md` is the plan and the fallback
  if Yahoo blocks again. Until then everything runs on yfinance 1.8.0 (0.2.54 was blocked in May).
- No credentials, keys or tokens belong in this file, in docs, or in source code.

## Layout

- `calculator.py`: signal engine. `analyze_ticker()` returns the three signals plus `underlying_price`
  and the ATM call/put bid/ask (informational). Thresholds are fixed.
- `earnings_calendar.py`: Yahoo calendar scrape + Finviz volume filter (>= 1.5M, 20 rows/page,
  div-grid parser, 1-2 s between pages). No yfinance. Exits with
  `VOLUME LOOKUP FAILED -- not a no-trade day` if the lookup returns nothing or < half the tickers.
- `batch_scanner.py`: runs the scan; `apply_sanity_filter()` downgrades to AVOID with a reason
  (price < $5, expected move > 40%, missing/zero or crossed ATM quote, spread > 75% of mid).
- `daily_brief.py`: trade cards. Debit = back mid - front mid, same strike on both legs; card says
  "Debit estimated from mids -- verify in thinkorswim before entering."
  Flags: `--mock` (offline), `--save` (writes trades_YYYY-MM-DD.md), `--email`.
- `trade_log.py`: `log`, `close TICKER`, `view`, `stats` over `trades.csv` (39-column schema).
- `preview_5day.py`: one-off 5-day table, saved as preview_YYYY-MM-DD.md.
- `tests/`: stage tests. Stages 1-3 call live services; do not run them casually.
- `trades.csv`, `email_config.json`, `schwab_config.json`, tokens: git-ignored.
- Other files: `SYSTEM_DOCS.md`, `MIGRATION_PLAN.md`, `trades_stage4_backup.csv` (old test data,
  ignored by the tool), `requirements.txt`, dated `trades_*.md` / `preview_*.md` outputs.
- Everything the tool imports stays in the project root.

## Setup

Python 3.13. `pip install -r requirements.txt`, but requirements.txt is stale: it pins
`yfinance==0.2.54` (use >= 1.8.0) and omits `pandas` and `pandas_market_calendars`
(see SYSTEM_DOCS.md Section 17). Verify with `python daily_brief.py --mock`.

## Daily routine (paper trading)

1. Once, around 3:00 PM on trading days: `python daily_brief.py --save`. Never repeat live scans.
2. Check each card's legs in thinkorswim (debits are Yahoo mid estimates).
3. Paper trade with `python trade_log.py log` and put "paper trade" in notes (enter by 3:45 PM).
4. Close next morning by 9:45 AM with `python trade_log.py close TICKER`.

## Known quirks (not fixed)

- "Next entry window" can point at a day with nothing tradeable.
- The brief's "POSITIONS TO CLOSE" section reads old column names and shows nothing; use `trade_log.py view`.
- The brief's footer still says to scan "tomorrow morning"; the real advice is ~3:00 PM.
- The Yahoo calendar scrape has no failure guard.

## Schwab API rules

- The scanner may only call Schwab MARKET DATA endpoints (quotes, option chains,
  price history). Never write or call any order placement, order preview, account,
  or transaction code, even though the API product includes them.
- App key, app secret, and token files must live in a config file or environment
  variables, never in source code.
- Never print, log, email, or save credentials or tokens in output, markdown files,
  or error messages.
- When the Schwab login or token has expired, print a clear message:
  "SCHWAB LOGIN EXPIRED -- re-authenticate" and exit. Never silently return zero trades.
- Distinguish in output between "no qualifying setups" and "data source failure".

## Change rules

- Never change signal thresholds in calculator.py.
- Never edit trades.csv directly; use trade_log.py.
- Never change the CSV schema.
- Run `python daily_brief.py --mock` after any change.
- Never run live scans repeatedly (Yahoo rate-limits; Finviz and Schwab have limits too).
