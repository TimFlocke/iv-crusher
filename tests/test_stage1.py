"""Quick Stage 1 smoke test — run from the IV_Crusher directory."""

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root
from calculator import analyze_ticker

TEST_TICKERS = ["NVDA", "AAPL", "FAKEXYZ"]

PASS_LABEL = {True: "PASS", False: "FAIL"}
SEP = "-" * 52


def print_result(r):
    ticker = r["ticker"]
    print(f"\n{'=' * 52}")
    print(f"  {ticker}  -->  {r['rating']}")
    print(SEP)

    if r.get("error"):
        print(f"  ERROR: {r['error']}")
        return

    print(f"  ts_slope_0_45 : {r['ts_slope_0_45']:>10.6f}  [{PASS_LABEL[r['ts_slope_pass']]}]")
    print(f"  iv30_rv30     : {r['iv30_rv30']:>10.4f}  [{PASS_LABEL[r['iv30_rv30_pass']]}]")
    print(f"  avg_volume    : {r['avg_volume']:>12,.0f}  [{PASS_LABEL[r['avg_volume_pass']]}]")
    print(f"  expected_move : {r['expected_move']}")


if __name__ == "__main__":
    for t in TEST_TICKERS:
        r = analyze_ticker(t)
        print_result(r)
    print(f"\n{'=' * 52}\nDone.\n")
