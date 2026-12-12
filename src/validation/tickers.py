"""Ticker normalisation and validation (Person A).

Public contract (CONTRACT §9): validate_ticker(ticker: str) -> bool.
CONTRACT §1: tickers are trimmed of whitespace and stored uppercase.

check_ticker() gives the internal diagnostic, so a provider outage is never
reported as proof that a symbol does not exist. company_name() reads the company name from
the same response.
"""
import logging
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

import requests
import yfinance as yf
from curl_cffi.requests import exceptions as curl_exceptions
from yfinance.exceptions import YFException, YFRateLimitError, YFTickerMissingError

logger = logging.getLogger(__name__)

# Letters only, 1-5 characters, with an optional share-class suffix (e.g. BRK-B, BF-B).
# Yahoo writes share classes with a hyphen; the dot is accepted as input and converted to a hyphen.
_TICKER_PATTERN = re.compile(r"^[A-Z]{1,5}([.-][A-Z]{1,2})?$")

US_TIMEZONE = "America/New_York"

# Diagnostic statuses
VALID = "valid"
MALFORMED = "malformed"
NOT_FOUND = "not_found"                # provider confirms it has no such symbol
EMPTY_RESPONSE = "empty_response"      # provider answered but returned no market data
NOT_EQUITY = "not_equity"              # e.g. ETF, index, mutual fund, crypto
NOT_USD = "not_usd"
NOT_US_EXCHANGE = "not_us_exchange"
PROVIDER_TIMEOUT = "provider_timeout"
PROVIDER_RATE_LIMITED = "provider_rate_limited"
PROVIDER_ERROR = "provider_error"      # network failure or unexpected exception

PROVIDER_FAILURES = {PROVIDER_TIMEOUT, PROVIDER_RATE_LIMITED, PROVIDER_ERROR}

# Outcomes the provider confirmed are kept for the session to avoid repeat requests.
# Provider failures are never stored, so the next call tries again.
_confirmed = {}
_name_failed_at = {}       # {symbol: time.time()} of a failed check made for company_name
NAME_RETRY_SECONDS = 300


@dataclass(frozen=True)
class TickerCheck:
    symbol: str | None
    status: str
    detail: str = ""
    name: str | None = None   # company name from Yahoo's chart metadata (longName)

    @property
    def is_valid(self):
        return self.status == VALID


def normalise_ticker(ticker):
    """Trimmed, uppercase ticker, or None if it is not a plausible symbol. No network.
    Share-class dots become hyphens, because Yahoo writes BRK-B, not BRK.B."""
    if not isinstance(ticker, str):
        return None
    cleaned = ticker.strip().upper()
    if not _TICKER_PATTERN.match(cleaned):
        return None
    return cleaned.replace(".", "-")


_exception_lock = threading.Lock()

@contextmanager
def _provider_exceptions_visible():
    """yfinance hides errors by default (it logs and returns empty data). Show them for one call,
    so an outage can be told apart from an unknown symbol. The lock stops two overlapping
    calls from restoring the wrong setting. Restores the previous setting."""
    with _exception_lock:
        previous = yf.config.debug.hide_exceptions
        yf.config.debug.hide_exceptions = False
        try:
            yield
        finally:
            yf.config.debug.hide_exceptions = previous


def _fetch_market_metadata(symbol):
    """Network call: recent daily prices plus Yahoo's chart metadata for the symbol."""
    with _provider_exceptions_visible():
        tk = yf.Ticker(symbol)
        prices = tk.history(period="5d", interval="1d", auto_adjust=False)
        meta = tk.history_metadata or {}
    return prices, meta


def _http_status(exc):
    """HTTP status code carried by a curl_cffi or requests HTTPError, else None."""
    if isinstance(exc, (curl_exceptions.HTTPError, requests.exceptions.HTTPError)):
        return getattr(getattr(exc, "response", None), "status_code", None)
    return None


def _classify_exception(exc):
    if isinstance(exc, YFRateLimitError):
        return PROVIDER_RATE_LIMITED
    if isinstance(exc, YFTickerMissingError):
        return NOT_FOUND
    status_code = _http_status(exc)
    if status_code == 404:   # Yahoo answered: no such symbol (seen live for ZZZZZ)
        return NOT_FOUND
    if status_code == 429:
        return PROVIDER_RATE_LIMITED
    if isinstance(exc, (curl_exceptions.Timeout, requests.exceptions.Timeout, TimeoutError)):
        return PROVIDER_TIMEOUT
    if isinstance(exc, (YFException, curl_exceptions.RequestException,
                        requests.exceptions.RequestException, OSError)):
        return PROVIDER_ERROR
    return PROVIDER_ERROR  # anything unexpected is treated as "could not verify"


def classify_market_data(prices, meta):
    """Pure function: decide the status from a provider response."""
    if prices is None or prices.empty or "Close" not in prices.columns or prices["Close"].dropna().empty:
        return EMPTY_RESPONSE, "no price rows returned"
    instrument = meta.get("instrumentType")
    if instrument != "EQUITY":
        return NOT_EQUITY, f"instrumentType={instrument!r}"
    currency = meta.get("currency")
    if currency != "USD":
        return NOT_USD, f"currency={currency!r}"
    timezone = meta.get("exchangeTimezoneName")
    if timezone != US_TIMEZONE:
        return NOT_US_EXCHANGE, f"exchangeTimezoneName={timezone!r}"
    return VALID, f"exchange={meta.get('exchangeName')!r}"


def _clean_name(value):
    """Company name without extra spaces, or None. Yahoo's longName ("Rivian Automotive,
    Inc.") reads better than shortName ("Coca-Cola Company (The)")."""
    if not isinstance(value, str) or not value.strip():
        return None
    return " ".join(value.split())


def check_ticker(ticker):
    """Full diagnostic. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        return TickerCheck(None, MALFORMED, f"input {ticker!r}")
    if symbol in _confirmed:
        return _confirmed[symbol]
    name = None
    try:
        prices, meta = _fetch_market_metadata(symbol)
        status, detail = classify_market_data(prices, meta)
        name = _clean_name(meta.get("longName"))
    except Exception as exc:
        status, detail = _classify_exception(exc), f"{type(exc).__name__}: {exc}"
    result = TickerCheck(symbol, status, detail, name)
    if status in PROVIDER_FAILURES:
        logger.warning("Could not verify %s (%s): %s", symbol, status, detail)
    else:
        _confirmed[symbol] = result
        if status != VALID:
            logger.info("Ticker %s rejected (%s): %s", symbol, status, detail)
    return result


def validate_ticker(ticker):
    """True only if the symbol is confirmed as a USD equity on a US exchange.

    A provider outage also returns False (bool contract); check_ticker() says why.
    """
    try:
        return check_ticker(ticker).is_valid
    except Exception:  # defensive: the public function must never raise
        logger.exception("Unexpected error validating %r", ticker)
        return False


def company_name(ticker, fetch=True):
    """Company name of a valid ticker ("Rivian Automotive, Inc."), or None. Uses the same
    request and session cache as check_ticker, so a ticker already checked costs nothing.
    fetch=False only reads what is already kept (no network). After a provider failure the
    name is not asked for again for NAME_RETRY_SECONDS. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        return None
    result = _confirmed.get(symbol)
    if result is None:
        if not fetch or time.time() - _name_failed_at.get(symbol, 0) < NAME_RETRY_SECONDS:
            return None
        try:
            result = check_ticker(symbol)
        except Exception:  # defensive: a name is never worth an error on the page
            logger.exception("Unexpected error getting the name of %r", ticker)
            return None
        if result.status in PROVIDER_FAILURES:
            _name_failed_at[symbol] = time.time()
    return result.name if result.is_valid else None


def clear_validation_cache():
    """Forget confirmed outcomes (used by tests)."""
    _confirmed.clear()
    _name_failed_at.clear()
