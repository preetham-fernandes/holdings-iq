"""Rule checks on the Thesis page, run headless with Streamlit AppTest.
get_fundamentals is replaced with fake figures and the data files go to a temporary folder,
so no internet is needed and data/user/ is not touched."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import src.storage.portfolio_store as portfolio_store
import src.storage.thesis_store as thesis_store
import src.ui.results_pages as results_pages
from config.metrics import METRIC_NAMES

APP = str(Path(__file__).resolve().parents[1] / "app.py")
FIGURES = {
    "AAPL": {"revenue_growth": 0.15, "net_margin": 0.28, "trailing_pe": 38.4},
    "RIVN": {"revenue_growth": 0.08, "net_margin": -0.68},
}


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
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Thesis").run()
    return at, calls


def result_of(at, ticker):
    table = at.dataframe[-1].value
    return table.loc[table["Ticker"] == ticker, "Result"].item()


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


def test_open_thesis_shows_each_rule(app):
    at, _ = app
    at.selectbox[0].set_value("RIVN").run()
    assert any(e.label.startswith("Rule check") and "Needs review" in e.label for e in at.expander)
    lines = [m.value for m in at.markdown if m.value.startswith("- :red[")]
    assert lines == ["- :red[Revenue growth > 20%: now 8.00% (breach)]",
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
