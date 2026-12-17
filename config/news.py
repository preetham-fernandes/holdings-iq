"""News settings: limits, relevance and sentiment constants (CONTRACT sections 8 and 13).

Single source of truth for these numbers, like metrics.py. Cache times are in the UI layer.
"""

NEWS_LOOKBACK_DAYS = 5          # company news: how many days back Finnhub is asked for
MAX_COMPANY_ARTICLES = 6
MAX_INDUSTRY_ARTICLES = 3       # the Marketaux free plan returns 3 per request
MAX_MACRO_ARTICLES = 10

MAX_RELATED_TICKERS = 3         # an article tagging more tickers is dropped as a roundup
MIN_SENTIMENT_ARTICLES = 3      # fewer scored articles: the average is None

GEMINI_COMPANY_LINES = 3        # newest company headlines sent to Explain with AI
GEMINI_INDUSTRY_LINES = 2       # newest industry headlines sent to Explain with AI

FINBERT_MODEL = "ProsusAI/finbert"