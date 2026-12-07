"""Shared JSON file helpers for the storage modules (portfolio and theses).

Failures return None (read) or False (write) and are logged. Nothing raises.
"""
import json
import logging
import os
import tempfile

logger = logging.getLogger(__name__)


def read_json(path):
    """Parsed JSON content of the file, or None if it cannot be read or parsed."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        logger.error("Could not read %s: %s", path, exc)
        return None


def write_json_atomic(path, data):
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
