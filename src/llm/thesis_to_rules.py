"""Thesis text -> rules with Gemini (CONTRACT section 13).

Gemini only proposes. Python keeps a rule only if its metric and operator are allowed, its
value is a number, and that number is written in the user's text. Everything else is
returned so the app can show it, nothing is dropped silently.
Numbers must be written as digits: "twenty percent" is not read (known limitation), but a
rule dropped for that reason says which word to write as a digit.
Which sentences were not turned into rules ("ignored") is worked out in Python, so it is the
same on every run: whole sentences that no kept rule came from.
"""
import json
import logging
import re

from config.metrics import ALLOWED_OPERATORS, METRICS
from src.llm.client import call_gemini
from src.validation.thesis_rules import (
    clean_rule, format_rule, format_value, is_percent, to_display)

logger = logging.getLogger(__name__)

# A number as written (1,500.5 / 15 / 1.5 / .15), with "%" or "percent" after it if present
WRITTEN = re.compile(r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d*\.\d+|\d+)\s*(%|per\s?cent\b)?", re.I)
MAX_TEXT = 4000      # characters of thesis text sent to Gemini
# Multiples that investors also write as a percentage: "debt under 20% of equity" is 0.2x
PERCENT_WRITTEN_RATIOS = ("debt_to_equity",)
# Number words that are not read as numbers, so a dropped rule can say which word to change
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15,
                "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
                "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "half": 0.5}
WORD = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")\b", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
MAX_QUOTE = 200     # characters of an ignored sentence shown to the user


def _metric_lines():
    lines = []
    for name, spec in METRICS.items():
        unit = ("a percentage: write 15% as 0.15" if spec["unit"] == "decimal"
                else "a multiple: write 40x as 40")
        lines.append(f'- "{name}": {spec["label"]}, {spec["description"]}. Value is {unit}.')
    return "\n".join(lines)


SYSTEM_MESSAGE = f"""You turn an investor's thesis about one stock into rules that a program
checks against the company's latest annual figures.

Metrics you may use (no others):
{_metric_lines()}

Operators you may use: {", ".join(ALLOWED_OPERATORS)}.

Rules:
1. A rule is a condition that should STAY TRUE while the thesis holds.
   "revenue growth above 5%" -> revenue_growth > 0.05.
   "at least 15% ROE" -> roe >= 0.15.
   "I would rethink if the P/E goes above 40" -> trailing_pe <= 40.
2. Operators follow the wording exactly:
   "above", "over", "more than", "higher than" -> ">"
   "at least", "no less than", "a minimum of" -> ">="
   "below", "under", "less than", "lower than" -> "<"
   "at most", "no more than", "a maximum of", "up to" -> "<="
   For "I would rethink / sell if X goes ...", use the opposite condition, as in rule 1.
3. Only use numbers the investor wrote. Never invent, estimate or round a number.
   A percentage written as a decimal stays as written: "ROE of at least 0.15" -> roe >= 0.15.
   Debt to equity written as a percentage is divided by 100:
   "keep debt under 20% of equity" -> debt_to_equity < 0.2.
4. A statement without a number, or about something that is not one of the metrics above,
   is not a rule. Leave it out.
5. Do not give advice or opinions.

Reply with JSON only, in this shape:
{{"rules": [{{"metric": "...", "operator": "...", "value": 0.0}}]}}"""


def written_numbers(text):
    """Every number written in the text as (value without its sign, written as a
    percentage, written as a decimal below 1): "20%" -> (20.0, True, False),
    "0.15" -> (0.15, False, True), "1,500" -> (1500.0, False, False)."""
    found = []
    for digits, percent in WRITTEN.findall(text or ""):
        value = float(digits.replace(",", ""))
        found.append((value, bool(percent), "." in digits and value < 1))
    return found


def _same(a, b):
    return abs(abs(a) - abs(b)) < 1e-9


def written_value(metric, value, text):
    """(value to keep, note) when the proposed value is written in the text, else
    (None, None). The sign is not compared, because "negative 50%" and "-50%" are both fine.

    - As the investor would write it: 15 for 0.15 of a percentage metric, 40 for a multiple.
    - A percentage metric written as a decimal below 1 ("ROE of at least 0.15") is kept.
    - Debt to equity written as a percentage ("debt under 20%") is a multiple of 0.2: the
      value is divided by 100 if Gemini did not, and the note says so."""
    written = written_numbers(text)
    if metric in PERCENT_WRITTEN_RATIOS:
        for proposed, kept in ((value, value / 100), (value * 100, value)):
            percent = next((n for n, is_pct, _ in written if is_pct and _same(n, proposed)),
                           None)
            if percent is not None:
                label = METRICS[metric]["label"]
                return kept, (f"{label} of {percent:g}% was read as "
                              f"{format_value(metric, kept)} ({percent:g}% of equity).")
    if any(_same(n, to_display(metric, value)) for n, _, _ in written):
        return value, None
    if is_percent(metric) and any(_same(n, value) for n, is_pct, decimal in written
                                  if decimal and not is_pct):
        return value, None
    return None, None


def number_written(metric, value, text):
    """True if the proposed value is written in the text (see written_value)."""
    return written_value(metric, value, text)[0] is not None


def number_word(metric, value, text):
    """The word in the text that stands for the proposed value ("one" for a 1x debt to
    equity, "twenty" for 20%), or None. Used to explain why a rule was not added."""
    shown = abs(to_display(metric, value))
    for word in WORD.findall(text or ""):
        if _same(NUMBER_WORDS[word.lower()], shown):
            return word
    return None


def sentences(text):
    """The text split into sentences at ".", "!" or "?" followed by a space."""
    return [part.strip() for part in SENTENCE_END.split((text or "").strip()) if part.strip()]


def unused_sentences(text, rule_numbers, skip_words=False):
    """Whole sentences that no kept rule came from: none of their numbers is a kept rule's
    number. With skip_words, sentences with a number word are left out too (a rule from
    them was dropped and has its own message)."""
    found = []
    for sentence in sentences(text):
        numbers = [n for n, _, _ in written_numbers(sentence)]
        if any(_same(n, r) for n in numbers for r in rule_numbers):
            continue
        if skip_words and WORD.search(sentence):
            continue
        found.append(sentence if len(sentence) <= MAX_QUOTE
                     else sentence[:MAX_QUOTE].rstrip() + "...")
    return found


def _parse(reply):
    """The JSON object in Gemini's reply, or None."""
    try:
        data = json.loads(reply)
    except (TypeError, ValueError):
        match = re.search(r"\{.*\}", reply or "", re.S)   # e.g. wrapped in ```json fences
        try:
            data = json.loads(match.group(0)) if match else None
        except ValueError:
            data = None
    return data if isinstance(data, dict) else None


def _describe(raw):
    """Readable text for a rule Gemini proposed, even if it is not valid."""
    if isinstance(raw, dict):
        parts = [str(raw.get(k, "?")) for k in ("metric", "operator", "value")]
        return " ".join(parts)
    return str(raw)


def check_proposals(data, text):
    """Split Gemini's proposals into kept rules and dropped ones. Pure: no network.

    Returns {"rules", "dropped", "ignored", "notes"}:
    - dropped: [{"rule", "kind", "reason", "detail"}] with kind "unsupported" (not one of
      the six metrics; detail is its name in words, "free cash flow"), "invalid" (bad
      operator or value), "words" (the number is written as a word; detail is that word) or
      "not_written" (the number is not in the text);
    - ignored: whole sentences that no kept rule came from (unused_sentences);
    - notes: when a value was converted (debt to equity written as a percentage)."""
    rules, dropped, notes, seen, used = [], [], [], set(), []
    for raw in data.get("rules") or []:
        rule, error = clean_rule(raw)
        if rule is None:
            metric = raw.get("metric") if isinstance(raw, dict) else None
            if metric and metric not in METRICS:
                dropped.append({"rule": _describe(raw), "kind": "unsupported",
                                "reason": "this metric isn't supported yet",
                                "detail": str(metric).replace("_", " ")})
            else:
                dropped.append({"rule": _describe(raw), "kind": "invalid", "reason": error,
                                "detail": None})
            continue
        value, note = written_value(rule["metric"], rule["value"], text)
        if value is None:
            word = number_word(rule["metric"], rule["value"], text)
            dropped.append({"rule": format_rule(rule),
                            "kind": "words" if word else "not_written",
                            "reason": ("the number is written as a word" if word
                                       else "this number isn't in your text"),
                            "detail": word})
            continue
        rule = {**rule, "value": value}
        key = (rule["metric"], rule["operator"], rule["value"])
        if key not in seen:
            seen.add(key)
            rules.append(rule)
            used += [rule["value"], to_display(rule["metric"], rule["value"]),
                     rule["value"] * 100]
            if note:
                notes.append(note)
    ignored = unused_sentences(text, used, any(d["kind"] == "words" for d in dropped))
    return {"rules": rules, "dropped": dropped, "ignored": ignored, "notes": notes}


def thesis_to_rules(text, ticker):
    """{"rules": [Rule], "dropped": [{"rule", "kind", "reason", "detail"}], "ignored": [str],
    "notes": [str]}
    or None when the text is empty or Gemini fails or does not answer in JSON."""
    if not isinstance(text, str) or not text.strip():
        return None
    prompt = f"Stock: {ticker}\nThesis:\n{text.strip()[:MAX_TEXT]}"
    reply = call_gemini(prompt, system=SYSTEM_MESSAGE, json_output=True, temperature=0)
    if reply is None:
        return None
    data = _parse(reply)
    if data is None:
        logger.error("Gemini's reply for %s was not JSON: %.200s", ticker, reply)
        return None
    result = check_proposals(data, text)
    logger.info("thesis_to_rules %s: %d kept, %d dropped, %d ignored", ticker,
                len(result["rules"]), len(result["dropped"]), len(result["ignored"]))
    return result

