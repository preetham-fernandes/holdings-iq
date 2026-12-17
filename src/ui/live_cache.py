"""Cached fetches that never keep missing or saved data as if it were fresh (CONTRACT section 10,
caches). Shared by stock_chart.py and news_tab.py.

A cached function calls require_live(result). A live result is kept by st.cache_data for its
time to live. None (the fetch failed) or a saved copy (data_mode "fallback") raises NotLive, so
st.cache_data keeps nothing, and live_or_kept holds that outcome in the session for
RETRY_AFTER seconds before it asks again. "Refresh now" calls forget() to ask again at once.
"""
import time

import streamlit as st

RETRY_AFTER = 300     # seconds until a failed or saved-copy fetch is tried again
KEPT_KEY = "not_live_results"   # {marker: (time.time(), result or None)}


class NotLive(Exception):
    """Raised inside a cached function so that nothing is kept; carries the result or None."""

    def __init__(self, result=None):
        super().__init__("not live")
        self.result = result


def require_live(result):
    """The result when it is live; otherwise raises NotLive (carrying the saved copy or None)."""
    if result is None or result.get("data_mode") != "live":
        raise NotLive(result)
    return result


def live_or_kept(marker, cached, *args):
    """cached(*args), or the result of the last failed or saved-copy fetch for this marker
    when it is less than RETRY_AFTER seconds old. Returns a result or None."""
    kept = st.session_state.setdefault(KEPT_KEY, {})
    entry = kept.get(marker)
    if entry is not None and time.time() - entry[0] < RETRY_AFTER:
        return entry[1]
    try:
        result = cached(*args)
    except NotLive as exc:
        kept[marker] = (time.time(), exc.result)
        return exc.result
    kept.pop(marker, None)
    return result


def forget():
    """Ask again at the next run (Refresh now)."""
    st.session_state[KEPT_KEY] = {}