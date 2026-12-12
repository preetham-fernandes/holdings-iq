"""The "If these rules had been in place" table on the Rule check tab (CONTRACT section 10).

The thesis's current rules applied to each past fiscal year, so the investor sees when a
rule started to fail and which way the figure is moving. The latest year is the rule check
above it.
"""
import pandas as pd
import streamlit as st

from src.analysis.rule_history import (
    cell_text, history_summary, history_table, negative_equity_footnote)
from src.validation.thesis_rules import format_rule

STATUS_STYLE = {"pass": "color: #1e8e3e", "breach": "color: #d93025", "n/a": "color: #9aa0a6"}


def _frame(history):
    """Display table and the matching cell styles."""
    years = list(history["years"])
    years[-1] += " (now)"
    rows, styles = [], []
    for row in history["rows"]:
        rule = format_rule({"metric": row["metric"], "operator": row["operator"],
                            "value": row["target"]})
        rows.append([rule] + [cell_text(row, i) for i in range(len(years))])
        styles.append([""] + [STATUS_STYLE[s] for s in row["statuses"]])
    columns = ["Rule"] + years
    return pd.DataFrame(rows, columns=columns), pd.DataFrame(styles, columns=columns)


def render_past_years(record, result):
    """Under the rule list. Shows nothing when there are no rules or no figures, and a
    short note when Yahoo has no past annual figures."""
    table, data = result
    if not table:
        return
    history = history_table(table, data)
    st.markdown("**If these rules had been in place**")
    if history is None:
        st.caption(f"No past annual figures for {record['ticker']} right now.")
        return
    shown, styles = _frame(history)
    st.dataframe(shown.style.apply(lambda _: styles, axis=None), hide_index=True)
    lines = []
    for row in history["rows"]:
        rule = format_rule({"metric": row["metric"], "operator": row["operator"],
                            "value": row["target"]})
        summary = history_summary(row, history["years"])
        lines.append(f"- **{rule}**: {summary}.")
    st.markdown("\n".join(lines))
    footnote = negative_equity_footnote(history)
    if footnote:
        st.caption(footnote.replace("*", "\\*", 1))   # a plain star, not markdown
    notes = ["Your current rules, applied to each past fiscal year's annual figures."]
    metrics = {row["metric"] for row in history["rows"]}
    if "eps_growth" in metrics:
        notes.append("Past EPS growth uses net income per share from Yahoo, so it can differ a "
                     "little from the annual report EPS used for the latest year.")
    if "trailing_pe" in metrics:
        notes.append("P/E has no past figures (it needs the market value at the time).")
    st.caption(" ".join(notes))
