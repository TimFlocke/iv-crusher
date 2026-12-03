"""
Stage 3 smoke test — run from the IV_Crusher directory.

Modes:
  python test_stage3.py          — full pipeline (earnings_calendar -> batch_scanner)
  python test_stage3.py --mini   — 12 fixed tickers via analyze_ticker() directly
  python test_stage3.py --mock   — synthetic data; proves sort/merge/error logic
                                   without any live yfinance calls (rate-limit safe)
"""

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root
import sys
import time
import threading
from collections import Counter
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

from batch_scanner import run_batch_scan, MAX_WORKERS, _RATING_RANK
from calculator import analyze_ticker


# ---- formatting helpers ---------------------------------------------------

def _vol(v):
    return f"{v / 1_000_000:>6.1f}M" if v is not None else "    N/A"

def _pf(flag):
    if flag is None: return "  -"
    return "PAS" if flag else "FAI"

def _fmt_row(i, r):
    stars  = {"RECOMMENDED": "***", "CONSIDER": " * ", "AVOID": "   "}
    flag   = stars.get(r.get("rating", "AVOID"), "   ")
    ticker = r.get("ticker", "?")
    rating = r.get("rating", "AVOID")
    d      = r["date"].strftime("%m/%d") if r.get("date") else "  N/A"
    timing = (r.get("timing") or "")[:13]
    co     = (r.get("company") or "")[:28]
    iv_rv  = f"{r['iv30_rv30']:.3f}"     if r.get("iv30_rv30")    is not None else "   N/A"
    slope  = f"{r['ts_slope_0_45']:.5f}" if r.get("ts_slope_0_45") is not None else "      N/A"
    avgvol = _vol(r.get("avg_volume"))
    iv_p   = _pf(r.get("iv30_rv30_pass"))
    sl_p   = _pf(r.get("ts_slope_pass"))
    vl_p   = _pf(r.get("avg_volume_pass"))
    expm   = r.get("expected_move") or "  N/A"
    err    = r.get("error")

    if err:
        return (f"{flag}{i:<3}  {ticker:<8} {rating:<13} {d:<7} "
                f"{'':>6} {'':>9} {'':>8} {'':>4} {'':>4} {'':>4}  "
                f"{'':>7}  ERR: {err[:50]}")
    return (f"{flag}{i:<3}  {ticker:<8} {rating:<13} {d:<7} "
            f"{timing:<14}{iv_rv:>6} {slope:>9} {avgvol:>8} "
            f"{iv_p:>4} {sl_p:>4} {vl_p:>4}  {expm:>7}  {co}")


def print_results(results, elapsed, label=""):
    if not results:
        print("No results.")
        return
    counts = Counter(r.get("rating", "AVOID") for r in results)
    print("\n" + "=" * 112)
    print(f"  SUMMARY{' [' + label + ']' if label else ''}  —  {len(results)} tickers  |  "
          f"RECOMMENDED: {counts['RECOMMENDED']}  "
          f"CONSIDER: {counts['CONSIDER']}  "
          f"AVOID: {counts['AVOID']}  |  "
          f"Elapsed: {elapsed:.1f}s")
    print("=" * 112)
    print(f"\n{'   #':<5} {'Ticker':<8} {'Rating':<13} {'Date':<7} "
          f"{'Timing':<14}{'IV/RV':>6} {'Slope':>9} {'AvgVol':>8} "
          f"{'IV':>4} {'SL':>4} {'VL':>4}  {'ExpMv':>7}  Company")
    print("-" * 112)
    for i, r in enumerate(results, 1):
        print(_fmt_row(i, r))
    print("=" * 112 + "\n")


# ---- mini mode: 12 fixed tickers via real analyze_ticker() ----------------

MINI_TICKERS = [
    "NVDA", "AMD",  "META", "MSFT", "GOOGL",
    "AMZN", "SBUX", "V",    "QCOM", "NFLX",
    "TSM",  "BADTICKER",
]

def run_mini_scan() -> list[dict]:
    today = date.today()
    candidates = [
        {"ticker": t, "company": t, "date": today,
         "timing": "after-hours", "days_until": 0, "avg_volume": 0}
        for t in MINI_TICKERS
    ]
    total = len(candidates)
    print(f"[mini_scan] Analysing {total} tickers ({MAX_WORKERS} workers)...\n")
    completed_count = 0
    lock = threading.Lock()
    results = []

    def _scan_one(entry):
        nonlocal completed_count
        ticker = entry["ticker"]
        analysis = analyze_ticker(ticker)
        merged = {**entry, **analysis}
        with lock:
            completed_count += 1
            n = completed_count
        rating = analysis.get("rating", "AVOID")
        err = analysis.get("error")
        suffix = f"  [ERR: {err}]" if err else ""
        print(f"  Analyzed {n:>3}/{total}: {ticker:<12} -- {rating}{suffix}")
        return merged

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(_scan_one, e): e for e in candidates}
        for fut in as_completed(futures):
            results.append(fut.result())

    results.sort(key=lambda x: (
        _RATING_RANK.get(x.get("rating", "AVOID"), 2),
        -(x.get("iv30_rv30") or 0.0),
    ))
    return results


# ---- mock mode: synthetic data, no network calls --------------------------

def _make_mock_result(ticker, company, earn_date, timing, days_until,
                      iv_rv, slope, avg_vol, exp_move, error=None):
    """Build a realistic merged dict without touching yfinance."""
    if error:
        return {
            "ticker": ticker, "company": company,
            "date": earn_date, "timing": timing, "days_until": days_until,
            "avg_volume": avg_vol,
            "rating": "AVOID", "error": error,
        }
    slope_pass = slope  <= -0.00406
    iv_pass    = iv_rv  >= 1.25
    vol_pass   = avg_vol >= 1_500_000
    if vol_pass and iv_pass and slope_pass:
        rating = "RECOMMENDED"
    elif slope_pass and ((vol_pass and not iv_pass) or (iv_pass and not vol_pass)):
        rating = "CONSIDER"
    else:
        rating = "AVOID"
    return {
        "ticker": ticker, "company": company,
        "date": earn_date, "timing": timing, "days_until": days_until,
        "avg_volume": round(avg_vol),
        "rating": rating, "error": None,
        "ts_slope_0_45": slope,   "ts_slope_pass": slope_pass,
        "iv30_rv30":     iv_rv,   "iv30_rv30_pass": iv_pass,
        "avg_volume_pass": vol_pass,
        "expected_move": exp_move,
    }

def run_mock_scan() -> list[dict]:
    today = date.today()
    t1 = today
    t2 = today + timedelta(days=1)
    t3 = today + timedelta(days=2)

    # Covers all three tiers and the error path
    raw_data = [
        # --- RECOMMENDED (slope PAS, IV PAS, vol PAS) ---
        ("MSFT", "Microsoft Corp",          t1, "after-hours", 0,  1.48, -0.00512, 32_700_000, "2.8%"),
        ("META", "Meta Platforms Inc",      t1, "after-hours", 0,  1.41, -0.00618, 15_900_000, "4.1%"),
        ("AMZN", "Amazon.com Inc",          t2, "after-hours", 1,  1.35, -0.00450, 44_500_000, "3.6%"),
        ("GOOGL","Alphabet Inc",            t2, "after-hours", 1,  1.29, -0.00421, 26_700_000, "3.0%"),
        # --- CONSIDER (slope PAS, only one of IV/vol PAS) ---
        ("QCOM", "QUALCOMM Inc",            t2, "after-hours", 1,  1.18, -0.00480, 13_600_000, "3.9%"),  # slope+vol PAS, IV FAI
        ("SBUX", "Starbucks Corp",          t1, "after-hours", 0,  1.31, -0.00430,  1_200_000, "2.5%"),  # slope+IV PAS, vol FAI
        # --- AVOID (slope FAI) ---
        ("AAPL", "Apple Inc",               t3, "after-hours", 2,  1.08,  0.000515,41_400_000, "1.8%"),
        ("NVDA", "NVIDIA Corp",             t3, "after-hours", 2,  1.37,  0.000408,158_700_000,"2.9%"),
        ("TSM",  "Taiwan Semiconductor",    t2, "pre-market",  1,  0.98, -0.00100,  6_100_000, "2.2%"),  # slope+IV FAI
        # --- Error cases ---
        ("SPOT", "Spotify Technology",      t1, "pre-market",  0,  0,    0,              0,    None,  "Rate limited by Yahoo Finance — retry later."),
        ("BADX", "Bad Ticker Inc",          t1, "after-hours", 0,  0,    0,              0,    None,  "No options data found for 'BADX'."),
    ]

    total = len(raw_data)
    print(f"[mock_scan] Building {total} synthetic results ({MAX_WORKERS} workers)...\n")
    completed_count = 0
    lock = threading.Lock()
    results = []

    def _process(row):
        nonlocal completed_count
        ticker, company, earn_date, timing, days_until, iv_rv, slope, avg_vol, exp_move, *rest = row
        error = rest[0] if rest else None
        merged = _make_mock_result(ticker, company, earn_date, timing, days_until,
                                   iv_rv, slope, avg_vol, exp_move, error)
        # Simulate a tiny bit of work
        time.sleep(0.05)
        with lock:
            completed_count += 1
            n = completed_count
        rating = merged["rating"]
        err = merged.get("error")
        suffix = f"  [ERR: {err}]" if err else ""
        print(f"  Analyzed {n:>3}/{total}: {ticker:<12} -- {rating}{suffix}")
        return merged

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(_process, row): row for row in raw_data}
        for fut in as_completed(futures):
            results.append(fut.result())

    results.sort(key=lambda x: (
        _RATING_RANK.get(x.get("rating", "AVOID"), 2),
        -(x.get("iv30_rv30") or 0.0),
    ))
    return results


# ---- entry point ----------------------------------------------------------

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--mock" in args:
        mode, label = "mock", "MOCK DATA — no network"
    elif "--mini" in args:
        mode, label = "mini", "12 real tickers"
    else:
        mode, label = "full", "full pipeline"

    print("\n" + "=" * 70)
    print(f"  IV CRUSHER  --  Stage 3: Batch Scanner  ({label})")
    print("=" * 70)

    t0 = time.time()
    if mode == "mock":
        results = run_mock_scan()
    elif mode == "mini":
        results = run_mini_scan()
    else:
        results = run_batch_scan()
    elapsed = time.time() - t0

    print_results(results, elapsed, label)
