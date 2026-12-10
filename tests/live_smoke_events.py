"""Live smoke test for get_corporate_actions and get_company_filings (network: yfinance and
SEC EDGAR). Not collected by pytest. Needs EDGAR_IDENTITY in .env. Run manually from the
repo root:
    python tests/live_smoke_events.py
It prints as it goes and also writes cache/events_smoke.txt (UTF-8; cache/ is gitignored),
so there is no need to redirect the output (PowerShell redirection garbles "…").
Compare with the 10 Dec probes: AAPL earnings 28 Jan 2027 expected, JPM 14 Jan confirmed,
KO dividend paid 15 Dec, RIVN private share sale (3.02) on 9 Dec, RDDT and XOM buybacks.
"""
import builtins
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
(ROOT / "cache").mkdir(exist_ok=True)
OUT = open(ROOT / "cache" / "events_smoke.txt", "w", encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def print(*args, **kwargs):  # noqa: A001 - to the screen and to cache/events_smoke.txt
    builtins.print(*args, **kwargs)
    builtins.print(*args, **kwargs, file=OUT, flush=True)


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s",
                    handlers=[logging.StreamHandler(sys.stdout), logging.StreamHandler(OUT)])
for noisy in ("yfinance", "edgar", "httpx", "httpxthrottlecache"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

from src.analysis.event_calcs import next_event, today_utc  # noqa: E402
from src.data_sources.company_filings import get_company_filings  # noqa: E402
from src.data_sources.events import get_corporate_actions  # noqa: E402

TICKERS = ["AAPL", "MSFT", "JPM", "KO", "XOM", "BRK-B", "RIVN", "RDDT", "NVDA"]

for ticker in TICKERS:
    print("=" * 90)
    start = time.time()
    actions = get_corporate_actions(ticker)
    print(f"{ticker} corporate actions in {time.time() - start:.1f}s")
    if actions is None:
        print("  None")
    else:
        earnings = actions["earnings"] or {}
        print("  upcoming:", earnings.get("upcoming"))
        print("  last 2 reported:", (earnings.get("history") or [])[:2])
        print("  dividend:", actions["dividend"])
        print("  split:", actions["split"])
        print("  NEXT EVENT:", next_event(actions, today_utc()))
    start = time.time()
    filings = get_company_filings(ticker)
    print(f"{ticker} filings in {time.time() - start:.1f}s")
    if filings is None:
        print("  None")
        continue
    for f in filings["filings"]:
        print(f"  {f['date']} {f['form']:<8} {'; '.join(f['labels'])}")
    print("  BUYBACK:", filings["buyback"])

print("=" * 90)
print("Unknown tickers:", get_corporate_actions("ZZZZZ"), get_company_filings("ZZZZZ"))
