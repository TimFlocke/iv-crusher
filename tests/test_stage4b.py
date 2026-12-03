"""
test_stage4b.py — Test the Change 1 + Change 2 filter logic.

Scenarios:
  1. Simulate today = Friday  → Monday earnings should be actionable
  2. Simulate today = Monday  → Tuesday earnings should be actionable
  3. Simulate no qualifying setups for next_td → NO TRADES TODAY message
  4. Live --mock run (uses today's real date)

Run: python test_stage4b.py
"""

import sys
from datetime import date, timedelta
from collections import Counter

sys.path.insert(0, ".")
import daily_brief
from daily_brief import _next_trading_day, _prev_trading_day, _kelly_tier, _position_size, W

# ---------------------------------------------------------------------------
# Helper: simulate the filter pipeline on a given "today" with given data
# ---------------------------------------------------------------------------

def _run_filter(sim_today: date, all_results: list, extras_map: dict,
                label: str) -> None:
    next_td = _next_trading_day(sim_today)

    today_all  = [r for r in all_results if r.get("date") == next_td]
    candidates = [r for r in today_all
                  if r.get("rating") in ("RECOMMENDED", "CONSIDER")
                  and not r.get("error")]

    # Kelly filter
    auto_avoided = []
    trade_cards  = []
    for r in candidates:
        t         = r["ticker"]
        extra     = extras_map.get(t, {})
        tier_info = _kelly_tier(extra.get("beta"), extra.get("sector"),
                                extra.get("hist_accuracy_pct"))
        tier, kelly, reason, is_auto = tier_info
        if is_auto:
            auto_avoided.append({"ticker": t, "reason": reason})
            continue
        sizing = _position_size(tier, extra.get("debit_per_contract"), False)
        trade_cards.append((r, extra, tier_info, sizing))

    # Next entry window
    future_dates = sorted(set(
        r.get("date") for r in all_results
        if r.get("rating") in ("RECOMMENDED", "CONSIDER")
        and not r.get("error")
        and r.get("date") and r.get("date") > next_td
    ))
    next_window = _prev_trading_day(future_dates[0]) if future_dates else None

    counts = Counter(r.get("rating", "AVOID") for r in today_all)

    # ---- print results -------------------------------------------------------
    print()
    print("=" * W)
    print(f"  SCENARIO: {label}")
    print("=" * W)
    print(f"  Simulated today  : {sim_today.strftime('%A %b %d %Y')}")
    print(f"  Next trading day : {next_td.strftime('%A %b %d %Y')}")
    print(f"  Today's tickers  : {len(today_all)} total  "
          f"(REC:{counts['RECOMMENDED']}  CON:{counts['CONSIDER']}  "
          f"AVD:{counts['AVOID']})")
    print()

    if not trade_cards:
        if next_window:
            print(f"  NO TRADES TODAY  --  next entry window: "
                  f"{next_window.strftime('%A %b %d %Y')}")
        else:
            print("  NO TRADES TODAY  --  no upcoming setups found in scan")
        if auto_avoided:
            print(f"  Auto-excluded: {[x['ticker'] for x in auto_avoided]}")
    else:
        print(f"  ACTIONABLE TODAY ({len(trade_cards)} trade card(s)):")
        for r, extra, tier_info, sizing in trade_cards:
            tier = tier_info[0]
            c    = sizing.get("contracts", 0)
            dpc  = extra.get("debit_per_contract")
            dpc_s = f"${dpc:.0f}/contract" if dpc else "debit unavailable"
            print(f"    {r['ticker']:<8}  {r['rating']:<14}  "
                  f"earnings {r['date']}  {r.get('timing',''):<12}  "
                  f"Tier {tier}  {c}ct  {dpc_s}")

    if future_dates and trade_cards:
        print(f"  Next entry window (future): "
              f"{next_window.strftime('%A %b %d %Y') if next_window else 'N/A'}")

    not_actionable = [r for r in all_results if r.get("date") != next_td
                      and r.get("rating") in ("RECOMMENDED", "CONSIDER")]
    if not_actionable:
        print()
        print(f"  Excluded (wrong date — {len(not_actionable)} ticker(s)):")
        for r in not_actionable:
            print(f"    {r['ticker']:<8}  earnings {r['date']}  "
                  f"{r.get('timing','')}  -- NOT actionable today")

    print("=" * W)


# ---------------------------------------------------------------------------
# Common extras map (shared across scenarios)
# ---------------------------------------------------------------------------

_EXTRAS = {
    "MSFT": {"beta": 0.91, "sector": "Technology",
             "hist_accuracy_pct": 0.75, "debit_per_contract": 348.00},
    "META": {"beta": 1.22, "sector": "Communication Services",
             "hist_accuracy_pct": 0.625, "debit_per_contract": 810.00},
    "AMZN": {"beta": 1.18, "sector": "Consumer Cyclical",
             "hist_accuracy_pct": 0.625, "debit_per_contract": 475.00},
    "QCOM": {"beta": 1.35, "sector": "Semiconductors",
             "hist_accuracy_pct": 0.50,  "debit_per_contract": 285.00},
    "GOOGL":{"beta": 1.05, "sector": "Communication Services",
             "hist_accuracy_pct": 0.60,  "debit_per_contract": 320.00},
    "MRNA": {"beta": 1.72, "sector": "Biotechnology",
             "hist_accuracy_pct": 0.25,  "debit_per_contract": 120.00},
    "AAPL": {"beta": 1.20, "sector": "Technology",
             "hist_accuracy_pct": 0.50,  "debit_per_contract": 280.00},
}


def _make_result(ticker, company, earn_date, timing, rating="RECOMMENDED"):
    return {
        "ticker": ticker, "company": company,
        "date": earn_date, "timing": timing,
        "rating": rating, "error": None,
        "ts_slope_0_45": -0.00512, "ts_slope_pass": True,
        "iv30_rv30": 1.42, "iv30_rv30_pass": True,
        "avg_volume": 25_000_000, "avg_volume_pass": True,
        "expected_move": "3.2%",
    }


# ---------------------------------------------------------------------------
# Scenario 1: today = Friday
# ---------------------------------------------------------------------------

def scenario_friday():
    # Find the next Friday on or after today
    today = date.today()
    days_ahead = (4 - today.weekday()) % 7   # 4 = Friday
    if days_ahead == 0:
        days_ahead = 0
    sim_friday = today + timedelta(days=days_ahead)

    next_mon = _next_trading_day(sim_friday)  # should be Monday (or later if holiday)

    all_results = [
        _make_result("MSFT",  "Microsoft",       next_mon, "after-hours"),
        _make_result("META",  "Meta Platforms",  next_mon, "pre-market",  "CONSIDER"),
        _make_result("AMZN",  "Amazon",          _next_trading_day(next_mon), "after-hours"),
        _make_result("GOOGL", "Alphabet",        _next_trading_day(next_mon), "after-hours", "CONSIDER"),
    ]
    _run_filter(sim_friday, all_results, _EXTRAS,
                f"TODAY = FRIDAY ({sim_friday})  →  next_td should be Monday")


# ---------------------------------------------------------------------------
# Scenario 2: today = Monday
# ---------------------------------------------------------------------------

def scenario_monday():
    today = date.today()
    days_ahead = (0 - today.weekday()) % 7   # 0 = Monday
    sim_monday = today + timedelta(days=days_ahead)

    next_tue = _next_trading_day(sim_monday)  # should be Tuesday (or later if holiday)

    all_results = [
        _make_result("MSFT",  "Microsoft",   next_tue, "after-hours"),
        _make_result("QCOM",  "QUALCOMM",    next_tue, "pre-market",  "CONSIDER"),
        _make_result("AMZN",  "Amazon",      _next_trading_day(next_tue), "after-hours"),
        _make_result("MRNA",  "Moderna",     _next_trading_day(next_tue), "after-hours", "CONSIDER"),
    ]
    _run_filter(sim_monday, all_results, _EXTRAS,
                f"TODAY = MONDAY ({sim_monday})  →  next_td should be Tuesday")


# ---------------------------------------------------------------------------
# Scenario 3: no qualifying setups for next_td
# ---------------------------------------------------------------------------

def scenario_no_trades():
    today  = date.today()
    next_td = _next_trading_day(today)
    day_d2  = _next_trading_day(next_td)
    day_d3  = _next_trading_day(day_d2)

    # next_td has only AVOID; qualifying setups are on day_d2 and day_d3
    all_results = [
        _make_result("AAPL",  "Apple",    next_td, "after-hours", "AVOID"),
        _make_result("MSFT",  "Microsoft", day_d2, "after-hours"),
        _make_result("META",  "Meta",      day_d3, "after-hours", "CONSIDER"),
    ]
    _run_filter(today, all_results, _EXTRAS,
                f"NO QUALIFYING SETUPS for next_td ({next_td})  →  NO TRADES TODAY")


# ---------------------------------------------------------------------------
# Scenario 4: live --mock run
# ---------------------------------------------------------------------------

def scenario_live_mock():
    print()
    print("=" * W)
    print("  SCENARIO 4: LIVE --mock RUN  (today's real date)")
    print("=" * W)
    print()
    daily_brief._mock_main()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("\n" + "=" * W)
    print("  IV CRUSHER  --  Stage 4b: Filter Logic Tests")
    print("=" * W)

    scenario_friday()
    scenario_monday()
    scenario_no_trades()
    scenario_live_mock()
