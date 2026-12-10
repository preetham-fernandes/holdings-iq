"""All theses table on the Thesis page: one row per thesis with its rule check result and
next event, filled in row by row (CONTRACT sections 10 and 11)."""
import pandas as pd
import streamlit as st

from src.ui.events_panel import LAST_NEXT_KEY, load_next_events
from src.ui.results_pages import check_all, render_alerts, render_refresh_row, result_label
from src.ui.thesis_help import position
from src.ui.thesis_history import rules_text, when

LAST_RESULTS_KEY = "last_rule_results"   # shown greyed out while rules are re-checked
ANCHOR = "all-theses"


def render_overview(latest, held):
    st.subheader("All theses", anchor=ANCHOR)
    if not latest:
        st.info("You have no theses yet. Choose '+ New thesis' above to write one.")
        return
    alert_slot, table_slot, bar_slot = st.empty(), st.empty(), st.empty()

    previous = st.session_state.get(LAST_RESULTS_KEY, {})
    previous_events = st.session_state.get(LAST_NEXT_KEY, {})
    with alert_slot.container():   # previous alerts stay up while rules are re-checked
        render_alerts({t: label for t, label in previous.items() if t in latest})
    checks, events = {}, {}

    def draw(_=None):
        """Redraw the table. Cells not refreshed yet keep their previous value, greyed out."""
        rows = [{"Ticker": ticker,
                 "Result": (result_label(checks[ticker]) if ticker in checks
                            else previous.get(ticker, "Checking...")),
                 "Next event": events.get(ticker, previous_events.get(ticker, "Loading...")),
                 "Position": position(r, held), "Rules": rules_text(r["rules"]),
                 "Updated": f"v{r['version']} · {when(r['created'])}"}
                for ticker, r in latest.items()]
        grey = "color: #9aa0a6"
        table = pd.DataFrame(rows).style.apply(lambda row: [
            grey if (column == "Result" and row["Ticker"] not in checks)
            or (column == "Next event" and row["Ticker"] not in events) else ""
            for column in row.index], axis=1)
        table_slot.dataframe(table, hide_index=True, column_config={
            "Position": st.column_config.TextColumn(width="medium"),
            "Next event": st.column_config.TextColumn(width="medium")})

    checks.update(check_all(latest, bar_slot, on_progress=lambda r: (checks.update(r), draw())))
    labels = {t: result_label(r) for t, r in checks.items()}
    st.session_state[LAST_RESULTS_KEY] = labels
    if labels != previous:
        with alert_slot.container():
            render_alerts(labels)
    load_next_events(list(latest), bar_slot, on_progress=lambda e: (events.update(e), draw()))
    st.caption("Position compares the status you chose with your portfolio. Next event is the "
               "nearest earnings or dividend date. Open a thesis above to see each rule's "
               "result and the company's events.")
    render_refresh_row()
