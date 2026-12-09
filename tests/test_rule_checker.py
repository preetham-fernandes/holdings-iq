"""Rule checking. Pure functions, no network."""
import pytest

from config.metrics import ALLOWED_OPERATORS, METRIC_NAMES
from src.analysis.rule_checker import (
    COMPARE, RESULT_NOT_MONITORED, RESULT_PARTIAL, RESULT_PASS, RESULT_REVIEW,
    RESULT_UNAVAILABLE, check_rules, describe_row, has_breach, overall_result)


def rule(metric, operator, value):
    return {"metric": metric, "operator": operator, "value": value}


def fundamentals(notes=None, **metrics):
    values = {name: None for name in METRIC_NAMES}
    values.update(metrics)
    return {"ticker": "AAPL", "metrics": values, "notes": notes or {}, "fiscal_year_end": None,
            "source": "yfinance", "data_mode": "live", "as_of": "2026-12-09T12:00:00+00:00"}


def test_every_contract_operator_is_supported():
    assert set(COMPARE) == set(ALLOWED_OPERATORS)


def test_row_shape():
    table = check_rules([rule("roe", ">", 0.15)], fundamentals(roe=0.2))
    assert table == [{"metric": "roe", "operator": ">", "target": 0.15, "actual": 0.2,
                      "status": "pass", "note": None}]


@pytest.mark.parametrize("operator, actual, expected", [
    (">", 0.20, "pass"), (">", 0.10, "breach"),
    (">", 0.15, "breach"),     # exactly at the limit: no tolerance
    (">=", 0.15, "pass"),
    ("<", 0.10, "pass"), ("<", 0.15, "breach"),
    ("<=", 0.15, "pass"), ("<=", 0.16, "breach"),
])
def test_comparisons(operator, actual, expected):
    table = check_rules([rule("roe", operator, 0.15)], fundamentals(roe=actual))
    assert table[0]["status"] == expected


def test_negative_values_compared_as_they_are():
    # RIVN: a loss-making company passes "P/E < 60"; adding "P/E > 0" catches it
    table = check_rules([rule("trailing_pe", "<", 60), rule("trailing_pe", ">", 0)],
                        fundamentals(trailing_pe=-5.81))
    assert [row["status"] for row in table] == ["pass", "breach"]


def test_missing_metric_is_na_with_its_note():
    note = "Missing data: net income for 4 complete quarters."
    table = check_rules([rule("trailing_pe", "<", 40)],
                        fundamentals(notes={"trailing_pe": note}))
    assert table[0]["status"] == "n/a" and table[0]["actual"] is None
    assert table[0]["note"] == note


def test_rules_read_as_stored_not_mutated():
    rules = [rule("roe", ">", 1)]
    check_rules(rules, fundamentals(roe=2))
    assert rules == [rule("roe", ">", 1)]


@pytest.mark.parametrize("rules, data", [
    ([rule("roe", ">", 0.1)], None),                          # fetch failed
    ([rule("roe", ">", 0.1)], {"ticker": "AAPL"}),            # no metrics
    ("roe > 0.1", fundamentals(roe=0.2)),                     # rules not a list
    ([rule("price", ">", 1)], fundamentals(roe=0.2)),         # malformed rule
    ([{"metric": "roe"}], fundamentals(roe=0.2)),
])
def test_unusable_input_returns_none(rules, data):
    assert check_rules(rules, data) is None


def test_no_rules_gives_empty_table():
    assert check_rules([], fundamentals(roe=0.2)) == []


@pytest.mark.parametrize("statuses, expected", [
    (None, RESULT_UNAVAILABLE),
    ([], RESULT_NOT_MONITORED),
    (["pass", "pass"], RESULT_PASS),
    (["pass", "n/a"], RESULT_PARTIAL),
    (["pass", "breach", "n/a"], RESULT_REVIEW),    # any breach wins (OR logic)
])
def test_overall_result(statuses, expected):
    table = None if statuses is None else [{"status": s} for s in statuses]
    assert overall_result(table) == expected
    assert has_breach(table) == (expected == RESULT_REVIEW)


def test_describe_rows():
    breach, missing, with_fallback = check_rules(
        [rule("roe", ">", 0.15), rule("trailing_pe", "<", 40), rule("debt_to_equity", "<", 1)],
        fundamentals(roe=0.123,
                     debt_to_equity=0.5,
                     notes={"trailing_pe": "Missing data: market cap.",
                            "debt_to_equity": "Debt from Total Debt, which can include leases."}))
    assert describe_row(breach) == "ROE > 15%: now 12.30% (breach)"
    assert describe_row(missing) == "Trailing P/E < 40x: not checked. Missing data: market cap."
    assert describe_row(with_fallback) == ("Debt to equity < 1x: now 0.50x (pass). "
                                           "Debt from Total Debt, which can include leases.")
