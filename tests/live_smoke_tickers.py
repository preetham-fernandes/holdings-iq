"""Live smoke test for ticker validation (network). Not collected by pytest. Run manually:
    python tests/live_smoke_tickers.py
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

from src.validation.tickers import check_ticker, validate_ticker  # noqa: E402

for t in ["AAPL", " msft ", "brk-b", "RDDT", "SPY", "BRK.B", "ZZZZZ", "ZZZZINVALID", "VOD.L", ""]:
    c = check_ticker(t)
    print(f"{t!r:>14} -> valid={validate_ticker(t)!s:5} status={c.status:<16} {c.detail}")
