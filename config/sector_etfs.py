"""Sector ETFs used as the industry benchmark of the stock page (CONTRACT section 9).

Keys are Yahoo's info["sector"] names. An ETF is a proxy for the whole sector, not for
a narrow industry. A sector that is not listed has no sector benchmark.
"""

SECTOR_ETFS = {
    "Technology": "XLK",
    "Financial Services": "XLF",
    "Energy": "XLE",
    "Healthcare": "XLV",
    "Consumer Cyclical": "XLY",
    "Consumer Defensive": "XLP",
    "Industrials": "XLI",
    "Basic Materials": "XLB",
    "Utilities": "XLU",
    "Real Estate": "XLRE",
    "Communication Services": "XLC",
}

MARKET_BENCHMARK = "SPY"


def sector_etf(sector):
    """ETF symbol for a sector name, or None."""
    return SECTOR_ETFS.get(sector)