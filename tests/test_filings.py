"""EDGAR EPS extraction. The 10-K download is replaced with a small facts table."""
from datetime import date

import pandas as pd
import pytest

import src.data_sources.filings as filings


@pytest.fixture(autouse=True)
def empty_cache():
    filings._clear_eps_cache()
    yield
    filings._clear_eps_cache()


def fact(concept, start, end, value, dimensioned=False):
    return {"concept": concept, "period_start": start, "period_end": end,
            "numeric_value": value, "is_dimensioned": dimensioned}


FACTS = pd.DataFrame([
    fact("us-gaap:EarningsPerShareDiluted", "2025-01-01", "2025-12-31", 2.62),
    fact("us-gaap:EarningsPerShareDiluted", "2024-01-01", "2024-12-31", -3.33),
    fact("us-gaap:EarningsPerShareBasic", "2025-01-01", "2025-12-31", 2.84),
    fact("us-gaap:EarningsPerShareBasic", "2024-01-01", "2024-12-31", -3.33),
    fact("us-gaap:EarningsPerShareDiluted", "2025-10-01", "2025-12-31", 0.9),   # one quarter
    fact("us-gaap:EarningsPerShareDiluted", "2025-01-01", "2025-12-31", 99.0, True),  # per class
    fact("us-gaap:NetIncomeLoss", "2025-01-01", "2025-12-31", 500.0),
    fact("us-gaap:EarningsPerShareDiluted", "2023-01-01", "2023-12-31", None),
])


def test_only_consolidated_annual_eps_kept():
    kept = filings.annual_eps_facts(FACTS)
    assert sorted((f["kind"], f["end"], f["value"]) for f in kept) == [
        ("basic", date(2024, 12, 31), -3.33), ("basic", date(2025, 12, 31), 2.84),
        ("diluted", date(2024, 12, 31), -3.33), ("diluted", date(2025, 12, 31), 2.62)]


def test_dimension_columns_used_when_flag_missing():
    old_style = FACTS.drop(columns="is_dimensioned").assign(
        **{"dim_us-gaap_StatementClassOfStockAxis": [None] * 5 + ["ClassA"] + [None] * 2})
    assert len(filings.annual_eps_facts(old_style)) == 4


def test_get_annual_eps(monkeypatch):
    monkeypatch.setattr(filings, "_fetch_latest_10k_facts", lambda t: FACTS)
    assert filings.get_annual_eps("RDDT") == {
        "kind": "diluted", "eps": 2.62, "eps_previous": -3.33,
        "fiscal_year_end": date(2025, 12, 31)}


def test_no_eps_in_filing_returns_none(monkeypatch):
    # like BRK-B: EPS only reported per share class
    monkeypatch.setattr(filings, "_fetch_latest_10k_facts",
                        lambda t: FACTS[FACTS["is_dimensioned"]])
    assert filings.get_annual_eps("BRK-B") is None


def test_download_problems_return_none(monkeypatch):
    def broken(ticker):
        raise ConnectionError("SEC down")
    monkeypatch.setattr(filings, "_fetch_latest_10k_facts", broken)
    assert filings.get_annual_eps("AAPL") is None
    monkeypatch.setattr(filings, "_fetch_latest_10k_facts", lambda t: None)
    assert filings.get_annual_eps("AAPL") is None


def test_missing_identity_skips_network(monkeypatch):
    monkeypatch.setattr(filings, "_edgar_identity", lambda: "")
    assert filings._fetch_latest_10k_facts("AAPL") is None


def test_placeholder_identity_skips_network(monkeypatch):
    monkeypatch.setattr(filings, "_edgar_identity",
                        lambda: "Your full name username@email.com")
    assert filings._fetch_latest_10k_facts("AAPL") is None


# --- 24-hour cache --------------------------------------------------------------

def counting_fetch(result):
    calls = []

    def fetch(ticker):
        calls.append(ticker)
        return result
    return fetch, calls


def test_found_eps_is_reused(monkeypatch):
    fetch, calls = counting_fetch(FACTS)
    monkeypatch.setattr(filings, "_fetch_latest_10k_facts", fetch)
    first = filings.get_annual_eps("RDDT")
    second = filings.get_annual_eps("RDDT")
    assert first == second and calls == ["RDDT"]
    second["eps"] = 0                                  # callers get a copy
    assert filings.get_annual_eps("RDDT")["eps"] == 2.62


@pytest.mark.parametrize("result", [None, FACTS[FACTS["is_dimensioned"]]])
def test_nothing_found_is_tried_again(monkeypatch, result):
    fetch, calls = counting_fetch(result)
    monkeypatch.setattr(filings, "_fetch_latest_10k_facts", fetch)
    filings.get_annual_eps("BRK-B")
    filings.get_annual_eps("BRK-B")
    assert calls == ["BRK-B", "BRK-B"]


def test_cache_expires_after_24_hours(monkeypatch):
    fetch, calls = counting_fetch(FACTS)
    monkeypatch.setattr(filings, "_fetch_latest_10k_facts", fetch)
    now = [1000.0]
    monkeypatch.setattr(filings.time, "monotonic", lambda: now[0])
    filings.get_annual_eps("RDDT")
    now[0] += filings.EPS_CACHE_SECONDS - 1
    filings.get_annual_eps("RDDT")
    now[0] += 2
    filings.get_annual_eps("RDDT")
    assert calls == ["RDDT", "RDDT"]
