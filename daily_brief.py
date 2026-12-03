"""
daily_brief.py -- Stage 4: Morning printout script.

Usage:
    python daily_brief.py

Produces a structured terminal summary of today's and tomorrow's
qualified earnings-volatility calendar spread candidates.
"""

import csv
import io
import json
import math
import os
import smtplib
import sys
import time
from datetime import datetime, date, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import numpy as np
import yfinance as yf
from yfinance.exceptions import YFRateLimitError

from batch_scanner import run_batch_scan, apply_sanity_filter
from earnings_calendar import get_upcoming_earnings

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

ACCOUNT_SIZE      = 20_000.0
KELLY_PCT         = {1: 0.08, 2: 0.06, 3: 0.04, 4: 0.02}
HIST_COUNT        = 8          # past earnings events to analyse
MAX_EXTRA_WORKERS = 4
TRADES_CSV        = "trades.csv"
W                 = 60         # divider width
LW                = 15         # label column width
EMAIL_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "email_config.json")

# ---------------------------------------------------------------------------
# EST clock
# ---------------------------------------------------------------------------

try:
    from zoneinfo import ZoneInfo as _ZI
    _EASTERN = _ZI("America/New_York")
    def _now_est() -> datetime:
        return datetime.now(tz=_EASTERN).replace(tzinfo=None)
except Exception:
    def _now_est() -> datetime:           # fallback: approximate EDT/EST
        utc = datetime.utcnow()
        off = 4 if 3 < utc.month < 11 else 5
        return utc - timedelta(hours=off)


def _market_status(t: datetime) -> str:
    h, m = t.hour, t.minute
    mins = h * 60 + m
    if 240 <= mins < 570:   return "PRE-MARKET"   # 04:00-09:30
    if 570 <= mins < 960:   return "OPEN"          # 09:30-16:00
    return "CLOSED"


# ---------------------------------------------------------------------------
# Email helpers
# ---------------------------------------------------------------------------

def _load_email_config() -> dict:
    if not os.path.exists(EMAIL_CONFIG_PATH):
        raise FileNotFoundError(
            "email_config.json not found in IV_Crusher folder. "
            "See SYSTEM_DOCS.md Section 12 for setup instructions."
        )
    with open(EMAIL_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    required = {"sender_email", "sender_password", "recipients",
                "smtp_server", "smtp_port"}
    missing = required - set(cfg)
    if missing:
        raise ValueError(f"email_config.json is missing keys: {missing}")
    if not cfg["recipients"]:
        raise ValueError("email_config.json: recipients list is empty")
    return cfg


class _Tee:
    """Mirror every write to both the original stdout and a StringIO buffer."""
    def __init__(self, buf: io.StringIO):
        self.original = sys.__stdout__
        self.buf = buf

    def write(self, s: str) -> int:
        self.original.write(s)
        return self.buf.write(s)

    def flush(self) -> None:
        self.original.flush()


def _send_email(subject: str, body: str, config: dict) -> None:
    msg = MIMEMultipart()
    msg["From"]    = config["sender_email"]
    msg["To"]      = ", ".join(config["recipients"])
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    password = config["sender_password"].replace(" ", "")
    with smtplib.SMTP(config["smtp_server"], int(config["smtp_port"])) as server:
        server.starttls()
        server.login(config["sender_email"], password)
        server.sendmail(config["sender_email"], config["recipients"],
                        msg.as_string())


# ---------------------------------------------------------------------------
# NYSE trading-day helpers  (Change 2)
# ---------------------------------------------------------------------------

def _nyse_schedule(start: date, end: date):
    """Return a pandas_market_calendars schedule DataFrame for NYSE."""
    try:
        import pandas_market_calendars as mcal
    except ImportError:
        import subprocess as _sp
        _sp.check_call([sys.executable, "-m", "pip", "install",
                        "pandas_market_calendars", "-q"])
        import pandas_market_calendars as mcal
    return mcal.get_calendar("NYSE").schedule(
        start_date=start.strftime("%Y-%m-%d"),
        end_date=end.strftime("%Y-%m-%d"),
    )


def _next_trading_day(from_date: date) -> date:
    """Return the next NYSE trading day after from_date (handles weekends + holidays)."""
    sched = _nyse_schedule(from_date + timedelta(days=1),
                           from_date + timedelta(days=14))
    if not sched.empty:
        return sched.index[0].date()
    # Fallback: skip weekends only
    d = from_date + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _prev_trading_day(before_date: date) -> date:
    """Return the NYSE trading day immediately before before_date."""
    sched = _nyse_schedule(before_date - timedelta(days=10),
                           before_date - timedelta(days=1))
    if not sched.empty:
        return sched.index[-1].date()
    # Fallback: skip weekends only
    d = before_date - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


# ---------------------------------------------------------------------------
# yfinance retry helper
# ---------------------------------------------------------------------------

def _yf_retry(fn, retries: int = 2, base_wait: float = 6.0):
    for attempt in range(retries + 1):
        try:
            return fn()
        except YFRateLimitError:
            if attempt == retries:
                raise
            time.sleep(base_wait * (2 ** attempt))


def _calendar_debit(back_bid, back_ask, front_bid, front_ask) -> float | None:
    """Per-share calendar debit from mids, rounded to cents:
        (back_bid + back_ask)/2 - (front_bid + front_ask)/2

    Returns None (shown as "unavailable", no sizing) if any of the four quotes
    is missing (None, NaN, or non-positive) or the result is <= 0.
    """
    try:
        bb, ba = float(back_bid), float(back_ask)
        fb, fa = float(front_bid), float(front_ask)
    except (TypeError, ValueError):
        return None
    if any(math.isnan(q) or q <= 0 for q in (bb, ba, fb, fa)):
        return None
    debit = round((bb + ba) / 2 - (fb + fa) / 2, 2)
    return debit if debit > 0 else None


# ---------------------------------------------------------------------------
# Extra data fetch
# ---------------------------------------------------------------------------

def _fetch_extra(ticker_str: str, earnings_date: date,
                 iv30_rv30: float | None) -> dict:
    """
    Returns a dict with:
        beta, sector,
        hist_accuracy  (int 0-8, count within expected),
        hist_accuracy_pct (float 0-1),
        hist_avg_move  (float, mean |pct|),
        hist_more_less (str "MORE" or "LESS"),
        atm_strike, front_expiry, back_expiry,
        debit_per_share, debit_per_contract,
        errors (list of str)
    """
    out = {
        "beta": None, "sector": None,
        "hist_accuracy": None, "hist_accuracy_pct": None,
        "hist_avg_move": None, "hist_more_less": None,
        "atm_strike": None,
        "front_expiry": None, "back_expiry": None,
        "debit_per_share": None, "debit_per_contract": None,
        "errors": [],
    }

    try:
        stock = yf.Ticker(ticker_str)

        # ---- beta & sector -------------------------------------------------
        try:
            info = _yf_retry(lambda: stock.info)
            out["beta"]   = info.get("beta")
            out["sector"] = info.get("sector") or info.get("industryDisp")
        except Exception as e:
            out["errors"].append(f"info: {e}")

        # ---- historical earnings accuracy ----------------------------------
        try:
            hist_2y = _yf_retry(lambda: stock.history(period="2y"))
            earn_df = _yf_retry(lambda: stock.get_earnings_dates(limit=20))

            if earn_df is not None and not earn_df.empty and not hist_2y.empty:
                today = date.today()

                # Collect past dates that have a reported EPS
                import pandas as pd
                past_dates = []
                for ts in earn_df.index:
                    d = ts.date() if hasattr(ts, "date") else pd.Timestamp(ts).date()
                    rep = earn_df.loc[ts, "Reported EPS"]
                    if d < today and not (hasattr(rep, '__class__') and
                                          str(type(rep)) == "<class 'float'>" and
                                          math.isnan(rep)):
                        past_dates.append(d)
                past_dates = sorted(set(past_dates), reverse=True)[:HIST_COUNT]

                # Normalise history index to date objects
                hist_dates = np.array([
                    ts.date() if hasattr(ts, "date") else ts.to_pydatetime().date()
                    for ts in hist_2y.index
                ])

                # front-month IV as proxy for IV30 (for expected-move calc)
                front_iv = None
                try:
                    all_exp = list(stock.options)
                    for exp_str in all_exp:
                        exp_d = datetime.strptime(exp_str, "%Y-%m-%d").date()
                        if exp_d > today:
                            chain = stock.option_chain(exp_str)
                            if not chain.calls.empty:
                                price_1d = stock.history(period="1d")
                                if not price_1d.empty:
                                    price = float(price_1d["Close"].iloc[-1])
                                    idx = (chain.calls["strike"] - price).abs().idxmin()
                                    front_iv = float(chain.calls.loc[idx, "impliedVolatility"])
                            break
                except Exception:
                    pass

                # Use iv30_rv30 * 0.25 as crude IV30 fallback
                # (rv30 is typically ~20-25% for large caps)
                if front_iv is None and iv30_rv30 is not None:
                    front_iv = iv30_rv30 * 0.22  # rough approximation

                expected_daily = (0.85 * front_iv * math.sqrt(1 / 252)
                                  if front_iv else None)

                moves = []
                within_count = 0
                for ed in past_dates:
                    before_mask = hist_dates < ed
                    on_after_mask = hist_dates >= ed

                    # earnings day close
                    ed_mask = hist_dates == ed
                    next_mask = hist_dates > ed

                    if not ed_mask.any() and not before_mask.any():
                        continue
                    if ed_mask.any():
                        close_val = float(hist_2y["Close"].values[ed_mask][-1])
                    else:
                        close_val = float(hist_2y["Close"].values[before_mask][-1])

                    if not next_mask.any():
                        continue
                    open_val = float(hist_2y["Open"].values[next_mask][0])

                    pct = (open_val - close_val) / close_val
                    moves.append(pct)
                    if expected_daily is not None and abs(pct) <= expected_daily:
                        within_count += 1

                if moves:
                    out["hist_accuracy"]     = within_count
                    out["hist_accuracy_pct"] = within_count / len(moves)
                    out["hist_avg_move"]     = float(np.mean(np.abs(moves)))
                    out["hist_more_less"]    = (
                        "LESS" if out["hist_accuracy_pct"] >= 0.5 else "MORE"
                    )
        except Exception as e:
            out["errors"].append(f"hist: {e}")

        # ---- options chain: front & back expiry ----------------------------
        try:
            all_exp = list(stock.options)
            price_1d = _yf_retry(lambda: stock.history(period="1d"))
            if price_1d.empty:
                raise ValueError("No price data")
            price = float(price_1d["Close"].iloc[-1])

            # Front: first expiry strictly after earnings date
            front_str = None
            for exp_str in sorted(all_exp):
                exp_d = datetime.strptime(exp_str, "%Y-%m-%d").date()
                if exp_d > earnings_date:
                    front_str = exp_str
                    break

            if front_str is None:
                raise ValueError("No front-month expiry found after earnings date")

            front_dt = datetime.strptime(front_str, "%Y-%m-%d").date()

            # Back: nearest expiry ~30 days after front
            back_str = None
            target_back = front_dt + timedelta(days=30)
            remaining = [e for e in sorted(all_exp)
                         if datetime.strptime(e, "%Y-%m-%d").date() > front_dt]
            if remaining:
                back_str = min(remaining,
                               key=lambda x: abs(
                                   (datetime.strptime(x, "%Y-%m-%d").date()
                                    - target_back).days))

            if back_str is None:
                raise ValueError("No back-month expiry found")

            out["front_expiry"] = front_str
            out["back_expiry"]  = back_str

            # ATM strike from front month
            front_chain = _yf_retry(lambda: stock.option_chain(front_str))
            if not front_chain.calls.empty:
                f_idx = (front_chain.calls["strike"] - price).abs().idxmin()
                out["atm_strike"] = float(front_chain.calls.loc[f_idx, "strike"])
                front_call_bid    = front_chain.calls.loc[f_idx, "bid"]
                front_call_ask    = front_chain.calls.loc[f_idx, "ask"]

                # Back month: the SAME strike as the front leg (true calendar)
                back_chain = _yf_retry(lambda: stock.option_chain(back_str))
                same = back_chain.calls[
                    (back_chain.calls["strike"] - out["atm_strike"]).abs() < 1e-6]
                if same.empty:
                    out["errors"].append(
                        f"debit: no back-month call at strike "
                        f"{out['atm_strike']:g} (exp {back_str})")
                else:
                    b_idx = same.index[0]
                    back_call_bid = back_chain.calls.loc[b_idx, "bid"]
                    back_call_ask = back_chain.calls.loc[b_idx, "ask"]

                    # Debit from mids: back call mid - front call mid.
                    dps = _calendar_debit(back_call_bid, back_call_ask,
                                          front_call_bid, front_call_ask)
                    if dps is None:
                        out["errors"].append(
                            "debit: missing quote or non-positive debit")
                    else:
                        out["debit_per_share"]    = dps
                        out["debit_per_contract"] = round(dps * 100, 2)

        except Exception as e:
            out["errors"].append(f"options: {e}")

    except Exception as e:
        out["errors"].append(f"general: {e}")

    return out


# ---------------------------------------------------------------------------
# Kelly tier
# ---------------------------------------------------------------------------

def _kelly_tier(beta, sector: str | None,
                accuracy_pct: float | None) -> tuple:
    """
    Returns (tier: int, kelly_pct: float, reason: str, auto_avoid: bool).
    auto_avoid=True means exclude this ticker with an explanation.
    """
    s = (sector or "").lower()
    b = beta if beta is not None else 1.0     # default to neutral
    a = accuracy_pct                           # None if unavailable

    # ---- automatic exclusions (check in order) ----------------------------
    biotech_hi = (any(kw in s for kw in ("biotech", "healthcare")) and b > 1.5)
    energy_sec  = "energy" in s
    beta_hi     = b > 2.5
    acc_low     = a is not None and a < 0.25

    if biotech_hi:
        return (4, 0.02, "biotech/healthcare with high beta", True)
    if energy_sec:
        return (4, 0.02, "energy sector", True)
    if beta_hi:
        return (4, 0.02, f"beta {b:.2f} > 2.5", True)
    if acc_low:
        pct = f"{a*100:.0f}%" if a is not None else "N/A"
        return (4, 0.02, f"historical accuracy {pct} < 25%", True)

    # ---- Semiconductor: always Tier 3 ------------------------------------
    if "semiconductor" in s:
        return (3, 0.04, "semiconductor sector", False)

    # ---- Tier 1 ----------------------------------------------------------
    tier1_cond = (
        (b < 0.8 and a is not None and a >= 0.65) or
        (a is not None and a >= 0.75)
    )
    if tier1_cond:
        return (1, 0.08, "low beta or very high move accuracy", False)

    # ---- Tier 3 ----------------------------------------------------------
    tier3_cond = (
        (1.3 <= b <= 2.0) or
        (a is not None and 0.30 <= a < 0.50)
    )
    if tier3_cond:
        return (3, 0.04, "higher beta or moderate accuracy", False)

    # ---- Tier 4 (tradeable) ---------------------------------------------
    tier4_cond = (
        (2.0 < b <= 2.5) or
        (a is not None and a < 0.30)
    )
    if tier4_cond:
        return (4, 0.02, "high beta or low accuracy", False)

    # ---- Tier 2 (default) -----------------------------------------------
    return (2, 0.06, "moderate beta and accuracy", False)


# ---------------------------------------------------------------------------
# Position sizing
# ---------------------------------------------------------------------------

def _position_size(tier: int, debit_per_contract: float | None,
                   auto_avoid: bool) -> dict:
    """
    Returns dict with contracts, max_deployed, total_deployed,
    max_loss, debit_too_high, min_account_needed.
    """
    kelly = KELLY_PCT[tier]
    max_deployed = ACCOUNT_SIZE * kelly

    if auto_avoid or debit_per_contract is None or debit_per_contract <= 0:
        return {
            "kelly": kelly, "max_deployed": max_deployed,
            "contracts": 0, "total_deployed": 0.0,
            "max_loss": 0.0, "debit_too_high": False,
            "min_account_needed": None,
        }

    contracts = math.floor(max_deployed / debit_per_contract)
    debit_too_high = contracts == 0
    min_account = (
        round(debit_per_contract / kelly, 2) if debit_too_high else None
    )
    total_deployed = contracts * debit_per_contract
    return {
        "kelly": kelly, "max_deployed": max_deployed,
        "contracts": contracts,
        "total_deployed": total_deployed,
        "max_loss": total_deployed,
        "debit_too_high": debit_too_high,
        "min_account_needed": min_account,
    }


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def _div(char: str = "=") -> None:
    print(char * W)

def _lbl(label: str, value: str) -> None:
    print(f"  {label:<{LW}}: {value}")

def _section(title: str) -> None:
    _div("=")
    print(f"  {title}")
    _div("=")

def _days_label(exp_str: str) -> str:
    exp_d = datetime.strptime(exp_str, "%Y-%m-%d").date()
    n = (exp_d - date.today()).days
    return f"{exp_str}  ({n}d)"

def _beta_label(b) -> str:
    if b is None: return "N/A"
    if b < 0.8:   return f"{b:.2f}  LOW"
    if b < 1.3:   return f"{b:.2f}  MEDIUM"
    if b < 2.0:   return f"{b:.2f}  HIGH"
    return f"{b:.2f}  VERY HIGH"


# ---------------------------------------------------------------------------
# Section 1: Header
# ---------------------------------------------------------------------------

def _print_sanity_filtered(results: list) -> None:
    """List tickers downgraded to AVOID by the sanity filter, with reasons."""
    flagged = [r for r in results if r.get("avoid_reason")]
    if not flagged:
        return
    print()
    print("  Sanity-filtered to AVOID (price / expected move / option quotes):")
    _div("-")
    for r in flagged:
        print(f"    {r['ticker']:<8}: {r['avoid_reason']}  "
              f"(was {r.get('rating_before_sanity')})")


def _print_header(results: list, auto_avoided: list, now: datetime) -> None:
    from collections import Counter
    counts = Counter(r.get("rating", "AVOID") for r in results)

    _section(f"IV CRUSHER -- MORNING BRIEF  "
             f"{now.strftime('%A %b %d %Y')}")
    print()
    _lbl("Date",          now.strftime("%A %b %d %Y"))
    _lbl("Time",          now.strftime("%I:%M %p") + " EST")
    _lbl("Market Status", _market_status(now))
    print()
    _lbl("Tickers Scanned", str(len(results) + len(auto_avoided)))
    _lbl("RECOMMENDED",     str(counts["RECOMMENDED"]))
    _lbl("CONSIDER",        str(counts["CONSIDER"]))
    _lbl("AVOID",           str(counts["AVOID"]))
    _lbl("Auto-excluded",   str(len(auto_avoided)))

    if auto_avoided:
        print()
        print("  Auto-excluded tickers (Kelly Tier 4 rules):")
        _div("-")
        for item in auto_avoided:
            print(f"    {item['ticker']:<8}: {item['reason']}")
    _print_sanity_filtered(results)
    print()


# ---------------------------------------------------------------------------
# Section 2: Trade cards
# ---------------------------------------------------------------------------

def _print_trade_card(n: int, r: dict, extra: dict, tier_info: tuple,
                      sizing: dict, now: datetime) -> None:
    tier, kelly, tier_reason, auto_avoid = tier_info
    today = date.today()

    print()
    _div("=")
    rating = r.get("rating", "AVOID")
    print(f"  TRADE CARD #{n}  --  {rating}")
    _div("-")

    _lbl("Ticker",     r.get("ticker", "?"))
    _lbl("Company",    (r.get("company") or "")[:42])
    _lbl("Rating",     rating)
    _lbl("Kelly Tier", f"{tier}  --  {kelly*100:.0f}% Kelly  --  {tier_reason}")
    print()

    # RISK PROFILE
    _div("-")
    print("  RISK PROFILE")
    _div("-")
    _lbl("Beta",         _beta_label(extra.get("beta")))
    _lbl("Sector",       extra.get("sector") or "unavailable")

    ha  = extra.get("hist_accuracy")
    hap = extra.get("hist_accuracy_pct")
    if ha is not None and hap is not None:
        _lbl("Move accuracy",
             f"{ha}/{HIST_COUNT} earnings stayed within expected "
             f"({hap*100:.1f}%)")
    else:
        _lbl("Move accuracy", "unavailable")

    ham = extra.get("hist_avg_move")
    hml = extra.get("hist_more_less") or "unknown"
    if ham is not None:
        _lbl("Hist avg move",
             f"{ham*100:.1f}%  (typically moves {hml} than expected)")
    else:
        _lbl("Hist avg move", "unavailable")
    print()

    # EARNINGS INFO
    _div("-")
    print("  EARNINGS INFO")
    _div("-")
    earn_date = r.get("date")
    earn_str  = earn_date.strftime("%A %b %d %Y") if earn_date else "N/A"
    _lbl("Date",          earn_str)
    _lbl("Timing",        r.get("timing") or "unknown")
    _lbl("Expected move", r.get("expected_move") or "unavailable")
    _lbl("Signal rating", rating)
    print()

    # SIGNAL SUMMARY
    _div("-")
    print("  SIGNAL SUMMARY")
    _div("-")
    slope = r.get("ts_slope_0_45")
    ivrv  = r.get("iv30_rv30")
    avgv  = r.get("avg_volume")
    _lbl("TS Slope",
         f"{slope:.6f}  {'PASS' if r.get('ts_slope_pass') else 'FAIL'}"
         f"  (threshold <= -0.00406)"
         if slope is not None else "unavailable")
    _lbl("IV30/RV30",
         f"{ivrv:.4f}  {'PASS' if r.get('iv30_rv30_pass') else 'FAIL'}"
         f"  (threshold >= 1.25)"
         if ivrv is not None else "unavailable")
    _lbl("Avg Volume",
         f"{avgv/1e6:.1f}M  {'PASS' if r.get('avg_volume_pass') else 'FAIL'}"
         f"  (threshold >= 1.5M)"
         if avgv is not None else "unavailable")
    print()

    # TRADE STRUCTURE
    _div("-")
    print("  TRADE STRUCTURE")
    _div("-")
    _lbl("Structure", "Calendar Spread (calls)")

    atm = extra.get("atm_strike")
    _lbl("ATM Strike",   f"${atm:.2f}" if atm is not None else "unavailable")

    front = extra.get("front_expiry")
    back  = extra.get("back_expiry")
    _lbl("Front Expiry", _days_label(front) if front else "unavailable")
    _lbl("Back Expiry",  _days_label(back)  if back  else "unavailable")

    dps = extra.get("debit_per_share")
    dpc = extra.get("debit_per_contract")
    if dps is not None and dpc is not None:
        _lbl("Est. Debit",
             f"${dps:.2f} per share / ${dpc:.2f} per contract")
        print(f"  {'':<{LW}}  Debit estimated from mids -- verify in "
              f"thinkorswim before entering.")
    else:
        _lbl("Est. Debit", "unavailable")
    print()

    # POSITION SIZING
    _div("-")
    print("  POSITION SIZING")
    _div("-")
    _lbl("Account Size",  f"${ACCOUNT_SIZE:,.2f}")
    _lbl("Kelly Tier",
         f"{tier}  --  {kelly*100:.0f}% = "
         f"${sizing['max_deployed']:,.2f} max deployed")

    if sizing["debit_too_high"]:
        _lbl("Contracts",
             f"0  --  DEBIT TOO HIGH FOR ACCOUNT SIZE")
        if sizing["min_account_needed"]:
            _lbl("Min account",
                 f"${sizing['min_account_needed']:,.2f} needed for 1 contract")
    elif sizing["contracts"] == 0:
        _lbl("Contracts", "0  (insufficient data for sizing)")
    else:
        c   = sizing["contracts"]
        td  = sizing["total_deployed"]
        ml  = sizing["max_loss"]
        ml_pct = ml / ACCOUNT_SIZE * 100
        _lbl("Contracts",
             f"{c}  ({c} x ${dpc:.2f} = ${td:,.2f} deployed)")
        _lbl("Max Loss",
             f"${ml:,.2f}  ({ml_pct:.1f}% of account)")
    print()

    # ENTRY / EXIT
    _div("-")
    print("  ENTRY / EXIT")
    _div("-")
    _lbl("Entry Window",
         f"{today.strftime('%A %b %d %Y')} by 3:45 PM EST")
    _lbl("Exit Window",
         f"{earn_str} at 9:45 AM EST")
    _lbl("Hold Time",    "~18 hours")
    print()

    # ACTION
    _div("-")
    print("  ACTION")
    _div("-")
    c   = sizing.get("contracts", 0)
    td  = sizing.get("total_deployed", 0.0)
    atm_s = f"${atm:.2f}" if atm else "???"
    f_d = front or "???"
    b_d = back  or "???"
    t   = r.get("ticker", "???")
    if c > 0 and atm and front and back and dpc:
        print(f"  BUY  {c}x  {t} {b_d} {atm_s} Call")
        print(f"  SELL {c}x  {t} {f_d} {atm_s} Call")
        print(f"  {'Net Debit':<{LW}}: ~${td:,.2f} total")
    else:
        print("  Unable to generate action line (missing options data)")
    _div("=")


# ---------------------------------------------------------------------------
# Section 3: Positions to close
# ---------------------------------------------------------------------------

def _print_positions_to_close() -> None:
    if not os.path.exists(TRADES_CSV):
        return

    today     = date.today()
    yesterday = today - timedelta(days=1)

    to_close = []
    try:
        with open(TRADES_CSV, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                status  = row.get("status", "").strip().upper()
                timing  = row.get("timing", "").strip().lower()
                try:
                    entry_d = datetime.strptime(
                        row.get("date", ""), "%Y-%m-%d").date()
                except ValueError:
                    continue
                if (status == "OPEN"
                        and timing == "after-hours"
                        and entry_d <= yesterday):
                    to_close.append(row)
    except Exception:
        return

    if not to_close:
        return

    print()
    _section("POSITIONS TO CLOSE THIS MORNING")
    print()
    for row in to_close:
        t       = row.get("ticker", "?")
        entered = row.get("date", "?")
        etime   = row.get("entry_time", "?")
        c       = row.get("contracts", "?")
        debit   = row.get("debit", "?")
        front   = row.get("front_expiry", "?")
        back    = row.get("back_expiry", "?")
        strike  = row.get("strike", "?")

        _div("-")
        print(f"  CLOSE THIS MORNING: {t}")
        _div("-")
        _lbl("Entered",        f"{entered} at {etime}")
        _lbl("Contracts",      str(c))
        _lbl("Original debit", f"${debit}")
        _lbl("Exit by",        f"9:45 AM EST today")
        print(f"  {'Action':<{LW}}:")
        print(f"    BUY  {c}x  {t} {front} ${strike} Call")
        print(f"    SELL {c}x  {t} {back}  ${strike} Call")
        _div("-")
    print()


# ---------------------------------------------------------------------------
# Section 4: Footer
# ---------------------------------------------------------------------------

def _print_footer() -> None:
    print()
    _section("REMINDERS")
    print()
    print("  > Exit all after-hours earnings positions by 9:45 AM EST")
    print("  > Enter today's qualified trades by 3:45 PM EST")
    print("  > Log all trades in trade_log.py after execution")
    print("  > Next scan recommended: tomorrow morning before market open")
    print()
    _div("=")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    now   = _now_est()
    today = date.today()

    print()
    _div("=")
    print("  IV CRUSHER  --  Fetching earnings calendar and running scan...")
    _div("=")
    print()

    # ---- run the full 5-day batch scan ------------------------------------
    all_results = run_batch_scan()

    # ---- next trading day (weekends + NYSE holidays handled) --------------
    next_td = _next_trading_day(today)

    if not all_results:
        _div("=")
        print("  NO QUALIFIED SETUPS")
        print(f"  Date: {now.strftime('%A %b %d %Y')}")
        print("  No tickers returned by batch scanner.")
        _div("=")
        return

    # ---- Change 1: filter to today's actionable setups only ---------------
    # Actionable = earnings on the next trading day (any timing: after-hours
    # or pre-market both require entry today before 3:45 PM EST).
    today_all  = [r for r in all_results if r.get("date") == next_td]
    candidates = [r for r in today_all
                  if r.get("rating") in ("RECOMMENDED", "CONSIDER")
                  and not r.get("error")]

    def _find_next_window() -> date | None:
        """Entry date for the next qualifying future earnings.

        Falls back to a full 5-day calendar fetch because the main scan
        only fetches next_td tickers (days_ahead=1) and has no future data.
        """
        print()
        print("  [daily_brief] Scanning ahead for next entry window "
              "(days_ahead=5)...")
        extended = get_upcoming_earnings(days_ahead=5)
        future_dates = sorted(set(
            e["date"] for e in extended
            if e["date"] > next_td
        ))
        return _prev_trading_day(future_dates[0]) if future_dates else None

    if not candidates:
        nw = _find_next_window()
        _div("=")
        if nw:
            print(f"  NO TRADES TODAY  --  next entry window: "
                  f"{nw.strftime('%A %b %d %Y')}")
        else:
            print("  NO TRADES TODAY  --  no upcoming setups found in scan")
        print(f"  Date            : {now.strftime('%A %b %d %Y')}")
        print(f"  Next trading day: {next_td.strftime('%A %b %d %Y')}")
        _print_sanity_filtered(today_all)
        _div("=")
        _print_positions_to_close()
        _print_footer()
        return

    # ---- fetch extra data for each candidate (parallel) ------------------
    print()
    print(f"  Fetching extra data for {len(candidates)} candidate(s)  "
          f"[earnings: {next_td.strftime('%a %b %d')}]...")
    print()

    extras: dict[str, dict] = {}

    def _fetch_worker(r):
        t = r["ticker"]
        extra = _fetch_extra(t, r.get("date", today),
                             r.get("iv30_rv30"))
        print(f"  Extra data: {t:<8}  "
              + ("OK" if not extra["errors"]
                 else "PARTIAL: " + "; ".join(extra["errors"][:2])))
        return t, extra

    with ThreadPoolExecutor(max_workers=MAX_EXTRA_WORKERS) as pool:
        futs = {pool.submit(_fetch_worker, r): r for r in candidates}
        for fut in as_completed(futs):
            try:
                t, extra = fut.result()
                extras[t] = extra
            except Exception as exc:
                r = futs[fut]
                extras[r["ticker"]] = {k: None for k in (
                    "beta", "sector", "hist_accuracy", "hist_accuracy_pct",
                    "hist_avg_move", "hist_more_less", "atm_strike",
                    "front_expiry", "back_expiry",
                    "debit_per_share", "debit_per_contract",
                    "errors")}
                extras[r["ticker"]]["errors"] = [str(exc)]

    # ---- apply Kelly tier + position sizing; split auto-avoided ----------
    auto_avoided   = []
    trade_cards    = []

    for r in candidates:
        t     = r["ticker"]
        extra = extras.get(t, {})
        tier_info = _kelly_tier(
            extra.get("beta"),
            extra.get("sector"),
            extra.get("hist_accuracy_pct"),
        )
        tier, kelly, tier_reason, is_auto_avoid = tier_info

        if is_auto_avoid:
            auto_avoided.append({
                "ticker": t,
                "reason": tier_reason,
                "rating": r.get("rating"),
            })
            continue

        sizing = _position_size(tier, extra.get("debit_per_contract"),
                                False)
        trade_cards.append((r, extra, tier_info, sizing))

    # ---- sort trade cards: rating group, then tier, then iv30_rv30 desc --
    _RATING_ORDER = {"RECOMMENDED": 0, "CONSIDER": 1}
    trade_cards.sort(key=lambda x: (
        _RATING_ORDER.get(x[0].get("rating", "CONSIDER"), 1),
        x[2][0],                                  # tier (1 best)
        -(x[0].get("iv30_rv30") or 0.0),
    ))

    # ---- no qualified setups after auto-avoid -----------------------------
    if not trade_cards:
        nw = _find_next_window()
        _div("=")
        if nw:
            print(f"  NO TRADES TODAY  --  next entry window: "
                  f"{nw.strftime('%A %b %d %Y')}")
        else:
            print("  NO TRADES TODAY  --  no upcoming setups found in scan")
        print(f"  Date            : {now.strftime('%A %b %d %Y')}")
        print(f"  Next trading day: {next_td.strftime('%A %b %d %Y')}")
        print(f"  Candidates      : {len(candidates)}")
        print(f"  Auto-excluded   : {len(auto_avoided)}")
        _print_sanity_filtered(today_all)
        _div("=")
        _print_positions_to_close()
        _print_footer()
        return

    # ---- Section 1: Header (counts reflect today's actionable setups) ----
    _print_header(today_all, auto_avoided, now)

    # ---- Section 2: Trade cards ------------------------------------------
    _section(f"TRADE CARDS  ({len(trade_cards)} qualified setup(s))")

    for i, (r, extra, tier_info, sizing) in enumerate(trade_cards, 1):
        _print_trade_card(i, r, extra, tier_info, sizing, now)

    # ---- Section 3: Positions to close -----------------------------------
    _print_positions_to_close()

    # ---- Section 4: Footer -----------------------------------------------
    _print_footer()


# ---------------------------------------------------------------------------
# Mock entry point  (python daily_brief.py --mock)
# ---------------------------------------------------------------------------

def _mock_main() -> None:
    """
    Bypasses run_batch_scan() and _fetch_extra() entirely.
    Injects realistic synthetic data directly into the formatting pipeline
    so every section of the output can be verified without live API calls.
    """
    today   = date.today()
    next_td = _next_trading_day(today)           # next NYSE trading day
    t1 = next_td                                 # actionable today
    t2 = _next_trading_day(next_td)              # not actionable today

    # Synthetic batch-scan results (same shape as run_batch_scan() output)
    all_results = [
        # RECOMMENDED tickers — earnings on t1 (actionable today)
        {"ticker": "MSFT", "company": "Microsoft Corporation",
         "date": t1, "timing": "after-hours", "days_until": 1,
         "avg_volume": 32_700_000, "rating": "RECOMMENDED", "error": None,
         "ts_slope_0_45": -0.00512, "ts_slope_pass": True,
         "iv30_rv30": 1.48, "iv30_rv30_pass": True,
         "avg_volume_pass": True, "expected_move": "2.8%"},
        {"ticker": "META", "company": "Meta Platforms Inc",
         "date": t1, "timing": "after-hours", "days_until": 1,
         "avg_volume": 15_900_000, "rating": "RECOMMENDED", "error": None,
         "ts_slope_0_45": -0.00618, "ts_slope_pass": True,
         "iv30_rv30": 1.41, "iv30_rv30_pass": True,
         "avg_volume_pass": True, "expected_move": "4.1%"},
        # RECOMMENDED — earnings on t2 (NOT actionable today; excluded)
        {"ticker": "AMZN", "company": "Amazon.com Inc",
         "date": t2, "timing": "after-hours", "days_until": 2,
         "avg_volume": 44_500_000, "rating": "RECOMMENDED", "error": None,
         "ts_slope_0_45": -0.00450, "ts_slope_pass": True,
         "iv30_rv30": 1.35, "iv30_rv30_pass": True,
         "avg_volume_pass": True, "expected_move": "3.6%"},
        # CONSIDER — earnings on t2 (excluded)
        {"ticker": "QCOM", "company": "QUALCOMM Incorporated",
         "date": t2, "timing": "after-hours", "days_until": 2,
         "avg_volume": 13_600_000, "rating": "CONSIDER", "error": None,
         "ts_slope_0_45": -0.00480, "ts_slope_pass": True,
         "iv30_rv30": 1.18, "iv30_rv30_pass": False,
         "avg_volume_pass": True, "expected_move": "3.9%"},
        # Auto-exclude candidate (Biotech high beta) — earnings on t1
        {"ticker": "MRNA", "company": "Moderna Inc",
         "date": t1, "timing": "pre-market", "days_until": 1,
         "avg_volume": 5_900_000, "rating": "CONSIDER", "error": None,
         "ts_slope_0_45": -0.00510, "ts_slope_pass": True,
         "iv30_rv30": 1.31, "iv30_rv30_pass": True,
         "avg_volume_pass": True, "expected_move": "7.2%"},
        # AVOID — earnings on t2 (brief ignores them)
        {"ticker": "AAPL", "company": "Apple Inc",
         "date": t2, "timing": "after-hours", "days_until": 2,
         "avg_volume": 41_400_000, "rating": "AVOID", "error": None,
         "ts_slope_0_45": 0.000515, "ts_slope_pass": False,
         "iv30_rv30": 1.08, "iv30_rv30_pass": False,
         "avg_volume_pass": True, "expected_move": "1.8%"},
    ]

    # Quote inputs the sanity filter reads (same keys analyze_ticker() returns)
    _mock_quotes = {
        "MSFT": (395.0, 9.50, 9.70, 9.40, 9.60),
        "META": (520.0, 14.20, 14.60, 14.10, 14.50),
        "AMZN": (195.0, 5.40, 5.55, 5.30, 5.50),
        "QCOM": (162.5, 5.10, 5.30, 5.00, 5.25),
        "MRNA": (42.0, 3.00, 3.20, 2.90, 3.15),
        "AAPL": (230.0, 4.10, 4.20, 4.05, 4.15),
        # deliberately fails: price < $5, move > 40%, zero put bid, wide call spread
        "PENY": (3.20, 0.20, 0.40, 0.00, 0.30),
    }
    all_results.append(
        {"ticker": "PENY", "company": "Penny Example Corp",
         "date": t1, "timing": "after-hours", "days_until": 1,
         "avg_volume": 3_200_000, "rating": "CONSIDER", "error": None,
         "ts_slope_0_45": -0.00700, "ts_slope_pass": True,
         "iv30_rv30": 1.30, "iv30_rv30_pass": True,
         "avg_volume_pass": True, "expected_move": "45.0%"})
    for _r in all_results:
        _px, _cb, _ca, _pb, _pa = _mock_quotes[_r["ticker"]]
        _r.update(underlying_price=_px, atm_call_bid=_cb, atm_call_ask=_ca,
                  atm_put_bid=_pb, atm_put_ask=_pa)
    # mirror batch_scanner: sanity filter runs right after analysis
    all_results = [apply_sanity_filter(_r) for _r in all_results]

    # Synthetic extra data (same shape as _fetch_extra() output)
    extras_mock = {
        "MSFT": {
            "beta": 0.91, "sector": "Technology",
            "hist_accuracy": 6, "hist_accuracy_pct": 0.75,
            "hist_avg_move": 0.032, "hist_more_less": "LESS",
            "atm_strike": 395.00,
            "front_expiry": (t1 + timedelta(days=2)).strftime("%Y-%m-%d"),
            "back_expiry":  (t1 + timedelta(days=32)).strftime("%Y-%m-%d"),
            "debit_per_share": 3.48, "debit_per_contract": 348.00,
            "errors": [],
        },
        "META": {
            "beta": 1.22, "sector": "Communication Services",
            "hist_accuracy": 5, "hist_accuracy_pct": 0.625,
            "hist_avg_move": 0.061, "hist_more_less": "LESS",
            "atm_strike": 520.00,
            "front_expiry": (t1 + timedelta(days=2)).strftime("%Y-%m-%d"),
            "back_expiry":  (t1 + timedelta(days=32)).strftime("%Y-%m-%d"),
            "debit_per_share": 8.10, "debit_per_contract": 810.00,
            "errors": [],
        },
        "AMZN": {
            "beta": 1.18, "sector": "Consumer Cyclical",
            "hist_accuracy": 5, "hist_accuracy_pct": 0.625,
            "hist_avg_move": 0.055, "hist_more_less": "LESS",
            "atm_strike": 195.00,
            "front_expiry": (t2 + timedelta(days=2)).strftime("%Y-%m-%d"),
            "back_expiry":  (t2 + timedelta(days=32)).strftime("%Y-%m-%d"),
            "debit_per_share": 4.75, "debit_per_contract": 475.00,
            "errors": [],
        },
        "QCOM": {
            "beta": 1.35, "sector": "Semiconductors",
            "hist_accuracy": 4, "hist_accuracy_pct": 0.50,
            "hist_avg_move": 0.048, "hist_more_less": "LESS",
            "atm_strike": 162.50,
            "front_expiry": (t2 + timedelta(days=2)).strftime("%Y-%m-%d"),
            "back_expiry":  (t2 + timedelta(days=32)).strftime("%Y-%m-%d"),
            "debit_per_share": 2.85, "debit_per_contract": 285.00,
            "errors": [],
        },
        "MRNA": {
            "beta": 1.72, "sector": "Biotechnology",
            "hist_accuracy": 2, "hist_accuracy_pct": 0.25,
            "hist_avg_move": 0.092, "hist_more_less": "MORE",
            "atm_strike": 42.00,
            "front_expiry": (t1 + timedelta(days=2)).strftime("%Y-%m-%d"),
            "back_expiry":  (t1 + timedelta(days=32)).strftime("%Y-%m-%d"),
            "debit_per_share": 1.20, "debit_per_contract": 120.00,
            "errors": [],
        },
    }

    now = _now_est()

    print()
    _div("=")
    print("  IV CRUSHER  --  MOCK MODE  (no live data)")
    _div("=")
    print()

    # ---- Change 1: same filter as main() ----------------------------------
    today_all  = [r for r in all_results if r.get("date") == next_td]
    candidates = [r for r in today_all
                  if r.get("rating") in ("RECOMMENDED", "CONSIDER")
                  and not r.get("error")]

    auto_avoided  = []
    trade_cards   = []
    _RATING_ORDER = {"RECOMMENDED": 0, "CONSIDER": 1}

    for r in candidates:
        t     = r["ticker"]
        extra = extras_mock.get(t, {k: None for k in (
            "beta","sector","hist_accuracy","hist_accuracy_pct",
            "hist_avg_move","hist_more_less","atm_strike",
            "front_expiry","back_expiry","debit_per_share",
            "debit_per_contract","errors")})
        if "errors" not in extra:
            extra["errors"] = []

        tier_info = _kelly_tier(extra.get("beta"), extra.get("sector"),
                                extra.get("hist_accuracy_pct"))
        tier, kelly, tier_reason, is_auto_avoid = tier_info

        if is_auto_avoid:
            auto_avoided.append({"ticker": t,
                                  "reason": tier_reason,
                                  "rating": r.get("rating")})
            continue

        sizing = _position_size(tier, extra.get("debit_per_contract"), False)
        trade_cards.append((r, extra, tier_info, sizing))

    trade_cards.sort(key=lambda x: (
        _RATING_ORDER.get(x[0].get("rating", "CONSIDER"), 1),
        x[2][0],
        -(x[0].get("iv30_rv30") or 0.0),
    ))

    _print_header(today_all, auto_avoided, now)
    _section(f"TRADE CARDS  ({len(trade_cards)} qualified setup(s))")
    for i, (r, extra, tier_info, sizing) in enumerate(trade_cards, 1):
        _print_trade_card(i, r, extra, tier_info, sizing, now)

    _print_positions_to_close()
    _print_footer()


if __name__ == "__main__":
    if "--mock" in sys.argv:
        _mock_main()
    else:
        _do_email = "--email" in sys.argv
        _do_save  = "--save"  in sys.argv

        if _do_email or _do_save:
            if _do_email:
                _email_cfg = _load_email_config()
            _buf = io.StringIO()
            _tee = _Tee(_buf)
            sys.stdout = _tee
            try:
                main()
            finally:
                sys.stdout = _tee.original
            _body = _buf.getvalue()
            _now  = _now_est()

            if _do_save:
                _save_path = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    f"trades_{date.today().strftime('%Y-%m-%d')}.md",
                )
                with open(_save_path, "w", encoding="utf-8") as _f:
                    _f.write(_body)
                print(f"[save] Output saved to "
                      f"{os.path.basename(_save_path)}")

            if _do_email:
                _subject = f"IV Crusher Brief -- {_now.strftime('%a %b %d %Y')}"
                _send_email(_subject, _body, _email_cfg)
                print(f"[email] Sent to {len(_email_cfg['recipients'])} "
                      f"recipient(s): {', '.join(_email_cfg['recipients'])}")
        else:
            main()
