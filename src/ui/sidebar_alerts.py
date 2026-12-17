"""Alerts in the sidebar, on every page (CONTRACT section 12).

A short summary only: one line per kind of alert with the tickers, and a button that opens
the most urgent thesis (review_order) on the tab that explains it. The details are under
All theses on the Thesis page.

When everything is already cached (switching tabs or theses, most clicks) the alerts are
drawn straight away, before the page, so they do not blink. When something has to be
fetched (first visit, "Refresh now") they are drawn after the page, so the page never waits
for them. Uses the same caches as the Thesis page.
"""
import streamlit as st

from src.analysis.alerts import review_order, ticker_alerts
from src.analysis.event_calcs import today_utc
from src.analysis.rule_checker import RESULT_REVIEW
from src.storage.thesis_store import latest_by_ticker, load_theses
from src.ui import events_panel
from src.ui.results_pages import check_thesis, needs_fetch, result_label
from src.ui.stock_page import (
    EVENTS_TAB, RULE_TAB, SELECTED_TICKER_KEY, STOCK_PAGE, STOCK_TAB_KEY)

PAGE_KEY = "page"            # key of the navigation radio in app.py
THESIS_PAGE = "Thesis"
PAGE_KEY = "page"            # key of the navigation radio in app.py
THESIS_PAGE = "Thesis"       # stock_page.py imports this when it opens New thesis


def _open(ticker, review):
    """Button callback: Stock page, this ticker, on the tab that explains the alert."""
    st.session_state[PAGE_KEY] = STOCK_PAGE
    st.session_state[SELECTED_TICKER_KEY] = ticker
    st.session_state[STOCK_TAB_KEY] = RULE_TAB if review else EVENTS_TAB


def collect(latest):
    """{ticker: ticker_alerts} for every thesis."""
    today = today_utc()
    return {ticker: ticker_alerts(
        result_label(check_thesis(record)) == RESULT_REVIEW,
        events_panel.events_for("actions", ticker), events_panel.events_for("filings", ticker),
        record["status"] == "purchased", today) for ticker, record in latest.items()}


def summary_lines(items):
    """Markdown lines: one per kind of alert, tickers in review_order."""
    order = review_order(items)
    kinds = [("review", "red", "Needs review"), ("soon", "orange", "Earnings soon"),
             ("filings", "blue", "New filing")]
    return [f":{colour}-badge[{name}] " + ", ".join(t for t in order if items[t][kind])
            for kind, colour, name in kinds if any(items[t][kind] for t in order)]


def ready():
    """True when the alerts can be drawn without downloading anything."""
    latest = latest_by_ticker(load_theses() or [])
    return not (any(needs_fetch(r) for r in latest.values())
                or any(events_panel.needs_fetch(kind, t) for t in latest
                       for kind in ("actions", "filings")))


def render_waiting(slot):
    """Placeholder while the page loads what the alerts need."""
    with slot.container():
        st.subheader("Alerts")
        st.caption("Checking your theses...")


def render_sidebar_alerts(slot, page):
    with slot.container():
        st.subheader("Alerts")
        latest = latest_by_ticker(load_theses() or [])
        if not latest:
            st.caption("No theses yet.")
            return
        items = collect(latest)
        order = review_order(items)
        if not order:
            st.caption("Nothing needs your attention right now.")
            return
        st.markdown("  \n".join(summary_lines(items)))
        first = order[0]
        st.button(f"Review {first}", icon=":material/arrow_forward:", width="stretch",
                  on_click=_open, args=(first, items[first]["review"]), type="primary",
                  help="Opens the most urgent thesis: rules that no longer hold first, then "
                       "the most alerts, purchased before considering, the nearest earnings "
                       "date and the newest filing.")
        st.caption("Details under All theses on the Thesis page.")
