# HoldingsIQ

**Stay invested. Stay informed.**

HoldingsIQ is an AI-powered investment intelligence website for long-term retail investors in US stocks. The investor writes down why they bought (or are considering) a stock, turns that reasoning into measurable rules (for example "ROE above 15%"), and the app keeps checking those rules against the company's latest financial figures. When a rule no longer holds, the app marks the thesis for review and can explain, in plain words, why it matters. Company and industry news, earnings dates, SEC filings and a price comparison against the sector and the market support the review.

Built for FIN42330 Python for Financial Data Science (Section B). Streamlit website, Python 3.14.2, Gemini API.

## Run it

1. Create and activate a virtual environment (Python 3.14.2):

   ```
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   ```

2. Install the libraries:

   ```
   pip install -r requirements.txt
   ```

3. Open the `.env` file in the project folder and fill in the keys (see the next section). If there is no `.env` file (for example after cloning from GitHub), copy the template first:

   ```
   cp .env.example .env             # Windows: copy .env.example .env
   ```

4. Start the website:

   ```
   streamlit run app.py
   ```

   It opens at http://localhost:8501.

An internet connection is needed (the app reads live data). The app starts with a demo portfolio and demo theses, so it is not empty on first run.

## Run the tests

```
python -m pytest -q
```

Use `python -m pytest` (not plain `pytest`), so Python finds the `src` package from the project folder. The tests replace every data source with stand-ins, so they need no internet and no keys, and they never touch your saved portfolio or theses.

## Keys in the `.env` file

The submitted `.env` contains the key names with empty values. Fill them in with your own keys.

| Key | What it is used for | Where to get it |
|---|---|---|
| `GEMINI_API_KEY` | The two AI features: "Suggest rules from text" and "Explain with AI" | Google AI Studio (free tier is enough) |
| `FINNHUB_API_KEY` | Company news (and general news) | finnhub.io, free key |
| `MARKETAUX_API_KEY` | Industry news | marketaux.com, free key |
| `EDGAR_IDENTITY` | SEC EDGAR requires a contact in its requests, for example `Your Name your.email@example.com` | No registration, use your own name and email |

A missing key never crashes the app. The feature that needs it says which key to add, and the rest of the app keeps working.

## First run: what to expect

- **Sentiment model download.** News headlines are scored by FinBERT, a small finance language model that runs on your computer (no key, no cost). The first time a headline needs scoring, the model (a few hundred MB) is downloaded from Hugging Face, which can take a few minutes. It is reused afterwards. If it cannot be loaded, news is still shown, marked "Not scored".
- **Slow first loads.** The first load of SEC filings or annual EPS for a large company (for example a big bank) can take up to 30 seconds. Results are then kept for the session.
- **Free-tier limits.** Finnhub and Marketaux free plans limit requests, and Marketaux returns at most 3 articles per request. The app caches results to stay within them.
- **Saved data.** The app keeps its own files in `data/` (your portfolio and theses in `data/user/`, saved copies of the last successful responses in `data/cache/`). Deleting `data/user/` starts again from the demo data.

## Where to read more

- `docs/ARCHITECTURE.md` explains what happens where, why and how.
- `docs/REPORT_NOTES.md` is organised by the report template.
- `docs/AI_REFLECTION_LOG.md` records concrete cases where AI helped and where it fell short while building the app.
- `docs/CONTRACT.md` lists the exact names and shapes of the data passed between files.
- `docs/PROJECT_SPECS.md` is the project specification.

## Important limitations

- Data comes from free sources (Yahoo Finance through the unofficial yfinance library, SEC EDGAR, Finnhub, Marketaux) and can be missing or delayed. A hosted version with paid data feeds would be more reliable.
- Earnings dates are estimates until the company confirms them.
- AI output can be wrong, so every number is calculated in Python and the AI only explains. A reply that contains a number that is not in the facts it was given is not shown.
- News sentiment is a reading of the headline only, not a fact about the company or a prediction.
- The app is for one local user and stores data in files. It is not investment advice.
