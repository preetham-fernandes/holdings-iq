"""Period slicing and the stock vs sector ETF vs SPY comparison (CONTRACT section 8).

Pure functions: no network, no Streamlit. They work on Price history results that the
caller has already fetched (get_price_history), so the UI can cache each history once and
change the period without downloading anything again.
"""
import calendar
import logging
from datetime import date, datetime

from config.sector_etfs import MARKET_BENCHMARK

logger = logging.getLogger(__name__)

PERIODS = ["1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y"]
MONTHS = {"1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60}


def _months_back(day, months):
    """The date `months` calendar months before `day` (day cut to the month's last day)."""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def period_start(last_day, period):
    """Date the period starts from, counted back from the last close. YTD starts from the
    last close of the previous year, so the first day of the year is part of the return."""
    if period == "YTD":
        return date(last_day.year - 1, 12, 31)
    return _months_back(last_day, MONTHS[period])


def slice_period(closes, period):
    """Closes of one period, oldest first. The first close is the last one on or before the
    period start (so the return covers the whole period); when the history is shorter than
    the period, what exists is returned. [] for an empty list or an unknown period."""
    if not closes or period not in PERIODS:
        if closes:
            logger.warning("slice_period: unknown period %r", period)
        return []
    start = period_start(date.fromisoformat(closes[-1]["date"]), period).isoformat()
    first = 0
    for number, row in enumerate(closes):
        if row["date"] <= start:
            first = number
        else:
            break
    return list(closes[first:])


def rebase(values):
    """Values scaled so the first one is 100, or None when the first is not positive."""
    if not values or values[0] is None or values[0] <= 0:
        return None
    return [value / values[0] * 100 for value in values]


def _oldest(timestamps):
    """The oldest of several ISO timestamps (compared as datetimes when they parse)."""
    try:
        return min(timestamps, key=lambda t: datetime.fromisoformat(t))
    except ValueError:
        return min(timestamps)


def _usable(history):
    return bool(history and history.get("closes"))


def build_comparison(ticker, period, stock, sector, market, sector_symbol=None):
    """Comparison result (section 8) from three Price history results, or None.

    stock, sector, market: Price history results or None. sector_symbol: the sector ETF from
    config/sector_etfs.py, or None when the sector has no ETF. A benchmark that is missing,
    has no usable history or shares fewer than 2 dates with the others is left out: its
    values are None and its name is in `missing`. None only when the stock history fails."""
    if period not in PERIODS:
        logger.warning("build_comparison: unknown period %r", period)
        return None
    if not _usable(stock):
        logger.warning("build_comparison: no price history for %s", ticker)
        return None
    prices = {"stock": {r["date"]: r["close"] for r in stock["closes"]}}
    used, missing = [stock], []
    common = sorted(prices["stock"])
    for name, history in (("sector", sector), ("market", market)):
        if not _usable(history):
            missing.append(name)
            continue
        by_date = {r["date"]: r["close"] for r in history["closes"]}
        shared = [d for d in common if d in by_date]
        if len(shared) < 2:
            missing.append(name)
            continue
        prices[name], common = by_date, shared
        used.append(history)
    rows = slice_period([{"date": d, "close": prices["stock"][d]} for d in common], period)
    if len(rows) < 2:
        logger.warning("build_comparison: fewer than 2 dates for %s", ticker)
        return None
    dates = [r["date"] for r in rows]
    lines = {}
    for name in list(prices):
        scaled = rebase([prices[name][d] for d in dates])
        if scaled is None:
            if name == "stock":
                logger.warning("build_comparison: %s has no positive first price", ticker)
                return None
            missing.append(name)
            continue
        lines[name] = scaled
    series = []
    for number, day in enumerate(dates):
        row = {"date": day, "stock": lines["stock"][number], "sector": None, "market": None,
               "relative_to_sector": None}
        for name in ("sector", "market"):
            if name in lines:
                row[name] = lines[name][number]
        if row["sector"]:
            row["relative_to_sector"] = row["stock"] / row["sector"] * 100
        series.append(row)
    returns = {name: (lines[name][-1] / 100 - 1) if name in lines else None
               for name in ("stock", "sector", "market")}
    for name in ("sector", "market"):
        returns["vs_" + name] = (None if returns[name] is None
                                 else returns["stock"] - returns[name])
    return {"ticker": ticker, "period": period,
            "symbols": {"sector": sector_symbol, "market": MARKET_BENCHMARK},
            "series": series, "returns": returns, "missing": sorted(set(missing)),
            "source": "yfinance",
            "data_mode": ("live" if all(h.get("data_mode") == "live" for h in used)
                          else "fallback"),
            "as_of": _oldest([h["as_of"] for h in used])}