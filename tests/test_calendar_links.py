"""Add-to-calendar links and .ics file for an earnings date. No network."""
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from src.ui.calendar_links import google_link, ics_calendar, ics_text, outlook_link

TITLE, DETAILS = "AAPL earnings (expected)", "Line one, with; marks\nLine two"


def query(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def test_google_all_day_and_timed():
    assert query(google_link(TITLE, DETAILS, "2027-01-28")) == {
        "action": "TEMPLATE", "text": TITLE, "details": DETAILS, "dates": "20270128/20270129"}
    timed = query(google_link(TITLE, DETAILS, "2027-01-14", "2027-01-14T13:30:00+00:00"))
    assert timed["dates"] == "20270114T133000Z/20270114T143000Z"


def test_outlook_all_day_and_timed():
    url = outlook_link(TITLE, DETAILS, "2027-01-28")
    assert url.startswith("https://outlook.office.com/calendar/action/compose?")
    assert query(url) == {"rru": "addevent", "subject": TITLE, "body": DETAILS,
                          "startdt": "2027-01-28", "enddt": "2027-01-29", "allday": "true"}
    timed = query(outlook_link(TITLE, DETAILS, "2027-01-14", "2027-01-14T13:30:00+00:00"))
    assert (timed["startdt"], timed["enddt"], timed["allday"]) == (
        "2027-01-14T13:30:00Z", "2027-01-14T14:30:00Z", "false")


NOW = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)


def test_ics_all_day_with_reminder():
    text = ics_text("AAPL-earnings-2027-01-28@holdingsiq", TITLE, DETAILS, "2027-01-28", now=NOW)
    lines = text.split("\r\n")
    assert text.endswith("\r\n") and lines[0] == "BEGIN:VCALENDAR"
    assert "DTSTART;VALUE=DATE:20270128" in lines and "DTEND;VALUE=DATE:20270129" in lines
    assert "DTSTAMP:20261210T150000Z" in lines
    assert r"DESCRIPTION:Line one\, with\; marks\nLine two" in lines
    assert lines.index("BEGIN:VALARM") < lines.index("TRIGGER:-P1D") < lines.index("END:VALARM")


def test_ics_timed_event():
    lines = ics_text("u", TITLE, "x", "2027-01-14", "2027-01-14T13:30:00+00:00", now=NOW).split("\r\n")
    assert "DTSTART:20270114T133000Z" in lines and "DTEND:20270114T143000Z" in lines


def test_ics_long_lines_are_folded():
    details = "Expected date: the company has not confirmed it yet, so it may move. " * 3 + "é" * 30
    text = ics_text("u", TITLE, details, "2027-01-28", now=NOW)
    assert all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n"))
    unfolded = text.replace("\r\n ", "")
    assert ("DESCRIPTION:" + details.replace(",", "\\,")) in unfolded.split("\r\n")



def test_ics_with_several_events():
    events = [{"uid": f"e{i}", "title": f"Event {i}", "details": "d", "day": day}
              for i, day in enumerate(["2027-01-27", "2027-02-18", "2027-03-11"])]
    lines = ics_calendar(events, now=NOW).split("\r\n")
    assert lines.count("BEGIN:VEVENT") == 3 and lines.count("BEGIN:VALARM") == 3
    assert lines.count("BEGIN:VCALENDAR") == 1 and "UID:e2" in lines
    assert "DTSTART;VALUE=DATE:20270311" in lines
