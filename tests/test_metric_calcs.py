"""Pure metric calculations. No network."""
import math
from datetime import date

import numpy as np
import pytest

from src.analysis.metric_calcs import (
    NEGATIVE_EQUITY_NOTES, growth, is_one_year_apart, is_same_period, iso_date,
    negative_equity_notes, number, pick_eps_pair, ratio, total_debt, ttm_sum)


@pytest.mark.parametrize("value, expected", [
    (1, 1.0), (2.5, 2.5), (np.float64(3.0), 3.0), (np.int64(4), 4.0),
    (None, None), (True, None), ("1.5", 1.5), ("abc", None),
    (math.nan, None), (math.inf, None), (np.nan, None),
])
def test_number(value, expected):
    assert number(value) == expected


def test_ratio():
    assert ratio(30, 120) == 0.25
    assert ratio(30, 0) is None
    assert ratio(None, 5) is None
    assert ratio(5, math.nan) is None


# Values from the 4 Dec probe (probe_output_3)
@pytest.mark.parametrize("current, previous, expected", [
    (8.98, 7.46, 0.2038),      # AAPL
    (6.70, 7.84, -0.1454),     # XOM
    (-3.07, -4.69, -0.3454),   # RIVN: returned as computed, not filtered
    (2.62, -3.33, -1.7868),    # RDDT: loss to profit, returned as computed
])
def test_growth_returned_as_computed(current, previous, expected):
    assert round(growth(current, previous), 4) == expected


def test_growth_unavailable():
    assert growth(5, 0) is None
    assert growth(None, 5) is None
    assert growth(5, None) is None


def test_ttm_needs_exactly_four_quarters():
    assert ttm_sum([1, 2, 3, 4]) == 10
    assert ttm_sum([-1, -2, 1, 0.5]) == -1.5
    assert ttm_sum([1, 2, 3]) is None
    assert ttm_sum([1, 2, math.nan, 4]) is None


def test_total_debt():
    assert total_debt(11.9, 68.2, 80.1) == (pytest.approx(80.1), False)   # AAPL: both parts
    assert total_debt(None, 4440, 5192) == (5192.0, True)                 # RIVN: no current debt
    assert total_debt(None, None, 23.2) == (23.2, True)                   # RDDT
    assert total_debt(None, None, None) == (None, False)


def test_period_dates():
    assert is_same_period(date(2026, 9, 26), date(2026, 9, 30))           # AAPL EDGAR vs yfinance
    assert not is_same_period(date(2026, 9, 26), date(2025, 9, 27))
    assert is_one_year_apart(date(2026, 9, 26), date(2025, 9, 27))        # 52/53-week year
    assert not is_one_year_apart(date(2026, 12, 31), date(2024, 12, 31))


def facts(*rows):
    return [{"kind": k, "end": e, "value": v} for k, e, v in rows]


Y25, Y24, Y23 = date(2025, 12, 31), date(2024, 12, 31), date(2023, 12, 31)


def test_pick_diluted_when_both_years_present():
    pair = pick_eps_pair(facts(("basic", Y25, 2.84), ("basic", Y24, -3.33),
                               ("diluted", Y25, 2.62), ("diluted", Y24, -3.33)))
    assert pair == {"kind": "diluted", "eps": 2.62, "eps_previous": -3.33, "fiscal_year_end": Y25}


def test_basic_for_both_years_if_diluted_missing_one_year():
    pair = pick_eps_pair(facts(("diluted", Y25, 2.62), ("basic", Y25, 2.84), ("basic", Y24, 2.0)))
    assert pair["kind"] == "basic" and pair["eps"] == 2.84 and pair["eps_previous"] == 2.0


def test_years_must_be_consecutive():
    assert pick_eps_pair(facts(("diluted", Y25, 3.0), ("diluted", Y23, 2.0))) is None


def test_latest_two_years_used():
    pair = pick_eps_pair(facts(("diluted", Y23, 1.0), ("diluted", Y25, 3.0), ("diluted", Y24, 2.0)))
    assert (pair["eps"], pair["eps_previous"]) == (3.0, 2.0)


def test_no_eps_facts():
    assert pick_eps_pair([]) is None


def test_iso_date():
    import pandas as pd
    assert iso_date(pd.Timestamp("2026-09-26")) == "2026-09-26"
    assert iso_date(date(2025, 12, 31)) == "2025-12-31"


@pytest.mark.parametrize("net_income, equity, notes", [
    (-300.0, -50.0, {"roe": NEGATIVE_EQUITY_NOTES["roe_loss"],
                     "debt_to_equity": NEGATIVE_EQUITY_NOTES["debt_to_equity"]}),
    (300.0, -50.0, {"roe": NEGATIVE_EQUITY_NOTES["roe_profit"],
                    "debt_to_equity": NEGATIVE_EQUITY_NOTES["debt_to_equity"]}),
    (None, -50.0, {"debt_to_equity": NEGATIVE_EQUITY_NOTES["debt_to_equity"]}),
    (-300.0, 0.0, {}), (-300.0, 50.0, {}), (-300.0, None, {}),
])
def test_negative_equity_notes(net_income, equity, notes):
    assert negative_equity_notes(net_income, equity) == notes


def test_negative_equity_note_wording():
    assert NEGATIVE_EQUITY_NOTES["roe_loss"] == ("Shareholders' equity is negative, so a loss "
                                                 "shows as a positive ROE. Read this figure "
                                                 "with care.")
    assert NEGATIVE_EQUITY_NOTES["debt_to_equity"] == ("Shareholders' equity is negative, so "
                                                       "debt to equity is negative and can't "
                                                       "be compared.")
