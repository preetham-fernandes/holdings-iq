"""'Add to calendar' for an earnings date: Google Calendar and Outlook links, and an .ics file
(Apple Calendar, Outlook desktop and most others) with a reminder one day before.
Pure functions, no Streamlit, so they can be tested offline.

An event with a confirmed time is one hour long; otherwise it is an all-day event, because
an expected date's time is only Yahoo's guess.
"""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

GOOGLE_URL = "https://calendar.google.com/calendar/render"
OUTLOOK_URL = "https://outlook.office.com/calendar/action/compose"   # Microsoft 365 accounts
REMINDER = "-P1D"


def _times(day, start):
    """(start, end, all_day): datetimes in UTC for a timed event, dates for an all-day one."""
    if start:
        begin = datetime.fromisoformat(start).astimezone(timezone.utc)
        return begin, begin + timedelta(hours=1), False
    first = date.fromisoformat(day)
    return first, first + timedelta(days=1), True


def _stamp(value, all_day):
    return value.strftime("%Y%m%d") if all_day else value.strftime("%Y%m%dT%H%M%SZ")


def google_link(title, details, day, start=None):
    begin, end, all_day = _times(day, start)
    return GOOGLE_URL + "?" + urlencode({
        "action": "TEMPLATE", "text": title, "details": details,
        "dates": f"{_stamp(begin, all_day)}/{_stamp(end, all_day)}"})


def outlook_link(title, details, day, start=None):
    begin, end, all_day = _times(day, start)
    fmt = "%Y-%m-%d" if all_day else "%Y-%m-%dT%H:%M:%SZ"
    return OUTLOOK_URL + "?" + urlencode({
        "rru": "addevent", "subject": title, "body": details,
        "startdt": begin.strftime(fmt), "enddt": end.strftime(fmt),
        "allday": "true" if all_day else "false"})


def _escape(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _fold(line):
    """RFC 5545: lines longer than 75 octets continue on the next line after a space."""
    data, parts = line.encode("utf-8"), []
    while len(data) > 75:
        cut = 75 if not parts else 74
        while (data[cut] & 0xC0) == 0x80:   # do not split a UTF-8 character
            cut -= 1
        parts.append(data[:cut].decode("utf-8"))
        data = data[cut:]
    parts.append(data.decode("utf-8"))
    return "\r\n ".join(parts)


def _vevent(event, stamp):
    """VEVENT lines for {"uid", "title", "details", "day", "start"} with a reminder."""
    begin, end, all_day = _times(event["day"], event.get("start"))
    if all_day:
        when = [f"DTSTART;VALUE=DATE:{_stamp(begin, True)}",
                f"DTEND;VALUE=DATE:{_stamp(end, True)}"]
    else:
        when = [f"DTSTART:{_stamp(begin, False)}", f"DTEND:{_stamp(end, False)}"]
    return ["BEGIN:VEVENT", f"UID:{event['uid']}", f"DTSTAMP:{stamp}", *when,
            f"SUMMARY:{_escape(event['title'])}", f"DESCRIPTION:{_escape(event['details'])}",
            "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_escape(event['title'])}",
            f"TRIGGER:{REMINDER}", "END:VALARM", "END:VEVENT"]


def ics_calendar(events, now=None):
    """Contents of an .ics file with several events, each with a reminder one day before."""
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//HoldingsIQ//Thesis events//EN",
             "CALSCALE:GREGORIAN"]
    for event in events:
        lines += _vevent(event, stamp)
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def ics_text(uid, title, details, day, start=None, now=None):
    """Contents of an .ics file with one event and a reminder one day before."""
    return ics_calendar([{"uid": uid, "title": title, "details": details, "day": day,
                          "start": start}], now)
