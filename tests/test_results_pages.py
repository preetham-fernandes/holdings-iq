"""The Thesis page and the Stock page (rule checks, events, thesis form, AI), run headless
with Streamlit AppTest. Every data source (fundamentals, events and filings, price, price
history, sector, news, FinBERT, company names) is replaced with a fake and the data files go
to a temporary folder, so no internet is needed and data/user/ is not touched."""
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import src.storage.portfolio_store as portfolio_store
import src.storage.thesis_store as thesis_store
import src.ui.events_panel as events_panel
import src.ui.results_pages as results_pages
from config.metrics import METRIC_NAMES
from src.validation.tickers import TickerCheck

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
HISTORY = {   # past fiscal years, newest first (RIVN's real figures from the probe)
    "RIVN": [{"fiscal_year_end": "2024-12-31", "metrics": {"revenue_growth": 0.1209,
                                                         "net_margin": -0.9551}},
             {"fiscal_year_end": "2023-12-31", "metrics": {"revenue_growth": 1.6743,
                                                         "net_margin": -1.2251}},
             {"fiscal_year_end": "2022-12-31", "metrics": {"revenue_growth": None,
                                                         "net_margin": -4.0724}}],
}
NAMES = {"AAPL": "Apple Inc.", "RIVN": "Rivian Automotive, Inc."}
COMPANIES = (("AAPL", "Apple Inc."), ("NVDA", "NVIDIA CORP"), ("RIVN", "Rivian Automotive, Inc."),
             ("TSLA", "Tesla, Inc."))
FILINGS = {"RIVN": [{"date": "2026-12-09", "form": "8-K", "items": ["3.02", "9.01"],
                     "labels": ["Private share sale"],
                     "url": "https://www.sec.gov/rivn-index.html"}]}


def offline_stock_page(monkeypatch):
    """No price, price history, sector or news (the Stock page says so), and FinBERT is
    never loaded."""
    import src.ui.news_tab as news_tab
    import src.ui.stock_chart as stock_chart
    for name in ("get_price", "get_price_history", "get_sector"):
        monkeypatch.setattr(stock_chart, name, lambda symbol: None)
    for name in ("get_company_news", "get_industry_news"):
        monkeypatch.setattr(news_tab, name, lambda key: None)
    for name in ("finnhub_key_present", "marketaux_key_present"):
        monkeypatch.setattr(news_tab, name, lambda: False)
    monkeypatch.setattr(news_tab, "add_sentiment", lambda articles: articles)
    for cached in (stock_chart._cached_history, stock_chart._cached_price,
                   stock_chart._cached_sector, news_tab._cached_company,
                   news_tab._cached_industry, news_tab._cached_scores):
        cached.clear()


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
        history = [{"fiscal_year_end": y["fiscal_year_end"],
                    "metrics": {name: None for name in METRIC_NAMES} | y["metrics"]}
                   for y in HISTORY.get(ticker, [])]
        return {"ticker": ticker, "metrics": metrics, "notes": {}, "fiscal_year_end": "2025-12-31",
                "history": history, "source": "yfinance", "data_mode": "live",
                "as_of": "2026-12-09T17:00:00+00:00"}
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
    import src.ui.events_tab as events_tab
    import src.ui.sidebar_alerts as sidebar_alerts
    import src.ui.thesis_overview as thesis_overview
    import src.ui.thesis_pages as thesis_pages
    import src.ui.thesis_ai as thesis_ai
    import src.ui.stock_page as stock_page
    for module in (events_panel, events_tab, sidebar_alerts, thesis_overview, stock_page,
                   thesis_ai):
        monkeypatch.setattr(module, "today_utc", lambda: TODAY)   # tests do not age
    for module in (results_pages, stock_page):                       # no Yahoo for names
        monkeypatch.setattr(module, "company_name", lambda t, fetch=True: NAMES.get(t))
    import src.data_sources.company_list as company_list
    import src.ui.input_pages as input_pages
    for module in (thesis_pages, input_pages, company_list):   # no SEC list download
        monkeypatch.setattr(module, "company_list", lambda: COMPANIES)
    monkeypatch.setattr(company_list, "company_name", lambda t, fetch=True: NAMES.get(t))
    offline_stock_page(monkeypatch)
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
    open_stock(at, "RIVN")
    assert len(calls) == fetched


def test_refresh_fetches_again(app):
    at, calls = app
    fetched = len(calls)
    next(b for b in at.button if b.label == "Refresh now").click().run()
    assert len(calls) == 2 * fetched


def open_stock(at, ticker, tab="Overview"):
    """The Stock page with this ticker on this tab, as the Open buttons do."""
    at.session_state["selected_ticker"] = ticker
    at.session_state["stock_tab"] = tab
    at.sidebar.radio[0].set_value("Stock")
    return at.run()


open_tab = open_stock


def header(at):
    return next(m.value for m in at.markdown if m.value.startswith("**"))


def test_open_thesis_shows_each_rule(app):
    at, _ = app
    open_tab(at, "RIVN", "Rule check")
    assert not at.exception
    assert header(at).startswith("**RIVN** · Rivian Automotive, Inc. · Price not available")
    assert "Rule check :red-badge[Needs review]" in header(at)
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
    at.run()
    table = at.dataframe[-1].value
    assert table.loc[table["Ticker"] == "NVDA", "Position"].item() == "⚠ Already on Portfolio page"
    open_stock(at, "NVDA", "Thesis")
    assert any("change the status to purchased" in w.value for w in at.warning)


def test_mismatch_warning_shown_once_after_saving(app):
    at, _ = app
    holdings = portfolio_store.load_portfolio()
    portfolio_store.save_portfolio(holdings + [{"ticker": "NVDA", "shares": 1, "avg_cost": 100}])
    open_stock(at, "NVDA", "Thesis")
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
    open_stock(at, "JPM")
    assert (":orange-badge[Earnings in 26 days (5 Jan 2027, confirmed): review before the "
            "results]") in header(at)
    open_stock(at, "RIVN")
    assert ":blue-badge[New filing: Private share sale (9 Dec)]" in header(at)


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
    assert at.sidebar.radio[0].value == "Stock"
    assert at.session_state["selected_ticker"] == "RIVN"
    assert at.session_state["stock_tab"] == "Rule check"      # RIVN needs review
    assert any(c.value.startswith("Opens RIVN on the Stock page.") for c in at.sidebar.caption)


def test_events_are_cached_between_reruns(app):
    at, _ = app
    loaded = len(at.event_calls)
    at.checkbox[0].check().run()
    assert len(at.event_calls) == loaded


def markdown_text(at):
    return " ".join(m.value for m in at.markdown)


def test_summary_line_above_the_tabs(app):
    at, _ = app
    open_stock(at, "AAPL")
    assert header(at) == ("**AAPL** · Apple Inc. · Price not available  \nRule check "
                          ":green-badge[Pass] · Next event: Earnings 28 Jan 2027, in 49 days "
                          "(expected)")
    assert [t.label for t in at.tabs] == ["Overview", "Thesis", "Rule check",
                                          "Events and filings", "News", "Thesis history"]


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
    assert ("To change a thesis, open it from All theses. [Jump to all theses ↓](#all-theses)"
            in captions)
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
    at.run()                                        # a rerun: nothing new is fetched
    assert len(at.event_calls) == loaded
    assert any("badge[" in m.value for m in at.sidebar.markdown)
    assert callable(sidebar_alerts.ready)


# --- AI: suggest rules and explain a breach (CONTRACT section 13) ---------------------

@pytest.fixture
def ai(monkeypatch):
    import src.ui.thesis_ai as thesis_ai
    calls = {"rules": [], "explain": []}
    reply = {"rules": [{"metric": "roe", "operator": ">=", "value": 0.15},
                       {"metric": "revenue_growth", "operator": ">", "value": 0.2}],
             "dropped": [{"rule": "free_cash_flow > 0", "kind": "unsupported",
                          "reason": "this metric isn't supported yet",
                          "detail": "free cash flow"}],
             "ignored": ["Strong brand."], "notes": []}
    monkeypatch.setattr(thesis_ai, "gemini_key_present", lambda: True)
    monkeypatch.setattr(thesis_ai, "thesis_to_rules",
                        lambda text, ticker: calls["rules"].append((text, ticker)) or reply)
    def explain(record, table, year, history, events, news=None):
        calls["explain"].append(record["ticker"])
        calls["facts"] = (history, events)
        return {"what_changed": "Revenue grew 8.39%, short of your 20% rule.",
                "why_it_matters": "You bought for growth above 20%.",
                "look_next": "The next annual report."}
    monkeypatch.setattr(thesis_ai, "explain_breach", explain)
    return thesis_ai, calls


def press(at, label):
    next(b for b in at.button if b.label == label).click().run()


def test_suggest_adds_new_rules_to_the_table_without_saving(app, ai):
    at, _ = app
    thesis_ai, calls = ai
    open_stock(at, "RIVN", "Thesis")
    at.text_area[0].set_value("ROE at least 15% and revenue growth above 20%. Strong brand.")
    press(at, "Suggest rules from text")
    assert not at.exception
    assert calls["rules"] == [("ROE at least 15% and revenue growth above 20%. Strong brand.",
                               "RIVN")]
    success = " ".join(s.value for s in at.success)
    assert "Added 1 rule from your text, row 3: ROE >= 15%." in success   # 1 was a duplicate
    captions = " ".join(c.value for c in at.caption)
    assert "1 suggested rule was already in the table." in captions
    assert "Free cash flow can't be checked yet, so it wasn't added." in captions
    assert ('Kept in your text but not checked, because it has no number for one of the six '
            'metrics: "Strong brand."') in captions
    seed = at.session_state["ai_suggestion"]["RIVN_1"]
    assert seed["rules"][-1] == {"metric": "roe", "operator": ">=", "value": 0.15}
    assert thesis_store.get_latest_thesis("RIVN")["version"] == 1        # nothing saved yet


def test_suggested_rules_are_saved_with_save_thesis(app, ai):
    at, _ = app
    open_stock(at, "RIVN", "Thesis")
    at.text_area[0].set_value("ROE at least 15% and revenue growth above 20%.")
    press(at, "Suggest rules from text")
    press(at, "Save thesis")
    saved = thesis_store.get_latest_thesis("RIVN")
    assert saved["version"] == 2
    assert {"metric": "roe", "operator": ">=", "value": 0.15} in saved["rules"]


def test_suggest_without_a_key_explains_what_to_do(app, ai, monkeypatch):
    at, _ = app
    thesis_ai, calls = ai
    monkeypatch.setattr(thesis_ai, "gemini_key_present", lambda: False)
    open_stock(at, "RIVN", "Thesis")
    press(at, "Suggest rules from text")
    assert any("need a Gemini API key" in w.value for w in at.warning) and calls["rules"] == []


def test_explain_button_only_on_a_thesis_that_needs_review(app, ai):
    at, _ = app
    thesis_ai, calls = ai
    open_tab(at, "AAPL", "Rule check")                                   # Pass
    assert not [b for b in at.button if b.label == "Explain with AI"]
    open_tab(at, "RIVN", "Rule check")                                   # Needs review
    press(at, "Explain with AI")
    assert calls["explain"] == ["RIVN"]
    markdown = " ".join(m.value for m in at.markdown)
    assert "**Why RIVN needs review**" in markdown
    for title in ("What changed", "Why it matters for your thesis", "What to look at next"):
        assert f"**{title}**" in markdown
    assert "Revenue grew 8.39%, short of your 20% rule." in markdown
    assert any(c.value == thesis_ai.NEWS_NOTE for c in at.caption)
    assert not any("Python" in c.value or "Gemini (" in c.value for c in at.caption)
    history, events = calls["facts"]
    assert history[0].startswith("Revenue growth > 20%: FY2023 167.43% (pass), FY2024 12.09% "
                                 "(breach), FY2025 8.00% (breach). Breached for the last 2 "
                                 "years, since FY2024 (passed in FY2023)")
    assert "Important SEC filings in the last 30 days: Private share sale (9 Dec)." in events
    open_tab(at, "RIVN", "Rule check")                                   # kept: no new call
    assert calls["explain"] == ["RIVN"]


def test_explain_failure_says_so_without_naming_the_tools(app, ai, monkeypatch):
    at, _ = app
    thesis_ai, calls = ai
    monkeypatch.setattr(thesis_ai, "explain_breach", lambda *args: None)
    open_tab(at, "RIVN", "Rule check")
    press(at, "Explain with AI")
    assert any(w.value == thesis_ai.NOT_SHOWN for w in at.warning)


def test_past_years_table_on_the_rule_check_tab(app):
    at, _ = app
    open_tab(at, "RIVN", "Rule check")
    assert not at.exception
    markdown = " ".join(m.value for m in at.markdown)
    assert "**If these rules had been in place**" in markdown
    table = next(d.value for d in at.dataframe if "Rule" in d.value.columns)
    assert list(table.columns) == ["Rule", "FY2022", "FY2023", "FY2024", "FY2025 (now)"]
    growth = table.loc[table["Rule"] == "Revenue growth > 20%"].iloc[0]
    assert list(growth)[1:] == ["n/a", "167.43% pass", "12.09% breach", "8.00% breach"]
    assert ("**Revenue growth > 20%**: breached for the last 2 years, since FY2024 "
            "(passed in FY2023), worsening every year.") in markdown
    assert ("**Net margin > -50%**: breached in all 4 years shown, improving every "
            "year.") in markdown


def test_past_years_note_when_yahoo_has_none(app):
    at, _ = app
    open_tab(at, "AAPL", "Rule check")
    assert any(c.value == "No past annual figures for AAPL right now." for c in at.caption)


def test_company_name_in_the_summary_and_all_theses(app):
    at, _ = app
    assert result_of(at, "AAPL", "Company") == "Apple Inc."
    assert result_of(at, "KO", "Company") == ""        # in neither the SEC list nor Yahoo
    open_stock(at, "RIVN")
    assert header(at).startswith("**RIVN** · Rivian Automotive, Inc. · ")


# --- new thesis form: company picker, Enter, status labels --------------------------------

def picker(at):
    return next(s for s in at.selectbox if s.label == "Company or ticker")


def test_picker_lists_companies_without_a_thesis(app):
    at, _ = app
    box = picker(at)
    assert box.options == ["TSLA · Tesla, Inc."]           # AAPL, NVDA, RIVN have theses
    assert box.value is None
    assert [o for o in at.radio if o.label == "Status"][0].options == ["Purchased",
                                                                      "Considering"]


def test_new_thesis_from_a_picked_company(app, monkeypatch):
    at, _ = app
    monkeypatch.setattr(thesis_store, "check_ticker", lambda t: TickerCheck(t, "valid"))
    picker(at).set_value("TSLA · Tesla, Inc.")
    next(r for r in at.radio if r.label == "Status").set_value("Considering")
    at.text_area[0].set_value("Cars and energy.")
    press(at, "Save thesis")
    assert not at.exception
    saved = thesis_store.get_latest_thesis("TSLA")
    assert saved["ticker"] == "TSLA" and saved["status"] == "considering"
    # the new thesis opens on the Stock page, on Rule check, with the saved message
    assert at.sidebar.radio[0].value == "Stock"
    assert at.session_state["selected_ticker"] == "TSLA"
    assert at.session_state["stock_tab"] == "Rule check"
    assert any(s.value == "Saved TSLA thesis, version 1." for s in at.success)


def test_a_typed_ticker_is_used_instead_of_the_picked_company(app, monkeypatch):
    at, _ = app
    monkeypatch.setattr(thesis_store, "check_ticker", lambda t: TickerCheck(t, "valid"))
    picker(at).set_value("TSLA · Tesla, Inc.")
    next(t for t in at.text_input if t.label == "Ticker").set_value("newco")
    at.text_area[0].set_value("Just listed.")
    press(at, "Save thesis")
    assert thesis_store.get_latest_thesis("NEWCO") is not None
    assert thesis_store.get_latest_thesis("TSLA") is None


def test_saving_without_a_company_says_what_to_do(app):
    at, _ = app
    at.text_area[0].set_value("No ticker yet.")
    press(at, "Save thesis")
    assert any(e.value == "Choose a company or type a ticker first. Nothing was saved."
               for e in at.error)


def test_form_does_not_submit_on_enter():
    import inspect
    import src.ui.thesis_pages as thesis_pages
    assert "enter_to_submit=False" in inspect.getsource(thesis_pages.render_editor)
