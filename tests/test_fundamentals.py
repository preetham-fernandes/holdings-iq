"""get_fundamentals with yfinance and EDGAR replaced by small fake statements. No network."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

import src.data_sources.fundamentals as fundamentals
from config.metrics import METRIC_NAMES
from src.analysis.metric_calcs import NEGATIVE_EQUITY_NOTES

Y25, Y24, Y23 = pd.Timestamp("2025-12-31"), pd.Timestamp("2024-12-31"), pd.Timestamp("2023-12-31")
QUARTERS = [pd.Timestamp(d) for d in ("2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31")]


def statement(rows, columns):
    return pd.DataFrame(rows, index=columns).T


def income(**changes):
    rows = {"Total Revenue": [1000.0, 800.0, 700.0],
            "Net Income Common Stockholders": [200.0, 150.0, 100.0]}
    return statement({**rows, **changes}, [Y25, Y24, Y23])


def balance(**changes):
    rows = {"Stockholders Equity": [400.0, 300.0, 250.0], "Current Debt": [20.0, 10.0, 10.0],
            "Long Term Debt": [180.0, 190.0, 200.0], "Total Debt": [260.0, 250.0, 260.0],
            "Ordinary Shares Number": [100.0, 100.0, 100.0]}
    return statement({**rows, **changes}, [Y25, Y24, Y23])


def quarterly(values=(60.0, 50.0, 40.0, 50.0)):
    return statement({"Net Income Common Stockholders": list(values)}, QUARTERS[:len(values)])


EDGAR = {"kind": "diluted", "eps": 2.2, "eps_previous": 1.6, "fiscal_year_end": date(2025, 12, 31)}


@pytest.fixture
def fake(monkeypatch):
    """Set what the fake providers return; records the tickers requested."""
    state = {"yf": (income(), balance(), quarterly(), 4000.0), "edgar": EDGAR, "calls": []}

    def fetch(ticker):
        state["calls"].append(ticker)
        if isinstance(state["yf"], Exception):
            raise state["yf"]
        return state["yf"]
    monkeypatch.setattr(fundamentals, "_fetch_yfinance", fetch)
    monkeypatch.setattr(fundamentals, "get_annual_eps", lambda t: state["edgar"])
    return state


def test_result_shape_matches_contract(fake):
    result = fundamentals.get_fundamentals("aapl")
    assert set(result) == {"ticker", "metrics", "notes", "fiscal_year_end", "history",
                           "source", "data_mode", "as_of"}
    assert result["notes"] == {}                     # nothing missing, no fallback used
    assert list(result["metrics"]) == METRIC_NAMES
    assert result["ticker"] == "AAPL" and result["data_mode"] == "live"
    assert result["as_of"].endswith("+00:00")
    assert all(type(v) is float for v in result["metrics"].values())


def test_every_metric_against_manual_calculation(fake):
    m = fundamentals.get_fundamentals("AAPL")["metrics"]
    assert m["revenue_growth"] == pytest.approx(1000 / 800 - 1)
    assert m["eps_growth"] == pytest.approx(2.2 / 1.6 - 1)              # from EDGAR
    assert m["net_margin"] == pytest.approx(200 / 1000)
    assert m["roe"] == pytest.approx(200 / 400)
    assert m["debt_to_equity"] == pytest.approx((20 + 180) / 400)
    assert m["trailing_pe"] == pytest.approx(4000 / (60 + 50 + 40 + 50))


def test_edgar_used_sets_source_and_year_end(fake):
    fake["edgar"] = {**EDGAR, "fiscal_year_end": date(2025, 12, 27)}   # a few days apart is fine
    result = fundamentals.get_fundamentals("AAPL")
    assert result["source"] == "yfinance + SEC EDGAR"
    assert result["fiscal_year_end"] == "2025-12-27"


@pytest.mark.parametrize("edgar", [None, {**EDGAR, "fiscal_year_end": date(2024, 12, 31)}])
def test_eps_falls_back_to_yfinance(fake, edgar):
    fake["edgar"] = edgar          # EDGAR failed, or its 10-K is for another year
    result = fundamentals.get_fundamentals("AAPL")
    assert result["source"] == "yfinance"
    assert result["fiscal_year_end"] == "2025-12-31"
    assert result["metrics"]["eps_growth"] == pytest.approx((200 / 100) / (150 / 100) - 1)


def test_negative_values_returned_as_computed(fake):
    fake["yf"] = (income(**{"Net Income Common Stockholders": [-300.0, -400.0, -500.0]}),
                  balance(**{"Stockholders Equity": [-50.0, 100.0, 100.0]}),
                  quarterly((-80.0, -70.0, -90.0, -60.0)), 1800.0)
    fake["edgar"] = {**EDGAR, "eps": -3.07, "eps_previous": -4.69}
    m = fundamentals.get_fundamentals("RIVN")["metrics"]
    assert m["eps_growth"] == pytest.approx(-3.07 / -4.69 - 1)
    assert m["net_margin"] == pytest.approx(-0.3)
    assert m["roe"] == pytest.approx(6.0)                    # -300 / -50
    assert m["debt_to_equity"] == pytest.approx(-4.0)        # 200 / -50
    assert m["trailing_pe"] == pytest.approx(1800 / -300)


def test_negative_equity_keeps_the_figures_and_adds_notes(fake):
    fake["yf"] = (income(**{"Net Income Common Stockholders": [-300.0, 150.0, 100.0]}),
                  balance(**{"Stockholders Equity": [-50.0, -100.0, 250.0],
                             "Current Debt": [np.nan] * 3}), quarterly(), 4000.0)
    result = fundamentals.get_fundamentals("RDDT")
    assert result["metrics"]["roe"] == pytest.approx(6.0)             # kept, not n/a
    assert result["notes"]["roe"] == NEGATIVE_EQUITY_NOTES["roe_loss"]
    assert result["notes"]["debt_to_equity"] == (                     # after the fallback note
        "Debt from Total Debt, which can include leases. "
        + NEGATIVE_EQUITY_NOTES["debt_to_equity"])
    past, oldest = result["history"]
    assert past["metrics"]["roe"] == pytest.approx(-1.5)              # profit / negative equity
    assert past["notes"] == {"roe": NEGATIVE_EQUITY_NOTES["roe_profit"],
                             "debt_to_equity": NEGATIVE_EQUITY_NOTES["debt_to_equity"]}
    assert oldest["notes"] == {}


def test_debt_falls_back_to_total_debt(fake):
    fake["yf"] = (income(), balance(**{"Current Debt": [np.nan] * 3}), quarterly(), 4000.0)
    assert fundamentals.get_fundamentals("RIVN")["metrics"]["debt_to_equity"] == pytest.approx(260 / 400)


def test_missing_row_only_affects_its_metric(fake):
    fake["yf"] = (income(), balance(**{"Stockholders Equity": [np.nan] * 3}), quarterly(), 4000.0)
    result = fundamentals.get_fundamentals("AAPL")
    m = result["metrics"]
    assert m["roe"] is None and m["debt_to_equity"] is None
    assert m["net_margin"] == pytest.approx(0.2)
    assert result["data_mode"] == "live"


@pytest.mark.parametrize("values", [(60.0, 50.0, 40.0), (60.0, np.nan, 40.0, 50.0)])
def test_trailing_pe_needs_four_complete_quarters(fake, values):
    fake["yf"] = (income(), balance(), quarterly(values), 4000.0)
    assert fundamentals.get_fundamentals("AAPL")["metrics"]["trailing_pe"] is None


@pytest.mark.parametrize("quarters, cap", [(None, 4000.0), (pd.DataFrame(), 4000.0), (quarterly(), None)])
def test_trailing_pe_none_without_quarters_or_market_cap(fake, quarters, cap):
    fake["yf"] = (income(), balance(), quarters, cap)
    result = fundamentals.get_fundamentals("AAPL")
    assert result["metrics"]["trailing_pe"] is None
    assert result["metrics"]["roe"] is not None


def test_growth_needs_previous_consecutive_year(fake):
    gap = statement({"Total Revenue": [1000.0, 700.0],
                     "Net Income Common Stockholders": [200.0, 100.0]}, [Y25, Y23])
    fake["yf"] = (gap, balance(), quarterly(), 4000.0)
    fake["edgar"] = None
    m = fundamentals.get_fundamentals("AAPL")["metrics"]
    assert m["revenue_growth"] is None and m["eps_growth"] is None
    assert m["net_margin"] == pytest.approx(0.2)


def test_empty_column_from_provider_is_ignored(fake):
    stub = pd.Timestamp("2026-12-31")
    with_stub = income()
    with_stub.insert(0, stub, np.nan)
    fake["yf"] = (with_stub, balance(), quarterly(), 4000.0)
    assert fundamentals.get_fundamentals("AAPL")["metrics"]["revenue_growth"] == pytest.approx(0.25)


@pytest.mark.parametrize("statements", [
    (pd.DataFrame(), balance(), quarterly(), 4000.0),
    (income(), pd.DataFrame(), quarterly(), 4000.0),
    (None, None, None, None),
])
def test_no_annual_statements_returns_none(fake, statements):
    fake["yf"] = statements
    assert fundamentals.get_fundamentals("AAPL") is None


def test_provider_exception_returns_none(fake):
    fake["yf"] = ConnectionError("Yahoo down")
    assert fundamentals.get_fundamentals("AAPL") is None


def test_ticker_normalised_and_malformed_skips_network(fake):
    fundamentals.get_fundamentals(" brk.b ")
    assert fake["calls"] == ["BRK-B"]
    assert fundamentals.get_fundamentals("NOT A TICKER") is None
    assert fake["calls"] == ["BRK-B"]


def test_operating_revenue_used_when_total_revenue_missing(fake):
    # 7 Dec 2026: Yahoo sent AAPL without "Total Revenue", only "Operating Revenue"
    only_operating = income().rename(index={"Total Revenue": "Operating Revenue"})
    fake["yf"] = (only_operating, balance(), quarterly(), 4000.0)
    m = fundamentals.get_fundamentals("AAPL")["metrics"]
    assert m["revenue_growth"] == pytest.approx(0.25)
    assert m["net_margin"] == pytest.approx(0.2)


def test_both_years_use_the_same_revenue_row(fake):
    mixed = pd.concat([income(**{"Total Revenue": [np.nan, 800.0, 700.0]}),
                       statement({"Operating Revenue": [900.0, 600.0, 500.0]}, [Y25, Y24, Y23])])
    fake["yf"] = (mixed, balance(), quarterly(), 4000.0)
    assert fundamentals.get_fundamentals("AAPL")["metrics"]["revenue_growth"] == pytest.approx(900 / 600 - 1)


def test_no_revenue_row_only_affects_revenue_metrics(fake):
    fake["yf"] = (income().drop(index="Total Revenue"), balance(), quarterly(), 4000.0)
    m = fundamentals.get_fundamentals("AAPL")["metrics"]
    assert m["revenue_growth"] is None and m["net_margin"] is None
    assert m["roe"] == pytest.approx(0.5)


# --- notes: why a metric is None, or which fallback was used -----------------

def test_notes_name_the_missing_data(fake):
    fake["yf"] = (income(), balance(**{"Stockholders Equity": [np.nan] * 3}),
                  quarterly((60.0, 50.0, 40.0)), 4000.0)
    notes = fundamentals.get_fundamentals("AAPL")["notes"]
    assert notes["roe"] == "Missing data: shareholders' equity."
    assert notes["debt_to_equity"] == "Missing data: shareholders' equity."
    assert notes["trailing_pe"] == "Missing data: net income for 4 complete quarters."
    assert "net_margin" not in notes


def test_notes_for_zero_denominator_and_missing_previous_year(fake):
    gap = statement({"Total Revenue": [1000.0, 0.0],
                     "Net Income Common Stockholders": [200.0, 100.0]}, [Y25, Y24])
    fake["yf"] = (gap, balance(), quarterly(), 4000.0)
    assert fundamentals.get_fundamentals("AAPL")["notes"]["revenue_growth"] == "Revenue last year is zero."
    one_year = statement({"Total Revenue": [1000.0], "Net Income Common Stockholders": [200.0]}, [Y25])
    fake["yf"] = (one_year, balance(), quarterly(), 4000.0)
    fake["edgar"] = None
    notes = fundamentals.get_fundamentals("AAPL")["notes"]
    assert notes["revenue_growth"] == "Missing data: revenue last year."
    assert notes["eps_growth"] == "Missing data: EPS last year."


def test_notes_name_the_fallbacks_used(fake):
    fake["yf"] = (income().rename(index={"Total Revenue": "Operating Revenue"}),
                  balance(**{"Current Debt": [np.nan] * 3}), quarterly(), 4000.0)
    fake["edgar"] = None
    notes = fundamentals.get_fundamentals("RDDT")["notes"]
    assert notes["revenue_growth"].startswith("Revenue from Operating Revenue")
    assert notes["net_margin"].startswith("Revenue from Operating Revenue")
    assert notes["eps_growth"].startswith("EPS estimated")
    assert notes["debt_to_equity"].startswith("Debt from Total Debt")


# --- past fiscal years (history) ---------------------------------------------

def test_history_holds_the_past_years_with_the_same_formulas(fake):
    history = fundamentals.get_fundamentals("AAPL")["history"]
    assert [y["fiscal_year_end"] for y in history] == ["2024-12-31", "2023-12-31"]
    year = history[0]["metrics"]
    assert list(year) == METRIC_NAMES
    assert year["revenue_growth"] == pytest.approx(800 / 700 - 1)
    assert year["net_margin"] == pytest.approx(150 / 800)
    assert year["roe"] == pytest.approx(150 / 300)
    assert year["debt_to_equity"] == pytest.approx((10 + 190) / 300)
    assert year["eps_growth"] == pytest.approx((150 / 100) / (100 / 100) - 1)
    assert year["trailing_pe"] is None                      # no past market cap
    oldest = history[1]["metrics"]
    assert oldest["revenue_growth"] is None and oldest["eps_growth"] is None   # no year before
    assert oldest["net_margin"] == pytest.approx(100 / 700)


def test_history_is_capped_and_skips_a_missing_year(fake):
    years = [pd.Timestamp(f"{y}-12-31") for y in (2025, 2024, 2023, 2022, 2021)]
    fake["yf"] = (statement({"Total Revenue": [5.0, 4.0, 3.0, 2.0, 1.0],
                             "Net Income Common Stockholders": [1.0] * 5}, years),
                  statement({"Stockholders Equity": [10.0] * 5}, years), quarterly(), 4000.0)
    history = fundamentals.get_fundamentals("AAPL")["history"]
    assert len(history) == fundamentals.HISTORY_YEARS == 3
    assert history[-1]["metrics"]["revenue_growth"] == pytest.approx(2 / 1 - 1)
    gap = statement({"Total Revenue": [1000.0, 800.0, 600.0],
                     "Net Income Common Stockholders": [1.0] * 3}, [Y25, Y24, Y23 - pd.DateOffset(years=1)])
    fake["yf"] = (gap, balance(), quarterly(), 4000.0)
    assert fundamentals.get_fundamentals("AAPL")["history"][0]["metrics"]["revenue_growth"] is None


def test_history_failure_keeps_the_latest_figures(fake, monkeypatch):
    def broken(income, balance):
        raise ValueError("odd statement")
    monkeypatch.setattr(fundamentals, "_history", broken)
    result = fundamentals.get_fundamentals("AAPL")
    assert result["history"] == [] and result["metrics"]["roe"] is not None
