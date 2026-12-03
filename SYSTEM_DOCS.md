# IV Crusher — Earnings Volatility Trading System

> **Complete system reference.** Hand this file to a new session and the entire system can be understood, operated, and extended without any prior context.
>
> Last verified against the code on **2026-12-03**. New here? Start with **Section 17 (Setup from Scratch)**, then **Section 6 (Daily Routine)**. Read **Section 18 (Known Issues and Lessons)** before trusting any output.

---

## Table of Contents

1. [Strategy Overview](#1-strategy-overview)
2. [Account Setup](#2-account-setup)
3. [Kelly Tier System](#3-kelly-tier-system)
4. [Signal Thresholds](#4-signal-thresholds)
5. [File Structure](#5-file-structure)
6. [Daily Routine](#6-daily-routine)
7. [Trade Execution Guide](#7-trade-execution-guide)
8. [Position Sizing Reference](#8-position-sizing-reference)
9. [Risk Management Rules](#9-risk-management-rules)
10. [Performance Benchmarks](#10-performance-benchmarks)
11. [Known Limitations](#11-known-limitations)
12. [Email Setup Guide](#12-email-setup-guide)
13. [Windows Task Scheduler Setup](#13-windows-task-scheduler-setup)
14. [Future Enhancements](#14-future-enhancements)
15. [Troubleshooting](#15-troubleshooting)
16. [Quick Reference Card](#16-quick-reference-card)
17. [Setup from Scratch](#17-setup-from-scratch)
18. [Known Issues and Lessons](#18-known-issues-and-lessons)

---

## 1. Strategy Overview

### What the Strategy Is

IV Crusher sells implied volatility around earnings announcements using **calendar spreads** on large-cap stocks. The core bet: options market participants systematically overprice the expected move into earnings. When the stock moves less than what options implied, the seller keeps the premium. When IV collapses after the announcement (regardless of direction), the calendar spread profits from the differential crush between the front and back month.

A calendar spread on calls means:
- **Buy** the back-month call (30+ days to expiration)
- **Sell** the front-month call (expiring within a week of earnings)

You pay a net **debit** to enter. After earnings, IV in the short front-month crushes faster than the back month. If the spread widens, you close for more than you paid — profit. If the stock moves violently in either direction (past the expected move), the short front call can become dangerous even though you own the back. That is the primary risk.

### Why the Edge Exists

Three structural forces keep earnings IV consistently elevated above realized volatility:

1. **Hedger demand.** Institutions hold positions going into earnings and buy options to hedge gap risk. This demand bids up IV above fair value.
2. **Speculator demand.** Retail traders buy calls and puts hoping to catch the earnings move, further inflating premiums.
3. **Information asymmetry decay.** The earnings event is binary and time-boxed. Once announced, the uncertainty collapses instantly — IV "crushes" even when the stock moves exactly as expected.

The edge is structural and persistent, not dependent on predicting direction. The system does not forecast where the stock goes; it forecasts that the market is paying *too much* for the uncertainty.

### The Three Signals and Why Each Matters

**1. Term Structure Slope (TS Slope)**
Measures the shape of the implied volatility curve across expiries. A **negative slope** (backwardation) means near-term IV is elevated relative to longer-dated IV — the signature of earnings fear premium. If the curve is flat or in contango, IV is not specially elevated for the event, and the calendar spread has no edge.

**2. IV30/RV30 Ratio**
Compares 30-day implied volatility to 30-day realized volatility (Yang-Zhang estimator). A ratio above 1.25 means the market is pricing implied moves 25%+ above what the stock actually does. This is the core overpricing signal. A ratio below 1.0 means IV is cheap — do not sell it.

**3. Average 30-Day Volume**
A liquidity gate, not a signal. Options on thinly traded stocks have wide bid-ask spreads that eat the entire edge before you can even collect it. The 1.5M share/day threshold ensures the options market is tight enough to enter and exit at or near mid-price.

### Why Calendar Spread, Not Short Straddle

A **short straddle** has theoretically unlimited loss if the stock gaps violently. It requires significant margin and is a Reg-T/Level 3 strategy at most brokers.

A **calendar spread** is a defined-risk, defined-cost trade. Maximum loss is the debit paid — you cannot lose more than you put in. It is a Level 2 options strategy available at Charles Schwab. The trade still captures IV crush because you are short the near-term high-IV front month while being long the more stable back month as a hedge.

### Entry and Exit Timing

- **Entry: 3:45 PM EST the day before earnings** — placing the spread 15 minutes before the close captures the highest possible IV in the short leg. Earnings are announced after that close (for after-hours reporters) or before the next open (for pre-market reporters). Entering at exactly market open exposes you to slippage on the first print.
- **Exit: 9:45 AM EST on earnings morning** — 15 minutes after open, the gap has already been absorbed and IV has already crushed. Waiting longer invites post-earnings drift (the stock continues moving after the announcement) which works against the spread.

### Expected Performance

- **Win rate:** ~66% across all tiers; ~72–75% on Tier 1 setups
- **Average return per winning trade:** 20–40% of debit deployed
- **Average loss per losing trade:** 40–60% of debit (losses are larger than wins individually)
- **Profitability driver:** frequency × compounding. The edge is modest per trade; the system wins by trading every qualifying event across earnings season and compounding the account quarter over quarter.

---

## 2. Account Setup

| Item | Detail |
|------|--------|
| Broker | Charles Schwab |
| Options approval required | **Level 2** (spreads, including calendar spreads) |
| Starting capital | **$20,000** |
| Account type | Individual brokerage (taxable) or IRA |
| Commissions | **$0.65 per contract per leg** (Schwab standard) |

### Commission Impact

A 2-contract calendar spread has 4 legs (2 buys + 2 sells) at $0.65 each = **$2.60 round-trip**. On a $350 debit trade this is under 1%. Commissions are not modeled in the current sizing logic — they are small enough to ignore at this account size but should be tracked manually in the trade log.

### Kelly Sizing Framework

Position sizes are determined by a four-tier Kelly system based on **beta** (directional risk) and **historical move accuracy** (how often this specific stock stays within the implied move at earnings). Higher confidence = larger allocation.

---

## 3. Kelly Tier System

### Tier 1 — 8% Kelly ($1,600 max deployed at $20,000)

**Criteria (either condition qualifies):**
- Beta < 0.8 AND historical accuracy ≥ 65%
- Historical accuracy ≥ 75% (regardless of beta)

**Target stocks:** Low-beta mega-caps with consistent IV crush history — MSFT, JNJ, PG, KO. These stocks move less than the market and have well-behaved earnings reactions. The combination of low beta and high historical accuracy produces the system's highest-confidence setups.

**Expected win rate:** 72–75%

---

### Tier 2 — 6% Kelly ($1,200 max deployed at $20,000)

**Criteria:** Does not qualify for Tier 1, and does not trigger Tier 3 or Tier 4 conditions. This is the **default tier** for moderately-behaved large-caps.

**Typical profile:** Beta 0.8–1.3, accuracy 50–74%, established non-semiconductor sector.

**Expected win rate:** 65–68%

---

### Tier 3 — 4% Kelly ($800 max deployed at $20,000)

**Criteria (any one triggers Tier 3):**
- Sector is **Semiconductors** (always Tier 3 regardless of other factors — semiconductor stocks react violently to guidance)
- Beta between 1.3 and 2.0
- Historical accuracy between 30% and 49%

**Target stocks:** NVDA, AMD, QCOM, INTC, MU. These are tradeable but require smaller allocation due to elevated gap risk.

**Expected win rate:** 55–62%

---

### Tier 4 — 2% Kelly ($400 max deployed at $20,000)

**Criteria (tradeable but minimal size):**
- Beta between 2.0 and 2.5
- Historical accuracy below 30%

**Expected win rate:** Below 55%. These setups often should not be taken at all — the 2% allocation is a floor, not a recommendation.

---

### Auto-Exclude Rules (Tier 4 with `auto_avoid = True`)

The following conditions **automatically exclude** a ticker from the trade card output entirely. The system flags them in the auto-excluded section of the header but generates no trade card:

| Condition | Threshold | Reason |
|-----------|-----------|--------|
| Biotech or Healthcare sector | Beta > 1.5 | Binary FDA/trial risk — expected move can be 20%+, rendering the calendar irrelevant |
| Energy sector | Any beta | Commodity-driven, macro-driven gaps overwhelm the IV crush signal |
| Any sector | Beta > 2.5 | Extreme directional risk — max loss scenario is too likely |
| Any sector | Historical accuracy < 25% | This stock consistently blows through the expected move; the edge is negative |

---

## 4. Signal Thresholds

All thresholds are enforced in `calculator.py` inside `analyze_ticker()`.

### Signal 1: Term Structure Slope

| Parameter | Value |
|-----------|-------|
| Field name | `ts_slope_0_45` |
| Threshold | **≤ −0.00406** |
| Pass field | `ts_slope_pass` |

**What it measures:** The change in ATM implied volatility per calendar day, measured from the nearest expiry to the 45-day point, using linear interpolation of the actual options chain. A slope of −0.004 means IV drops 0.4 percentage points per day as you move further from the event.

**Why it works:** Negative slope = IV backwardation = the market is pricing in an event-specific fear premium in the front month. Flat or positive slope means the term structure is normal — no unusual event premium to sell.

**Calculation:**
```
ts_slope = (IV_at_45dte − IV_at_front_dte) / (45 − front_dte)
```

---

### Signal 2: IV30/RV30 Ratio

| Parameter | Value |
|-----------|-------|
| Field name | `iv30_rv30` |
| Threshold | **≥ 1.25** |
| Pass field | `iv30_rv30_pass` |

**What it measures:** Implied volatility at 30 DTE (from the term structure spline) divided by the Yang-Zhang realized volatility estimator computed from 30 days of daily OHLC price history.

**Why it works:** When this ratio is 1.25, the market is paying 25% more for future uncertainty than the stock has historically delivered. This overpricing is the premium you are selling. Ratios below 1.0 mean IV is cheap — you would be buying volatility, which is the wrong side of this trade.

**Yang-Zhang estimator** is used instead of simple close-to-close volatility because it accounts for overnight gaps and intraday ranges — a more complete picture of how much the stock actually moves.

---

### Signal 3: Average Daily Volume

| Parameter | Value |
|-----------|-------|
| Field name | `avg_volume` |
| Threshold | **≥ 1,500,000 shares/day** |
| Pass field | `avg_volume_pass` |

**What it measures:** 30-day rolling average of daily share volume from the past 3 months of price history.

**Why it works:** Options bid-ask spreads on thinly traded stocks are wide enough to eat the entire IV crush premium. The 1.5M threshold ensures you can enter and exit at or near mid-price. It is not a quality signal — a high-volume stock can still have a bad setup.

---

### Rating Logic

```
RECOMMENDED : ts_slope_pass AND iv30_rv30_pass AND avg_volume_pass
CONSIDER    : ts_slope_pass AND exactly one of (iv30_rv30_pass OR avg_volume_pass)
AVOID       : all other combinations (including ts_slope failing)
```

**The slope is the gate.** A stock without term structure backwardation has no earnings fear premium to sell, regardless of its IV/RV ratio or volume. CONSIDER setups can be taken at Tier 3 or 4 sizes to test the edge, but the core book should be RECOMMENDED names only.

---

## 5. File Structure

```
IV_Crusher/
├── calculator.py            — core signal engine (yfinance)
├── earnings_calendar.py     — Yahoo earnings calendar + Finviz volume filter
├── batch_scanner.py         — batch signal scanner + sanity filter
├── daily_brief.py           — daily brief, trade cards, --mock/--save/--email
├── trade_log.py             — trade logger (log / close / view / stats)
├── preview_5day.py          — one-off 5-day earnings preview table
├── trades.csv               — trade history, 39-column schema (git-ignored)
├── trades_stage4_backup.csv — old 17-column Stage 4 test data; ignored by the tool
├── trades_YYYY-MM-DD.md     — output of `daily_brief.py --save` (one per day)
├── preview_YYYY-MM-DD.md    — output of preview_5day.py
├── email_config.json        — email credentials (create manually; git-ignored; never commit)
├── requirements.txt         — Python dependencies (see Section 17 for gaps)
├── tests/                   — test_stage1.py, test_stage2.py, test_stage3.py, test_stage4b.py
├── CLAUDE.md                — rules for Claude Code sessions (Schwab rules, change rules)
├── MIGRATION_PLAN.md        — plan for moving data access from Yahoo to the Schwab API
├── SYSTEM_DOCS.md           — this file
└── .gitignore               — excludes credentials, tokens, trades.csv, *.env
```

Everything the tool imports lives in the project root: `calculator`, `earnings_calendar`,
`batch_scanner`, `daily_brief`, `trade_log`. Do not move them. `tests/test_stage1-3.py` insert the
project root on `sys.path` themselves; `test_stage4b.py` expects to be run from the project root.
**Stages 1, 2 and 3 call live services (Yahoo / Finviz); do not run them casually.**

---

### `calculator.py` — Core Signal Engine

**Purpose:** Analyse a single ticker and return all three signal values plus a RECOMMENDED / CONSIDER / AVOID rating.

**Public API:**
```python
analyze_ticker(ticker: str) -> dict
```

**Returns on success:**
```python
{
    "ticker":           str,    # normalised symbol
    "rating":           str,    # "RECOMMENDED" | "CONSIDER" | "AVOID"
    "error":            None,
    "ts_slope_0_45":    float,  # raw slope value
    "iv30_rv30":        float,  # raw IV/RV ratio
    "avg_volume":       float,  # 30-day avg daily volume (from 3 months of yfinance history)
    "ts_slope_pass":    bool,
    "iv30_rv30_pass":   bool,
    "avg_volume_pass":  bool,
    "expected_move":    str,    # e.g. "4.32%" — front-expiry ATM straddle mid / price (or None)
    # extra keys, informational only; read by the sanity filter in batch_scanner.py:
    "underlying_price": float,  # last close from yfinance history
    "atm_call_bid":     float | None,   # nearest-expiry ATM call
    "atm_call_ask":     float | None,
    "atm_put_bid":      float | None,   # nearest-expiry ATM put
    "atm_put_ask":      float | None,
}
```
The four ATM quote fields are `None` when yfinance returns a missing/NaN quote.

**Returns on error:**
```python
{"ticker": ..., "rating": "AVOID", "error": "<message>"}
```

**Never raises.** All exceptions are caught and returned as the `error` field so the batch scanner can always process results. Rate-limit errors come back as `"Rate limited by Yahoo Finance — retry later."`.

**Signal thresholds are unchanged** (Section 4): slope <= -0.00406, IV30/RV30 >= 1.25, volume >= 1,500,000. Do not change them (see CLAUDE.md).

**Key internal helpers:**
- `_filter_dates()` — filters expiry dates to the window ending at the first expiry ≥ 45 DTE
- `_yang_zhang()` — Yang-Zhang volatility estimator on 30 days of OHLC
- `_build_term_structure()` — linear interpolation spline across expiry IVs
- `_rating()` — derives tier from three boolean pass/fail flags
- `_num_or_none()` — float, or None for missing/NaN (used for the ATM quote fields)

**Data source:** `yfinance` — `stock.options`, `stock.history()`, `stock.option_chain()`

---

### `earnings_calendar.py` — Earnings Calendar + Volume Filter

**Purpose:** Find companies reporting earnings in the next few trading days and keep only those with enough volume. **Makes no yfinance calls.**

**Public API:**
```python
get_upcoming_earnings(days_ahead: int = 1) -> list[dict]
```

**Returns:**
```python
[{
    "ticker":     str,   # e.g. "MSFT"
    "company":    str,
    "date":       date,  # earnings date
    "timing":     str,   # "after-hours" | "pre-market"
    "days_until": int,   # calendar days from today
    "avg_volume": int,   # 3-month avg daily volume from Finviz (already >= 1,500,000)
}]
```

**How it works:**
1. **Yahoo calendar scrape.** For today plus the next 5 weekdays (`TRADING_WINDOW = 6`; weekends skipped, NYSE holidays are not), fetches `https://finance.yahoo.com/calendar/earnings?day=YYYY-MM-DD`, parses the HTML table, skips rows where EPS is already reported, rejects malformed symbols, and assigns each ticker to its **first** date seen. Timing comes from the `startdatetimetype` cell (unknown defaults to after-hours).
2. **Window.** Only the `days_ahead` weekdays after today are volume-filtered: `days_ahead=1` is the next weekday only (today is never included); `days_ahead=5` is the five weekdays after today.
3. **Finviz volume filter.** Screener URL `https://finviz.com/screener/stocks` with `v=152`, `c=1,63` (Ticker, Avg Volume), `t=<tickers>`, `r=<start row>`. Finviz returns **20 rows per page**, so 91 tickers = 5 requests, paged by `r`, with a **random 1–2 second delay between pages**. It stops on a short page. The page is parsed as Finviz's **div grid** (`div.fv-table_row`, cells with `data-column-id="ticker"` / `"averageVolume"`), not an HTML `<table>`. Values like `43.87M` / `520.00K` / `1.67B` are converted to numbers. Tickers Finviz doesn't list are dropped.
4. **Filter.** Keep tickers with 3-month avg volume >= `MIN_VOLUME = 1,500,000`.

**Failure guard:** if Finviz returns zero parsed rows, or fewer than half of the requested tickers have a volume value, the script prints `VOLUME LOOKUP FAILED -- not a no-trade day` and exits with code 1. A failed Finviz request prints its error first. This guard exists because Finviz once changed its page and the filter silently returned 0 tickers (Section 18). **There is no equivalent guard for the Yahoo scrape** — if Yahoo returns nothing, it looks like a quiet day.

**Connects to:** `batch_scanner.py` (called by `run_batch_scan()`), and `daily_brief.py` (called directly with `days_ahead=5` for the "next entry window" line).

---

### `batch_scanner.py` — Batch Scanner + Sanity Filter

**Purpose:** Pull the earnings calendar, run `analyze_ticker()` on every candidate, apply the sanity filter, and return a ranked list.

**Public API:**
```python
run_batch_scan(days_ahead: int = 1) -> list[dict]
apply_sanity_filter(result: dict) -> dict
```

**`run_batch_scan` returns:** merged `{**calendar_entry, **analysis_result}` for every ticker, sorted by `(_RATING_RANK[rating], -iv30_rv30)`. Analysis fields win on collision. Errors are included, never silently dropped.

**Key constants:**
```python
MAX_WORKERS       = 5
_RATING_RANK      = {"RECOMMENDED": 0, "CONSIDER": 1, "AVOID": 2}
MIN_PRICE         = 5.0    # underlying price must be >= $5
MAX_EXPECTED_MOVE = 40.0   # expected move (%) must be <= 40
MAX_REL_SPREAD    = 0.75   # (ask - bid) / mid must be <= 75%
```

**Sanity filter.** A liquidity/data-quality screen applied right after `analyze_ticker()`. It only acts on results with no error and a rating of RECOMMENDED or CONSIDER. The result is downgraded to **AVOID** if any of these is true:
- underlying price < $5 (or unavailable)
- expected move > 40%
- the nearest-expiry ATM **call or put** has a bid or ask that is missing or zero
- the ATM quote is **crossed** (bid > ask)
- the ATM call or put spread, `(ask - bid) / mid`, is > 75%

All reasons that apply are joined in the `avoid_reason` string; the old rating is kept in `rating_before_sanity`. The progress line prints `[SANITY (was CONSIDER): reason]`, and `daily_brief.py` lists these tickers in the header. It does not touch signal thresholds. It checks only the **front-expiry** ATM quotes, not the back-month leg.

**Progress indicator:** Prints `"Analyzed  7/23: MSFT        -- RECOMMENDED"` as each ticker completes (thread-safe).

**Connects to:** `daily_brief.py`, `preview_5day.py`

---

### `daily_brief.py` — Daily Brief

**Purpose:** Run the scan, keep only setups whose earnings are on the **next trading day**, fetch supplemental data (beta, sector, historical earnings-move accuracy, strikes, expiries, debit), apply Kelly tier sizing, and print trade cards.

**Entry points:**
```bash
python daily_brief.py --mock    # synthetic data, no network, no API calls
python daily_brief.py           # live run, terminal output only
python daily_brief.py --save    # live run + write trades_YYYY-MM-DD.md in the project folder
python daily_brief.py --email   # live run + email the output (needs email_config.json)
```
`--save` and `--email` can be combined. `--save` overwrites the same day's file. `--mock` ignores the other flags and runs `_mock_main()`, which bypasses `run_batch_scan()` and `_fetch_extra()`, applies the sanity filter to its synthetic rows, and includes one deliberately failing ticker (PENY) to show the filter.

**Key functions:**
- `main()` — live pipeline: scan → filter → extras → Kelly → print
- `_mock_main()` — same formatting pipeline with synthetic data
- `_next_trading_day()` / `_prev_trading_day()` — NYSE-calendar aware (`pandas_market_calendars`)
- `_fetch_extra(ticker, earnings_date, iv30_rv30)` — beta, sector, historical accuracy, expiries, strike, debit
- `_calendar_debit(back_bid, back_ask, front_bid, front_ask)` — the debit formula below
- `_kelly_tier(beta, sector, accuracy_pct)` / `_position_size(tier, debit_per_contract, auto_avoid)`
- `_print_sanity_filtered()` — lists sanity-filtered tickers with reasons

**Calendar construction (`_fetch_extra`):**
- **Front expiry:** the first listed expiry strictly after the earnings date. **Back expiry:** the listed expiry closest to front + 30 days.
- **Single strike for both legs:** the strike is the call strike nearest to spot in the **front** chain; the back leg uses that **exact** strike. If the back chain has no call at that strike, the debit is "unavailable" and the error `debit: no back-month call at strike X` is recorded.
- **Debit formula (from mids):** `debit per share = (back_bid + back_ask)/2 - (front_bid + front_ask)/2`, rounded to cents; per contract = x 100. If any of the four quotes is missing, NaN, or <= 0, or the result is <= 0, the debit is `None`: the card shows "unavailable" and sizes **0 contracts**.
- Every card with a debit prints: **"Debit estimated from mids -- verify in thinkorswim before entering."** Yahoo bid/ask can be wide or stale; always check both legs' quotes in thinkorswim.
- `MAX_EXTRA_WORKERS = 4` is the thread count for this per-candidate extra-data fetch (not for volume filtering).

**Filter rule:** Only tickers where `earnings_date == next_trading_day(today)` appear in trade cards, and only if RECOMMENDED/CONSIDER with no error. Tickers 2+ days out are excluded. If nothing qualifies it prints `NO TRADES TODAY` plus a "next entry window" line (see Section 18 for its quirk).

**Output sections:**
1. Header — date, time, market status, today-only ticker counts, auto-excluded and sanity-filtered tickers with reasons
2. Trade cards — one per actionable ticker (RECOMMENDED then CONSIDER, sorted by tier then IV/RV)
3. Positions to close (see Section 18: currently non-functional with the 39-column `trades.csv`)
4. Reminders

**Key constants:**
```python
ACCOUNT_SIZE      = 20_000.0
KELLY_PCT         = {1: 0.08, 2: 0.06, 3: 0.04, 4: 0.02}
HIST_COUNT        = 8     # past earnings events for accuracy calculation
MAX_EXTRA_WORKERS = 4
W                 = 60    # divider width
LW                = 15    # label column width
```

---

### `preview_5day.py` — 5-Day Preview

**Purpose:** A one-off, read-only look at the coming week. Calls `get_upcoming_earnings(days_ahead=5)`, runs `analyze_ticker` + `apply_sanity_filter` on each ticker (`ThreadPoolExecutor`, 3 workers), prints a table sorted by earnings date then rating (ticker, date, timing, rating, ts_slope, iv30_rv30, avg_volume, expected_move, avoid_reason), and saves `preview_YYYY-MM-DD.md`. If more than half of the tickers return rate-limit errors it prints `DATA SOURCE FAILURE -- not a quiet week` and exits 1. Run it at most once per day.

---

### `trade_log.py` — Trade Logger

**Purpose:** Lightweight CSV trade logger with interactive prompts for entering, closing, viewing, and analysing trades.

**Commands:**
```bash
python trade_log.py log           # log a TRADE or SKIP
python trade_log.py close TICKER  # close an open position
python trade_log.py view          # formatted table of all entries
python trade_log.py stats         # performance statistics
```

**CSV path:** `trades.csv` in the same directory as `trade_log.py`.

**Column validation:** On every run, the script reads the CSV header and compares it to the expected 39-column schema. If there is a mismatch it refuses to write and prints an error. **Never edit `trades.csv` manually, and never change the schema.**

**39-column schema (exact order):**
```
row_id, entry_date, entry_time, ticker, company,
earnings_date, earnings_timing, signal_rating,
ts_slope, iv30_rv30, avg_volume_m, expected_move_pct,
beta, sector, move_accuracy_pct, kelly_tier,
structure, atm_strike, front_expiry, back_expiry,
debit_per_contract, contracts, total_deployed, max_loss,
exit_date, exit_time, actual_move_pct, move_result,
exit_debit_per_contract, total_exit_cost,
pnl_per_contract, total_pnl, return_pct, outcome,
exit_reason, notes, status, entry_type, skip_reason
```

**P&L formula:**
```
pnl_per_contract = exit_credit_received - entry_debit_paid
total_pnl        = pnl_per_contract x contracts
return_pct       = total_pnl / total_deployed x 100
outcome          = "WIN" if total_pnl > 0 else "LOSS"
move_result      = "WITHIN" if actual_move <= expected_move else "EXCEEDED"
```

**Stats thresholds:** Sub-breakdowns (by tier, rating, move result, max drawdown) require a minimum of **5 closed trades** (`MIN_STATS_TRADES`). With fewer it prints `"insufficient data (need 5, have N)"`.

There is no paper-trade flag: record paper trades as normal TRADE entries and write **"paper trade"** in the Notes prompt.

---

### `requirements.txt`

The file currently contains:
```
numpy==2.1
scipy==1.15.1
yfinance==0.2.54
requests>=2.31.0
beautifulsoup4>=4.12.0
```
It is out of date: see **Section 17** for the yfinance version and the missing packages.

---

## 6. Daily Routine

Run **once per trading day, around 3:00 PM EST** (not in the morning: pre-market option quotes are unreliable, and trade cards must be acted on before the 3:45 PM entry).

**Step 1: Run the brief once**
```bash
cd C:\Users\timot\IV_Crusher
python daily_brief.py --save
```
This runs the scan and writes `trades_YYYY-MM-DD.md`. Add `--email` to also email it. **Do not re-run it repeatedly**: Yahoo and Finviz rate-limit (and Schwab will too). If it prints `VOLUME LOOKUP FAILED` or `DATA SOURCE FAILURE`, that is a failure, not a quiet day (Section 18).

**Step 2: Check every card's legs in thinkorswim**
Each card is a calendar: BUY the back-month call and SELL the front-month call, **same strike**. The debit is estimated from Yahoo mids and may be wide or stale. Check both legs' bid/ask in thinkorswim and confirm the real net debit before entering. Re-check the contract count if the real debit differs from the card.

**Step 3: Paper trade**
```bash
python trade_log.py log
```
Select TRADE and enter the card's values; write **"paper trade"** in Notes. Enter by **3:45 PM EST**.

**Step 4: Close the next morning**
By **9:45 AM EST** on earnings morning, close the spread (buy back the front, sell the back), then:
```bash
python trade_log.py close TICKER
```
Enter the exit credit, actual move, and exit reason. P&L is computed automatically.

**Note:** the "POSITIONS TO CLOSE THIS MORNING" section of the brief currently does not list anything with the 39-column `trades.csv` (Section 18), so track open positions with `python trade_log.py view`.

---

### After Close (5 minutes)

- Confirm entries are logged correctly with `trade_log.py view`
- Note anything unusual about fills or slippage in the notes field
- If a fill was significantly worse than the card's debit, note it: persistent slippage means the Yahoo mid understates the real cost

---

## 7. Trade Execution Guide

### Placing a Calendar Spread in Charles Schwab

**Navigate to the options chain:**
1. Log into Schwab → search the ticker in the top bar
2. Click **Trade** → **Options** on the stock's quote page
3. Select **Spread** from the order type dropdown

**Set up the calendar spread:**
1. In the order ticket, select **Calendar** as the spread type
2. Set the **short leg** (sell): front-month expiry, ATM strike, Call
3. Set the **long leg** (buy): back-month expiry, same ATM strike, Call
4. Quantity: number of contracts shown on the trade card
5. Order type: **Limit** — never use market orders on spreads
6. Limit price: use the **debit shown on the trade card** as a starting point; adjust by $0.05 increments if not filling

**Before submitting, verify:**
- Short leg expiry is the **front** (expires within a week of earnings) ✓
- Long leg expiry is the **back** (30+ days after front) ✓
- Both legs use the **same strike** ✓
- Order type is **Buy to Open** for the spread (net debit) ✓
- Total debit shown matches the trade card estimate ±10% ✓ (the card debit is a Yahoo mid estimate: verify both legs' bid/ask in thinkorswim first)

**Reading the confirmation:**
- Schwab shows the net debit per share (multiply by 100 for per-contract cost)
- Confirm the fill price matches your limit or better
- Check that both legs show as open positions in the **Positions** tab after fill

**Closing the spread:**
1. Go to **Positions** tab → find the open calendar spread
2. Right-click → **Create Closing Order**
3. Schwab auto-populates both legs in reverse (buy front, sell back)
4. Set limit to the current mid-price of the spread
5. Submit and confirm both legs closed simultaneously

---

## 8. Position Sizing Reference

Account size: **$20,000**. Kelly allocations: Tier 1 = $1,600, Tier 2 = $1,200, Tier 3 = $800, Tier 4 = $400.

Contracts = `floor(Kelly allocation / debit per contract)`

| Debit per contract | Tier 1 (8%) | Tier 2 (6%) | Tier 3 (4%) | Tier 4 (2%) |
|-------------------|-------------|-------------|-------------|-------------|
| $150 | **10** | **8** | **5** | 2 |
| $200 | **8** | **6** | **4** | 2 |
| $300 | **5** | **4** | **2** | 1 |
| $400 | **4** | **3** | **2** | 1 |
| $500 | **3** | **2** | **1** | 0 ⚠️ |
| $600 | **2** | **2** | **1** | 0 ⚠️ |
| $800 | **2** | **1** | **1** | 0 ⚠️ |
| $1,000 | **1** | **1** | 0 ⚠️ | 0 ⚠️ |
| $1,200 | **1** | **1** | 0 ⚠️ | 0 ⚠️ |
| $1,600+ | 0 ⚠️ | 0 ⚠️ | 0 ⚠️ | 0 ⚠️ |

⚠️ = `DEBIT TOO HIGH FOR ACCOUNT SIZE` — skip or wait for lower IV environment.

> **Why the minimum account size matters:** At $20,000, Tier 3 setups with debits above $800 require more capital than the Kelly allocation allows. If you upgrade to $30,000, the thresholds shift proportionally — the `ACCOUNT_SIZE` constant in `daily_brief.py` controls all sizing automatically.

---

## 9. Risk Management Rules

### Position Limits

- **Never exceed the Kelly tier allocation per trade.** The Kelly criterion is a proven long-run bankroll maximizer. Exceeding it increases variance without increasing expected value.
- **Maximum 3 concurrent open positions.** More than 3 simultaneous earnings trades creates correlated overnight risk — a market-wide gap event (Fed surprise, macro shock) can hit all positions at once.

### Stop Loss

- **Pre-earnings stop:** If a position loses 50% of its debit before the earnings announcement (i.e., the spread value drops to half of what you paid), close it immediately. Something has changed in the underlying that was not visible at entry — do not hold into the announcement hoping to recover.
- **Never hold past 9:45 AM on earnings day.** Post-earnings drift is real and unpredictable. The IV crush has already occurred by then; holding longer adds directional risk without additional premium income.

### Auto-Exclude Rules (Why They Exist)

| Rule | Reason |
|------|--------|
| Biotech + beta > 1.5 | Binary event risk (FDA decisions, trial results) can produce 30–50% single-day moves that destroy the calendar structure |
| Energy sector | Oil/gas stocks react to commodity prices and geopolitical events that override earnings — the IV crush signal does not apply |
| Beta > 2.5 | At this volatility level, the short front-month call can gap past both strikes, turning the defined-risk spread into a near-total-loss event |
| Accuracy < 25% | If this stock has blown through its expected move more than 75% of the time historically, the edge is negative — you are paying premium to lose |

### Seasonal Considerations

- **Peak earnings season (Jan, Apr, Jul, Oct):** 15–25 setups per scan is normal. Be selective — only take RECOMMENDED names unless account is growing rapidly. Tier 1 and 2 only during busy weeks.
- **Off season (Feb, Mar, May, Jun, Aug, Sep, Nov, Dec):** Fewer setups. The `NO TRADES TODAY` message is normal and expected. Do not lower signal thresholds to force trades that are not there.

### Ticker Repetition Rule

- **Never trade the same ticker two consecutive earnings events without reviewing historical accuracy.** Some stocks structurally reprice their earnings IV between cycles. A stock that was RECOMMENDED last quarter may be AVOID this quarter if IV has compressed or the stock has become more volatile.

---

## 10. Performance Benchmarks

At a $20,000 starting account, executing this strategy consistently:

### Win Rate Targets

| Tier | Expected Win Rate | Min Trades to Assess |
|------|------------------|---------------------|
| Tier 1 | 72–75% | 20 trades |
| Tier 2 | 65–68% | 30 trades |
| Tier 3 | 55–62% | 30 trades |
| Overall | ~66% | **50 trades** |

**Never judge the edge in fewer than 50 trades.** A losing streak of 5–8 trades in a row is statistically normal at 66% win rate. Abandoning the strategy during a normal drawdown is the most common way traders destroy an otherwise valid edge.

### Monthly P&L Expectations

| Season | Typical Trades/Month | Target P&L |
|--------|---------------------|------------|
| Peak (Jan/Apr/Jul/Oct) | 10–20 | +$300 to +$800 |
| Mid (Feb/Mar/May) | 4–10 | +$100 to +$400 |
| Off (Jun/Aug/Sep) | 1–5 | −$100 to +$200 |
| Annual target | 80–120 | +$3,000 to +$6,000 |

### Warning Signs vs. Normal Variance

| Situation | Interpretation |
|-----------|---------------|
| 3–5 losses in a row | Normal variance — continue |
| 7–10 losses in a row | Review recent setups — are you taking CONSIDER names when the scan is thin? |
| Win rate < 50% over 30+ trades | Signal thresholds may need recalibration — check if IV environment has structurally shifted |
| All losses are on EXCEEDED moves | Expected move calculation is too tight — may need to review the straddle formula |
| All losses are on WITHIN moves | Calendar structure is not capturing the IV crush — check expiry selection logic |

---

## 11. Known Limitations

**Yahoo rate limiting / blocking.** Yahoo throttles repeated calls and can block old yfinance versions (Section 18). Running the scanner repeatedly, or while other yfinance processes are active, triggers rate-limit errors, which the system returns as per-ticker errors. **Fix:** run once a day; wait 1–2 hours between full scans; keep yfinance current.

**No historical options data.** yfinance does not provide historical implied volatility. The `move_accuracy` calculation uses price history as a proxy: it measures whether the earnings gap (earnings-day close to next open) was within `0.85 x IV x sqrt(1/252)`, where IV is the front-month ATM call IV (fallback `iv30_rv30 x 0.22`). Backtesting needs ORATS (paid) or manual reconstruction.

**Earnings-move timing.** The gap is always measured from the earnings-day close to the next open, which is correct only for after-hours reporters. For pre-market reporters the move is measured one session late.

**Term structure slope is only meaningful near earnings.** The scanner handles this by only showing stocks whose earnings are the next trading day.

**Yahoo earnings calendar coverage gaps.** Small-cap stocks are often missing from the calendar page. The calendar uses weekdays, so NYSE holidays are not skipped when building the 6-day window.

**Debit estimates come from Yahoo mids.** `debit = back mid - front mid`, same strike on both legs. Real fills will normally be worse. Verify in thinkorswim.

**The system does not connect to Schwab.** All execution is manual. A Schwab Trader API (market data) application is **pending**; `MIGRATION_PLAN.md` is the plan and the fallback if Yahoo blocks again. The trade log is the only record of positions.

**Email requires Gmail App Password setup.** See Section 12. If `email_config.json` is missing or malformed, `--email` raises an exception.

**`daily_brief.py` shows only the next trading day's setups.** Running it far in advance shows nothing useful. Run it once around 3:00 PM on trading days.

**Two different volume numbers.** The pre-filter uses Finviz's 3-month average volume; the `avg_volume` signal uses a 30-day average computed from yfinance history. They can disagree near the 1.5M line.

---

## 12. Email Setup Guide

The `--email` flag causes `daily_brief.py` to send the full trade card output to all configured recipients after printing it to the terminal.

### Step 1: Enable Gmail 2-Factor Authentication
Go to [myaccount.google.com/security](https://myaccount.google.com/security) → **2-Step Verification** → Enable.
*(Required before App Passwords are available.)*

### Step 2: Generate an App Password
Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) → Create a new App Password → Name it **"IV Crusher"** → Copy the 16-character password shown.

### Step 3: Create `email_config.json`

Create this file in the `IV_Crusher` folder:

```json
{
  "sender_email": "your_gmail@gmail.com",
  "sender_password": "xxxx xxxx xxxx xxxx",
  "recipients": [
    "your_gmail@gmail.com",
    "friend_email@gmail.com"
  ],
  "smtp_server": "smtp.gmail.com",
  "smtp_port": 587
}
```

Replace `sender_password` with the App Password from Step 2 (spaces are fine, Gmail ignores them).

### Step 4: Test

```bash
python daily_brief.py --email
```

Check the inbox of all recipients. The email arrives within 1–2 minutes.

### Security Rules

- **Never commit `email_config.json` to GitHub.** It contains your Gmail App Password.
- **Never share the file.** Add it to `.gitignore`:

```
email_config.json
```

- The App Password only grants SMTP send access — it cannot read your email or access your account otherwise.

---

## 13. Windows Task Scheduler Setup

Automate the afternoon brief so it runs every weekday without manual intervention.

### Step-by-Step

1. Open **Task Scheduler** (search "Task Scheduler" in the Windows Start menu)
2. Click **Create Basic Task...** in the right panel
3. **Name:** `IV Crusher Daily Brief`
4. **Description:** `Runs daily_brief.py --save --email every weekday at 3:00 PM`
5. Click **Next** → Trigger: **Daily**
6. Start time: **3:00 PM** (Eastern; adjust if your PC is in another time zone)
7. Click **Next** → Action: **Start a program**
8. **Program/script:** `python`
9. **Add arguments:** `daily_brief.py --save --email`
10. **Start in:** `C:\Users\timot\IV_Crusher`
11. Click **Finish**

### Configure Weekdays Only

After creating the task:
1. Right-click the task → **Properties**
2. **Triggers** tab → Edit the trigger
3. Check **"Repeat task every"** — set to `1 day`
4. Under **Advanced Settings** → check **"Stop task if it runs longer than"** → `30 minutes`
5. **Conditions** tab → uncheck "Start the task only if the computer is on AC power" (laptop users)

### Why 3:00 PM

- The brief only lists setups whose earnings are on the next trading day, and entries are made by **3:45 PM EST**: 3:00 PM leaves 45 minutes to check legs in thinkorswim
- Pre-market option quotes (a 9:00 AM run) are unreliable; wide or zero bids make the sanity filter drop good names
- Exits are still due by **9:45 AM EST** the next morning: use `trade_log.py view` to see what is open (the brief's own "positions to close" list is currently non-functional, Section 18)
- Run it once a day only; weekdays only (the task does not know NYSE holidays)

---

## 14. Future Enhancements

### Schwab Trader API data source (application pending)
Market-data endpoints only (quotes, option chains, price history). Never order, account or transaction endpoints (see CLAUDE.md). The full plan, the inventory of every yfinance call, the likely data gaps (beta, sector, historical earnings dates, per-expiry IV) and a build order are in **`MIGRATION_PLAN.md`**. It is also the fallback if Yahoo blocks again. No credentials, keys or tokens belong in this file or in source code.

### Stage 6 — Free Approximation Backtester
Use historical price and volume data (available free via yfinance) to simulate the strategy's past performance. Approximates the expected move using historical closing prices rather than actual historical IV data. Limited accuracy but useful for validating the signal logic on a specific stock.

### Stage 7 — ORATS Integration
Full historical options data backtest using ORATS (Options Research & Technology Services). ORATS provides daily IV snapshots, historical term structures, and realized earnings moves going back 10+ years. This enables a true backtest of the exact entry/exit strategy with real historical debit costs.

### Stage 8 — Streamlit Dashboard UI
Replace the terminal output with a browser-based dashboard showing scan results, open positions, P&L charts, and historical accuracy by ticker. Allows non-technical users to operate the system without the command line.

### Stage 9 — Hosted Deployment
Deploy the Streamlit dashboard to Streamlit Cloud or a VPS so the daily brief is accessible from any device including mobile. Removes dependency on the local Windows machine for the daily run.

### Earlier Entry Variation
Current entry is the day before earnings. An earlier variation enters 2–3 days before to capture IV expansion in the approach to earnings (rather than just the crush). This modifies the expiry selection logic and exit timing but keeps the same signal framework.

### Sector-Specific Signal Tuning
The current thresholds are universal. Analysis of the trade log over 100+ trades may reveal that technology stocks need a different IV/RV threshold than consumer staples. The `_kelly_tier()` function is already structured to accept sector as a parameter — threshold tuning is a natural extension.

### Automated Schwab Integration
Schwab's developer API (currently in beta) would allow the system to read live positions, check fills, and potentially submit orders. This is a long-term goal — manual execution is safer while the strategy is being validated.

---

## 15. Troubleshooting

| Problem | Cause | Fix |
|---------|-------|-----|
| `VOLUME LOOKUP FAILED -- not a no-trade day` | Finviz blocked the request, returned a changed page, or fewer than half the tickers had a volume | This is a failure, not a quiet day. Check Finviz in a browser; the parser targets the div grid (`div.fv-table_row`). Do not retry in a loop |
| `DATA SOURCE FAILURE -- not a quiet week` (preview_5day.py) | More than half the tickers were rate-limited by Yahoo | Wait 1–2 hours; check `pip show yfinance` (Section 17); see `MIGRATION_PLAN.md` |
| Per-ticker `Rate limited by Yahoo Finance` | Too many calls in a short window, or an old yfinance version | Wait; upgrade yfinance; run once a day |
| `No options data found for 'TICKER'` | Rate limit masking as missing data, or the ticker genuinely has no listed options | Same fix as above; if it persists skip the ticker |
| Ticker is AVOID with a `SANITY` reason | Price < $5, expected move > 40%, missing/zero/crossed ATM quote, or spread > 75% of mid | Working as designed (Section 5, batch_scanner). Do not trade it |
| `NO TRADES TODAY` | No qualifying earnings on the next trading day, **or** all candidates failed signals / sanity | Normal in off season. Check the header: sanity-filtered tickers are listed with reasons |
| Est. Debit "unavailable" | A leg quote is missing/zero, the back chain has no call at the front strike, or the debit is <= 0 | Check the legs manually in thinkorswim, or skip. The error shows in the "Extra data" line |
| Contracts = 0 on trade card | Debit exceeds Kelly allocation, or debit unavailable | Skip the name; do not override the sizing rule |
| Beta / sector shows `unavailable` | yfinance `.info` call failed | Check on Yahoo Finance manually, or skip |
| `trades.csv column mismatch` error | CSV was modified manually or is an old-format file | Rename the old file; the logger creates a fresh 39-column file |
| Email not sending | App Password wrong or 2FA not enabled | Regenerate App Password at myaccount.google.com/apppasswords |
| `ModuleNotFoundError: pandas_market_calendars` | Package not installed (`daily_brief.py` tries to pip-install it itself) | `pip install pandas_market_calendars` |
| `ModuleNotFoundError: calculator` when running a test | Test file run from the wrong place | Run from the project root, e.g. `python tests/test_stage4b.py` |
| Mock works but live scan fails | Yahoo/Finviz problem | Run `--mock` to confirm the code is fine; retry once later |
| Term structure slope always near zero | Few expiry dates on a low-liquidity name | Skip |

---

## 16. Quick Reference Card

> Print this section and keep it at your desk.

---

### Signals

| Signal | Threshold | Meaning |
|--------|-----------|---------|
| **TS Slope** | ≤ −0.00406 | IV backwardation — event premium exists |
| **IV30/RV30** | ≥ 1.25 | IV overpriced vs realized vol by 25%+ |
| **Avg Volume** | ≥ 1,500,000 shares/day | Options liquidity sufficient |

---

### Kelly Tiers

| Tier | Kelly % | Max Deploy | Criteria |
|------|---------|-----------|----------|
| 1 | **8%** | $1,600 | Beta < 0.8 + accuracy ≥ 65%, OR accuracy ≥ 75% |
| 2 | **6%** | $1,200 | Default for moderate large-caps |
| 3 | **4%** | $800 | Semiconductor always; beta 1.3–2.0; accuracy 30–49% |
| 4 | **2%** | $400 | Beta 2.0–2.5; accuracy < 30% |

**Auto-exclude (no trade card generated):** Biotech/Healthcare + beta > 1.5 · Energy sector · Beta > 2.5 · Accuracy < 25%

---

### Timing

| Action | When |
|--------|------|
| **Entry** | 3:45 PM EST — day before earnings |
| **Exit** | 9:45 AM EST — earnings morning |
| **Run brief** | Once, around 3:00 PM EST on trading days (`python daily_brief.py --save`) |

---

### Daily Commands

```bash
# Daily brief (run once, ~3:00 PM EST)
python daily_brief.py --save          # terminal + trades_YYYY-MM-DD.md
python daily_brief.py --save --email  # also email it
python daily_brief.py --mock          # offline check; run after ANY change

# Log a new trade entry
python trade_log.py log

# Close an open position
python trade_log.py close TICKER

# View all trades
python trade_log.py view

# Performance statistics
python trade_log.py stats
```

---

### Emergency Rules

> **These are not guidelines. They are rules.**

- **Maximum 3 open positions at once**
- **Close any position that loses 50% of debit before earnings announcement**
- **Never hold past 9:45 AM EST on earnings day**
- **Never override the Kelly tier allocation**
- **Never edit `trades.csv` manually — use `trade_log.py` commands only**
- **Never change signal thresholds in `calculator.py` or the CSV schema**
- **Never run live scans repeatedly**

---

## 17. Setup from Scratch

**Python:** 3.13 (the code was developed and last verified on 3.13.11; `zoneinfo` is used, so 3.9+ is the practical minimum).

**Install:**
```bash
cd C:\Users\timot\IV_Crusher
pip install -r requirements.txt
```

**Versions verified working on 2026-12-03:** yfinance 1.8.0, numpy 2.1.0, scipy 1.15.1, pandas 2.3.3, requests 2.32.5, beautifulsoup4 4.14.3, pandas_market_calendars 5.3.2.

**`requirements.txt` vs the code's imports — mismatches:**

| Package | Used by | In requirements.txt? | Note |
|---------|---------|----------------------|------|
| `yfinance` | calculator.py, daily_brief.py | `yfinance==0.2.54` | **Out of date.** Yahoo blocked 0.2.54 in May 2026; **1.8.0 is what worked on Dec 3, 2026.** Update the pin (e.g. `yfinance>=1.8.0`). `YFRateLimitError` is still imported from `yfinance.exceptions` and works in 1.8.0 |
| `pandas_market_calendars` | daily_brief.py | **missing** | `daily_brief.py` auto-runs `pip install pandas_market_calendars` if it is absent; list it explicitly (`>=5.0`) |
| `pandas` | daily_brief.py (imported inside `_fetch_extra`) | **missing** | Installed as a yfinance dependency, but list it |
| `numpy`, `scipy` | calculator.py, daily_brief.py | yes | Fine |
| `requests`, `beautifulsoup4` | earnings_calendar.py | yes | Fine |
| standard library only | everything else (`csv`, `smtplib`, `json`, `zoneinfo`, ...) | n/a | |

`requirements.txt` has **not** been edited; the table above is the to-do. The Schwab client library, once chosen, will be added then (`MIGRATION_PLAN.md`).

**Optional files:**
- `email_config.json` — only for `--email` (Section 12). Never commit it.
- `trades.csv` — created automatically by `trade_log.py` on first log (39 columns).

**Check the install:** `python daily_brief.py --mock` must run cleanly with no network.

---

## 18. Known Issues and Lessons

- **Yahoo blocked the old yfinance version in May.** Every ticker came back rate-limited on 5/6 and 5/18. Upgrading to yfinance 1.8.0 fixed it as of 2026-12-03 (a live preview scan ran with 0 rate-limited tickers).
- **Finviz changed its page structure.** The screener `<table>` became a div grid, so the parser found nothing and the volume filter silently returned 0 candidates ("0 of 91", where May passed ~50 of 92). Fixed by the new parser plus the `VOLUME LOOKUP FAILED` guard.
- **Failures used to look like "no trades".** All-error scans were reported as `NO TRADES TODAY`. The guards (`VOLUME LOOKUP FAILED`, `DATA SOURCE FAILURE`) now print explicit failure messages. `daily_brief.py` itself does not yet check the failure rate; only `preview_5day.py` does.
- **Yahoo option bid/ask can be wide or stale,** especially pre-market and on thin names. Debits are mid estimates: **verify both legs in thinkorswim.**
- **The "next entry window" line can point to a day with nothing tradeable.** It is the day before the earliest future earnings date among volume-passing tickers, regardless of rating. Known quirk, not fixed.
- **"POSITIONS TO CLOSE THIS MORNING" does not work with the current `trades.csv`.** `_print_positions_to_close()` reads the old Stage 4 column names (`date`, `timing`, `debit`, `strike`), which do not exist in the 39-column schema (`entry_date`, `earnings_timing`, `debit_per_contract`, `atm_strike`), so every row is skipped. Use `trade_log.py view`. Not fixed.
- **The brief's footer text is stale.** It still says "Next scan recommended: tomorrow morning before market open" and the reminders assume a morning run; the correct advice is once around 3:00 PM (Section 6).
- **The Yahoo calendar scrape has no failure guard** (unlike Finviz): a failed or changed Yahoo page returns an empty list and looks like a quiet day.
- **The sanity filter only checks the front-expiry ATM quotes.**
- **Do not run live scans repeatedly.** One brief per day; one preview at most.
- **Schwab API application is pending.** `MIGRATION_PLAN.md` is the fallback if Yahoo blocks again.

---

*IV Crusher — built iteratively in Claude Code sessions. Docs last verified against the code on 2026-12-03.*
