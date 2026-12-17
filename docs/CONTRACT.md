# CONTRACT.md – HoldingsIQ Data Contract

Purpose: the agreed names, shapes and rules for data passing between files. Task instructions are given in the chat prompt. If anything here is missing or unclear, ask the user. Do not assume.

## 1. General rules
- Unavailable data or any failure: return `None` and log the error. Never raise to the UI.
- Tickers are trimmed of whitespace and stored uppercase.
- Rates, growth and margins are decimals (0.10 means 10%).
- Dates are ISO strings (`YYYY-MM-DD`). Timestamps are ISO datetime strings.
- Metric names live only in `config/metrics.py`. No other file hard-codes them.
- The Gemini model and SDK are defined once in the LLM client configuration (`src/llm/client.py`), not in this contract.
- API keys are read from `.env` (see `.env` at the end). A missing key never crashes the app: the feature that needs it says which key to add.
- Python version: 3.14.x.

## 2. Data provenance fields
Every data result (price, fundamentals, earnings, corporate actions, company filings, sector, price history, comparison, news) carries these three fields:
- `source`: where the data came from (for example the library or provider name).
- `data_mode`: `"live"` or `"fallback"`.
- `as_of`: the timestamp the data represents, not merely when the code retrieved it. For fallback data, `as_of` keeps the original timestamp of the saved response.

Old data must never be returned as live.

## 3. Fallback cache
- The application builds and maintains its own fallback cache (`src/storage/fallback_cache.py`: `save_fallback(data_type, key, result)`, `load_fallback(data_type, key)`; neither raises).
- Scope: Price, Price history, Sector and News results. Fundamentals, earnings, corporate actions and company filings are not saved: when their live fetch fails they return `None`.
- Whenever a live fetch of these results succeeds, the response is saved to a local JSON file (section 7).
- If a live fetch fails, the most recent saved response is loaded and returned with `data_mode: "fallback"` and its original `as_of`.
- If a live fetch fails and no saved response exists, return `None`.

## 4. Metrics
Six metrics, as decimals or ratios: `revenue_growth`, `eps_growth`, `net_margin`, `roe`, `debt_to_equity`, `trailing_pe`.
Five use the latest annual figures. `trailing_pe` uses the last 4 quarters (trailing twelve months), as its name says.
An unavailable value is `None`. Computed values are returned as they are, including negative ones (e.g. growth from a loss year, a negative P/E).

| Metric | Definition |
|---|---|
| `revenue_growth` | Total Revenue (year t) / Total Revenue (year t-1) - 1. Fallback: yfinance Operating Revenue when Total Revenue is missing, logged; both years use the same row. |
| `eps_growth` | Diluted EPS t / t-1 - 1 from the latest 10-K on SEC EDGAR (basic if diluted is missing; both years use the same kind). Fallback: yfinance net income to common / year-end ordinary shares, logged. EDGAR is used only if its fiscal year ends within 7 days of the yfinance year. |
| `net_margin` | Net Income Common Stockholders / Total Revenue (same fallback as `revenue_growth`) |
| `roe` | Net Income Common Stockholders / year-end Stockholders Equity |
| `debt_to_equity` | (Current Debt + Long Term Debt) / Stockholders Equity. Fallback: yfinance Total Debt (can include leases), logged. |
| `trailing_pe` | Market cap (`fast_info`) / sum of the last 4 quarters of Net Income Common Stockholders. `None` unless all 4 quarters are present. |

Years t and t-1 must be consecutive fiscal years. A fetch fails (section 3) only when the annual income statement or balance sheet cannot be retrieved; a single missing line makes only that metric `None`.

**Negative shareholders' equity.** Equity can be below zero, for example after years of buybacks and dividends larger than the profits kept, or before an IPO when preferred stock is shown outside equity (RDDT in 2022 and 2023). `roe` and `debt_to_equity` are then kept as computed (their sign flips: a loss gives a positive ROE) and get a note (`negative_equity_notes` in `metric_calcs.py`, wording in `NEGATIVE_EQUITY_NOTES`): "Shareholders' equity is negative, so a loss shows as a positive ROE. Read this figure with care." (or "… so a profit shows as a negative ROE. …" when net income is positive), and "Shareholders' equity is negative, so debt to equity is negative and can't be compared." The rule check uses the figure as usual (a pass stays a pass); the note is shown with the rule line, in the past years table and sent to Gemini.

## 5. Operators
`>`, `<`, `>=`, `<=`

## 6. Records

**Holding**
- `ticker` (str), `shares` (float), `avg_cost` (float, USD)
- Adding a ticker that is already held merges the holdings: shares are summed and `avg_cost` becomes the weighted average, `(old_shares*old_cost + new_shares*new_cost) / total_shares`.

**Rule**
- `metric` (str, from `config/metrics.py`), `operator` (str), `value` (float)

**Thesis record**
- `ticker` (str), `version` (int), `status` (str: `"purchased"` or `"considering"`, chosen by the user), `text` (str), `rules` (list of Rule, may be empty), `created` (ISO datetime, UTC with offset)
- Every saved edit creates a new version. Old versions are kept. The latest version of a ticker is the one with the highest `version`.
- Saving with no change does not create a version. No change means: same status, same text after trimming spaces, same rules in any order (values compared as numbers).
- Versions of a ticker run 1, 2, 3, ... with no gaps.
- A thesis with no rules is valid and is shown as "not monitored".

**Demo account:** uses the same Holding and Thesis schemas. There is no separate schema.

## 6a. Thesis validity
A rule states a condition that must stay true. A breach means the condition no longer holds.

Blocking (the thesis cannot be saved):
- Text is empty or only spaces.
- Status is not `"purchased"` or `"considering"`.
- Ticker fails `normalise_ticker`, or is not in the portfolio and `check_ticker` does not confirm it.
- A rule has a missing field, a metric not in `config/metrics.py`, an operator not in section 5, or a value that is not a finite number (booleans, strings, NaN and infinity are rejected).
- Two rules on the same metric contradict each other (no value can satisfy both, e.g. `roe > 0.20` and `roe < 0.10`).

Warnings (shown, saving is allowed):
- A metric with unit `decimal` has a value above 1 or below -1 (above 100% or below -100%).
- A metric with unit `ratio` has a negative value.
- A rule is a duplicate of, or made redundant by, another rule on the same metric.
- Status does not match the portfolio (`"purchased"` but not held, or `"considering"` but held).

Display: users see and type decimal metrics as percentages (15 means 0.15) and ratios as multiples (1.5x). Stored values always use the units in section 1. Display labels and descriptions come from `config/metrics.py`.

`thesis_to_rules` only creates rules from numbers the user wrote. Vague conditions stay in the text.

## 7. Storage
- Portfolio: a JSON list of Holdings in the user data folder (`data/user/`).
- Theses: a JSON list of Thesis records (all versions) in `data/user/theses.json`. On first run it is copied from `data/demo/demo_theses.json`. An existing user file is never overwritten.
- Clearing or resetting the portfolio does not change the theses.
- Fallback cache (section 3): one JSON file per data type and key in `data/cache/` (`<data_type>_<key>.json`). Data types and keys: `price`, `price_history` and `sector` per ticker; `news` per scope and key (ticker, sector or "macro").
- FinBERT scores: `data/cache/finbert_scores.json`, one entry per headline (a hash of the title, with `label` and `score`), so each headline is scored once.
- `data/cache/` is not committed (`.gitignore`).

## 8. Data results

**Price result**
`{"ticker": str, "price": float, "source": "yfinance", "data_mode": str, "as_of": str}`
- `price` is yfinance's `fast_info.last_price` in USD. It has no timestamp of its own, so `as_of` is the time it was retrieved (UTC), as for the market cap in the Fundamentals result. Module `src/data_sources/price.py`.

**Fundamentals result**
`{"ticker": str, "metrics": {<6 metric names>: float | None}, "notes": {<metric name>: str}, "fiscal_year_end": str | None, "history": [{"fiscal_year_end": str, "metrics": {<6 metric names>: float | None}, "notes": {<metric name>: str}}], "source": str, "data_mode": str, "as_of": str}`
- `notes` has an entry only for a metric that is `None` (which data was missing, or which figure was zero), that used a fallback source (e.g. Operating Revenue, Total Debt, EPS from yfinance), or whose shareholders' equity is negative (section 4; added after a fallback note when there is one).
- `source` is `"yfinance + SEC EDGAR"` when EPS came from EDGAR, otherwise `"yfinance"`.
- `as_of` is when the market cap used for `trailing_pe` was retrieved (UTC), since that is the newest data in the result. `fiscal_year_end` is the date of the annual statements.
- `history` holds up to 3 past fiscal years before the latest one (`HISTORY_YEARS`), newest first, from the same yfinance statements (no extra request; Yahoo gives about 4 years). Same formulas as section 4, except: `eps_growth` is always net income to common / year-end ordinary shares (no 10-K lookup per year), `trailing_pe` is `None` (no past market cap), and each year's `notes` only holds the negative-equity notes (section 4). Growth is `None` for the oldest year, or when the year before is not one fiscal year earlier. `[]` when there are no past years or they could not be read (the latest figures are still returned).

**Earnings result**
`{"ticker": str, "upcoming": {"date": str, "time": str | None, "confirmed": bool | None, "eps_estimate": float | None} | None, "history": [{"date": str, "eps_estimate": float | None, "eps_actual": float | None, "surprise": float | None}], "source": str, "data_mode": str, "as_of": str}`
- `history` contains the last 8 reported quarters by default (about two years), newest first, so the latest result can be compared with the same quarter a year earlier. Only quarters with a reported EPS are included.
- `surprise` is Yahoo's `Surprise(%)` divided by 100 (actual minus estimate, relative to the estimate).
- Earnings dates are the calendar day in New York (where US shares trade). `time` is the announcement moment in UTC.
- `upcoming` comes from Yahoo's quote info (`earningsTimestampStart`) when that day is today or later, otherwise from the next unreported row of `get_earnings_dates`. `confirmed` is `True` when Yahoo marks the date as no longer an estimate (`isEarningsDateEstimate` is false), `False` when it is an estimate or a date range, and `None` when Yahoo does not say (for example when the date came from `get_earnings_dates`).
- `None` when there is neither an upcoming date nor a reported quarter.

**Corporate actions result**
`{"ticker": str, "earnings": Earnings result | None, "dividend": {"amount": float | None, "previous_amount": float | None, "change": "raised" | "cut" | "same" | None, "ex_date": str | None, "pay_date": str | None} | None, "split": {"date": str, "ratio": str} | None, "source": "yfinance", "data_mode": str, "as_of": str}`
- `amount` and `previous_amount` are the last two dividends per share in the last 2 years (by ex-date). `change` compares them and is `None` with fewer than two.
- `ex_date` and `pay_date` are the latest announced dates in Yahoo's quote info and can be past or future. Dividend dates are calendar days (Yahoo stamps them at midnight UTC).
- `dividend` is `None` when there was no dividend in the last 2 years and no dividend date in the last year.
- `split` is the latest split in the last 365 days, `ratio` written as "10-for-1" (a reverse split: "1-for-4").
- The whole result is `None` only when Yahoo returned nothing at all (no quote info and no or empty earnings and actions tables, e.g. an unknown symbol). Quote info fields that are `None` are dropped first: for an unknown symbol yfinance still returns `{"trailingPegRatio": None}`.

**Company filings result**
`{"ticker": str, "filings": [{"date": str, "form": str, "items": [str], "labels": [str], "url": str}], "buyback": {"date": str, "text": str, "url": str} | None, "source": "SEC EDGAR", "data_mode": str, "as_of": str}`
- Filings of the last 365 days, newest first, at most 10, of the forms in `config/filing_items.py` (8-K, DEF 14A, SC TO-I, NT 10-K, NT 10-Q, and their amendments). Not included: 424B prospectus supplements, S-3 and S-8 registrations (banks file thousands of structured-note supplements a year), Form 4 insider trades, and Schedule 13D (EDGAR lists a 13D both under the company it is about and under the investor that filed it, e.g. Berkshire Hathaway's own stakes, so the label would be wrong for one of them).
- `items`: the 8-K item codes as filed (e.g. `["3.02", "9.01"]`; `[]` for other forms).
- `labels`: one plain-English label per 8-K item code (item 9.01, the exhibit list, is skipped; an unknown code is "Other company event"), or one label for the form. An amendment adds "(amended)". `url` is the filing's index page on sec.gov.
- `buyback`: a sentence from the press release (exhibits 99.x) of the newest 8-Ks with item 2.02, 7.01 or 8.01 (at most two are opened) that contains a buyback word ("repurchase", "buyback"), an action word ("repurchased", "authorized", "announced", "approved", "program", "returned") and an amount ("$100 million", "670 thousand shares"), skipping lines of financial tables (numbers in brackets) the start of a table ("(In millions)", or three numbers in a row such as "2026 2025 2024"), and footnotes about tables or shares withheld for employee taxes ("withheld", "excludes", "above table", "settle"). Within a press release, a sentence about shares actually bought back ("repurchased", "bought back", "returned") is preferred over one about a plan. A sentence that runs on into a heading or table is cut after the amount where it spills over (an amount followed straight away by a digit or by two capitalised words), or after its last amount if it has no full stop; one longer than 260 characters is cut around the buyback words. Keyword search, so it is shown as "mentioned", not confirmed.
- `filings` is `[]` when EDGAR answered and there were no such filings. The result is `None` without `EDGAR_IDENTITY` in `.env` or when EDGAR fails.

**Next event** (text shown in the All theses table and the Stock page header)
- The nearest of these that is today or later: the upcoming earnings date, the ex-dividend date and the dividend payment date. Filings are past events, so they are not included.
- Text: "Earnings 28 Jan 2027, in 49 days (expected)", "Dividend payment 15 Dec, in 5 days". The year is shown when it is not the current year. "(confirmed)" / "(expected)" follow `confirmed`; nothing is added when it is `None`.
- "No date announced" when Yahoo answered but no date is today or later; "Not available" when the fetch failed.

**Rule check result**
A table with one row per rule: `metric`, `operator`, `target`, `actual`, `status`, `note`.
- `status` is `"pass"` if the rule's condition holds, `"breach"` if it does not, and `"n/a"` if `actual` is `None`. Values are compared exactly as computed (no tolerance; negative values included).
- `note` is the Fundamentals `notes` entry for that metric, or `None`.
- A thesis alert is triggered if any row is `"breach"` (OR logic).
- `check_rules` returns `[]` for a thesis with no rules and `None` when fundamentals are unavailable.
- Result labels for one thesis: `Needs review` (any breach), `Pass with missing data` (no breach, some n/a), `Pass`, `Not monitored` (no rules), `Data unavailable` (no fundamentals).

**Sector result**
`{"ticker": str, "sector": str, "source": "yfinance", "data_mode": str, "as_of": str}`
- `sector` is Yahoo's `info["sector"]` as given. The whole result is `None` when Yahoo gives none. Yahoo gives no timestamp for it, so `as_of` is the retrieval time (UTC).

**Price history result**
`{"ticker": str, "closes": [{"date": str, "close": float}], "source": "yfinance", "data_mode": str, "as_of": str}`
- About 5 years of daily adjusted closes (dividends and splits included), oldest first. Newer listings have fewer. `as_of` is the last close's date at 00:00 UTC.
- Adjusted closes are revised when a dividend is paid, so a fallback copy can differ slightly from a fresh fetch.
- `slice_period(closes, period)` (pure) cuts a period from it. Periods: 1M, 3M, 6M, YTD, 1Y, 3Y, 5Y. YTD starts from the last close of the previous year. A period longer than the history shows what exists.

**Comparison result**
`{"ticker": str, "period": str, "symbols": {"sector": str | None, "market": "SPY"}, "series": [{"date": str, "stock": float, "sector": float | None, "market": float | None, "relative_to_sector": float | None}], "returns": {"stock": float, "sector": float | None, "market": float | None, "vs_sector": float | None, "vs_market": float | None}, "missing": [str], "source": "yfinance", "data_mode": str, "as_of": str}`
- Built (`build_comparison`, pure) from three price histories: the stock, its sector ETF (`config/sector_etfs.py`) and SPY. A benchmark whose history fails, has fewer than 2 dates in common with the stock, or a sector with no ETF, is left out: its values are `None` and its name is in `missing` ("sector" or "market").
- Dates are those in the stock series and every benchmark still shown. All lines start at 100 on the first such date. `relative_to_sector` is stock / sector, rebased to 100.
- Returns are decimals over the period. `vs_*` is the stock return minus the benchmark return.
- `data_mode` is "fallback" if any history used is a fallback. `as_of` is the oldest of them.
- `None` only when the stock's own history fails.

**Article record**
`{"title": str, "summary": str, "url": str, "source": str, "published": str, "related": [str], "sentiment": {"label": "positive" | "negative" | "neutral", "score": float} | None}`
- `published` is an ISO datetime in UTC with offset.
- Sentiment is FinBERT (`ProsusAI/finbert`, run locally with `transformers`) on the title only. `score` = P(positive) - P(negative), -1 to 1. `label` is the most likely class. Provider scores are not used.
- The model is loaded the first time a headline has no kept score. When it cannot be loaded or scoring fails, `sentiment` stays `None` (the article is still returned) and loading is tried again after 5 minutes.

**News result**
`{"scope": "company" | "industry" | "macro", "key": str, "articles": [Article], "source": str, "data_mode": str, "as_of": str}`
- `key` is the ticker, the sector or "macro". `source` is "Finnhub" or "Marketaux". Newest first. Articles come back without sentiment; `add_sentiment` fills it in.
- `as_of` is the newest article's `published`, or the retrieval time when `articles` is `[]`.
- `[]` means the API answered and nothing was relevant. `None` means a missing key, a failed call or a used-up quota. With a missing key the result is `None` and no saved copy is used; after a failed call the fallback rule of section 3 applies.
- Company: Finnhub company news for the last `NEWS_LOOKBACK_DAYS` (5) days, at most 6 (`MAX_COMPANY_ARTICLES`). Finnhub is asked for the dotted symbol (`BRK.B`); `related` is Finnhub's comma-separated list converted to tickers (`BRK-B`). Kept only when (a) the ticker is in `related`, (b) `related` has at most `MAX_RELATED_TICKERS` (3) tickers, and (c) `match_name(company_name(ticker))` is in the title or summary, or the ticker is a whole uppercase word in the title. `match_name` is the name without the SEC state suffix, a leading "The" and legal endings (Inc., Corp., Co., Ltd., plc, LLC, LP ...), so "Apple Inc." matches "Apple". When `company_name` is `None`, (c) is skipped. Duplicate URLs and titles are removed.
- Industry: Marketaux with `industries` = the sector, `countries` = us, `language` = en, `limit` = 3 (the free plan maximum), at most 3 (`MAX_INDUSTRY_ARTICLES`). `related` is the article's entity symbols. No further filter.
- Macro: Finnhub general news, at most 10 (`MAX_MACRO_ARTICLES`). Not shown in the app yet. Never sent to Gemini.
- Request errors are reduced to their type and HTTP status, so an API key never reaches the log.

**Sentiment summary** `{"score": float | None, "count": int}`: mean score of the articles that have one. `score` is `None` when `count` < `MIN_SENTIMENT_ARTICLES` (3).

## 9. Functions

| Function | Input | Output |
|---|---|---|
| `initialize_portfolio()`    | none    | bool                                         |
| `validate_holding(holding)` | Holding | tuple |
| `reset_portfolio_to_demo()` | none    | bool                                         |
| `normalise_ticker(ticker)`  | str     | str or None                                  |
| `check_ticker(ticker)`      | str     | TickerCheck {symbol, status, detail, name}. `name` is Yahoo's `longName` from the same chart metadata, or None |
| `company_name(ticker, fetch=True)` | str, bool | str or None: the `name` of a valid ticker, from the `check_ticker` session cache. `fetch=False` never goes to the network. After a provider failure the name is not asked for again for 5 minutes (`NAME_RETRY_SECONDS`) |
| `validate_ticker(ticker)` | str | bool |
| `get_price(ticker)` | str | Price result or None |
| `get_fundamentals(ticker)` | str | Fundamentals result or None |
| `get_annual_eps(ticker)` | str | {kind, eps, eps_previous, fiscal_year_end} from the latest 10-K, or None |
| `get_earnings(ticker)` | str | Earnings result or None |
| `get_corporate_actions(ticker)` | str | Corporate actions result or None |
| `get_company_filings(ticker)` | str | Company filings result or None |
| `check_rules(rules, fundamentals)` | list of Rule, Fundamentals result | rule check table, or None |
| `has_breach(table)` | rule check table | bool |
| `overall_result(table)` | rule check table or None | result label str |
| `describe_row(row)` | one rule check row | str |
| `load_portfolio()` | none | list of Holding, or None if the file is missing or invalid |
| `save_portfolio(holdings)` | list of Holding | bool |
| `add_holding(holding)` | Holding | merged list of Holding |
| `load_theses()` | none | list of Thesis record, or None if the file is missing or invalid |
| `initialize_theses()` | none | bool |
| `validate_thesis(draft)` | {ticker, status, text, rules} | tuple |
| `save_thesis(ticker, text, rules, status)` | str, str, list of Rule, str | new Thesis record, the unchanged latest record if nothing changed, or None |
| `get_latest_thesis(ticker)` | str | Thesis record or None |
| `status_mismatch(ticker, status, held)` | str, str, set of tickers on the Portfolio page | message with the fix, or None |
| `clear_theses()` | none | bool |
| `reset_theses_to_demo()` | none | bool |
| `thesis_to_rules(text, ticker)` | str, str | `{"rules": [Rule], "dropped": [{"rule": str, "kind": str, "reason": str, "detail": str or None}], "ignored": [str], "notes": [str]}` or None (section 13) |
| `explain_breach(thesis, check_table, fiscal_year_end=None, history=None, events=None, news=None)` | Thesis record, rule check table, optional ISO date, optional lists of lines from `history_lines`, `event_lines` and `news_lines` | `{"what_changed": str, "why_it_matters": str, "look_next": str}` or None (section 13) |
| `gemini_key_present()` | none  | bool        |
| `call_gemini(prompt, system=None, json_output=False, temperature=None)` | str, optional system message, JSON reply, temperature | str or None. Without the optional arguments the call is unchanged. A 503 (busy) or 429 (rate limit) error is tried once more after `RETRY_WAIT_SECONDS` (2); other errors are not retried (section 13). |
| `last_failure()`, `forget_failure()` | none | `last_failure`: why the last `call_gemini` of this session returned None: `BUSY` ("busy", still 503/429 after the retry), `FAILED` ("failed", anything else) or None (it returned text). `forget_failure` clears it before a feature that may not call Gemini. |
| `is_busy(exc)` | exception | bool: the error's `code` is 429 or 503, or its message has "503", "429", "UNAVAILABLE" or "RESOURCE_EXHAUSTED" |
| `display_name(ticker)` | str | str or None: the company name shown next to a ticker on every page. The SEC list name (`company_list`) first, as the SEC writes it (some are in capitals, "MICROSOFT CORP"), else `company_name(ticker, fetch=False)`. Never fetches, so no name is missing while a page loads and a ticker has the same name everywhere. |
| `get_sector(ticker)` | str | Sector result or None |
| `get_price_history(ticker)` | str | Price history result or None |
| `slice_period(closes, period)` | list, str | list (pure) |
| `build_comparison(ticker, period, stock, sector, market, sector_symbol=None)` | str, str, Price history result or None (three times), optional ETF symbol | Comparison result or None (pure) |
| `get_company_news(ticker)` | str | News result or None |
| `get_industry_news(sector)` | str | News result or None |
| `get_macro_news()` | none | News result or None |
| `add_sentiment(articles)` | list of Article | list of Article (new list; the input is not changed) |
| `sentiment_summary(articles)` | list of Article | Sentiment summary |
| `finnhub_key_present()`, `marketaux_key_present()` | none | bool |
| `news_lines(company, industry)` | News result or None, News result or None | list of str |

New modules: `config/news.py`, `config/sector_etfs.py`, `src/data_sources/price.py`, `sector.py`, `price_history.py`, `news.py`, `src/storage/fallback_cache.py`, `src/analysis/news_filter.py`, `comparison.py`, `src/data_sources/sentiment.py`, `src/ui/live_cache.py`, `stock_page.py`, `stock_chart.py`, `news_tab.py`, `holding_cards.py` (replaced by `portfolio_table.py`, see section 14).

`config/news.py` (all news constants): `NEWS_LOOKBACK_DAYS` 5, `MAX_COMPANY_ARTICLES` 6, `MAX_INDUSTRY_ARTICLES` 3, `MAX_MACRO_ARTICLES` 10, `MAX_RELATED_TICKERS` 3, `MIN_SENTIMENT_ARTICLES` 3, `GEMINI_COMPANY_LINES` 3, `GEMINI_INDUSTRY_LINES` 2, `FINBERT_MODEL` "ProsusAI/finbert".

`config/sector_etfs.py` (`SECTOR_ETFS`, `MARKET_BENCHMARK` = SPY, `sector_etf(sector)`): Technology XLK, Financial Services XLF, Energy XLE, Healthcare XLV, Consumer Cyclical XLY, Consumer Defensive XLP, Industrials XLI, Basic Materials XLB, Utilities XLU, Real Estate XLRE, Communication Services XLC. An ETF is a proxy for the whole sector, not for a narrow industry.

**Helper functions** (pure, no network; used by the functions above)

| Module | Functions | Purpose |
|---|---|---|
| `src/analysis/metric_calcs.py` | `number`, `ratio`, `growth`, `ttm_sum`, `total_debt`, `is_one_year_apart`, `is_same_period`, `pick_eps_pair`, `iso_date`, `negative_equity_notes` | The section 4 formulas and date checks |
| `src/data_sources/filings.py` | `annual_eps_facts` | Consolidated annual EPS facts from a 10-K |
| `src/validation/thesis_rules.py` | `clean_status`, `clean_text`, `clean_rule`, `find_contradiction`, `rule_warnings` | The section 6a validity rules |
| `src/validation/thesis_rules.py` | `is_percent`, `to_display`, `from_display`, `format_value`, `format_actual`, `format_rule` | Units and wording shown to users (section 6a display, section 10) |
| `src/analysis/event_calcs.py` | `market_day`, `utc_day`, `utc_time`, `earnings_history`, `upcoming_earnings`, `dividend_summary`, `split_ratio`, `recent_split`, `upcoming_events`, `next_event`, `short_date`, `days_until`, `confirmation_tag`, `filing_labels`, `buyback_sentence` | The section 8 earnings, corporate actions and filings rules |
| `src/ui/calendar_links.py` | `google_link`, `outlook_link`, `ics_text`, `ics_calendar` | "Add to calendar" links and .ics files (section 11) |
| `src/analysis/alerts.py` | `earnings_soon`, `important_filings`, `earnings_when`, `earnings_text`, `filing_text`, `alert_text`, `breached_rules`, `ticker_alerts`, `alert_count`, `review_order` | The section 12 alert rules and wording |
| `src/storage/thesis_store.py` | `latest_by_ticker` | Latest version of each thesis (all pages and the sidebar) |
| `src/storage/fallback_cache.py` | `save_fallback`, `load_fallback` | Saved copies (section 3) |
| `src/llm/thesis_to_rules.py` | `SYSTEM_MESSAGE`, `written_numbers`, `written_value`, `number_written`, `number_word`, `sentences`, `unused_sentences`, `check_proposals` | The section 13 rule checks on Gemini's proposals |
| `src/llm/explain_breach.py` | `SYSTEM_MESSAGE`, `gap_text`, `event_lines`, `news_lines`, `facts`, `foreign_numbers`, `read_parts` | The facts Gemini receives, and the checks on its reply |
| `src/data_sources/company_list.py` | `company_list`, `clean_name`, `display_name`, `option_label`, `picker_options`, `ticker_from_option` | The company pickers (New thesis, Add a stock) and the company names shown next to tickers (section 10) |
| `src/analysis/rule_history.py` | `year_label`, `history_table`, `cell_text`, `negative_equity_footnote`, `history_summary`, `history_lines` | The past years of a rule check (section 10) |
| `src/data_sources/fundamentals.py` | `_year_metrics`, `_history` | The `history` of the Fundamentals result (section 8) |
| `src/analysis/comparison.py` | `PERIODS`, `period_start`, `rebase`, `slice_period`, `build_comparison` | The Comparison result (section 8) |
| `src/analysis/news_filter.py` | `match_name`, `related_tickers`, `drop_duplicates`, `is_relevant`, `keep_relevant` | The company news relevance rules (section 8) |
| `src/data_sources/sentiment.py` | `sentiment_from_probabilities` (and `add_sentiment`, `sentiment_summary` above) | FinBERT scoring and the stored scores (sections 7 and 8) |
| `src/ui/thesis_ai.py` | `merge_rules`, `dropped_message`, `suggestion_messages` | Adding suggested rules to the table and the messages about them |
| `src/ui/events_tab.py` | `calendar_event` | Title and text of the calendar event for one coming-up event (section 11) |
| `config/filing_items.py` | `FILING_FORMS`, `FORM_LABELS`, `ITEM_LABELS` | Which SEC forms are fetched and their labels (single source, like `config/metrics.py`) |

**UI functions and keys used across files**

| Module | Names | Purpose |
|---|---|---|
| `src/ui/live_cache.py` | `NotLive`, `require_live`, `live_or_kept`, `forget` | Cached fetches that never keep a failure or a saved copy as fresh (section 10) |
| `src/ui/stock_chart.py` | `history_for`, `price_for`, `sector_for`, `refresh`, `render_stock_chart`, `missing_notes`, `returns_frame`, `rebased_figure`, `relative_figure`; key `stock_chart_period` | Cached price, price history and sector, and the Overview chart |
| `src/ui/news_tab.py` | `render_news_tab`, `company_news_for`, `industry_news_for`, `refresh`, `sentiment_badge`, `summary_text` | The News tab; the two `*_for` functions return News results with sentiment from the same caches (used by Explain with AI) |
| `src/ui/navigation.py` | `PAGE_KEY` ("page"), `PORTFOLIO_PAGE`, `STOCK_PAGE`, `THESIS_PAGE`, `SELECTED_TICKER_KEY` ("selected_ticker"), `STOCK_TAB_KEY` ("stock_tab"), `STOCK_TABS`, `OVERVIEW_TAB`, `THESIS_TAB`, `RULE_TAB`, `EVENTS_TAB`, `PREFILL_KEY` ("thesis_prefill_ticker"), `PENDING_PAGE_KEY` ("pending_page"); `open_stock(ticker, tab=OVERVIEW_TAB)`, `write_thesis(ticker)`, `request_page(page, ticker=None, tab=None)`, `apply_requested_page()` | Moving between pages (section 14). `open_stock` and `write_thesis` are button callbacks; `request_page` is for code that runs after the navigation radio is drawn (after a save), and app.py applies it before the radio on the next run |
| `src/ui/stock_page.py` | `render_stock_page`, `alert_badges(ticker, actions, today)`; `LAST_TICKER_KEY` ("last_stock") | The Stock page |
| `src/ui/portfolio_table.py` | `render_portfolio_tables`, `portfolio_rows`, `watchlist_rows`, `thesis_label`, `by_urgency`, `action`, `mismatch_note`, `shares_text`, `money`; `CHECKING`, `NO_THESIS`, `ORDER` | The Portfolio and Watchlist tables (section 14) |
| `src/ui/company_picker.py` | `render_company_picker(options, pick_key, typed_key, help_text, typed_in_expander=True)`, `prefill(ticker, companies, options, pick_key, typed_key)` | The "Company or ticker" picker shared by New thesis and Add a stock (section 10) |
| `src/ui/input_pages.py` | `render_portfolio_page`, `render_add_stock`, `render_manage_portfolio`, `removed_text`; keys `PICK_KEY` ("add_company_pick"), `TYPED_KEY` ("add_typed_ticker"), `REMOVE_KEY` ("remove_holding") | The Portfolio page (section 14) |
| `src/ui/thesis_pages.py` | `render_editor`, `render_rule_check_tab`, `render_lazy`, `show_flash`; keys `PICK_KEY` ("thesis_company_pick"), `TYPED_KEY` ("thesis_typed_ticker") | The thesis form and views reused by the Stock page; the saved-thesis messages |
| `src/ui/thesis_overview.py` | `render_overview`, `open_clicked(tickers)`, `action_label(result)`; key `CLICK_KEY` ("all_theses_open") | The All theses table; the Review / Open button of a row opens the stock |
| `src/ui/results_pages.py` | `ticker_needs_fetch`, `figures_for`, `refresh` | Fundamentals for any ticker, and Refresh now |

## 10. Rule checking in the app
- The Thesis page checks the latest saved version of every thesis each time it opens, one ticker at a time from the top of the list. Theses without rules are not fetched. The progress bar, the spinner and the "Rules checked at" time only change when something has to be fetched, so other clicks (which rerun the page) do not show them.
- Fundamentals are cached for 1 hour with `st.cache_data` in the UI layer (`src/ui/results_pages.py`). A failed fetch (`None`) is not cached; it is retried after 5 minutes or when the user presses "Refresh now", which also clears the cache. `figures_for(ticker)` gives the same fundamentals for any ticker (used by the Stock page Overview), with a spinner only when it has to fetch.
- Annual EPS from SEC EDGAR (`get_annual_eps`) is kept for 24 hours in memory in `src/data_sources/filings.py`, because it only changes with a new 10-K and the download is the slowest step. "Refresh now" does not clear it. Only found results are kept; a lookup that found nothing is tried again next time. A kept EPS from an older fiscal year is never mixed with newer statements (the 7-day rule in section 4 falls back to yfinance EPS).
- The "All theses" table is shown straight away and each row's result fills in as its check finishes. Until then a row shows its result from the previous check in grey, or "Checking..." if it has none. The alerts above the table also stay up from the previous check and only change when a result changes. It shows one result label per thesis (section 8). An alert lists every thesis that needs review.
- Measured values are shown with 2 decimals (8.39%, 38.42x); rule thresholds are shown as typed. Comparisons always use the full value.
- Position: Held (purchased, on the Portfolio page), Watchlist (considering, not on it), "⚠ Not on Portfolio page" (purchased, not on it) and "⚠ Already on Portfolio page" (considering, on it). For the last two, the Thesis tab of the Stock page shows a warning above the form saying how to fix it (`status_mismatch`), and the Portfolio table shows the label in orange under the stock.
- The Stock page has a "Rule check" tab with the result badge and one line per rule (`describe_row`), including the reason for any `n/a`, and the fiscal year, source, data mode and retrieval time of the figures. The tab is drawn by `render_rule_check_tab` (rule lines, past years, Explain with AI) in `thesis_pages.py`.
- **If these rules had been in place** (`src/ui/past_years.py`, under the rule lines): the thesis's current rules applied to each past fiscal year of `history` (section 8) with the same comparison as `check_rules` (`history_table`). One row per rule, one column per fiscal year, oldest first, labelled by the calendar year in which it ends ("FY2025"); the last column is the rule check itself, marked "(now)", so it always matches the lines above. Cells read "12.09% breach" (green pass, red breach, grey "n/a"). A year whose shareholders' equity was negative keeps its figure and result and gets a star, "41.83% pass*" (`cell_text`, from the year's notes; the latest year from the Fundamentals result's notes), and a caption under the table explains it (`negative_equity_footnote`): "* FY2022 and FY2023: shareholders' equity was negative, so ROE and debt to equity there can mislead (a loss shows as a positive ROE)." The bracket says "a profit shows as a negative ROE" when every starred ROE is negative, and "the sign flips" when they differ or only debt to equity is starred. Gemini's past-years lines add "equity negative" to those years. Under the table one line per rule (`history_summary`):
  - latest year breached: "breached in all N years shown" (every year has a figure and all are breached), "breached in FY2025 only", or "breached for the last N years, since FY2024", followed by "(passed in FY2023)" when the year just before passed; a year without a figure ends the run.
  - latest year passes: "passes now; last breached in FY2023", "passed in every year shown", or "passes now" (no past figure).
  - no latest figure: "no figure for FY2025".
  - then ", improving every year" or ", worsening every year" when the last 3 or more consecutive figures up to the latest all move the same way. Improving means moving the way the rule wants: up for `>` and `>=`, down for `<` and `<=`.
  - A caption says the rules are applied to past annual figures, that past EPS growth uses net income per share from Yahoo (only with an EPS rule), and that P/E has no past figures (only with a P/E rule). Without past years: "No past annual figures for {ticker} right now." Nothing is shown for a thesis without rules or without figures.
- **Thesis page**: "New thesis" (the form below) and "All theses" (the table). An existing thesis is opened from All theses (its Review or Open button) and edited on the Stock page (section 14); there is no "Open a thesis" selector. After a new thesis is saved, the Stock page opens on its Rule check tab (`request_page`), with the saved message and any warnings at the top (`show_flash`). Saving a new version on the Stock page stays there and shows the same messages.
- **New thesis form**: the ticker is chosen in "Company or ticker" (`_pick_ticker` in `thesis_pages.py`, drawn by `render_company_picker` in `company_picker.py`, which Add a stock on the Portfolio page also uses), a select box the user types into: part of a company name or a ticker ("contains" filter), shown as "RIVN · Rivian Automotive, Inc.". The options come from `company_list` (`src/data_sources/company_list.py`): the SEC company and ticker list bundled with edgartools (offline, no key), Nasdaq, NYSE and CBOE only, one entry per valid ticker, the SEC's state suffix removed from names ("/ DE"). Portfolio holdings without a thesis come first, in portfolio order; tickers that already have a thesis are left out (`picker_options`). A ticker that is not in the list (e.g. a newer listing) goes in "Not in the list? Type the ticker" under it, which wins when filled. The box has no "add what I typed" entry on purpose: Enter would pick it and save a company name as a ticker. Saving with neither says "Choose a company or type a ticker first. Nothing was saved."; every ticker is still checked with `check_ticker` on save. If the list cannot be read, a plain "Ticker" box is shown instead. The form does not submit on Enter (`enter_to_submit=False`; Enter would press "Suggest rules from text", the first button). Status options are shown as "Purchased" and "Considering"; the stored values stay lowercase. "Write a thesis for X" (Stock page, Portfolio table, after Add a stock) sets `PREFILL_KEY` (a ticker) with `navigation.write_thesis`: the picker (key `PICK_KEY`) selects that company, or, for a ticker that is not in the list, the typed box (key `TYPED_KEY`) is filled (`prefill`). A ticker that already has a thesis: "X already has a thesis. Open it from All theses below to edit it. Nothing was saved."
- **Company name**: the Stock page header reads "**RIVN** · Rivian Automotive, Inc. · …", All theses has a "Company" column after Ticker, and the Portfolio and Watchlist tables show it after the ticker. Every page uses `display_name` (the SEC list name, as the SEC writes it, else a name Yahoo already gave), so names are never missing while a page loads and never change between pages. The Stock page header asks Yahoo (`company_name`) only for a ticker with no name at all. An unknown name is left out (blank cell).
- **All theses opens a stock**: the first column (pinned, no header) has a button per row, "Review" for a thesis that needs review and "Open" for the others (`action_label`; `st.column_config.ButtonColumn`, key `CLICK_KEY` = "all_theses_open"). It opens that stock on the Stock page on Rule check (`open_clicked`, which reads the clicked row from `st.session_state[CLICK_KEY]["row"]`). The buttons work once the table is complete (after the SEC filings); earlier drawings, while rows fill in, show the same words in grey text (a widget can only be drawn once per run). The caption under the table starts "Review or Open opens the stock on the Stock page."
- The "All theses" table has a "Next event" column (section 8). It fills in row by row after the rule checks, the same way, and shows the previous value in grey until then.
- **Caches and refresh** (`st.cache_data` in the UI layer):

| Data | Kept for | Module | Cleared by "Refresh now" |
|---|---|---|---|
| Fundamentals | 1 h | `results_pages.py` | yes |
| Earnings, dividends, splits | 1 h | `events_panel.py` | yes |
| SEC filings | 6 h | `events_panel.py` | yes |
| Price, price history | 1 h each | `stock_chart.py` | yes |
| Company news | 1 h | `news_tab.py` | yes |
| Industry news | 6 h | `news_tab.py` | no (protects the Marketaux free limit) |
| Sector | 7 days | `stock_chart.py` | no |
| Annual EPS (EDGAR) | 24 h | `filings.py` | no |
| Headline scores for a set of articles | 6 h (the scores themselves stay on disk) | `news_tab.py` | no |

  Macro news is not shown in the app yet and has no cache.
- **Failed fetches and saved copies.** A result that is not live, either a failed fetch (`None`) or a saved copy (`data_mode` "fallback"), is never kept by `st.cache_data` (the cached function calls `require_live` in `src/ui/live_cache.py`, which raises `NotLive`). `live_or_kept` holds that outcome in the session for 5 minutes and then tries a live fetch again, so a saved copy is never shown as fresh for the whole cache time. "Refresh now" clears these holds, so every failed or saved-copy fetch is tried again at once.

## 11. Corporate events in the app
- Earnings, dividends and splits (`get_corporate_actions`) are cached for 1 hour with `st.cache_data` in `src/ui/events_panel.py`; SEC filings (`get_company_filings`) for 6 hours. A failed fetch is not cached; it is retried after 5 minutes or on "Refresh now", which clears both caches.
- For companies whose EDGAR history is split into pages (large banks), only the pages that reach back one year are downloaded. The first load can still take up to about 30 seconds (JPM), so the spinner says so.

**Open thesis layout**: an existing thesis is opened on the Stock page (section 14: header, tabs, lazy Events and News tabs).
- Thesis page navigation: "To change a thesis, open it from All theses. Jump to all theses ↓" above the New thesis form and "↑ Back to top" at the bottom of the page (in-page anchors `all-theses` and `investment-theses`), with smooth scrolling (CSS `scroll-behavior: smooth` on the main area).
- The three sections of the Events tab have a title slightly larger than body text with a line under it (`_heading`), not a Markdown heading, to keep the spacing small.

**Events and filings tab**
- **Coming up**: up to 5 events that are today or later, soonest first (`upcoming_events`): earnings, ex-dividend date and dividend payment date (Yahoo gives no other future corporate dates). Each line shows the weekday, the date with the year and the days left; earnings carry a "Confirmed" or "Expected, not confirmed" badge and the EPS estimate; the ex-dividend date says "Own the shares before this day to receive the next dividend". "No earnings or dividend dates announced yet." when there are none.
- Each coming-up event has a "Calendar" menu: Google Calendar link, Outlook on the web link (Microsoft 365) and an `.ics` file (Apple Calendar, Outlook app and others) with a reminder one day before. With two or more events, "Add all N to calendar (.ics)" downloads one file with all of them. A confirmed earnings date is a one-hour event at the announced time; every other event is all-day. Event text (`calendar_event`): earnings say whether the date is confirmed or may still move and the thesis result when it was added; dividend events give the last dividend per share.
- **Recent activity**: last results against the estimate (green "Beat" / red "Missed" badge), last dividend per share with a "Raised from" / "Cut from" / "Same as" badge and its ex-dividend and payment dates that have passed, any split in the last 12 months, and a buyback sentence ("Mentioned, not confirmed") with a link to the filing. A dividend whose ex-date has passed but whose payment date has not appears in both parts.
- **SEC filings, last 12 months**: newest first, the newest 5 shown and the rest under "N older filings". Filings are always past events.
- All dates show the year ("9 Nov 2026"). One caption at the end gives the sources and retrieval times.

## 12. Alerts
- A thesis has an alert when (a) its rule check result is "Needs review", (b) its next earnings date is 0 to 30 days away (`earnings_soon`, `EARNINGS_SOON_DAYS`), or (c) it has an important SEC filing in the last 30 days (`important_filings`, `RECENT_FILING_DAYS`). Both windows are 30 days because results come once a quarter: a 7 or 14-day window would flag nothing for most of the year. Constants in `src/analysis/alerts.py`. News creates no alerts.
- Important filings (`ALERT_ITEMS`, `ALERT_FORMS` in `config/filing_items.py`): 8-K items 1.01, 1.02, 1.03, 2.01, 2.03, 2.04, 2.05, 2.06, 3.01, 3.02, 3.03, 4.01, 4.02, 5.01, and forms SC TO-I, NT 10-K, NT 10-Q. Not alerts: results (2.02), leadership changes (5.02), bylaws (5.03), vote results (5.07), other announcements (7.01, 8.01) and proxies, which every company files routinely. Only the important items are named in the alert.
- **All theses table**: an "Alerts" column just before "Updated" ("Earnings soon · Private share sale (9 Dec) +2 more"; the earnings date itself is in Next event; the boxes above the table give the details). Order of loading: rule checks, then earnings and dividend dates, then SEC filings (the slowest), each row by row with the previous value greyed out. Above the table, one ticker per line: a red box "Review your thesis. These rules no longer hold:" with each ticker and its breached rules (`breached_rules`; redrawn only when the tickers or rules change, so it does not flicker), a yellow box "Earnings coming up. Review your thesis before the results:" with "JPM in 26 days (5 Jan 2027, confirmed)" (adding "(also needs review)"), and a blue box listing each ticker's important filings.
- **Stock page header** (`alert_badges`): an orange badge "Earnings in 26 days (5 Jan 2027, confirmed): review before the results", and a blue badge "New filing: Private share sale (9 Dec)" (only once the filings are kept, so the line never waits for SEC EDGAR).
- **Sidebar, on every page** (`src/ui/sidebar_alerts.py`): an "Alerts" section between the navigation and the system status. A short summary only, one line per kind with the tickers in `review_order`: "[Needs review] RIVN, RDDT, NVDA", "[Earnings soon] JPM", "[New filing] RIVN", or "Nothing needs your attention right now." Below it a "Review RIVN" button opens the most urgent stock (the first of `review_order`) on the Stock page: `SELECTED_TICKER_KEY` is set and the tab (`STOCK_TAB_KEY`) is "Rule check" if the thesis needs review, otherwise "Events and filings" (`navigation.open_stock`). Under the button: "Opens RIVN on the Stock page. Every alert is listed under All theses on the Thesis page." It uses the same caches as the Thesis page. When nothing has to be fetched (`ready()`: switching tabs or theses, most clicks) it is drawn before the page, so it does not blink; otherwise app.py shows "Checking your theses..." in its slot, draws the page first and the alerts after it, so the page never waits for them. The navigation radio in app.py has `key="page"` so the button can switch pages.
- **Most urgent thesis** (`review_order`): only theses with at least one alert, ordered by (1) needs review first, (2) more kinds of alert first, (3) purchased before considering, (4) nearer earnings date within 30 days, (5) newer important filing, (6) ticker name. Rule 1 comes before rule 2 so that a thesis whose rules no longer hold is never put behind one that only has dates or filings.
- Notifications while the app is closed are not possible (the app runs locally); the calendar files with a reminder one day before cover that.

## 13. Gemini features
Two small tasks, each with a fixed system message, temperature 0, and Python checks before anything reaches the user. Gemini is only called when the user presses a button. Gemini never decides a pass or breach and never computes a number.

**Suggest rules from text (`thesis_to_rules`)**
- Prompt: "Stock: {ticker}\nThesis:\n{text}" (text cut at 4,000 characters). System message (`SYSTEM_MESSAGE`): the 6 metrics with label, description and unit (built from `config/metrics.py`), the allowed operators, that a rule is a condition that should stay true ("I would rethink if the P/E goes above 40" → `trailing_pe <= 40`), how wording maps to operators ("above", "over", "more than", "higher than" → `>`; "at least", "no less than", "a minimum of" → `>=`; "below", "under", "less than", "lower than" → `<`; "at most", "no more than", "a maximum of", "up to" → `<=`), to use only numbers the investor wrote, that a percentage written as a decimal stays as written ("ROE of at least 0.15" → `roe >= 0.15`), that debt to equity written as a percentage is divided by 100 ("keep debt under 20% of equity" → `debt_to_equity < 0.2`), that a statement without a number or about another measure is left out, no advice, and the JSON shape `{"rules": [{"metric", "operator", "value"}]}`. JSON reply mode is on.
- Python checks each proposed rule (`check_proposals`): `clean_rule` (allowed metric, operator, finite number), then the value must be written in the text, ignoring its sign (`written_value`, which reads the numbers in the text with `written_numbers`: each with whether it has "%" or "percent" after it, and whether it is a decimal below 1). Accepted: (a) the value as the investor would write it (15 for 0.15 of a percentage metric, 40 for a multiple); (b) for a percentage metric, the value itself when the text has it as a decimal below 1 without "%" ("0.15"); (c) for debt to equity, a number written with "%": a value equal to it is divided by 100 (Gemini forgot), a value 100 times smaller is kept, and both add a note: "Debt to equity of 20% was read as 0.2x (20% of equity)." Exact duplicates are kept once. A rule that fails is returned in `dropped` as `{"rule", "kind", "reason", "detail"}`: kind `"unsupported"` (not one of the six metrics; detail is its name in words, "free cash flow"), `"invalid"` (the `clean_rule` message), `"words"` (the proposed number is written as a word in the text, found with `number_word` from `NUMBER_WORDS`: one to twelve, fifteen, twenty to ninety in tens, hundred, half; detail is that word) or `"not_written"` (the number is not in the text).
- `ignored` is worked out in Python, so it is the same on every run: the whole sentences of the text that no kept rule came from (`unused_sentences`). A sentence is split at ".", "!" or "?" followed by a space (`sentences`); it is used when one of its numbers is a kept rule's number (as stored, as shown, or times 100). Sentences with a number word are left out when a rule was dropped for that word (its warning covers them). Sentences longer than 200 characters are cut with "...". Trade-off: something without a number inside a sentence that gave a rule ("cloud growth") is not listed.
- Known limitation: numbers must be written as digits ("20%", not "twenty percent" or "one times equity"); number words are not read, so such rules are not added. The button's help and the "nothing found" message say so, and a rule dropped for a number word says which word to change.
- Returns `None` for empty text, a failed call, or a reply that is not a JSON object (JSON inside code fences is accepted).
- **In the form**: a "Suggest rules from text" button under the thesis text (a second form button, so it reads what is typed). It adds the kept rules to the end of the rules table; rules already in the table are not added again; a part-filled row stops it ("… Nothing was added."). Nothing is saved: the user checks the table and presses Save thesis. Messages under the form: "Added N rules from your text, rows X to Y: …. Check them, then press Save thesis." ("Check it" for one rule), each conversion note followed by "Change it in the table if you meant something else.", "N suggested rules were already in the table.", one message per dropped rule (`dropped_message`; warnings first, as they need action): kind "words" as a warning, "Debt to equity < 1x wasn't added because "one" is written as a word. Write it as a digit (1) and press Suggest rules from text again, or add the rule to the table yourself."; "not_written" as a caption, "EPS growth > 10% wasn't added: 10% isn't in your text."; "unsupported", "Free cash flow can't be checked yet, so it wasn't added."; "invalid", "Not added: … (reason)."; then "Kept in your text but not checked, because it has (they have) no number for one of the six metrics: "…"; "…"", or "No numbers for the six metrics were found in your text, so nothing was added. Write numbers as digits, like "revenue growth above 5%"." Without a key: "AI suggestions need a Gemini API key. Add GEMINI_API_KEY to the .env file. You can still add rules by hand." Empty text: "Write your thesis first, then Gemini can suggest rules from it." Failure: "Couldn't reach Gemini right now. Your text is safe. Try again in a minute, or add rules by hand."; when Gemini was still busy after the retry (`last_failure()` is `BUSY`), a warning instead: "Gemini is busy right now. Try again in a minute. Your text is safe."
- The table is rebuilt with the merged rules under a new editor key; after a save it shows the saved rules again.

**Explain with AI (`explain_breach`)**
- Only for a thesis whose result is "Needs review", on the Rule check tab of the Stock page under the past years table, when the user presses "Explain with AI".
- Facts sent (`facts`), all worked out in Python:
  - ticker and status, fiscal year end, the thesis text (cut at 2,000 characters);
  - one line per rule from `describe_row`; each breached rule also gets the gap to its threshold (`gap_text`: "12.00 percentage points" for percentages, "3.20x" for multiples);
  - the past years (`history_lines`: each rule's figure and result per fiscal year, then its `history_summary`);
  - the events (`event_lines`): next earnings date if today or later ("Next earnings: 5 Jan 2027, in 26 days (confirmed)."), the last results against the estimate ("Last results (30 Oct): EPS beat the estimate by 4.5%."), a raised or cut dividend ("Last dividend per share: 0.27, raised from 0.26."), a split in the last 12 months, and the important SEC filings of the last 30 days (section 12), or "No important SEC filings in the last 30 days." when filings were loaded. Events come from the same caches as the Events tab;
  - recent news (`news_lines`): the `GEMINI_COMPANY_LINES` (3) newest company headlines and the `GEMINI_INDUSTRY_LINES` (2) newest industry headlines, under "Recent news (a sentiment word is a reading of the headline, not a fact about the company):". Each line: `Company news, 15 Dec, Yahoo: "headline". Sentiment reading: positive.` (short date without year, source when known, double quotes in the headline changed to single quotes; the sentiment is a word, never the score, and is left out when the headline is not scored). The News results come from `company_news_for` and `industry_news_for` (the same caches as the News tab, with sentiment). No lines when a key is missing or the fetch failed.
- System message: reply with JSON `{"what_changed", "why_it_matters", "look_next"}`, each 1 or 2 plain sentences: which rules no longer hold, by how much and since when; how that affects the investor's own reasons; what to check next, taken from the facts (the next earnings date, a recent filing, a recent headline, the latest annual report, or whether the threshold still fits). Only numbers from the facts or thesis, written as given; no new calculations or counting of years; no prices, targets or forecasts; no buy, sell or hold advice; no markdown. A headline tells what was reported: describe what it reported and never repeat its forecasts or price targets; a sentiment word is a program's reading of the headline, not a fact about the company. JSON reply mode is on, temperature 0.
- Python checks the reply: it must be a JSON object with the three parts as non-empty text (`read_parts`, JSON inside code fences accepted), and every number in any part must appear in the facts (`foreign_numbers`); otherwise it is not shown and the reason is logged. Numbers in headlines are in the facts, so they pass only when Gemini writes them as given.
- Returns `None` when nothing is breached (no call is made), the call fails, or the reply fails a check. The app says which (`last_failure()`, cleared with `forget_failure()` before the call): Gemini still busy after the retry, "Gemini is busy right now. Try again in a minute." (`BUSY_MESSAGE`); any other failed call, "Couldn't reach Gemini right now. Try again in a minute." (`NOT_REACHED`); Gemini answered but the answer failed a check, "The explanation used numbers that are not in your figures, so it was not shown. Press Explain with AI to try again." (`NOT_SHOWN`). Nothing is kept, so the button works again.
- The answer is kept for the session per (ticker, thesis version, data retrieval time), so switching tabs does not call Gemini again. It is shown in a box headed "Why {ticker} needs review" with the three parts under "What changed", "Why it matters for your thesis" and "What to look at next", and a caption (`NEWS_NOTE`): "Recent company and industry headlines are part of the facts when they are available. A sentiment word is a reading of a headline, not a fact about the company." The first press can take longer when headlines still have to be scored (the model loads once).

## 14. Portfolio page and Stock page
- Navigation (`src/ui/navigation.py`): `PAGES` is Portfolio, Stock, Thesis. The page is in `st.session_state[PAGE_KEY]` (`"page"`, the navigation radio), the Stock page's ticker in `SELECTED_TICKER_KEY` (`"selected_ticker"`) and its tab in `STOCK_TAB_KEY` (`"stock_tab"`). Buttons use the callbacks `open_stock(ticker, tab)` (default tab Overview) and `write_thesis(ticker)`; code that runs after the radio is drawn (after a form is saved) uses `request_page`, applied by app.py at the start of the next run (`apply_requested_page`).

**Portfolio page** (`input_pages.py`, `portfolio_table.py`), top to bottom:
- "Your portfolio", then **Add a stock**: an expander (closed, open when the portfolio is empty) holding a form with the same "Company or ticker" picker as New thesis (`render_company_picker`; watchlist stocks first; the typed box "Not in the list? Type the ticker" is shown in the open because an expander cannot hold another), "Shares" and "Average cost (USD)" (empty until typed) and "Add stock". The form does not submit on Enter (`enter_to_submit=False`) and is cleared after a submit. No company: "Choose a company or type a ticker first. Nothing was added."; otherwise `validate_holding` and its messages, then `add_holding` (same ticker: shares summed, cost averaged) and `save_portfolio`. After a save: "X added to your portfolio." with a button "Write a thesis for X" (optional; opens New thesis with X filled in), or "Open X" when X already has a thesis.
- **Portfolio table**: one row per holding: "**TICKER** · name" (`display_name`; a thesis whose status does not match the portfolio adds an orange note, `mismatch_note`: "⚠ Thesis says Considering" for a holding, "⚠ Thesis says Purchased" for a watchlist stock, with a tooltip saying what is wrong and to change the status on the stock's Thesis tab. The Thesis page's "⚠ Already on Portfolio page" would read oddly on the Portfolio page itself), Shares (`shares_text`: up to 4 decimals, no trailing zeros, "12.5"), Avg cost and Cost basis (shares x average cost; `money`: "$4,000.00", the "$" escaped for Markdown), the thesis badge and one button. Rows are ordered by `ORDER`: Needs review, Data unavailable, Pass with missing data, Pass, Not monitored, Checking…, No thesis yet (the same label keeps portfolio order). Buttons (`action`): "Review" (Needs review; opens the Stock page on Rule check), "Write thesis" (no thesis; `write_thesis`), "Open" (anything else; Stock page on Overview).
- **Watchlist table**: every latest thesis whose ticker is not held ("considering", and "purchased" theses that are not on the Portfolio page): Stock, Status ("Considering" / "Purchased"), thesis badge, Review or Open.
- **Results**: a thesis whose result is kept shows it at once. A thesis whose figures still have to be fetched shows "Checking…" (`CHECKING`) and the tables are redrawn as each check finishes (`check_thesis`, the same caches as the Thesis page and the sidebar, so nothing is fetched twice). The buttons are drawn in the last drawing only (a button can be drawn once per run).
- **Manage portfolio** (expander at the bottom): "Remove holdings" (a multiselect "Holdings to remove", key `REMOVE_KEY`, and "Remove", disabled until one is chosen: "Removed KO (60 shares at $58.00). Add it again to undo. Its thesis, if any, is kept.", or for several "Removed KO (…), XOM (…). Add them again to undo. Their theses, if any, are kept." (`removed_text`); to change shares or cost, remove the holding and add it again), and, behind the confirm checkbox, "Clear portfolio" and "Reset to demo portfolio".

**Stock page**
- Ticker selector at the top of the page: holdings in portfolio order, then watchlist theses, shown as "AAPL · Apple Inc." (`display_name`). The stock opened last is remembered (`LAST_TICKER_KEY`, `"last_stock"`) and shown again when the page is opened later. Messages after saving a thesis are shown above it (`show_flash`).
- **Header**: "**AAPL** · Apple Inc. · Technology · Price $214.12 (17 Dec 2026, 08:40 UTC)", a second line "Rule check [badge] · Next event: …", and a third line with the alert badges (section 12, `alert_badges`) when there are any. The price is `get_price` through `price_for` (1 hour), with ", saved copy" when it is a fallback and "Price not available" when there is none. The badge is "No thesis yet" for a stock without a thesis.
- **Tabs**: Overview, Thesis, Rule check, Events and filings, News, Thesis history (`STOCK_TABS`; the selected tab is kept in `st.session_state[STOCK_TAB_KEY]`, `"stock_tab"`). The Thesis tab is the thesis form (`render_editor`) with the status mismatch warning above it; Rule check is `render_rule_check_tab`; Thesis history lists the saved versions (`render_history`). Overview, Thesis, Rule check and Thesis history run always, so unsaved edits in the form survive switching tabs; Events and News are lazy (`render_lazy`: they run only while selected, with an empty 600-pixel placeholder otherwise, so the page never waits for SEC filings or news).
- **Overview**:
  - A period selector (1M, 3M, 6M, YTD, 1Y, 3Y, 5Y; default 1Y; key `stock_chart_period`), a Plotly chart of the stock, its sector ETF and SPY rebased to 100, a returns table (Return and "{ticker} minus this", in percentage points), and a relative-strength chart (stock / sector ETF). Changing the period downloads nothing: each price history is cached once and cut with `build_comparison`.
  - Captions: a warning when the data is a saved copy; one sentence for each benchmark that is missing (no ETF for the sector, sector not loaded, no usable history or too few shared dates); a note when the shared history starts later than the period; the source and dates, and that the sector ETF is a proxy for the whole sector.
  - "Current figures": the six metrics' latest values (2 decimals) with their notes, and a caption with the fiscal year, source, data mode and retrieval time (`figures_for`).
- **Thesis tab for a stock with no thesis**: a "Write a thesis for X" button. It opens the Thesis page with the ticker filled in on New thesis (`write_thesis`, `PREFILL_KEY`, section 10). Rule check and Thesis history say there is no thesis yet; Events and News work for any ticker.
- **News tab** (`news_tab.py`): "Company news · {ticker}" and "Industry news · {sector}", each with a sentiment line and the articles.
  - The sentiment line (`summary_text`) reads "Sentiment average: **+0.20** from 4 headlines (-1 is negative, +1 is positive)." or, below `MIN_SENTIMENT_ARTICLES` scored headlines, "Sentiment average: not enough scored headlines (N; at least 3 needed)." There is no word label (no thresholds are defined).
  - Each article: the title as a link, source, date and time (UTC), and a badge with the label and score to 2 decimals (green positive, red negative, grey neutral, "Not scored" in grey).
  - Messages name a missing key ("Add FINNHUB_API_KEY to the .env file.", and the Marketaux equivalent), a failed fetch ("Try 'Refresh now' in a few minutes."), a missing sector, no relevant news in the last 5 days, and, for a saved copy, the date of its newest article.
  - A closing caption states the limits: Finnhub's free plan covers North American companies, Marketaux returns at most 3 articles and matches by sector only, and a score is a reading of the headline, not a fact about the company. News does not create alerts.
- **Refresh row** at the bottom: "Refresh now" calls `results_pages.refresh()` (section 10) and reruns the page.

## Later (dashboard page, new entry in PAGES, not built now)
Portfolio vs SPY, sector allocation, concentration flag, portfolio sentiment, macro panel, earnings strip.
Portfolio comparison result (draft): `{"period": str, "series": [{"date": str, "portfolio": float, "market": float}], "returns": {"portfolio": float, "market": float, "vs_market": float}, "missing": [str], "source": "yfinance", "data_mode": str, "as_of": str}`: value = sum of shares x adjusted close of portfolio holdings, today's shares assumed held through the period.

## .env
Key names are submitted with empty values:
- `GEMINI_API_KEY`: the two Gemini features.
- `FINNHUB_API_KEY`: company and general news.
- `MARKETAUX_API_KEY`: industry news.
- `EDGAR_IDENTITY`: contact (name and email) that SEC EDGAR requires; filings and annual EPS return `None` without it.

A missing key makes only the function that needs it return `None`, and the page names the key to add.
