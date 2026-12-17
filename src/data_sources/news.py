"""News from Finnhub and Marketaux: company, industry and macro news.

CONTRACT: section 8 (Article record, News result), section 2 (provenance), section 3 (fallback).
Company news is Finnhub company news kept by the relevance rules in
src/analysis/news_filter.py. Industry news is Marketaux filtered by sector (no further
filter). Macro news is Finnhub general news. Articles come back without sentiment
(src/analysis/sentiment.py adds it). A missing key, a failed call or a used-up quota gives
the saved copy (data_mode "fallback") or None. Nothing raises. API keys never reach the log.
"""
import logging
import os
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

from config.news import (
    MAX_COMPANY_ARTICLES, MAX_INDUSTRY_ARTICLES, MAX_MACRO_ARTICLES, NEWS_LOOKBACK_DAYS)
from src.analysis.news_filter import drop_duplicates, keep_relevant, related_tickers
from src.storage.fallback_cache import load_fallback, save_fallback
from src.validation.tickers import company_name, normalise_ticker

load_dotenv()
logger = logging.getLogger(__name__)

DATA_TYPE = "news"
FINNHUB_URL = "https://finnhub.io/api/v1"
MARKETAUX_URL = "https://api.marketaux.com/v1/news/all"
REQUEST_TIMEOUT = 20   # seconds


def finnhub_key_present():
    return bool(os.getenv("FINNHUB_API_KEY", "").strip())


def marketaux_key_present():
    return bool(os.getenv("MARKETAUX_API_KEY", "").strip())


def _get_json(url, params):
    """Network: the JSON answer. The error never contains the URL, which holds the key."""
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        raise RuntimeError(type(exc).__name__ + (f" (HTTP {status})" if status else "")) from None
    except ValueError:
        raise RuntimeError("the answer was not JSON") from None


def _utc_text(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _article(title, summary, url, source, published, related):
    """Article record (CONTRACT section 8) without sentiment, or None if it has no title,
    link or readable time."""
    title = " ".join(str(title or "").split())
    url = str(url or "").strip()
    if not title or not url or published is None:
        return None
    return {"title": title, "summary": " ".join(str(summary or "").split()), "url": url,
            "source": str(source or "").strip(), "published": published,
            "related": related, "sentiment": None}


def _finnhub_articles(items):
    """Article records from a Finnhub news list, newest first."""
    if not isinstance(items, list):
        raise RuntimeError("Finnhub did not return a list of articles")
    articles = []
    for item in items:
        try:
            published = _utc_text(datetime.fromtimestamp(int(item["datetime"]), tz=timezone.utc))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
        article = _article(item.get("headline"), item.get("summary"), item.get("url"),
                           item.get("source"), published, related_tickers(item.get("related")))
        if article:
            articles.append(article)
    return sorted(articles, key=lambda a: a["published"], reverse=True)


def _marketaux_articles(data):
    """Article records from a Marketaux answer, newest first."""
    if not isinstance(data, dict):
        raise RuntimeError("Marketaux did not return an object")
    if "error" in data:
        error = data["error"] if isinstance(data["error"], dict) else {}
        raise RuntimeError(f"Marketaux error {error.get('code', '')}: {error.get('message', '')}")
    articles = []
    for item in data.get("data") or []:
        try:
            published = _utc_text(datetime.fromisoformat(item["published_at"]))
        except (KeyError, TypeError, ValueError):
            continue
        symbols = [e["symbol"] for e in item.get("entities") or [] if e.get("symbol")]
        article = _article(item.get("title"), item.get("description"), item.get("url"),
                           item.get("source"), published, related_tickers(symbols))
        if article:
            articles.append(article)
    return sorted(articles, key=lambda a: a["published"], reverse=True)


def _live_result(scope, key, source, articles):
    as_of = articles[0]["published"] if articles else _utc_text(datetime.now(timezone.utc))
    return {"scope": scope, "key": key, "articles": articles, "source": source,
            "data_mode": "live", "as_of": as_of}


def _news(scope, key, source, key_present, key_name, fetch):
    """News result for one scope and key, or None. fetch() returns the Article records."""
    if not key_present():
        logger.info("News (%s %s): %s is missing in .env.", scope, key, key_name)
        return None
    fallback_key = f"{scope}_{key}"
    try:
        articles = fetch()
    except Exception as exc:
        logger.warning("News (%s %s) failed: %s: %s", scope, key, type(exc).__name__, exc)
        saved = load_fallback(DATA_TYPE, fallback_key)
        if saved is not None and isinstance(saved.get("articles"), list):
            logger.info("News (%s %s): using the saved copy from %s.", scope, key,
                        saved.get("as_of"))
            return saved
        return None
    result = _live_result(scope, key, source, articles)
    save_fallback(DATA_TYPE, fallback_key, result)
    return result


def get_company_news(ticker):
    """News result for one holding (scope "company"), or None. Never raises."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        logger.warning("get_company_news: %r is not a valid ticker format.", ticker)
        return None

    def fetch():
        today = datetime.now(timezone.utc).date()
        items = _get_json(f"{FINNHUB_URL}/company-news", {
            "symbol": symbol.replace("-", "."),   # Finnhub writes BRK.B, Yahoo BRK-B
            "from": (today - timedelta(days=NEWS_LOOKBACK_DAYS)).isoformat(),
            "to": today.isoformat(), "token": os.getenv("FINNHUB_API_KEY", "").strip()})
        return keep_relevant(symbol, company_name(symbol), _finnhub_articles(items),
                             MAX_COMPANY_ARTICLES)

    return _news("company", symbol, "Finnhub", finnhub_key_present, "FINNHUB_API_KEY", fetch)


def get_industry_news(sector):
    """News result for one sector (scope "industry"), or None. Never raises."""
    name = " ".join(sector.split()) if isinstance(sector, str) else ""
    if not name:
        logger.warning("get_industry_news: no sector given.")
        return None

    def fetch():
        data = _get_json(MARKETAUX_URL, {
            "industries": name, "countries": "us", "language": "en",
            "limit": MAX_INDUSTRY_ARTICLES,
            "api_token": os.getenv("MARKETAUX_API_KEY", "").strip()})
        articles = drop_duplicates(_marketaux_articles(data))
        return articles[:MAX_INDUSTRY_ARTICLES]

    return _news("industry", name, "Marketaux", marketaux_key_present, "MARKETAUX_API_KEY", fetch)


def get_macro_news():
    """News result for the economy (scope "macro", key "macro"), or None. Never raises."""
    def fetch():
        items = _get_json(f"{FINNHUB_URL}/news", {
            "category": "general", "token": os.getenv("FINNHUB_API_KEY", "").strip()})
        return drop_duplicates(_finnhub_articles(items))[:MAX_MACRO_ARTICLES]

    return _news("macro", "macro", "Finnhub", finnhub_key_present, "FINNHUB_API_KEY", fetch)