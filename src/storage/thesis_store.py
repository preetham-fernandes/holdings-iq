"""Thesis storage, versions and validation.

CONTRACT: section 6 (Thesis record), 6a (Thesis validity), 7 (Storage), 9 (functions).
Thesis record = {"ticker", "version", "status", "text", "rules", "created"}.
The user file holds every version of every thesis. Built the same way as portfolio_store:
the demo file is copied on first run and edits are saved to the user file.
Failures return None (or False for bool functions) and are logged. Nothing raises.
"""
import logging
from datetime import datetime, timezone
from pathlib import Path

from config.metrics import METRICS
from src.storage.json_io import read_json, write_json_atomic
from src.storage.portfolio_store import load_portfolio
from src.validation.thesis_rules import (
    clean_rule, clean_status, clean_text, find_contradiction, rule_warnings)
from src.validation.tickers import PROVIDER_FAILURES, check_ticker, normalise_ticker

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
DEMO_PATH = ROOT / "data" / "demo" / "demo_theses.json"
USER_DIR = ROOT / "data" / "user"
USER_PATH = USER_DIR / "theses.json"


def _clean_draft(draft):
    """Offline checks of {ticker, status, text, rules}. (clean draft, None) or (None, error)."""
    if not isinstance(draft, dict):
        return None, "A thesis must contain ticker, status, text and rules."
    ticker = normalise_ticker(draft.get("ticker"))
    if ticker is None:
        return None, "Ticker is empty or is not a valid symbol format."
    status = clean_status(draft.get("status"))
    if status is None:
        return None, 'Status must be "purchased" or "considering".'
    text = clean_text(draft.get("text"))
    if text is None:
        return None, "Thesis text cannot be empty."
    if not isinstance(draft.get("rules"), list):
        return None, "Rules must be a list (it can be empty)."
    rules = []
    for number, rule in enumerate(draft["rules"], start=1):
        clean, error = clean_rule(rule)
        if error:
            return None, f"Rule {number}: {error}"
        rules.append(clean)
    metric = find_contradiction(rules)
    if metric:
        return None, (f"The rules on {METRICS[metric]['label']} contradict each other: "
                      "no value can meet all of them.")
    return {"ticker": ticker, "status": status, "text": text, "rules": rules}, None


def status_mismatch(ticker, status, held):
    """Message with a fix if the chosen status does not match the Portfolio page, else None."""
    if status == "purchased" and ticker not in held:
        return (f"{ticker} is marked as purchased but isn't on your Portfolio page. "
                "Add it on the Portfolio page, or change the status to considering.")
    if status == "considering" and ticker in held:
        return (f"{ticker} is on your Portfolio page but marked as considering. "
                "If you bought it, change the status to purchased.")
    return None


def _status_warnings(draft, held):
    message = status_mismatch(draft["ticker"], draft["status"], held)
    return [message] if message else []


def validate_thesis(draft):
    """All validity rules for a thesis draft (offline checks first, then the ticker).

    Returns (clean draft, list of warnings) if it can be saved, or (None, error message).
    """
    clean, error = _clean_draft(draft)
    if error:
        logger.warning("Thesis rejected: %s", error)
        return None, error
    holdings = load_portfolio()
    held = {h["ticker"] for h in holdings} if holdings else set()
    if clean["ticker"] not in held:
        check = check_ticker(clean["ticker"])
        if not check.is_valid:
            if check.status in PROVIDER_FAILURES:
                error = (f"Could not verify {clean['ticker']}. "
                         "Please check your internet connection and try again.")
            else:
                error = (f"{clean['ticker']} was not recognised as a US-listed stock "
                         "priced in USD. Please check the ticker.")
            logger.warning("Thesis rejected: %s (%s)", error, check.status)
            return None, error
    warnings = rule_warnings(clean["rules"])
    if holdings is not None:
        warnings += _status_warnings(clean, held)
    return clean, warnings


def _is_aware_timestamp(value):
    """True if value is an ISO datetime string that includes a UTC offset."""
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def _clean_record(record):
    """Checks of one stored Thesis record. (clean record, None) or (None, error)."""
    clean, error = _clean_draft(record)
    if error:
        return None, error
    version = record.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        return None, f"{clean['ticker']}: version must be a whole number from 1."
    if not _is_aware_timestamp(record.get("created")):
        return None, f"{clean['ticker']}: created must be an ISO datetime with a UTC offset."
    return {"ticker": clean["ticker"], "version": version, "status": clean["status"],
            "text": clean["text"], "rules": clean["rules"], "created": record["created"]}, None


def _versions_are_consecutive(records):
    """True if each ticker's versions are exactly 1, 2, ..., n."""
    versions = {}
    for record in records:
        versions.setdefault(record["ticker"], []).append(record["version"])
    return all(sorted(v) == list(range(1, len(v) + 1)) for v in versions.values())


def _read_theses(path):
    """Read and check a theses JSON file. List of Thesis record, or None on any problem."""
    data = read_json(path)
    if data is None:
        return None
    if not isinstance(data, list):
        logger.error("Theses file %s must contain a JSON list.", path)
        return None
    records = []
    for item in data:
        clean, error = _clean_record(item)
        if error:
            logger.error("Invalid thesis in %s: %s", path, error)
            return None
        records.append(clean)
    if not _versions_are_consecutive(records):
        logger.error("Theses file %s has missing or repeated version numbers.", path)
        return None
    return records


def initialize_theses():
    """First run: copy the demo theses if no user file exists. Never overwrites.

    Returns True if the user file is in place.
    """
    try:
        USER_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.error("Could not create %s: %s", USER_DIR, exc)
        return False
    if USER_PATH.exists():
        return True
    demo = _read_theses(DEMO_PATH)
    if demo is None:
        return False
    return write_json_atomic(USER_PATH, demo)


def load_theses():
    """Read-only. Every version of every thesis, or None if the user file is missing or invalid."""
    return _read_theses(USER_PATH)


def _latest(records, ticker):
    versions = [r for r in records if r["ticker"] == ticker]
    return max(versions, key=lambda r: r["version"]) if versions else None


def latest_by_ticker(records):
    """{ticker: latest version}, sorted by ticker."""
    tickers = sorted({r["ticker"] for r in records or []})
    return {ticker: _latest(records, ticker) for ticker in tickers}


def get_latest_thesis(ticker):
    """Latest version of the ticker's thesis, or None if there is none or the file is unreadable."""
    ticker = normalise_ticker(ticker)
    records = load_theses()
    if ticker is None or records is None:
        return None
    return _latest(records, ticker)


def _rule_key(rule):
    return rule["metric"], rule["operator"], rule["value"]


def _same_content(record, draft):
    """No change: same status, same trimmed text, same rules in any order."""
    return (record["status"] == draft["status"] and record["text"] == draft["text"]
            and sorted(map(_rule_key, record["rules"])) == sorted(map(_rule_key, draft["rules"])))


def save_thesis(ticker, text, rules, status):
    """Validate (all contract checks) and save a new version.

    Returns the new Thesis record, the unchanged latest record if nothing changed, or None.
    """
    draft, result = validate_thesis(
        {"ticker": ticker, "text": text, "rules": rules, "status": status})
    if draft is None:
        logger.error("Thesis not saved: %s", result)
        return None
    records = load_theses()
    if records is None:
        return None
    latest = _latest(records, draft["ticker"])
    if latest is not None and _same_content(latest, draft):
        logger.info("No change to the %s thesis, so no new version.", draft["ticker"])
        return latest
    record = {"ticker": draft["ticker"], "version": latest["version"] + 1 if latest else 1,
              "status": draft["status"], "text": draft["text"], "rules": draft["rules"],
              "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if not write_json_atomic(USER_PATH, records + [record]):
        return None
    return record


def clear_theses():
    """Delete every thesis and every version. The UI must confirm first."""
    return write_json_atomic(USER_PATH, [])


def reset_theses_to_demo():
    """Replace the user theses with the demo theses. The UI must confirm first."""
    demo = _read_theses(DEMO_PATH)
    if demo is None:
        return False
    return write_json_atomic(USER_PATH, demo)
