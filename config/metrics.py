"""Single source of truth for metric names, units and rule operators.

No other file should hard-code metric names. Import from here instead.
All metrics use the latest annual figures. An unavailable value is None.
"""

METRICS = {
    "revenue_growth": {"unit": "decimal"},
    "eps_growth": {"unit": "decimal"},
    "net_margin": {"unit": "decimal"},
    "roe": {"unit": "decimal"},
    "debt_to_equity": {"unit": "ratio"},
    "trailing_pe": {"unit": "ratio"},
}

METRIC_NAMES = list(METRICS.keys())

ALLOWED_OPERATORS = [">", "<", ">=", "<="]


def is_valid_metric(name):
    return name in METRICS


def is_valid_operator(operator):
    return operator in ALLOWED_OPERATORS
