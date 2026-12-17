"""All theses table on the Thesis page: one row per thesis with its rule check result,
alerts and next event, filled in row by row (CONTRACT sections 10 to 12). Once the table
is complete, each row has a button (Review for a thesis that needs review, Open for the
others) that opens that stock on the Stock page, on Rule check.

Order: rule checks, then earnings and dividend dates, then SEC filings (the slowest, so
the table is usable before they arrive). Cells not refreshed yet keep their previous
value, greyed out.
"""
import pandas as pd
import streamlit as st

from src.analysis.alerts import (
    alert_text, earnings_soon, earnings_when, filing_text, important_filings)
from src.analysis.event_calcs import today_utc
from src.analysis.rule_checker import RESULT_REVIEW
from src.data_sources.company_list import display_name
from src.ui.events_panel import LAST_NEXT_KEY, load_all, next_event_text
from src.ui.navigation import RULE_TAB, open_stock
from src.ui.results_pages import (
    broken_rules, check_all, render_alerts, render_refresh_row, result_label)
from src.ui.thesis_help import position
from src.ui.thesis_history import rules_text, when

LAST_RESULTS_KEY = "last_rule_results"   # shown greyed out while rules are re-checked
LAST_ALERTS_KEY = "last_alerts"
LAST_BROKEN_KEY = "last_broken_rules"
ANCHOR = "all-theses"
GREY = "color: #9aa0a6"
RESULT_WIDTH = 160   # px: "Pass with missing data" stays readable next to the Company column
CLICK_KEY = "all_theses_open"      # the clicked row of the button column
ACTION = "Action"                  # name of the button column (no header is shown)


def open_clicked(tickers):
    """Callback of the button column: the clicked row's stock on the Stock page, on Rule
    check (where the result in the row is explained). tickers are in table order."""
    click = st.session_state.get(CLICK_KEY)
    if click is not None:
        open_stock(tickers[click["row"]], RULE_TAB)


def action_label(result):
    return "Review" if result == RESULT_REVIEW else "Open"


def render_event_alerts(actions, filings, labels, today):
    """Boxes above the table: earnings within 30 days, important filings in the last 30."""
    soon = {t: earnings_soon(a, today) for t, a in actions.items()}
    soon = {t: s for t, s in soon.items() if s}
    if soon:
        lines = [f"- **{t}** {earnings_when(s, today)}"
                 + (" (also needs review)" if labels.get(t) == RESULT_REVIEW else "")
                 for t, s in sorted(soon.items(), key=lambda item: item[1]["date"])]
        st.warning("**Earnings coming up.** Review your thesis before the results:\n"
                   + "\n".join(lines))
    found = {t: important_filings(f, today) for t, f in filings.items()}
    found = {t: f for t, f in found.items() if f}
    if found:
        lines = [f"- **{t}**: " + ", ".join(filing_text(f, today) for f in rows)
                 for t, rows in found.items()]
        st.info("**Recent SEC filings that can change a thesis.** The documents are in each "
                "thesis's Events tab:\n" + "\n".join(lines))


def render_overview(latest, held):
    st.subheader("All theses", anchor=ANCHOR)
    if not latest:
        st.info("You have no theses yet. Write one with New thesis above.")
        return
    alert_slot, event_alert_slot, table_slot, bar_slot = (st.empty(), st.empty(), st.empty(),
                                                          st.empty())
    previous = st.session_state.get(LAST_RESULTS_KEY, {})
    previous_events = st.session_state.get(LAST_NEXT_KEY, {})
    previous_alerts = st.session_state.get(LAST_ALERTS_KEY, {})
    previous_broken = st.session_state.get(LAST_BROKEN_KEY, {})
    with alert_slot.container():   # previous alerts stay up while rules are re-checked
        render_alerts({t: label for t, label in previous.items() if t in latest},
                      previous_broken)
    checks, actions, filings, today = {}, {}, {}, today_utc()

    def draw(_=None, final=False):
        """final: the last drawing, the only one with working buttons (a widget can be drawn
        once per run). Earlier drawings show the same column as grey text."""
        results = {t: (result_label(checks[t]) if t in checks else previous.get(t, "Checking..."))
                   for t in latest}
        rows = [{ACTION: action_label(results[ticker]), "Ticker": ticker, "Company": display_name(ticker) or "",
                 "Result": results[ticker],
                 "Next event": (next_event_text(actions[ticker]) if ticker in actions
                                else previous_events.get(ticker, "Loading...")),
                 "Position": position(r, held), "Rules": rules_text(r["rules"]),
                 "Alerts": (alert_text(actions.get(ticker), filings.get(ticker), today)
                            if ticker in filings else previous_alerts.get(ticker, "")),
                 "Updated": f"v{r['version']} · {when(r['created'])}"}
                for ticker, r in latest.items()]
        done = {"Result": checks, "Alerts": filings, "Next event": actions,
                ACTION: checks if final else {}}
        table = pd.DataFrame(rows).style.apply(lambda row: [
            GREY if column in done and row["Ticker"] not in done[column] else ""
            for column in row.index], axis=1)
        action = (st.column_config.ButtonColumn(
                      " ", key=CLICK_KEY, on_click=open_clicked, args=(list(latest),),
                      pinned=True, help="Open this stock on the Stock page, on Rule check.")
                  if final else st.column_config.TextColumn(" ", pinned=True))
        table_slot.dataframe(table, hide_index=True, column_config={
            ACTION: action,
            "Company": st.column_config.TextColumn(width="medium"),
            "Result": st.column_config.TextColumn(width=RESULT_WIDTH),
            "Alerts": st.column_config.TextColumn(width="medium"),
            "Position": st.column_config.TextColumn(width="medium"),
            "Next event": st.column_config.TextColumn(width="medium")})

    checks.update(check_all(latest, bar_slot, on_progress=lambda r: (checks.update(r), draw())))
    labels = {t: result_label(r) for t, r in checks.items()}
    st.session_state[LAST_RESULTS_KEY] = labels
    broken = broken_rules(checks)
    st.session_state[LAST_BROKEN_KEY] = broken
    if labels != previous or broken != previous_broken:   # redraw only on change: no flicker
        with alert_slot.container():
            render_alerts(labels, broken)
    tickers = list(latest)
    load_all("actions", tickers, bar_slot, on_progress=lambda r: (actions.update(r), draw()))
    st.session_state[LAST_NEXT_KEY] = {t: next_event_text(a) for t, a in actions.items()}
    load_all("filings", tickers, bar_slot, on_progress=lambda r: (filings.update(r), draw()))
    st.session_state[LAST_ALERTS_KEY] = {t: alert_text(actions.get(t), filings.get(t), today)
                                         for t in tickers}
    draw(final=True)
    with event_alert_slot.container():
        render_event_alerts(actions, filings, labels, today)
    st.caption("Review or Open opens the stock on the Stock page. Alerts: earnings in the next 30 days, and SEC filings of the last 30 days that "
               "can change a thesis (e.g. a private share sale, new debt, a late report). "
               "Next event is the nearest earnings or dividend date. Position compares the "
               "status you chose with your portfolio.")
    render_refresh_row()
