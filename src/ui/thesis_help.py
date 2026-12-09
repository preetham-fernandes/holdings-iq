"""Help on the Thesis page: the 'How rules work' guide and the Position labels.
Metric names and descriptions come from metrics.py."""
import streamlit as st

from config.metrics import METRICS
from src.storage.thesis_store import status_mismatch


def render_rules_guide(metric_options):
    """metric_options: {metric name: label shown in the editor, e.g. "ROE (%)"}."""
    with st.expander("How rules work"):
        st.markdown(
            "A rule is a condition that should **stay true** while you hold the stock, "
            "for example *Revenue growth > 5%*. Once rule checking runs, any rule that "
            "no longer holds marks the thesis for review.")
        st.markdown("\n".join(
            f"- **{option}**: {METRICS[metric]['description']}."
            for metric, option in metric_options.items()))
        st.markdown(
            "**Typing values:** percentages as plain numbers (15 means 15%), "
            "P/E and debt to equity as a multiple (1.5 means 1.5x).\n\n"
            "**Editing the table:** use **+** under the table to add a row. To delete a row, "
            "tick the box on its left and use the bin icon above the table.\n\n"
            "**Checking:** rules are checked against the latest figures each time this page "
            "opens (kept for 1 hour). Values are compared as they are, so a loss-making company "
            "has a negative P/E and passes *Trailing P/E < 40x*. Add *Trailing P/E > 0x* if the "
            "company must be profitable.\n\n"
            "**Not saved:** a row with a missing field, or two rules on the same metric "
            "that cannot both be true (e.g. ROE > 20% and ROE < 10%).\n\n"
            "**Saved with a warning:** a percentage above 100% or below -100%, a negative "
            "P/E or debt to equity limit, a rule made redundant by another one, or a status "
            "that does not match your portfolio.")


def position(record, held):
    """Short Position label. held is the set of tickers on the Portfolio page, or None."""
    if held is None:  # portfolio could not be read
        return record["status"].capitalize()
    in_portfolio = record["ticker"] in held
    if record["status"] == "purchased":
        return "Held" if in_portfolio else "⚠ Not on Portfolio page"
    return "⚠ Already on Portfolio page" if in_portfolio else "Watchlist"


def render_status_mismatch(record, held):
    """Warning with the fix, shown above the form of the open thesis."""
    if held is not None:
        message = status_mismatch(record["ticker"], record["status"], held)
        if message:
            st.warning(message)
