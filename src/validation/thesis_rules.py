"""Thesis validity rules (CONTRACT section 6a). Offline checks only: no files, no network.

A rule states a condition that must stay true, e.g. {"metric": "roe", "operator": ">", "value": 0.15}.
Blocking problems return an error message. Warnings are returned as a list and allow saving.
Rules are stored in CONTRACT units (decimals, ratios) and shown to users as % or x.
"""
import math

from config.metrics import METRICS, is_valid_metric, is_valid_operator

STATUSES = ("purchased", "considering")
LOWER_BOUND = (">", ">=")  # the rule sets a minimum; "<" and "<=" set a maximum
STRICT = (">", "<")


def is_percent(metric):
    """True if the metric is stored as a decimal and shown to users as a percentage."""
    return METRICS[metric]["unit"] == "decimal"


def to_display(metric, value):
    """Stored value -> value shown to users (0.15 -> 15 for percentages).
    Rounded so that 0.07 shows as 7, not 7.000000000000001."""
    return round(value * 100, 10) if is_percent(metric) else value


def from_display(metric, value):
    """Value typed by users -> stored value (15 -> 0.15 for percentages)."""
    return round(value / 100, 12) if is_percent(metric) else value


def format_value(metric, value):
    shown = to_display(metric, value)
    return f"{shown:g}%" if is_percent(metric) else f"{shown:g}x"


def format_actual(metric, value):
    """A measured value, always with 2 decimals, e.g. '8.39%' or '38.42x'.
    Display only: comparisons use the full value."""
    shown = to_display(metric, value)
    return f"{shown:.2f}%" if is_percent(metric) else f"{shown:.2f}x"


def format_rule(rule):
    """Investor wording, e.g. 'Revenue growth > 5%' or 'Trailing P/E < 40x'."""
    metric = rule["metric"]
    return f"{METRICS[metric]['label']} {rule['operator']} {format_value(metric, rule['value'])}"


def clean_status(status):
    """The status if it is "purchased" or "considering", else None."""
    return status if status in STATUSES else None


def clean_text(text):
    """Text with leading and trailing spaces removed, or None if empty or not a string."""
    if not isinstance(text, str) or not text.strip():
        return None
    return text.strip()


def _finite_number(value):
    """float(value) if it is a real, finite number (not a bool or a string), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def clean_rule(rule):
    """(clean Rule, None) if the rule is well formed, else (None, error message)."""
    if not isinstance(rule, dict):
        return None, "A rule needs a metric, an operator and a value."
    missing = [field for field in ("metric", "operator", "value") if field not in rule]
    if missing:
        return None, "Fill in the " + " and the ".join(missing) + "."
    metric, operator = rule["metric"], rule["operator"]
    if not is_valid_metric(metric):
        return None, f"'{metric}' is not one of the supported metrics."
    if not is_valid_operator(operator):
        return None, f"'{operator}' is not a supported operator."
    value = _finite_number(rule["value"])
    if value is None:
        return None, f"The value for {metric} must be a number."
    return {"metric": metric, "operator": operator, "value": value}, None


def _strictest(rules, lower):
    """(value, is_strict) of the tightest minimum (lower=True) or maximum, or None if none."""
    bounds = [r for r in rules if (r["operator"] in LOWER_BOUND) == lower]
    if not bounds:
        return None
    value = max(r["value"] for r in bounds) if lower else min(r["value"] for r in bounds)
    strict = any(r["operator"] in STRICT for r in bounds if r["value"] == value)
    return value, strict


def find_contradiction(rules):
    """Name of the first metric whose rules no value can satisfy together, else None."""
    for metric in dict.fromkeys(r["metric"] for r in rules):
        on_metric = [r for r in rules if r["metric"] == metric]
        low, high = _strictest(on_metric, True), _strictest(on_metric, False)
        if low is None or high is None:
            continue
        if low[0] > high[0] or (low[0] == high[0] and (low[1] or high[1])):
            return metric
    return None


def rule_warnings(rules):
    """Warnings for clean rules: likely unit mistakes and redundant rules."""
    warnings = []
    for rule in rules:
        if is_percent(rule["metric"]) and abs(rule["value"]) > 1:
            warnings.append(f"{format_rule(rule)}: this is outside -100% to 100%. "
                            "Check the value is correct.")
        elif not is_percent(rule["metric"]) and rule["value"] < 0:
            warnings.append(f"{format_rule(rule)}: a negative threshold is unusual. "
                            "Check the sign.")
    for metric in dict.fromkeys(r["metric"] for r in rules):
        on_metric = [r for r in rules if r["metric"] == metric]
        for lower, kind in ((True, "minimum"), (False, "maximum")):
            count = sum((r["operator"] in LOWER_BOUND) == lower for r in on_metric)
            if count > 1:
                warnings.append(f"{count} {kind} rules on {METRICS[metric]['label']}: only "
                                "the strictest one matters, the others are redundant.")
    return warnings
