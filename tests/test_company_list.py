"""The company list behind the "Company or ticker" picker. The SEC list is faked."""
import pandas as pd
import pytest

import src.data_sources.company_list as cl

FRAME = pd.DataFrame({
    "ticker": ["RIVN", "KO", "COCSF", "BRK-B", "AAPL", "AAPL", "BRK.A", "XYZ", None],
    "company": ["Rivian Automotive, Inc. / DE", "COCA COLA CO", "COCA COLA FEMSA SAB DE CV",
                "BERKSHIRE HATHAWAY INC", "Apple Inc.", "Apple duplicate", "Berkshire A",
                "  ", "No ticker"],
    "exchange": ["Nasdaq", "NYSE", "OTC", "NYSE", "Nasdaq", "Nasdaq", "NYSE", "CBOE", "NYSE"],
})


@pytest.fixture
def fake(monkeypatch):
    cl.company_list.cache_clear()
    monkeypatch.setattr(cl, "_load", lambda: FRAME)
    yield
    cl.company_list.cache_clear()


def test_listed_companies_only_one_per_ticker_sorted(fake):
    assert cl.company_list() == (
        ("AAPL", "Apple Inc."), ("BRK-A", "Berkshire A"), ("BRK-B", "BERKSHIRE HATHAWAY INC"),
        ("KO", "COCA COLA CO"), ("RIVN", "Rivian Automotive, Inc."), ("XYZ", "XYZ"))


def test_unreadable_list_is_empty(monkeypatch):
    cl.company_list.cache_clear()

    def broken():
        raise OSError("no parquet")
    monkeypatch.setattr(cl, "_load", broken)
    assert cl.company_list() == ()
    cl.company_list.cache_clear()


@pytest.mark.parametrize("name, clean", [
    ("Rivian Automotive, Inc. / DE", "Rivian Automotive, Inc."), ("ACME CORP /MD/", "ACME CORP"),
    ("Apple  Inc.", "Apple Inc."), ("", None), (None, None)])
def test_clean_name(name, clean):
    assert cl.clean_name(name) == clean


def test_options_put_holdings_first_and_leave_out_existing_theses(fake):
    options = cl.picker_options(cl.company_list(), exclude={"AAPL"},
                                first=["RIVN", "AAPL", "NEWCO", "RIVN"])
    assert options == ["RIVN · Rivian Automotive, Inc.", "NEWCO", "BRK-A · Berkshire A",
                       "BRK-B · BERKSHIRE HATHAWAY INC", "KO · COCA COLA CO", "XYZ"]


@pytest.mark.parametrize("choice, ticker", [
    ("RIVN · Rivian Automotive, Inc.", "RIVN"), ("rivn ", "rivn"), ("XYZ", "XYZ"),
    (None, ""), ("", "")])
def test_ticker_from_option(choice, ticker):
    assert cl.ticker_from_option(choice) == ticker


def test_real_bundled_list_has_the_demo_tickers():
    """The list that ships with edgartools (offline). Skipped if it cannot be read."""
    cl.company_list.cache_clear()
    companies = dict(cl.company_list())
    if not companies:
        pytest.skip("edgartools company list not available")
    for ticker in ("AAPL", "MSFT", "JPM", "KO", "XOM", "BRK-B", "RIVN", "RDDT", "NVDA"):
        assert ticker in companies
    assert companies["RIVN"] == "Rivian Automotive, Inc."
