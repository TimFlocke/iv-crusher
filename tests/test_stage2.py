"""Stage 2 smoke test — run from the IV_Crusher directory."""

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root
from earnings_calendar import get_upcoming_earnings

SEP = "-" * 62


def main():
    print(f"\n{'=' * 62}")
    print("  IV CRUSHER  --  Stage 2: Earnings Calendar")
    print(SEP)

    results = get_upcoming_earnings()

    print(SEP)

    if not results:
        print("  No qualifying earnings found in the window.")
        return

    # Group by date for a clean printout
    by_date: dict = {}
    for r in results:
        by_date.setdefault(r["date"], []).append(r)

    for earn_date, entries in sorted(by_date.items()):
        print(f"\n  {earn_date.strftime('%A %Y-%m-%d')}  ({entries[0]['days_until']}d away)")
        print(f"  {'Ticker':<8} {'Timing':<14} {'Avg Vol (M)':>11}  Company")
        print(f"  {'-'*7} {'-'*13} {'-'*11}  {'-'*25}")
        for e in entries:
            vol_m = f"{e['avg_volume'] / 1_000_000:.1f}M"
            print(
                f"  {e['ticker']:<8} {e['timing']:<14} {vol_m:>11}  {e['company']}"
            )

    print(f"\n{'=' * 62}")
    print(f"  Total qualified tickers: {len(results)}")
    print(f"{'=' * 62}\n")


if __name__ == "__main__":
    main()
