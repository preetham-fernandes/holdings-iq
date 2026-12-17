"""Gemini client (Person B). The SDK, model and timeout are defined only here.

Failures return None and are logged. Nothing raises. The key is never logged or shown.
When Gemini is busy (503 "high demand") or the free-tier limit is hit (429), the call is
tried once more after a short wait. last_failure() then tells the page whether to say
"busy, try again in a minute" or "could not reach Gemini".
"""
import logging
import os
import threading
import time
from pathlib import Path

from dotenv import dotenv_values
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"
KEY_NAME = "GEMINI_API_KEY"
MODEL_NAME = "gemini-3.5-flash-lite"
TIMEOUT_SECONDS = 30
BUSY_CODES = (429, 503)        # rate limit, model overloaded: worth one more try
RETRY_WAIT_SECONDS = 2
BUSY, FAILED = "busy", "failed"
_last = threading.local()      # one Streamlit session runs in one thread


def _get_key():
    """The key from .env (read fresh each time), else the environment, else None."""
    key = dotenv_values(ENV_PATH).get(KEY_NAME) or os.environ.get(KEY_NAME) or ""
    key = key.strip().strip("\"'").strip()
    return key or None


def gemini_key_present():
    """True if a non-empty key is configured. Offline; does not check that it is valid."""
    return _get_key() is not None


def _config(system, json_output, temperature):
    """Generation settings, or None to call Gemini with its defaults (as before)."""
    if system is None and not json_output and temperature is None:
        return None
    return types.GenerateContentConfig(
        system_instruction=system, temperature=temperature,
        response_mime_type="application/json" if json_output else None)


def last_failure():
    """Why the last call_gemini in this session returned None: BUSY (503 or 429, still
    failing after one retry), FAILED (anything else), or None if it returned text."""
    return getattr(_last, "failure", None)


def forget_failure():
    """Clear last_failure() before a feature that may or may not call Gemini."""
    _last.failure = None


def is_busy(exc):
    """True for Gemini's 503 (high demand) and 429 (rate limit) errors."""
    code = getattr(exc, "code", None)
    if code in BUSY_CODES:
        return True
    text = str(exc)
    return any(word in text for word in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"))


def _generate(key, prompt, system, json_output, temperature):
    """One request to Gemini; returns the reply text (may be empty). Raises on failure."""
    options = types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000)
    with genai.Client(api_key=key, http_options=options) as client:
        config = _config(system, json_output, temperature)
        if config is None:
            response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        else:
            response = client.models.generate_content(model=MODEL_NAME, contents=prompt,
                                                      config=config)
    return response.text


def call_gemini(prompt, system=None, json_output=False, temperature=None):
    """Send one prompt to Gemini. Returns the reply text, or None on any failure.

    Optional: system (the system message: fixed instructions kept apart from the prompt),
    json_output (ask for a JSON reply) and temperature (0 for repeatable answers).
    Without them the call is exactly as before. A busy error is retried once."""
    _last.failure = FAILED
    key = _get_key()
    if key is None:
        logger.error("Gemini call skipped: %s is not set in .env.", KEY_NAME)
        return None
    if not isinstance(prompt, str) or not prompt.strip():
        logger.error("Gemini call skipped: the prompt is empty.")
        return None
    for attempt in (1, 2):
        try:
            text = _generate(key, prompt, system, json_output, temperature)
            break
        except Exception as exc:
            busy = is_busy(exc)
            logger.error("Gemini call failed (%s, attempt %d): %s", type(exc).__name__,
                         attempt, str(exc).replace(key, "***"))
            if busy and attempt == 1:
                time.sleep(RETRY_WAIT_SECONDS)
                continue
            _last.failure = BUSY if busy else FAILED
            return None
    if not text or not text.strip():
        logger.error("Gemini returned no text.")
        return None
    _last.failure = None
    return text.strip()