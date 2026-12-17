"""US-listed companies for the "Company or ticker" pickers (New thesis and Add a stock) and
the company names shown next to tickers (CONTRACT section 10).

The list is the SEC company and ticker list bundled with edgartools: offline, no API key,
read in a fraction of a second. Only Nasdaq, NYSE and CBOE listings are kept (OTC is left
out). The list is as recent as the installed edgartools; a newer ticker can still be typed
by hand under "Not in the list?", and every ticker is checked with check_ticker when the
thesis is saved.
"""
import logging
import re
from functools import lru_cache

from src.validation.tickers import company_name, normalise_ticker

logger = logging.getLogger(__name__)

LISTED_EXCHANGES = ("Nasdaq", "NYSE", "CBOE")
SEPARATOR = " · "
# State of incorporation that the SEC adds to some names: "Rivian Automotive, Inc. / DE"
STATE_SUFFIX = re.compile(r"\s*/\s*[A-Z]{2,3}\s*/?\s*$")


def _load():
    """The bundled SEC list as a DataFrame with ticker, company and exchange (network-free).
    Kept in its own function so tests can replace it."""
    from edgar.reference.tickers import get_company_tickers
    return get_company_tickers()


def clean_name(name):
    """Company name without the SEC's state suffix and extra spaces, or None."""
    if not isinstance(name, str) or not name.strip():
        return None
    return " ".join(STATE_SUFFIX.sub("", name).split()) or None


@lru_cache(maxsize=1)
def company_list():
    """((ticker, name), ...) of companies listed on Nasdaq, NYSE or CBOE, sorted by ticker,
    one entry per ticker, or () when the list cannot be read. Kept for the session."""
    try:
        frame = _load()
    except Exception as exc:   # the picker then falls back to typing the ticker
        logger.warning("Company list unavailable: %s: %s", type(exc).__name__, exc)
        return ()
    found = {}
    for ticker, name, exchange in zip(frame["ticker"], frame["company"], frame["exchange"]):
        symbol = normalise_ticker(ticker)
        if symbol and exchange in LISTED_EXCHANGES and symbol not in found:
            found[symbol] = clean_name(name) or symbol
    return tuple(sorted(found.items()))


def display_name(ticker):
    """Company name shown next to a ticker on every page, or None. The SEC list first (offline,
    so no name is ever missing while the page loads, and the same name everywhere), then a
    name Yahoo already gave for a ticker that is not in the list. Never fetches."""
    return dict(company_list()).get(ticker) or company_name(ticker, fetch=False)


def option_label(ticker, name):
    """"RIVN · Rivian Automotive, Inc." (the ticker alone when there is no name)."""
    return f"{ticker}{SEPARATOR}{name}" if name and name != ticker else ticker


def picker_options(companies, exclude=(), first=()):
    """Labels for the picker: the tickers in `first` (Portfolio holdings without a thesis,
    in portfolio order) at the top, then every other company by ticker. Tickers in
    `exclude` (they already have a thesis) are left out."""
    names = dict(companies)
    skip = set(exclude)
    top = [t for t in dict.fromkeys(first) if t not in skip]
    labels = [option_label(t, names.get(t)) for t in top]
    shown = set(top) | skip
    labels += [option_label(t, name) for t, name in companies if t not in shown]
    return labels


def ticker_from_option(choice):
    """The ticker in a picked label ("RIVN · Rivian…" -> "RIVN"; a label without a name is
    the ticker itself). "" for no choice."""
    if not isinstance(choice, str):
        return ""
    return choice.split(SEPARATOR)[0].strip()
