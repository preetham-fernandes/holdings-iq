"""Live smoke test for the Gemini client (network, uses your key). Not collected by pytest.
Run manually from the repo root:
    python tests/live_smoke_gemini.py
Run it once with a key in .env and once with the key blank to see the graceful failure.
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

from src.llm.client import MODEL_NAME, call_gemini, gemini_key_present  # noqa: E402

print(f"Model: {MODEL_NAME}")
print(f"Key present: {gemini_key_present()}")
reply = call_gemini("Reply with the single word: OK")
print(f"Reply: {reply!r}" if reply is not None else "No reply (see the log line above).")