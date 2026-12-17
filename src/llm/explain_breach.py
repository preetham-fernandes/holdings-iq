"""Explain why a thesis needs review, with Gemini (CONTRACT section 13).

Python decides what is breached and works out every number: the gap to each threshold, the
past fiscal years, and the event and filing dates. Gemini only puts those facts into words
for the investor, next to their own reasons, in three short parts. A reply that contains a
number not found in the facts or the thesis is not shown.
"""
import json
import logging
import re
from datetime import date, datetime, timezone

from config.news import GEMINI_COMPANY_LINES, GEMINI_INDUSTRY_LINES
from src.analysis.alerts import filing_text, important_filings
from src.analysis.event_calcs import confirmation_tag, days_until, short_date
from src.analysis.rule_checker import describe_row
from src.llm.client import call_gemini
from src.validation.thesis_rules import is_percent

logger = logging.getLogger(__name__)

NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
MAX_TEXT = 2000
PARTS = ("what_changed", "why_it_matters", "look_next")

SYSTEM_MESSAGE = """You help a long-term investor review one stock. A program has already
compared the investor's rules with the company's annual figures, for the latest year and
for past years, and collected the coming earnings date, the last results, the dividend,
recent SEC filings and recent news headlines. You receive the investor's own reasons and
these facts.

Reply with JSON only, in this shape:
{"what_changed": "...", "why_it_matters": "...", "look_next": "..."}
- what_changed: 1 or 2 sentences. Which rules no longer hold, by how much, and since when
  (use the past years).
- why_it_matters: 1 or 2 sentences. How this affects the investor's own reasons, in their
  words where possible.
- look_next: 1 or 2 sentences. What to check next, taken from the facts: the next earnings
  date, a recent filing, a recent headline, the latest annual report, or whether the
  threshold still fits.

Strict rules:
- Use only numbers that appear in the facts or the thesis, written exactly as given. Do not
  calculate, estimate or round any new number, and do not count years yourself. Do not
  mention prices, targets or forecasts.
- A headline tells you what was reported. Describe what it reported and never repeat its
  forecasts or price targets. A sentiment word next to a headline is a program's reading of
  that headline, not a fact about the company.
- Do not tell the investor to buy, sell or hold, and do not predict the share price.
- Plain sentences: no headings, lists or markdown. Address the investor as "you"."""

def gap_text(row):
    """How far the actual figure is from the threshold, worked out in Python:
    "12.00 percentage points" for percentages, "3.20x" for multiples, or None."""
    if row.get("actual") is None or row.get("target") is None:
        return None
    gap = abs(row["actual"] - row["target"])
    if is_percent(row["metric"]):
        return f"{gap * 100:.2f} percentage points"
    return f"{gap:.2f}x"


def event_lines(actions, filings, today):
    """Plain lines about the company's events, worked out in Python: next earnings date,
    last results against the estimate, the last dividend change, a recent split, and
    important SEC filings of the last 30 days (CONTRACT section 12)."""
    lines = []
    upcoming = ((actions or {}).get("earnings") or {}).get("upcoming")
    if upcoming and upcoming.get("date"):
        day = date.fromisoformat(upcoming["date"])
        if day >= today:
            lines.append(f"Next earnings: {short_date(day, today)}, {days_until(day, today)}"
                         f"{confirmation_tag(upcoming.get('confirmed'))}.")
    history = ((actions or {}).get("earnings") or {}).get("history") or []
    if history and history[0].get("surprise") is not None:
        last = history[0]
        verdict = ("beat the estimate" if last["surprise"] > 0 else
                   "missed the estimate" if last["surprise"] < 0 else "matched the estimate")
        size = f" by {abs(last['surprise']):.1%}" if last["surprise"] else ""
        day = short_date(date.fromisoformat(last["date"]), today)
        lines.append(f"Last results ({day}): EPS {verdict}{size}.")
    dividend = (actions or {}).get("dividend")
    if dividend and dividend.get("change") in ("raised", "cut"):
        lines.append(f"Last dividend per share: {dividend['amount']:g}, {dividend['change']} "
                     f"from {dividend['previous_amount']:g}.")
    split = (actions or {}).get("split")
    if split:
        lines.append(f"Share split: {split['ratio']} on "
                     f"{short_date(date.fromisoformat(split['date']), today)}.")
    found = important_filings(filings, today)
    if found:
        lines.append("Important SEC filings in the last 30 days: "
                     + "; ".join(filing_text(f, today) for f in found) + ".")
    elif filings is not None:
        lines.append("No important SEC filings in the last 30 days.")
    return lines


def news_lines(company, industry):
    """Plain lines about recent news, worked out in Python: the newest company headlines and
    the newest industry headlines (counts in config/news.py), each with its short date, source,
    headline and the sentiment as a word, never the score. News results come from
    get_company_news / get_industry_news with add_sentiment; None gives no lines."""
    lines = []
    for kind, news, count in (("Company", company, GEMINI_COMPANY_LINES),
                              ("Industry", industry, GEMINI_INDUSTRY_LINES)):
        for article in ((news or {}).get("articles") or [])[:count]:
            try:
                day = datetime.fromisoformat(article["published"]).astimezone(timezone.utc)
            except (KeyError, TypeError, ValueError):
                continue
            source = f", {article['source']}" if article.get("source") else ""
            title = article["title"].replace('"', "'")
            line = f'{kind} news, {day.day} {day:%b}{source}: "{title}".'
            if article.get("sentiment"):
                line += f" Sentiment reading: {article['sentiment']['label']}."
            lines.append(line)
    return lines


def facts(thesis, check_table, fiscal_year_end=None, history=None, events=None, news=None):
    """The text Gemini receives: the thesis, one line per rule, and the past years, events
    and news lines when given (all worked out in Python)."""
    lines = [f"Stock: {thesis['ticker']} (status: {thesis['status']})"]
    if fiscal_year_end:
        lines.append(f"Figures: fiscal year ending {fiscal_year_end}")
    lines.append(f"Investor's thesis: {str(thesis.get('text') or '').strip()[:MAX_TEXT]}")
    lines.append("Rule results:")
    for row in check_table:
        line = f"- {describe_row(row)}"
        gap = gap_text(row) if row["status"] == "breach" else None
        if gap:
            line += f" Gap to the threshold: {gap}."
        lines.append(line)
    if history:
        lines.append("Past fiscal years (the same rules applied to earlier annual figures):")
        lines += [f"- {line}" for line in history]
    if events:
        lines.append("Events and filings:")
        lines += [f"- {line}" for line in events]
    if news:
        lines.append("Recent news (a sentiment word is a reading of the headline, not a fact "
                     "about the company):")
        lines += [f"- {line}" for line in news]
    return "\n".join(lines)


def _numbers(text):
    return {float(m.replace(",", "")) for m in NUMBER.findall(text or "")}


def foreign_numbers(reply, source):
    """Numbers in Gemini's reply that are not in the facts it was given."""
    allowed = _numbers(source)
    return sorted(n for n in _numbers(reply) if not any(abs(n - a) < 1e-9 for a in allowed))


def read_parts(reply):
    """{"what_changed", "why_it_matters", "look_next"} as non-empty strings, or None."""
    try:
        data = json.loads(reply)
    except (TypeError, ValueError):
        match = re.search(r"\{.*\}", reply or "", re.S)   # e.g. wrapped in ```json fences
        try:
            data = json.loads(match.group(0)) if match else None
        except ValueError:
            data = None
    if not isinstance(data, dict):
        return None
    parts = {key: data.get(key) for key in PARTS}
    if not all(isinstance(text, str) and text.strip() for text in parts.values()):
        return None
    return {key: text.strip() for key, text in parts.items()}


def explain_breach(thesis, check_table, fiscal_year_end=None, history=None, events=None,news=None):
    # docstring last line: "history, events and news are lines from rule_history.history_lines,
    # event_lines and news_lines."
    """{"what_changed", "why_it_matters", "look_next"} explaining why the thesis needs
    review, or None when nothing is breached (no call is made), Gemini fails, the reply is
    not the JSON asked for, or it uses a number that is not in the facts.
    history and events are lines from rule_history.history_lines and event_lines."""
    if not check_table or not any(row["status"] == "breach" for row in check_table):
        return None
    source = facts(thesis, check_table, fiscal_year_end, history, events, news)
    reply = call_gemini(source, system=SYSTEM_MESSAGE, json_output=True, temperature=0)
    if reply is None:
        return None
    parts = read_parts(reply)
    if parts is None:
        logger.error("explain_breach %s: reply was not the JSON asked for: %.200s",
                     thesis["ticker"], reply)
        return None
    extra = foreign_numbers(" ".join(parts.values()), source)
    if extra:
        logger.error("explain_breach %s: reply used numbers not in the facts %s; not shown.",
                     thesis["ticker"], extra)
        return None
    return parts
