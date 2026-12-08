"""Gemini client (Person B). The SDK, model and timeout are defined only here.

Failures return None and are logged. Nothing raises. The key is never logged or shown.
"""
import logging
import os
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


def _get_key():
    """The key from .env (read fresh each time), else the environment, else None."""
    key = dotenv_values(ENV_PATH).get(KEY_NAME) or os.environ.get(KEY_NAME) or ""
    key = key.strip().strip("\"'").strip()
    return key or None


def gemini_key_present():
    """True if a non-empty key is configured. Offline; does not check that it is valid."""
    return _get_key() is not None


def call_gemini(prompt):
    """Send one prompt to Gemini. Returns the reply text, or None on any failure."""
    key = _get_key()
    if key is None:
        logger.error("Gemini call skipped: %s is not set in .env.", KEY_NAME)
        return None
    if not isinstance(prompt, str) or not prompt.strip():
        logger.error("Gemini call skipped: the prompt is empty.")
        return None
    try:
        options = types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000)
        with genai.Client(api_key=key, http_options=options) as client:
            response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        text = response.text
    except Exception as exc:
        logger.error("Gemini call failed (%s): %s",
                     type(exc).__name__, str(exc).replace(key, "***"))
        return None
    if not text or not text.strip():
        logger.error("Gemini returned no text.")
        return None
    return text.strip()