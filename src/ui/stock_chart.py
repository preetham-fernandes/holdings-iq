"""Overview chart of the Stock page (CONTRACT section 13, Stock page and cards).

Rebased lines for the stock, its sector ETF and SPY, a relative-strength line (stock divided
by sector ETF) and a returns table. Each price history is cached once (1 hour) and the period
is cut from it by build_comparison, so changing the period downloads nothing. The sector
(7 days) is also read here, because the Stock page header and the News tab need it too.
"""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.sector_etfs import MARKET_BENCHMARK, sector_etf
from src.analysis.comparison import PERIODS, build_comparison, period_start
from src.data_sources.price import get_price
from src.data_sources.price_history import get_price_history
from src.data_sources.sector import get_sector
from src.ui import live_cache

HISTORY_SECONDS = 3600
PRICE_SECONDS = 3600
SECTOR_SECONDS = 7 * 24 * 3600
PERIOD_KEY = "stock_chart_period"
DEFAULT_PERIOD = "1Y"
COLOURS = {"stock": "#1f77b4", "sector": "#ff7f0e", "market": "#7f7f7f"}
CHART_CONFIG = {"displaylogo": False}


@st.cache_data(ttl=HISTORY_SECONDS, show_spinner="Loading price history...")
def _cached_history(symbol):
    return live_cache.require_live(get_price_history(symbol))

@st.cache_data(ttl=PRICE_SECONDS, show_spinner=False)
def _cached_price(ticker):
    return live_cache.require_live(get_price(ticker))

@st.cache_data(ttl=SECTOR_SECONDS, show_spinner=False)
def _cached_sector(ticker):
    return live_cache.require_live(get_sector(ticker))


def history_for(symbol):
    """Price history result of a stock or ETF, or None. A saved copy is used for 5 minutes."""
    return live_cache.live_or_kept(f"history:{symbol}", _cached_history, symbol)

def price_for(ticker):
    """Price result (the latest price), or None. A saved copy is used for 5 minutes."""
    return live_cache.live_or_kept(f"price:{ticker}", _cached_price, ticker)

def sector_for(ticker):
    """Sector result, or None. Used by the Stock page header and the News tab."""
    return live_cache.live_or_kept(f"sector:{ticker}", _cached_sector, ticker)


def refresh():
    """Forget cached prices, price histories and failed fetches (Refresh now). The sector is
    kept."""
    _cached_history.clear()
    _cached_price.clear()
    live_cache.forget()


def _percent(value):
    return f"{value:+.2%}"


def _points(value):
    return f"{value * 100:+.2f} pts"


def missing_notes(comparison, sector_name):
    """One sentence for each benchmark that is not in the chart."""
    ticker, symbols = comparison["ticker"], comparison["symbols"]
    notes = []
    if "sector" in comparison["missing"]:
        if symbols["sector"] is not None:
            notes.append(f"No usable price history for {symbols['sector']} (or too few dates in "
                         f"common with {ticker}), so the chart has no sector line.")
        elif sector_name:
            notes.append(f"{sector_name} has no sector ETF in HoldingsIQ, so the chart has no "
                         "sector line.")
        else:
            notes.append(f"The sector of {ticker} could not be loaded, so the chart has no "
                         "sector line.")
    if "market" in comparison["missing"]:
        notes.append(f"No usable price history for {symbols['market']} (or too few dates in "
                     f"common with {ticker}), so the chart has no market line.")
    return notes


def returns_frame(comparison):
    """Returns table: one row for the stock and one for each benchmark in the chart."""
    ticker, symbols = comparison["ticker"], comparison["symbols"]
    returns, missing = comparison["returns"], comparison["missing"]
    rows = [(f"{ticker} (stock)", _percent(returns["stock"]), "")]
    if "sector" not in missing:
        rows.append((f"{symbols['sector']} (sector ETF)", _percent(returns["sector"]),
                     _points(returns["vs_sector"])))
    if "market" not in missing:
        rows.append((f"{symbols['market']} (market)", _percent(returns["market"]),
                     _points(returns["vs_market"])))
    return pd.DataFrame(rows, columns=["", "Return", f"{ticker} minus this"])


def _line(figure, dates, values, name, colour, width=2):
    figure.add_trace(go.Scatter(x=dates, y=values, name=name, mode="lines",
                                line={"color": colour, "width": width},
                                hovertemplate="%{y:.2f}"))


def _layout(figure, title, height):
    figure.update_layout(height=height, margin={"l": 0, "r": 0, "t": 10, "b": 0},
                         hovermode="x unified", yaxis_title=title,
                         legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0})
    figure.add_hline(y=100, line_dash="dot", line_color="gray", opacity=0.5)
    return figure


def rebased_figure(comparison):
    """Stock, sector ETF and SPY, each starting at 100."""
    series, symbols = comparison["series"], comparison["symbols"]
    dates = [row["date"] for row in series]
    figure = go.Figure()
    _line(figure, dates, [r["stock"] for r in series], comparison["ticker"], COLOURS["stock"], 3)
    if "sector" not in comparison["missing"]:
        _line(figure, dates, [r["sector"] for r in series], symbols["sector"], COLOURS["sector"])
    if "market" not in comparison["missing"]:
        _line(figure, dates, [r["market"] for r in series], symbols["market"], COLOURS["market"])
    return _layout(figure, "Start of period = 100", 380)


def relative_figure(comparison):
    """Stock divided by its sector ETF, starting at 100, or None without a sector line."""
    if "sector" in comparison["missing"]:
        return None
    series = comparison["series"]
    figure = go.Figure()
    _line(figure, [r["date"] for r in series], [r["relative_to_sector"] for r in series],
          f"{comparison['ticker']} / {comparison['symbols']['sector']}", COLOURS["stock"])
    return _layout(figure, "Stock / sector ETF", 260)


def render_stock_chart(ticker):
    """The Overview chart for one ticker. Nothing raises; a missing price history is a message."""
    period = st.segmented_control("Period", PERIODS, default=DEFAULT_PERIOD, key=PERIOD_KEY,
                                  label_visibility="collapsed") or DEFAULT_PERIOD
    stock = history_for(ticker)
    if stock is None:
        st.warning(f"Could not get the price history of {ticker} right now. "
                   "Try 'Refresh now' in a few minutes.")
        return
    sector_result = sector_for(ticker)
    sector_name = sector_result["sector"] if sector_result else None
    symbol = sector_etf(sector_name) if sector_name else None
    sector = history_for(symbol) if symbol else None
    market = history_for(MARKET_BENCHMARK)
    comparison = build_comparison(ticker, period, stock, sector, market, symbol)
    if comparison is None:
        st.warning(f"Not enough price history for {ticker} to draw the {period} comparison.")
        return
    if comparison["data_mode"] == "fallback":
        st.warning("Yahoo Finance could not be reached, so this chart uses saved prices up to "
                   f"{comparison['as_of'][:10]}.")
    st.plotly_chart(rebased_figure(comparison), width="stretch", config=CHART_CONFIG)
    st.dataframe(returns_frame(comparison), hide_index=True, width="stretch")
    relative = relative_figure(comparison)
    if relative is not None:
        st.markdown("**Relative strength against the sector ETF**")
        st.plotly_chart(relative, width="stretch", config=CHART_CONFIG)
        st.caption("A rising line means the stock is doing better than its sector ETF.")
    for note in missing_notes(comparison, sector_name):
        st.caption(note)
    series = comparison["series"]
    start = period_start(date.fromisoformat(series[-1]["date"]), period).isoformat()
    if series[0]["date"] > start:
        st.caption(f"The shared history starts on {series[0]['date']}, so the {period} chart "
                   "shows what exists.")
    sector_note = (f" {symbol} is an ETF for the whole {sector_name} sector, not a narrow "
                   "industry." if "sector" not in comparison["missing"] else "")
    st.caption("Adjusted closes from Yahoo Finance (dividends and splits included), "
               f"{series[0]['date']} to {series[-1]['date']}. The lines use only the dates they "
               f"all share.{sector_note}")