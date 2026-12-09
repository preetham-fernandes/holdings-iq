"""Thesis page: open or write a thesis, its rule check and version history, the overview of
all theses with their results, and clear/reset.

Rules are entered by hand for now. Converting the thesis text into rules with Gemini
(thesis_to_rules) is added in a later stage.
"""
import math

import pandas as pd
import streamlit as st

from config.metrics import ALLOWED_OPERATORS, METRIC_NAMES, METRICS
from src.storage.portfolio_store import load_portfolio
from src.storage.thesis_store import (
    clear_theses, load_theses, reset_theses_to_demo, save_thesis, status_mismatch,
    validate_thesis)
from src.ui.results_pages import (
    check_all, render_alerts, render_refresh_row, render_rule_check, result_label)
from src.ui.thesis_history import render_history, rules_text, when
from src.ui.thesis_help import position, render_rules_guide, render_status_mismatch
from src.validation.thesis_rules import (
    STATUSES, from_display, is_percent, to_display)
from src.validation.tickers import normalise_ticker

FLASH_KEY = "thesis_messages"
CONFIRM_KEY = "confirm_manage_theses"
SELECT_KEY = "thesis_select"
PENDING_KEY = "thesis_pending_select"
NEW = "+ New thesis"
NOT_SAVED = " Nothing was saved."
LAST_RESULTS_KEY = "last_rule_results"   # shown greyed out while rules are re-checked
COLUMNS = ["Metric", "Operator", "Value"]
# Editor labels carry the unit the user types in, e.g. "Revenue growth (%)".
METRIC_OPTION = {m: f"{METRICS[m]['label']} ({'%' if is_percent(m) else 'x'})"
                 for m in METRIC_NAMES}
OPTION_METRIC = {option: m for m, option in METRIC_OPTION.items()}


def _flash(*messages):
    """Keep (kind, text) messages for the next rerun."""
    st.session_state[FLASH_KEY] = list(messages)


def _show_flash():
    for kind, text in st.session_state.pop(FLASH_KEY, []):
        getattr(st, kind)(text)


def _latest_by_ticker(records):
    latest = {}
    for record in records:
        if record["ticker"] not in latest or record["version"] > latest[record["ticker"]]["version"]:
            latest[record["ticker"]] = record
    return dict(sorted(latest.items()))


# --- choosing and editing a thesis -----------------------------------------

def render_selector(latest):
    options = [NEW] + list(latest)
    pending = st.session_state.pop(PENDING_KEY, None)
    if pending in options:
        st.session_state[SELECT_KEY] = pending
    elif st.session_state.get(SELECT_KEY) not in options:
        st.session_state[SELECT_KEY] = NEW
    choice = st.selectbox("Open a thesis", options, key=SELECT_KEY)
    return None if choice == NEW else latest[choice]


def _editor_table(rules):
    rows = [{"Metric": METRIC_OPTION[r["metric"]], "Operator": r["operator"],
             "Value": to_display(r["metric"], r["value"])} for r in rules]
    return pd.DataFrame(rows, columns=COLUMNS).astype({"Value": float})


def _is_blank(value):
    return value is None or value == "" or (isinstance(value, float) and math.isnan(value))


def _rules_from_editor(table):
    """Rules in CONTRACT units from the editor rows. Empty rows are skipped. Part-filled
    rows are caught by _incomplete_row first; any left keep their missing fields out,
    so validation still reports them."""
    rules = []
    for row in table.to_dict("records"):
        rule = {}
        metric = OPTION_METRIC.get(row["Metric"])
        if metric:
            rule["metric"] = metric
        if not _is_blank(row["Operator"]):
            rule["operator"] = row["Operator"]
        if not _is_blank(row["Value"]):
            rule["value"] = from_display(metric, row["Value"]) if metric else row["Value"]
        if rule:
            rules.append(rule)
    return rules


def _incomplete_row(table):
    """Error naming the first row that is only partly filled in (rows are counted as the
    user sees them, empty rows included), or None."""
    for number, row in enumerate(table.to_dict("records"), start=1):
        filled = {column: not _is_blank(row[column]) for column in COLUMNS}
        if any(filled.values()) and not all(filled.values()):
            missing = [column.lower() for column, ok in filled.items() if not ok]
            metric = OPTION_METRIC.get(row["Metric"])
            name = METRICS[metric]["label"] if metric else "no metric yet"
            return f"Row {number} ({name}): fill in the " + " and the ".join(missing) + "."
    return None


def _save(draft, current, latest):
    if current is None and normalise_ticker(draft["ticker"]) in latest:
        st.error(f"{normalise_ticker(draft['ticker'])} already has a thesis. "
                 "Open it from 'Open a thesis' to edit it." + NOT_SAVED)
        return
    with st.spinner("Checking thesis..."):
        clean, result = validate_thesis(draft)
    if clean is None:
        st.error(result + NOT_SAVED)
        return
    saved = save_thesis(clean["ticker"], clean["text"], clean["rules"], clean["status"])
    if saved is None:
        st.error("The thesis could not be saved. Nothing was changed.")
        return
    if current is not None and saved["version"] == current["version"]:
        messages = [("info", "No changes, so no new version was saved.")]
    else:
        messages = [("success", f"Saved {saved['ticker']} thesis, version {saved['version']}.")]
    holdings = load_portfolio()
    held = {h["ticker"] for h in holdings} if holdings is not None else set()
    shown_above = status_mismatch(saved["ticker"], saved["status"], held)  # has its own box
    messages += [("warning", text) for text in result if text != shown_above]
    _flash(*messages)
    st.session_state[PENDING_KEY] = saved["ticker"]
    st.rerun()


def render_editor(current, latest):
    """Form for a new thesis (current is None) or a new version of an existing one."""
    suffix = "new" if current is None else f"{current['ticker']}_{current['version']}"
    with st.form(f"thesis_form_{suffix}"):
        if current is None:
            ticker = st.text_input("Ticker", placeholder="e.g. AAPL")
        else:
            ticker = current["ticker"]
            st.markdown(f"**{ticker}** · version {current['version']} · "
                        f"saved {when(current['created'])}")
        status = st.radio("Status", STATUSES, horizontal=True,
                          index=STATUSES.index(current["status"]) if current else 0)
        text = st.text_area("Why did you buy, or why are you considering, this stock?",
                            value=current["text"] if current else "", height=120)
        st.markdown("**Rules** (conditions that should stay true)")
        st.caption("Percentages as plain numbers (15 means 15%). Leave the table empty "
                   "for a text-only thesis.")
        render_rules_guide(METRIC_OPTION)
        table = st.data_editor(
            _editor_table(current["rules"] if current else []), num_rows="dynamic",
            hide_index=True, key=f"rules_{suffix}",
            column_config={
                "Metric": st.column_config.SelectboxColumn(
                    "Metric", options=list(METRIC_OPTION.values()), width="medium"),
                "Operator": st.column_config.SelectboxColumn(
                    "Operator", options=ALLOWED_OPERATORS, width="small"),
                "Value": st.column_config.NumberColumn("Value", width="small"),
            })
        submitted = st.form_submit_button("Save thesis", type="primary")
    if submitted:
        incomplete = _incomplete_row(table)
        if incomplete:
            st.error(incomplete + NOT_SAVED)
            return
        draft = {"ticker": ticker, "status": status, "text": text,
                 "rules": _rules_from_editor(table)}
        _save(draft, current, latest)


# --- history and overview ---------------------------------------------------

def render_overview(latest, held):
    st.subheader("All theses")
    if not latest:
        st.info("You have no theses yet. Choose '+ New thesis' above to write one.")
        return
    alert_slot, table_slot, bar_slot = st.empty(), st.empty(), st.empty()

    previous = st.session_state.get(LAST_RESULTS_KEY, {})
    with alert_slot.container():   # previous alerts stay up while rules are re-checked
        render_alerts({t: label for t, label in previous.items() if t in latest})

    def draw(results):
        """Redraw the table. Rows not re-checked yet keep their previous result, greyed out."""
        rows = [{"Ticker": ticker,
                 "Result": (result_label(results[ticker]) if ticker in results
                            else previous.get(ticker, "Checking...")),
                 "Position": position(r, held), "Rules": rules_text(r["rules"]),
                 "Updated": f"v{r['version']} · {when(r['created'])}"}
                for ticker, r in latest.items()]
        pending = pd.Series([ticker not in results for ticker in latest])
        table = pd.DataFrame(rows).style.apply(
            lambda row: ["color: #9aa0a6" if pending[row.name] else ""] * len(row), axis=1)
        table_slot.dataframe(table, hide_index=True, column_config={
            "Position": st.column_config.TextColumn(width="medium")})

    results = check_all(latest, bar_slot, on_progress=draw)
    labels = {t: result_label(r) for t, r in results.items()}
    st.session_state[LAST_RESULTS_KEY] = labels
    if labels != previous:
        with alert_slot.container():
            render_alerts(labels)
    st.caption("Position compares the status you chose with your portfolio. "
               "Open a thesis above to see each rule's result.")
    render_refresh_row()


# --- clear and reset ----------------------------------------------------------

def _clear():
    if clear_theses():
        _flash(("success", "All theses cleared."))
    else:
        _flash(("error", "The theses could not be cleared."))
    st.session_state[CONFIRM_KEY] = False


def _reset():
    if reset_theses_to_demo():
        _flash(("success", "Theses replaced with the demo theses."))
    else:
        _flash(("error", "The demo theses could not be restored."))
    st.session_state[CONFIRM_KEY] = False


def render_manage_theses():
    with st.expander("Manage theses"):
        st.checkbox("I confirm. This replaces all my saved theses and their versions.",
                    key=CONFIRM_KEY)
        confirmed = st.session_state.get(CONFIRM_KEY, False)
        col_clear, col_reset = st.columns(2)
        col_clear.button("Clear all theses", on_click=_clear, disabled=not confirmed)
        col_reset.button("Replace all theses with demo theses", on_click=_reset,
                         disabled=not confirmed)


def render_thesis_page():
    st.subheader("Investment theses")
    # Fixed slots keep the page layout the same on every run, so Streamlit updates the
    # table in place instead of showing the previous run's table as a second copy.
    with st.empty().container():
        _show_flash()
    records = load_theses()
    if records is None:
        st.error("Your saved theses could not be read. Use 'Replace all theses with demo "
                 "theses' below to restore them.")
        render_manage_theses()
        return
    latest = _latest_by_ticker(records)
    holdings = load_portfolio()
    held = {h["ticker"] for h in holdings} if holdings is not None else None
    current = render_selector(latest)
    with st.empty().container():
        if current is not None:
            render_status_mismatch(current, held)
    render_editor(current, latest)
    if current is not None:
        render_rule_check(current)
        render_history(records, current["ticker"])
    render_overview(latest, held)
    render_manage_theses()
