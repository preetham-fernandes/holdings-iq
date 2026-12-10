"""get_earnings and get_corporate_actions with the yfinance downloads replaced. No network."""
from datetime import date

import pandas as pd
import pytest

import src.data_sources.events as events
from tests.test_event_calcs import AAPL_EX_DIV, AAPL_PAY, AAPL_START, DATES, actions_frame

INFO = {"earningsTimestampStart": AAPL_START, "earningsTimestampEnd": AAPL_START,
        "isEarningsDateEstimate": True, "exDividendDate": AAPL_EX_DIV, "dividendDate": AAPL_PAY}
ACTIONS = actions_frame([("2026-08-11", 0.26), ("2026-11-12", 0.27)], [("2026-06-10", 4.0)])


@pytest.fixture
def fake(monkeypatch):
    data = {"info": INFO, "dates": DATES, "actions": ACTIONS}
    monkeypatch.setattr(events, "_fetch_info", lambda stock: data["info"])
    monkeypatch.setattr(events, "_fetch_earnings_dates", lambda stock: data["dates"])
    monkeypatch.setattr(events, "_fetch_actions", lambda stock: data["actions"])
    monkeypatch.setattr(events, "today_utc", lambda: date(2026, 12, 10))
    return data


def test_earnings_result(fake):
    result = events.get_earnings(" aapl ")
    assert result["ticker"] == "AAPL" and result["source"] == "yfinance"
    assert result["data_mode"] == "live" and result["as_of"].endswith("+00:00")
    assert result["upcoming"] == {"date": "2027-01-28", "time": "2027-01-28T21:00:00+00:00",
                                  "confirmed": False, "eps_estimate": 2.67}
    assert len(result["history"]) == 3


def test_corporate_actions_result(fake):
    result = events.get_corporate_actions("AAPL")
    assert set(result) == {"ticker", "earnings", "dividend", "split", "source", "data_mode",
                           "as_of"}
    assert result["dividend"]["change"] == "raised"
    assert result["split"] == {"date": "2026-06-10", "ratio": "4-for-1"}
    assert result["earnings"]["upcoming"]["date"] == "2027-01-28"


def test_missing_parts_are_none_inside_the_result(fake):
    fake.update(info={"shortName": "Reddit"}, dates=None, actions=actions_frame())
    result = events.get_corporate_actions("RDDT")
    assert result["earnings"] is None and result["dividend"] is None and result["split"] is None
    assert events.get_earnings("RDDT") is None


@pytest.mark.parametrize("dates, actions", [(None, None), (pd.DataFrame(), pd.DataFrame())])
def test_nothing_at_all_is_none(fake, dates, actions):
    # Unknown symbol in the 10 Dec smoke test: info failed (404), empty frames came back
    fake.update(info={}, dates=dates, actions=actions)
    assert events.get_corporate_actions("ZZZZZ") is None


def test_unknown_symbol_info_with_only_empty_fields_is_nothing(monkeypatch):
    # 10 Dec smoke test: ZZZZZ got HTTP 404 and yfinance still returned this dict
    class Stock:
        ticker, info = "ZZZZZ", {"trailingPegRatio": None}

        def get_earnings_dates(self, limit):
            return None

        def get_actions(self, period):
            return pd.DataFrame()
    monkeypatch.setattr(events.yf, "Ticker", lambda symbol: Stock())
    assert events.get_corporate_actions("ZZZZZ") is None


@pytest.mark.parametrize("ticker", ["", "  ", None])
def test_bad_ticker_is_none(fake, ticker):
    assert events.get_earnings(ticker) is None and events.get_corporate_actions(ticker) is None


def test_download_errors_do_not_raise(monkeypatch):
    class Broken:
        ticker = "AAPL"

        @property
        def info(self):
            raise RuntimeError("Yahoo down")

        def get_earnings_dates(self, limit):
            raise ValueError("no table")

        def get_actions(self, period):
            raise ConnectionError("offline")
    monkeypatch.setattr(events.yf, "Ticker", lambda symbol: Broken())
    assert events.get_corporate_actions("AAPL") is None
    assert events.get_earnings("AAPL") is None
