"""HoldingsIQ - entry point. Start with: streamlit run app.py"""
import logging

import streamlit as st

from src.storage.portfolio_store import initialize_portfolio
from src.ui.input_pages import render_portfolio_page

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

# Only implemented pages are listed. Later stages add entries here.
PAGES = {"Portfolio": render_portfolio_page}


def render_sidebar():
    """App name, navigation and informational (non-blocking) system status."""
    st.sidebar.title("HoldingsIQ")
    page = st.sidebar.radio("Navigation", list(PAGES))
    st.sidebar.divider()
    st.sidebar.subheader("System status")
    st.sidebar.write("Storage: local JSON files")
    st.sidebar.write("Gemini API key: not checked")
    return page


def main():
    page = render_sidebar()
    if not initialize_portfolio():
        st.error("HoldingsIQ could not prepare your portfolio file. "
                 "Check the terminal log for details.")
        st.stop()
    st.title("HoldingsIQ")
    st.caption("Stay invested. Stay informed.")
    PAGES[page]()


main()