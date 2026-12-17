"""Relevance filter for news articles (CONTRACT section 8, News result).

Pure functions: no network. Company news from Finnhub is kept only when it is about the
holding: its ticker is among the article's related tickers, the article does not tag more
than MAX_RELATED_TICKERS tickers (a roundup), and the company name (or the ticker as a
whole uppercase word in the title) appears in the text.
"""
import logging
import re

from config.news import MAX_RELATED_TICKERS
from src.data_sources.company_list import clean_name
from src.validation.tickers import normalise_ticker

logger = logging.getLogger(__name__)

# Legal endings that headlines leave out: "Apple Inc." is written "Apple".
LEGAL_ENDING = re.compile(
    r"[\s,]*(?:&\s*)?\b(?:inc|incorporated|corp|corporation|co|company|ltd|limited|plc|llc|lp)\b\.?\s*$",
    re.IGNORECASE)
LEADING_THE = re.compile(r"^the\s+", re.IGNORECASE)


def match_name(name):
    """The name as a headline would write it ("Apple Inc." -> "Apple"), or None."""
    cleaned = clean_name(name)
    if cleaned is None:
        return None
    cleaned = LEADING_THE.sub("", cleaned)
    previous = None
    while previous != cleaned:
        previous = cleaned
        cleaned = LEGAL_ENDING.sub("", cleaned).strip(" ,.")
    return cleaned or None


def related_tickers(related):
    """Tickers in a related value: Finnhub sends "AAPL,MSFT"; a list is also accepted."""
    items = related.split(",") if isinstance(related, str) else list(related or [])
    found = []
    for item in items:
        text = str(item).strip()
        if text:
            found.append(normalise_ticker(text) or text.upper())
    return found


def _title_key(title):
    return " ".join(title.lower().split())


def drop_duplicates(articles):
    """Articles without repeated URLs or titles, first (newest) kept."""
    urls, titles, kept = set(), set(), []
    for article in articles:
        title = _title_key(article["title"])
        if article["url"] in urls or title in titles:
            continue
        urls.add(article["url"])
        titles.add(title)
        kept.append(article)
    return kept


def _mentions(text, name):
    return bool(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.IGNORECASE))


def _ticker_in_title(title, ticker):
    return bool(re.search(r"(?<![A-Za-z0-9-])" + re.escape(ticker) + r"(?![A-Za-z0-9-])", title))


def is_relevant(ticker, name, article):
    """True if the article passes the three checks for this holding. When the company name
    is unknown (None) the name check is skipped."""
    tagged = article.get("related") or []
    if ticker not in tagged or len(tagged) > MAX_RELATED_TICKERS:
        return False
    short = match_name(name)
    if short is None:
        return True
    text = article["title"] + " " + article.get("summary", "")
    return _mentions(text, short) or _ticker_in_title(article["title"], ticker)


def keep_relevant(ticker, name, articles, limit):
    """Newest-first relevant articles for one holding, without duplicates, at most `limit`."""
    ordered = sorted(articles, key=lambda a: a["published"], reverse=True)
    kept = drop_duplicates([a for a in ordered if is_relevant(ticker, name, a)])
    logger.info("News filter for %s: kept %d of %d articles.", ticker, len(kept), len(articles))
    return kept[:limit]