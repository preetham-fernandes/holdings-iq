"""Fallback cache (CONTRACT sections 3 and 7): the last successful response per data type and
ticker, kept as one JSON file each in data/cache/.

save_fallback is called after every successful live fetch; load_fallback is used when a live
fetch fails and returns the saved response marked data_mode "fallback", with its original
as_of. Neither function raises.
"""
import json
import logging
import os
import re
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

FALLBACK_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"


def _path(data_type, key):
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(key))
    return FALLBACK_DIR / f"{data_type}_{safe}.json"


def save_fallback(data_type, key, result):
    """Save a successful result, replacing the previous one. True if it was written."""
    temp = None
    try:
        FALLBACK_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=FALLBACK_DIR,
                                         suffix=".tmp", delete=False) as handle:
            temp = handle.name
            json.dump(result, handle)
        os.replace(temp, _path(data_type, key))
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.warning("Could not save the %s fallback for %s: %s", data_type, key, exc)
        if temp and os.path.exists(temp):
            os.remove(temp)
        return False


def load_fallback(data_type, key):
    """The last saved result with data_mode "fallback", or None when there is none (or the
    file cannot be read)."""
    path = _path(data_type, key)
    if not path.exists():
        return None
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("Could not read the %s fallback for %s: %s", data_type, key, exc)
        return None
    if not isinstance(result, dict):
        logger.warning("The %s fallback for %s is not a result.", data_type, key)
        return None
    result["data_mode"] = "fallback"
    return result