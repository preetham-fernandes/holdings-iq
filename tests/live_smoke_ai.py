"""Live smoke test for the two Gemini features (network: Gemini, yfinance, SEC EDGAR).
Not collected by pytest. Needs GEMINI_API_KEY in .env. Run manually from the repo root:
    python tests/live_smoke_ai.py
It prints as it goes and also writes cache/ai_smoke.txt (UTF-8; cache/ is gitignored).

Part 1: thesis_to_rules on every demo thesis text plus a few tricky texts.
Part 2: explain_breach on every demo thesis whose rules are breached today, with the past
years and the company's events and filings, as the app sends them.
"""
import builtins
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
(ROOT / "cache").mkdir(exist_ok=True)
OUT = open(ROOT / "cache" / "ai_smoke.txt", "w", encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def print(*args, **kwargs):  # noqa: A001 - to the screen and to cache/ai_smoke.txt
    builtins.print(*args, **kwargs)
    builtins.print(*args, **kwargs, file=OUT, flush=True)


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s",
                    handlers=[logging.StreamHandler(sys.stdout), logging.StreamHandler(OUT)])
for noisy in ("yfinance", "edgar", "httpx", "httpx2", "httpxthrottlecache", "google_genai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

from src.analysis.event_calcs import today_utc  # noqa: E402
from src.analysis.rule_checker import check_rules  # noqa: E402
from src.analysis.rule_history import history_lines, history_table  # noqa: E402
from src.data_sources.company_filings import get_company_filings  # noqa: E402
from src.data_sources.events import get_corporate_actions  # noqa: E402
from src.data_sources.fundamentals import get_fundamentals  # noqa: E402
from src.llm.client import gemini_key_present  # noqa: E402
from src.llm.explain_breach import event_lines, explain_breach, facts  # noqa: E402
from src.llm.thesis_to_rules import thesis_to_rules  # noqa: E402
from src.validation.thesis_rules import format_rule  # noqa: E402

# Gemini's free tier allows 15 requests a minute: wait between calls so the smoke test
# measures the features, not the quota.
PAUSE_SECONDS = 4.5

if not gemini_key_present():
    raise SystemExit("Fill GEMINI_API_KEY in .env first.")

demo = json.loads((ROOT / "data" / "demo" / "demo_theses.json").read_text(encoding="utf-8"))
latest = {}
for record in demo:
    if record["ticker"] not in latest or record["version"] > latest[record["ticker"]]["version"]:
        latest[record["ticker"]] = record

TRICKY = [
    ("TEST", "I like the brand and the CEO. No numbers here."),
    ("TEST", "ROE of at least 0.15, debt below one times equity, EPS up by 7 percent."),
    ("TEST", "Sell if the P/E goes above 35x or net margin falls under 10%. FCF above $5bn."),
    ("TEST", "Revenue growth above 5% and revenue growth above 5%."),
    ("TEST", "Keeping debt under 20% of equity and ROE of at least 0.15. Dividend yield 3%."),
    ("TEST", "Growth over 10%, ROE at least 12%, P/E below 30, net margin at most 40%."),
]

print("=" * 90)
print("PART 1: thesis_to_rules")
for ticker, text in [(t, r["text"]) for t, r in latest.items()] + TRICKY:
    print("-" * 90)
    print(f"{ticker}: {text}")
    time.sleep(PAUSE_SECONDS)
    start = time.time()
    result = thesis_to_rules(text, ticker)
    print(f"  in {time.time() - start:.1f}s")
    if result is None:
        print("  None (Gemini failed or did not answer in JSON)")
        continue
    print("  rules:  ", [format_rule(r) for r in result["rules"]])
    print("  dropped:", result["dropped"])
    print("  ignored:", result["ignored"])
    print("  notes:  ", result["notes"])

print("=" * 90)
print("PART 2: explain_breach")
for ticker, record in latest.items():
    data = get_fundamentals(ticker)
    table = check_rules(record["rules"], data) if data else None
    if not table or not any(row["status"] == "breach" for row in table):
        print(f"{ticker}: nothing breached, skipped")
        continue
    print("-" * 90)
    history = history_lines(history_table(table, data))
    events = event_lines(get_corporate_actions(ticker), get_company_filings(ticker), today_utc())
    print(f"{ticker} FACTS SENT:\n"
          f"{facts(record, table, data.get('fiscal_year_end'), history, events)}")
    time.sleep(PAUSE_SECONDS)
    start = time.time()
    parts = explain_breach(record, table, data.get("fiscal_year_end"), history, events)
    print(f"  in {time.time() - start:.1f}s")
    if parts is None:
        print("  REPLY: None (failed, not the JSON asked for, or a number not in the facts)")
        continue
    for name, text in parts.items():
        print(f"  {name}: {text}")
