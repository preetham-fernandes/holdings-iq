"""News tab of the Stock page (CONTRACT section 13, Stock page and cards).

Company news (Finnhub) and industry news (Marketaux) for one holding, each article with its
source, date and FinBERT label and score, and a sentiment summary per scope. Company news is
cached for 1 hour, industry news for 6 hours (Refresh now does not clear it, to save the
Marketaux daily limit). Headlines are scored once and the scores are kept on disk
(src/analysis/sentiment.py). News creates no alerts. Macro news belongs to the dashboard.
"""
import re
from datetime import datetime, timezone

import streamlit as st

from config.news import MAX_INDUSTRY_ARTICLES, MIN_SENTIMENT_ARTICLES, NEWS_LOOKBACK_DAYS
from src.data_sources.sentiment import add_sentiment, sentiment_summary
from src.data_sources.news import (
    finnhub_key_present, get_company_news, get_industry_news, marketaux_key_present)
from src.ui import live_cache
from src.ui.stock_chart import sector_for

COMPANY_SECONDS = 3600
INDUSTRY_SECONDS = 6 * 3600
BADGE_COLOURS = {"positive": "green", "negative": "red", "neutral": "gray"}
MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-!|$~<>:])")


@st.cache_data(ttl=COMPANY_SECONDS, show_spinner="Loading company news...")
def _cached_company(ticker):
    return live_cache.require_live(get_company_news(ticker))


@st.cache_data(ttl=INDUSTRY_SECONDS, show_spinner="Loading industry news...")
def _cached_industry(sector):
    return live_cache.require_live(get_industry_news(sector))


@st.cache_data(ttl=INDUSTRY_SECONDS, show_spinner="Reading the headlines with FinBERT "
               "(the first time this downloads the model)...")
def _cached_scores(articles):
    scored = add_sentiment(articles)
    if any(article["sentiment"] is None for article in scored):
        raise live_cache.NotLive(scored)   # not kept: scored again after 5 minutes
    return scored


def refresh():
    """Forget cached company news and failed fetches (Refresh now). Industry news is kept."""
    _cached_company.clear()
    live_cache.forget()


def _literal(text):
    """Text from a news source, shown as written ($ would start a formula in Streamlit)."""
    return MARKDOWN_SPECIAL.sub(r"\\\1", str(text))


def _link(url):
    return url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def _when(iso_time):
    moment = datetime.fromisoformat(iso_time).astimezone(timezone.utc)
    return f"{moment.day} {moment:%b} {moment.year}, {moment:%H:%M} UTC"


def sentiment_badge(sentiment):
    """Badge text for one article: the label and the score with 2 decimals."""
    if not sentiment:
        return ":gray-badge[Not scored]"
    colour = BADGE_COLOURS.get(sentiment["label"], "gray")
    return f":{colour}-badge[{sentiment['label'].capitalize()} {sentiment['score']:+.2f}]"


def summary_text(summary):
    """The Sentiment summary of one scope in words."""
    if summary["score"] is None:
        return (f"Sentiment average: not enough scored headlines ({summary['count']}; "
                f"at least {MIN_SENTIMENT_ARTICLES} needed).")
    return (f"Sentiment average: **{summary['score']:+.2f}** from {summary['count']} "
            "headlines (-1 is negative, +1 is positive).")


def _scored(scope, news):
    articles = news["articles"]
    if not articles:
        return []
    marker = f"score:{scope}:{news['key']}:{news['as_of']}"
    return live_cache.live_or_kept(marker, _cached_scores, articles) or articles

def _company_news(ticker):
    """Company News result (articles without scores) from the cache or a fetch, or None."""
    return live_cache.live_or_kept(f"company:{ticker}", _cached_company, ticker)


def _industry_news(sector):
    """Industry News result (articles without scores) from the cache or a fetch, or None."""
    return live_cache.live_or_kept(f"industry:{sector}", _cached_industry, sector)


def _with_scores(scope, news):
    return None if news is None else {**news, "articles": _scored(scope, news)}


def company_news_for(ticker):
    """Company News result with sentiment, from the same caches as the News tab, or None
    (no key, failed fetch). Used by Explain with AI."""
    if not finnhub_key_present():
        return None
    return _with_scores("company", _company_news(ticker))


def industry_news_for(ticker):
    """Industry News result with sentiment for the sector of this ticker, from the same
    caches as the News tab, or None (no key, no sector, failed fetch)."""
    sector = sector_for(ticker) if marketaux_key_present() else None
    return _with_scores("industry", _industry_news(sector["sector"])) if sector else None

def _render_articles(scope, news, empty_text):
    if news["data_mode"] == "fallback":
        st.warning("Live news could not be loaded, so these are the saved articles "
                   f"(newest from {_when(news['as_of'])}).")
    if not news["articles"]:
        st.caption(empty_text)
        return
    articles = _scored(scope, news)
    st.markdown(summary_text(sentiment_summary(articles)))
    for article in articles:
        st.markdown(f"**[{_literal(article['title'])}]({_link(article['url'])})**  \n"
                    f":gray[{_literal(article['source'])} · {_when(article['published'])}] "
                    f"{sentiment_badge(article['sentiment'])}")


def _render_company(ticker):
    st.markdown(f"#### Company news · {ticker}")
    if not finnhub_key_present():
        st.info("Company news needs a Finnhub API key. Add FINNHUB_API_KEY to the .env file.")
        return
    news = live_cache.live_or_kept(f"company:{ticker}", _cached_company, ticker)
    if news is None:
        st.warning(f"Could not load company news for {ticker} right now. "
                   "Try 'Refresh now' in a few minutes.")
        return
    _render_articles("company", news,
                     f"No relevant news about {ticker} in the last {NEWS_LOOKBACK_DAYS} days.")


def _render_industry(ticker):
    sector = sector_for(ticker)
    name = sector["sector"] if sector else None
    st.markdown(f"#### Industry news · {name}" if name else "#### Industry news")
    if not marketaux_key_present():
        st.info("Industry news needs a Marketaux API key. Add MARKETAUX_API_KEY to the "
                ".env file.")
        return
    if name is None:
        st.caption(f"Industry news needs the sector of {ticker}, which could not be loaded.")
        return
    news = live_cache.live_or_kept(f"industry:{name}", _cached_industry, name)
    if news is None:
        st.warning(f"Could not load industry news for {name} right now. "
                   "Try again in a few minutes.")
        return
    _render_articles("industry", news, f"No {name} news was returned.")


def render_news_tab(ticker):
    """News tab for one holding. Nothing raises; every gap is a message."""
    _render_company(ticker)
    st.divider()
    _render_industry(ticker)
    st.caption(
        "Company news is from Finnhub, whose free plan covers North American companies. "
        f"Industry news is from Marketaux (at most {MAX_INDUSTRY_ARTICLES} articles on the free "
        f"plan) and is matched by sector only, so some articles may be loosely related to "
        f"{ticker}. Each score is FinBERT's reading of the headline alone, from -1 to +1: a "
        "reading of the headline, not a fact about the company. News does not create alerts.")