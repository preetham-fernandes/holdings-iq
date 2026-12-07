"""Thesis page: open or write a thesis, version history, overview of all theses, clear and reset.

Rules are entered by hand for now. Converting the thesis text into rules with Gemini
(thesis_to_rules) is added in a later stage. Rule results (pass / needs review) need
check_rules and are shown as "Not checked" until then.
"""
import math
from collections import Counter
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from config.metrics import ALLOWED_OPERATORS, METRIC_NAMES, METRICS
from src.storage.portfolio_store import load_portfolio
from src.storage.thesis_store import (
    clear_theses, load_theses, reset_theses_to_demo, save_thesis, validate_thesis)
from src.validation.thesis_rules import (
    STATUSES, format_rule, from_display, is_percent, to_display)
from src.validation.tickers import normalise_ticker

FLASH_KEY = "thesis_messages"
CONFIRM_KEY = "confirm_manage_theses"
SELECT_KEY = "thesis_select"
PENDING_KEY = "thesis_pending_select"
NEW = "+ New thesis"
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


def _when(created, with_time=False):
    moment = datetime.fromisoformat(created).astimezone(timezone.utc)
    return moment.strftime("%d %b %Y, %H:%M UTC" if with_time else "%d %b %Y")


def _rules_text(rules):
    return "; ".join(map(format_rule, rules)) if rules else "Text only"


def _latest_by_ticker(records):
    latest = {}
    for record in records:
        if record["ticker"] not in latest or record["version"] > latest[record["ticker"]]["version"]:
            latest[record["ticker"]] = record
    return dict(sorted(latest.items()))


def _position(record, held):
    """Held / Watchlist from the user's status, or a prompt to check it against the portfolio."""
    if held is None:  # portfolio could not be read
        return record["status"].capitalize()
    in_portfolio = record["ticker"] in held
    if record["status"] == "purchased":
        return "Held" if in_portfolio else "Check: not in portfolio"
    return "Check: already held" if in_portfolio else "Watchlist"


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
    """Rules in CONTRACT units from the editor rows. Empty rows are skipped; part-filled
    rows are kept with the missing fields left out, so validation reports them."""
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


def _save(draft, current, latest):
    if current is None and normalise_ticker(draft["ticker"]) in latest:
        st.error(f"{normalise_ticker(draft['ticker'])} already has a thesis. "
                 "Open it from 'Open a thesis' to edit it.")
        return
    with st.spinner("Checking thesis..."):
        clean, result = validate_thesis(draft)
    if clean is None:
        st.error(result)
        return
    saved = save_thesis(clean["ticker"], clean["text"], clean["rules"], clean["status"])
    if saved is None:
        st.error("The thesis could not be saved. Nothing was changed.")
        return
    if current is not None and saved["version"] == current["version"]:
        messages = [("info", "No changes, so no new version was saved.")]
    else:
        messages = [("success", f"Saved {saved['ticker']} thesis, version {saved['version']}.")]
    messages += [("warning", text) for text in result]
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
                        f"saved {_when(current['created'])}")
        status = st.radio("Status", STATUSES, horizontal=True,
                          index=STATUSES.index(current["status"]) if current else 0)
        text = st.text_area("Why did you buy, or why are you considering, this stock?",
                            value=current["text"] if current else "", height=120)
        st.markdown("**Rules** (conditions that should stay true)")
        st.caption("Type percentages as plain numbers (15 means 15%) and P/E or debt to equity "
                   "as a multiple (1.5 means 1.5x). Use + under the table to add a rule. "
                   "Leave the table empty for a text-only thesis.")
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
        draft = {"ticker": ticker, "status": status, "text": text,
                 "rules": _rules_from_editor(table)}
        _save(draft, current, latest)


# --- history and overview ---------------------------------------------------

def _rule_key(rule):
    return rule["metric"], rule["operator"], rule["value"]


def _key_text(key):
    return format_rule(dict(zip(("metric", "operator", "value"), key)))


def _changes(previous, record):
    """Short summary of what changed from the previous version."""
    if previous is None:
        return "First version"
    parts = []
    if previous["status"] != record["status"]:
        parts.append(f"Status {previous['status']} → {record['status']}")
    old = Counter(map(_rule_key, previous["rules"]))
    new = Counter(map(_rule_key, record["rules"]))
    parts += [f"Added {_key_text(key)}" for key in (new - old).elements()]
    parts += [f"Removed {_key_text(key)}" for key in (old - new).elements()]
    if previous["text"] != record["text"]:
        parts.append("Text edited")
    return "; ".join(parts)


def render_history(records, ticker):
    versions = sorted((r for r in records if r["ticker"] == ticker), key=lambda r: r["version"])
    with st.expander(f"Version history ({len(versions)})"):
        for previous, record in reversed(list(zip([None] + versions[:-1], versions))):
            st.markdown(f"**v{record['version']} · {_changes(previous, record)}**")
            st.caption(f"{record['status'].capitalize()} · {_when(record['created'], True)}")
            st.write(record["text"])
            st.caption("Rules: " + _rules_text(record["rules"]))


def render_overview(latest, held):
    st.subheader("All theses")
    if not latest:
        st.info("You have no theses yet. Choose '+ New thesis' above to write one.")
        return
    rows = [{"Ticker": ticker, "Position": _position(r, held), "Rules": _rules_text(r["rules"]),
             "Result": "Not checked", "Updated": f"v{r['version']} · {_when(r['created'])}"}
            for ticker, r in latest.items()]
    st.dataframe(rows, hide_index=True)
    st.caption("Held and Watchlist come from the status you chose. 'Check' means it does not "
               "match your portfolio. Results appear once rule checking is added.")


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
    render_editor(current, latest)
    if current is not None:
        render_history(records, current["ticker"])
    render_overview(latest, held)
    render_manage_theses()
