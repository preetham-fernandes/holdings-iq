"""Pure calculations for the six fundamentals metrics. No network, no files.

CONTRACT section 4: values are decimals or ratios, returned as computed. None means the
inputs were unavailable (missing, not a finite number) or a division by zero.
Negative bases are not filtered out: growth from a loss year or a negative P/E is
returned as it is.
"""
import math
from datetime import date

ANNUAL_DAYS = (350, 380)    # one fiscal year apart: allows 52/53-week years
SAME_PERIOD_MAX_DAYS = 7    # EDGAR and yfinance date the same year end differently


def number(value):
    """float(value) if it is a real, finite number (numpy and pandas included), else None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def ratio(numerator, denominator):
    """numerator / denominator, or None if either is unavailable or the denominator is 0."""
    top, bottom = number(numerator), number(denominator)
    if top is None or bottom is None or bottom == 0:
        return None
    return top / bottom


def growth(current, previous):
    """current / previous - 1. A negative previous value is not filtered (CONTRACT)."""
    change = ratio(current, previous)
    return None if change is None else change - 1


def ttm_sum(quarters):
    """Sum of exactly the last 4 quarters, or None if any of them is unavailable."""
    values = [number(q) for q in quarters]
    if len(values) != 4 or any(v is None for v in values):
        return None
    return sum(values)


def total_debt(current_debt, long_term_debt, reported_total):
    """(debt, used_fallback). Current + long-term debt when both exist, else the provider's
    Total Debt (which can include leases), else (None, False)."""
    current, long_term = number(current_debt), number(long_term_debt)
    if current is not None and long_term is not None:
        return current + long_term, False
    fallback = number(reported_total)
    return (fallback, True) if fallback is not None else (None, False)


def days_apart(first, second):
    return abs((first - second).days)


def is_one_year_apart(later, earlier):
    return ANNUAL_DAYS[0] <= (later - earlier).days <= ANNUAL_DAYS[1]


def is_same_period(first, second):
    """True if two year-end dates describe the same fiscal year (e.g. 26 Sep vs 30 Sep)."""
    return days_apart(first, second) <= SAME_PERIOD_MAX_DAYS


def pick_eps_pair(facts):
    """Latest annual EPS and the year before, of the same kind.

    facts: list of {"kind": "diluted" | "basic", "end": date, "value": float}.
    Diluted is used when it exists for both years, else basic for both years.
    Returns {"kind", "eps", "eps_previous", "fiscal_year_end": date} or None.
    """
    for kind in ("diluted", "basic"):
        by_end = {}
        for fact in facts:
            if fact["kind"] == kind and number(fact["value"]) is not None:
                by_end[fact["end"]] = number(fact["value"])
        ends = sorted(by_end, reverse=True)
        if len(ends) >= 2 and is_one_year_apart(ends[0], ends[1]):
            return {"kind": kind, "eps": by_end[ends[0]], "eps_previous": by_end[ends[1]],
                    "fiscal_year_end": ends[0]}
    return None


def iso_date(value):
    """'YYYY-MM-DD' for a date or datetime (pandas Timestamp included)."""
    return date(value.year, value.month, value.day).isoformat()


# Shareholders' equity below zero (e.g. years of buybacks, or preferred stock kept outside
# equity before an IPO) flips the sign of ROE and debt to equity. The figures are kept as
# computed (CONTRACT section 4) and get one of these notes.
NEGATIVE_EQUITY = "Shareholders' equity is negative"
NEGATIVE_EQUITY_NOTES = {
    "roe_loss": f"{NEGATIVE_EQUITY}, so a loss shows as a positive ROE. Read this figure "
                "with care.",
    "roe_profit": f"{NEGATIVE_EQUITY}, so a profit shows as a negative ROE. Read this "
                  "figure with care.",
    "debt_to_equity": f"{NEGATIVE_EQUITY}, so debt to equity is negative and can't be "
                      "compared.",
}


def negative_equity_notes(net_income, equity):
    """{"roe": note, "debt_to_equity": note} when equity is below zero, else {}."""
    equity, net_income = number(equity), number(net_income)
    if equity is None or equity >= 0:
        return {}
    notes = {"debt_to_equity": NEGATIVE_EQUITY_NOTES["debt_to_equity"]}
    if net_income is not None:
        notes["roe"] = NEGATIVE_EQUITY_NOTES["roe_loss" if net_income < 0 else "roe_profit"]
    return notes
