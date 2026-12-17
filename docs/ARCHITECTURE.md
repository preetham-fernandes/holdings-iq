# HoldingsIQ: how it works

This guide explains what happens where, why and how. It is written for readers who did not build the code. For the exact names and shapes of the data passed between files, see `docs/CONTRACT.md`.

## 1. What the app does

HoldingsIQ helps a long-term investor in US stocks answer one question: **do the reasons I invested still hold?**

The core flow is:

```
portfolio  ->  thesis text  ->  rules  ->  checked against financial data  ->  breach  ->  AI explanation
```

1. The investor records their holdings (ticker, shares, average cost).
2. For each stock they write a thesis (why they bought it or are considering it) and turn it into measurable **rules**, for example "Revenue growth > 5%" or "Trailing P/E < 40x". Rules can be typed in or suggested from the thesis text by the AI.
3. The app checks every rule against the company's latest annual figures and marks each rule pass, breach or n/a (no data).
4. A thesis with at least one breached rule is marked **Needs review**. The AI can then explain, in three short parts, what changed, why it matters for that investor's own reasons and what to look at next.
5. Around this core the app adds earnings and dividend dates, SEC filings, company and industry news with sentiment, and a price comparison against the sector and the market.

One design rule runs through everything: **Python decides, the AI only explains.** Whether a rule is breached, every number and every date is computed by ordinary code. The AI never decides a pass or breach and never calculates a number.

## 2. The three pages

| Page | What the user does there | Main files |
|---|---|---|
| **Portfolio** | Add a stock (same company picker as New thesis, then an optional "Write a thesis" button), see one table of holdings with shares, average cost, cost basis, the thesis result and one action per row (Review, Open or Write thesis; rows that need attention first), a Watchlist table, and Manage portfolio (remove one or more holdings, clear, reset to demo) | `src/ui/input_pages.py`, `portfolio_table.py`, `company_picker.py` |
| **Stock** | See one stock in one place: header, price comparison chart, current figures, thesis (edit it here), rule check, events and filings, news, thesis history | `src/ui/stock_page.py` and the files it reuses (section 3) |
| **Thesis** | Write a new thesis (suggest rules with AI), see all theses with their results, next events and alerts; each row has a Review or Open button that opens that stock on the Stock page | `src/ui/thesis_pages.py`, `thesis_overview.py`, `thesis_ai.py` |

Moving between pages goes through `src/ui/navigation.py` (page names, the keys that open a stock or prefill New thesis, and the button callbacks), so the pages do not import each other for it. After a new thesis is saved, the Stock page opens on its Rule check tab. Company names come from the SEC list bundled with `edgartools` (`display_name`), so they are never missing while a page loads.

The **sidebar** is on every page. It has the navigation, an Alerts summary (which theses need review, have earnings soon or have a new important filing) with a **Review** button that opens the most urgent stock, and a small system status (storage, Gemini key).

## 3. The Stock page in detail

The page has a selector at the top (it remembers the last stock you opened) and a header with the ticker, company name, sector, the latest price with the time it was retrieved, the rule check result, the next event and alert badges (earnings soon, new important filing).

| Tab | Content | Loaded |
|---|---|---|
| Overview | Price comparison chart and current figures | always |
| Thesis | The thesis form (or a button to write the first thesis) | always |
| Rule check | Result per rule, past years table, Explain with AI | always |
| Events and filings | Coming up and recent activity, calendar links | only while selected |
| News | Company and industry news with sentiment | only while selected |
| Thesis history | Every saved version of the thesis | always |

"Only while selected" means the tab's code runs only when you open it. This keeps the top of the page fast, because SEC filings and news are the slowest parts.

**Price comparison chart** (`src/ui/stock_chart.py`, calculations in `src/analysis/comparison.py`): three lines rebased to 100 at the start of the chosen period: the stock, its sector ETF and the market (SPY). A second chart shows the relative strength (stock divided by its sector ETF). A table gives each return and the stock's return minus each benchmark in percentage points. Periods: 1M, 3M, 6M, YTD, 1Y, 3Y, 5Y. The lines use only the dates they all share. If a benchmark cannot be loaded, it is left out and a caption says so. Sector ETFs are proxies for a whole sector, not for a narrow industry (Technology XLK, Financial Services XLF, Energy XLE, Healthcare XLV, Consumer Cyclical XLY, Consumer Defensive XLP, Industrials XLI, Basic Materials XLB, Utilities XLU, Real Estate XLRE, Communication Services XLC). Prices are adjusted closes, so dividends and splits are included.

## 4. Where the data comes from

| Data | Source | Function | Needs a key |
|---|---|---|---|
| Latest price | Yahoo Finance (yfinance `fast_info`) | `get_price` | no |
| Price history (about 5 years, daily adjusted closes) | yfinance | `get_price_history` | no |
| Sector of a company | yfinance | `get_sector` | no |
| Financial statements and the six metrics | yfinance | `get_fundamentals` | no |
| Annual EPS (diluted or basic) | SEC EDGAR, latest 10-K, through the `edgartools` library | `get_annual_eps` | `EDGAR_IDENTITY` |
| Earnings dates and results, dividends, splits | yfinance | `get_earnings`, `get_corporate_actions` | no |
| Recent SEC filings | SEC EDGAR | `get_company_filings` | `EDGAR_IDENTITY` |
| Company list for the pickers, and company names | SEC company and ticker list bundled with `edgartools` (offline) | `company_list`, `display_name` | no |
| Company news and general news | Finnhub | `get_company_news`, `get_macro_news` | `FINNHUB_API_KEY` |
| Industry news | Marketaux | `get_industry_news` | `MARKETAUX_API_KEY` |
| Headline sentiment | FinBERT (`ProsusAI/finbert`), run locally with `transformers` | `add_sentiment` | no |
| Rule suggestions and explanations | Gemini API | `thesis_to_rules`, `explain_breach` | `GEMINI_API_KEY` |

Every data function follows the same rules (`CONTRACT.md` sections 1 to 3):

- It **never raises an error to the page**. On any failure it logs the problem and returns `None`, and the page shows a message instead of crashing.
- Every result carries three provenance fields: `source` (where it came from), `data_mode` (`live` or `fallback`) and `as_of` (the time the data represents).
- For price, price history, sector and news, the last successful response is saved as a JSON file in `data/cache/`. If a later request fails, the saved copy is returned with `data_mode: "fallback"` and its original `as_of`, and the page labels it as a saved copy. Old data is never presented as live.

## 5. Rule checking

**The six metrics** (names live only in `config/metrics.py`, so adding a metric means editing that file and the data mapping):

| Metric | How it is calculated |
|---|---|
| `revenue_growth` | Total revenue this year / last year - 1 (falls back to Operating Revenue, noted when used) |
| `eps_growth` | Diluted EPS this year / last year - 1 from the latest 10-K on SEC EDGAR (basic if diluted is missing). Falls back to net income / year-end shares from yfinance, noted when used |
| `net_margin` | Net income to common stockholders / total revenue |
| `roe` | Net income to common stockholders / year-end stockholders' equity |
| `debt_to_equity` | (Current debt + long-term debt) / stockholders' equity |
| `trailing_pe` | Market cap / net income of the last 4 quarters |

Rates are stored as decimals (0.10 means 10%); the screens show percentages (15) and multiples (1.5x). If a figure is unavailable it is `None` and the rule result is n/a. Negative shareholders' equity flips the sign of ROE and debt to equity, so those figures get a plain-language warning note instead of being hidden.

**Rule check result** for one thesis (`src/analysis/rule_checker.py`): each rule is compared with the latest figure using `>`, `<`, `>=` or `<=`. Labels: **Needs review** (at least one rule breached), **Pass with missing data**, **Pass**, **Not monitored** (no rules), **Data unavailable** (no figures).

**Past years table** ("If these rules had been in place", `src/analysis/rule_history.py`): the same rules applied to up to three earlier fiscal years, so the investor sees when a rule started to fail and whether the figure is improving or worsening.

**Thesis records** (`src/storage/thesis_store.py`): every saved change creates a new version and old versions are kept. Saving with no change creates nothing. A thesis cannot be saved if the text is empty, the ticker is not valid, a rule is incomplete, or two rules on the same metric contradict each other. Other issues (percentages above 100%, a rule made redundant by another, a status that does not match the portfolio) are shown as warnings and saving is allowed. Position labels: Held, Watchlist, "Not on Portfolio page" and "Already on Portfolio page".

## 6. Events, filings and alerts

- **Events** (`src/data_sources/events.py`): next earnings date (confirmed or expected), last results against the estimate, dividends (raised, cut or same), splits.
- **Filings** (`src/data_sources/company_filings.py`): filings of the last 12 months of the forms listed in `config/filing_items.py` (8-K and amendments, proxy statements, tender offers, late-filing notices), with plain-English labels for 8-K items. A buyback is only reported as "mentioned", because it is found by keyword search.
- **Calendar links**: each coming-up event has a menu for Google Calendar, Outlook on the web or an `.ics` file (with a reminder one day before).
- **Alerts** (`src/analysis/alerts.py`): a thesis has an alert when (a) its result is Needs review, (b) its next earnings date is 0 to 30 days away, or (c) it has an important SEC filing in the last 30 days (for example a change of control, a bankruptcy, an auditor change, an unregistered sale of shares). Alerts appear in the sidebar and above the All theses table. **News never creates alerts.**

## 7. News and sentiment

The News tab of the Stock page shows company news and industry news (`src/ui/news_tab.py`). The pipeline is:

1. **Fetch** (`src/data_sources/news.py`). Company news comes from Finnhub for the last 5 days. Industry news comes from Marketaux, filtered by the stock's sector and by US companies, at most 3 articles (the free plan limit). General news (`get_macro_news`) is available for later use and is not shown yet.
2. **Filter company news** (`src/analysis/news_filter.py`). An article is kept only when (a) the stock's ticker is among the tickers the article is tagged with, (b) it is tagged with at most 3 tickers (otherwise it is a roundup), and (c) the company name (without endings such as Inc. or Corp.) appears in the title or summary, or the ticker appears as a whole uppercase word in the title. Duplicates are removed and at most 6 are shown. Industry news has no further filter.
3. **Score** (`src/data_sources/sentiment.py`). FinBERT reads each headline (title only) and gives a label (positive, negative or neutral) and a score from -1 to +1 (probability of positive minus probability of negative). Each headline is scored once and the score is kept in `data/cache/finbert_scores.json`. If the model cannot load, the article is still shown as "Not scored".
4. **Summarise**. The average score per group is shown only when at least 3 headlines are scored.
5. **Use in the AI explanation**. When the investor presses Explain with AI, the 3 newest company headlines and the 2 newest industry headlines are added to the facts, each with its date, source, headline and sentiment as a word (never the score).

Sentiment is a reading of a headline, not a fact about the company. A headline about a competitor can score negative and still appear for the stock if the stock is named in it.

## 8. The AI parts

| Feature | Model | Where | When it runs |
|---|---|---|---|
| Suggest rules from text | Gemini API | `src/llm/thesis_to_rules.py`, button in the thesis form | only when the user presses the button |
| Explain with AI | Gemini API | `src/llm/explain_breach.py`, Rule check tab | only when the user presses the button, and only for a thesis that needs review |
| Headline sentiment | FinBERT, local | `src/data_sources/sentiment.py` | when the News tab needs scores |

Gemini calls use a fixed system message, temperature 0 and JSON reply mode, and the model and SDK are set once in `src/llm/client.py`. There are no background AI calls, so cost stays low. When Gemini is busy (503 "high demand") or the free-tier limit is hit (429), the call is tried once more after 2 seconds; if it still fails, the page says "Gemini is busy right now. Try again in a minute." instead of a general error.

**Suggest rules from text.** Gemini proposes rules (metric, operator, value) from the thesis. Python then checks every proposal: the metric must be one of the six, the operator allowed, the value finite, and **the number must be written in the thesis text**. Percentages are converted to decimals, and debt to equity written as a percentage is divided by 100 (with a note shown). A proposal that fails is listed with a reason. Nothing is saved automatically: the rules are added to the table for the user to check and save. Known limit: numbers must be written as digits ("20", not "twenty").

**Explain with AI.** Python builds the facts: the thesis text, one line per rule (with the gap to the threshold for breached rules), the past years lines, the events and filings lines and the news lines. Gemini replies with three short parts: what changed, why it matters for the investor's own reasons, and what to look at next. The system message forbids new numbers, prices, targets, forecasts and buy, sell or hold advice, and tells the model that a sentiment word is a program's reading of a headline. Python then checks the reply: it must be valid JSON with the three non-empty parts, and **every number in it must appear in the facts** it was given. If not, nothing is shown and the page says so. The answer is kept for the session so switching tabs does not call Gemini again.

## 9. Speed and reliability

Results are cached in memory with `st.cache_data` so pages stay quick. A fetch that fails is not cached and is tried again after 5 minutes, or at once when the user presses **Refresh now**.

| Data | Kept for | Cleared by Refresh now |
|---|---|---|
| Fundamentals (rule checks) | 1 hour | yes |
| Annual EPS from SEC EDGAR | 24 hours | no |
| Earnings, dividends, splits | 1 hour | yes |
| SEC filings | 6 hours | yes |
| Latest price | 1 hour | yes |
| Price history | 1 hour | yes |
| Company news | 1 hour | yes |
| Industry news | 6 hours | no (protects the free Marketaux limit) |
| Sector | 7 days | no |
| FinBERT scores | permanently, one entry per headline | no |
| Gemini explanation | for the session, per stock, thesis version and data time | no |

A result that is only a saved copy is never kept in these caches as if it were fresh; it is shown for 5 minutes and then a live fetch is tried again (`src/ui/live_cache.py`).

Missing keys, failed API calls and unavailable data are handled without crashing: the affected area shows a message that names the missing key or explains what failed, and the rest of the page keeps working.

## 10. Where the files are

```
app.py                      Entry point: sidebar, page navigation, alerts
config/                     Settings only
  metrics.py                The six metrics (single source of truth)
  news.py                   News constants (days, article counts, model name)
  sector_etfs.py            Sector name -> ETF, market benchmark (SPY)
  filing_items.py           SEC form and 8-K item labels, which ones raise alerts
data/
  demo/                     Demo portfolio and theses, copied on first run
  user/                     The user's portfolio and theses (JSON)
  cache/                    Saved copies of responses, FinBERT scores
src/
  data_sources/             Everything that goes to the internet
    price.py, price_history.py, sector.py, fundamentals.py, filings.py (annual EPS),
    events.py, company_filings.py, news.py, sentiment.py (FinBERT), company_list.py
  validation/               tickers.py (ticker checks, company names), thesis_rules.py (rule validity, wording)
  analysis/                 Pure calculations, no internet and no screen code
    metric_calcs.py, rule_checker.py, rule_history.py, event_calcs.py, alerts.py,
    comparison.py, news_filter.py
  storage/                  portfolio_store.py, thesis_store.py, fallback_cache.py
  llm/                      client.py (Gemini), thesis_to_rules.py, explain_breach.py
  ui/                       Everything drawn on screen
    navigation.py, input_pages.py, portfolio_table.py, company_picker.py, stock_page.py,
    stock_chart.py, news_tab.py, thesis_pages.py, thesis_overview.py, thesis_ai.py,
    thesis_help.py, thesis_history.py, past_years.py, results_pages.py, events_panel.py,
    events_tab.py, calendar_links.py, sidebar_alerts.py, live_cache.py
tests/                      Automated tests (python -m pytest), all offline
docs/                       This guide, CONTRACT.md (agreed names and shapes of all data
                            passed between files), PROJECT_SPECS.md, report notes, AI log
```

The layers only depend on each other in one direction: **UI -> analysis and storage -> data sources**. Calculations in `analysis/` are pure functions (same input, same output, no internet), which makes them easy to explain and to test. Each file has one purpose, and shared logic is reused by importing it rather than copying it.

## 11. Five things every member should be able to explain

1. **Why the AI only explains.** Breaches and numbers come from Python, because language models can be wrong or invent numbers. The checks on every AI reply are the safeguard.
2. **How a rule becomes a pass or breach.** Metric from `config/metrics.py` -> latest figure from yfinance (EPS from SEC EDGAR) -> comparison with the operator and threshold -> label.
3. **How a failed data source is handled.** Return `None`, log it, show a message; use the saved copy where one exists and label it.
4. **How news gets from the internet to the screen.** Fetch -> relevance filter -> FinBERT score (kept on disk) -> summary and display -> optional lines for the AI explanation.
5. **Why results are cached and when they refresh.** To stay fast and within free limits; the table in section 9 shows the lifetimes.
