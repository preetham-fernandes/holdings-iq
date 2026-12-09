"""Annual EPS from the latest 10-K on SEC EDGAR (edgartools).

Used by get_fundamentals for eps_growth. Returns None on any problem, so the caller can
fall back to yfinance. SEC asks for a name and email in every request: set
EDGAR_IDENTITY in .env (see .env.example). No network calls at import time.
"""
import logging
import os
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from src.analysis.metric_calcs import ANNUAL_DAYS, number, pick_eps_pair

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
EPS_CONCEPTS = {"EarningsPerShareDiluted": "diluted", "EarningsPerShareBasic": "basic"}
# Annual EPS only changes with a new 10-K, so a found result is kept for 24 hours in memory.
# Lookups that found nothing are not kept and are tried again next time.
EPS_CACHE_SECONDS = 24 * 3600
_eps_cache = {}   # ticker -> (time.monotonic() when found, result)


def annual_eps_facts(facts):
    """Consolidated annual EPS facts from an edgartools facts DataFrame.

    Keeps EarningsPerShareDiluted / EarningsPerShareBasic only, drops facts split by a
    dimension (e.g. per share class) and periods that are not about one year long.
    Returns a list of {"kind", "end": date, "value": float}.
    """
    concept = facts["concept"].astype(str).str.split(r"[:_]", n=1, regex=True).str[-1]
    start = pd.to_datetime(facts["period_start"], errors="coerce")
    end = pd.to_datetime(facts["period_end"], errors="coerce")
    if "is_dimensioned" in facts.columns:
        dimensioned = facts["is_dimensioned"].fillna(False).astype(bool)
    else:
        dim_cols = [c for c in facts.columns if str(c).startswith("dim_")]
        dimensioned = facts[dim_cols].notna().any(axis=1) if dim_cols else False
    days = (end - start).dt.days
    keep = (concept.isin(list(EPS_CONCEPTS)) & ~dimensioned
            & days.between(*ANNUAL_DAYS))
    result = []
    for name, end_date, value in zip(concept[keep], end[keep], facts.loc[keep, "numeric_value"]):
        if number(value) is not None:
            result.append({"kind": EPS_CONCEPTS[name], "end": end_date.date(),
                           "value": number(value)})
    return result


def _edgar_identity():
    load_dotenv(ROOT / ".env")
    return (os.getenv("EDGAR_IDENTITY") or "").strip()


def _fetch_latest_10k_facts(ticker):
    """Network: facts DataFrame of the latest 10-K, or None. Kept separate so tests can mock it."""
    from edgar import Company, set_identity  # imported here: no work at module import

    identity = _edgar_identity()
    if not identity or "username@email.com" in identity:
        logger.warning("EDGAR_IDENTITY is not set in .env, so EPS comes from yfinance.")
        return None
    set_identity(identity)
    for symbol in dict.fromkeys((ticker, ticker.replace("-", "."))):  # SEC writes BRK.B
        try:
            filings = Company(symbol).get_filings(form="10-K", amendments=False)
            latest = filings.latest() if filings else None
            if latest is None:
                continue
            return latest.xbrl().facts.to_dataframe()
        except Exception as exc:  # edgartools raises many types; none may reach the UI
            logger.info("EDGAR lookup for %s failed: %s: %s", symbol, type(exc).__name__, exc)
    return None


def get_annual_eps(ticker):
    """{"kind", "eps", "eps_previous", "fiscal_year_end": date} from the latest 10-K, or None.
    A found result is reused for 24 hours (EPS_CACHE_SECONDS)."""
    cached = _eps_cache.get(ticker)
    if cached and time.monotonic() - cached[0] < EPS_CACHE_SECONDS:
        return dict(cached[1])
    try:
        facts = _fetch_latest_10k_facts(ticker)
        if facts is None or facts.empty:
            return None
        pair = pick_eps_pair(annual_eps_facts(facts))
    except Exception as exc:
        logger.warning("EDGAR EPS for %s failed: %s: %s", ticker, type(exc).__name__, exc)
        return None
    if pair is None:
        logger.info("No consolidated annual EPS for %s in its latest 10-K.", ticker)
        return None
    _eps_cache[ticker] = (time.monotonic(), pair)
    return dict(pair)


def _clear_eps_cache():
    """For tests."""
    _eps_cache.clear()
