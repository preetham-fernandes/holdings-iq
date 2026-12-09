"""Single source of truth for metric names, units and rule operators.

No other file should hard-code metric names. Import from here instead.
All metrics use the latest annual figures. An unavailable value is None.
"""

# "label" and "description" are shown to users. Stored values keep the unit: decimals (0.15 = 15%)
# are shown as percentages, ratios as multiples (1.5x).
METRICS = {
    "revenue_growth": {"unit": "decimal", "label": "Revenue growth",
                       "description": "change in revenue versus the previous fiscal year"},
    "eps_growth": {"unit": "decimal", "label": "EPS growth",
                   "description": "change in diluted earnings per share versus the previous fiscal year"},
    "net_margin": {"unit": "decimal", "label": "Net margin",
                   "description": "net income as a share of revenue in the latest fiscal year"},
    "roe": {"unit": "decimal", "label": "ROE",
            "description": "net income divided by shareholders' equity in the latest fiscal year"},
    "debt_to_equity": {"unit": "ratio", "label": "Debt to equity",
                       "description": "short- plus long-term debt divided by shareholders' equity"},
    "trailing_pe": {"unit": "ratio", "label": "Trailing P/E",
                    "description": "market value divided by net income of the last four quarters"},
}

METRIC_NAMES = list(METRICS.keys())

ALLOWED_OPERATORS = [">", "<", ">=", "<="]


def is_valid_metric(name):
    return name in METRICS


def is_valid_operator(operator):
    return operator in ALLOWED_OPERATORS
