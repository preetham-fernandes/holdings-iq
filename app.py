"""HoldingsIQ - entry point. Start with: streamlit run app.py"""
import logging
from src.llm.client import gemini_key_present
import streamlit as st

from src.storage.portfolio_store import initialize_portfolio
from src.storage.thesis_store import initialize_theses
from src.ui.input_pages import render_portfolio_page
from src.ui.thesis_pages import render_thesis_page

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

# Only implemented pages are listed. Later stages add entries here.
PAGES = {"Portfolio": render_portfolio_page, "Thesis": render_thesis_page}


def render_sidebar():
    """App name, navigation and informational (non-blocking) system status."""
    st.sidebar.title("HoldingsIQ")
    page = st.sidebar.radio("Navigation", list(PAGES))
    st.sidebar.divider()
    st.sidebar.subheader("System status")
    st.sidebar.write("Storage: local JSON files")
    st.sidebar.write("Gemini API key: not checked")
    st.sidebar.write("Gemini API key: " + ("configured" if gemini_key_present() else "missing"))
    return page


def main():
    st.set_page_config(page_title="HoldingsIQ")
    page = render_sidebar()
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
    PAGES[page]()


main()