"""Cards on the Portfolio page (CONTRACT section 13, Stock page and cards).

Two groups under the portfolio table: Portfolio holdings (everything on the Portfolio page,
with or without a thesis) and Watchlist (theses for stocks that are not held, "considering"
ones and "purchased" ones that are not on the Portfolio page, which get a warning label).
A card shows the ticker, the company name, the kept rule check result and an Open button
that opens the Stock page. Cards never wait for a fetch: they only read what is already kept.
"""
import streamlit as st

from src.storage.portfolio_store import load_portfolio
from src.storage.thesis_store import latest_by_ticker, load_theses
from src.ui.results_pages import COLOURS, check_thesis, needs_fetch, result_label
from src.ui.sidebar_alerts import PAGE_KEY
from src.ui.stock_page import SELECTED_TICKER_KEY, STOCK_PAGE
from src.ui.thesis_help import position
from src.validation.tickers import company_name

COLUMNS = 3
NOT_CHECKED = ":gray-badge[Not checked yet]"
NO_THESIS = ":gray-badge[No thesis yet]"


def _open(ticker):
    """Button callback: the Stock page with this ticker."""
    st.session_state[PAGE_KEY] = STOCK_PAGE
    st.session_state[SELECTED_TICKER_KEY] = ticker


def card_groups(holdings, latest):
    """([(ticker, thesis or None)] for the holdings in portfolio order,
    [(ticker, thesis)] for theses of stocks that are not held, in thesis order)."""
    held = [h["ticker"] for h in holdings]
    portfolio = [(t, latest.get(t)) for t in dict.fromkeys(held)]
    watchlist = [(t, record) for t, record in latest.items() if t not in held]
    return portfolio, watchlist


def result_badge(record):
    """Badge for the kept rule check result of one thesis; nothing is fetched."""
    if record is None:
        return NO_THESIS
    if needs_fetch(record):
        return NOT_CHECKED
    label = result_label(check_thesis(record))
    return f":{COLOURS[label]}-badge[{label}]"


def _card(ticker, record, held):
    with st.container(border=True):
        st.markdown(f"**{ticker}**")
        st.caption(company_name(ticker, fetch=False) or "\u00a0")   # keeps the buttons level
        st.markdown(result_badge(record))
        if record is not None:
            st.caption(position(record, held))
        st.button("Open", key=f"open_stock_{ticker}", on_click=_open, args=(ticker,),
                  width="stretch")


def _grid(items, held):
    for start in range(0, len(items), COLUMNS):
        for column, (ticker, record) in zip(st.columns(COLUMNS), items[start:start + COLUMNS]):
            with column:
                _card(ticker, record, held)


def render_holding_cards():
    """Both groups of cards. Shows nothing when the portfolio file cannot be read (the
    portfolio table above already says so)."""
    holdings = load_portfolio()
    records = load_theses()
    if holdings is None or records is None:
        return
    portfolio, watchlist = card_groups(holdings, latest_by_ticker(records))
    held = {h["ticker"] for h in holdings}
    st.subheader("Portfolio holdings")
    if portfolio:
        _grid(portfolio, held)
    else:
        st.caption("No holdings yet. Add one above.")
    st.subheader("Watchlist")
    if watchlist:
        _grid(watchlist, held)
    else:
        st.caption("No watchlist stocks. Write a thesis for a stock you are considering on the "
                   "Thesis page.")