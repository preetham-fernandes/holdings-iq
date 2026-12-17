"""get_price(ticker): the latest price from yfinance (CONTRACT section 8, Price result).

The price is yfinance's fast_info last price, in USD. It has no timestamp of its own, so as_of
is the time it was retrieved (UTC), as for the market cap in the Fundamentals result. A failed
fetch uses the saved copy (data_mode "fallback", original as_of). Failures return None and are
logged. Nothing raises.
"""
import logging
import math
from datetime import datetime, timezone

import yfinance as yf

from src.storage.fallback_cache import load_fallback, save_fallback
from src.validation.tickers import normalise_ticker

logger = logging.getLogger(__name__)

DATA_TYPE = "price"


def _fetch_price(symbol):
    """Network: the last price as a positive float. Raises when there is none."""
    price = float(yf.Ticker(symbol).fast_info.last_price)
    if not math.isfinite(price) or price <= 0:
        raise ValueError(f"no usable last price ({price})")
    return price


def get_price(ticker):
    """Price result (CONTRACT section 8) or None. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        logger.warning("get_price: %r is not a valid ticker format.", ticker)
        return None
    try:
        price = _fetch_price(symbol)
    except Exception as exc:
        logger.warning("get_price for %s failed: %s: %s", symbol, type(exc).__name__, exc)
        saved = load_fallback(DATA_TYPE, symbol)
        if saved is not None and saved.get("price"):
            logger.info("get_price for %s: using the saved copy from %s.", symbol,
                        saved.get("as_of"))
            return saved
        return None
    result = {"ticker": symbol, "price": price, "source": "yfinance", "data_mode": "live",
              "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save_fallback(DATA_TYPE, symbol, result)
    return result