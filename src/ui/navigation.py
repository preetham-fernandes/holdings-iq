"""Moving between pages (CONTRACT section 13, navigation).

The page names, the session state keys that open a stock or a new thesis, and the button
callbacks that use them, in one place so the pages do not import each other for this.

A button callback runs before the page is drawn, so it can set the keys straight away.
Code that runs after the navigation radio is drawn (for example after a form is saved)
must use request_page instead: app.py applies the request at the start of the next run.
"""
import streamlit as st

PAGE_KEY = "page"                       # key of the navigation radio in app.py
PENDING_PAGE_KEY = "pending_page"       # page to open on the next run (see request_page)
PORTFOLIO_PAGE, STOCK_PAGE, THESIS_PAGE = "Portfolio", "Stock", "Thesis"

SELECTED_TICKER_KEY = "selected_ticker"  # the stock shown on the Stock page
STOCK_TAB_KEY = "stock_tab"              # the open tab on the Stock page
STOCK_TABS = ["Overview", "Thesis", "Rule check", "Events and filings", "News",
              "Thesis history"]
OVERVIEW_TAB, THESIS_TAB, RULE_TAB, EVENTS_TAB = STOCK_TABS[:4]

PREFILL_KEY = "thesis_prefill_ticker"    # ticker to fill in on the New thesis form


def open_stock(ticker, tab=OVERVIEW_TAB):
    """Button callback: the Stock page with this ticker, on this tab."""
    st.session_state[PAGE_KEY] = STOCK_PAGE
    st.session_state[SELECTED_TICKER_KEY] = ticker
    st.session_state[STOCK_TAB_KEY] = tab


def write_thesis(ticker):
    """Button callback: the Thesis page with this ticker filled in on New thesis."""
    st.session_state[PAGE_KEY] = THESIS_PAGE
    st.session_state[PREFILL_KEY] = ticker


def request_page(page, ticker=None, tab=None):
    """Open a page on the next run, from code that runs after the navigation radio is
    drawn. Call st.rerun() afterwards."""
    st.session_state[PENDING_PAGE_KEY] = (page, ticker, tab)


def apply_requested_page():
    """Called by app.py before the navigation radio is drawn."""
    request = st.session_state.pop(PENDING_PAGE_KEY, None)
    if request is None:
        return
    page, ticker, tab = request
    st.session_state[PAGE_KEY] = page
    if ticker is not None:
        st.session_state[SELECTED_TICKER_KEY] = ticker
    if tab is not None:
        st.session_state[STOCK_TAB_KEY] = tab
