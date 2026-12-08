# CONTRACT.md – HoldingsIQ Data Contract

Purpose: the agreed names, shapes and rules for data passing between files. Task instructions are given in the chat prompt. If anything here is missing or unclear, ask the user. Do not assume.

## 1. General rules
- Unavailable data or any failure: return `None` and log the error. Never raise to the UI.
- Tickers are trimmed of whitespace and stored uppercase.
- Rates, growth and margins are decimals (0.10 means 10%).
- Dates are ISO strings (`YYYY-MM-DD`). Timestamps are ISO datetime strings.
- Metric names live only in `metrics.py`. No other file hard-codes them.
- The Gemini model and SDK are defined once in the LLM client configuration, not in this contract.
- Python version: 3.14.2.

## 2. Data provenance fields
Every data result (price, fundamentals, earnings) carries these three fields:
- `source`: where the data came from (for example the library or provider name).
- `data_mode`: `"live"` or `"fallback"`.
- `as_of`: the timestamp the data represents, not merely when the code retrieved it. For fallback data, `as_of` keeps the original timestamp of the saved response.

Old data must never be returned as live.

## 3. Fallback cache
- The application builds and maintains its own fallback cache.
- Whenever a live fetch succeeds, the response is saved to a local JSON file.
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

## 5. Operators
`>`, `<`, `>=`, `<=`

## 6. Records

**Holding**
- `ticker` (str), `shares` (float), `avg_cost` (float, USD)
- Adding a ticker that is already held merges the holdings: shares are summed and `avg_cost` becomes the weighted average, `(old_shares*old_cost + new_shares*new_cost) / total_shares`.

**Rule**
- `metric` (str, from `metrics.py`), `operator` (str), `value` (float)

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
- A rule has a missing field, a metric not in `metrics.py`, an operator not in section 5, or a value that is not a finite number (booleans, strings, NaN and infinity are rejected).
- Two rules on the same metric contradict each other (no value can satisfy both, e.g. `roe > 0.20` and `roe < 0.10`).

Warnings (shown, saving is allowed):
- A metric with unit `decimal` has a value above 1 or below -1 (above 100% or below -100%).
- A metric with unit `ratio` has a negative value.
- A rule is a duplicate of, or made redundant by, another rule on the same metric.
- Status does not match the portfolio (`"purchased"` but not held, or `"considering"` but held).

Display: users see and type decimal metrics as percentages (15 means 0.15) and ratios as multiples (1.5x). Stored values always use the units in section 1. Display labels come from `metrics.py`.

`thesis_to_rules` only creates rules from numbers the user wrote. Vague conditions stay in the text.

## 7. Storage
- Portfolio: a JSON list of Holdings in the user data folder.
- Theses: a JSON list of Thesis records (all versions) in the user data folder (`data/user/theses.json`). On first run it is copied from `data/demo/demo_theses.json`. An existing user file is never overwritten.
- Clearing or resetting the portfolio does not change the theses.
- Fallback cache: local JSON files holding the last successful response per data type and ticker.

## 8. Data results

**Price result**
`{"ticker": str, "price": float, "source": str, "data_mode": str, "as_of": str}`

**Fundamentals result**
`{"ticker": str, "metrics": {<6 metric names>: float | None}, "fiscal_year_end": str | None, "source": str, "data_mode": str, "as_of": str}`
- `source` is `"yfinance + SEC EDGAR"` when EPS came from EDGAR, otherwise `"yfinance"`.
- `as_of` is the retrieval time (UTC), because `trailing_pe` uses the current market cap. `fiscal_year_end` is the date of the annual statements.

**Earnings result**
`{"ticker": str, "upcoming": {"date": str, "eps_estimate": float | None} | None, "history": [{"date": str, "eps_estimate": float | None, "eps_actual": float | None, "surprise": float | None}], "source": str, "data_mode": str, "as_of": str}`
- `history` contains the last 8 reported quarters by default (about two years), so the latest result can be compared with the same quarter a year earlier.

**Rule check result**
A table with one row per rule: `metric`, `operator`, `target`, `actual`, `status`.
- `status` is `"pass"` if the rule's condition holds, `"breach"` if it does not, and `"n/a"` if `actual` is `None`.
- A thesis alert is triggered if any row is `"breach"` (OR logic).

## 9. Functions

| Function | Input | Output |
|---|---|---|
| `initialize_portfolio()`    | none    | bool                                         |
| `validate_holding(holding)` | Holding | tuple |
| `reset_portfolio_to_demo()` | none    | bool                                         |
| `normalise_ticker(ticker)`  | str     | str or None                                  |
| `check_ticker(ticker)`      | str     | TickerCheck {symbol, status, detail}         |
| `validate_ticker(ticker)` | str | bool |
| `get_price(ticker)` | str | Price result or None |
| `get_fundamentals(ticker)` | str | Fundamentals result or None |
| `get_earnings(ticker)` | str | Earnings result or None |
| `check_rules(rules, fundamentals)` | list of Rule, Fundamentals result | rule check table, or None |
| `load_portfolio()` | none | list of Holding |
| `save_portfolio(holdings)` | list of Holding | bool |
| `add_holding(holding)` | Holding | merged list of Holding |
| `load_theses()` | none | list of Thesis record |
| `initialize_theses()` | none | bool |
| `validate_thesis(draft)` | {ticker, status, text, rules} | tuple |
| `save_thesis(ticker, text, rules, status)` | str, str, list of Rule, str | new Thesis record, the unchanged latest record if nothing changed, or None |
| `get_latest_thesis(ticker)` | str | Thesis record or None |
| `clear_theses()` | none | bool |
| `reset_theses_to_demo()` | none | bool |
| `thesis_to_rules(text, ticker)` | str, str | list of Rule or None |
| `explain_breach(thesis, check_table)` | Thesis record, rule check table | str or None |
| `gemini_key_present()` | none  | bool        |
| `call_gemini(prompt)`  | str   | str or None |