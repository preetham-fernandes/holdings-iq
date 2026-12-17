# HoldingsIQ: report notes (Section B)

These notes follow the structure the assignment asks for in the PDF write-up: (1) background and problem, (2) functions of the website, (3) group reflections on AI. Facts here match the built app. For detail on any part, `ARCHITECTURE.md` is the reference. Screenshots are taken from the running app (a checklist is in section 2.3). Names, student numbers and individual contributions are filled in by the group in the template.

## 1. Background and problem

**Who the users are.** Long-term retail investors in US-listed stocks: people who hold a handful of companies for years, make their own decisions and do not have a research team.

**The problem.** Investors buy a stock for reasons (for example "growing revenue above 5% a year, high return on equity, reasonable valuation"). Over time the reasons are forgotten, the company changes, and information arrives from many places: filings, earnings dates, news, price moves. It is hard to tell whether what is happening still matters to the reasons they invested. Most tools show what happened to a company. Few connect it to the investor's own thesis.

**What HoldingsIQ does about it.** It keeps the investor's thesis next to the data. The investor writes the thesis, turns it into measurable rules, and the app checks the rules against the company's latest figures, flags a thesis for review when a rule no longer holds, and shows the earnings dates, filings, news and price comparison needed to review it.

**Why AI is a good fit, and where it is not used.**

- Turning free text into measurable rules is a language task. A language model reads "I want ROE above 15% and P/E under 40" and proposes structured rules, which Python then validates.
- Explaining why a breach matters to this investor's own reasons is a writing task a language model does well, in plain words and in the investor's own language.
- Reading the tone of a news headline is a classification task, handled by a small finance language model (FinBERT) running on the user's own computer.
- AI is **not** used to decide whether a rule is breached, to calculate numbers or to give advice. Those would be risky because language models can be wrong or invent figures.

## 2. Functions of the website

### 2.1 What the website can do

| # | Function | What the user gets |
|---|---|---|
| 1 | Portfolio input | Add holdings (ticker, shares, average cost); tickers are checked against Yahoo Finance; the portfolio is saved; demo portfolio on first run |
| 2 | Thesis writing | A thesis per stock with a status (purchased or considering), the investor's reasoning as text, and rules (metric, operator, value) |
| 3 | AI rule suggestion | "Suggest rules from text" turns numbers written in the thesis into rules, checked by Python, added to the table for the user to confirm |
| 4 | Thesis versions | Every saved change is a new version; the full history is shown and nothing is lost |
| 5 | Rule checking | Six metrics (revenue growth, EPS growth, net margin, ROE, debt to equity, trailing P/E) compared with the rules; pass, breach or n/a; one result label per thesis |
| 6 | Past years check | The same rules applied to up to three earlier fiscal years, with a short summary per rule |
| 7 | AI explanation | "Explain with AI" for a thesis that needs review: what changed, why it matters, what to look at next |
| 8 | Earnings and events | Next earnings date (confirmed or expected), last results, dividends, splits, calendar links |
| 9 | SEC filings | Recent filings with plain-English labels; important ones raise an alert |
| 10 | Alerts | Sidebar summary and a Review button that opens the most urgent stock |
| 11 | Stock page | One page per stock combining price, figures, thesis, rule check, events, news and history |
| 12 | Price comparison | Stock against its sector ETF and the market (SPY) over seven periods, relative strength, returns table |
| 13 | News and sentiment | Company and industry news, each headline with a FinBERT label and score, and an average per group |
| 14 | Saved data and refresh | Saved copies when a source fails, caching for speed, a Refresh now button |

### 2.2 How the main parts of the code work

**Calling the API.** All Gemini calls go through one function, `call_gemini(prompt, system, json_output, temperature)` in `src/llm/client.py`. It reads `GEMINI_API_KEY` from the `.env` file and returns text, or `None` if the key is missing or the call fails (the page then shows a message). The model and SDK are chosen once in that file. The app only calls Gemini when the user presses a button, uses temperature 0 so answers are stable, and asks for JSON so the reply can be validated.

**System messages.**

- *Suggest rules* (`thesis_to_rules`): the message lists the six metrics with label, description and unit (built from `config/metrics.py`), the allowed operators and how wording maps to them ("above", "more than" -> `>`), says that a rule is a condition that should stay true, tells the model to use only numbers the investor wrote, and fixes the JSON shape. Python then checks each proposed rule against the text.
- *Explain with AI* (`explain_breach`): the message tells the model it is helping a long-term investor review one stock after a program has already compared the rules with the figures. It must reply in JSON with three parts (`what_changed`, `why_it_matters`, `look_next`), one or two sentences each. Strict rules: only numbers that appear in the facts, no calculations, no prices, targets or forecasts, no buy, sell or hold advice, plain sentences addressed to "you". For headlines it must describe what was reported, never repeat forecasts or price targets, and treat a sentiment word as a program's reading of the headline, not a fact about the company.

**Checks on the AI reply.** A reply that is not the JSON asked for, or contains any number that is not in the facts it was given, is discarded and the page says it could not be shown.

**Data processing.** Financial statements arrive from yfinance as tables (pandas). Python computes the six metrics, compares them with the rules, builds the past years table, rebases price series to 100 and computes returns, works out dates (days until earnings, 30-day alert windows) and the sentiment averages. Tables on screen are pandas DataFrames, charts are drawn with Plotly. All of these steps are plain functions in `src/analysis/`, which do not touch the internet or the screen.

**Sentiment.** `ProsusAI/finbert` is loaded with the `transformers` library the first time headlines need scoring. For each headline it returns probabilities for positive, negative and neutral; the score is positive minus negative, and the label is the most likely class.

### 2.3 Suggested screenshots

| Screenshot | Where | Shows |
|---|---|---|
| Portfolio and Watchlist | Portfolio page | Add a stock with the company picker, one table with shares, cost basis, thesis result and one action per row, Watchlist table |
| New thesis form | Thesis page | Company picker, status, thesis text, rules table |
| Rules suggested by AI | Thesis page, after "Suggest rules from text" | Added rules and the messages under the form |
| All theses overview | Thesis page, lower section | Results, next events, alerts, and the red and yellow alert boxes |
| Rule check with past years | Stock page, Rule check tab | Rule lines, past years table, summary lines |
| Explain with AI | Stock page, Rule check tab, a thesis that needs review | The three-part explanation box |
| Overview chart | Stock page, Overview tab | Three lines, returns table, relative strength chart |
| Events and filings | Stock page, Events and filings tab | Coming up, calendar menu, recent activity, filings |
| News | Stock page, News tab | Company and industry news with sentiment badges and averages |
| Sidebar alerts | Any page | Alerts summary and Review button |
| Thesis history | Stock page, Thesis history tab | Versions and what changed |

## 3. Group reflections on AI

`AI_REFLECTION_LOG.md` lists concrete cases from building the app: what the AI got right, where it was wrong or needed correcting, and how it was caught. Suggested points to cover in the report, each with an example from the log:

- **Where AI helped.** Drafting and structuring code quickly; writing tests with stand-in data; anticipating problems (for example an API key appearing in error text); keeping a written contract of names and shapes so that files written at different times fit together.
- **Where it fell short.** Assuming things that were not in the files (for example that a price source already existed); a rule in the contract that could not work as written; code that could not be verified against live services by the assistant; sentiment that reads a headline, not its effect on the company.
- **In the product itself.** Why Python decides and the AI only explains; the checks on every AI reply; the limits of language models (wrong or inconsistent answers); that FinBERT scores only the headline.
- **Cost, privacy and regulation.** Calls to Gemini happen only on button presses and use a cheaper model; the thesis text and the figures sent to Gemini come from the user's own input, and keys stay in the local `.env` file; the app explains and does not give investment advice or predict prices.
- **How AI changed the way the group learned and worked.** Every member needs to be able to explain the code; the contract and the "ask before assuming" rule made decisions explicit; AI-written code still had to be run and checked by a person.

## 4. Known limitations (to state in the report)

A hosted version with paid data and a database could overcome most of these.

- **Free, unofficial data.** yfinance is unofficial, so figures can be missing or delayed. Annual figures are used for five of the six metrics. Free news plans limit coverage: Finnhub's free company news covers North American companies, and Marketaux's free plan returns at most 3 articles per request.
- **Earnings dates** are estimates until a company confirms them.
- **New filings** are only detected when the app runs; there are no background checks or notifications while it is closed (calendar files with a one-day reminder are the workaround).
- **News relevance.** Industry news is matched by sector only and can be loosely related. Company news is matched by ticker and company name, so a headline about another company that mentions the stock can appear. A company known by a shortened name in headlines may be missed unless its ticker appears in the title.
- **Sentiment** is the reading of a headline alone by a general finance model. It is not a forecast and not a fact about the company.
- **Sector comparison** uses sector ETFs as proxies for the whole sector. Adjusted closes are revised when a dividend is paid, so a saved copy can differ slightly from a fresh download.
- **Saved copies** exist for price, price history, sector and news. Financial statements, earnings, corporate actions and SEC filings are fetched live each time they are needed (and cached while the app runs); if their source is down, the page says the data is unavailable.
- **AI.** Language model output can be inaccurate, so numbers are computed in Python and checked in every reply. Rules can only be created from numbers written as digits in the thesis.
- **Single local user** with file storage, run on one computer with internet access and the user's own keys.
- **First run** downloads the sentiment model (a few hundred MB) and the first load of SEC filings for large companies can take up to about 30 seconds.
- **Not included in this version** (original vision, see the specification): portfolio market value and profit and loss, sector allocation, portfolio performance charts, macroeconomic news in the interface, AI news summaries and notifications outside the app.

## 5. Reproducibility checklist

- Python 3.14.2, `pip install -r requirements.txt`, `streamlit run app.py` (see `README.md`).
- `.env` with `GEMINI_API_KEY`, `FINNHUB_API_KEY`, `MARKETAUX_API_KEY` and `EDGAR_IDENTITY` (key names submitted with empty values).
- Demo portfolio and theses are loaded on first run, so the app is not empty.
- Missing keys and failed API calls are shown as messages, not crashes.
