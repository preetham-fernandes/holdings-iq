import os, json, time, hashlib
from pathlib import Path
import requests
import pandas as pd
import streamlit as st
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()
st.set_page_config(page_title="Portfolio News Lab", page_icon="📰", layout="wide")

CACHE_DIR = Path(".cache")
CACHE_DIR.mkdir(exist_ok=True)

PORTFOLIO = {
    "AAPL": "Services growth and buybacks offset a slowing iPhone cycle.",
    "NVDA": "AI data-centre capex keeps demand for accelerators strong.",
    "JPM": "Scale and net interest income stay resilient if rates remain high.",
    "XOM": "Disciplined capex supports cash generation and dividends.",
    "JNJ": "Defensive healthcare cash flows with pipeline-driven growth.",
}

MACRO_QUERIES = {
    "Inflation": '(inflation OR CPI) sourcelang:english',
    "Interest rates": '("interest rates" OR "Federal Reserve" OR "central bank") sourcelang:english',
    "Growth & jobs": '(GDP OR unemployment OR recession) sourcelang:english',
}

COLS = ["scope", "key", "title", "summary", "url", "source", "published", "api_sentiment"]


# ---------- disk cache ----------
def cached(ttl):
    def deco(fn):
        def wrapper(*args, **kwargs):
            raw = json.dumps([fn.__name__, args, kwargs], sort_keys=True, default=str)
            path = CACHE_DIR / (hashlib.md5(raw.encode()).hexdigest() + ".json")
            if path.exists() and time.time() - path.stat().st_mtime < ttl:
                return json.loads(path.read_text())
            result = fn(*args, **kwargs)
            path.write_text(json.dumps(result))
            return result
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


def row(scope, key, title, summary, url, source, published, api_sentiment=None):
    return dict(scope=scope, key=key, title=title or "", summary=summary or "",
                url=url or "", source=source or "", published=published,
                api_sentiment=api_sentiment)


# ---------- Finnhub: company + general news ----------
def finnhub_get(path, **params):
    token = os.getenv("FINNHUB_API_KEY")
    if not token:
        raise RuntimeError("FINNHUB_API_KEY missing in .env")
    r = requests.get(f"https://finnhub.io/api/v1/{path}",
                     params={**params, "token": token}, timeout=20)
    r.raise_for_status()
    return r.json()


def iso_from_unix(ts):
    return pd.to_datetime(ts, unit="s", utc=True).isoformat()


@cached(900)
def finnhub_company_news(symbol, date_from, date_to, limit):
    data = finnhub_get("company-news", symbol=symbol, **{"from": date_from, "to": date_to})
    data = sorted(data, key=lambda a: a.get("datetime", 0), reverse=True)[:limit]
    return [row("company", symbol, a["headline"], a.get("summary"), a["url"],
                a.get("source"), iso_from_unix(a["datetime"])) for a in data]


@cached(900)
def finnhub_general_news(limit):
    data = finnhub_get("news", category="general")[:limit]
    return [row("macro", "Finnhub general", a["headline"], a.get("summary"), a["url"],
                a.get("source"), iso_from_unix(a["datetime"])) for a in data]


# ---------- yfinance: sector ----------
@cached(7 * 86400)
def get_sector(symbol):
    return yf.Ticker(symbol).info.get("sector") or "Unknown"


# ---------- Marketaux: industry news ----------
@cached(1800)
def marketaux_industry_news(industry, limit):
    token = os.getenv("MARKETAUX_API_KEY")
    if not token:
        raise RuntimeError("MARKETAUX_API_KEY missing in .env")
    r = requests.get("https://api.marketaux.com/v1/news/all",
                     params={"industries": industry, "language": "en",
                             "limit": limit, "api_token": token}, timeout=20)
    data = r.json()
    if "error" in data:
        raise RuntimeError(data["error"].get("message", "Marketaux error"))
    out = []
    for a in data.get("data", []):
        scores = [e["sentiment_score"] for e in a.get("entities", [])
                  if e.get("sentiment_score") is not None]
        avg = sum(scores) / len(scores) if scores else None
        out.append(row("industry", industry, a["title"], a.get("description"),
                       a["url"], a.get("source"), a["published_at"], avg))
    return out


# ---------- GDELT: keyword / macro news (no key, 1 request per 5s) ----------
GDELT_GAP = 6.0
GDELT_STAMP = CACHE_DIR / "_gdelt_last"


def gdelt_wait():
    if GDELT_STAMP.exists():
        wait = GDELT_GAP - (time.time() - float(GDELT_STAMP.read_text()))
        if wait > 0:
            time.sleep(wait)


@cached(1800)
def gdelt_news(label, query, timespan, maxrecords):
    data = None
    for attempt in range(3):
        gdelt_wait()
        try:
            r = requests.get("https://api.gdeltproject.org/api/v2/doc/doc",
                             params={"query": query, "mode": "artlist", "format": "json",
                                     "maxrecords": maxrecords, "timespan": timespan,
                                     "sort": "datedesc"}, timeout=30)
        finally:
            GDELT_STAMP.write_text(str(time.time()))
        try:
            data = r.json()
            break
        except ValueError:
            if "limit requests" in r.text.lower():
                time.sleep(GDELT_GAP)
                continue
            raise RuntimeError(f"GDELT returned non-JSON: {r.text[:120]}")
    if data is None:
        raise RuntimeError("GDELT still rate-limiting after 3 attempts")
    out = []
    for a in data.get("articles", []):
        pub = pd.to_datetime(a["seendate"], format="%Y%m%dT%H%M%SZ", utc=True).isoformat()
        out.append(row("macro", f"GDELT: {label}", a["title"], "", a["url"],
                       a.get("domain"), pub))
    return out


# ---------- FinBERT with disk-cached scores ----------
@st.cache_resource(show_spinner="Loading FinBERT (first run downloads ~440 MB)...")
def load_finbert():
    from transformers import pipeline
    return pipeline("text-classification", model="ProsusAI/finbert",
                    top_k=None, truncation=True, max_length=512)


SENT_FILE = CACHE_DIR / "finbert_scores.json"


def finbert_scores(texts):
    store = json.loads(SENT_FILE.read_text()) if SENT_FILE.exists() else {}
    keys = {t: hashlib.md5(t.encode()).hexdigest() for t in texts}
    missing = [t for t in dict.fromkeys(texts) if keys[t] not in store]
    if missing:
        pipe = load_finbert()
        for t, res in zip(missing, pipe(missing, batch_size=16)):
            store[keys[t]] = {d["label"]: d["score"] for d in res}
        SENT_FILE.write_text(json.dumps(store))
    return [store[keys[t]] for t in texts]


def add_sentiment(df):
    if df.empty:
        df["finbert"], df["label"] = [], []
        return df
    scores = finbert_scores(df["title"].tolist())
    df["finbert"] = [s["positive"] - s["negative"] for s in scores]
    df["label"] = [max(s, key=s.get) for s in scores]
    return df


# ---------- pipeline ----------
def load_all(portfolio, days, per_ticker, macro_timespan):
    status, rows = {}, []
    today = pd.Timestamp.utcnow().normalize()
    d_from, d_to = (today - pd.Timedelta(days=days)).strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d")

    def attempt(api, fn, *args):
        try:
            res = fn(*args)
            status.setdefault(api, {"ok": 0, "articles": 0, "errors": []})
            status[api]["ok"] += 1
            status[api]["articles"] += len(res)
            return res
        except Exception as e:
            status.setdefault(api, {"ok": 0, "articles": 0, "errors": []})
            status[api]["errors"].append(str(e)[:150])
            return []

    sectors = {}
    for t in portfolio:
        sectors[t] = attempt("yfinance (sector)", lambda s: [get_sector(s)], t)
        sectors[t] = sectors[t][0] if sectors[t] else "Unknown"
        rows += attempt("Finnhub (company)", finnhub_company_news, t, d_from, d_to, per_ticker)

    for sector in sorted(set(sectors.values()) - {"Unknown"}):
        rows += attempt("Marketaux (industry)", marketaux_industry_news, sector, 3)

    rows += attempt("Finnhub (general)", finnhub_general_news, 10)
    for label, q in MACRO_QUERIES.items():
        rows += attempt("GDELT (keywords)", gdelt_news, label, q, macro_timespan, 10)

    df = pd.DataFrame(rows, columns=COLS)
    df["published"] = pd.to_datetime(df["published"], utc=True, errors="coerce")
    df = df.sort_values("published", ascending=False).reset_index(drop=True)
    try:
        df = add_sentiment(df)
        status["FinBERT"] = {"ok": 1, "articles": len(df), "errors": []}
    except Exception as e:
        df["finbert"], df["label"] = None, None
        status["FinBERT"] = {"ok": 0, "articles": 0, "errors": [str(e)[:200]]}
    return df, sectors, status


def badge(score):
    if score is None or pd.isna(score):
        return "❔"
    return "🟢" if score >= 0.2 else "🔴" if score <= -0.2 else "⚪"


def show_articles(df):
    if df.empty:
        st.write("No articles.")
        return
    for _, a in df.iterrows():
        with st.container(border=True):
            st.markdown(f"**[{a['title']}]({a['url']})**")
            when = a["published"].strftime("%d %b %H:%M") if pd.notna(a["published"]) else ""
            line = f"{a['source']} · {when} · FinBERT {badge(a['finbert'])} {a['finbert']:+.2f} ({a['label']})"
            if pd.notna(a["api_sentiment"]):
                line += f" · Marketaux {a['api_sentiment']:+.2f}"
            st.caption(line)
            if a["summary"]:
                st.write(a["summary"][:300])


# ---------- UI ----------
st.title("📰 Portfolio News Lab")
st.caption("Finnhub · yfinance · Marketaux · GDELT · FinBERT, cached to ./.cache")

with st.sidebar:
    st.header("Settings")
    chosen = st.multiselect("Portfolio", list(PORTFOLIO), default=list(PORTFOLIO))
    extra = st.text_input("Extra tickers (comma-separated)").upper().replace(" ", "")
    days = st.slider("Company news lookback (days)", 1, 14, 5)
    per_ticker = st.slider("Articles per ticker", 3, 15, 6)
    macro_span = st.selectbox("GDELT timespan", ["1d", "3d", "7d"], index=1)
    go = st.button("Load / refresh data", type="primary")
    if st.button("Clear disk cache"):
        for f in CACHE_DIR.glob("*.json"):
            f.unlink()
        st.session_state.pop("data", None)
        st.success("Cache cleared")

portfolio = {t: PORTFOLIO[t] for t in chosen}
for t in [x for x in extra.split(",") if x]:
    portfolio[t] = "Custom ticker (no thesis)"

if go:
    with st.spinner("Calling APIs and scoring with FinBERT (GDELT is throttled to 1 request/5s)..."):
        st.session_state["data"] = load_all(portfolio, days, per_ticker, macro_span)

if "data" not in st.session_state:
    st.info("Pick tickers and click **Load / refresh data**.")
    st.stop()

df, sectors, status = st.session_state["data"]
tab_over, tab_co, tab_ind, tab_macro, tab_status = st.tabs(
    ["Overview", "Company news", "Industry news", "Economic news", "API status"])

with tab_over:
    co = df[df.scope == "company"].groupby("key")["finbert"].agg(["mean", "count"])
    table = pd.DataFrame({
        "Sector (yfinance)": pd.Series(sectors),
        "Thesis": pd.Series(portfolio),
    })
    table["Company articles"] = co["count"]
    table["Company sentiment"] = co["mean"]
    ind = df[df.scope == "industry"].groupby("key")["finbert"].mean()
    table["Industry sentiment"] = table["Sector (yfinance)"].map(ind)
    macro_mean = df[df.scope == "macro"]["finbert"].mean()
    st.dataframe(table.round(2), use_container_width=True)
    c1, c2 = st.columns(2)
    c1.metric("Macro sentiment (avg FinBERT)", f"{macro_mean:+.2f}" if pd.notna(macro_mean) else "n/a")
    c2.bar_chart(table["Company sentiment"].dropna())

with tab_co:
    for t in portfolio:
        st.subheader(f"{t} · {sectors.get(t, '?')}")
        st.caption(f"Thesis: {portfolio[t]}")
        show_articles(df[(df.scope == "company") & (df.key == t)])

with tab_ind:
    for sector in sorted(set(sectors.values()) - {"Unknown"}):
        held = ", ".join(t for t, s in sectors.items() if s == sector)
        st.subheader(f"{sector} (holdings: {held})")
        show_articles(df[(df.scope == "industry") & (df.key == sector)])

with tab_macro:
    for key in df[df.scope == "macro"]["key"].unique():
        st.subheader(key)
        show_articles(df[(df.scope == "macro") & (df.key == key)])

with tab_status:
    st.write("Each API's call success count, articles returned and errors from the last load.")
    st.dataframe(pd.DataFrame([
        {"API": k, "Successful calls": v["ok"], "Articles": v["articles"],
         "Errors": "; ".join(sorted(set(v["errors"]))) or "none"}
        for k, v in status.items()]), use_container_width=True)