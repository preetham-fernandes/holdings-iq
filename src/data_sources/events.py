"""Earnings, dividends and splits from yfinance (CONTRACT section 8).

get_earnings(ticker): Earnings result. get_corporate_actions(ticker): earnings plus the
latest dividend and any split in the last 12 months, from one set of downloads.
Network access is kept in the _fetch functions, so the rest can be tested offline.
Failures return None and are logged. Nothing raises.
"""
import logging
from datetime import datetime, timezone

import yfinance as yf

from src.analysis.event_calcs import (
    dividend_summary, earnings_history, recent_split, today_utc, upcoming_earnings)
from src.validation.tickers import normalise_ticker

logger = logging.getLogger(__name__)

SOURCE = "yfinance"
EARNINGS_ROWS = 12       # upcoming rows plus the last 8 reported quarters
ACTIONS_PERIOD = "2y"    # enough for the last two dividends and a split in the last year


def _fetch_info(stock):
    """Quote info without empty fields. For an unknown symbol Yahoo answers 404 and yfinance
    still returns {"trailingPegRatio": None}, which becomes {} here."""
    try:
        info = stock.info
        return {k: v for k, v in info.items() if v is not None} if isinstance(info, dict) else {}
    except Exception as exc:
        logger.info("Quote info for %s failed: %s: %s", stock.ticker, type(exc).__name__, exc)
        return {}


def _fetch_earnings_dates(stock):
    try:
        return stock.get_earnings_dates(limit=EARNINGS_ROWS)
    except Exception as exc:
        logger.info("Earnings dates for %s failed: %s: %s", stock.ticker, type(exc).__name__, exc)
        return None


def _fetch_actions(stock):
    try:
        return stock.get_actions(period=ACTIONS_PERIOD)
    except Exception as exc:
        logger.info("Dividends and splits for %s failed: %s: %s",
                    stock.ticker, type(exc).__name__, exc)
        return None


def _empty(frame):
    return frame is None or getattr(frame, "empty", False)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _earnings(ticker, info, dates, today):
    upcoming = upcoming_earnings(info, dates, today)
    history = earnings_history(dates)
    if upcoming is None and not history:
        return None
    return {"ticker": ticker, "upcoming": upcoming, "history": history,
            "source": SOURCE, "data_mode": "live", "as_of": _now()}


def get_earnings(ticker):
    """Earnings result or None (CONTRACT section 8)."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        return None
    stock = yf.Ticker(symbol)
    result = _earnings(symbol, _fetch_info(stock), _fetch_earnings_dates(stock), today_utc())
    if result is None:
        logger.warning("No earnings dates for %s.", symbol)
    return result


def get_corporate_actions(ticker):
    """Corporate actions result or None (CONTRACT section 8). None only when Yahoo returned
    nothing at all; a missing part (e.g. no dividend) is None inside the result."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        return None
    stock = yf.Ticker(symbol)
    info, dates, actions = _fetch_info(stock), _fetch_earnings_dates(stock), _fetch_actions(stock)
    if not info and _empty(dates) and _empty(actions):
        logger.warning("No corporate actions data for %s.", symbol)
        return None
    today = today_utc()
    return {"ticker": symbol, "earnings": _earnings(symbol, info, dates, today),
            "dividend": dividend_summary(info, actions, today),
            "split": recent_split(actions, today),
            "source": SOURCE, "data_mode": "live", "as_of": _now()}
