"""Portfolio page (Person B): Add a stock at the top, the Portfolio and Watchlist tables
(portfolio_table.py), and Manage portfolio (remove holdings, clear, reset) at the bottom.

Add a stock uses the same company picker as New thesis, and Enter does not submit the
form. After a stock is added, a button offers to write its thesis (optional).
"""
import streamlit as st

from src.data_sources.company_list import company_list, picker_options
from src.storage.portfolio_store import (
    add_holding, load_portfolio, reset_portfolio_to_demo, save_portfolio, validate_holding)
from src.storage.thesis_store import latest_by_ticker, load_theses
from src.ui.company_picker import render_company_picker
from src.ui.navigation import open_stock, write_thesis
from src.ui.portfolio_table import money, render_portfolio_tables, shares_text

FLASH_KEY = "portfolio_message"
CONFIRM_KEY = "confirm_manage"
PICK_KEY = "add_company_pick"
TYPED_KEY = "add_typed_ticker"
REMOVE_KEY = "remove_holding"


def _flash(kind, text):
    """Keep a message ('success' or 'error') for the next rerun."""
    st.session_state[FLASH_KEY] = (kind, text)


def _show_flash():
    message = st.session_state.pop(FLASH_KEY, None)
    if message:
        kind, text = message
        getattr(st, kind)(text)


# --- add a stock ------------------------------------------------------------------

def _add_form(holdings, latest):
    """The form inside "Add a stock". Returns (ticker, shares, avg_cost) when submitted,
    else None."""
    companies = company_list()
    held = {h["ticker"] for h in holdings or []}
    # Enter must not submit: it would add the stock before the company is picked
    with st.form("add_holding_form", enter_to_submit=False, clear_on_submit=True):
        if companies:
            watchlist = [t for t in latest if t not in held]
            ticker = render_company_picker(
                picker_options(companies, first=watchlist), PICK_KEY, TYPED_KEY,
                help_text="US stocks listed on Nasdaq, NYSE or CBOE. Your watchlist stocks "
                          "come first. Adding a stock you already hold adds the shares and "
                          "averages the cost.",
                typed_in_expander=False)
        else:   # the SEC list could not be read: type the ticker
            ticker = st.text_input("Ticker", placeholder="AAPL", key=TYPED_KEY).strip()
        shares_col, cost_col = st.columns(2)
        shares = shares_col.number_input("Shares", min_value=0.0, step=1.0, format="%g",
                                          value=None, placeholder="e.g. 40")
        avg_cost = cost_col.number_input("Average cost (USD)", min_value=0.0, step=0.01,
                                         format="%.2f", value=None, placeholder="e.g. 170.00")
        submitted = st.form_submit_button("Add stock", type="primary")
    return (ticker, shares, avg_cost) if submitted else None


def _save_holding(ticker, shares, avg_cost):
    """Validate and save. Returns (saved ticker, None) or (None, error message)."""
    if not ticker:
        return None, "Choose a company or type a ticker first. Nothing was added."
    with st.spinner("Checking ticker..."):
        clean, error = validate_holding(
            {"ticker": ticker, "shares": shares, "avg_cost": avg_cost})
        merged = add_holding(clean) if clean else None
    if error:
        return None, error
    if merged is None:
        return None, ("Your saved portfolio could not be read, so nothing was added. Use "
                      "'Reset to demo portfolio' under Manage portfolio.")
    if not save_portfolio(merged):
        return None, "Your portfolio could not be saved. Nothing was changed."
    return clean["ticker"], None


def _render_added(ticker, latest):
    """Success line with the next step: write a thesis (optional) or open the stock."""
    text, button = st.columns([3, 1.3], vertical_alignment="center")
    text.success(f"{ticker} added to your portfolio.")
    if ticker in latest:
        button.button(f"Open {ticker}", on_click=open_stock, args=(ticker,), width="stretch")
    else:
        button.button(f"Write a thesis for {ticker}", icon=":material/arrow_forward:",
                      on_click=write_thesis, args=(ticker,), width="stretch",
                      help="Optional. Opens New thesis on the Thesis page with this "
                           "stock filled in.")


def render_add_stock(holdings, latest):
    """Collapsed under the page title; open when the portfolio is empty."""
    with st.expander("Add a stock", icon=":material/add:", expanded=not holdings):
        submitted = _add_form(holdings, latest)
    if submitted is None:
        return
    ticker, error = _save_holding(*submitted)
    if error:
        st.error(error)
    else:
        _render_added(ticker, latest)


# --- manage -------------------------------------------------------------------------

def removed_text(gone):
    """"KO (60 shares at $58.00), BR (40 shares at $170.00)": enough to add them again."""
    return ", ".join(f"{h['ticker']} ({shares_text(h['shares'])} shares at "
                     f"{money(h['avg_cost'])})" for h in gone)


def _remove(holdings):
    """Button callback: remove the holdings picked in the multiselect."""
    picked = set(st.session_state.get(REMOVE_KEY) or [])
    gone = [h for h in holdings if h["ticker"] in picked]
    if not gone:
        return
    if save_portfolio([h for h in holdings if h["ticker"] not in picked]):
        _flash("success", f"Removed {removed_text(gone)}. Add them again to undo. Their "
                          "theses, if any, are kept." if len(gone) > 1 else
                          f"Removed {removed_text(gone)}. Add it again to undo. Its thesis, "
                          "if any, is kept.")
    else:
        _flash("error", "Nothing was removed: the portfolio could not be saved.")
    st.session_state[REMOVE_KEY] = []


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


def render_manage_portfolio(holdings):
    with st.expander("Manage portfolio"):
        if holdings:
            st.markdown("**Remove holdings**")
            pick, button = st.columns([3, 1], vertical_alignment="bottom")
            pick.multiselect("Holdings to remove", [h["ticker"] for h in holdings],
                             key=REMOVE_KEY, placeholder="Choose one or more")
            button.button("Remove", on_click=_remove, args=(holdings,), width="stretch",
                          disabled=not st.session_state.get(REMOVE_KEY))
            st.caption("To change shares or cost, remove the holding and add it again.")
        st.markdown("**Whole portfolio**")
        st.checkbox("I confirm. This replaces my saved portfolio.", key=CONFIRM_KEY)
        confirmed = st.session_state.get(CONFIRM_KEY, False)
        col_clear, col_reset = st.columns(2)
        col_clear.button("Clear portfolio", on_click=_clear_portfolio, disabled=not confirmed)
        col_reset.button("Reset to demo portfolio", on_click=_reset_portfolio,
                         disabled=not confirmed)


def render_portfolio_page():
    _show_flash()
    st.subheader("Your portfolio")
    records = load_theses()
    latest = latest_by_ticker(records or [])
    render_add_stock(load_portfolio() or [], latest)
    holdings = load_portfolio()    # read again: a stock may have just been added
    if holdings is None:
        st.error("Your saved portfolio could not be read. Use 'Reset to demo portfolio' "
                 "under Manage portfolio to restore it.")
        render_manage_portfolio([])
        return
    if records is None:
        st.warning("Your saved theses could not be read, so no thesis results are shown. "
                   "Open the Thesis page to restore them.")
    render_portfolio_tables(holdings, records or [])
    render_manage_portfolio(holdings)
