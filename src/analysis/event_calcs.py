"""Pure helpers for corporate events: earnings, dividends, splits, SEC filings. No network.

CONTRACT section 8 (Corporate actions result, Company filings result) and section 10.
Yahoo dates come in two forms: earnings times are moments (shown in New York time, where
the shares trade), dividend dates are calendar days stamped at midnight UTC.
"""
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from config.filing_items import FORM_LABELS, ITEM_LABELS, OTHER_EVENT, SKIP_ITEMS
from src.analysis.metric_calcs import number

MARKET_TZ = ZoneInfo("America/New_York")
HISTORY_QUARTERS = 8
SPLIT_WINDOW_DAYS = 365

BUYBACK_WORD = re.compile(r"repurchas|buyback|buy back|buy-back", re.I)
BUYBACK_ACTION = re.compile(r"repurchased|bought back|authori[sz]|announced|approved|"
                            r"program|returned", re.I)
TABLE_NUMBER = re.compile(r"\(\s*\$?\d[\d,.]*\s*\)")   # (86,390): a line of a financial table
# A buyback worth showing names its size: "$100 million", "$149.81", "670 thousand shares".
SCALE = r"(?:\s?(?:thousand|million|billion|trillion)(?![a-z]))?"   # "billion4": footnote
AMOUNT = re.compile(r"\$\s?\d(?:[\d,.]*\d)?" + SCALE
                    + r"|\b\d(?:[\d,.]*\d)?\s*(?:thousand|million|billion)?\s*shares\b", re.I)
# Sentence ends: . ! or ? (a closing quote or bracket may follow) before a capital letter,
# or a bullet point, which press releases put between short items.
SENTENCE_END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"'”’)]))\s+(?=[A-Z\"'“‘])"
                          r"|\s*[•●▪◦⚫■►\uf0a7\uf0b7]\s*")
FINISHED = re.compile(r"[.!?][\"'”’)]?$")
SPILL = re.compile(r"\d|\s+[A-Z][a-z]+\s+[A-Z][a-z]+")       # heading or table after an amount
BUYBACK_DONE = re.compile(r"repurchased|bought back|returned", re.I)
# Footnotes about tables or shares withheld for employee taxes are not buyback news.
NOT_NEWS = re.compile(r"withh[eo]ld|\bexclud|above table|following table|settle", re.I)
# The start of a table: "(In millions)", or three numbers in a row ("2026 2025 2024").
TABLE_HEADER = re.compile(r"\(in (?:thousands|millions|billions)\b|\d[\d,.]*\s+\d[\d,.]*\s+\d",
                          re.I)
MAX_SENTENCE = 260


def _timestamp(value):
    """pd.Timestamp (UTC) from unix seconds, a datetime, a date or an ISO string, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)):
            stamp = pd.Timestamp(value, unit="s", tz="UTC")
        else:
            stamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if pd.isna(stamp):
        return None
    return stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp


def market_day(value):
    """Calendar day in New York of a moment (earnings), or None."""
    stamp = _timestamp(value)
    return None if stamp is None else stamp.tz_convert(MARKET_TZ).date()


def utc_day(value):
    """Calendar day of a date stamped at midnight UTC (dividend dates), or None."""
    stamp = _timestamp(value)
    return None if stamp is None else stamp.tz_convert("UTC").date()


def utc_time(value):
    """ISO datetime in UTC with offset, or None."""
    stamp = _timestamp(value)
    return None if stamp is None else stamp.tz_convert("UTC").isoformat()


def _iso(day):
    return day.isoformat() if isinstance(day, date) else None


def earnings_history(dates, limit=HISTORY_QUARTERS):
    """Reported quarters, newest first, from yfinance get_earnings_dates.
    Surprise(%) is in percent, so it is divided by 100 (CONTRACT section 1)."""
    if not isinstance(dates, pd.DataFrame) or dates.empty:
        return []
    rows = []
    for when, row in dates.sort_index(ascending=False).iterrows():
        actual = number(row.get("Reported EPS"))
        if actual is None:
            continue
        surprise = number(row.get("Surprise(%)"))
        rows.append({"date": _iso(market_day(when)),
                     "eps_estimate": number(row.get("EPS Estimate")), "eps_actual": actual,
                     "surprise": None if surprise is None else surprise / 100})
        if len(rows) == limit:
            break
    return rows


def _estimate_on(dates, day):
    """EPS estimate of the not-yet-reported row on that day, or None."""
    if not isinstance(dates, pd.DataFrame) or dates.empty or day is None:
        return None
    for when, row in dates.iterrows():
        if market_day(when) == day and number(row.get("Reported EPS")) is None:
            return number(row.get("EPS Estimate"))
    return None


def upcoming_earnings(info, dates, today):
    """{"date", "time", "confirmed", "eps_estimate"} for the next earnings day, or None.

    The date comes from Yahoo's quote info (earningsTimestampStart) when it is today or later,
    otherwise from the next unreported row of get_earnings_dates. confirmed is True when Yahoo
    marks the date as no longer an estimate, False when it is an estimate or a date range,
    and None when Yahoo does not say."""
    info = info if isinstance(info, dict) else {}
    start, end = info.get("earningsTimestampStart"), info.get("earningsTimestampEnd")
    day = market_day(start)
    if day is not None and day >= today:
        flag = info.get("isEarningsDateEstimate")
        confirmed = None if not isinstance(flag, bool) else not flag
        if end is not None and market_day(end) != day:
            confirmed = False
        return {"date": _iso(day), "time": utc_time(start), "confirmed": confirmed,
                "eps_estimate": _estimate_on(dates, day)}
    if isinstance(dates, pd.DataFrame) and not dates.empty:
        future = sorted(market_day(w) for w, row in dates.iterrows()
                        if number(row.get("Reported EPS")) is None
                        and market_day(w) is not None and market_day(w) >= today)
        if future:
            return {"date": _iso(future[0]), "time": None, "confirmed": None,
                    "eps_estimate": _estimate_on(dates, future[0])}
    return None


def _column(actions, name):
    if not isinstance(actions, pd.DataFrame) or name not in actions.columns:
        return pd.Series(dtype=float)
    values = pd.to_numeric(actions[name], errors="coerce")
    return values[values.notna() & (values != 0)].sort_index()


def dividend_summary(info, actions, today):
    """{"amount", "previous_amount", "change", "ex_date", "pay_date"} or None.

    amount and previous_amount are the last two dividends per share in get_actions (by
    ex-date); change is "raised", "cut" or "same" (None with fewer than two). ex_date and
    pay_date are the latest announced dates in Yahoo's quote info and can be past or future.
    None when there is no dividend in the period and no dividend date in the last year."""
    info = info if isinstance(info, dict) else {}
    paid = _column(actions, "Dividends")
    amount = number(paid.iloc[-1]) if len(paid) else None
    previous = number(paid.iloc[-2]) if len(paid) > 1 else None
    ex_date, pay_date = utc_day(info.get("exDividendDate")), utc_day(info.get("dividendDate"))
    if amount is None and (ex_date is None or ex_date < today - timedelta(days=365)):
        return None
    change = None
    if amount is not None and previous is not None:
        a, b = round(amount, 6), round(previous, 6)
        change = "raised" if a > b else "cut" if a < b else "same"
    return {"amount": amount, "previous_amount": previous, "change": change,
            "ex_date": _iso(ex_date), "pay_date": _iso(pay_date)}


def split_ratio(value):
    """"10-for-1" for 10.0, "1-for-4" for 0.25 (a reverse split), or None."""
    factor = number(value)
    if factor is None or factor <= 0:
        return None
    if factor >= 1:
        return f"{factor:g}-for-1"
    return f"1-for-{1 / factor:g}"


def recent_split(actions, today, days=SPLIT_WINDOW_DAYS):
    """{"date", "ratio"} of the latest split in the last `days` days, or None."""
    splits = _column(actions, "Stock Splits")
    if not len(splits):
        return None
    when, factor = splits.index[-1], splits.iloc[-1]
    day = pd.Timestamp(when).date()
    if day < today - timedelta(days=days):
        return None
    ratio = split_ratio(factor)
    return {"date": day.isoformat(), "ratio": ratio} if ratio else None


def short_date(day, today):
    """"28 Jan", with the year when it differs from today's. Works on every platform."""
    text = f"{day.day} {day:%b}"
    return text if day.year == today.year else f"{text} {day.year}"


def days_until(day, today):
    gap = (day - today).days
    return "today" if gap == 0 else "tomorrow" if gap == 1 else f"in {gap} days"


def confirmation_tag(confirmed):
    return {True: " (confirmed)", False: " (expected)"}.get(confirmed, "")


def today_utc():
    return datetime.now(timezone.utc).date()


def upcoming_events(actions_result, today):
    """Events that are today or later, soonest first: [{"date", "kind", "name", "tag"}].
    kind is "earnings", "ex_dividend" or "dividend_payment". Filings are past events."""
    if not actions_result:
        return []
    events = []
    upcoming = (actions_result.get("earnings") or {}).get("upcoming")
    if upcoming and upcoming.get("date"):
        events.append({"date": upcoming["date"], "kind": "earnings", "name": "Earnings",
                       "tag": confirmation_tag(upcoming.get("confirmed"))})
    dividend = actions_result.get("dividend") or {}
    for key, kind, name in (("ex_date", "ex_dividend", "Ex-dividend"),
                            ("pay_date", "dividend_payment", "Dividend payment")):
        if dividend.get(key):
            events.append({"date": dividend[key], "kind": kind, "name": name, "tag": ""})
    future = [e for e in events if date.fromisoformat(e["date"]) >= today]
    return sorted(future, key=lambda e: e["date"])


def next_event(actions_result, today):
    """{"date", "text"} of the nearest event that is today or later (the first of
    upcoming_events), or None."""
    events = upcoming_events(actions_result, today)
    if not events:
        return None
    first, day = events[0], date.fromisoformat(events[0]["date"])
    text = f"{first['name']} {short_date(day, today)}, {days_until(day, today)}{first['tag']}"
    return {"date": first["date"], "text": text}


def item_codes(items):
    """["2.02", "9.01"] from EDGAR's "2.02,9.01" (empty list for none)."""
    return [c.strip() for c in str(items or "").split(",") if c.strip()]


def filing_labels(form, items):
    """Plain-English labels for one filing: one per 8-K item (9.01 exhibits skipped)."""
    base = str(form or "").removesuffix("/A")
    if base == "8-K":
        codes = item_codes(items)
        labels = [ITEM_LABELS.get(c, OTHER_EVENT) for c in codes if c not in SKIP_ITEMS]
        labels = list(dict.fromkeys(labels)) or [OTHER_EVENT]
    else:
        labels = [FORM_LABELS.get(base, base)]
    if str(form or "").endswith("/A"):
        labels[-1] += " (amended)"
    return labels


def _trim(sentence):
    """Cut a sentence that runs on into a heading or table: after the first amount that is
    followed straight away by a digit ("$20 billion4 Results") or by two capitalised words
    ("$149.81 Company Recognition"), or, with no full stop at all, after its last amount."""
    for amount in AMOUNT.finditer(sentence):
        if SPILL.match(sentence, amount.end()):
            return sentence[:amount.end()] + "…"
    if not FINISHED.search(sentence):
        return sentence[:list(AMOUNT.finditer(sentence))[-1].end()] + "…"
    return sentence


def _shorten(sentence):
    """Keep about MAX_SENTENCE characters around the buyback words."""
    if len(sentence) <= MAX_SENTENCE:
        return sentence
    start = max(0, BUYBACK_WORD.search(sentence).start() - MAX_SENTENCE // 2)
    part = sentence[start:start + MAX_SENTENCE]
    if start:
        part = "…" + part.split(" ", 1)[-1]
    if start + MAX_SENTENCE < len(sentence) and not part.endswith("…"):
        part = part.rsplit(" ", 1)[0] + "…"
    return part


def buyback_sentence(text):
    """A sentence of a press release that reports or announces a share buyback with its size,
    or None. Shares actually bought back this period ("repurchased", "returned") are preferred
    over a buyback plan ("authorized", "approved", "announced"). Lines of financial tables
    (numbers in brackets), the start of a table ("(In millions)", three numbers in a row),
    footnotes about tables or shares withheld for employee taxes, and sentences without an
    amount are skipped. Keyword search, so the app says the buyback is
    "mentioned", not confirmed."""
    if not text:
        return None
    clean = " ".join(str(text).split())
    found = [_trim(s) for s in SENTENCE_END.split(clean)
             if BUYBACK_WORD.search(s) and BUYBACK_ACTION.search(s)
             and AMOUNT.search(s) and not TABLE_NUMBER.search(s)]
    found = [s for s in found if not TABLE_HEADER.search(s) and not NOT_NEWS.search(s)]
    if not found:
        return None
    done = [s for s in found if BUYBACK_DONE.search(s)]
    return _shorten((done or found)[0])
