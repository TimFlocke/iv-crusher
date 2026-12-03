# MIGRATION_PLAN: yfinance -> Schwab Trader API (market data only)

Status: PLANNING ONLY. No code has been changed. Nothing here has been verified against Schwab.
Every statement about Schwab below is **UNVERIFIED -- confirm with test call** unless it says otherwise.

Source files read: calculator.py, daily_brief.py, batch_scanner.py, earnings_calendar.py
(plus grep of test_stage*.py, trade_log.py, requirements.txt).

---

## 1. Inventory of every yfinance (and other Yahoo) use

`batch_scanner.py` and `trade_log.py` make no data calls. `earnings_calendar.py` makes no yfinance
calls but does scrape Yahoo's HTML and Finviz (see section 1.3).

### 1.1 calculator.py -- `analyze_ticker()` (called once per candidate by batch_scanner)

| # | Line | Call | Data fetched | Schwab replacement | Provided? |
|---|------|------|--------------|--------------------|-----------|
| C1 | 143, 147 | `yf.Ticker`, `stock.options` | List of listed expiry dates | Option chain response (expiration map keys) or an expiration-chain endpoint | Likely yes. UNVERIFIED -- confirm with test call |
| C2 | 172 | `history(period="1d")` | Underlying last price | Quotes endpoint (last / close price) | Likely yes. UNVERIFIED -- confirm which field to use pre-market vs intraday |
| C3 | 190 | `option_chain(exp)` in a loop, one call per expiry | Per-expiry calls/puts: strike, impliedVolatility, bid, ask | One option-chain call for a date range returns all expiries | Chain likely yes. **Per-contract IV field and its unit are UNVERIFIED -- confirm with test call** |
| C4 | 240 | `history(period="3mo")` | Daily Open/High/Low/Close/Volume for Yang-Zhang RV30 and 30-day avg volume | Price-history endpoint, daily candles, ~3 months | Likely yes. UNVERIFIED -- confirm field names, timestamp format, and whether today's partial candle is included |

Signals built from these: `ts_slope_0_45` (C1+C3), `iv30_rv30` (C3+C4), `avg_volume` (C4),
`expected_move` (front-expiry ATM straddle mid, C3).

### 1.2 daily_brief.py -- `_fetch_extra()` (called once per RECOMMENDED/CONSIDER candidate) and `_yf_retry()`

| # | Line | Call | Data fetched | Schwab replacement | Provided? |
|---|------|------|--------------|--------------------|-----------|
| D1 | 169-176 | `_yf_retry` | Retry/backoff on `YFRateLimitError` | Replaced by the shared rate limiter and retry logic in data_source.py | n/a (our code) |
| D2 | 211-213 | `stock.info` | `beta`, `sector` (fallback `industryDisp`) | Instruments endpoint with a fundamental projection, if it carries these | **LIKELY GAP. UNVERIFIED -- confirm with test call.** Beta may not be returned; sector very likely not. See section 3 for alternatives |
| D3 | 219 | `history(period="2y")` | 2 years of daily OHLC, used to measure past earnings-day gaps | Price-history endpoint, 2 years daily | Likely yes. UNVERIFIED -- confirm max lookback for daily candles |
| D4 | 220 | `get_earnings_dates(limit=20)` | Past earnings dates and Reported EPS (Yahoo data via yfinance) | None known. Schwab market data is not expected to include an earnings calendar | **LIKELY GAP. UNVERIFIED -- confirm with test call.** Needs a different source. See section 3 |
| D5 | 246-257 | `options`, `option_chain`, `history(1d)` | Front-month ATM call IV used as the IV input to the "expected daily move" in the accuracy calc | Reuse the chain and quote already cached for C1-C3 | Same caveats as C2/C3 (IV unit) |
| D6 | 307-311 | `options`, `history(1d)` | All expiries plus underlying price, to pick front/back expiry | Cached chain and quote | Same as C1/C2 |
| D7 | 344-354 | `option_chain(front)`, `option_chain(back)` | ATM strike, front call bid, back call ask -> `debit_per_share`, `debit_per_contract` | Cached chain (bid/ask per strike) | Likely yes. UNVERIFIED -- confirm bid/ask populated for the back-month strike |

Outputs of `_fetch_extra()` that downstream code consumes: `beta`, `sector`, `hist_accuracy`,
`hist_accuracy_pct`, `hist_avg_move`, `hist_more_less`, `atm_strike`, `front_expiry`, `back_expiry`,
`debit_per_share`, `debit_per_contract`, `errors`. These keys must not change.

### 1.3 Other non-Schwab data sources already in the system (not yfinance, but Schwab will not replace them)

| # | File / function | Source | Data | Schwab replacement | Provided? |
|---|-----------------|--------|------|--------------------|-----------|
| E1 | earnings_calendar.py `_scrape_day` | Yahoo Finance calendar HTML | Upcoming earnings tickers, dates, before/after-market timing | None known. Schwab market data is not expected to have an earnings calendar | **GAP. UNVERIFIED -- confirm with test call.** Stays Yahoo, or needs a new source. Still a Yahoo dependency after migration |
| E2 | earnings_calendar.py `_fetch_finviz_volumes` | Finviz screener HTML | 3-month avg volume for pre-filter (>= 1.5M) | Could use quotes or fundamentals, but that costs one Schwab call per ticker versus one Finviz call for all | Not required to migrate. Recommend leaving as is |

So after migration the system still depends on Yahoo (E1) and Finviz (E2) unless replaced. That should be a conscious decision.

---

## 2. Findings from the read that affect the migration

1. **Failure is indistinguishable from "no trades".** `analyze_ticker` converts every error into
   `rating="AVOID"` with an `error` string. `daily_brief.main()` then filters to
   `RECOMMENDED/CONSIDER and not error`, so a total data outage prints "NO TRADES TODAY".
   That is what the saved 5/6 and 5/18 outputs show: every ticker was rate-limited and the brief
   still reported a normal empty day. This is the exact case CLAUDE.md now forbids. data_source.py
   must raise a typed error and the scan layer must count failures (see section 4.6).
2. **IV unit risk.** yfinance returns IV as a decimal (0.30). If Schwab returns it as a percent (30.0),
   `iv30_rv30 = IV / rv30` and `ts_slope` (threshold -0.00406) would be off by 100x and thresholds
   would silently misfire. UNVERIFIED -- confirm with test call. data_source.py must normalise to
   decimal and assert a sane range (for example 0.05-5.0).
3. **Missing or placeholder IV.** Illiquid or after-hours contracts may return zero, negative, or
   sentinel IV. yfinance can return near-zero IV for stale contracts too. UNVERIFIED -- confirm with
   test call. Treat as missing, not as a value.
4. **Debit formula (existing, not part of this migration).** `daily_brief.py` L356-357 computes
   `(back_call_ask + front_call_bid) / 2`. A calendar's debit is `back_ask - front_bid`; dividing the
   sum by 2 is neither that nor a mid-price. This likely understates the debit and therefore
   overstates contracts. Flagged only; do not change during migration (it would alter behaviour
   independently of the data source). Decide separately. Worth checking against the MSFT trade in
   trades.csv (logged debit 348.00).
5. **Earnings timing in the accuracy calc (existing).** `_fetch_extra` always measures
   close(earnings day) -> open(next day), which is correct for after-hours reporters only. For
   pre-market reporters the move is measured one session late. Flagged only. The timing
   is available from E1, so this can be fixed later.
6. **mock bypasses the data layer.** `_mock_main()` injects synthetic results at the
   `run_batch_scan()` / `_fetch_extra()` output level. It never exercises the data-access code, so
   a migration can break the live path with mock still green.
7. **Concurrency.** batch_scanner uses 5 workers and daily_brief uses 4 workers. Both will fan out
   into Schwab. Rate limiting has to be global, not per caller.
8. **Wasted calls today.** For each ticker the current code fetches `options`, `history(1d)`, every
   expiry chain, and `history(3mo)` in `analyze_ticker`, then repeats `options`, `history(1d)`,
   and two to three chains in `_fetch_extra`, plus `history(2y)`. Nothing is shared between the two stages.

---

## 3. Likely gaps and candidate fillers (all UNVERIFIED)

| Need | Schwab status | Candidate fallback |
|------|---------------|--------------------|
| beta | UNVERIFIED -- confirm with test call (fundamental data may or may not include it) | Finviz screener (beta and sector are screener columns; Finviz is already a dependency), or a local cached CSV refreshed weekly |
| sector | UNVERIFIED -- confirm with test call; likely absent | Same as above. `_kelly_tier` only needs substrings: biotech, healthcare, energy, semiconductor. Finviz "Industry" is needed for "semiconductor", since its "Sector" is just "Technology" |
| past earnings dates | UNVERIFIED -- confirm with test call; likely absent | SEC EDGAR 8-K Item 2.02 filing dates (official, free, no look-ahead; consistent with the SPAC project's sec_client approach), or persist our own history from the Yahoo calendar each day (builds slowly). Either way, cache to disk and refresh quarterly |
| earnings timing (BMO/AMC) per past event | Not from Schwab | EDGAR acceptance time, or the Yahoo calendar for future events |
| per-expiry IV | UNVERIFIED -- confirm per-expiration IV is returned per contract, and whether a chain-level "volatility" is a different, smoothed number | If missing: back out IV from mid price with Black-Scholes (adds code and an assumption on rate and dividends). Last resort |
| IV30 / term-structure inputs | Depends on the row above. We interpolate ATM IV across expiries ourselves (`_build_term_structure`), so Schwab only needs to supply per-contract IV and DTE | n/a |
| upcoming earnings calendar | UNVERIFIED -- confirm with test call; likely absent | Keep Yahoo scrape (E1) |

---

## 4. Proposed design

### 4.1 Single module: `data_source.py`

No other file imports `yfinance` or any Schwab client. calculator.py, daily_brief.py, batch_scanner.py
and earnings_calendar.py import only from `data_source`. (The Yahoo and Finviz scrapers in
earnings_calendar.py may move behind it later; not required for step 1.)

Public functions, shaped to what the current code already consumes:

```python
get_expiries(ticker) -> list[str]                    # "YYYY-MM-DD", sorted (replaces C1 / D6)
get_underlying_price(ticker) -> float                # replaces C2 / D5 / D6
get_option_chain(ticker, expiry) -> OptionChain      # .calls / .puts DataFrames (replaces C3 / D7)
get_price_history(ticker, period) -> DataFrame       # period in {"1d","3mo","2y"} (replaces C4 / D3)
get_beta_sector(ticker) -> dict                      # {"beta": float|None, "sector": str|None}  (D2)
get_earnings_dates(ticker, limit) -> DataFrame|None  # same shape _fetch_extra expects (D4)
```

Return shapes stay identical to yfinance so signal code is untouched:
- `get_price_history`: DataFrame indexed by date, capitalised columns `Open, High, Low, Close, Volume`
  (what `_yang_zhang` and the `.rolling(30)` code index).
- `get_option_chain`: object with `.calls` and `.puts` DataFrames containing at least
  `strike, bid, ask, impliedVolatility` (`impliedVolatility` as a decimal).
- `get_expiries`: list of `"YYYY-MM-DD"` strings.

The Schwab-to-yfinance field mapping and the percent-to-decimal conversion live only here.
calculator.py `_filter_dates`, `_yang_zhang`, `_build_term_structure`, `_rating`, and every threshold
(-0.00406, 1.25, 1,500,000), plus `_kelly_tier` and `_position_size`, stay unchanged. The edit to
calculator.py is limited to replacing the `yf.Ticker(...)` calls with `data_source` calls and
the exception type.

### 4.2 Backends and `--mock`

`data_source` selects a backend: `schwab` (default live) or `mock`.
- The mock backend returns deterministic synthetic expiries, chains, and history with no network
  and no credentials, so the real calculator code runs on fake data. This replaces the current
  top-level `_mock_main()` injection with a lower-level one (fixes finding 6). `--mock` keeps
  working the same way from the command line.
- `_mock_main()` can stay as is during migration and be retired once the mock backend covers it.
- A mock backend can also simulate failures (expired login, rate limit, empty chain) so the
  failure paths can be tested offline.

### 4.3 Credentials and auth (per CLAUDE.md Schwab rules)

- App key and secret are read from `schwab_config.json` or environment variables; token file path from the
  same place. All are git-ignored.
- Market-data scope only. data_source.py contains no order, account, or transaction code and no
  client method that could reach those endpoints.
- No credential or token value ever appears in logs, exceptions, or markdown output; errors name the
  setting that is missing, not its value.
- Token expiry: UNVERIFIED -- confirm with test call (Schwab refresh tokens are commonly reported to
  expire about 7 days after login, which would mean a weekly manual re-login and would affect the
  Task Scheduler 9:00 AM job). On expiry or an auth error, data_source raises `SchwabAuthExpired`
  and the entry points print `SCHWAB LOGIN EXPIRED -- re-authenticate` and exit non-zero.

### 4.4 Rate limiting

- One process-wide limiter (token bucket) shared by all threads. Starting limit set conservatively
  (Schwab's documented market-data limit is UNVERIFIED -- confirm; commonly cited as ~120 requests/minute).
- HTTP 429 and 5xx: bounded exponential backoff with jitter, honour `Retry-After` if present, then raise
  `DataSourceError` (never return empty data on failure).
- Worker pools in batch_scanner (5) and daily_brief (4) stay as they are; the limiter, not the worker count, is the throttle.

### 4.5 Caching and call budget

- **Per-run in-memory cache** keyed by (ticker, endpoint, params). `analyze_ticker` and
  `_fetch_extra` then share one chain, one quote, and one history per ticker.
- **One option-chain call per ticker** covering all needed expiries (about 45+ days out) instead of one
  call per expiry. Restrict strikes near the money to keep the payload small. UNVERIFIED -- confirm
  parameters with test call.
- **On-disk cache** (git-ignored, e.g. `cache/`) for slow-changing data: 2-year and 3-month daily history
  (refresh once per day, after the close), beta/sector (weekly), earnings dates (quarterly). Chains and
  quotes are never served from disk across runs, since stale prices would be wrong.
- Rough call budget per ticker today: ~10-15 yfinance requests in `analyze_ticker` plus ~6-8 in `_fetch_extra`.
  Target with the above: 3 Schwab calls per scanned ticker (quote, chain, 3mo history) and +1 (2y history)
  for candidates only, with beta/sector/earnings dates from cache.
- Pre-filter stays as is (Finviz volume gate, next-trading-day earnings only) so the scan fans out to
  ~10-25 tickers, not hundreds.

### 4.6 Failure vs "no qualifying setups"

- data_source raises typed errors: `SchwabAuthExpired`, `RateLimited`, `DataSourceError`, `NoDataForTicker`
  (legitimately no options). The last is a per-ticker result, the first three are failures.
- `analyze_ticker` keeps its "never raises" contract and returns `error` as today, but adds an
  `error_kind` key (`"auth"`, `"rate_limit"`, `"source"`, `"no_data"`). Existing keys are unchanged.
- `run_batch_scan` / `main()` count errors by kind. If auth fails, stop immediately with the login-expired
  message. If more than a set fraction of tickers fail (suggest 50%), print
  `DATA SOURCE FAILURE -- N of M tickers failed (reasons)` instead of "NO TRADES TODAY", and exit non-zero so
  Task Scheduler shows failure. "NO TRADES TODAY" is printed only when the scan was healthy and nothing qualified.
- The email path uses the same distinction in its subject line.

### 4.7 What does not change

Signal thresholds, rating logic, Kelly tiers, position sizing, trade card layout, `trades.csv` schema and
`trade_log.py`. The risk to guard against is a silent unit or shape change, so the verification step
compares computed signals for a few tickers on the old and new path before cut-over (while yfinance is still
installed, with a one-off comparison, not network calls made by this planning task).

---

## 5. Numbered build plan

Each step is small and ends with something checkable. No step starts until the previous one is confirmed.

1. **Standalone probe script** `probe_schwab_chain.py` (separate from the scanner; not imported by it).
   Authenticates with market-data scope only, pulls the **GILD** option chain, one quote, and a 3-month
   daily history, and prints **field names, types, and one sample value for each**, plus: how expirations are keyed,
   whether per-contract IV is present and in what unit, whether bid/ask are populated, whether `daysToExpiration`
   is present, candle timestamp format. It saves the raw JSON to a git-ignored folder with credentials and tokens
   stripped, and never prints the tokens. Output goes to a short `SCHWAB_FIELDS.md`.
2. **Decide the gaps** using step 1 results: confirm or reject each UNVERIFIED row in sections 1 and 3;
   choose sources for beta, sector, past earnings dates and the earnings calendar.
3. **Probe the gap sources**: one-off script(s) to pull beta/sector and past earnings dates from the
   chosen fallback for GILD and 4 other tickers, and compare with what yfinance returned in the past.
4. **Write `data_source.py` skeleton** with the function signatures in 4.1, the typed errors, the mock
   backend, and the rate limiter and cache, with no Schwab calls yet. Add offline unit tests (field mapping,
   percent-to-decimal, error mapping, cache hits).
5. **Implement the Schwab backend** behind that interface, using the field map from step 1.
6. **Parity check**: for ~5 tickers, run old (yfinance) and new paths side by side and compare
   `ts_slope_0_45`, `iv30_rv30`, `avg_volume`, `expected_move`, ATM strike, expiries. Differences beyond
   a stated tolerance block the cut-over.
7. **Switch calculator.py** to `data_source` (imports and exception handling only; thresholds untouched).
   Run `test_stage1/2/3`.
8. **Switch daily_brief.py `_fetch_extra`** to `data_source` and remove `_yf_retry`. Keep output keys identical.
   Run `test_stage4b` and `--mock`.
9. **Add failure reporting** (4.6): `error_kind`, failure-rate check, login-expired exit, distinct subject lines.
   Add offline tests that simulate expired auth, 100% failures, and a healthy empty scan.
10. **Live dry run** outside market hours, then during the entry window, with no trades logged; compare to expectations.
11. **Update docs and tooling**: SYSTEM_DOCS.md (sections 11, 14, 15 and the file list), requirements.txt
    (drop yfinance, add the Schwab client library chosen in step 1), Task Scheduler notes about re-authentication.
12. **Separately decide** the flagged existing issues (debit formula, pre-market earnings timing) before
    trusting trade-card sizing, regardless of data source.

Explicitly out of scope for this plan: anything that places, previews, or reads orders, accounts, or transactions.
