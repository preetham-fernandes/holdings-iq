"""Messages under the thesis form after "Suggest rules from text" (CONTRACT section 13).
Pure: suggestion_messages and dropped_message only build (kind, text) pairs."""
import pytest

from src.ui.thesis_ai import dropped_message, suggestion_messages

ROE = {"metric": "roe", "operator": ">=", "value": 0.15}
EPS = {"metric": "eps_growth", "operator": ">", "value": 0.07}


def result(**changes):
    return {"existing": [], "rules": [ROE, EPS], "dropped": [], "ignored": [], "notes": [],
            **changes}


@pytest.mark.parametrize("item, message", [
    ({"rule": "Debt to equity < 1x", "kind": "words", "detail": "one",
      "reason": "the number is written as a word"},
     ("warning", 'Debt to equity < 1x wasn\'t added because "one" is written as a word. '
                 "Write it as a digit (1) and press Suggest rules from text again, or add the "
                 "rule to the table yourself.")),
    ({"rule": "EPS growth > 10%", "kind": "not_written", "detail": None,
      "reason": "this number isn't in your text"},
     ("caption", "EPS growth > 10% wasn't added: 10% isn't in your text.")),
    ({"rule": "free_cash_flow > 0", "kind": "unsupported", "detail": "free cash flow",
      "reason": "this metric isn't supported yet"},
     ("caption", "Free cash flow can't be checked yet, so it wasn't added.")),
    ({"rule": "roe == 0.15", "kind": "invalid", "detail": None,
      "reason": "operator must be one of >, <, >=, <="},
     ("caption", "Not added: roe == 0.15 (operator must be one of >, <, >=, <=).")),
])
def test_each_dropped_rule_says_why_and_what_to_do(item, message):
    assert dropped_message(item) == message


def test_warning_to_act_on_comes_before_the_quiet_captions():
    words = {"rule": "Debt to equity < 1x", "kind": "words", "detail": "one", "reason": ""}
    other = {"rule": "EPS growth > 10%", "kind": "not_written", "detail": None, "reason": ""}
    _, messages = suggestion_messages(result(existing=[EPS], dropped=[other, words],
                                             ignored=["Nice brand."]), 1)
    assert [kind for kind, _ in messages] == ["success", "warning", "caption", "caption",
                                              "caption"]
    assert messages[0][1] == ("Added 1 rule from your text, row 2: ROE >= 15%. Check it, then "
                              "press Save thesis.")
    assert messages[2][1] == "1 suggested rule was already in the table."
    assert messages[4][1] == ('Kept in your text but not checked, because it has no number '
                              'for one of the six metrics: "Nice brand."')


def test_two_ignored_sentences_read_as_plural():
    _, messages = suggestion_messages(result(ignored=["Nice brand.", "Good CEO."]), 0)
    assert messages[-1][1] == ('Kept in your text but not checked, because they have no number '
                               'for one of the six metrics: "Nice brand."; "Good CEO."')
    assert messages[0][1].endswith("Check them, then press Save thesis.")
