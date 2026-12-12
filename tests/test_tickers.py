"""Deterministic tests for ticker validation. The provider is mocked: no internet needed."""
import pandas as pd
import pytest
import requests
from curl_cffi.requests import exceptions as curl_exceptions
from yfinance.exceptions import YFPricesMissingError, YFRateLimitError

import src.validation.tickers as tickers

US_EQUITY_META = {"instrumentType": "EQUITY", "currency": "USD",
                  "exchangeTimezoneName": "America/New_York", "exchangeName": "NMS"}
PRICES = pd.DataFrame({"Close": [100.0, 101.5]})


@pytest.fixture(autouse=True)
def fresh_cache():
    tickers.clear_validation_cache()
    yield
    tickers.clear_validation_cache()


def provider_returns(prices=PRICES, meta=None):
    meta = US_EQUITY_META if meta is None else meta
    calls = []

    def fake(symbol):
        calls.append(symbol)
        return prices, meta
    fake.calls = calls
    return fake


def provider_raises(exc):
    def fake(symbol):
        raise exc
    return fake


# --- valid symbols and normalisation ---------------------------------------

@pytest.mark.parametrize("raw, symbol", [("AAPL", "AAPL"), ("MSFT", "MSFT"), ("aapl", "AAPL"),
                                         (" msft ", "MSFT"), ("BRK-B", "BRK-B")])
def test_valid_symbols_and_normalisation(monkeypatch, raw, symbol):
    fake = provider_returns()
    monkeypatch.setattr(tickers, "_fetch_market_metadata", fake)
    assert tickers.validate_ticker(raw) is True
    assert fake.calls == [symbol]


# --- malformed input: rejected without any provider call ---------------------

@pytest.mark.parametrize("raw", ["", "   ", "AA$PL", "AAPL1", "A B", "ZZZZINVALID", None, 123])
def test_malformed_is_rejected_without_network(monkeypatch, raw):
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_raises(AssertionError("no call expected")))
    assert tickers.validate_ticker(raw) is False
    assert tickers.check_ticker(raw).status == tickers.MALFORMED


# --- provider confirms the symbol is not usable ------------------------------

def test_unknown_symbol_is_not_found(monkeypatch):
    monkeypatch.setattr(tickers, "_fetch_market_metadata",
                        provider_raises(YFPricesMissingError("ZZZZZ", "")))
    assert tickers.validate_ticker("ZZZZZ") is False
    assert tickers.check_ticker("ZZZZZ").status == tickers.NOT_FOUND


def test_empty_market_data_response(monkeypatch):
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_returns(prices=pd.DataFrame()))
    assert tickers.validate_ticker("ABCD") is False
    assert tickers.check_ticker("ABCD").status == tickers.EMPTY_RESPONSE


@pytest.mark.parametrize("meta, status", [
    ({**US_EQUITY_META, "instrumentType": "ETF"}, tickers.NOT_EQUITY),
    ({**US_EQUITY_META, "currency": "GBp"}, tickers.NOT_USD),
    ({**US_EQUITY_META, "exchangeTimezoneName": "Europe/London"}, tickers.NOT_US_EXCHANGE),
])
def test_not_a_us_equity(monkeypatch, meta, status):
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_returns(meta=meta))
    assert tickers.validate_ticker("ABCD") is False
    assert tickers.check_ticker("ABCD").status == status


# --- provider failures: False, but never reported as "does not exist" -------

@pytest.mark.parametrize("exc, status", [
    (curl_exceptions.Timeout("timed out"), tickers.PROVIDER_TIMEOUT),
    (requests.exceptions.ReadTimeout("timed out"), tickers.PROVIDER_TIMEOUT),
    (YFRateLimitError(), tickers.PROVIDER_RATE_LIMITED),
    (curl_exceptions.ConnectionError("tunnel failed"), tickers.PROVIDER_ERROR),
    (RuntimeError("something unexpected"), tickers.PROVIDER_ERROR),
])
def test_provider_failures(monkeypatch, caplog, exc, status):
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_raises(exc))
    assert tickers.validate_ticker("AAPL") is False
    check = tickers.check_ticker("AAPL")
    assert check.status == status
    assert check.status != tickers.NOT_FOUND
    assert "Could not verify AAPL" in caplog.text


def test_provider_failure_is_not_cached(monkeypatch):
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_raises(curl_exceptions.Timeout("t")))
    assert tickers.validate_ticker("AAPL") is False
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_returns())
    assert tickers.validate_ticker("AAPL") is True


def test_confirmed_result_is_reused(monkeypatch):
    fake = provider_returns()
    monkeypatch.setattr(tickers, "_fetch_market_metadata", fake)
    assert tickers.validate_ticker("AAPL") and tickers.validate_ticker(" aapl ")
    assert fake.calls == ["AAPL"]


def test_restores_yfinance_exception_setting():
    import yfinance as yf
    before = yf.config.debug.hide_exceptions
    with tickers._provider_exceptions_visible():
        assert yf.config.debug.hide_exceptions is False
    assert yf.config.debug.hide_exceptions == before


# --- HTTP errors: 404 means the provider answered "no such symbol" ------------

class _Resp:
    def __init__(self, code):
        self.status_code = code


@pytest.mark.parametrize("exc, status", [
    (curl_exceptions.HTTPError("HTTP Error 404: ", 0, _Resp(404)), tickers.NOT_FOUND),
    (requests.exceptions.HTTPError("404", response=_Resp(404)), tickers.NOT_FOUND),
    (curl_exceptions.HTTPError("HTTP Error 429: ", 0, _Resp(429)), tickers.PROVIDER_RATE_LIMITED),
    (curl_exceptions.HTTPError("HTTP Error 500: ", 0, _Resp(500)), tickers.PROVIDER_ERROR),
    (curl_exceptions.HTTPError("HTTP Error", 0, None), tickers.PROVIDER_ERROR),
])
def test_http_errors(monkeypatch, exc, status):
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_raises(exc))
    assert tickers.validate_ticker("ZZZZZ") is False
    assert tickers.check_ticker("ZZZZZ").status == status

@pytest.mark.parametrize("raw, symbol", [("brk.b", "BRK-B"), (" BF.B ", "BF-B")])
def test_share_class_dot_becomes_hyphen(raw, symbol):
    assert tickers.normalise_ticker(raw) == symbol

# --- company name (same response as the check) -------------------------------

def test_company_name_from_the_same_request(monkeypatch):
    fake = provider_returns(meta={**US_EQUITY_META, "longName": " Rivian  Automotive, Inc. ",
                                  "shortName": "Rivian Automotive, Inc."})
    monkeypatch.setattr(tickers, "_fetch_market_metadata", fake)
    assert tickers.validate_ticker("RIVN")
    assert tickers.company_name("rivn") == "Rivian Automotive, Inc."
    assert tickers.check_ticker("RIVN").name == "Rivian Automotive, Inc."
    assert fake.calls == ["RIVN"]                       # the name costs no extra request


def test_company_name_without_fetch_only_reads_the_cache(monkeypatch):
    fake = provider_returns(meta={**US_EQUITY_META, "longName": "Apple Inc."})
    monkeypatch.setattr(tickers, "_fetch_market_metadata", fake)
    assert tickers.company_name("AAPL", fetch=False) is None and fake.calls == []
    assert tickers.company_name("AAPL") == "Apple Inc."
    assert tickers.company_name("AAPL", fetch=False) == "Apple Inc."


@pytest.mark.parametrize("meta", [US_EQUITY_META, {**US_EQUITY_META, "longName": "  "},
                                  {**US_EQUITY_META, "instrumentType": "ETF",
                                   "longName": "SPDR S&P 500"}])
def test_company_name_none_without_a_name_or_for_a_rejected_ticker(monkeypatch, meta):
    monkeypatch.setattr(tickers, "_fetch_market_metadata", provider_returns(meta=meta))
    assert tickers.company_name("SPY") is None


def test_company_name_waits_after_a_provider_failure(monkeypatch):
    monkeypatch.setattr(tickers, "_fetch_market_metadata",
                        provider_raises(curl_exceptions.Timeout("t")))
    assert tickers.company_name("AAPL") is None
    fake = provider_returns(meta={**US_EQUITY_META, "longName": "Apple Inc."})
    monkeypatch.setattr(tickers, "_fetch_market_metadata", fake)
    assert tickers.company_name("AAPL") is None and fake.calls == []   # not asked again yet
    assert tickers.validate_ticker("AAPL")                             # validation still asks
    assert tickers.company_name("AAPL") == "Apple Inc."
    assert tickers.company_name("not a ticker") is None
