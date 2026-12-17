"""Portfolio input page (Person B): add-holding form, portfolio table, clear and reset."""
import streamlit as st

from src.storage.portfolio_store import (
    add_holding, load_portfolio, reset_portfolio_to_demo, save_portfolio, validate_holding)
from src.ui.holding_cards import render_holding_cards

FLASH_KEY = "portfolio_message"
CONFIRM_KEY = "confirm_manage"


def _flash(kind, text):
    """Keep a message ('success' or 'error') for the next rerun."""
    st.session_state[FLASH_KEY] = (kind, text)


def _show_flash():
    message = st.session_state.pop(FLASH_KEY, None)
    if message:
        kind, text = message
        getattr(st, kind)(text)


def render_add_holding_form():
    st.subheader("Add a holding")
    with st.form("add_holding_form"):
        ticker = st.text_input("Ticker", placeholder="e.g. AAPL")
        shares = st.number_input("Shares", min_value=0.0, step=1.0, format="%.4f")
        avg_cost = st.number_input("Average cost (USD)", min_value=0.0, step=0.01, format="%.2f")
        submitted = st.form_submit_button("Add holding")
    if not submitted:
        return
    with st.spinner("Checking ticker..."):
        clean, error = validate_holding(
            {"ticker": ticker, "shares": shares, "avg_cost": avg_cost})
        merged = add_holding(clean) if clean else None
    if error:
        st.error(error)
    elif merged is None:
        st.error("Your saved portfolio could not be read, so nothing was added. "
                 "Use 'Reset to demo portfolio' below.")
    elif not save_portfolio(merged):
        st.error("Your portfolio could not be saved. Nothing was changed.")
    else:
        st.success(f"Saved {clean['ticker']}.")


def render_portfolio_table():
    st.subheader("Your portfolio")
    holdings = load_portfolio()
    if holdings is None:
        st.error("Your saved portfolio could not be read. "
                 "Use 'Reset to demo portfolio' below to restore it.")
    elif not holdings:
        st.info("Your portfolio is empty. Add a holding above.")
    else:
        st.dataframe(holdings, hide_index=True)


def _clear_portfolio():
    if save_portfolio([]):
        _flash("success", "Portfolio cleared.")
    else:
        _flash("error", "The portfolio could not be cleared.")
    st.session_state[CONFIRM_KEY] = False


def _reset_portfolio():
    if reset_portfolio_to_demo():
        _flash("success", "Portfolio reset to the demo portfolio.")
    else:
        _flash("error", "The demo portfolio could not be restored.")
    st.session_state[CONFIRM_KEY] = False


def render_manage_portfolio():
    with st.expander("Manage portfolio"):
        st.checkbox("I confirm. This replaces my saved portfolio.", key=CONFIRM_KEY)
        confirmed = st.session_state.get(CONFIRM_KEY, False)
        col_clear, col_reset = st.columns(2)
        col_clear.button("Clear portfolio", on_click=_clear_portfolio, disabled=not confirmed)
        col_reset.button("Reset to demo portfolio", on_click=_reset_portfolio,
                         disabled=not confirmed)


def render_portfolio_page():
    _show_flash()
    render_add_holding_form()
    render_portfolio_table()
    render_holding_cards()
    render_manage_portfolio()