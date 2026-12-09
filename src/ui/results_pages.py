"""Rule check results on the Thesis page (CONTRACT section 10).

Each thesis's latest saved rules are checked against get_fundamentals when the page opens,
one ticker at a time with a progress bar. Successful fetches are cached for 1 hour;
failed ones are retried after 5 minutes or when the user presses "Refresh now".
"""
import time
from datetime import datetime, timezone

import streamlit as st

from src.analysis.rule_checker import (
    RESULT_NOT_MONITORED, RESULT_PARTIAL, RESULT_PASS, RESULT_REVIEW, RESULT_UNAVAILABLE,
    check_rules, describe_row, overall_result)
from src.data_sources.fundamentals import get_fundamentals

CACHE_SECONDS = 3600
RETRY_FAILED_AFTER = 300
FAILED_KEY = "fundamentals_failed_at"   # {ticker: time.time() of the last failed fetch}
FETCHED_KEY = "fundamentals_fetched_at"  # {ticker: time.time() of the last successful fetch}
CHECKED_KEY = "rules_checked_at"
COLOURS = {RESULT_PASS: "green", RESULT_PARTIAL: "orange", RESULT_REVIEW: "red",
           RESULT_UNAVAILABLE: "gray", RESULT_NOT_MONITORED: "gray"}
STATUS_COLOURS = {"pass": "green", "breach": "red", "n/a": "gray"}


class _NoData(Exception):
    """Raised inside the cached function so that a failed fetch is not cached."""


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _cached_fundamentals(ticker):
    result = get_fundamentals(ticker)
    if result is None:
        raise _NoData(ticker)
    return result


def _recent(store_key, ticker, seconds):
    return time.time() - st.session_state.get(store_key, {}).get(ticker, 0) < seconds


def needs_fetch(record):
    """True if checking this thesis will go to Yahoo / EDGAR (nothing usable kept yet).
    Used so the progress bar and spinner only appear when there is something to wait for."""
    ticker = record["ticker"]
    return bool(record["rules"]) and not (_recent(FETCHED_KEY, ticker, CACHE_SECONDS)
                                          or _recent(FAILED_KEY, ticker, RETRY_FAILED_AFTER))


def fundamentals_for(ticker):
    """Fundamentals result from the cache or a live fetch, or None. Never raises."""
    if _recent(FAILED_KEY, ticker, RETRY_FAILED_AFTER):
        return None
    try:
        result = _cached_fundamentals(ticker)
    except _NoData:
        st.session_state.setdefault(FAILED_KEY, {})[ticker] = time.time()
        return None
    fetched = st.session_state.setdefault(FETCHED_KEY, {})
    if not _recent(FETCHED_KEY, ticker, CACHE_SECONDS):
        fetched[ticker] = time.time()
    return result


def refresh():
    """Forget cached figures and failed fetches, so the next run fetches everything again."""
    _cached_fundamentals.clear()
    st.session_state[FAILED_KEY] = {}
    st.session_state[FETCHED_KEY] = {}


def check_thesis(record):
    """(rule check table or None, fundamentals or None). Theses without rules are not fetched."""
    if not record["rules"]:
        return [], None
    data = fundamentals_for(record["ticker"])
    return check_rules(record["rules"], data), data


def check_all(latest, bar_slot, on_progress=None):
    """Check every thesis, top to bottom. {ticker: (table, data)}.

    The progress bar is drawn in bar_slot only when at least one ticker has to be fetched,
    so clicking a checkbox (which reruns the page) does not flash it. on_progress(results)
    is called before the first check and after each one, to fill the table row by row."""
    results = {}
    if not latest:
        return results
    fetching = any(needs_fetch(record) for record in latest.values())
    if on_progress:
        on_progress(results)
    for number, (ticker, record) in enumerate(latest.items(), start=1):
        if fetching:
            bar_slot.progress((number - 1) / len(latest),
                              text=f"Checking rules: {ticker} ({number} of {len(latest)})")
        results[ticker] = check_thesis(record)
        if on_progress:
            on_progress(results)
    bar_slot.empty()
    if fetching or CHECKED_KEY not in st.session_state:
        st.session_state[CHECKED_KEY] = datetime.now(timezone.utc).strftime("%H:%M UTC")
    return results


def result_label(result):
    return overall_result(result[0])


def render_alerts(labels):
    """Alerts from {ticker: result label}."""
    review = [t for t, label in labels.items() if label == RESULT_REVIEW]
    unavailable = [t for t, label in labels.items() if label == RESULT_UNAVAILABLE]
    if review:
        st.error(f"Review your thesis: {', '.join(review)}. Open a thesis above to see "
                 "which rules no longer hold.")
    if unavailable:
        st.warning(f"No figures for {', '.join(unavailable)} right now, so their rules were "
                   "not checked. Try 'Refresh now' later.")


def render_refresh_row():
    checked = st.session_state.get(CHECKED_KEY)
    st.caption(f"Rules checked at {checked}. Figures are kept for 1 hour, EPS from annual "
               "reports for 24 hours." if checked else "Rules not checked yet.")
    if st.button("Refresh now", help="Fetch the latest Yahoo Finance figures again for every "
                                     "thesis. EPS from annual reports is kept for 24 hours."):
        refresh()
        st.rerun()


def render_rule_check(record):
    """Expander under the open thesis: one line per rule, with the reason for any n/a."""
    if needs_fetch(record):
        with st.spinner(f"Checking {record['ticker']}..."):
            table, data = check_thesis(record)
    else:
        table, data = check_thesis(record)
    label = overall_result(table)
    with st.expander(f"Rule check: :{COLOURS[label]}[{label}]", expanded=label == RESULT_REVIEW):
        st.caption("Checks the latest saved version of this thesis.")
        if label == RESULT_NOT_MONITORED:
            st.write("This thesis has no rules, so nothing is checked.")
            return
        if table is None:
            st.write(f"Could not get the latest figures for {record['ticker']}. "
                     "Try 'Refresh now' at the bottom of the page.")
            return
        for row in table:
            st.markdown(f"- :{STATUS_COLOURS[row['status']]}[{describe_row(row)}]")
        st.caption(f"Annual figures for the year ending {data['fiscal_year_end']} · "
                   f"source: {data['source']} · {data['data_mode']} data "
                   f"retrieved {data['as_of'][:16].replace('T', ' ')} UTC")
