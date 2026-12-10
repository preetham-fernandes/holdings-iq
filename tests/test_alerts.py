"""Alerts: earnings within 30 days and important SEC filings of the last 30 days."""
from datetime import date

import pytest

from src.analysis.alerts import (
    alert_text, breached_rules, earnings_soon, earnings_text, filing_text, important_filings,
    review_order)
from src.storage.thesis_store import latest_by_ticker

TODAY = date(2026, 12, 10)


def actions(day, confirmed=None):
    return {"earnings": {"upcoming": {"date": day, "confirmed": confirmed}, "history": []}}


@pytest.mark.parametrize("day, expected", [("2026-12-10", 0), ("2027-01-09", 30),
                                           ("2027-01-10", None), ("2026-12-09", None)])
def test_earnings_window_is_0_to_30_days(day, expected):
    soon = earnings_soon(actions(day), TODAY)
    assert (soon["days"] if soon else None) == expected


def test_no_earnings_date():
    assert earnings_soon(None, TODAY) is None
    assert earnings_soon({"earnings": None}, TODAY) is None


@pytest.mark.parametrize("confirmed, text", [
    (True, "Earnings in 26 days (5 Jan 2027, confirmed)"),
    (False, "Earnings in 26 days (5 Jan 2027, expected)"),
    (None, "Earnings in 26 days (5 Jan 2027)")])
def test_earnings_text(confirmed, text):
    assert earnings_text(earnings_soon(actions("2027-01-05", confirmed), TODAY), TODAY) == text


def row(day, form="8-K", items=()):
    return {"date": day, "form": form, "items": list(items), "labels": ["x"],
            "url": f"https://sec.gov/{day}"}


# From the 10 Dec live smoke test
FILINGS = {"filings": [
    row("2026-12-09", items=["3.02", "9.01"]),                       # RIVN private share sale
    row("2026-12-07", items=["5.02"]),                               # leadership: not an alert
    row("2026-12-04", form="NT 10-Q"),                               # NVDA late 10-Q
    row("2026-11-17", items=["3.03", "5.03", "8.01"]),               # RIVN shareholder rights
    row("2026-10-07", items=["2.03"]),                               # over 30 days old
    row("2026-11-20", form="DEF 14A"),                               # proxy: not an alert
]}


def test_important_filings():
    found = important_filings(FILINGS, TODAY)
    assert [(f["date"], f["labels"]) for f in found] == [
        ("2026-12-09", ["Private share sale"]),
        ("2026-12-04", ["Late quarterly report notice"]),
        ("2026-11-17", ["Change to shareholder rights"])]


def test_no_filings():
    assert important_filings(None, TODAY) == [] and important_filings({"filings": []}, TODAY) == []


def test_alert_text():
    assert filing_text(important_filings(FILINGS, TODAY)[0], TODAY) == "Private share sale (9 Dec)"
    assert alert_text(actions("2027-01-05", True), FILINGS, TODAY) == (
        "Earnings soon · Private share sale (9 Dec) +2 more")
    assert alert_text(actions("2027-02-11"), {"filings": []}, TODAY) == ""
    assert alert_text(None, None, TODAY) == ""


def test_latest_by_ticker():
    records = [{"ticker": "MSFT", "version": 1}, {"ticker": "AAPL", "version": 1},
               {"ticker": "AAPL", "version": 3}, {"ticker": "AAPL", "version": 2}]
    latest = latest_by_ticker(records)
    assert list(latest) == ["AAPL", "MSFT"] and latest["AAPL"]["version"] == 3
    assert latest_by_ticker(None) == {} and latest_by_ticker([]) == {}


# --- most urgent thesis ------------------------------------------------------------

def alerts(review=False, soon_days=None, filing=None, purchased=True):
    return {"review": review, "purchased": purchased,
            "soon": {"days": soon_days} if soon_days is not None else None,
            "filings": [{"date": filing}] if filing else []}


def test_review_comes_first_even_with_fewer_alerts():
    items = {"JPM": alerts(soon_days=3, filing="2026-12-09"), "BRK-B": alerts(review=True)}
    assert review_order(items) == ["BRK-B", "JPM"]


def test_more_alerts_first_then_purchased():
    items = {"ANT": alerts(review=True, filing="2026-11-25", purchased=False),
             "RIVN": alerts(review=True, filing="2026-12-09"),
             "BRK-B": alerts(review=True)}
    assert review_order(items) == ["RIVN", "ANT", "BRK-B"]


def test_nearest_earnings_then_newest_filing_then_name():
    items = {"KO": alerts(soon_days=20), "JPM": alerts(soon_days=5),
             "NVDA": alerts(filing="2026-12-04"), "RIVN": alerts(filing="2026-12-09"),
             "AAPL": alerts(filing="2026-12-09"), "MSFT": alerts()}
    assert review_order(items) == ["JPM", "KO", "AAPL", "RIVN", "NVDA"]   # MSFT: no alert


def test_breached_rules_wording():
    table = [{"metric": "revenue_growth", "operator": ">", "target": 0.2, "status": "breach"},
             {"metric": "trailing_pe", "operator": "<", "target": 40, "status": "pass"},
             {"metric": "net_margin", "operator": ">", "target": -0.5, "status": "breach"}]
    assert breached_rules(table) == ["Revenue growth > 20%", "Net margin > -50%"]
    assert breached_rules(None) == []
