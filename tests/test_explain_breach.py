"""Explain a breach: Gemini is faked; the facts and the number check are tested."""
import json
from datetime import date

import pytest

import src.llm.explain_breach as eb

THESIS = {"ticker": "RIVN", "status": "purchased", "version": 2,
          "text": "Bought for revenue growth above 20% while losses narrow."}
TABLE = [
    {"metric": "revenue_growth", "operator": ">", "target": 0.2, "actual": 0.08,
     "status": "breach", "note": None},
    {"metric": "net_margin", "operator": ">", "target": -0.5, "actual": -0.68,
     "status": "breach", "note": None},
    {"metric": "trailing_pe", "operator": "<", "target": 40, "actual": None,
     "status": "n/a", "note": "Net income is negative."},
]


def test_gap_is_worked_out_in_python():
    assert eb.gap_text(TABLE[0]) == "12.00 percentage points"
    assert eb.gap_text(TABLE[1]) == "18.00 percentage points"
    assert eb.gap_text({"metric": "trailing_pe", "target": 40, "actual": 43.2}) == "3.20x"
    assert eb.gap_text(TABLE[2]) is None


def test_facts_hold_the_thesis_and_every_rule():
    text = eb.facts(THESIS, TABLE, "2025-12-31")
    assert "Stock: RIVN (status: purchased)" in text
    assert "fiscal year ending 2025-12-31" in text and THESIS["text"] in text
    assert ("- Revenue growth > 20%: now 8.00% (breach) Gap to the threshold: "
            "12.00 percentage points.") in text
    assert "Trailing P/E < 40x: not checked. Net income is negative." in text


def test_foreign_numbers():
    source = eb.facts(THESIS, TABLE, "2025-12-31")
    assert eb.foreign_numbers("Growth was 8% against your 20%, 12 points short.", source) == []
    assert eb.foreign_numbers("Growth may recover to 15% next year.", source) == [15.0]


def fake_gemini(monkeypatch, reply):
    calls = []

    def call(prompt, **kwargs):
        calls.append((prompt, kwargs))
        return reply
    monkeypatch.setattr(eb, "call_gemini", call)
    return calls


GOOD = {"what_changed": "Revenue grew 8%, 12 percentage points short of your 20% rule.",
        "why_it_matters": "You bought for growth above 20% while losses narrow.",
        "look_next": "Check the next earnings release and whether 20% still fits."}


def test_good_reply_is_returned_in_three_parts_with_the_system_message(monkeypatch):
    calls = fake_gemini(monkeypatch, json.dumps(GOOD))
    assert eb.explain_breach(THESIS, TABLE, "2025-12-31") == GOOD
    assert calls[0][1] == {"system": eb.SYSTEM_MESSAGE, "json_output": True, "temperature": 0}
    assert "buy, sell or hold" in eb.SYSTEM_MESSAGE
    assert '{"what_changed": "...", "why_it_matters": "...", "look_next": "..."}' in \
        eb.SYSTEM_MESSAGE


def test_parts_are_read_from_code_fences_and_trimmed():
    fenced = "```json\n" + json.dumps({k: f" {v} " for k, v in GOOD.items()}) + "\n```"
    assert eb.read_parts(fenced) == GOOD


@pytest.mark.parametrize("reply", ["Revenue grew 8%.", "[1]", json.dumps({**GOOD, "look_next": ""}),
                                   json.dumps({"what_changed": "x", "why_it_matters": "y"})])
def test_reply_without_the_three_parts_is_not_shown(monkeypatch, reply):
    fake_gemini(monkeypatch, reply)
    assert eb.explain_breach(THESIS, TABLE) is None


def test_reply_with_a_new_number_in_any_part_is_not_shown(monkeypatch):
    fake_gemini(monkeypatch, json.dumps({**GOOD, "look_next": "Analysts expect 35% growth."}))
    assert eb.explain_breach(THESIS, TABLE) is None


def test_past_years_and_events_are_in_the_facts_and_their_numbers_allowed(monkeypatch):
    history = ["Revenue growth > 20%: FY2024 12.09% (breach), FY2025 8.00% (breach). "
               "Breached for the last 2 years, since FY2024."]
    events = ["Next earnings: 26 Feb 2027, in 78 days (expected)."]
    calls = fake_gemini(monkeypatch, json.dumps(
        {**GOOD, "what_changed": "Growth has been below 20% since FY2024, now 8%.",
         "look_next": "Results are due on 26 Feb 2027, in 78 days."}))
    assert eb.explain_breach(THESIS, TABLE, "2025-12-31", history, events) is not None
    prompt = calls[0][0]
    assert "Past fiscal years (the same rules applied to earlier annual figures):\n- " \
        + history[0] in prompt
    assert "Events and filings:\n- " + events[0] in prompt


@pytest.mark.parametrize("table", [[], None, [dict(TABLE[0], status="pass")]])
def test_nothing_breached_makes_no_call(monkeypatch, table):
    calls = fake_gemini(monkeypatch, "x")
    assert eb.explain_breach(THESIS, table) is None and calls == []


def test_gemini_failure_is_none(monkeypatch):
    fake_gemini(monkeypatch, None)
    assert eb.explain_breach(THESIS, TABLE) is None


# --- events lines (worked out in Python) ---------------------------------------------

TODAY = date(2026, 12, 10)
ACTIONS = {"earnings": {"upcoming": {"date": "2027-01-05", "confirmed": True},
                        "history": [{"date": "2026-10-30", "eps_estimate": 1.77,
                                     "eps_actual": 1.85, "surprise": 0.0452}]},
           "dividend": {"amount": 0.27, "previous_amount": 0.26, "change": "raised"},
           "split": {"date": "2026-06-10", "ratio": "10-for-1"}}
FILINGS = {"filings": [
    {"date": "2026-12-09", "form": "8-K", "items": ["3.02", "9.01"], "url": "u1"},
    {"date": "2026-12-01", "form": "8-K", "items": ["7.01"], "url": "u2"},     # not important
    {"date": "2026-10-01", "form": "8-K", "items": ["3.02"], "url": "u3"}]}    # too old


def test_event_lines_cover_earnings_results_dividend_split_and_filings():
    assert eb.event_lines(ACTIONS, FILINGS, TODAY) == [
        "Next earnings: 5 Jan 2027, in 26 days (confirmed).",
        "Last results (30 Oct): EPS beat the estimate by 4.5%.",
        "Last dividend per share: 0.27, raised from 0.26.",
        "Share split: 10-for-1 on 10 Jun.",
        "Important SEC filings in the last 30 days: Private share sale (9 Dec)."]


def test_event_lines_when_little_is_known():
    quiet = {"earnings": {"upcoming": {"date": "2026-11-01", "confirmed": None},   # passed
                          "history": [{"date": "2026-10-30", "surprise": None}]},
             "dividend": {"amount": 0.51, "previous_amount": 0.51, "change": "same"},
             "split": None}
    assert eb.event_lines(quiet, {"filings": []}, TODAY) == [
        "No important SEC filings in the last 30 days."]
    assert eb.event_lines(None, None, TODAY) == []                    # nothing loaded
