"""
DISCLAIMER:

This software is provided solely for educational and research purposes.
It is not intended to provide investment advice, and no investment recommendations are made herein.
The developers are not financial advisors and accept no responsibility for any financial decisions
or losses resulting from the use of this software. Always consult a professional financial advisor
before making any investment decisions.
"""

import yfinance as yf
from yfinance.exceptions import YFRateLimitError
from datetime import datetime, timedelta
from scipy.interpolate import interp1d
import numpy as np


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _filter_dates(dates):
    """Return sorted expiry dates, keeping only those up to (and including) the
    first date >= 45 days out.  Skips today if it appears as the first entry."""
    today = datetime.today().date()
    cutoff_date = today + timedelta(days=45)

    sorted_dates = sorted(
        datetime.strptime(d, "%Y-%m-%d").date() for d in dates
    )

    arr = []
    for i, date in enumerate(sorted_dates):
        if date >= cutoff_date:
            arr = [d.strftime("%Y-%m-%d") for d in sorted_dates[: i + 1]]
            break

    if arr:
        if arr[0] == today.strftime("%Y-%m-%d"):
            return arr[1:]
        return arr

    raise ValueError("No expiry date 45 days or more in the future found.")


def _yang_zhang(price_data, window=30, trading_periods=252):
    """Yang-Zhang volatility estimator. Returns the most recent rolling value."""
    log_ho = (price_data["High"] / price_data["Open"]).apply(np.log)
    log_lo = (price_data["Low"] / price_data["Open"]).apply(np.log)
    log_co = (price_data["Close"] / price_data["Open"]).apply(np.log)

    log_oc = (price_data["Open"] / price_data["Close"].shift(1)).apply(np.log)
    log_oc_sq = log_oc ** 2

    log_cc = (price_data["Close"] / price_data["Close"].shift(1)).apply(np.log)
    log_cc_sq = log_cc ** 2

    rs = log_ho * (log_ho - log_co) + log_lo * (log_lo - log_co)

    close_vol = log_cc_sq.rolling(window=window, center=False).sum() * (
        1.0 / (window - 1.0)
    )
    open_vol = log_oc_sq.rolling(window=window, center=False).sum() * (
        1.0 / (window - 1.0)
    )
    window_rs = rs.rolling(window=window, center=False).sum() * (
        1.0 / (window - 1.0)
    )

    k = 0.34 / (1.34 + (window + 1) / (window - 1))
    result = (open_vol + k * close_vol + (1 - k) * window_rs).apply(
        np.sqrt
    ) * np.sqrt(trading_periods)

    return result.iloc[-1]


def _build_term_structure(days, ivs):
    """Return a callable term-structure spline (linear interpolation with flat
    extrapolation at both ends)."""
    days = np.array(days)
    ivs = np.array(ivs)

    sort_idx = days.argsort()
    days = days[sort_idx]
    ivs = ivs[sort_idx]

    spline = interp1d(days, ivs, kind="linear", fill_value="extrapolate")

    def term_spline(dte):
        if dte < days[0]:
            return float(ivs[0])
        elif dte > days[-1]:
            return float(ivs[-1])
        return float(spline(dte))

    return term_spline


def _num_or_none(x):
    """float(x), or None if x is missing / NaN / not numeric."""
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if f != f else f


def _rating(vol_pass, iv_pass, slope_pass):
    """Derive the three-tier rating from the three signal booleans."""
    if vol_pass and iv_pass and slope_pass:
        return "RECOMMENDED"
    if slope_pass and (
        (vol_pass and not iv_pass) or (iv_pass and not vol_pass)
    ):
        return "CONSIDER"
    return "AVOID"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze_ticker(ticker: str) -> dict:
    """Analyse a single ticker and return a result dictionary.

    Always returns a dict.  On any error the dict contains:
        {"ticker": ..., "error": "<message>", "rating": "AVOID"}

    On success the dict contains:
        ticker          str   – normalised symbol
        rating          str   – "RECOMMENDED" | "CONSIDER" | "AVOID"
        expected_move   str   – e.g. "4.32%" (or None if unavailable)

        # raw signal values
        ts_slope_0_45   float
        iv30_rv30       float
        avg_volume      float

        # pass / fail booleans (thresholds documented inline)
        ts_slope_pass   bool  – ts_slope_0_45 <= -0.00406
        iv30_rv30_pass  bool  – iv30_rv30     >= 1.25
        avg_volume_pass bool  – avg_volume    >= 1,500,000
    """
    result_base = {"ticker": ticker, "rating": "AVOID", "error": None}

    try:
        ticker = ticker.strip().upper()
        if not ticker:
            return {**result_base, "error": "Empty ticker symbol."}

        stock = yf.Ticker(ticker)

        # ---- options availability ------------------------------------------
        try:
            options = stock.options
        except YFRateLimitError:
            return {
                **result_base,
                "ticker": ticker,
                "error": "Rate limited by Yahoo Finance — retry later.",
            }
        except Exception:
            options = []

        if not options:
            return {
                **result_base,
                "ticker": ticker,
                "error": f"No options data found for '{ticker}'.",
            }

        # ---- expiry dates --------------------------------------------------
        try:
            exp_dates = _filter_dates(list(options))
        except ValueError as exc:
            return {**result_base, "ticker": ticker, "error": str(exc)}

        # ---- underlying price ----------------------------------------------
        try:
            hist_1d = stock.history(period="1d")
            if hist_1d.empty:
                raise ValueError("Empty price history.")
            underlying_price = float(hist_1d["Close"].iloc[-1])
        except Exception as exc:
            return {
                **result_base,
                "ticker": ticker,
                "error": f"Unable to retrieve underlying price: {exc}",
            }

        # ---- ATM IV per expiry + front-month straddle price ----------------
        atm_iv = {}
        straddle = None
        atm_quotes = {}   # front-expiry ATM bid/ask, for the scanner's sanity filter
        today = datetime.today().date()

        for i, exp_date in enumerate(exp_dates):
            try:
                chain = stock.option_chain(exp_date)
                calls = chain.calls
                puts = chain.puts
            except Exception:
                continue

            if calls.empty or puts.empty:
                continue

            call_idx = (calls["strike"] - underlying_price).abs().idxmin()
            put_idx = (puts["strike"] - underlying_price).abs().idxmin()

            call_iv = calls.loc[call_idx, "impliedVolatility"]
            put_iv = puts.loc[put_idx, "impliedVolatility"]
            atm_iv[exp_date] = (call_iv + put_iv) / 2.0

            # straddle from the first (nearest) expiry only
            if i == 0:
                call_bid = calls.loc[call_idx, "bid"]
                call_ask = calls.loc[call_idx, "ask"]
                put_bid = puts.loc[put_idx, "bid"]
                put_ask = puts.loc[put_idx, "ask"]
                atm_quotes = {
                    "atm_call_bid": call_bid, "atm_call_ask": call_ask,
                    "atm_put_bid": put_bid, "atm_put_ask": put_ask,
                }

                try:
                    call_mid = (float(call_bid) + float(call_ask)) / 2.0
                    put_mid = (float(put_bid) + float(put_ask)) / 2.0
                    straddle = call_mid + put_mid
                except (TypeError, ValueError):
                    straddle = None

        if not atm_iv:
            return {
                **result_base,
                "ticker": ticker,
                "error": "Could not determine ATM IV for any expiry.",
            }

        # ---- term structure slope ------------------------------------------
        dtes, ivs = [], []
        for exp_date, iv in atm_iv.items():
            exp_obj = datetime.strptime(exp_date, "%Y-%m-%d").date()
            dtes.append((exp_obj - today).days)
            ivs.append(iv)

        term_spline = _build_term_structure(dtes, ivs)
        ts_slope_0_45 = (term_spline(45) - term_spline(dtes[0])) / (
            45 - dtes[0]
        )

        # ---- IV30/RV30 and average volume ----------------------------------
        price_history = stock.history(period="3mo")
        rv30 = _yang_zhang(price_history)
        iv30_rv30 = term_spline(30) / rv30

        avg_volume = (
            price_history["Volume"].rolling(30).mean().dropna().iloc[-1]
        )

        # ---- expected move -------------------------------------------------
        if straddle is not None and underlying_price:
            expected_move = f"{round(straddle / underlying_price * 100, 2)}%"
        else:
            expected_move = None

        # ---- pass/fail booleans -------------------------------------------
        slope_pass = bool(ts_slope_0_45 <= -0.00406)
        iv_pass = bool(iv30_rv30 >= 1.25)
        vol_pass = bool(avg_volume >= 1_500_000)

        rating = _rating(vol_pass, iv_pass, slope_pass)

        return {
            "ticker": ticker,
            "rating": rating,
            "error": None,
            # raw values
            "ts_slope_0_45": round(float(ts_slope_0_45), 6),
            "iv30_rv30": round(float(iv30_rv30), 4),
            "avg_volume": round(float(avg_volume), 0),
            # pass/fail
            "ts_slope_pass": slope_pass,
            "iv30_rv30_pass": iv_pass,
            "avg_volume_pass": vol_pass,
            # expected move
            "expected_move": expected_move,
            # raw inputs for the scanner's sanity filter (informational only)
            "underlying_price": float(underlying_price),
            **{k: _num_or_none(v) for k, v in atm_quotes.items()},
        }

    except Exception as exc:  # last-resort catch — never crash the caller
        return {
            **result_base,
            "ticker": ticker,
            "error": f"Unexpected error: {exc}",
        }
