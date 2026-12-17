"""Portfolio and Watchlist tables on the Portfolio page (CONTRACT section 13, Portfolio page).

Portfolio: one row per holding with shares, average cost, cost basis (shares x average cost),
the rule check result of its thesis and one action button. Rows that need attention come
first: Needs review, Data unavailable, Pass with missing data, Pass, Not monitored, then
holdings without a thesis. Watchlist: theses of stocks that are not held.

Buttons: Review opens the Stock page on Rule check, Open opens it on Overview, Write thesis
opens New thesis with the ticker filled in. Results already kept are shown straight away.
A thesis whose figures still have to be fetched says "Checking…" until its check is done;
the rows are redrawn as each one finishes and the buttons are added in the last drawing
(a button can only be drawn once per run).
"""
import streamlit as st

from src.analysis.rule_checker import (
    RESULT_NOT_MONITORED, RESULT_PARTIAL, RESULT_PASS, RESULT_REVIEW, RESULT_UNAVAILABLE)
from src.data_sources.company_list import display_name
from src.storage.thesis_store import latest_by_ticker
from src.ui.navigation import RULE_TAB, open_stock, write_thesis
from src.ui.results_pages import COLOURS, check_thesis, needs_fetch, result_label
from src.ui.thesis_help import position

CHECKING = "Checking…"
NO_THESIS = "No thesis yet"
ORDER = [RESULT_REVIEW, RESULT_UNAVAILABLE, RESULT_PARTIAL, RESULT_PASS, RESULT_NOT_MONITORED,
         CHECKING, NO_THESIS]
PORTFOLIO_WIDTHS = [2.4, 0.7, 0.95, 1.1, 1.5, 1.45]   # the last column fits "Write thesis"
WATCHLIST_WIDTHS = [2.4, 2.75, 1.5, 1.45]       # the Thesis column lines up with the one above
# A thesis status that does not match the portfolio, said from where the user is looking
MISMATCH_NOTES = {"considering": "⚠ Thesis says Considering", "purchased": "⚠ Thesis says Purchased"}
MISMATCH_HELP = {"considering": "You hold this stock, but its thesis status is Considering.",
                 "purchased": "Its thesis status is Purchased, but it is not in your portfolio."}
PORTFOLIO_HEADERS = ["Stock", "Shares", "Avg cost", "Cost basis", "Thesis", ""]
WATCHLIST_HEADERS = ["Stock", "Status", "Thesis", ""]


def thesis_label(record, results):
    """Result label of a thesis, CHECKING while its figures are being fetched, NO_THESIS
    when there is no thesis."""
    if record is None:
        return NO_THESIS
    result = results.get(record["ticker"])
    return CHECKING if result is None else result_label(result)


def by_urgency(rows):
    """Rows sorted by ORDER of their "label"; the same label keeps the original order."""
    return sorted(rows, key=lambda row: ORDER.index(row["label"]))


def portfolio_rows(holdings, latest, results):
    """One dict per holding: ticker, shares, avg_cost, cost_basis, label, record."""
    rows = [{"ticker": h["ticker"], "shares": h["shares"], "avg_cost": h["avg_cost"],
             "cost_basis": h["shares"] * h["avg_cost"], "record": latest.get(h["ticker"]),
             "label": thesis_label(latest.get(h["ticker"]), results)} for h in holdings]
    return by_urgency(rows)


def watchlist_rows(latest, held, results):
    """One dict per thesis of a stock that is not held: ticker, record, label."""
    rows = [{"ticker": t, "record": r, "label": thesis_label(r, results)}
            for t, r in latest.items() if t not in held]
    return by_urgency(rows)


def shares_text(shares):
    """12.5 -> "12.5", 200.0 -> "200", 1234.5678 -> "1,234.5678"."""
    return f"{shares:,.4f}".rstrip("0").rstrip(".")


def money(value):
    """"\\$4,000.00": the dollar sign is escaped so Markdown does not read it as maths."""
    return f"\\${value:,.2f}"


def badge(label):
    return f":{COLOURS.get(label, 'gray')}-badge[{label}]"


def action(row):
    """(button label, callback, args) for a row."""
    if row["label"] == NO_THESIS:
        return "Write thesis", write_thesis, (row["ticker"],)
    if row["label"] == RESULT_REVIEW:
        return "Review", open_stock, (row["ticker"], RULE_TAB)
    return "Open", open_stock, (row["ticker"],)


def mismatch_note(record, held):
    """Orange note under the stock when its thesis status does not match the portfolio,
    or "". position() says the same for the Thesis page ("⚠ Already on Portfolio page"),
    which reads oddly on the Portfolio page itself."""
    if record is None or not position(record, held).startswith("⚠"):
        return ""
    return MISMATCH_NOTES[record["status"]]


def _stock_cell(row, held):
    name = display_name(row["ticker"])
    text = f"**{row['ticker']}**" + (f" · :gray[{name}]" if name else "")
    note = mismatch_note(row["record"], held)
    if note:
        text += f"  \n:orange[{note}]"
    status = (row["record"] or {}).get("status")
    st.markdown(text, help=(f"{MISMATCH_HELP[status]} Open the stock and change the status on "
                            "its Thesis tab.") if note else None)


def _button(column, row, with_buttons):
    if not with_buttons:
        return
    label, callback, args = action(row)
    column.button(label, key=f"row_{row['ticker']}", on_click=callback, args=args,
                  width="stretch", type="primary" if label == "Review" else "secondary")


def _header(widths, headers):
    for column, text in zip(st.columns(widths), headers):
        column.caption(text)


def _portfolio_table(rows, held, with_buttons):
    with st.container(border=True):
        _header(PORTFOLIO_WIDTHS, PORTFOLIO_HEADERS)
        for row in rows:
            stock, shares, cost, basis, thesis, button = st.columns(
                PORTFOLIO_WIDTHS, vertical_alignment="center")
            with stock:
                _stock_cell(row, held)
            shares.markdown(shares_text(row["shares"]))
            cost.markdown(money(row["avg_cost"]))
            basis.markdown(money(row["cost_basis"]))
            thesis.markdown(badge(row["label"]))
            _button(button, row, with_buttons)


def _watchlist_table(rows, held, with_buttons):
    with st.container(border=True):
        _header(WATCHLIST_WIDTHS, WATCHLIST_HEADERS)
        for row in rows:
            stock, status, thesis, button = st.columns(WATCHLIST_WIDTHS,
                                                       vertical_alignment="center")
            with stock:
                _stock_cell(row, held)
            status.markdown(row["record"]["status"].capitalize())
            thesis.markdown(badge(row["label"]))
            _button(button, row, with_buttons)


def _draw(slot, holdings, latest, results, with_buttons):
    held = {h["ticker"] for h in holdings}
    with slot.container():
        if holdings:
            _portfolio_table(portfolio_rows(holdings, latest, results), held, with_buttons)
        else:
            st.info("Your portfolio is empty. Add a stock above.")
        st.subheader("Watchlist")
        watchlist = watchlist_rows(latest, held, results)
        if watchlist:
            _watchlist_table(watchlist, held, with_buttons)
        else:
            st.caption("No watchlist stocks. Write a thesis for a stock you are considering "
                       "on the Thesis page.")


def render_portfolio_tables(holdings, records):
    """Both tables. Kept results are shown at once; theses still to fetch are checked one
    by one (same caches as the Thesis page and the sidebar, so nothing is fetched twice)."""
    latest = latest_by_ticker(records)
    results = {t: check_thesis(r) for t, r in latest.items() if not needs_fetch(r)}
    pending = [r for r in latest.values() if needs_fetch(r)]
    slot = st.empty()
    for record in pending:
        _draw(slot, holdings, latest, results, with_buttons=False)
        results[record["ticker"]] = check_thesis(record)
    _draw(slot, holdings, latest, results, with_buttons=True)
