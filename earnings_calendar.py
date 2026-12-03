"""
earnings_calendar.py — Stage 2
Fetches upcoming earnings events from Yahoo Finance calendar and
pre-filters to tickers with 3-month average volume >= 1,500,000
using a single Finviz screener lookup (zero yfinance calls).

Design notes
------------
* Yahoo Finance's earnings calendar HTML (`?day=YYYY-MM-DD`) shows all
  upcoming earnings starting from the requested date; already-reported
  rows have a non-"-" value in the `epsactual` cell and are skipped.
* Scraping one page per day in the window + deduplication (first
  occurrence wins) naturally assigns each ticker to its earliest
  upcoming earnings date without needing an extra API call.
* Volume is fetched from Finviz in a single HTTP call for all target
  tickers using screener columns c=1 (Ticker) and c=63 (Avg Volume,
  3-month). This avoids the yfinance history() rate-limit problem
  entirely — the entire module makes zero yfinance calls.
"""

import random
import sys
import time

import requests
from bs4 import BeautifulSoup
from datetime import date, timedelta

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

MIN_VOLUME      = 1_500_000
TRADING_WINDOW  = 6           # today + 5 more trading days

YAHOO_CAL_BASE    = "https://finance.yahoo.com/calendar/earnings"
FINVIZ_SCREEN_URL = "https://finviz.com/screener/stocks"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
}

# Yahoo span title (lower-case) -> timing label
_TITLE_MAP = {
    "after market close": "after-hours",
    "before market open": "pre-market",
    "time not supplied":  "after-hours",
    "time at session":    "after-hours",
}
# Yahoo timing code -> timing label (fallback when span has no title)
_CODE_MAP = {
    "AMC": "after-hours",
    "AFT": "after-hours",
    "TAS": "after-hours",
    "TNS": "after-hours",
    "BMO": "pre-market",
    "BTO": "pre-market",
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _trading_days_window(n: int) -> list[date]:
    """Return the next n weekdays starting from today (inclusive), sorted."""
    days: list[date] = []
    d = date.today()
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def _timing_from_td(td) -> str:
    """Extract 'pre-market' / 'after-hours' from the startdatetimetype cell."""
    if td is None:
        return "after-hours"
    span = td.find("span")
    if span:
        title = span.get("title", "").strip().lower()
        if title in _TITLE_MAP:
            return _TITLE_MAP[title]
    code = td.get_text(strip=True).upper()
    return _CODE_MAP.get(code, "after-hours")


def _scrape_day(session: requests.Session, day_str: str) -> list[dict]:
    """
    Scrape Yahoo Finance earnings calendar for one date.
    Skips rows where the EPS has already been reported.
    Returns list of dicts: ticker, company, timing.
    """
    url = f"{YAHOO_CAL_BASE}?day={day_str}"
    try:
        r = session.get(url, timeout=20)
        r.raise_for_status()
    except requests.RequestException:
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    table = soup.find("table")
    if not table:
        return []
    tbody = table.find("tbody")
    if not tbody:
        return []

    rows: list[dict] = []
    for tr in tbody.find_all("tr"):
        def cell(name: str) -> str:
            td = tr.find("td", {"data-testid-cell": name})
            return td.get_text(strip=True) if td else ""

        ticker    = cell("ticker").upper()
        company   = cell("companyshortname")
        epsactual = cell("epsactual")

        # Skip already-reported rows
        if epsactual and epsactual not in ("-", ""):
            continue

        # Reject malformed symbols
        if not ticker or not ticker.replace(".", "").isalpha() or len(ticker) > 6:
            continue

        timing = _timing_from_td(tr.find("td", {"data-testid-cell": "startdatetimetype"}))
        rows.append({"ticker": ticker, "company": company, "timing": timing})

    return rows


def _parse_finviz_vol(s: str) -> float | None:
    """Parse a Finviz volume string ('4.24M', '520.00K', '1.67B') to float."""
    s = s.strip()
    if not s or s == "-":
        return None
    try:
        if s.endswith("M"):
            return float(s[:-1]) * 1_000_000
        if s.endswith("K"):
            return float(s[:-1]) * 1_000
        if s.endswith("B"):
            return float(s[:-1]) * 1_000_000_000
        return float(s)
    except ValueError:
        return None


def _parse_finviz_page(html: str) -> dict[str, float | None]:
    """
    Parse one Finviz screener page into {ticker: avg_volume}.

    Finviz replaced its <table> screener with a div grid (class "fv-table").
    Each data row is <div role="row" class="fv-table_row"> containing cells
    with data-column-id="ticker" (ticker also in data-ticker) and
    data-column-id="averageVolume" (text like "43.87M").
    """
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, float | None] = {}
    for row in soup.select("div.fv-table_row"):
        t_cell = row.find(attrs={"data-column-id": "ticker"})
        v_cell = row.find(attrs={"data-column-id": "averageVolume"})
        if t_cell is None or v_cell is None:
            continue
        ticker = (t_cell.get("data-ticker") or t_cell.get_text(strip=True)).upper()
        if ticker:
            out[ticker] = _parse_finviz_vol(v_cell.get_text(strip=True))
    return out


def _fetch_finviz_volumes(session: requests.Session,
                          tickers: list[str]) -> dict[str, float | None]:
    """
    Fetch 3-month avg volume for all tickers via Finviz screener.

    Uses Finviz screener columns:
        c=1  -> Ticker
        c=63 -> Avg Volume (3-month)

    Pages through results (r= is the 1-based start row) until every requested
    ticker is covered or a page returns no rows, so it works for any page size.
    Tickers not found in Finviz (de-listed, foreign-only, etc.) are absent from
    the result and will be excluded by the >= MIN_VOLUME check in the caller.

    Exits with "VOLUME LOOKUP FAILED -- not a no-trade day" if nothing parsed
    or fewer than half of the requested tickers have a volume value, so a
    blocked request or a changed page can never look like an empty day.
    """
    if not tickers:
        return {}

    result: dict[str, float | None] = {}
    wanted = set(tickers)
    row_start = 1
    page_size = 0

    while row_start <= len(tickers):
        if row_start > 1:
            time.sleep(random.uniform(1.0, 2.0))  # be polite between pages
        params = {
            "v": "152",
            "c": "1,63",
            "t": ",".join(tickers),
            "r": str(row_start),
        }
        try:
            r = session.get(FINVIZ_SCREEN_URL, params=params, timeout=15)
            r.raise_for_status()
        except requests.RequestException as exc:
            print(f"[earnings_calendar] Finviz request failed: {exc}")
            break

        page = _parse_finviz_page(r.text)
        if not page:
            break  # empty page: no more results (or page structure changed)
        result.update(page)
        page_size = max(page_size, len(page))
        if wanted <= result.keys() or len(page) < page_size:
            break  # all covered, or a short page = last page
        row_start += len(page)

    with_volume = sum(1 for t in tickers if result.get(t) is not None)
    if not result or with_volume * 2 < len(tickers):
        print(f"[earnings_calendar] Finviz returned {len(result)} parsed row(s); "
              f"{with_volume}/{len(tickers)} requested tickers have a volume.")
        print("VOLUME LOOKUP FAILED -- not a no-trade day")
        sys.exit(1)

    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_upcoming_earnings(days_ahead: int = 1) -> list[dict]:
    """
    Return upcoming earnings events that pass the 3-month average volume
    filter (>= 1,500,000). Makes zero yfinance calls.

    Args:
        days_ahead: Number of trading weekdays ahead to include.
                    1 (default) = next trading weekday only (~15-25 tickers).
                    5 = full five-day window (~100-148 tickers).

    Each result dict contains:
        ticker      str   -- stock symbol
        company     str   -- company name
        date        date  -- earnings date (from Yahoo Finance calendar URL)
        timing      str   -- 'pre-market' or 'after-hours'
        days_until  int   -- calendar days from today to earnings date
        avg_volume  int   -- 3-month average daily volume (from Finviz)
    """
    today      = date.today()
    day_window = _trading_days_window(TRADING_WINDOW)

    session = requests.Session()
    session.headers.update(_HEADERS)

    # --- step 1: scrape all days for correct date assignment ----------------
    # Full window is always scraped (fast: just HTTP) so first-occurrence
    # deduplication correctly assigns each ticker to its actual earnings date.
    seen:        set[str]   = set()
    raw_entries: list[dict] = []

    for d in day_window:
        day_str = d.strftime("%Y-%m-%d")
        rows = _scrape_day(session, day_str)
        for row in rows:
            if row["ticker"] in seen:
                continue
            seen.add(row["ticker"])
            raw_entries.append({
                **row,
                "date":       d,
                "days_until": (d - today).days,
            })

    print(f"[earnings_calendar] Unique unreported tickers scraped : {len(raw_entries)}")

    # --- step 2: limit volume filter to the days_ahead window ---------------
    # day_window[0] = today; day_window[1:days_ahead+1] = the target window.
    target_dates   = set(day_window[1 : days_ahead + 1])
    filter_entries = [e for e in raw_entries if e["date"] in target_dates]

    print(f"[earnings_calendar] days_ahead={days_ahead} -> "
          f"{len(filter_entries)} ticker(s) to volume-filter "
          f"(skipping {len(raw_entries) - len(filter_entries)})")

    # --- step 3: fetch volumes in one Finviz call ---------------------------
    tickers    = [e["ticker"] for e in filter_entries]
    print(f"[earnings_calendar] Fetching avg volumes via Finviz "
          f"({len(tickers)} tickers, ~{-(-len(tickers)//20)} paged HTTP calls)...")
    volume_map = _fetch_finviz_volumes(session, tickers)

    # --- step 4: apply volume filter ----------------------------------------
    filtered: list[dict] = []
    for e in filter_entries:
        vol = volume_map.get(e["ticker"])
        if vol is None or vol < MIN_VOLUME:
            continue
        filtered.append({**e, "avg_volume": round(vol)})

    filtered.sort(key=lambda x: (x["date"], x["ticker"]))

    print(f"[earnings_calendar] Before volume filter : {len(filter_entries)}")
    print(f"[earnings_calendar] After  volume filter : {len(filtered)}")

    return filtered
