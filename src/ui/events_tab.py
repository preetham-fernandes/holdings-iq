"""Events tab of the open thesis (CONTRACT section 11).

"Coming up": earnings, ex-dividend and dividend payment dates that are today or later,
soonest first, each with an "Add to calendar" menu (Google Calendar, Outlook on the web,
.ics file), plus one .ics with all of them. "Recent activity": last results, last dividend,
split, buyback, then the SEC filings of the last 12 months.
"""
import re
from datetime import date

import streamlit as st

from src.analysis.event_calcs import confirmation_tag, days_until, today_utc, upcoming_events
from src.ui import events_panel
from src.ui.calendar_links import google_link, ics_calendar, outlook_link

MAX_COMING_UP = 5
FILINGS_SHOWN = 5
CALENDAR_ICON = ":material/calendar_add_on:"
CHANGE_COLOURS = {"raised": "green", "cut": "red", "same": "gray"}
MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-!|$~<>])")


def _md(text):
    """Text from Yahoo or a filing, shown literally ($ would start a formula in Streamlit)."""
    return MARKDOWN_SPECIAL.sub(r"\\\1", str(text))


def _money(value):
    """0.27 -> "0.27", 1 -> "1.00", 0.2625 -> "0.2625"."""
    text = f"{value:.4f}".rstrip("0")
    return f"{value:.2f}" if len(text.split(".")[1]) < 2 else text


def _full_date(iso_day):
    """"9 Nov 2026": every date in the tab shows the year."""
    day = date.fromisoformat(iso_day)
    return f"{day.day} {day:%b} {day.year}"


# --- coming up ------------------------------------------------------------------

def calendar_event(ticker, event, actions, label=None):
    """{"uid", "title", "details", "day", "start"} for one coming-up event. Earnings say
    whether the date is confirmed or may still move, and the thesis result (C2)."""
    kind, start = event["kind"], None
    if kind == "earnings":
        upcoming = actions["earnings"]["upcoming"]
        confirmed = upcoming.get("confirmed")
        title = f"{ticker} earnings{confirmation_tag(confirmed)}"
        lines = [f"{ticker} quarterly results.",
                 "Date confirmed by the company." if confirmed else
                 "Expected date: the company has not confirmed it yet, so it may move. "
                 "Check HoldingsIQ again closer to the day."]
        if label:
            lines.append(f"Your thesis result when you added this: {label}.")
        lines.append("After the results, open HoldingsIQ (Thesis page) to review your thesis.")
        start = upcoming.get("time") if confirmed else None   # an expected date is all-day
    else:
        amount = (actions.get("dividend") or {}).get("amount")
        last = f" The last dividend was {_money(amount)} per share." if amount is not None else ""
        if kind == "ex_dividend":
            title = f"{ticker} ex-dividend date"
            lines = [f"Own {ticker} shares before this day to receive the next dividend.{last}"]
        else:
            title = f"{ticker} dividend payment"
            lines = [f"{ticker} pays its next dividend today.{last}"]
        lines.append("Date from Yahoo Finance, shown in HoldingsIQ.")
    return {"uid": f"{ticker}-{kind}-{event['date']}@holdingsiq", "title": title,
            "details": "\n".join(lines), "day": event["date"], "start": start}


def _heading(text, icon):
    """Section title inside the tab: a little larger than body text, with a line under it,
    without the big margins of a Markdown heading."""
    st.html(f'<div style="font-size:1.1rem;font-weight:600;padding-bottom:0.25rem;'
            f'border-bottom:1px solid rgba(128,128,128,0.35);margin-top:0.25rem">'
            f'{icon}&nbsp;{text}</div>')


def _calendar_menu(cal):
    """Compact "Add to calendar" button that opens the three options."""
    with st.popover("Calendar", icon=CALENDAR_ICON, key=f"cal_{cal['uid']}",
                    help="Add this date to Google Calendar, Outlook or Apple Calendar"):
        st.link_button("Google Calendar", google_link(cal["title"], cal["details"], cal["day"],
                                                      cal["start"]), width="stretch")
        st.link_button("Outlook (web)", outlook_link(cal["title"], cal["details"], cal["day"],
                                                     cal["start"]), width="stretch")
        st.download_button(".ics file (Apple, Outlook app)", ics_calendar([cal]),
                           file_name=f"{cal['uid'].split('@')[0]}.ics", mime="text/calendar",
                           on_click="ignore", width="stretch", key=f"ics_{cal['uid']}")
        st.caption("The .ics file adds a reminder one day before.")


def _render_coming_up(ticker, actions, label, today):
    _heading("Coming up", "&#128197;")
    events = upcoming_events(actions, today)[:MAX_COMING_UP]
    if not events:
        st.caption("No earnings or dividend dates announced yet.")
        return
    upcoming = (actions.get("earnings") or {}).get("upcoming") or {}
    calendar = []
    for event in events:
        day = date.fromisoformat(event["date"])
        text = (f"**{event['name']}** · {day:%a} {_full_date(event['date'])} · "
                f"{days_until(day, today)}")
        note = None
        if event["kind"] == "earnings":
            badge = {True: ":green-badge[Confirmed]",
                     False: ":orange-badge[Expected, not confirmed]"}.get(upcoming.get("confirmed"))
            text += f" {badge}" if badge else ""
            if upcoming.get("eps_estimate") is not None:
                note = f"EPS estimate {upcoming['eps_estimate']:.2f}"
        elif event["kind"] == "ex_dividend":
            note = "Own the shares before this day to receive the next dividend"
        cal = calendar_event(ticker, event, actions, label)
        calendar.append(cal)
        left, right = st.columns([3, 1], vertical_alignment="center")
        left.markdown(text + (f"  \n:gray[{note}]" if note else ""))
        with right:
            _calendar_menu(cal)
    if len(calendar) > 1:
        st.download_button(f"Add all {len(calendar)} to calendar (.ics)", ics_calendar(calendar),
                           file_name=f"{ticker}_events.ics", mime="text/calendar",
                           on_click="ignore", icon=CALENDAR_ICON, key=f"ics_all_{ticker}",
                           help="One file with every date above, each with a reminder one day "
                                "before. Opens in Apple Calendar, Outlook and most others.")


# --- recent activity --------------------------------------------------------------

def _results_line(earnings):
    history = (earnings or {}).get("history") or []
    if not history:
        return None
    last = history[0]
    surprise = last.get("surprise")
    text = f"**Results** · {_full_date(last['date'])} · EPS {last['eps_actual']:.2f}"
    if surprise is not None and last.get("eps_estimate") is not None:
        verdict = "Beat" if surprise > 0 else "Missed" if surprise < 0 else "Matched"
        colour = "green" if surprise > 0 else "red" if surprise < 0 else "gray"
        text += (f" vs estimate {last['eps_estimate']:.2f} "
                 f":{colour}-badge[{verdict} by {abs(surprise):.1%}]")
    return text


def _dividend_line(dividend, today):
    if not dividend or dividend.get("amount") is None:
        return None
    text = f"**Dividend** · {_money(dividend['amount'])} per share"
    change = dividend.get("change")
    if change and dividend.get("previous_amount") is not None:
        word = "Same as" if change == "same" else f"{change.capitalize()} from"
        text += f" :{CHANGE_COLOURS[change]}-badge[{word} {_money(dividend['previous_amount'])}]"
    past = [f"{name} {_full_date(dividend[key])}"
            for key, name in (("ex_date", "ex-dividend"), ("pay_date", "paid"))
            if dividend.get(key) and date.fromisoformat(dividend[key]) < today]
    return text + (f" · {', '.join(past)}" if past else "")


def _render_recent(actions, filings, today):
    _heading("Recent activity", "&#128340;")
    lines = []
    if actions is not None:
        lines += [_results_line(actions.get("earnings")),
                  _dividend_line(actions.get("dividend"), today)]
        split = actions.get("split")
        if split:
            lines.append(f"**Stock split** · {split['ratio']} · {_full_date(split['date'])}")
    buyback = (filings or {}).get("buyback")
    if buyback:
        lines.append(f"**Buyback** · {_full_date(buyback['date'])} :blue-badge[Mentioned, not "
                     f"confirmed]  \n\"{_md(buyback['text'])}\" [Open filing]({buyback['url']})")
    lines = [line for line in lines if line]
    if lines:
        st.markdown("  \n".join(lines))   # line breaks, not paragraphs, to keep it compact
    elif actions is not None:
        st.caption("No results, dividends or splits in the period.")


def _filing_lines(rows):
    return "\n".join(f"- {_full_date(f['date'])} · {_md('; '.join(f['labels']))} "
                     f"· [{_md(f['form'])}]({f['url']})" for f in rows)


def _render_filings(ticker, filings):
    _heading("SEC filings, last 12 months", "&#128196;")
    if filings is None:
        st.caption("SEC filings could not be loaded. They need EDGAR_IDENTITY in the .env file; "
                   "if it is set, SEC EDGAR did not answer. Try 'Refresh now' later.")
        return
    rows = filings["filings"]
    if not rows:
        st.caption(f"No filings of these kinds by {ticker} in the last 12 months.")
        return
    st.markdown(_filing_lines(rows[:FILINGS_SHOWN]))
    if len(rows) > FILINGS_SHOWN:
        with st.expander(f"{len(rows) - FILINGS_SHOWN} older filings"):
            st.markdown(_filing_lines(rows[FILINGS_SHOWN:]))


def render_events_tab(record, label=None):
    ticker, today = record["ticker"], today_utc()
    if events_panel.needs_fetch("actions", ticker) or events_panel.needs_fetch("filings", ticker):
        with st.spinner(f"Loading events and SEC filings for {ticker}. Companies that file "
                        "thousands of documents a year (large banks) can take up to 30 seconds "
                        "the first time; after that they are kept for 6 hours."):
            actions = events_panel.events_for("actions", ticker)
            filings = events_panel.events_for("filings", ticker)
    else:
        actions = events_panel.events_for("actions", ticker)
        filings = events_panel.events_for("filings", ticker)
    if actions is None:
        st.warning(f"Could not get earnings and dividend dates for {ticker}. "
                   "Try 'Refresh now' at the bottom of the page.")
    else:
        _render_coming_up(ticker, actions, label, today)
    _render_recent(actions, filings, today)
    _render_filings(ticker, filings)
    notes = []
    if actions is not None:
        notes.append(f"Dates from Yahoo Finance (retrieved {actions['as_of'][11:16]} UTC); "
                     "earnings dates are estimates until the company confirms them.")
    if filings is not None:
        notes.append(f"Filings from SEC EDGAR (retrieved {filings['as_of'][11:16]} UTC): 8-K "
                     "company events, proxy statements, buyback tender offers and late-filing "
                     "notices, labelled from the item codes the company filed. A buyback is "
                     "found by searching the press release for words such as \"repurchased\" "
                     "and an amount, so open the filing to confirm it.")
    if notes:
        st.caption(" ".join(notes))
