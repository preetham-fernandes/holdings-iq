"""Past years of a rule check ("If these rules had been in place"). Pure, no network."""
import pytest

from src.analysis import rule_history as rh
from src.analysis.metric_calcs import NEGATIVE_EQUITY_NOTES

RIVN_TABLE = [
    {"metric": "revenue_growth", "operator": ">", "target": 0.2, "actual": 0.0839,
     "status": "breach", "note": None},
    {"metric": "net_margin", "operator": ">", "target": -0.5, "actual": -0.6768,
     "status": "breach", "note": None},
]
RIVN_DATA = {"fiscal_year_end": "2025-12-31", "history": [
    {"fiscal_year_end": "2024-12-31", "metrics": {"revenue_growth": 0.1209, "net_margin": -0.9551}},
    {"fiscal_year_end": "2023-12-31", "metrics": {"revenue_growth": 1.6743, "net_margin": -1.2251}},
    {"fiscal_year_end": "2022-12-31", "metrics": {"revenue_growth": None, "net_margin": -4.0724}},
]}


def row(statuses, values=None, operator=">"):
    values = values or [0.1] * len(statuses)
    return {"metric": "roe", "operator": operator, "target": 0.15, "values": values,
            "statuses": statuses}


YEARS4 = ["FY2022", "FY2023", "FY2024", "FY2025"]


def test_table_puts_years_oldest_first_and_the_latest_check_last():
    table = rh.history_table(RIVN_TABLE, RIVN_DATA)
    assert table["years"] == YEARS4
    growth = table["rows"][0]
    assert growth["values"] == [None, 1.6743, 0.1209, 0.0839]
    assert growth["statuses"] == ["n/a", "pass", "breach", "breach"]
    assert table["rows"][1]["statuses"] == ["breach"] * 4
    assert [rh.cell_text(growth, i) for i in range(4)] == [
        "n/a", "167.43% pass", "12.09% breach", "8.39% breach"]


@pytest.mark.parametrize("table, data", [
    ([], RIVN_DATA), (None, RIVN_DATA), (RIVN_TABLE, None), (RIVN_TABLE, {"history": []}),
    (RIVN_TABLE, {"fiscal_year_end": "2025-12-31"})])
def test_no_table_without_a_check_or_past_years(table, data):
    assert rh.history_table(table, data) is None


def test_latest_column_keeps_the_rule_check_status():
    # a missing latest figure stays n/a, as on the Rule check tab
    table = [dict(RIVN_TABLE[0], actual=None, status="n/a")]
    assert rh.history_table(table, RIVN_DATA)["rows"][0]["statuses"][-1] == "n/a"


def test_year_label():
    assert rh.year_label("2025-09-27") == "FY2025"


@pytest.mark.parametrize("statuses, values, text", [
    (["n/a", "pass", "breach", "breach"], [None, 1.67, 0.12, 0.08],
     "breached for the last 2 years, since FY2024 (passed in FY2023), worsening every year"),
    (["breach"] * 4, [-4.07, -1.23, -0.96, -0.68],
     "breached in all 4 years shown, improving every year"),
    (["pass", "pass", "pass", "breach"], [0.2, 0.3, 0.2, 0.1],
     "breached in FY2025 only (passed in FY2024)"),
    (["n/a", "breach", "breach", "breach"], [None, 0.1, 0.12, 0.11],
     "breached for the last 3 years, since FY2023"),
    (["breach", "pass", "pass", "pass"], [0.1, 0.2, 0.25, 0.3],
     "passes now; last breached in FY2022, improving every year"),
    (["pass"] * 4, [0.3, 0.2, 0.3, 0.2], "passed in every year shown"),
    (["pass", "pass", "pass", "n/a"], [0.3, 0.2, 0.3, None], "no figure for FY2025"),
])
def test_summary_says_since_when_and_which_way(statuses, values, text):
    assert rh.history_summary(row(statuses, values), YEARS4) == text


def test_trend_follows_the_direction_the_rule_wants():
    falling_debt = row(["pass"] * 3, [0.9, 0.6, 0.3], operator="<")
    assert rh.history_summary(falling_debt, YEARS4[1:]) == ("passed in every year shown, "
                                                            "improving every year")
    assert rh._trend(row(["pass"] * 2, [0.1, 0.2])) is None          # needs 3 years


def test_lines_for_gemini_hold_every_year_and_the_summary():
    lines = rh.history_lines(rh.history_table(RIVN_TABLE, RIVN_DATA))
    assert lines == [
        "Revenue growth > 20%: FY2023 167.43% (pass), FY2024 12.09% (breach), FY2025 8.39% "
        "(breach). Breached for the last 2 years, since FY2024 (passed in FY2023), worsening "
        "every year.",
        "Net margin > -50%: FY2022 -407.24% (breach), FY2023 -122.51% (breach), FY2024 "
        "-95.51% (breach), FY2025 -67.68% (breach). Breached in all 4 years shown, improving "
        "every year."]
    assert rh.history_lines(None) == []


# --- negative shareholders' equity: figures kept, marked with a star ---------------------

RDDT_TABLE = [{"metric": "roe", "operator": ">", "target": 0.1, "actual": 0.1809,
               "status": "pass", "note": None},
              {"metric": "debt_to_equity", "operator": "<", "target": 0.5, "actual": 0.0079,
               "status": "pass", "note": None}]
NEG = {"roe": NEGATIVE_EQUITY_NOTES["roe_loss"],
       "debt_to_equity": NEGATIVE_EQUITY_NOTES["debt_to_equity"]}
RDDT_DATA = {"fiscal_year_end": "2025-12-31", "notes": {}, "history": [
    {"fiscal_year_end": "2024-12-31", "metrics": {"roe": -0.2273, "debt_to_equity": 0.0125},
     "notes": {}},
    {"fiscal_year_end": "2023-12-31", "metrics": {"roe": 0.2200, "debt_to_equity": -0.0624},
     "notes": NEG},
    {"fiscal_year_end": "2022-12-31", "metrics": {"roe": 0.4183, "debt_to_equity": -0.0514},
     "notes": NEG},
]}


def test_years_with_negative_equity_keep_their_result_and_get_a_star():
    table = rh.history_table(RDDT_TABLE, RDDT_DATA)
    roe = table["rows"][0]
    assert roe["flags"] == [True, True, False, False]
    assert roe["statuses"] == ["pass", "pass", "breach", "pass"]      # not turned into n/a
    assert [rh.cell_text(roe, i) for i in range(4)] == [
        "41.83% pass*", "22.00% pass*", "-22.73% breach", "18.09% pass"]


def test_footnote_names_the_years_metrics_and_why():
    table = rh.history_table(RDDT_TABLE, RDDT_DATA)
    assert rh.negative_equity_footnote(table) == (
        "* FY2022 and FY2023: shareholders' equity was negative, so ROE and debt to equity "
        "there can mislead (a loss shows as a positive ROE).")
    only_de = rh.history_table(RDDT_TABLE[1:], RDDT_DATA)
    assert rh.negative_equity_footnote(only_de).endswith(
        "so debt to equity there can mislead (the sign flips).")
    assert rh.negative_equity_footnote(rh.history_table(RIVN_TABLE, RIVN_DATA)) is None


def test_latest_year_is_flagged_from_its_note():
    data = dict(RDDT_DATA, notes={"roe": NEGATIVE_EQUITY_NOTES["roe_profit"]})
    table = rh.history_table([dict(RDDT_TABLE[0], actual=-0.3)], data)
    assert table["rows"][0]["flags"][-1] is True
    assert rh.negative_equity_footnote(table) == (
        "* FY2022, FY2023 and FY2025: shareholders' equity was negative, so ROE there can "
        "mislead (the sign flips).")


def test_lines_for_gemini_say_equity_was_negative():
    lines = rh.history_lines(rh.history_table(RDDT_TABLE, RDDT_DATA))
    assert lines[0].startswith("ROE > 10%: FY2022 41.83% (pass, equity negative), FY2023 "
                               "22.00% (pass, equity negative), FY2024 -22.73% (breach), "
                               "FY2025 18.09% (pass).")
