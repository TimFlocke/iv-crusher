# IV Crusher

A Python scanner that finds earnings-volatility calendar spread candidates and prints a daily brief with trade cards.

**Educational and research use only. Not financial advice.** The strategy is unvalidated. Paper trade before risking real money.

## The idea

Options tend to get expensive before earnings, then lose value fast once the announcement removes the uncertainty (the "IV crush"). The strategy buys a calendar spread:

- **Sell** a call expiring just after earnings
- **Buy** a call at the same strike expiring about 30 days later
- Enter around 3:45 PM the day before earnings, exit around 9:45 AM after the report
- Maximum loss is the debit paid

The signal logic and thresholds come from a YouTube video by Volatility Vibes, and `calculator.py` started as his script. His performance claims are unverified, and this project has not reproduced them.

## What the scanner does

1. Scrapes the Yahoo earnings calendar for companies reporting tonight (after-hours) or tomorrow (pre-market).
2. Filters by average volume (>= 1.5M) using Finviz.
3. Runs three signals per ticker with yfinance:
   - Term structure slope <= -0.00406
   - IV30/RV30 >= 1.25
   - Average volume >= 1.5M
4. Applies a sanity filter that rejects junk data: price under $5, expected move over 40%, missing or crossed quotes, or a spread over 75% of mid.
5. Assigns each ticker a Kelly tier (2-8% of account) from beta and historical earnings-move accuracy, and sizes the position.
6. Prints trade cards for RECOMMENDED and CONSIDER tickers.

## Setup

Requires Python 3.10+.

```bash
git clone https://github.com/TimFlocke/iv-crusher.git
cd iv-crusher
pip install -r requirements.txt
python daily_brief.py --mock
```

`--mock` uses synthetic data and makes no network calls. Use it for testing.

## Daily use

Run once, around 3:00 PM on a trading day (pre-market quotes are unreliable):

```bash
python daily_brief.py --save
```

| Flag | Effect |
|---|---|
| `--mock` | Synthetic data, no network |
| `--save` | Also saves `trades_YYYY-MM-DD.md` |
| `--email` | Also emails the brief (needs `email_config.json`, see `SYSTEM_DOCS.md`) |

Then:

1. Check each card's front and back legs in your broker. Debits are estimated from Yahoo mids and can be off.
2. Paper trade with `python trade_log.py log`, putting "paper trade" in the notes.
3. Close the next morning with `python trade_log.py close TICKER`.
4. Review results with `python trade_log.py stats`.

## Files

| File | Purpose |
|---|---|
| `calculator.py` | Signal engine (`analyze_ticker`) |
| `earnings_calendar.py` | Calendar scrape and Finviz volume filter |
| `batch_scanner.py` | Parallel scan and sanity filter |
| `daily_brief.py` | Trade cards, sizing, `--save` and `--email` |
| `trade_log.py` | CSV trade logger and stats |
| `preview_5day.py` | Five-day watchlist preview |
| `SYSTEM_DOCS.md` | Full system reference |
| `CLAUDE.md` | Rules for AI coding sessions |
| `MIGRATION_PLAN.md` | Plan for switching to the Schwab API if Yahoo blocks again |

## Known limitations

- **Yahoo data is unofficial.** yfinance scrapes Yahoo, which has rate-limited it before. Run the live scan once a day, not repeatedly.
- **Option quotes can be wide or stale.** Always verify the debit with your broker.
- **Finviz changed its page layout once,** which silently broke the volume filter. A guard now prints "VOLUME LOOKUP FAILED" if it happens again.
- **The "next entry window" line can point to a day with nothing tradeable.**
- **Earnings seasons matter.** Mid-quarter weeks often produce few or no candidates.
- **No proven edge.** The tool finds candidates. It does not show the strategy is profitable.

## Credentials

Never commit `email_config.json`, `schwab_config.json`, or token files. They are listed in `.gitignore`.

## License and attribution

Strategy and original calculator by Volatility Vibes. Add your own license before sharing the repo publicly. 
