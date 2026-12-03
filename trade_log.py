#!/usr/bin/env python3
"""
Stage 5: Trade Logger
Usage:
  python trade_log.py log           -- interactive log (TRADE or SKIP)
  python trade_log.py close TICKER  -- close an open position
  python trade_log.py view          -- print all trades
  python trade_log.py stats         -- performance statistics
"""

import csv
import os
import sys
from collections import defaultdict
from datetime import date, datetime


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trades.csv")

COLUMNS = [
    "row_id", "entry_date", "entry_time", "ticker", "company",
    "earnings_date", "earnings_timing", "signal_rating",
    "ts_slope", "iv30_rv30", "avg_volume_m", "expected_move_pct",
    "beta", "sector", "move_accuracy_pct", "kelly_tier",
    "structure", "atm_strike", "front_expiry", "back_expiry",
    "debit_per_contract", "contracts", "total_deployed", "max_loss",
    "exit_date", "exit_time", "actual_move_pct", "move_result",
    "exit_debit_per_contract", "total_exit_cost",
    "pnl_per_contract", "total_pnl", "return_pct", "outcome",
    "exit_reason", "notes", "status", "entry_type", "skip_reason",
]

MIN_STATS_TRADES = 5  # minimum closed trades for sub-breakdown stats


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def _validate_or_create_csv() -> bool:
    """Return True if CSV is ready to use. Print error and return False on column mismatch."""
    if not os.path.exists(CSV_PATH):
        return True  # will be created on first write

    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            return True  # empty file is fine

    if header != COLUMNS:
        print(f"\nERROR: {os.path.basename(CSV_PATH)} has {len(header)} columns "
              f"but Stage 5 expects {len(COLUMNS)}.")
        print(f"  Expected first 6: {', '.join(COLUMNS[:6])}")
        print(f"  Found    first 6: {', '.join(header[:6])}")
        print("  Rename or delete the existing file to proceed with Stage 5.")
        return False
    return True


def _read_rows() -> list[dict]:
    if not os.path.exists(CSV_PATH):
        return []
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write_rows(rows: list[dict]):
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _next_row_id(rows: list[dict]) -> int:
    if not rows:
        return 1
    return max(int(r.get("row_id") or 0) for r in rows) + 1


# ---------------------------------------------------------------------------
# Prompt helpers
# ---------------------------------------------------------------------------

def _p(label: str, default: str = "", required: bool = True) -> str:
    hint = f" [{default}]" if default else ""
    while True:
        val = input(f"  {label}{hint}: ").strip()
        if not val and default:
            return default
        if val or not required:
            return val
        print("    (required)")


def _p_float(label: str, default: str = "") -> float:
    while True:
        raw = _p(label, default)
        try:
            return float(raw.replace("%", "").replace("$", "").replace(",", ""))
        except ValueError:
            print("    Enter a number (e.g. 3.48 or 348.00).")


def _p_int(label: str, default: str = "") -> int:
    while True:
        raw = _p(label, default)
        try:
            return int(raw)
        except ValueError:
            print("    Enter a whole number.")


def _now() -> tuple[str, str]:
    n = datetime.now()
    return n.strftime("%Y-%m-%d"), n.strftime("%H:%M")


# ---------------------------------------------------------------------------
# cmd_log
# ---------------------------------------------------------------------------

def cmd_log():
    if not _validate_or_create_csv():
        return

    rows = _read_rows()
    row_id = _next_row_id(rows)
    today, now_time = _now()

    print(f"\n  IV CRUSHER — Log Entry  (row #{row_id})")
    print("  " + "-" * 52)

    entry_type = ""
    while entry_type not in ("TRADE", "SKIP"):
        entry_type = _p("Entry type [TRADE / SKIP]").upper()

    ticker  = _p("Ticker").upper()
    company = _p("Company name", required=False)
    earn_dt = _p("Earnings date (YYYY-MM-DD)", today)
    timing  = _p("Earnings timing [pre-market / after-hours]", "after-hours")
    rating  = _p("Signal rating [RECOMMENDED / CONSIDER / AVOID]", "AVOID").upper()

    row = {col: "" for col in COLUMNS}
    row.update({
        "row_id":          str(row_id),
        "entry_date":      today,
        "entry_time":      now_time,
        "ticker":          ticker,
        "company":         company,
        "earnings_date":   earn_dt,
        "earnings_timing": timing,
        "signal_rating":   rating,
        "entry_type":      entry_type,
    })

    if entry_type == "SKIP":
        row["skip_reason"] = _p("Skip reason")
        row["status"] = "SKIPPED"

    else:
        print()
        row["ts_slope"]          = _p("TS slope (e.g. -0.00512)", required=False)
        row["iv30_rv30"]         = _p("IV30/RV30 (e.g. 1.48)",   required=False)
        row["avg_volume_m"]      = _p("Avg volume M (e.g. 32.7)",  required=False)
        row["expected_move_pct"] = _p("Expected move % (e.g. 2.8)", required=False)
        row["beta"]              = _p("Beta (e.g. 1.25)",          required=False)
        row["sector"]            = _p("Sector",                    required=False)
        row["move_accuracy_pct"] = _p("Historical accuracy % (e.g. 62)", required=False)
        row["kelly_tier"]        = _p("Kelly tier [1/2/3/4]", "2")
        print()
        row["structure"]    = _p("Structure", "Calendar Spread")
        row["atm_strike"]   = _p("ATM strike (e.g. 395.00)",   required=False)
        row["front_expiry"] = _p("Front expiry (YYYY-MM-DD)",  required=False)
        row["back_expiry"]  = _p("Back expiry (YYYY-MM-DD)",   required=False)
        print()
        debit     = _p_float("Debit per contract $ (e.g. 348.00)")
        contracts = _p_int("Contracts", "1")
        total_dep = debit * contracts
        row.update({
            "debit_per_contract": f"{debit:.2f}",
            "contracts":          str(contracts),
            "total_deployed":     f"{total_dep:.2f}",
            "max_loss":           f"{total_dep:.2f}",
            "status":             "OPEN",
        })

    print()
    row["notes"] = _p("Notes", required=False)

    rows.append(row)
    _write_rows(rows)
    print(f"\n  Logged row #{row_id}: {ticker} — {entry_type}  [{row['status']}]")


# ---------------------------------------------------------------------------
# cmd_close
# ---------------------------------------------------------------------------

def cmd_close(ticker: str):
    if not _validate_or_create_csv():
        return

    ticker = ticker.strip().upper()
    rows   = _read_rows()

    open_rows = [
        (i, r) for i, r in enumerate(rows)
        if r.get("ticker", "").upper() == ticker
        and r.get("status") == "OPEN"
        and r.get("entry_type") == "TRADE"
    ]
    if not open_rows:
        print(f"\nERROR: No open TRADE position found for {ticker}.")
        return

    idx, entry = open_rows[-1]  # most recent if multiple

    print(f"\n  IV CRUSHER — Close Position: {ticker}  (row #{entry['row_id']})")
    print(f"  Opened {entry['entry_date']}  |  debit ${entry['debit_per_contract']}"
          f"  |  {entry['contracts']} contracts  |  {entry['signal_rating']}")
    exp_pct = entry.get("expected_move_pct", "")
    if exp_pct:
        print(f"  Expected move: {exp_pct}%")
    print("  " + "-" * 52)

    today, now_time = _now()
    exit_date   = _p("Exit date (YYYY-MM-DD)", today)
    exit_time   = _p("Exit time (HH:MM)", now_time)
    actual_move = _p("Actual move % (e.g. 1.8)", required=False)
    exit_credit = _p_float("Exit credit received per contract $ (e.g. 180.00)")
    exit_reason = _p("Exit reason [earnings / manual / stop]", "earnings")
    notes       = _p("Notes", required=False)

    try:
        entry_debit = float(entry["debit_per_contract"])
        contracts   = int(entry["contracts"])
        total_dep   = float(entry["total_deployed"])
    except (ValueError, KeyError) as e:
        print(f"\nERROR: Could not read entry data — {e}")
        return

    pnl_per     = exit_credit - entry_debit
    total_exit  = exit_credit * contracts
    total_pnl   = pnl_per * contracts
    return_pct  = (total_pnl / total_dep * 100) if total_dep else 0.0
    outcome     = "WIN" if total_pnl > 0 else "LOSS"

    move_result = ""
    if actual_move and exp_pct:
        try:
            a = float(actual_move.replace("%", ""))
            e = float(exp_pct.replace("%", ""))
            move_result = "WITHIN" if a <= e else "EXCEEDED"
        except ValueError:
            pass

    rows[idx].update({
        "exit_date":               exit_date,
        "exit_time":               exit_time,
        "actual_move_pct":         actual_move,
        "move_result":             move_result,
        "exit_debit_per_contract": f"{exit_credit:.2f}",
        "total_exit_cost":         f"{total_exit:.2f}",
        "pnl_per_contract":        f"{pnl_per:.2f}",
        "total_pnl":               f"{total_pnl:.2f}",
        "return_pct":              f"{return_pct:.1f}",
        "outcome":                 outcome,
        "exit_reason":             exit_reason,
        "notes":                   notes or entry.get("notes", ""),
        "status":                  "CLOSED",
    })

    _write_rows(rows)
    sign = "+" if total_pnl >= 0 else ""
    print(f"\n  Closed {ticker}: {outcome}  |  P&L {sign}${total_pnl:.2f}"
          f"  |  Return {sign}{return_pct:.1f}%"
          + (f"  |  Move {move_result}" if move_result else ""))


# ---------------------------------------------------------------------------
# cmd_view
# ---------------------------------------------------------------------------

def cmd_view():
    if not _validate_or_create_csv():
        return

    rows = _read_rows()
    if not rows:
        print("\nNo trades logged yet.")
        return

    status_order = {"OPEN": 0, "CLOSED": 1, "SKIPPED": 2}
    rows = sorted(rows, key=lambda r: (
        status_order.get(r.get("status", ""), 3),
        r.get("entry_date", ""),
    ))

    W = 126
    print("\n" + "=" * W)
    print(f"  IV CRUSHER TRADE LOG — {len(rows)} entr{'y' if len(rows)==1 else 'ies'}")
    print("=" * W)
    print(
        f"  {'#':<4} {'Date':<11} {'Ticker':<7} {'Type':<6} {'Status':<8} "
        f"{'Rating':<14} {'T':<2} {'Debit':>7} {'Cts':>3} "
        f"{'Deployed':>9} {'P&L':>8} {'Ret%':>6}  {'Out':<5}  {'Move':<8}  Notes"
    )
    print("-" * W)

    for r in rows:
        etype  = r.get("entry_type", "")[:5]
        status = r.get("status", "")
        rating = r.get("signal_rating", "")
        tier   = r.get("kelly_tier", "")

        debit  = r.get("debit_per_contract", "")
        d_str  = f"${float(debit):.0f}" if debit else "     -"

        total  = r.get("total_deployed", "")
        t_str  = f"${float(total):.0f}" if total else "       -"

        pnl    = r.get("total_pnl", "")
        p_str  = f"${float(pnl):+.0f}" if pnl else "      -"

        ret    = r.get("return_pct", "")
        r_str  = f"{float(ret):+.1f}%" if ret else "     -"

        outcome     = r.get("outcome", "")
        move_result = r.get("move_result", "")
        notes = (r.get("notes") or r.get("skip_reason") or "")[:32]

        print(
            f"  {r.get('row_id',''):<4} {r.get('entry_date',''):<11} "
            f"{r.get('ticker',''):<7} {etype:<6} {status:<8} "
            f"{rating:<14} {tier:<2} {d_str:>7} {r.get('contracts',''):>3} "
            f"{t_str:>9} {p_str:>8} {r_str:>6}  {outcome:<5}  {move_result:<8}  {notes}"
        )

    print("=" * W + "\n")


# ---------------------------------------------------------------------------
# cmd_stats
# ---------------------------------------------------------------------------

def cmd_stats():
    if not _validate_or_create_csv():
        return

    rows    = _read_rows()
    trades  = [r for r in rows if r.get("entry_type") == "TRADE"]
    closed  = [r for r in trades if r.get("status") == "CLOSED"]
    open_t  = [r for r in trades if r.get("status") == "OPEN"]
    skipped = [r for r in rows   if r.get("entry_type") == "SKIP"]

    W = 62
    div = "-" * W

    print("\n" + "=" * W)
    print("  IV CRUSHER — PERFORMANCE STATISTICS")
    print("=" * W)
    print(f"  Total entries : {len(rows)}")
    print(f"  Trades        : {len(trades)}  (open: {len(open_t)}, closed: {len(closed)})")
    print(f"  Skipped       : {len(skipped)}")

    if not closed:
        print(f"\n  No closed trades yet — stats unavailable.")
        print("=" * W + "\n")
        return

    # ---- Overall -----------------------------------------------------------
    wins       = [r for r in closed if r.get("outcome") == "WIN"]
    total_pnl  = sum(float(r["total_pnl"]) for r in closed if r.get("total_pnl"))
    win_rate   = len(wins) / len(closed) * 100
    sign       = "+" if total_pnl >= 0 else ""

    print(f"\n  {div}")
    print(f"  OVERALL  ({len(closed)} closed trade{'s' if len(closed)!=1 else ''})")
    print(f"  {div}")
    print(f"  Win rate   : {len(wins)}/{len(closed)} ({win_rate:.0f}%)")
    print(f"  Total P&L  : {sign}${total_pnl:.2f}")

    def _insuf(label: str, n: int):
        print(f"  {label:<24} insufficient data (need {MIN_STATS_TRADES}, have {n})")

    # ---- By Kelly tier -----------------------------------------------------
    print(f"\n  {div}")
    print(f"  BY KELLY TIER")
    print(f"  {div}")
    tier_grps: dict[str, list] = defaultdict(list)
    for r in closed:
        tier_grps[r.get("kelly_tier", "?")].append(r)
    for tier in sorted(tier_grps):
        grp = tier_grps[tier]
        if len(grp) < MIN_STATS_TRADES:
            _insuf(f"  Tier {tier}:", len(grp))
        else:
            w = sum(1 for r in grp if r.get("outcome") == "WIN")
            print(f"  Tier {tier}: {w}/{len(grp)} ({w/len(grp)*100:.0f}%)")

    # ---- By signal rating --------------------------------------------------
    print(f"\n  {div}")
    print(f"  BY SIGNAL RATING")
    print(f"  {div}")
    rating_grps: dict[str, list] = defaultdict(list)
    for r in closed:
        rating_grps[r.get("signal_rating", "?")].append(r)
    for label in ["RECOMMENDED", "CONSIDER", "AVOID"]:
        grp = rating_grps.get(label, [])
        if not grp:
            continue
        if len(grp) < MIN_STATS_TRADES:
            _insuf(f"  {label}:", len(grp))
        else:
            w = sum(1 for r in grp if r.get("outcome") == "WIN")
            print(f"  {label}: {w}/{len(grp)} ({w/len(grp)*100:.0f}%)")

    # ---- By move result ----------------------------------------------------
    print(f"\n  {div}")
    print(f"  BY ACTUAL MOVE vs EXPECTED")
    print(f"  {div}")
    within   = [r for r in closed if r.get("move_result") == "WITHIN"]
    exceeded = [r for r in closed if r.get("move_result") == "EXCEEDED"]
    for label, grp in [("WITHIN", within), ("EXCEEDED", exceeded)]:
        if not grp:
            continue
        if len(grp) < MIN_STATS_TRADES:
            _insuf(f"  {label}:", len(grp))
        else:
            w = sum(1 for r in grp if r.get("outcome") == "WIN")
            print(f"  {label}: {w}/{len(grp)} ({w/len(grp)*100:.0f}%)")
    if not within and not exceeded:
        print("  No move data recorded yet.")

    # ---- Current streak ----------------------------------------------------
    print(f"\n  {div}")
    print(f"  STREAK")
    print(f"  {div}")
    if len(closed) < 2:
        print("  insufficient data (need 2 closed trades)")
    else:
        sorted_c = sorted(closed, key=lambda r: (r.get("exit_date", ""), r.get("exit_time", "")))
        streak_type = sorted_c[-1].get("outcome", "")
        streak = 1
        for r in reversed(sorted_c[:-1]):
            if r.get("outcome") == streak_type:
                streak += 1
            else:
                break
        print(f"  Current: {streak} consecutive {streak_type}")

    # ---- Max drawdown ------------------------------------------------------
    print(f"\n  {div}")
    print(f"  MAX DRAWDOWN")
    print(f"  {div}")
    if len(closed) < MIN_STATS_TRADES:
        _insuf("", len(closed))
    else:
        sorted_c = sorted(closed, key=lambda r: (r.get("exit_date", ""), r.get("exit_time", "")))
        pnls     = [float(r.get("total_pnl") or 0) for r in sorted_c]
        peak, cum, max_dd = 0.0, 0.0, 0.0
        for p in pnls:
            cum += p
            if cum > peak:
                peak = cum
            dd = peak - cum
            if dd > max_dd:
                max_dd = dd
        print(f"  Max drawdown: -${max_dd:.2f}")

    print("\n" + "=" * W + "\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    args = sys.argv[1:]
    if not args:
        print(
            "Usage:\n"
            "  python trade_log.py log           -- log a trade or skip\n"
            "  python trade_log.py close TICKER  -- close an open position\n"
            "  python trade_log.py view           -- print all entries\n"
            "  python trade_log.py stats          -- performance statistics"
        )
        return

    cmd = args[0].lower()
    if cmd == "log":
        cmd_log()
    elif cmd == "close":
        if len(args) < 2:
            print("Usage: python trade_log.py close TICKER")
            return
        cmd_close(args[1])
    elif cmd == "view":
        cmd_view()
    elif cmd == "stats":
        cmd_stats()
    else:
        print(f"Unknown command: '{cmd}'.  Commands: log, close, view, stats")


if __name__ == "__main__":
    main()
