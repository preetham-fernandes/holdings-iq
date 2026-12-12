"""Thesis text -> rules: Gemini is faked; the Python checks are what is tested."""
import json

import pytest

import src.llm.thesis_to_rules as t2r
from config.metrics import METRIC_NAMES

TEXT = ("Bought for steady revenue growth above 5% and net margins over 20%. I would rethink "
        "if the P/E goes above 40. Strong brand. Free cash flow should stay positive.")


def test_system_message_lists_every_metric_and_the_json_shape():
    for name in METRIC_NAMES:
        assert f'"{name}"' in t2r.SYSTEM_MESSAGE
    assert '{"rules": [' in t2r.SYSTEM_MESSAGE and "Never invent" in t2r.SYSTEM_MESSAGE


@pytest.mark.parametrize("metric, value, text, ok", [
    ("revenue_growth", 0.05, "above 5%", True),
    ("revenue_growth", 0.05, "above 5.0 percent", True),
    ("net_margin", -0.5, "net margin above -50%", True),
    ("trailing_pe", 40, "P/E under 40x", True),
    ("debt_to_equity", 1.5, "debt under 1.5 times equity", True),
    ("roe", 0.15, "ROE of 12%", False),                 # Gemini changed the number
    ("roe", 0.15, "ROE of at least 0.15", True),        # a percentage written as a decimal
    ("roe", 15, "ROE of at least 15%", False),          # Gemini forgot to divide by 100
    ("roe", 0.5, "ROE above 0.5%", False),              # 0.5 was written as a percent
    ("revenue_growth", 0.05, "growth above .05", True),
    ("trailing_pe", 1500, "1,500", True),
    ("trailing_pe", 0.4, "P/E under 40%", False),       # only debt to equity is converted
    ("debt_to_equity", 0.2, "debt under 20% of equity", True),
    ("debt_to_equity", 20, "debt under 20% of equity", True),
    ("revenue_growth", 0.2, "growth above twenty percent", False),   # known limitation
])
def test_number_must_be_written_in_the_text(metric, value, text, ok):
    assert t2r.number_written(metric, value, text) is ok


@pytest.mark.parametrize("value", [0.2, 20])
def test_debt_to_equity_written_as_a_percentage_is_a_multiple_with_a_note(value):
    text = "Keeping debt under 20% of equity. Strong brand."
    data = {"rules": [{"metric": "debt_to_equity", "operator": "<", "value": value}]}
    result = t2r.check_proposals(data, text)
    assert result["rules"] == [{"metric": "debt_to_equity", "operator": "<", "value": 0.2}]
    assert result["notes"] == ["Debt to equity of 20% was read as 0.2x (20% of equity)."]
    assert result["ignored"] == ["Strong brand."]          # the rule's own sentence is not


@pytest.mark.parametrize("text, ignored", [
    # whole sentences, the same on every run (live Gemini cut these into fragments)
    ("Cloud growth should keep revenue rising by more than 10% a year with net margins "
     "above 30%.", []),
    ("Bought for steady revenue growth from services and very high profitability. Added a "
     "valuation limit: I would rethink the position if the P/E goes above 40.",
     ["Bought for steady revenue growth from services and very high profitability."]),
    ("Revenue growth above 10%. Dividend yield 3%! FCF above $5bn? Strong brand",
     ["Dividend yield 3%!", "FCF above $5bn?", "Strong brand"]),
    ("Revenue growth above 10%, dividend yield above 3%.", []),     # one sentence: not split
    ("", []),
])
def test_ignored_are_whole_sentences_no_kept_rule_came_from(text, ignored):
    rules = [{"metric": "revenue_growth", "operator": ">", "value": 0.1},
             {"metric": "net_margin", "operator": ">", "value": 0.3},
             {"metric": "trailing_pe", "operator": "<=", "value": 40}]
    assert t2r.check_proposals({"rules": rules}, text)["ignored"] == ignored


def test_long_ignored_sentence_is_shortened():
    sentence = "Great brand " * 30 + "."
    assert t2r.check_proposals({"rules": []}, sentence)["ignored"][0].endswith("...")


@pytest.mark.parametrize("raw, text, kind, detail", [
    ({"metric": "debt_to_equity", "operator": "<", "value": 1},
     "debt below one times equity", "words", "one"),
    ({"metric": "revenue_growth", "operator": ">", "value": 0.2},
     "growth above Twenty percent", "words", "Twenty"),
    ({"metric": "eps_growth", "operator": ">", "value": 0.1},
     "one great company", "not_written", None),        # "one" is not the proposed 10%
    ({"metric": "free_cash_flow", "operator": ">", "value": 0},
     "free cash flow above 0", "unsupported", "free cash flow"),
    ({"metric": "roe", "operator": "==", "value": 0.15}, "ROE 15%", "invalid", None),
])
def test_dropped_rules_say_why(raw, text, kind, detail):
    dropped = t2r.check_proposals({"rules": [raw]}, text)["dropped"]
    assert dropped[0]["kind"] == kind and dropped[0]["detail"] == detail


def test_sentence_with_a_number_word_is_not_also_ignored():
    text = "ROE of at least 0.15, EPS up by 7 percent. Debt below one times equity. Nice brand."
    rules = [{"metric": "roe", "operator": ">=", "value": 0.15},
             {"metric": "eps_growth", "operator": ">", "value": 0.07},
             {"metric": "debt_to_equity", "operator": "<", "value": 1}]
    result = t2r.check_proposals({"rules": rules}, text)
    assert [d["kind"] for d in result["dropped"]] == ["words"]
    assert result["ignored"] == ["Nice brand."]           # the warning covers the debt sentence


def test_system_message_maps_operator_words_and_units():
    for words in ('"above", "over", "more than", "higher than" -> ">"',
                  '"at least", "no less than", "a minimum of" -> ">="',
                  '"below", "under", "less than", "lower than" -> "<"',
                  '"at most", "no more than", "a maximum of", "up to" -> "<="',
                  '"ROE of at least 0.15" -> roe >= 0.15',
                  '"keep debt under 20% of equity" -> debt_to_equity < 0.2',
                  '{"rules": [{"metric": "...", "operator": "...", "value": 0.0}]}'):
        assert words in t2r.SYSTEM_MESSAGE
    assert '"ignored"' not in t2r.SYSTEM_MESSAGE           # worked out in Python instead


def test_proposals_are_kept_dropped_or_ignored():
    data = {"rules": [
        {"metric": "revenue_growth", "operator": ">", "value": 0.05},
        {"metric": "net_margin", "operator": ">", "value": 0.2},
        {"metric": "trailing_pe", "operator": "<=", "value": 40},
        {"metric": "trailing_pe", "operator": "<=", "value": 40},          # duplicate
        {"metric": "free_cash_flow", "operator": ">", "value": 0},        # not a metric
        {"metric": "roe", "operator": "==", "value": 0.15},               # bad operator
        {"metric": "roe", "operator": ">", "value": "high"},              # not a number
        {"metric": "eps_growth", "operator": ">", "value": 0.1},          # 10 not in text
        "not a rule"]}
    result = t2r.check_proposals(data, TEXT)
    assert result["rules"] == [{"metric": "revenue_growth", "operator": ">", "value": 0.05},
                               {"metric": "net_margin", "operator": ">", "value": 0.2},
                               {"metric": "trailing_pe", "operator": "<=", "value": 40.0}]
    reasons = [d["reason"] for d in result["dropped"]]
    assert reasons[0] == "this metric isn't supported yet"
    assert "operator" in reasons[1] and "number" in reasons[2]
    assert reasons[3] == "this number isn't in your text" and len(reasons) == 5
    assert result["dropped"][3]["rule"] == "EPS growth > 10%"
    assert result["ignored"] == ["Strong brand.", "Free cash flow should stay positive."]
    assert result["notes"] == []


def fake_gemini(monkeypatch, reply):
    calls = []

    def call(prompt, **kwargs):
        calls.append((prompt, kwargs))
        return reply
    monkeypatch.setattr(t2r, "call_gemini", call)
    return calls


def test_thesis_to_rules_calls_gemini_with_the_system_message_and_json(monkeypatch):
    reply = json.dumps({"rules": [{"metric": "revenue_growth", "operator": ">", "value": 0.05}],
                        "ignored": ["Strong brand"]})
    calls = fake_gemini(monkeypatch, reply)
    result = t2r.thesis_to_rules(TEXT, "AAPL")
    assert result["rules"] == [{"metric": "revenue_growth", "operator": ">", "value": 0.05}]
    prompt, kwargs = calls[0]
    assert prompt.startswith("Stock: AAPL\nThesis:\n") and TEXT in prompt
    assert kwargs == {"system": t2r.SYSTEM_MESSAGE, "json_output": True, "temperature": 0}


def test_json_inside_code_fences_is_read(monkeypatch):
    fake_gemini(monkeypatch, '```json\n{"rules": [{"metric": "trailing_pe", "operator": "<=", '
                             '"value": 40}]}\n```')
    result = t2r.thesis_to_rules(TEXT, "AAPL")
    assert result["rules"] == [{"metric": "trailing_pe", "operator": "<=", "value": 40.0}]


@pytest.mark.parametrize("reply", [None, "Sorry, I can't help.", "[1, 2]"])
def test_failures_are_none(monkeypatch, reply):
    fake_gemini(monkeypatch, reply)
    assert t2r.thesis_to_rules(TEXT, "AAPL") is None


@pytest.mark.parametrize("text", ["", "   ", None])
def test_empty_text_makes_no_call(monkeypatch, text):
    calls = fake_gemini(monkeypatch, "{}")
    assert t2r.thesis_to_rules(text, "AAPL") is None and calls == []
