"""
batch_scanner.py — Stage 3
Batch-analyses every ticker from the earnings calendar and returns a
ranked list sorted by signal strength.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from earnings_calendar import get_upcoming_earnings
from calculator import analyze_ticker

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_WORKERS  = 5
_RATING_RANK = {"RECOMMENDED": 0, "CONSIDER": 1, "AVOID": 2}


# Sanity-filter limits (liquidity / data-quality screen, not signal thresholds)
MIN_PRICE         = 5.0     # underlying must be >= $5
MAX_EXPECTED_MOVE = 40.0    # expected move (%) must be <= 40
MAX_REL_SPREAD    = 0.75    # (ask - bid) / mid must be <= 75%


def _sanity_reason(r: dict) -> str | None:
    """Return a reason string if r fails the sanity screen, else None."""
    reasons = []

    price = r.get("underlying_price")
    if price is None:
        reasons.append("underlying price unavailable")
    elif price < MIN_PRICE:
        reasons.append(f"underlying price ${price:.2f} < ${MIN_PRICE:.0f}")

    em = r.get("expected_move")
    if em:
        try:
            em_val = float(str(em).rstrip("%"))
            if em_val > MAX_EXPECTED_MOVE:
                reasons.append(f"expected move {em_val:.1f}% > {MAX_EXPECTED_MOVE:.0f}%")
        except ValueError:
            pass

    for leg in ("call", "put"):
        bid = r.get(f"atm_{leg}_bid")
        ask = r.get(f"atm_{leg}_ask")
        if bid is None or ask is None or bid <= 0 or ask <= 0:
            reasons.append(f"ATM {leg} bid/ask missing or zero")
            continue
        if ask < bid:
            reasons.append(f"ATM {leg} quote crossed (bid {bid:.2f} > ask {ask:.2f})")
            continue
        spread = (ask - bid) / ((ask + bid) / 2.0)
        if spread > MAX_REL_SPREAD:
            reasons.append(f"ATM {leg} spread {spread*100:.0f}% of mid > "
                           f"{MAX_REL_SPREAD*100:.0f}% (bid {bid:.2f}, ask {ask:.2f})")

    return "; ".join(reasons) if reasons else None


def apply_sanity_filter(r: dict) -> dict:
    """
    Downgrade a successfully analysed RECOMMENDED/CONSIDER result to AVOID
    when it fails the sanity screen. Sets 'avoid_reason' and keeps the
    original rating in 'rating_before_sanity'. Errors and existing AVOIDs
    pass through untouched. Never changes calculator thresholds.
    """
    if r.get("error") or r.get("rating") not in ("RECOMMENDED", "CONSIDER"):
        return r
    reason = _sanity_reason(r)
    if reason is None:
        return r
    return {**r, "rating_before_sanity": r["rating"],
            "rating": "AVOID", "avoid_reason": reason}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_batch_scan(days_ahead: int = 1) -> list[dict]:
    """
    1. Pull the upcoming-earnings candidate list (Stage 2).
    2. Run analyze_ticker() on each candidate concurrently.
    3. Return results ranked: RECOMMENDED → CONSIDER → AVOID,
       with iv30_rv30 descending within each group.

    Args:
        days_ahead: Passed through to get_upcoming_earnings().
                    1 (default) = next trading day only (fast).
                    5 = full five-day window.

    Every input ticker appears in the output — failures are included as
    AVOID entries with an 'error' key so nothing is silently dropped.

    Each result dict merges the calendar entry and the analysis result.
    Keys from analyze_ticker() win on collision (e.g. avg_volume).
    """
    candidates = get_upcoming_earnings(days_ahead=days_ahead)
    total = len(candidates)

    if total == 0:
        print("[batch_scanner] No candidates returned by earnings calendar.")
        return []

    print(f"[batch_scanner] Starting analysis of {total} tickers "
          f"({MAX_WORKERS} workers)...\n")

    completed_count = 0
    lock = threading.Lock()
    results: list[dict] = []

    def _scan_one(calendar_entry: dict) -> dict:
        nonlocal completed_count
        ticker = calendar_entry["ticker"]

        analysis = apply_sanity_filter(analyze_ticker(ticker))

        # Merge: calendar fields first, analysis fields override on collision
        merged = {**calendar_entry, **analysis}

        with lock:
            completed_count += 1
            n = completed_count

        rating = analysis.get("rating", "AVOID")
        err    = analysis.get("error")
        suffix = f"  [ERR: {err}]" if err else ""
        if analysis.get("avoid_reason"):
            suffix = (f"  [SANITY (was {analysis['rating_before_sanity']}): "
                      f"{analysis['avoid_reason']}]")
        print(f"  Analyzed {n:>3}/{total}: {ticker:<8} -- {rating}{suffix}")

        return merged

    start = time.time()

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(_scan_one, entry): entry for entry in candidates}
        for fut in as_completed(futures):
            try:
                results.append(fut.result())
            except Exception as exc:
                # Safety net: should never happen since _scan_one never raises
                entry = futures[fut]
                results.append({
                    **entry,
                    "ticker": entry["ticker"],
                    "rating": "AVOID",
                    "error":  f"Unexpected scanner error: {exc}",
                })

    elapsed = time.time() - start
    print(f"\n[batch_scanner] Scan complete in {elapsed:.1f}s")

    # --- sort: rating group asc, then iv30_rv30 desc within group -----------
    results.sort(key=lambda x: (
        _RATING_RANK.get(x.get("rating", "AVOID"), 2),
        -(x.get("iv30_rv30") or 0.0),
    ))

    return results
