"""Stock page (CONTRACT section 13, Stock page and cards).

One holding or watchlist stock in one place: a header (company, sector, last close, rule check
result, next event) and six tabs. Overview (price comparison chart and current figures),
Thesis, Rule check and Version history reuse the views of the Thesis page, so they always
run; Events and filings and News only run while their tab is open. A holding without a thesis
has an Overview, Events and filings and News, and a button that opens the Thesis page on
"New thesis". Open it from the Portfolio cards or the sidebar Review button by setting
SELECTED_TICKER_KEY (and STOCK_TAB_KEY) before the page runs.
"""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from config.metrics import METRIC_NAMES, METRICS
from src.analysis.rule_checker import overall_result
from src.data_sources.company_list import option_label
from src.storage.portfolio_store import load_portfolio
from src.storage.thesis_store import latest_by_ticker, load_theses
from src.ui import events_panel
from src.ui.events_tab import render_events_tab
from src.ui.news_tab import render_news_tab
from src.ui.results_pages import COLOURS, checked, figures_for, refresh
from src.ui.stock_chart import price_for, render_stock_chart, sector_for
from src.ui.thesis_help import render_status_mismatch
from src.ui.thesis_history import render_history
from src.ui.thesis_pages import NEW, PENDING_KEY, render_editor, render_lazy, render_rule_check_tab
from src.validation.thesis_rules import is_percent, to_display
from src.validation.tickers import company_name
from src.ui.thesis_pages import (
    NEW, PENDING_KEY, PREFILL_KEY, render_editor, render_lazy, render_rule_check_tab)

STOCK_PAGE = "Stock"                    # name of the page in the navigation radio
SELECTED_TICKER_KEY = "selected_ticker"
STOCK_TAB_KEY = "stock_tab"
STOCK_TABS = ["Overview", "Thesis", "Rule check", "Events and filings", "News",
              "Version history"]
RULE_TAB, EVENTS_TAB = STOCK_TABS[2], STOCK_TABS[3]
LAST_TICKER_KEY = "last_stock"          # plain value: widget keys are dropped when the page is left


def _write_thesis(ticker):
    """Button callback: the Thesis page on New thesis, with this ticker filled in."""
    from src.ui.sidebar_alerts import PAGE_KEY, THESIS_PAGE   # sidebar_alerts imports this module
    st.session_state[PAGE_KEY] = THESIS_PAGE
    st.session_state[PENDING_KEY] = NEW
    st.session_state[PREFILL_KEY] = ticker


def _select_ticker(tickers):
    """The selector; the stock opened last is shown again when the page is opened later."""
    if st.session_state.get(SELECTED_TICKER_KEY) not in tickers:
        last = st.session_state.get(LAST_TICKER_KEY)
        st.session_state[SELECTED_TICKER_KEY] = last if last in tickers else tickers[0]
    choice = st.selectbox("Stock", tickers, key=SELECTED_TICKER_KEY,
                          format_func=lambda t: option_label(t, company_name(t, fetch=False)))
    st.session_state[LAST_TICKER_KEY] = choice
    return choice


def _price_text(price):
    """"Price $214.12 (16 Dec 2026, 21:03 UTC)", with ", saved copy" when it is not live."""
    if price is None:
        return "Price not available"
    try:
        moment = datetime.fromisoformat(price["as_of"]).astimezone(timezone.utc)
        when = f"{moment.day} {moment:%b} {moment.year}, {moment:%H:%M} UTC"
    except ValueError:
        when = price["as_of"]
    saved = ", saved copy" if price["data_mode"] == "fallback" else ""
    return f"Price \\${price['price']:,.2f} ({when}{saved})"


def _next_event_text(ticker):
    if events_panel.needs_fetch("actions", ticker):
        with st.spinner(f"Loading event dates for {ticker}..."):
            actions = events_panel.events_for("actions", ticker)
    else:
        actions = events_panel.events_for("actions", ticker)
    return events_panel.next_event_text(actions)


def _render_header(ticker, current, label):
    name, sector = company_name(ticker), sector_for(ticker)
    line = f"**{ticker}**" + (f" · {name}" if name else "")
    line += f" · {sector['sector']}" if sector else ""
    line += f" · {_price_text(price_for(ticker))}"
    badge = f":{COLOURS[label]}-badge[{label}]" if current else ":gray-badge[No thesis yet]"
    st.markdown(f"{line}  \nRule check {badge} · Next event: {_next_event_text(ticker)}")


def _value_text(metric, value):
    if value is None:
        return "n/a"
    return f"{to_display(metric, value):.2f}{'%' if is_percent(metric) else 'x'}"


def _render_figures(ticker):
    st.markdown("**Current figures**")
    data = figures_for(ticker)
    if data is None:
        st.caption(f"Could not get the latest figures for {ticker}. Try 'Refresh now' below.")
        return
    rows = [{"Metric": METRICS[m]["label"], "Latest": _value_text(m, data["metrics"][m]),
             "Note": data["notes"].get(m, "")} for m in METRIC_NAMES]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(f"Annual figures for the year ending {data['fiscal_year_end']}; the P/E uses the "
               f"last 4 quarters · source: {data['source']} · {data['data_mode']} data "
               f"retrieved {data['as_of'][:16].replace('T', ' ')} UTC")


def _render_no_thesis(ticker, what):
    st.caption(f"No thesis for {ticker} yet, so there {what}.")


def _render_thesis_tab(ticker, current, latest, held):
    if current is None:
        st.info(f"You have not written a thesis for {ticker} yet.")
        st.button(f"Write a thesis for {ticker}", on_click=_write_thesis, args=(ticker,),
                  type="primary", key=f"write_thesis_{ticker}")
        return
    render_status_mismatch(current, held)
    render_editor(current, latest)


def _render_refresh_row():
    st.caption("Figures, event dates, price histories and company news are kept for 1 hour, "
               "SEC filings for 6 hours. The sector (7 days) and industry news (6 hours) are "
               "not cleared by Refresh now.")
    if st.button("Refresh now", key="stock_refresh",
                 help="Fetch the latest figures, event dates, SEC filings, prices and company "
                      "news again."):
        refresh()
        st.rerun()


def render_stock_page():
    st.subheader("Stock")
    records = load_theses()
    if records is None:
        st.error("Your saved theses could not be read. Open the Thesis page and use 'Replace "
                 "all theses with demo theses' to restore them.")
        return
    latest = latest_by_ticker(records)
    holdings = load_portfolio()
    held = {h["ticker"] for h in holdings} if holdings is not None else None
    tickers = list(dict.fromkeys([h["ticker"] for h in holdings or []] + list(latest)))
    if not tickers:
        st.info("Add a holding on the Portfolio page or write a thesis first, then open it here.")
        return
    ticker = _select_ticker(tickers)
    current = latest.get(ticker)
    result = checked(current) if current else None
    label = overall_result(result[0]) if result else None
    _render_header(ticker, current, label)
    overview, thesis, rule_check, events, news, history = st.tabs(
        STOCK_TABS, key=STOCK_TAB_KEY, on_change="rerun")
    with overview:
        render_stock_chart(ticker)
        _render_figures(ticker)
    with thesis:
        _render_thesis_tab(ticker, current, latest, held)
    with rule_check:
        if current:
            render_rule_check_tab(current, result)
        else:
            _render_no_thesis(ticker, "are no rules to check")
    with events:
        render_lazy(events, lambda: render_events_tab(current or {"ticker": ticker}, label),
                    f"Loading events and filings for {ticker}...")
    with news:
        render_lazy(news, lambda: render_news_tab(ticker), f"Loading news for {ticker}...")
    with history:
        if current:
            render_history(records, ticker)
        else:
            _render_no_thesis(ticker, "is no version history")
    _render_refresh_row()