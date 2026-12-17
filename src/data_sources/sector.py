"""get_sector(ticker): the company's sector from yfinance (Yahoo's info["sector"]).

CONTRACT: section 8 (Sector result), section 2 (provenance), section 3 (fallback).
Yahoo answering without a sector (a fund, an unknown symbol) gives None; a failed request
uses the saved copy. Failures return None and are logged. Nothing raises.
"""
import logging
from datetime import datetime, timezone

import yfinance as yf

from src.storage.fallback_cache import load_fallback, save_fallback
from src.validation.tickers import normalise_ticker

logger = logging.getLogger(__name__)

DATA_TYPE = "sector"


def _fetch_sector(symbol):
    """Network: Yahoo's sector name, or None when Yahoo answered without one. Raises when
    Yahoo gave no answer at all."""
    info = yf.Ticker(symbol).info
    if not isinstance(info, dict) or not info:
        raise ValueError("no quote info returned")
    sector = info.get("sector")
    if isinstance(sector, str) and sector.strip():
        return " ".join(sector.split())
    return None


def get_sector(ticker):
    """Sector result (CONTRACT section 8) or None. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        logger.warning("get_sector: %r is not a valid ticker format.", ticker)
        return None
    try:
        sector = _fetch_sector(symbol)
    except Exception as exc:
        logger.warning("get_sector for %s failed: %s: %s", symbol, type(exc).__name__, exc)
        saved = load_fallback(DATA_TYPE, symbol)
        if saved is not None and saved.get("sector"):
            logger.info("get_sector for %s: using the saved copy from %s.",
                        symbol, saved.get("as_of"))
            return saved
        return None
    if sector is None:
        logger.info("get_sector: Yahoo has no sector for %s.", symbol)
        return None
    result = {"ticker": symbol, "sector": sector, "source": "yfinance", "data_mode": "live",
              "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save_fallback(DATA_TYPE, symbol, result)
    return result