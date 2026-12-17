"""The Portfolio page (Add a stock, the Portfolio and Watchlist tables, Manage portfolio), the
Gemini busy message and the All theses buttons, run headless with Streamlit AppTest.
Uses the offline `app` fixture of test_results_pages.py: AAPL passes, RIVN needs review,
KO has no rules, the other demo theses have no figures."""
import inspect
from types import SimpleNamespace

import pytest

import src.storage.portfolio_store as portfolio_store
import src.storage.thesis_store as thesis_store
from src.analysis.rule_checker import (
    RESULT_NOT_MONITORED, RESULT_PASS, RESULT_REVIEW, RESULT_UNAVAILABLE)
from src.ui import portfolio_table
from src.ui.portfolio_table import CHECKING, NO_THESIS
from src.validation.tickers import TickerCheck
from tests.test_results_pages import app, ai, press  # noqa: F401  (pytest fixtures)


def portfolio(at):
    at.sidebar.radio[0].set_value("Portfolio")
    return at.run()


def row_buttons(at):
    """[(ticker, button label)] of the table rows, top to bottom."""
    return [(b.key.removeprefix("row_"), b.label) for b in at.button
            if (b.key or "").startswith("row_")]


def text(at):
    return " ".join(m.value for m in at.markdown)


@pytest.fixture
def valid_tickers(monkeypatch):
    monkeypatch.setattr(portfolio_store, "check_ticker", lambda t: TickerCheck(t, "valid"))


# --- the tables -----------------------------------------------------------------------

def test_rows_needing_attention_come_first_with_one_action_each(app):
    at, _ = app
    portfolio(at)
    assert not at.exception
    assert row_buttons(at) == [
        ("RIVN", "Review"), ("MSFT", "Open"), ("JPM", "Open"), ("XOM", "Open"),
        ("BRK-B", "Open"), ("RDDT", "Open"), ("AAPL", "Open"), ("KO", "Open"),  # portfolio
        ("NVDA", "Open")]                                                       # watchlist
    assert not at.dataframe                       # no raw table and no cards any more
    assert at.subheader[0].value == "Your portfolio"


def test_shares_cost_and_cost_basis(app):
    at, _ = app
    portfolio(at)
    values = [m.value for m in at.markdown]
    assert "12.5" in values and "\\$320.00" in values and "\\$4,000.00" in values  # BRK-B
    assert "**RIVN** · :gray[Rivian Automotive, Inc.]" in values
    assert ":red-badge[Needs review]" in values and ":gray-badge[Not monitored]" in values


def test_watchlist_shows_considering_theses(app):
    at, _ = app
    portfolio(at)
    assert [s.value for s in at.main.subheader] == ["Your portfolio", "Watchlist"]
    assert "Considering" in [m.value for m in at.markdown]


def test_review_opens_the_stock_page_on_rule_check(app):
    at, _ = app
    portfolio(at)
    next(b for b in at.button if b.key == "row_RIVN").click().run()
    assert at.sidebar.radio[0].value == "Stock"
    assert at.session_state["selected_ticker"] == "RIVN"
    assert at.session_state["stock_tab"] == "Rule check"


def test_open_opens_the_stock_page_on_overview(app):
    at, _ = app
    portfolio(at)
    next(b for b in at.button if b.key == "row_AAPL").click().run()
    assert at.sidebar.radio[0].value == "Stock"
    assert at.session_state["selected_ticker"] == "AAPL"
    assert at.session_state["stock_tab"] == "Overview"


def test_write_thesis_opens_new_thesis_with_the_company_filled_in(app):
    at, _ = app
    holdings = portfolio_store.load_portfolio()
    portfolio_store.save_portfolio(holdings + [{"ticker": "TSLA", "shares": 3, "avg_cost": 200}])
    portfolio(at)
    assert row_buttons(at)[-2] == ("TSLA", "Write thesis")    # last of the portfolio rows
    next(b for b in at.button if b.key == "row_TSLA").click().run()
    assert at.sidebar.radio[0].value == "Thesis"
    picker = next(s for s in at.selectbox if s.label == "Company or ticker")
    assert picker.value == "TSLA · Tesla, Inc."


def test_labels_and_order_helpers():
    assert portfolio_table.thesis_label(None, {}) == NO_THESIS
    assert portfolio_table.thesis_label({"ticker": "X"}, {}) == CHECKING
    rows = [{"label": label} for label in (NO_THESIS, RESULT_PASS, CHECKING,
                                           RESULT_NOT_MONITORED, RESULT_UNAVAILABLE,
                                           RESULT_REVIEW)]
    assert [r["label"] for r in portfolio_table.by_urgency(rows)] == [
        RESULT_REVIEW, RESULT_UNAVAILABLE, RESULT_PASS, RESULT_NOT_MONITORED, CHECKING,
        NO_THESIS]
    assert portfolio_table.shares_text(200.0) == "200"
    assert portfolio_table.shares_text(1234.5) == "1,234.5"
    assert portfolio_table.money(4000) == "\\$4,000.00"


def test_checking_label_while_figures_are_fetched(app):
    at, _ = app
    import src.ui.results_pages as results_pages
    results_pages._cached_fundamentals.clear()   # nothing kept: every check fetches again
    at.session_state[results_pages.FETCHED_KEY] = {}
    at.session_state[results_pages.FAILED_KEY] = {}
    drawn = []
    real = portfolio_table._draw
    portfolio_table._draw = lambda *args, **kw: drawn.append(dict(args[3])) or real(*args, **kw)
    try:
        portfolio(at)
    finally:
        portfolio_table._draw = real
    assert len(drawn) > 1 and "RIVN" not in drawn[0]   # first drawing: RIVN still Checking…
    assert "RIVN" in drawn[-1]


# --- add a stock ------------------------------------------------------------------------

def add_picker(at):
    return next(s for s in at.selectbox if s.label == "Company or ticker")


def test_add_a_stock_is_above_the_table_and_closed_when_there_are_holdings(app):
    at, _ = app
    portfolio(at)
    expanders = [e.label for e in at.expander]
    assert expanders[0] == "Add a stock" and expanders[-1] == "Manage portfolio"
    assert at.expander[0].proto.expanded is False


def test_add_a_stock_is_open_when_the_portfolio_is_empty(app):
    at, _ = app
    portfolio_store.save_portfolio([])
    portfolio(at)
    assert at.expander[0].proto.expanded is True
    assert any("Your portfolio is empty" in i.value for i in at.info)


def test_add_a_stock_with_the_picker_then_offer_a_thesis(app, valid_tickers):
    at, _ = app
    portfolio(at)
    add_picker(at).set_value("TSLA · Tesla, Inc.")
    at.number_input[0].set_value(40)
    at.number_input[1].set_value(170)
    press(at, "Add stock")
    assert not at.exception
    assert {"ticker": "TSLA", "shares": 40.0, "avg_cost": 170.0} in portfolio_store.load_portfolio()
    assert any(s.value == "TSLA added to your portfolio." for s in at.success)
    press(at, "Write a thesis for TSLA")
    assert at.sidebar.radio[0].value == "Thesis"
    assert add_picker(at).value == "TSLA · Tesla, Inc."


def test_adding_a_stock_with_a_thesis_offers_to_open_it(app, valid_tickers):
    at, _ = app
    portfolio(at)
    add_picker(at).set_value("NVDA · NVIDIA CORP")           # NVDA has a thesis
    at.number_input[0].set_value(2)
    at.number_input[1].set_value(120)
    press(at, "Add stock")
    assert [b.label for b in at.button if b.label.startswith("Open NVDA")] == ["Open NVDA"]


def test_watchlist_stocks_come_first_in_the_add_picker(app):
    at, _ = app
    portfolio(at)
    assert add_picker(at).options[0] == "NVDA · NVIDIA CORP"


def test_a_typed_ticker_can_be_added(app, valid_tickers):
    at, _ = app
    portfolio(at)
    next(t for t in at.text_input if t.label.startswith("Not in the list?")).set_value("newco")
    at.number_input[0].set_value(1)
    at.number_input[1].set_value(10)
    press(at, "Add stock")
    assert any(h["ticker"] == "NEWCO" for h in portfolio_store.load_portfolio())


def test_adding_without_a_company_or_shares_says_what_to_do(app, valid_tickers):
    at, _ = app
    portfolio(at)
    press(at, "Add stock")
    assert any(e.value == "Choose a company or type a ticker first. Nothing was added."
               for e in at.error)
    add_picker(at).set_value("TSLA · Tesla, Inc.")
    press(at, "Add stock")
    assert any(e.value == "Shares must be a number greater than 0." for e in at.error)


def test_add_form_does_not_submit_on_enter():
    import src.ui.input_pages as input_pages
    assert "enter_to_submit=False" in inspect.getsource(input_pages._add_form)


# --- manage portfolio ------------------------------------------------------------------

def test_remove_one_holding(app):
    at, _ = app
    portfolio(at)
    next(m for m in at.multiselect if m.label == "Holdings to remove").select("KO").run()
    press(at, "Remove")
    assert all(h["ticker"] != "KO" for h in portfolio_store.load_portfolio())
    assert any(s.value.startswith("Removed KO (60 shares at \\$58.00). Add it again")
               for s in at.success)
    assert thesis_store.get_latest_thesis("KO") is not None      # the thesis is kept


def test_remove_several_holdings(app):
    at, _ = app
    portfolio(at)
    box = next(m for m in at.multiselect if m.label == "Holdings to remove")
    box.select("KO").select("XOM").run()
    press(at, "Remove")
    left = {h["ticker"] for h in portfolio_store.load_portfolio()}
    assert not {"KO", "XOM"} & left and "AAPL" in left
    assert any(s.value.startswith("Removed KO (60 shares at \\$58.00), XOM (30 shares at "
                                  "\\$95.00). Add them again") for s in at.success)


def test_remove_is_disabled_until_a_holding_is_chosen(app):
    at, _ = app
    portfolio(at)
    assert next(b for b in at.button if b.label == "Remove").disabled


def test_status_mismatch_is_worded_for_the_portfolio_page(app):
    at, _ = app
    holdings = portfolio_store.load_portfolio()
    portfolio_store.save_portfolio(holdings + [{"ticker": "NVDA", "shares": 5, "avg_cost": 120}])
    portfolio(at)
    assert any(m.value == "**NVDA** · :gray[NVIDIA CORP]  \n:orange[⚠ Thesis says Considering]"
               for m in at.markdown)
    assert not any("Already on Portfolio page" in m.value for m in at.markdown)


# --- All theses: a Review or Open button on every row ------------------------------------

def test_all_theses_has_a_button_per_row(app):
    at, _ = app
    table = at.dataframe[-1].value
    actions = dict(zip(table["Ticker"], table["Action"]))
    assert actions["RIVN"] == "Review" and actions["AAPL"] == "Open"
    assert set(actions.values()) == {"Review", "Open"}
    assert any(c.value.startswith("Review or Open opens the stock on the Stock page.")
               for c in at.caption)


def test_clicked_row_opens_the_stock_page(monkeypatch):
    import src.ui.navigation as navigation
    import src.ui.thesis_overview as thesis_overview
    state = {thesis_overview.CLICK_KEY: {"row": 1, "label": "Review"}}
    fake = SimpleNamespace(session_state=state)
    monkeypatch.setattr(thesis_overview, "st", fake)
    monkeypatch.setattr(navigation, "st", fake)
    thesis_overview.open_clicked(["AAPL", "RIVN"])
    assert (state["page"], state["selected_ticker"], state["stock_tab"]) == (
        "Stock", "RIVN", "Rule check")


# --- Gemini busy ------------------------------------------------------------------------

def test_explain_says_gemini_is_busy(app, ai, monkeypatch):
    from tests.test_results_pages import open_stock
    import src.llm.client as client
    at, _ = app
    thesis_ai, _ = ai
    monkeypatch.setattr(thesis_ai, "explain_breach", lambda *args: None)
    monkeypatch.setattr(thesis_ai, "last_failure", lambda: client.BUSY)
    open_stock(at, "RIVN", "Rule check")
    press(at, "Explain with AI")
    assert any(w.value == "Gemini is busy right now. Try again in a minute." for w in at.warning)


def test_suggest_says_gemini_is_busy(app, ai, monkeypatch):
    from tests.test_results_pages import open_stock
    import src.llm.client as client
    at, _ = app
    thesis_ai, _ = ai
    monkeypatch.setattr(thesis_ai, "thesis_to_rules", lambda text, ticker: None)
    monkeypatch.setattr(thesis_ai, "last_failure", lambda: client.BUSY)
    open_stock(at, "RIVN", "Thesis")
    at.text_area[0].set_value("Revenue growth above 20%.")
    press(at, "Suggest rules from text")
    assert any(w.value.startswith("Gemini is busy right now.") for w in at.warning)
