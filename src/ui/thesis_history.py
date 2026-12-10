"""Version history on the Thesis page, plus the date and rule formatting it shares."""
from collections import Counter
from datetime import datetime, timezone

import streamlit as st

from src.validation.thesis_rules import format_rule


def when(created, with_time=False):
    moment = datetime.fromisoformat(created).astimezone(timezone.utc)
    return moment.strftime("%d %b %Y, %H:%M UTC" if with_time else "%d %b %Y")


def rules_text(rules):
    return "; ".join(map(format_rule, rules)) if rules else "Text only"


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
    """Version history tab of the open thesis."""
    versions = sorted((r for r in records if r["ticker"] == ticker), key=lambda r: r["version"])
    st.caption(f"{len(versions)} saved version{'s' if len(versions) != 1 else ''}, newest first.")
    for previous, record in reversed(list(zip([None] + versions[:-1], versions))):
        with st.container(border=True):
            st.markdown(f"**v{record['version']} · {_changes(previous, record)}**")
            st.caption(f"{record['status'].capitalize()} · {when(record['created'], True)}")
            st.write(record["text"])
            st.caption("Rules: " + rules_text(record["rules"]))
