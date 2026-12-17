"""HoldingsIQ - entry point. Start with: streamlit run app.py"""
import logging

import streamlit as st

from src.llm.client import gemini_key_present
from src.storage.portfolio_store import initialize_portfolio
from src.storage.thesis_store import initialize_theses
from src.ui import sidebar_alerts
from src.ui.input_pages import render_portfolio_page
from src.ui.navigation import (
    PAGE_KEY, PORTFOLIO_PAGE, STOCK_PAGE, THESIS_PAGE, apply_requested_page)
from src.ui.stock_page import render_stock_page
from src.ui.thesis_pages import render_thesis_page

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

PAGES = {PORTFOLIO_PAGE: render_portfolio_page, STOCK_PAGE: render_stock_page,
         THESIS_PAGE: render_thesis_page}


def render_sidebar():
    """App name, navigation, a slot for alerts (filled after the page) and informational
    (non-blocking) system status. The radio has a key so buttons can switch pages."""
    apply_requested_page()   # a page asked for after a save (navigation.request_page)
    st.sidebar.title("HoldingsIQ")
    page = st.sidebar.radio("Navigation", list(PAGES), key=PAGE_KEY)
    st.sidebar.divider()
    alerts_slot = st.sidebar.empty()
    st.sidebar.divider()
    st.sidebar.subheader("System status")
    st.sidebar.write("Storage: local JSON files")
    st.sidebar.write("Gemini API key: " + ("configured" if gemini_key_present() else "missing"))
    return page, alerts_slot


def main():
    st.set_page_config(page_title="HoldingsIQ")
    page, alerts_slot = render_sidebar()
    if not initialize_portfolio():
        st.error("HoldingsIQ could not prepare your portfolio file. "
                 "Check the terminal log for details.")
        st.stop()
    if not initialize_theses():
        st.error("HoldingsIQ could not prepare your theses file. "
                 "Check the terminal log for details.")
        st.stop()
    st.title("HoldingsIQ")
    st.caption("Stay invested. Stay informed.")
    if sidebar_alerts.ready():     # all cached: draw now, so the alerts do not blink
        sidebar_alerts.render_sidebar_alerts(alerts_slot, page)
        PAGES[page]()
    else:                          # something to fetch: the page first, then the alerts
        sidebar_alerts.render_waiting(alerts_slot)
        PAGES[page]()
        sidebar_alerts.render_sidebar_alerts(alerts_slot, page)


main()