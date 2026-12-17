"""The "Company or ticker" picker, shared by New thesis (Thesis page) and Add a stock
(Portfolio page), so both behave the same (CONTRACT section 10).

Type part of a company name or a ticker and pick from the SEC list (company_list.py). A
ticker that is not in the list can be typed in a separate box, which is used instead of
the pick. The forms around the picker use enter_to_submit=False, so Enter never saves.
"""
import streamlit as st

from src.data_sources.company_list import option_label, ticker_from_option

PLACEHOLDER = "Type a company name or ticker, like Tesla or TSLA"
TYPED_LABEL = "Not in the list? Type the ticker"


def prefill(ticker, companies, options, pick_key, typed_key):
    """Fill the picker (or, for a ticker that is not in the list, the typed box) with a
    ticker sent from another page. Must run before the two widgets are drawn."""
    label = option_label(ticker, dict(companies).get(ticker))
    if label in options:
        st.session_state[pick_key] = label
        st.session_state[typed_key] = ""
    else:
        st.session_state[pick_key] = None
        st.session_state[typed_key] = ticker


def render_company_picker(options, pick_key, typed_key, help_text, typed_in_expander=True):
    """The picker and the typed box. Returns the ticker to use ("" when neither is filled).
    typed_in_expander=False draws the typed box in the open, for pickers that are already
    inside an expander (Streamlit does not allow an expander inside another)."""
    choice = st.selectbox("Company or ticker", options, index=None, filter_mode="contains",
                          key=pick_key, placeholder=PLACEHOLDER, help=help_text)
    typed_help = "Used instead of the company picked above."
    if typed_in_expander:
        with st.expander(TYPED_LABEL, expanded=bool(st.session_state.get(typed_key))):
            typed = st.text_input("Ticker", placeholder="TSLA", key=typed_key, help=typed_help)
    else:
        typed = st.text_input(TYPED_LABEL, placeholder="TSLA", key=typed_key, help=typed_help)
    return typed.strip() or ticker_from_option(choice)
