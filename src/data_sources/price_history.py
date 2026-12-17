"""get_price_history(ticker): about 5 years of daily adjusted closes from yfinance.

CONTRACT: section 8 (Price history result), section 2 (provenance), section 3 (fallback).
Closes are adjusted for dividends and splits (total return). The period shown on the Stock
page is cut from this list by slice_period in src/analysis/comparison.py, so one fetch per
ticker serves every period. Failures return None and are logged. Nothing raises.
"""
import logging
import math

import yfinance as yf

from src.storage.fallback_cache import load_fallback, save_fallback
from src.validation.tickers import normalise_ticker

logger = logging.getLogger(__name__)

DATA_TYPE = "price_history"
HISTORY_PERIOD = "5y"


def _fetch_closes(symbol):
    """Network: daily adjusted closes, oldest first: [{"date": "YYYY-MM-DD", "close": float}]."""
    frame = yf.Ticker(symbol).history(period=HISTORY_PERIOD, interval="1d", auto_adjust=True)
    if frame is None or frame.empty or "Close" not in frame.columns:
        return []
    closes = []
    for stamp, value in frame["Close"].dropna().items():
        if math.isfinite(value) and value > 0:
            closes.append({"date": stamp.date().isoformat(), "close": float(value)})
    return closes


def get_price_history(ticker):
    """Price history result (CONTRACT section 8) or None. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        logger.warning("get_price_history: %r is not a valid ticker format.", ticker)
        return None
    try:
        closes = _fetch_closes(symbol)
        if not closes:
            raise ValueError("no closes returned")
    except Exception as exc:
        logger.warning("get_price_history for %s failed: %s: %s", symbol, type(exc).__name__, exc)
        saved = load_fallback(DATA_TYPE, symbol)
        if saved is not None and saved.get("closes"):
            logger.info("get_price_history for %s: using the saved copy from %s.",
                        symbol, saved.get("as_of"))
            return saved
        return None
    result = {"ticker": symbol, "closes": closes, "source": "yfinance", "data_mode": "live",
              "as_of": f"{closes[-1]['date']}T00:00:00+00:00"}
    save_fallback(DATA_TYPE, symbol, result)
    return result