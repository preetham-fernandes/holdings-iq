"""Single source of truth for metric names, units and rule operators.

No other file should hard-code metric names. Import from here instead.
All metrics use the latest annual figures. An unavailable value is None.
"""

# "label" is the name shown to users. Stored values keep the unit: decimals (0.15 = 15%)
# are shown as percentages, ratios as multiples (1.5x).
METRICS = {
    "revenue_growth": {"unit": "decimal", "label": "Revenue growth"},
    "eps_growth": {"unit": "decimal", "label": "EPS growth"},
    "net_margin": {"unit": "decimal", "label": "Net margin"},
    "roe": {"unit": "decimal", "label": "ROE"},
    "debt_to_equity": {"unit": "ratio", "label": "Debt to equity"},
    "trailing_pe": {"unit": "ratio", "label": "Trailing P/E"},
}

METRIC_NAMES = list(METRICS.keys())

ALLOWED_OPERATORS = [">", "<", ">=", "<="]


def is_valid_metric(name):
    return name in METRICS


def is_valid_operator(operator):
    return operator in ALLOWED_OPERATORS
