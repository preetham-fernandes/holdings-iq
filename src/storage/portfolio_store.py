"""Portfolio storage and holding rules.

CONTRACT: section 6 (Holding), section 7 (Storage), section 9 (functions).
Holding = {"ticker": str, "shares": float, "avg_cost": float}.
Failures return None (or False for bool functions) and are logged. Nothing raises.
"""
import json
import logging
import math
import os
import tempfile
from pathlib import Path

from src.validation.tickers import PROVIDER_FAILURES, check_ticker, normalise_ticker

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
DEMO_PATH = ROOT / "data" / "demo" / "demo_portfolio.json"
USER_DIR = ROOT / "data" / "user"
USER_PATH = USER_DIR / "portfolio.json"


def _positive_number(value):
    """float(value) if it is a real number greater than 0, else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) and number > 0 else None


def _clean_holding(holding):
    """Offline checks. Returns (clean Holding, None) or (None, error message)."""
    if not isinstance(holding, dict):
        return None, "A holding must contain ticker, shares and avg_cost."
    ticker = normalise_ticker(holding.get("ticker"))
    if ticker is None:
        return None, "Ticker is empty or is not a valid symbol format."
    shares = _positive_number(holding.get("shares"))
    if shares is None:
        return None, "Shares must be a number greater than 0."
    avg_cost = _positive_number(holding.get("avg_cost"))
    if avg_cost is None:
        return None, "Average cost must be a number greater than 0."
    return {"ticker": ticker, "shares": shares, "avg_cost": avg_cost}, None


def validate_holding(holding):
    """All business rules for a new holding (offline checks first, then the ticker).

    Returns (clean Holding, None) if valid, or (None, error message) if not.
    """
    clean, error = _clean_holding(holding)
    if error:
        logger.warning("Holding rejected: %s", error)
        return None, error
    check = check_ticker(clean["ticker"])
    if check.is_valid:
        return clean, None
    if check.status in PROVIDER_FAILURES:
        error = (f"Could not verify {clean['ticker']}. "
                 "Please check your internet connection and try again.")
    else:
        error = (f"{clean['ticker']} was not recognised as a US-listed stock "
                 "priced in USD. Please check the ticker.")
    logger.warning("Holding rejected: %s (%s)", error, check.status)
    return None, error


def _read_holdings(path):
    """Read and check a portfolio JSON file. List of Holding, or None on any problem."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        logger.error("Could not read portfolio file %s: %s", path, exc)
        return None
    if not isinstance(data, list):
        logger.error("Portfolio file %s must contain a JSON list.", path)
        return None
    holdings = []
    for item in data:
        clean, error = _clean_holding(item)
        if error:
            logger.error("Invalid holding in %s: %s", path, error)
            return None
        holdings.append(clean)
    return holdings


def _write_json_atomic(path, data):
    """Write to a temporary file in the same folder, then replace the target."""
    tmp_name = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Could not write %s: %s", path, exc)
        if tmp_name:
            try:
                os.remove(tmp_name)
            except OSError:
                pass
        return False


def initialize_portfolio():
    """First run: create data/user/ and copy the demo portfolio if no user file exists.

    Never overwrites an existing user file. Returns True if the user file is in place.
    """
    try:
        USER_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.error("Could not create %s: %s", USER_DIR, exc)
        return False
    if USER_PATH.exists():
        return True
    demo = _read_holdings(DEMO_PATH)
    if demo is None:
        return False
    return _write_json_atomic(USER_PATH, demo)


def load_portfolio():
    """Read-only. List of Holding, or None if the user file is missing or invalid."""
    return _read_holdings(USER_PATH)


def save_portfolio(holdings):
    """Validate (offline) and save the full list to the user file. True on success."""
    if not isinstance(holdings, list):
        logger.error("save_portfolio expects a list of holdings.")
        return False
    cleaned = []
    for holding in holdings:
        clean, error = _clean_holding(holding)
        if error:
            logger.error("Portfolio not saved: %s", error)
            return False
        cleaned.append(clean)
    return _write_json_atomic(USER_PATH, cleaned)


def add_holding(holding):
    """Merge a holding into the saved portfolio. Returns the new list; does not write.

    Same ticker: shares are summed and avg_cost is the weighted average.
    Returns None if the holding is invalid or the portfolio cannot be loaded.
    """
    new, error = validate_holding(holding)
    if error:
        return None
    current = load_portfolio()
    if current is None:
        return None
    merged = []
    found = False
    for old in current:
        if old["ticker"] == new["ticker"]:
            total = old["shares"] + new["shares"]
            cost = (old["shares"] * old["avg_cost"] + new["shares"] * new["avg_cost"]) / total
            merged.append({"ticker": old["ticker"], "shares": total, "avg_cost": cost})
            found = True
        else:
            merged.append(dict(old))
    if not found:
        merged.append(new)
    return merged


def reset_portfolio_to_demo():
    """Replace the user portfolio with the demo portfolio. The UI must confirm first."""
    demo = _read_holdings(DEMO_PATH)
    if demo is None:
        return False
    return _write_json_atomic(USER_PATH, demo)