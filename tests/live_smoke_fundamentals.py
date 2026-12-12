"""Live smoke test for get_fundamentals (network: yfinance and SEC EDGAR). Not collected by
pytest. Needs EDGAR_IDENTITY in .env. Run manually from the repo root:
    python tests/live_smoke_fundamentals.py
Compare eps_growth and trailing_pe with the 4 Dec probe (probe_output_3) printed alongside.
The past fiscal years ("history") are printed under each ticker; RIVN's should match the
11 Dec probe: revenue growth 167.43% (FY2023), 12.09% (FY2024); net margin -407.24% (FY2022).
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
for noisy in ("yfinance", "edgar", "httpx", "httpxthrottlecache"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

from src.data_sources.fundamentals import get_fundamentals  # noqa: E402

# From probe_output_3 (4 Dec 2026): EDGAR EPS growth (yfinance fallback for BRK-B), P/E option A
PROBE = {"AAPL": (0.2038, 38.24), "MSFT": (0.3160, 23.59), "JPM": (0.0137, 13.12),
         "KO": (0.2358, 28.02), "XOM": (-0.1454, 16.33), "BRK-B": (-0.2475, 16.01),
         "RIVN": (-0.3454, -6.24), "RDDT": (-1.7868, 19.14)}


def show(value, digits=4):
    return "None" if value is None else f"{value:.{digits}f}"


for ticker, (probe_eps, probe_pe) in PROBE.items():
    r = get_fundamentals(ticker)
    if r is None:
        print(f"{ticker:6} -> None")
        continue
    m = r["metrics"]
    print(f"{ticker:6} FY {r['fiscal_year_end']} | {r['source']:<20} | "
          + " ".join(f"{k}={show(v)}" for k, v in m.items()))
    print(f"{'':6} probe 4 Dec: eps_growth={probe_eps} trailing_pe={probe_pe}")
    for year in r["history"]:   # past years for "If these rules had been in place"
        print(f"{'':6} past FY {year['fiscal_year_end']} | "
              + " ".join(f"{k}={show(v)}" for k, v in year["metrics"].items()))
print(get_fundamentals("ZZZZZ"), get_fundamentals("not a ticker"))
