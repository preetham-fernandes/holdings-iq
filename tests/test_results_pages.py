"""Rule checks and events on the Thesis page, run headless with Streamlit AppTest.
get_fundamentals, get_corporate_actions and get_company_filings are replaced with fakes and
the data files go to a temporary folder, so no internet is needed and data/user/ is not
touched."""
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import src.storage.portfolio_store as portfolio_store
import src.storage.thesis_store as thesis_store
import src.ui.events_panel as events_panel
import src.ui.results_pages as results_pages
from config.metrics import METRIC_NAMES

APP = str(Path(__file__).resolve().parents[1] / "app.py")
FIGURES = {
    "AAPL": {"revenue_growth": 0.15, "net_margin": 0.28, "trailing_pe": 38.4},
    "RIVN": {"revenue_growth": 0.08, "net_margin": -0.68},
}
TODAY = date(2026, 12, 10)
EVENTS = {
    "AAPL": {"earnings": {"upcoming": {"date": "2027-01-28", "time": "2027-01-28T21:00:00+00:00",
                                       "confirmed": False, "eps_estimate": 2.67},
                          "history": [{"date": "2026-10-30", "eps_estimate": 1.77,
                                       "eps_actual": 1.85, "surprise": 0.0452}]},
             "dividend": {"amount": 0.27, "previous_amount": 0.26, "change": "raised",
                          "ex_date": "2026-11-12", "pay_date": "2026-11-16"},
             "split": None},
    "KO": {"earnings": None, "split": None,
           "dividend": {"amount": 0.51, "previous_amount": 0.51, "change": "same",
                        "ex_date": "2026-12-01", "pay_date": "2026-12-15"}},
    "JPM": {"earnings": {"upcoming": {"date": "2027-01-05", "time": "2027-01-05T13:30:00+00:00",
                                      "confirmed": True, "eps_estimate": None}, "history": []},
            "dividend": None, "split": None},
    "RIVN": {"earnings": None, "dividend": None, "split": None},
}
FILINGS = {"RIVN": [{"date": "2026-12-09", "form": "8-K", "items": ["3.02", "9.01"],
                     "labels": ["Private share sale"],
                     "url": "https://www.sec.gov/rivn-index.html"}]}


@pytest.fixture
def app(tmp_path, monkeypatch):
    for store, name in ((portfolio_store, "portfolio.json"), (thesis_store, "theses.json")):
        monkeypatch.setattr(store, "USER_DIR", tmp_path)
        monkeypatch.setattr(store, "USER_PATH", tmp_path / name)
    calls = []

    def fake(ticker):
        calls.append(ticker)
        if ticker not in FIGURES:
            return None
        metrics = {name: None for name in METRIC_NAMES} | FIGURES[ticker]
        return {"ticker": ticker, "metrics": metrics, "notes": {}, "fiscal_year_end": "2025-12-31",
                "source": "yfinance", "data_mode": "live", "as_of": "2026-12-09T17:00:00+00:00"}
    monkeypatch.setattr(results_pages, "get_fundamentals", fake)
    results_pages._cached_fundamentals.clear()
    event_calls = []

    def fake_actions(ticker):
        event_calls.append(("actions", ticker))
        if ticker not in EVENTS:
            return None
        return {"ticker": ticker, **EVENTS[ticker], "source": "yfinance", "data_mode": "live",
                "as_of": "2026-12-10T15:00:00+00:00"}

    def fake_filings(ticker):
        event_calls.append(("filings", ticker))
        if ticker not in FILINGS:
            return None
        buyback = {"date": "2026-10-29", "url": "https://www.sec.gov/b-index.html",
                   "text": "We repurchased 670 thousand shares for $100 million."}
        return {"ticker": ticker, "filings": FILINGS[ticker], "buyback": buyback,
                "source": "SEC EDGAR", "data_mode": "live", "as_of": "2026-12-10T15:00:00+00:00"}
    monkeypatch.setattr(events_panel, "get_corporate_actions", fake_actions)
    monkeypatch.setattr(events_panel, "get_company_filings", fake_filings)
    monkeypatch.setattr(events_panel, "today_utc", lambda: TODAY)
    events_panel._cached_actions.clear()
    events_panel._cached_filings.clear()
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Thesis").run()
    at.event_calls = event_calls
    return at, calls


def result_of(at, ticker, column="Result"):
    table = at.dataframe[-1].value
    return table.loc[table["Ticker"] == ticker, column].item()


def test_results_and_alert(app):
    at, _ = app
    assert not at.exception
    assert result_of(at, "AAPL") == "Pass"
    assert result_of(at, "RIVN") == "Needs review"
    assert result_of(at, "KO") == "Not monitored"
    assert result_of(at, "MSFT") == "Data unavailable"
    assert any("RIVN" in e.value for e in at.error)


def test_cached_and_failed_tickers_not_fetched_again(app):
    at, calls = app
    fetched = len(calls)
    assert "KO" not in calls                     # no rules, nothing to fetch
    at.selectbox[0].set_value("RIVN").run()
    assert len(calls) == fetched


def test_refresh_fetches_again(app):
    at, calls = app
    fetched = len(calls)
    next(b for b in at.button if b.label == "Refresh now").click().run()
    assert len(calls) == 2 * fetched


def open_tab(at, ticker, tab):
    at.selectbox[0].set_value(ticker)
    at.session_state["thesis_tab"] = tab
    return at.run()


def test_open_thesis_shows_each_rule(app):
    at, _ = app
    open_tab(at, "RIVN", "Rule check")
    assert not at.exception
    assert any("**RIVN** · Rule check :red-badge[Needs review]" in m.value for m in at.markdown)
    lines = next(m.value for m in at.markdown if m.value.startswith("- :red["))
    assert lines.split("\n") == ["- :red[Revenue growth > 20%: now 8.00% (breach)]",
                                 "- :red[Net margin > -50%: now -68.00% (breach)]"]


def test_status_mismatch_label_and_fix(app):
    at, _ = app
    assert result_of(at, "NVDA") == "Data unavailable"
    table = at.dataframe[-1].value
    assert table.loc[table["Ticker"] == "NVDA", "Position"].item() == "Watchlist"
    holdings = portfolio_store.load_portfolio()
    portfolio_store.save_portfolio(holdings + [{"ticker": "NVDA", "shares": 1, "avg_cost": 100}])
    at.selectbox[0].set_value("NVDA").run()
    table = at.dataframe[-1].value
    assert table.loc[table["Ticker"] == "NVDA", "Position"].item() == "⚠ Already on Portfolio page"
    assert any("change the status to purchased" in w.value for w in at.warning)


def test_mismatch_warning_shown_once_after_saving(app):
    at, _ = app
    holdings = portfolio_store.load_portfolio()
    portfolio_store.save_portfolio(holdings + [{"ticker": "NVDA", "shares": 1, "avg_cost": 100}])
    at.selectbox[0].set_value("NVDA").run()
    at.text_area[0].set_value("Edited.")
    next(b for b in at.button if b.label == "Save thesis").click().run()
    assert any("version 2" in s.value for s in at.success)
    assert sum("If you bought it" in w.value for w in at.warning) == 1


def test_clicking_a_checkbox_does_not_recheck(app):
    at, calls = app
    fetched, checked_at = len(calls), at.session_state["rules_checked_at"]
    at.checkbox[0].check().run()
    assert len(calls) == fetched and at.session_state["rules_checked_at"] == checked_at
    assert any("RIVN" in e.value for e in at.error)      # alert still shown


# --- events (corporate actions and SEC filings) -------------------------------

def test_next_event_column(app):
    at, _ = app
    assert not at.exception
    assert result_of(at, "AAPL", "Next event") == "Earnings 28 Jan 2027, in 49 days (expected)"
    assert result_of(at, "JPM", "Next event") == "Earnings 5 Jan 2027, in 26 days (confirmed)"
    assert result_of(at, "KO", "Next event") == "Dividend payment 15 Dec, in 5 days"
    assert result_of(at, "RIVN", "Next event") == "No date announced"
    assert result_of(at, "MSFT", "Next event") == "Not available"


def test_filings_are_loaded_for_every_thesis_after_the_table(app):
    at, _ = app
    actions = [t for kind, t in at.event_calls if kind == "actions"]
    filings = [t for kind, t in at.event_calls if kind == "filings"]
    assert filings == actions and len(filings) == len(set(filings))   # once each


# --- alerts (CONTRACT section 12) -------------------------------------------------

def test_alerts_column(app):
    at, _ = app
    assert result_of(at, "JPM", "Alerts") == "Earnings soon"
    assert result_of(at, "RIVN", "Alerts") == "Private share sale (9 Dec)"
    assert result_of(at, "AAPL", "Alerts") == ""


def test_alert_boxes_above_the_table_one_ticker_per_line(app):
    at, _ = app
    assert any(e.value == "**Review your thesis.** These rules no longer hold:\n"
                          "- **RIVN**: Revenue growth > 20%, Net margin > -50%" for e in at.error)
    assert any(w.value == "**Earnings coming up.** Review your thesis before the results:\n"
                          "- **JPM** in 26 days (5 Jan 2027, confirmed)" for w in at.warning)
    assert any(i.value.endswith("Events tab:\n- **RIVN**: Private share sale (9 Dec)")
               for i in at.info)


def test_summary_badges(app):
    at, _ = app
    at.selectbox[0].set_value("JPM").run()
    assert any(":orange-badge[Earnings in 26 days (5 Jan 2027, confirmed): review before the "
               "results]" in m.value for m in at.markdown)
    at.selectbox[0].set_value("RIVN").run()
    assert any(":blue-badge[New filing: Private share sale (9 Dec)]" in m.value
               for m in at.markdown)


def test_sidebar_is_a_short_summary(app):
    at, _ = app
    summary = next(m.value for m in at.sidebar.markdown if "badge[" in m.value)
    assert summary.split("  \n") == [":red-badge[Needs review] RIVN",
                                     ":orange-badge[Earnings soon] JPM",
                                     ":blue-badge[New filing] RIVN"]


def test_review_button_opens_the_most_urgent_thesis_on_its_tab(app):
    at, _ = app
    at.sidebar.radio[0].set_value("Portfolio").run()
    button = next(b for b in at.sidebar.button if b.label == "Review RIVN")
    button.click().run()
    assert not at.exception
    assert at.sidebar.radio[0].value == "Thesis"
    assert at.selectbox[0].value == "RIVN"
    assert at.session_state["thesis_tab"] == "Rule check"     # RIVN needs review


def test_events_are_cached_between_reruns(app):
    at, _ = app
    loaded = len(at.event_calls)
    at.checkbox[0].check().run()
    assert len(at.event_calls) == loaded


def markdown_text(at):
    return " ".join(m.value for m in at.markdown)


def test_summary_line_above_the_tabs(app):
    at, _ = app
    at.selectbox[0].set_value("AAPL").run()
    assert any(m.value == "**AAPL** · Rule check :green-badge[Pass] · Next: Earnings 28 Jan "
                          "2027, in 49 days (expected)" for m in at.markdown)
    assert [t.label for t in at.tabs] == ["Thesis", "Rule check", "Events and filings",
                                          "Version history"]


def test_coming_up_with_a_calendar_menu_per_event(app):
    at, _ = app
    open_tab(at, "AAPL", "Events and filings")
    assert not at.exception
    text = markdown_text(at)
    assert ("**Earnings** · Thu 28 Jan 2027 · in 49 days :orange-badge[Expected, not confirmed]"
            "  \n:gray[EPS estimate 2.67]") in text
    assert [b.proto.label for b in at.get("link_button")] == ["Google Calendar", "Outlook (web)"]
    assert [b.proto.label for b in at.get("download_button")] == [".ics file (Apple, Outlook app)"]


def test_recent_activity(app):
    at, _ = app
    open_tab(at, "AAPL", "Events and filings")
    text = markdown_text(at)
    headings = " ".join(h.proto.body for h in at.get("html"))
    assert "Coming up" in headings and "Recent activity" in headings
    assert ("**Results** · 30 Oct 2026 · EPS 1.85 vs estimate 1.77 :green-badge[Beat by 4.5%]"
            "  \n**Dividend** · 0.27 per share :green-badge[Raised from 0.26] · "
            "ex-dividend 12 Nov 2026, paid 16 Nov 2026") in text
    assert any("SEC filings could not be loaded" in c.value for c in at.caption)


def test_past_and_future_dates_of_one_dividend_are_split(app):
    at, _ = app
    open_tab(at, "KO", "Events and filings")
    text = markdown_text(at)
    assert "**Dividend payment** · Tue 15 Dec 2026 · in 5 days" in text      # coming up
    assert "· ex-dividend 1 Dec 2026" in text and "paid 15 Dec" not in text   # recent
    assert len(at.get("link_button")) == 2           # one calendar menu: the payment
    assert not any("Add all" in b.proto.label for b in at.get("download_button"))


def test_add_all_when_several_events(app):
    at, _ = app
    events_panel._cached_actions.clear()
    EVENTS["KO"]["earnings"] = {"upcoming": {"date": "2027-02-09", "time": None,
                                             "confirmed": None, "eps_estimate": None},
                                "history": []}
    try:
        open_tab(at, "KO", "Events and filings")
        labels = [b.proto.label for b in at.get("download_button")]
        assert "Add all 2 to calendar (.ics)" in labels
    finally:
        EVENTS["KO"]["earnings"] = None


def test_filings_and_buyback(app):
    at, _ = app
    open_tab(at, "RIVN", "Events and filings")
    text = markdown_text(at)
    assert "- 9 Dec 2026 · Private share sale · [8\\-K](https://www.sec.gov/rivn-index.html)" in text
    assert "**Buyback** · 29 Oct 2026 :blue-badge[Mentioned, not confirmed]" in text
    assert "\\$100 million" in text                                 # $ shown literally
    assert any("No earnings or dividend dates announced yet." in c.value for c in at.caption)
    assert not at.get("link_button")


def test_jump_links(app):
    at, _ = app
    captions = [c.value for c in at.caption]
    assert "[Jump to all theses ↓](#all-theses)" in captions
    assert "[↑ Back to top](#investment-theses)" in captions


def test_refresh_fetches_events_again(app):
    at, _ = app
    loaded = len(at.event_calls)
    next(b for b in at.button if b.label == "Refresh now").click().run()
    assert len(at.event_calls) == 2 * loaded


def test_sidebar_alerts_are_ready_from_cache_after_the_first_load(app):
    import src.ui.sidebar_alerts as sidebar_alerts
    at, _ = app
    # AppTest shares this process, so the caches it filled are visible here, but the
    # session state is not: ready() is checked through a rerun of the app instead.
    loaded = len(at.event_calls)
    at.selectbox[0].set_value("JPM").run()          # a rerun: nothing new is fetched
    assert len(at.event_calls) == loaded
    assert any("badge[" in m.value for m in at.sidebar.markdown)
    assert callable(sidebar_alerts.ready)
