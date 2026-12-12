"""Past years of a rule check (CONTRACT section 10): "If these rules had been in place".

Pure Python, no network. The thesis's current rules are applied to each past fiscal year in
the Fundamentals result's "history", with the same comparison as check_rules. The latest
year is the rule check itself, so the last column always matches the Rule check tab.
"""
from src.analysis.metric_calcs import NEGATIVE_EQUITY, number
from src.analysis.rule_checker import BREACH, COMPARE, NOT_AVAILABLE, PASS
from src.validation.thesis_rules import format_actual, format_rule

HIGHER_IS_BETTER = {">", ">="}


def year_label(iso_day):
    """"FY2025" for "2025-12-31" (the calendar year in which the fiscal year ends)."""
    return f"FY{str(iso_day)[:4]}"


def _status(operator, target, value):
    if value is None:
        return NOT_AVAILABLE
    return PASS if COMPARE[operator](value, target) else BREACH


def _flagged(notes, metric):
    """True if a note says shareholders' equity was negative for this metric."""
    return NEGATIVE_EQUITY in str((notes or {}).get(metric) or "")


def history_table(check_table, fundamentals):
    """{"years": ["FY2022", ..., "FY2025"], "rows": [{metric, operator, target, values,
    statuses, flags}]} with years oldest first and the latest year last, or None when there
    is no rule check or no past year. values, statuses and flags line up with years; a flag
    marks a year whose shareholders' equity was negative (the figure is kept, see the
    metric notes)."""
    history = (fundamentals or {}).get("history") or []
    if not check_table or not history or not fundamentals.get("fiscal_year_end"):
        return None
    past = list(reversed(history))
    years = [year_label(y["fiscal_year_end"]) for y in past]
    years.append(year_label(fundamentals["fiscal_year_end"]))
    rows = []
    for row in check_table:
        values = [number(y["metrics"].get(row["metric"])) for y in past] + [row["actual"]]
        statuses = [_status(row["operator"], row["target"], v) for v in values[:-1]]
        statuses.append(row["status"])
        flags = [_flagged(y.get("notes"), row["metric"]) for y in past]
        flags.append(_flagged(fundamentals.get("notes"), row["metric"]))
        rows.append({"metric": row["metric"], "operator": row["operator"],
                     "target": row["target"], "values": values, "statuses": statuses,
                     "flags": flags})
    return {"years": years, "rows": rows}


def cell_text(row, index):
    """"12.09% breach", "41.83% pass*" when equity was negative that year, or "n/a" when
    there is no figure for that year."""
    value = row["values"][index]
    if value is None:
        return NOT_AVAILABLE
    star = "*" if row.get("flags", [False] * len(row["values"]))[index] else ""
    return f"{format_actual(row['metric'], value)} {row['statuses'][index]}{star}"


def _join(items):
    """"FY2022", "FY2022 and FY2023", "FY2021, FY2022 and FY2023"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def negative_equity_footnote(history):
    """The line under the table when any shown year had negative equity, else None, e.g.
    "* FY2022 and FY2023: shareholders' equity was negative, so ROE there can mislead (a loss
    shows as a positive ROE)." """
    years, metrics, roe_signs = [], [], set()
    for row in (history or {}).get("rows", []):
        for year, value, flag in zip(history["years"], row["values"], row.get("flags", [])):
            if not flag:
                continue
            years.append(year)
            metrics.append(row["metric"])
            if row["metric"] == "roe" and value is not None:
                roe_signs.add(value > 0)
    if not years:
        return None
    years = sorted(set(years), key=history["years"].index)
    names = [name for metric, name in (("roe", "ROE"), ("debt_to_equity", "debt to equity"))
             if metric in metrics]
    why = ("a loss shows as a positive ROE" if roe_signs == {True}
           else "a profit shows as a negative ROE" if roe_signs == {False}
           else "the sign flips")
    return (f"* {_join(years)}: shareholders' equity was negative, so {' and '.join(names)} "
            f"there can mislead ({why}).")


def _trend(row):
    """"improving every year" / "worsening every year" when the last 3 or more years with a
    figure, up to the latest, all move the same way (improving means moving in the
    direction the rule wants), else None."""
    values = []
    for value in reversed(row["values"]):
        if value is None:
            break
        values.append(value)
    values.reverse()
    if len(values) < 3:
        return None
    steps = [later - earlier for earlier, later in zip(values, values[1:])]
    if row["operator"] not in HIGHER_IS_BETTER:
        steps = [-step for step in steps]
    if all(step > 0 for step in steps):
        return "improving every year"
    if all(step < 0 for step in steps):
        return "worsening every year"
    return None


def history_summary(row, years):
    """One plain sentence about a rule's past years, worked out in Python, e.g.
    "breached for the last 2 years, since FY2024 (passed in FY2023)"."""
    statuses = row["statuses"]
    known = [(year, status) for year, status in zip(years, statuses) if status != NOT_AVAILABLE]
    if statuses[-1] == NOT_AVAILABLE:
        text = f"no figure for {years[-1]}"
    elif statuses[-1] == BREACH:
        streak = 0
        for status in reversed(statuses):
            if status != BREACH:
                break
            streak += 1
        start = years[len(years) - streak]
        if streak == len(known) == len(years) and streak > 1:
            text = f"breached in all {streak} years shown"
        elif streak == 1:
            text = f"breached in {years[-1]} only"
        else:
            text = f"breached for the last {streak} years, since {start}"
        before = len(years) - streak - 1
        if streak != len(years) and before >= 0 and statuses[before] == PASS:
            text += f" (passed in {years[before]})"
    else:
        breached = [year for year, status in known if status == BREACH]
        text = (f"passes now; last breached in {breached[-1]}" if breached
                else "passed in every year shown" if len(known) > 1 else "passes now")
    trend = _trend(row)
    return f"{text}, {trend}" if trend else text


def history_lines(history):
    """One line per rule for Gemini and the page: the rule, its figure each year, and the
    summary. E.g. "Revenue growth > 20%: FY2023 167.43% (pass), FY2024 12.09% (breach),
    FY2025 8.39% (breach). Breached for the last 2 years, since FY2024 (passed in FY2023)."""
    lines = []
    for row in (history or {}).get("rows", []):
        rule = format_rule({"metric": row["metric"], "operator": row["operator"],
                            "value": row["target"]})
        flags = row.get("flags", [False] * len(row["values"]))
        years = ", ".join(
            f"{year} {format_actual(row['metric'], value)} ({status}"
            f"{', equity negative' if flag else ''})"
            for year, value, status, flag in zip(history["years"], row["values"],
                                                 row["statuses"], flags)
            if value is not None)
        summary = history_summary(row, history["years"])
        lines.append(f"{rule}: {years or 'no figures'}. {summary[0].upper()}{summary[1:]}.")
    return lines
