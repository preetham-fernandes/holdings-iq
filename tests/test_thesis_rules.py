"""Thesis validity rules (CONTRACT 6a). Pure functions: no files, no internet."""
import math

import pytest

from src.validation.thesis_rules import (
    clean_rule, clean_status, clean_text, find_contradiction, format_actual, format_rule,
    from_display,
    rule_warnings, to_display)


def rule(metric, operator, value):
    return {"metric": metric, "operator": operator, "value": value}


# --- status and text --------------------------------------------------------

@pytest.mark.parametrize("status", ["purchased", "considering"])
def test_status_accepted(status):
    assert clean_status(status) == status


@pytest.mark.parametrize("status", ["Purchased", "bought", "", None, 1])
def test_status_rejected(status):
    assert clean_status(status) is None


def test_text_trimmed():
    assert clean_text("  Strong moat.  ") == "Strong moat."


@pytest.mark.parametrize("text", ["", "   \n\t", None, 42])
def test_text_empty_or_not_string_rejected(text):
    assert clean_text(text) is None


# --- single rule structure --------------------------------------------------

def test_rule_cleaned_to_float():
    clean, error = clean_rule(rule("roe", ">", 1))
    assert error is None
    assert clean == {"metric": "roe", "operator": ">", "value": 1.0}
    assert isinstance(clean["value"], float)


@pytest.mark.parametrize("rule_, expected", [
    ({"metric": "roe"}, "Fill in the operator and the value."),
    ({"metric": "roe", "operator": ">"}, "Fill in the value."),
    ({"value": 0.1}, "Fill in the metric and the operator."),
])
def test_missing_fields_named(rule_, expected):
    assert clean_rule(rule_) == (None, expected)


def test_rule_extra_keys_dropped():
    clean, _ = clean_rule({**rule("roe", ">", 0.1), "note": "x"})
    assert set(clean) == {"metric", "operator", "value"}


@pytest.mark.parametrize("bad", [
    {"metric": "roe", "operator": ">"},             # missing value
    "roe > 0.1",                                   # not a dict
    rule("price", ">", 1),                         # metric not in metrics.py
    rule("ROE", ">", 0.1),                         # metric names are exact
    rule("roe", "==", 0.1),                        # operator not allowed
    rule("roe", ">", "0.15"),                      # string value
    rule("roe", ">", True),                        # bool is an int in Python
    rule("roe", ">", None),
    rule("roe", ">", math.nan),
    rule("roe", ">", math.inf),
])
def test_rule_rejected(bad):
    clean, error = clean_rule(bad)
    assert clean is None and error


# --- contradictions (blocking) ----------------------------------------------

@pytest.mark.parametrize("rules", [
    [rule("roe", ">", 0.2), rule("roe", "<", 0.1)],
    [rule("roe", ">", 0.1), rule("roe", "<", 0.1)],
    [rule("roe", ">=", 0.1), rule("roe", "<", 0.1)],
    [rule("roe", ">", 0.1), rule("roe", "<=", 0.1)],
])
def test_contradiction_found(rules):
    assert find_contradiction(rules) == "roe"


@pytest.mark.parametrize("rules", [
    [],
    [rule("roe", ">", 0.1), rule("roe", "<", 0.3)],           # a band is fine
    [rule("roe", ">=", 0.1), rule("roe", "<=", 0.1)],         # exactly 0.1 is possible
    [rule("roe", ">", 0.2), rule("net_margin", "<", 0.1)],    # different metrics
    [rule("roe", ">", 0.1), rule("roe", ">", 0.3), rule("roe", "<", 0.5)],
])
def test_no_contradiction(rules):
    assert find_contradiction(rules) is None


def test_strictest_bound_decides():
    # minimums 0.1 and 0.3 -> 0.3 is the real floor, so a maximum of 0.2 contradicts
    rules = [rule("roe", ">", 0.1), rule("roe", ">", 0.3), rule("roe", "<", 0.2)]
    assert find_contradiction(rules) == "roe"


# --- warnings (saving allowed) ----------------------------------------------

def test_no_warnings_for_normal_rules():
    rules = [rule("roe", ">", 0.15), rule("net_margin", ">", -0.5),
             rule("trailing_pe", "<", 40), rule("debt_to_equity", "<", 1.5)]
    assert rule_warnings(rules) == []


@pytest.mark.parametrize("value", [15, -2])
def test_decimal_metric_outside_minus_one_to_one_warns(value):
    warnings = rule_warnings([rule("revenue_growth", ">", value)])
    assert len(warnings) == 1 and "outside -100% to 100%" in warnings[0]


def test_negative_ratio_warns():
    warnings = rule_warnings([rule("debt_to_equity", "<", -1)])
    assert len(warnings) == 1 and "negative" in warnings[0]


def test_redundant_minimums_warn():
    warnings = rule_warnings([rule("roe", ">", 0.15), rule("roe", ">", 0.1)])
    assert len(warnings) == 1 and "redundant" in warnings[0]


def test_exact_duplicate_warns():
    assert len(rule_warnings([rule("roe", ">", 0.1), rule("roe", ">", 0.1)])) == 1


def test_band_is_not_redundant():
    assert rule_warnings([rule("roe", ">", 0.1), rule("roe", "<", 0.3)]) == []


# --- display units (stored as decimals, shown as % or x) --------------------

@pytest.mark.parametrize("metric, value, expected", [
    ("revenue_growth", 0.05, "Revenue growth > 5%"),
    ("net_margin", -0.5, "Net margin > -50%"),
    ("roe", 0.125, "ROE > 12.5%"),
    ("trailing_pe", 40.0, "Trailing P/E > 40x"),
    ("debt_to_equity", 1.5, "Debt to equity > 1.5x"),
])
def test_format_rule(metric, value, expected):
    assert format_rule(rule(metric, ">", value)) == expected


@pytest.mark.parametrize("value", [0.07, 0.1, 0.15, 0.3, -0.5, 0.0525, 1.234567, 0.333333])
def test_percent_round_trip_is_exact(value):
    # needed so that saving without edits never creates a new version
    shown = to_display("roe", value)
    assert from_display("roe", shown) == value


def test_percent_shown_without_float_noise():
    assert to_display("revenue_growth", 0.07) == 7


def test_ratio_not_converted():
    assert to_display("trailing_pe", 40.0) == 40.0
    assert from_display("trailing_pe", 40.0) == 40.0


@pytest.mark.parametrize("metric, value, expected", [
    ("revenue_growth", 0.0839034, "8.39%"), ("net_margin", -0.676815, "-67.68%"),
    ("roe", 0.15, "15.00%"), ("trailing_pe", 38.4219, "38.42x"), ("debt_to_equity", 0.5, "0.50x"),
])
def test_actual_values_always_two_decimals(metric, value, expected):
    assert format_actual(metric, value) == expected
