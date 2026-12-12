"""get_fundamentals(ticker): the six metrics from yfinance, with EPS from SEC EDGAR.

CONTRACT: section 4 (metrics), section 8 (Fundamentals result), section 2 (provenance).
Network access is kept in _fetch_yfinance and filings.get_annual_eps, so the calculations
can be tested offline. "history" holds the same metrics for up to 3 past fiscal years from
the same statements (no extra request), for the "If these rules had been in place" table. Failures return None and are logged. Nothing raises.
Not done yet: the fallback cache (CONTRACT section 3) is added in the next step.
"""
import logging
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from config.metrics import METRIC_NAMES
from src.analysis.metric_calcs import (
    growth, is_one_year_apart, is_same_period, iso_date, negative_equity_notes, number, ratio,
    total_debt, ttm_sum)
from src.data_sources.filings import get_annual_eps
from src.validation.tickers import normalise_ticker

logger = logging.getLogger(__name__)

# yfinance row names (pretty=True)
REVENUE_ROWS = ("Total Revenue", "Operating Revenue")  # Yahoo sometimes sends only the second
NET_INCOME = "Net Income Common Stockholders"
EQUITY = "Stockholders Equity"
CURRENT_DEBT = "Current Debt"
LONG_TERM_DEBT = "Long Term Debt"
REPORTED_TOTAL_DEBT = "Total Debt"
SHARES = "Ordinary Shares Number"
HISTORY_YEARS = 3   # past fiscal years shown under the rule check (Yahoo gives about 4 years)


def _fetch_yfinance(ticker):
    """Network: annual income, annual balance sheet, quarterly income, market cap."""
    stock = yf.Ticker(ticker)
    income = stock.get_income_stmt(pretty=True, freq="yearly")
    balance = stock.get_balance_sheet(pretty=True, freq="yearly")
    try:
        quarterly = stock.get_income_stmt(pretty=True, freq="quarterly")
    except Exception as exc:
        logger.info("Quarterly income for %s failed: %s", ticker, exc)
        quarterly = None
    try:
        market_cap = stock.fast_info["marketCap"]  # fast_info counts every share class
    except Exception as exc:
        logger.info("Market cap for %s failed: %s", ticker, exc)
        market_cap = None
    return income, balance, quarterly, market_cap


def _by_date(frame):
    """Statement with date columns (newest first); columns with no numbers are dropped."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return None
    frame = frame.dropna(axis=1, how="all")
    frame.columns = [pd.Timestamp(c).date() for c in frame.columns]
    return frame[sorted(frame.columns, reverse=True)]


def _value(frame, row, column):
    if frame is None or row is None or column is None or row not in frame.index or column not in frame.columns:
        return None
    return number(frame.at[row, column])


def _matching_column(frame, year_end):
    """Column of frame for the same fiscal year end (dates can differ by a few days)."""
    if frame is None or year_end is None:
        return None
    return next((c for c in frame.columns if is_same_period(c, year_end)), None)


def _revenue_row(ticker, income, latest):
    """First revenue row with a value for the latest year. Both years use the same row."""
    for row in REVENUE_ROWS:
        if _value(income, row, latest) is not None:
            if row != REVENUE_ROWS[0]:
                logger.info("Revenue fallback for %s: yfinance %s.", ticker, row)
            return row
    return None


def _eps_pair(ticker, income, balance, latest, previous):
    """(eps, eps_previous, fiscal_year_end, used_edgar). EDGAR first, yfinance fallback."""
    edgar = get_annual_eps(ticker)
    if edgar is not None and is_same_period(edgar["fiscal_year_end"], latest):
        return edgar["eps"], edgar["eps_previous"], edgar["fiscal_year_end"], True
    if edgar is not None:
        logger.info("EDGAR EPS for %s is for %s but yfinance has %s; using yfinance EPS.",
                    ticker, edgar["fiscal_year_end"], latest)
    logger.info("EPS fallback for %s: net income / year-end ordinary shares (yfinance).", ticker)
    eps_now = ratio(_value(income, NET_INCOME, latest),
                    _value(balance, SHARES, _matching_column(balance, latest)))
    eps_before = ratio(_value(income, NET_INCOME, previous),
                       _value(balance, SHARES, _matching_column(balance, previous)))
    return eps_now, eps_before, latest, False


def _ttm_net_income(ticker, quarterly):
    """Sum of the last 4 quarters' net income, or None unless all 4 are present."""
    quarterly = _by_date(quarterly)
    if quarterly is None or NET_INCOME not in quarterly.index:
        return None
    ttm = ttm_sum(list(quarterly.loc[NET_INCOME].iloc[:4]))
    if ttm is None:
        logger.info("Trailing P/E for %s: fewer than 4 complete quarters.", ticker)
    return ttm


def _why_missing(numerator, denominator):
    """Reason a ratio or growth is None. Each part is (description, value)."""
    missing = [name for name, value in (numerator, denominator) if value is None]
    if missing:
        return "Missing data: " + " and ".join(missing) + "."
    return f"{denominator[0].capitalize()} is zero."


def _calculate(ticker, income, balance, quarterly, market_cap):
    """(metrics, notes, fiscal_year_end, used_edgar), or None if no annual statements.

    notes says, per metric, why it is None or which fallback source was used."""
    income, balance = _by_date(income), _by_date(balance)
    if income is None or balance is None:
        logger.warning("No annual statements for %s from yfinance.", ticker)
        return None
    latest = income.columns[0]
    previous = income.columns[1] if len(income.columns) > 1 else None
    if previous is not None and not is_one_year_apart(latest, previous):
        previous = None  # growth needs year t and year t-1, not an older year
    year_end_balance = _matching_column(balance, latest)

    revenue_row = _revenue_row(ticker, income, latest)
    revenue = _value(income, revenue_row, latest)
    revenue_before = _value(income, revenue_row, previous)
    net_income = _value(income, NET_INCOME, latest)
    equity = _value(balance, EQUITY, year_end_balance)
    debt, used_total_debt = total_debt(
        _value(balance, CURRENT_DEBT, year_end_balance),
        _value(balance, LONG_TERM_DEBT, year_end_balance),
        _value(balance, REPORTED_TOTAL_DEBT, year_end_balance))
    if used_total_debt:
        logger.info("Debt fallback for %s: yfinance Total Debt (may include leases).", ticker)
    eps, eps_before, fiscal_year_end, used_edgar = _eps_pair(
        ticker, income, balance, latest, previous)
    ttm = _ttm_net_income(ticker, quarterly)

    # (numerator, denominator) for each metric; growth is numerator / denominator - 1
    parts = {
        "revenue_growth": (("revenue this year", revenue), ("revenue last year", revenue_before)),
        "eps_growth": (("EPS this year", eps), ("EPS last year", eps_before)),
        "net_margin": (("net income", net_income), ("revenue", revenue)),
        "roe": (("net income", net_income), ("shareholders' equity", equity)),
        "debt_to_equity": (("debt", debt), ("shareholders' equity", equity)),
        "trailing_pe": (("market cap", number(market_cap)),
                        ("net income for 4 complete quarters", ttm)),
    }
    metrics, notes = {}, {}
    for name, (top, bottom) in parts.items():
        compute = growth if name.endswith("_growth") else ratio
        metrics[name] = compute(top[1], bottom[1])
        if metrics[name] is None:
            notes[name] = _why_missing(top, bottom)
    fallbacks = {
        "revenue_growth": revenue_row not in (None, REVENUE_ROWS[0]),
        "net_margin": revenue_row not in (None, REVENUE_ROWS[0]),
        "eps_growth": not used_edgar,
        "debt_to_equity": used_total_debt,
    }
    fallback_text = {
        "revenue_growth": "Revenue from Operating Revenue (Total Revenue missing).",
        "net_margin": "Revenue from Operating Revenue (Total Revenue missing).",
        "eps_growth": "EPS estimated as net income / year-end shares (no matching 10-K EPS).",
        "debt_to_equity": "Debt from Total Debt, which can include leases.",
    }
    for name, used in fallbacks.items():
        if used and name not in notes:
            notes[name] = fallback_text[name]
    for name, text in negative_equity_notes(net_income, equity).items():
        if metrics[name] is not None:   # the figure is kept; the note says how to read it
            notes[name] = f"{notes[name]} {text}" if name in notes else text
    return metrics, notes, fiscal_year_end, used_edgar


def _year_metrics(income, balance, year, previous):
    """(metrics, notes) of one past fiscal year from the annual statements (CONTRACT
    section 8, history). Same formulas as section 4, except EPS is net income / year-end
    ordinary shares (no 10-K lookup per year) and P/E is None (no past market cap). notes
    only says when shareholders' equity was negative."""
    revenue_row = next((row for row in REVENUE_ROWS if _value(income, row, year) is not None),
                       None)
    balance_now = _matching_column(balance, year)
    balance_before = _matching_column(balance, previous)
    net_income = _value(income, NET_INCOME, year)
    revenue = _value(income, revenue_row, year)
    equity = _value(balance, EQUITY, balance_now)
    debt, _ = total_debt(_value(balance, CURRENT_DEBT, balance_now),
                         _value(balance, LONG_TERM_DEBT, balance_now),
                         _value(balance, REPORTED_TOTAL_DEBT, balance_now))
    metrics = {
        "revenue_growth": growth(revenue, _value(income, revenue_row, previous)),
        "eps_growth": growth(ratio(net_income, _value(balance, SHARES, balance_now)),
                             ratio(_value(income, NET_INCOME, previous),
                                   _value(balance, SHARES, balance_before))),
        "net_margin": ratio(net_income, revenue),
        "roe": ratio(net_income, equity),
        "debt_to_equity": ratio(debt, equity),
        "trailing_pe": None,
    }
    notes = {name: text for name, text in negative_equity_notes(net_income, equity).items()
             if metrics[name] is not None}
    return metrics, notes


def _history(income, balance):
    """Past fiscal years, newest first: [{"fiscal_year_end": "YYYY-MM-DD", "metrics",
    "notes"}].
    Up to HISTORY_YEARS years before the latest one. Growth needs the year before; when it
    is missing (the oldest year) growth is None."""
    income, balance = _by_date(income), _by_date(balance)
    if income is None or balance is None:
        return []
    years = list(income.columns)
    history = []
    for position, year in enumerate(years[1:HISTORY_YEARS + 1], start=1):
        previous = years[position + 1] if position + 1 < len(years) else None
        if previous is not None and not is_one_year_apart(year, previous):
            previous = None
        metrics, notes = _year_metrics(income, balance, year, previous)
        history.append({"fiscal_year_end": iso_date(year),
                        "metrics": {name: metrics[name] for name in METRIC_NAMES},
                        "notes": notes})
    return history


def get_fundamentals(ticker):
    """Fundamentals result (CONTRACT section 8) or None. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        logger.warning("get_fundamentals: %r is not a valid ticker format.", ticker)
        return None
    try:
        statements = _fetch_yfinance(symbol)
        calculated = _calculate(symbol, *statements)
    except Exception as exc:
        logger.warning("get_fundamentals for %s failed: %s: %s", symbol, type(exc).__name__, exc)
        return None
    if calculated is None:
        return None
    try:
        history = _history(statements[0], statements[1])
    except Exception as exc:   # the past years are extra: never lose the latest figures
        logger.info("History for %s failed: %s: %s", symbol, type(exc).__name__, exc)
        history = []
    metrics, notes, fiscal_year_end, used_edgar = calculated
    return {
        "ticker": symbol,
        "metrics": {name: metrics.get(name) for name in METRIC_NAMES},
        "notes": {name: notes[name] for name in METRIC_NAMES if name in notes},
        "fiscal_year_end": iso_date(fiscal_year_end) if fiscal_year_end else None,
        "history": history,
        "source": "yfinance + SEC EDGAR" if used_edgar else "yfinance",
        "data_mode": "live",
        "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
