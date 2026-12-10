"""Corporate events data for the Thesis page (CONTRACT section 11): caching, and the
"Next event" column of All theses. The Events tab itself is drawn in events_tab.py.

Earnings, dividends and splits come from yfinance and are cached for 1 hour; SEC filings
for 6 hours. A failed fetch is not cached and is retried after 5 minutes or on
"Refresh now". Filings are only fetched when the Events tab is open, because a bank's
filing list can take a while (see company_filings.py).
"""
import time

import streamlit as st

from src.analysis.event_calcs import next_event, today_utc
from src.data_sources.company_filings import get_company_filings
from src.data_sources.events import get_corporate_actions

ACTIONS_SECONDS = 3600
FILINGS_SECONDS = 6 * 3600
RETRY_FAILED_AFTER = 300
FAILED_KEY = "events_failed_at"     # {"actions:AAPL": time.time() of the last failed fetch}
FETCHED_KEY = "events_fetched_at"
LAST_NEXT_KEY = "last_next_events"  # shown greyed out while events are loaded again
NO_DATE = "No date announced"
NOT_AVAILABLE = "Not available"


class _NoData(Exception):
    """Raised inside a cached function so that a failed fetch is not cached."""


@st.cache_data(ttl=ACTIONS_SECONDS, show_spinner=False)
def _cached_actions(ticker):
    result = get_corporate_actions(ticker)
    if result is None:
        raise _NoData(ticker)
    return result


@st.cache_data(ttl=FILINGS_SECONDS, show_spinner=False)
def _cached_filings(ticker):
    result = get_company_filings(ticker)
    if result is None:
        raise _NoData(ticker)
    return result


SOURCES = {"actions": (_cached_actions, ACTIONS_SECONDS),
           "filings": (_cached_filings, FILINGS_SECONDS)}


def _recent(store_key, key, seconds):
    return time.time() - st.session_state.get(store_key, {}).get(key, 0) < seconds


def needs_fetch(kind, ticker):
    """True if this will go to Yahoo or SEC EDGAR (nothing usable kept yet)."""
    key, seconds = f"{kind}:{ticker}", SOURCES[kind][1]
    return not (_recent(FETCHED_KEY, key, seconds) or _recent(FAILED_KEY, key, RETRY_FAILED_AFTER))


def events_for(kind, ticker):
    """Corporate actions ("actions") or Company filings ("filings") result, or None."""
    key, (cached, seconds) = f"{kind}:{ticker}", SOURCES[kind]
    if _recent(FAILED_KEY, key, RETRY_FAILED_AFTER):
        return None
    try:
        result = cached(ticker)
    except _NoData:
        st.session_state.setdefault(FAILED_KEY, {})[key] = time.time()
        return None
    if not _recent(FETCHED_KEY, key, seconds):
        st.session_state.setdefault(FETCHED_KEY, {})[key] = time.time()
    return result


def refresh():
    """Forget cached events and failed fetches ("Refresh now")."""
    _cached_actions.clear()
    _cached_filings.clear()
    st.session_state[FAILED_KEY] = {}
    st.session_state[FETCHED_KEY] = {}


def load_next_events(tickers, bar_slot, on_progress=None):
    """{ticker: Next event text}, filled one ticker at a time like check_all. The progress
    bar only shows when something has to be fetched."""
    results = {}
    fetching = any(needs_fetch("actions", t) for t in tickers)
    for number, ticker in enumerate(tickers, start=1):
        if fetching:
            bar_slot.progress((number - 1) / len(tickers),
                              text=f"Loading events: {ticker} ({number} of {len(tickers)})")
        actions = events_for("actions", ticker)
        event = next_event(actions, today_utc())
        results[ticker] = event["text"] if event else NO_DATE if actions else NOT_AVAILABLE
        if on_progress:
            on_progress(results)
    bar_slot.empty()
    st.session_state[LAST_NEXT_KEY] = dict(results)
    return results
