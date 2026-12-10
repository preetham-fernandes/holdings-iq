"""Alerts for the Thesis page and the sidebar (CONTRACT section 12). Pure, no network.

A thesis gets an alert when its rule check needs review, when the company reports earnings
within EARNINGS_SOON_DAYS, or when it filed an important SEC filing (ALERT_ITEMS and
ALERT_FORMS in config/filing_items.py) within RECENT_FILING_DAYS.
Both windows are 30 days: results come once a quarter, so a shorter window would flag
nothing for most of the year.
"""
from datetime import date

from config.filing_items import ALERT_FORMS, ALERT_ITEMS, FORM_LABELS, ITEM_LABELS
from src.analysis.event_calcs import days_until, short_date
from src.validation.thesis_rules import format_rule

EARNINGS_SOON_DAYS = 30
RECENT_FILING_DAYS = 30


def earnings_soon(actions, today, days=EARNINGS_SOON_DAYS):
    """{"date", "days", "confirmed"} when the next earnings date is 0 to `days` days away."""
    upcoming = ((actions or {}).get("earnings") or {}).get("upcoming")
    if not upcoming or not upcoming.get("date"):
        return None
    gap = (date.fromisoformat(upcoming["date"]) - today).days
    if not 0 <= gap <= days:
        return None
    return {"date": upcoming["date"], "days": gap, "confirmed": upcoming.get("confirmed")}


def important_filings(filings, today, days=RECENT_FILING_DAYS):
    """Filings of the last `days` days with an alert item or form, newest first:
    [{"date", "form", "labels", "url"}], labels only for the important items."""
    found = []
    for row in (filings or {}).get("filings") or []:
        age = (today - date.fromisoformat(row["date"])).days
        if not 0 <= age <= days:
            continue
        base = str(row["form"]).removesuffix("/A")
        codes = [c for c in row.get("items") or [] if c in ALERT_ITEMS]
        if codes:
            labels = [ITEM_LABELS[c] for c in codes]
        elif base in ALERT_FORMS:
            labels = [FORM_LABELS[base]]
        else:
            continue
        found.append({"date": row["date"], "form": row["form"], "labels": labels,
                      "url": row["url"]})
    return found


def earnings_when(soon, today):
    """"in 5 days (14 Jan, confirmed)"."""
    day = date.fromisoformat(soon["date"])
    status = {True: ", confirmed", False: ", expected"}.get(soon["confirmed"], "")
    return f"{days_until(day, today)} ({short_date(day, today)}{status})"


def earnings_text(soon, today):
    """"Earnings in 5 days (14 Jan, confirmed)"."""
    return f"Earnings {earnings_when(soon, today)}"


def filing_text(filing, today):
    """"Private share sale (9 Dec)"."""
    day = short_date(date.fromisoformat(filing["date"]), today)
    return f"{'; '.join(filing['labels'])} ({day})"


def alert_text(actions, filings, today):
    """Short text for the Alerts column: "Earnings soon" (the date is in the Next event
    column) and the newest important filing."""
    parts = []
    if earnings_soon(actions, today):
        parts.append("Earnings soon")
    found = important_filings(filings, today)
    if found:
        more = f" +{len(found) - 1} more" if len(found) > 1 else ""
        parts.append(filing_text(found[0], today) + more)
    return " · ".join(parts)


def breached_rules(table):
    """"Revenue growth > 20%" for each rule of a rule check table that is breached."""
    return [format_rule({"metric": row["metric"], "operator": row["operator"],
                         "value": row["target"]})
            for row in table or [] if row["status"] == "breach"]


def ticker_alerts(review, actions, filings, purchased, today):
    """The alerts of one thesis: {"review", "soon", "filings", "purchased"}."""
    return {"review": bool(review), "soon": earnings_soon(actions, today),
            "filings": important_filings(filings, today), "purchased": bool(purchased)}


def alert_count(alerts):
    return alerts["review"] + bool(alerts["soon"]) + bool(alerts["filings"])


def review_order(items):
    """Tickers with at least one alert, most urgent first, from {ticker: ticker_alerts}.

    1. Needs review (rules no longer hold) before everything else.
    2. More kinds of alert (review, earnings soon, new filing) first.
    3. Purchased before considering.
    4. Nearer earnings date (within 30 days) first.
    5. Newer important filing first.
    6. Alphabetical, so the order never changes between runs."""
    def key(ticker):
        alerts = items[ticker]
        soon = alerts["soon"]["days"] if alerts["soon"] else EARNINGS_SOON_DAYS + 1
        newest = (-date.fromisoformat(alerts["filings"][0]["date"]).toordinal()
                  if alerts["filings"] else 0)
        return (not alerts["review"], -alert_count(alerts), not alerts["purchased"], soon,
                newest, ticker)
    return sorted((t for t, a in items.items() if alert_count(a)), key=key)
