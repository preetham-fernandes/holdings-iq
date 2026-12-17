"""Thesis page: write a new thesis, the overview of all theses with their results (a row
opens the stock on the Stock page), and clear/reset. The thesis form (new thesis or a new
version) and the Rule check tab are also used by the Stock page, where an existing thesis
is opened.

Rules are entered by hand or suggested from the thesis text with Gemini (thesis_ai.py).
The past years of the rule check are in past_years.py; earnings, dividends and SEC filings
are in events_panel.py.
"""
import math

import pandas as pd
import streamlit as st

from config.metrics import ALLOWED_OPERATORS, METRIC_NAMES, METRICS
from src.data_sources.company_list import company_list, picker_options
from src.storage.portfolio_store import load_portfolio
from src.storage.thesis_store import (
    clear_theses, latest_by_ticker, load_theses, reset_theses_to_demo, save_thesis,
    status_mismatch, validate_thesis)
from src.analysis.rule_checker import RESULT_REVIEW
from src.ui import thesis_ai
from src.ui.company_picker import prefill, render_company_picker
from src.ui.navigation import PREFILL_KEY, RULE_TAB, STOCK_PAGE, request_page
from src.ui.past_years import render_past_years
from src.ui.results_pages import render_rule_check
from src.ui.thesis_help import render_rules_guide
from src.ui.thesis_history import when
from src.ui.thesis_overview import ANCHOR as OVERVIEW_ANCHOR, render_overview
from src.validation.thesis_rules import (
    STATUSES, from_display, is_percent, to_display)
from src.validation.tickers import normalise_ticker

FLASH_KEY = "thesis_messages"
CONFIRM_KEY = "confirm_manage_theses"
NOT_SAVED = " Nothing was saved."
TOP_ANCHOR = "investment-theses"
EVENTS_PLACEHOLDER_HEIGHT = 600
SMOOTH_SCROLL = "<style>[data-testid='stMain'] { scroll-behavior: smooth; }</style>"
COLUMNS = ["Metric", "Operator", "Value"]
# Editor labels carry the unit the user types in, e.g. "Revenue growth (%)".
METRIC_OPTION = {m: f"{METRICS[m]['label']} ({'%' if is_percent(m) else 'x'})"
                 for m in METRIC_NAMES}
OPTION_METRIC = {option: m for m, option in METRIC_OPTION.items()}
PICK_KEY = "thesis_company_pick"
TYPED_KEY = "thesis_typed_ticker"


def _flash(*messages):
    """Keep (kind, text) messages for the next rerun."""
    st.session_state[FLASH_KEY] = list(messages)


def show_flash():
    """Messages kept by _save. Shown on the Thesis page and on the Stock page."""
    for kind, text in st.session_state.pop(FLASH_KEY, []):
        getattr(st, kind)(text)


# --- the thesis form ---------------------------------------------------------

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
    if current is None and not str(draft["ticker"] or "").strip():
        st.error("Choose a company or type a ticker first." + NOT_SAVED)
        return
    if current is None and normalise_ticker(draft["ticker"]) in latest:
        st.error(f"{normalise_ticker(draft['ticker'])} already has a thesis. "
                 "Open it from All theses below to edit it." + NOT_SAVED)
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
    # An edited thesis has its own mismatch box above the form, so it is not repeated
    shown_above = status_mismatch(saved["ticker"], saved["status"], held) if current else None
    messages += [("warning", text) for text in result if text != shown_above]
    _flash(*messages)
    thesis_ai.forget("new" if current is None else f"{current['ticker']}_{current['version']}")
    if current is None:   # a new thesis: show its rule check result on the Stock page
        request_page(STOCK_PAGE, saved["ticker"], RULE_TAB)
    st.rerun()


def _pick_ticker(latest):
    companies = company_list()
    ticker = st.session_state.pop(PREFILL_KEY, None)
    if not companies:
        if ticker:
            st.session_state[TYPED_KEY] = ticker
        return st.text_input("Ticker", placeholder="AAPL", key=TYPED_KEY)
    holdings = load_portfolio() or []
    options = picker_options(companies, exclude=latest,
                             first=[h["ticker"] for h in holdings])
    if ticker:
        prefill(ticker, companies, options, PICK_KEY, TYPED_KEY)
    return render_company_picker(
        options, PICK_KEY, TYPED_KEY,
        help_text="US stocks listed on Nasdaq, NYSE or CBOE. Your holdings without a thesis "
                  "come first. Stocks that already have a thesis are not listed: open them "
                  "from All theses below.")


def render_editor(current, latest):
    """Form for a new thesis (current is None) or a new version of an existing one."""
    suffix = "new" if current is None else f"{current['ticker']}_{current['version']}"
    rules, version = thesis_ai.editor_seed(suffix, current["rules"] if current else [])
    # Enter must not submit: it would press the first button, "Suggest rules from text"
    with st.form(f"thesis_form_{suffix}", enter_to_submit=False):
        if current is None:
            ticker = _pick_ticker(latest)
        else:
            ticker = current["ticker"]
            st.markdown(f"**{ticker}** · version {current['version']} · "
                        f"saved {when(current['created'])}")
        status = st.radio("Status", STATUSES, horizontal=True, format_func=str.capitalize,
                          index=STATUSES.index(current["status"]) if current else 0)
        text = st.text_area("Why did you buy, or why are you considering, this stock?",
                            value=current["text"] if current else "", height=120)
        suggested = st.form_submit_button(
            "Suggest rules from text", icon=thesis_ai.AI_ICON,
            help="Gemini reads your text and adds the rules it finds to the table below. "
                 "Nothing is saved until you press Save thesis. Write numbers as digits "
                 "(20%, not twenty percent).")
        st.markdown("**Rules** (conditions that should stay true)")
        st.caption("Percentages as plain numbers (15 means 15%). Leave the table empty "
                   "for a text-only thesis.")
        render_rules_guide(METRIC_OPTION)
        table = st.data_editor(
            _editor_table(rules), num_rows="dynamic",
            hide_index=True, key=f"rules_{suffix}_{version}",
            column_config={
                "Metric": st.column_config.SelectboxColumn(
                    "Metric", options=list(METRIC_OPTION.values()), width="medium"),
                "Operator": st.column_config.SelectboxColumn(
                    "Operator", options=ALLOWED_OPERATORS, width="small"),
                "Value": st.column_config.NumberColumn("Value", width="small"),
            })
        submitted = st.form_submit_button("Save thesis", type="primary")
    thesis_ai.render_messages(suffix)
    if suggested or submitted:
        incomplete = _incomplete_row(table)
        if incomplete:
            st.error(incomplete + (NOT_SAVED if submitted else " Nothing was added."))
            return
    if suggested:
        thesis_ai.suggest(suffix, text, ticker, _rules_from_editor(table))
        st.rerun()
    if submitted:
        draft = {"ticker": ticker, "status": status, "text": text,
                 "rules": _rules_from_editor(table)}
        _save(draft, current, latest)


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


def render_rule_check_tab(current, result):
    """Rule check tab: the rule lines, the past years and, when the thesis needs review,
    Explain with AI. Shared by the Thesis page and the Stock page."""
    label_now = render_rule_check(current, result)
    render_past_years(current, result)
    if label_now == RESULT_REVIEW:
        thesis_ai.render_explain(current, result)


def render_lazy(tab, render, loading_text):
    """Runs render() only while the tab is open. A closed tab holds an empty placeholder of
    the same height, so the sections below it do not flash up when it opens."""
    if tab.open:
        render()
    else:
        with st.container(height=EVENTS_PLACEHOLDER_HEIGHT, border=False):
            st.caption(loading_text)


def render_thesis_page():
    st.html(SMOOTH_SCROLL)   # "Jump to all theses" and "Back to top" glide instead of jumping
    st.subheader("Investment theses", anchor=TOP_ANCHOR)
    # Fixed slots keep the page layout the same on every run, so Streamlit updates the
    # table in place instead of showing the previous run's table as a second copy.
    with st.empty().container():
        show_flash()
    records = load_theses()
    if records is None:
        st.error("Your saved theses could not be read. Use 'Replace all theses with demo "
                 "theses' below to restore them.")
        render_manage_theses()
        return
    latest = latest_by_ticker(records)
    holdings = load_portfolio()
    held = {h["ticker"] for h in holdings} if holdings is not None else None
    st.markdown("**New thesis**")
    st.caption(f"To change a thesis, open it from All theses. [Jump to all theses ↓]"
               f"(#{OVERVIEW_ANCHOR})")
    render_editor(None, latest)
    render_overview(latest, held)
    render_manage_theses()
    st.caption(f"[↑ Back to top](#{TOP_ANCHOR})")
