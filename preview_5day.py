"""
preview_5day.py -- one-shot 5-day earnings preview (NOT the daily brief).

get_upcoming_earnings(days_ahead=5) -> analyze_ticker + apply_sanity_filter per
ticker (3 workers) -> table sorted by earnings date, then rating.
Saves preview_<YYYY-MM-DD>.md. Run once; do not loop it (rate limits).
"""
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

from earnings_calendar import get_upcoming_earnings
from calculator import analyze_ticker
from batch_scanner import apply_sanity_filter

MAX_WORKERS = 3
_RANK = {"RECOMMENDED": 0, "CONSIDER": 1, "AVOID": 2}
COLS = ["ticker", "date", "timing", "rating", "ts_slope", "iv30_rv30",
        "avg_volume", "expected_move", "avoid_reason"]


def _fmt(v, kind=None):
    if v is None or v == "":
        return "-"
    if kind == "vol":
        return f"{v:,.0f}"
    if kind == "slope":
        return f"{v:.5f}"
    if kind == "ratio":
        return f"{v:.2f}"
    return str(v)


def _row(r: dict) -> list[str]:
    reason = r.get("avoid_reason") or (f"ERR: {r['error']}" if r.get("error") else None)
    return [r["ticker"], str(r["date"]), r.get("timing", "-"), r.get("rating", "AVOID"),
            _fmt(r.get("ts_slope_0_45"), "slope"), _fmt(r.get("iv30_rv30"), "ratio"),
            _fmt(r.get("avg_volume"), "vol"), _fmt(r.get("expected_move")),
            _fmt(reason)]


def main() -> int:
    today = date.today()
    cands = get_upcoming_earnings(days_ahead=5)   # exits itself if Finviz lookup fails
    if not cands:
        print("No candidates passed the volume filter (Finviz lookup itself succeeded).")
        return 0

    print(f"\nAnalyzing {len(cands)} tickers ({MAX_WORKERS} workers)...")
    results = []

    def one(c):
        return {**c, **apply_sanity_filter(analyze_ticker(c["ticker"]))}

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for fut in as_completed([pool.submit(one, c) for c in cands]):
            results.append(fut.result())

    rate_limited = sum(1 for r in results
                       if "rate limited" in (r.get("error") or "").lower())
    if rate_limited * 2 > len(results):
        print(f"\nDATA SOURCE FAILURE -- not a quiet week "
              f"({rate_limited}/{len(results)} rate-limited)")
        return 1

    results.sort(key=lambda r: (r["date"], _RANK.get(r.get("rating"), 2),
                                -(r.get("iv30_rv30") or 0.0)))
    rows = [_row(r) for r in results]

    widths = [max(len(COLS[i]), *(len(row[i]) for row in rows)) for i in range(len(COLS))]
    line = lambda cells: " | ".join(c.ljust(w) for c, w in zip(cells, widths))
    print("\n" + line(COLS)); print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(line(row))

    n_err = sum(1 for r in results if r.get("error"))
    summary = (f"{len(results)} tickers | "
               + ", ".join(f"{k}: {sum(1 for r in results if r.get('rating')==k and not r.get('error'))}"
                           for k in ("RECOMMENDED", "CONSIDER", "AVOID"))
               + f" | errors: {n_err} (rate-limited: {rate_limited})")
    print("\n" + summary)

    path = f"preview_{today.isoformat()}.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# 5-day earnings preview -- {today:%A %b %d %Y}\n\n{summary}\n\n")
        f.write("| " + " | ".join(COLS) + " |\n|" + "---|" * len(COLS) + "\n")
        for row in rows:
            f.write("| " + " | ".join(c.replace("|", "/") for c in row) + " |\n")
    print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
