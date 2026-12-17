"""FinBERT sentiment of news headlines (CONTRACT section 8, Article record and Sentiment summary).

The model reads the title only. score = P(positive) - P(negative), from -1 to 1; label is the
most likely class. Each headline is scored once and kept in data/cache/finbert_scores.json.
The model (a large first-run download) loads only when a headline has no kept score. When it
cannot load, articles keep sentiment None and the load is tried again after
RETRY_SECONDS. Nothing raises.
"""
import hashlib
import json
import logging
import math
import os
import threading
import time

from config.news import FINBERT_MODEL, MIN_SENTIMENT_ARTICLES
from src.storage.fallback_cache import FALLBACK_DIR

logger = logging.getLogger(__name__)

SCORES_FILE = FALLBACK_DIR / "finbert_scores.json"
LABELS = ("positive", "negative", "neutral")
RETRY_SECONDS = 300
BATCH_SIZE = 16

_lock = threading.Lock()
_pipeline = None
_failed_at = 0.0


def _title_key(title):
    return hashlib.md5(" ".join(title.split()).encode("utf-8")).hexdigest()


def _load_scores():
    try:
        data = json.loads(SCORES_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_scores(scores):
    temp = SCORES_FILE.with_suffix(".tmp")
    try:
        SCORES_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp.write_text(json.dumps(scores), encoding="utf-8")
        os.replace(temp, SCORES_FILE)
    except OSError as exc:
        logger.warning("Could not save the FinBERT scores: %s", exc)


def _model():
    """The FinBERT pipeline, loaded once, or None (see RETRY_SECONDS)."""
    global _pipeline, _failed_at
    with _lock:
        if _pipeline is not None:
            return _pipeline
        if time.time() - _failed_at < RETRY_SECONDS:
            return None
        try:
            from transformers import pipeline   # heavy import: only when a score is missing
            _pipeline = pipeline("text-classification", model=FINBERT_MODEL, top_k=None,
                                 truncation=True, max_length=512)
        except Exception as exc:
            _failed_at = time.time()
            logger.warning("FinBERT could not be loaded: %s: %s", type(exc).__name__, exc)
        return _pipeline


def sentiment_from_probabilities(rows):
    """{"label", "score"} from the model's [{"label": "positive", "score": 0.9}, ...], or
    None when the answer is not usable. Pure."""
    try:
        probabilities = {str(r["label"]).lower(): float(r["score"]) for r in rows}
    except (KeyError, TypeError, ValueError):
        return None
    if not probabilities or not all(label in LABELS for label in probabilities):
        return None
    if not all(math.isfinite(p) for p in probabilities.values()):
        return None
    label = max(probabilities, key=probabilities.get)
    score = probabilities.get("positive", 0.0) - probabilities.get("negative", 0.0)
    return {"label": label, "score": score}


def _score_missing(titles):
    """{title key: sentiment} for titles with no kept score; titles that fail are left out."""
    model = _model()
    if model is None:
        return {}
    try:
        answers = model(titles, batch_size=BATCH_SIZE)
    except Exception as exc:
        logger.warning("FinBERT scoring failed: %s: %s", type(exc).__name__, exc)
        return {}
    found = {}
    for title, rows in zip(titles, answers):
        sentiment = sentiment_from_probabilities(rows)
        if sentiment is not None:
            found[_title_key(title)] = sentiment
    return found


def add_sentiment(articles):
    """Article records with `sentiment` filled in (a new list; the input is not changed).
    An article keeps sentiment None when its title cannot be scored."""
    if not articles:
        return []
    scores = _load_scores()
    todo = list(dict.fromkeys(a["title"] for a in articles
                              if a.get("sentiment") is None and _title_key(a["title"]) not in scores))
    if todo:
        new = _score_missing(todo)
        if new:
            scores.update(new)
            _save_scores(scores)
    scored = []
    for article in articles:
        copy = dict(article)
        if copy.get("sentiment") is None:
            copy["sentiment"] = scores.get(_title_key(copy["title"]))
        scored.append(copy)
    return scored


def sentiment_summary(articles):
    """{"score": float | None, "count": int}: the mean score of the articles that have one;
    score is None below MIN_SENTIMENT_ARTICLES."""
    values = [a["sentiment"]["score"] for a in articles or [] if a.get("sentiment")]
    count = len(values)
    return {"score": sum(values) / count if count >= MIN_SENTIMENT_ARTICLES else None,
            "count": count}