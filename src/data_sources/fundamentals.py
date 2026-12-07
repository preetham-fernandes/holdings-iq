"""get_fundamentals(ticker): the six metrics from yfinance, with EPS from SEC EDGAR.

CONTRACT: section 4 (metrics), section 8 (Fundamentals result), section 2 (provenance).
Network access is kept in _fetch_yfinance and filings.get_annual_eps, so the calculations
can be tested offline. Failures return None and are logged. Nothing raises.
Not done yet: the fallback cache (CONTRACT section 3) is added in the next step.
"""
import logging
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from config.metrics import METRIC_NAMES
from src.analysis.metric_calcs import (
    growth, is_one_year_apart, is_same_period, iso_date, number, ratio, total_debt, ttm_sum)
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
    if frame is None:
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


def _eps_growth(ticker, income, balance, latest, previous):
    """(eps_growth, fiscal_year_end, used_edgar). EDGAR first, yfinance fallback."""
    edgar = get_annual_eps(ticker)
    if edgar is not None and is_same_period(edgar["fiscal_year_end"], latest):
        return growth(edgar["eps"], edgar["eps_previous"]), edgar["fiscal_year_end"], True
    if edgar is not None:
        logger.info("EDGAR EPS for %s is for %s but yfinance has %s; using yfinance EPS.",
                    ticker, edgar["fiscal_year_end"], latest)
    logger.info("EPS fallback for %s: net income / year-end ordinary shares (yfinance).", ticker)
    if previous is None:
        return None, latest, False
    eps_now = ratio(_value(income, NET_INCOME, latest),
                    _value(balance, SHARES, _matching_column(balance, latest)))
    eps_before = ratio(_value(income, NET_INCOME, previous),
                       _value(balance, SHARES, _matching_column(balance, previous)))
    return growth(eps_now, eps_before), latest, False


def _trailing_pe(ticker, quarterly, market_cap):
    """Market cap / sum of the last 4 quarters' net income. None unless all 4 are present."""
    quarterly = _by_date(quarterly)
    if quarterly is None or NET_INCOME not in quarterly.index:
        return None
    last_four = list(quarterly.loc[NET_INCOME].iloc[:4])
    ttm = ttm_sum(last_four)
    if ttm is None:
        logger.info("Trailing P/E for %s: fewer than 4 complete quarters.", ticker)
    return ratio(market_cap, ttm)


def _calculate(ticker, income, balance, quarterly, market_cap):
    """The six metrics and the fiscal year details, or None if no annual statements."""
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
    net_income = _value(income, NET_INCOME, latest)
    equity = _value(balance, EQUITY, year_end_balance)
    debt, used_total_debt = total_debt(
        _value(balance, CURRENT_DEBT, year_end_balance),
        _value(balance, LONG_TERM_DEBT, year_end_balance),
        _value(balance, REPORTED_TOTAL_DEBT, year_end_balance))
    if used_total_debt:
        logger.info("Debt fallback for %s: yfinance Total Debt (may include leases).", ticker)
    eps_growth, fiscal_year_end, used_edgar = _eps_growth(
        ticker, income, balance, latest, previous)

    metrics = {
        "revenue_growth": growth(_value(income, revenue_row, latest),
                                 _value(income, revenue_row, previous)),
        "eps_growth": eps_growth,
        "net_margin": ratio(net_income, _value(income, revenue_row, latest)),
        "roe": ratio(net_income, equity),
        "debt_to_equity": ratio(debt, equity),
        "trailing_pe": _trailing_pe(ticker, quarterly, market_cap),
    }
    return metrics, fiscal_year_end, used_edgar


def get_fundamentals(ticker):
    """Fundamentals result (CONTRACT section 8) or None. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        logger.warning("get_fundamentals: %r is not a valid ticker format.", ticker)
        return None
    try:
        calculated = _calculate(symbol, *_fetch_yfinance(symbol))
    except Exception as exc:
        logger.warning("get_fundamentals for %s failed: %s: %s", symbol, type(exc).__name__, exc)
        return None
    if calculated is None:
        return None
    metrics, fiscal_year_end, used_edgar = calculated
    return {
        "ticker": symbol,
        "metrics": {name: metrics.get(name) for name in METRIC_NAMES},
        "fiscal_year_end": iso_date(fiscal_year_end) if fiscal_year_end else None,
        "source": "yfinance + SEC EDGAR" if used_edgar else "yfinance",
        "data_mode": "live",
        "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
