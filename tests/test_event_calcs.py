"""Pure helpers for earnings, dividends, splits and SEC filings. No network."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.analysis.event_calcs import (
    buyback_sentence, dividend_summary, earnings_history, filing_labels, market_day,
    next_event, recent_split, split_ratio, upcoming_earnings, upcoming_events, utc_day, utc_time)

TODAY = date(2026, 12, 10)
NY = "America/New_York"
# Unix seconds seen in the 10 Dec probe (yfinance info)
AAPL_START = 1801170000      # 2027-01-28 21:00 UTC, after the close
JPM_START = 1799933400       # 2027-01-14 13:30 UTC, before the open
AAPL_EX_DIV = 1794441600     # 2026-11-12 00:00 UTC
AAPL_PAY = 1794787200        # 2026-11-16 00:00 UTC


def dates_frame(rows):
    """get_earnings_dates-like frame: rows of (day, estimate, reported, surprise %)."""
    index = pd.DatetimeIndex([pd.Timestamp(d, tz=NY) + pd.Timedelta(hours=16) for d, *_ in rows])
    return pd.DataFrame({"EPS Estimate": [r[1] for r in rows], "Reported EPS": [r[2] for r in rows],
                         "Surprise(%)": [r[3] for r in rows]}, index=index)


DATES = dates_frame([("2027-01-28", 2.67, np.nan, np.nan), ("2026-10-30", 1.77, 1.85, 4.52),
                     ("2026-07-31", 1.43, 1.57, 9.79), ("2026-05-01", 1.62, 1.65, -1.85)])


def actions_frame(dividends=(), splits=()):
    rows = {pd.Timestamp(d, tz=NY): (v, 0.0) for d, v in dividends}
    for d, v in splits:
        rows[pd.Timestamp(d, tz=NY)] = (rows.get(pd.Timestamp(d, tz=NY), (0.0, 0.0))[0], v)
    frame = pd.DataFrame(rows.values(), index=list(rows), columns=["Dividends", "Stock Splits"])
    return frame.sort_index()


# --- dates ---------------------------------------------------------------------

def test_earnings_moment_is_the_new_york_day():
    assert market_day(AAPL_START) == date(2027, 1, 28)
    assert market_day(1801191600) == date(2027, 1, 28)   # 03:00 UTC on the 29th is the 28th in NY
    assert utc_time(JPM_START) == "2027-01-14T13:30:00+00:00"


def test_dividend_date_keeps_its_utc_day():
    assert utc_day(AAPL_EX_DIV) == date(2026, 11, 12)    # in NY time this would be the 11th
    assert market_day(AAPL_EX_DIV) == date(2026, 11, 11)


@pytest.mark.parametrize("value", [None, True, "not a date", float("nan")])
def test_bad_dates_are_none(value):
    assert utc_day(value) is None and market_day(value) is None


# --- earnings ---------------------------------------------------------------------

def test_history_is_reported_quarters_newest_first_with_surprise_as_decimal():
    history = earnings_history(DATES)
    assert [h["date"] for h in history] == ["2026-10-30", "2026-07-31", "2026-05-01"]
    assert history[0] == {"date": "2026-10-30", "eps_estimate": 1.77, "eps_actual": 1.85,
                          "surprise": pytest.approx(0.0452)}
    assert history[2]["surprise"] == pytest.approx(-0.0185)


def test_history_keeps_the_last_8():
    rows = [(f"20{20 + i // 4}-{3 * (i % 4) + 1:02d}-15", 1.0, 1.1, 10.0) for i in range(12)]
    assert len(earnings_history(dates_frame(rows))) == 8


@pytest.mark.parametrize("frame", [None, pd.DataFrame()])
def test_history_of_nothing_is_empty(frame):
    assert earnings_history(frame) == []


@pytest.mark.parametrize("flag, confirmed", [(True, False), (False, True), (None, None)])
def test_upcoming_from_quote_info(flag, confirmed):
    info = {"earningsTimestampStart": AAPL_START, "earningsTimestampEnd": AAPL_START}
    if flag is not None:
        info["isEarningsDateEstimate"] = flag
    assert upcoming_earnings(info, DATES, TODAY) == {
        "date": "2027-01-28", "time": "2027-01-28T21:00:00+00:00", "confirmed": confirmed,
        "eps_estimate": 2.67}


def test_a_date_range_is_not_confirmed():
    info = {"earningsTimestampStart": AAPL_START, "earningsTimestampEnd": AAPL_START + 5 * 86400,
            "isEarningsDateEstimate": False}
    assert upcoming_earnings(info, DATES, TODAY)["confirmed"] is False


def test_past_info_date_falls_back_to_the_next_unreported_row():
    info = {"earningsTimestampStart": 1793653200}           # 2 Nov 2026: already reported
    assert upcoming_earnings(info, DATES, TODAY) == {
        "date": "2027-01-28", "time": None, "confirmed": None, "eps_estimate": 2.67}


def test_no_upcoming_date():
    assert upcoming_earnings({}, DATES.iloc[1:], TODAY) is None
    assert upcoming_earnings(None, None, TODAY) is None


# --- dividends and splits -----------------------------------------------------------

@pytest.mark.parametrize("amounts, change", [((0.26, 0.27), "raised"), ((0.27, 0.25), "cut"),
                                             ((0.26, 0.26), "same"), ((0.26,), None)])
def test_dividend_change(amounts, change):
    days = ["2026-08-11", "2026-11-12"][-len(amounts):]
    info = {"exDividendDate": AAPL_EX_DIV, "dividendDate": AAPL_PAY}
    result = dividend_summary(info, actions_frame(zip(days, amounts)), TODAY)
    assert result["change"] == change and result["amount"] == amounts[-1]
    assert result["ex_date"] == "2026-11-12" and result["pay_date"] == "2026-11-16"


def test_announced_future_ex_date_is_kept_with_the_last_amount():
    info = {"exDividendDate": 1802908800}                     # 18 Feb 2027
    result = dividend_summary(info, actions_frame([("2026-08-20", 0.91), ("2026-11-19", 0.98)]),
                              TODAY)
    assert result == {"amount": 0.98, "previous_amount": 0.91, "change": "raised",
                      "ex_date": "2027-02-18", "pay_date": None}


def test_no_dividend():
    assert dividend_summary({}, actions_frame(), TODAY) is None
    assert dividend_summary({"exDividendDate": 1600000000}, None, TODAY) is None   # 2020: stale


@pytest.mark.parametrize("value, text", [(10.0, "10-for-1"), (1.5, "1.5-for-1"),
                                         (0.25, "1-for-4"), (0, None), (None, None)])
def test_split_ratio(value, text):
    assert split_ratio(value) == text


def test_split_only_within_a_year():
    recent = actions_frame(splits=[("2026-06-10", 10.0)])
    old = actions_frame(splits=[("2024-06-10", 10.0)])
    assert recent_split(recent, TODAY) == {"date": "2026-06-10", "ratio": "10-for-1"}
    assert recent_split(old, TODAY) is None
    assert recent_split(actions_frame([("2026-11-12", 0.27)]), TODAY) is None


# --- next event ------------------------------------------------------------------

def actions_result(earnings_day=None, confirmed=None, ex=None, pay=None):
    upcoming = {"date": earnings_day, "confirmed": confirmed} if earnings_day else None
    return {"earnings": {"upcoming": upcoming, "history": []},
            "dividend": {"ex_date": ex, "pay_date": pay} if ex or pay else None}


def test_next_event_is_the_nearest_future_one():
    result = actions_result("2027-01-28", False, ex="2026-11-12", pay="2026-12-15")
    assert next_event(result, TODAY) == {"date": "2026-12-15",
                                         "text": "Dividend payment 15 Dec, in 5 days"}


@pytest.mark.parametrize("confirmed, tag", [(True, " (confirmed)"), (False, " (expected)"),
                                            (None, "")])
def test_next_earnings_text(confirmed, tag):
    event = next_event(actions_result("2027-01-14", confirmed), TODAY)
    assert event["text"] == f"Earnings 14 Jan 2027, in 35 days{tag}"


@pytest.mark.parametrize("day, words", [("2026-12-10", "today"), ("2026-12-11", "tomorrow")])
def test_today_and_tomorrow(day, words):
    assert next_event(actions_result(ex=day), TODAY)["text"].endswith(words)


def test_no_next_event():
    assert next_event(None, TODAY) is None
    assert next_event(actions_result(ex="2026-11-12", pay="2026-11-16"), TODAY) is None


# --- filings ----------------------------------------------------------------------

@pytest.mark.parametrize("form, items, labels", [
    ("8-K", "3.02,9.01", ["Private share sale"]),
    ("8-K", "2.02,5.02,5.03,5.07,9.01", ["Results announced", "Leadership or board change",
                                         "Bylaws or fiscal year changed", "Shareholder vote results"]),
    ("8-K", "9.01", ["Other company event"]),
    ("8-K", "", ["Other company event"]),
    ("8-K", "6.05", ["Other company event"]),
    ("8-K/A", "5.02", ["Leadership or board change (amended)"]),
    ("DEF 14A", "", ["Proxy filed: annual meeting coming"]),
    ("SC TO-I", None, ["Tender offer to buy back shares"]),
    ("XYZ", None, ["XYZ"]),
])
def test_filing_labels(form, items, labels):
    assert filing_labels(form, items) == labels


# Sentences shaped like the 10 Dec probe of real 8-K press releases
RDDT = ("Cash was $2.03 billion as of September 30, 2026. Share Repurchases • We repurchased "
        "approximately 670 thousand shares of our Class A common stock during the quarter for a "
        "total of $100 million at an average price per share of $149.25. Other news follows.")
AAPL_TABLE = ("Payments for dividends and dividend equivalents (15,721) (15,421) Repurchases of "
              "common stock (86,390) (90,711) Proceeds from issuance of term debt")


def test_buyback_sentence_found():
    assert buyback_sentence(RDDT) == (
        "We repurchased approximately 670 thousand shares of our Class A common stock during the "
        "quarter for a total of $100 million at an average price per share of $149.25.")


# From the 10 Dec live smoke test (exhibit 99 text of real 8-Ks)
MSFT = ("This share repurchase program commenced in November 2021 and was completed in April "
        "2025. We returned $10.7 billion to shareholders in the form of share repurchases and "
        "dividends.")
NVDA = ("\u201cDemand has never been greater.\u201d In September 2026, NVIDIA\u2019s Board of "
        "Directors approved an increase of $150 billion to the company\u2019s share repurchase "
        "authorization, without expiration.")
RDDT_RUN_ON = ("We repurchased approximately 670 thousand shares of our Class A common stock "
               "during the quarter for a total of $100 million at an average price per share of "
               "$149.81 Company Recognition")
XOM = ("Reached 44 consecutive years of increases in annual dividends per share, and announced "
       "2027 share repurchases of $20 billion4 Results Summary 3Q26 2Q26 Change Dollars in "
       "millions (except per share data) YTD")


XOM_LIVE = ("\uf0b7 Reached 44 consecutive years of increases in annual dividends per share, longer "
            "streak than 95% of S&P 500 companies, and announced 2027 share repurchases of $20 "
            "billion4 Results Summary 3Q26 2Q26 Change Dollars in millions (except per share "
            "data) YTD YTD Change vs 2026 Upstream earnings were strong. Next item.")
MSFT_LIVE = ("On September 16, 2024, our Board of Directors approved a share repurchase program "
             "authorizing up to $60.0 billion in share repurchases. In the quarter we returned "
             "$9.7 billion to shareholders in the form of share repurchases and dividends.")


def test_buyback_done_this_period_is_preferred_over_a_plan():
    assert buyback_sentence(MSFT_LIVE).startswith("In the quarter we returned $9.7 billion")
    plan_only = MSFT_LIVE.split(" In the quarter")[0]
    assert buyback_sentence(plan_only).startswith("On September 16, 2024")


def test_table_spill_is_cut_even_when_a_full_stop_comes_later():
    # 10 Dec smoke test: the XOM sentence ran on into the results table before any full stop
    assert buyback_sentence(XOM_LIVE) == (
        "Reached 44 consecutive years of increases in annual dividends per share, longer streak "
        "than 95% of S&P 500 companies, and announced 2027 share repurchases of $20 billion…")


MSFT_TABLE = ("We repurchased the following shares of common stock under the share repurchase "
              "programs: (In millions) Shares Amount Shares Amount Shares Amount Year Ended June "
              "30, 2026 2025 2024 First Quarter 11 $4,600 12 $3,500. Microsoft returned $10.7 "
              "billion to shareholders in the form of share repurchases and dividends.")


def test_withholding_footnote_is_skipped():
    # 10 Dec smoke test (v5): MSFT's footnote under the repurchase table was picked
    footnote = ("The above table excludes shares repurchased to settle employee tax withholding "
                "related to the vesting of stock awards of $5.6 billion, $5.4 billion, and $5.3 "
                "billion for fiscal years 2026, 2025, and 2024, respectively.")
    assert buyback_sentence(footnote) is None
    assert buyback_sentence(footnote + " " + RDDT).startswith("We repurchased approximately 670")


def test_table_introduction_is_skipped():
    # 10 Dec smoke test (v4): MSFT's sentence ran into its share repurchase table
    assert buyback_sentence(MSFT_TABLE).startswith("Microsoft returned $10.7 billion")
    assert buyback_sentence(MSFT_TABLE.split(" Microsoft")[0]) is None


def test_buyback_needs_an_amount():
    assert buyback_sentence(MSFT) == ("We returned $10.7 billion to shareholders in the form of "
                                      "share repurchases and dividends.")


def test_buyback_sentence_after_a_closing_quote():
    assert buyback_sentence(NVDA).startswith("In September 2026, NVIDIA")


@pytest.mark.parametrize("text, end", [
    (RDDT_RUN_ON, "average price per share of $149.81…"),
    (XOM, "announced 2027 share repurchases of $20 billion…")])
def test_run_on_sentence_is_cut_after_its_last_amount(text, end):
    assert buyback_sentence(text).endswith(end)


def test_buyback_table_lines_and_plain_mentions_are_skipped():
    assert buyback_sentence(AAPL_TABLE) is None
    assert buyback_sentence("Our repurchase policy is described in the 10-K.") is None
    assert buyback_sentence("The board approved a new repurchase program.") is None
    assert buyback_sentence("") is None and buyback_sentence(None) is None


def test_long_buyback_sentence_is_cut_around_the_buyback_words():
    text = "Reached " + "very long words " * 40 + "and announced 2027 share repurchases of $20 billion " \
           + "Results Summary " * 30
    sentence = buyback_sentence(text)
    assert "announced 2027 share repurchases of $20 billion" in sentence
    assert len(sentence) <= 262 and sentence.startswith("…") and sentence.endswith("…")


def test_upcoming_events_soonest_first_and_past_dropped():
    # MSFT on 10 Dec (live smoke test): earnings 27 Jan, ex-dividend 18 Feb, paid 11 Mar
    result = actions_result("2027-01-27", False, ex="2027-02-18", pay="2027-03-11")
    assert [(e["kind"], e["date"]) for e in upcoming_events(result, TODAY)] == [
        ("earnings", "2027-01-27"), ("ex_dividend", "2027-02-18"),
        ("dividend_payment", "2027-03-11")]
    past_ex = actions_result(ex="2026-12-01", pay="2026-12-15")
    assert [e["kind"] for e in upcoming_events(past_ex, TODAY)] == ["dividend_payment"]
    assert upcoming_events(None, TODAY) == []
