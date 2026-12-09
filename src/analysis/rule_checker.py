"""Rule checking (CONTRACT section 8): compare a thesis's rules with the latest fundamentals.

Pure Python, no network. Python decides pass / breach; the LLM only explains (spec).
Values are compared exactly as computed, negative ones included, with no tolerance.
"""
import logging
import operator

from src.analysis.metric_calcs import number
from src.validation.thesis_rules import clean_rule, format_actual, format_rule

logger = logging.getLogger(__name__)

COMPARE = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}
# tests check that COMPARE covers every operator in ALLOWED_OPERATORS

PASS, BREACH, NOT_AVAILABLE = "pass", "breach", "n/a"

# Overall result of one thesis, shown in the Result column
RESULT_PASS = "Pass"
RESULT_REVIEW = "Needs review"
RESULT_PARTIAL = "Pass with missing data"
RESULT_UNAVAILABLE = "Data unavailable"
RESULT_NOT_MONITORED = "Not monitored"


def check_rules(rules, fundamentals):
    """One row per rule: {metric, operator, target, actual, status, note}.

    status is "pass" if the condition holds, "breach" if it does not, "n/a" if actual is None.
    note says why actual is missing, or which fallback source it came from (else None).
    Returns [] for no rules, and None if fundamentals are unavailable or a rule is malformed.
    """
    if not isinstance(rules, list):
        logger.error("check_rules: rules must be a list.")
        return None
    if not isinstance(fundamentals, dict) or not isinstance(fundamentals.get("metrics"), dict):
        return None
    notes = fundamentals.get("notes") or {}
    table = []
    for rule in rules:
        clean, error = clean_rule(rule)
        if error:
            logger.error("check_rules: invalid rule %r: %s", rule, error)
            return None
        metric, target = clean["metric"], clean["value"]
        actual = number(fundamentals["metrics"].get(metric))
        if actual is None:
            status = NOT_AVAILABLE
        else:
            status = PASS if COMPARE[clean["operator"]](actual, target) else BREACH
        table.append({"metric": metric, "operator": clean["operator"], "target": target,
                      "actual": actual, "status": status, "note": notes.get(metric)})
    return table


def has_breach(table):
    """Thesis alert: True if any row is a breach (OR logic)."""
    return bool(table) and any(row["status"] == BREACH for row in table)


def overall_result(table):
    """One label for the Result column."""
    if table is None:
        return RESULT_UNAVAILABLE
    if not table:
        return RESULT_NOT_MONITORED
    if has_breach(table):
        return RESULT_REVIEW
    if any(row["status"] == NOT_AVAILABLE for row in table):
        return RESULT_PARTIAL
    return RESULT_PASS


def describe_row(row):
    """Plain-language line for one row, e.g. 'ROE > 15%: now 12.30% (breach)'."""
    rule = format_rule({"metric": row["metric"], "operator": row["operator"],
                        "value": row["target"]})
    if row["status"] == NOT_AVAILABLE:
        return f"{rule}: not checked. {row['note'] or 'No figure available.'}"
    text = f"{rule}: now {format_actual(row['metric'], row['actual'])} ({row['status']})"
    return f"{text}. {row['note']}" if row["note"] else text
