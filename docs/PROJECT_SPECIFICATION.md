# HoldingsIQ – Project Specification

## 1. Project context
- Course: FIN42330 Python for Financial Data Science. Group project, Section B (AI-powered website, 50% of the project grade).
- Due: Saturday 19 December 2026, 5pm, submitted via Brightspace.
- The website must be built with Streamlit and run with `streamlit run`.
- It must call at least one LLM through its API, using cheaper models. The group uses the **Gemini API**.
- API keys are read from a `.env` file. The submitted `.env` contains the key names with empty values.
- The submission must include `requirements.txt` and a short `README.md` giving the start command.
- The app must handle errors (for example a missing key or a failed API call) without crashing.
- The code must be fully reproducible. The teacher runs the website on their own local device, with internet access and their own API key. It is not hosted and is not production grade.
- Anything that does not work as intended must be documented clearly, noting that a hosted version could overcome it.
- Development language version: **Python 3.14.2**.
- Marking criteria: problem and background 20%, website functionality and use of AI 30%, code quality and reproducibility 20%, creativity and presentation 20%, reflections on AI 10%.
- Every group member must be able to explain the code.

## 2. Product statement
**HoldingsIQ – AI-Powered Investment Intelligence Platform**
Tagline: Stay invested. Stay informed.

HoldingsIQ is an AI-powered investment intelligence platform designed for long-term retail equity investors in the US stock market. The platform aims to help investors continuously monitor and understand the financial performance, business developments and underlying investment rationale of the companies held within their portfolios.

By consolidating company news, industry developments, macroeconomic events, corporate earnings and financial performance indicators, HoldingsIQ transforms fragmented financial information into personalised and understandable investment insights.

Its defining feature, Investment Thesis Tracking, allows investors to document why they purchased or are considering a particular stock and convert their investment reasoning into measurable financial conditions. The platform continuously monitors these conditions against updated financial data and relevant company developments, identifying changes that could challenge the investor's original assumptions.

By combining Python-based financial data analysis with large language models (LLMs), HoldingsIQ helps investors remain informed, evaluate the progression of their investments and periodically reassess whether their original investment rationale remains valid.

Core value proposition: HoldingsIQ does not simply tell investors what happened to the companies they own. It helps them understand whether those developments matter to the reasons they originally invested.

## 3. Current scope (to be built now)
The core flow is: portfolio -> thesis text -> rules -> checks against financial data -> breach alert explained by the LLM.

Current scope includes:
- Portfolio input: US-listed tickers, share quantities and average purchase prices. The portfolio is saved and reloaded.
- Thesis input: the investor writes their investment thesis for each stock as text. The LLM converts it into measurable rules. The user can edit and confirm the rules before they are saved.
- Preservation of thesis versions and revisions.
- Data extraction and validation of tickers and financial metrics.
- Rule checking: each rule is compared with the latest data and returns pass, breach or n/a.
- Detection of threshold breaches and generation of a personalised "Review Your Thesis" explanation by the LLM. Python decides what is breached, and the LLM only explains.
- Earnings dates for portfolio holdings, from yfinance.
- A preloaded demo account (portfolio and theses stored as JSON), so the app does not start blank.

### Approved technical decisions
- Metrics (6): `revenue_growth`, `eps_growth`, `net_margin`, `roe`, `debt_to_equity`, `trailing_pe`.
- Units: decimals (0.10 means 10%).
- Period: latest annual figures for all metrics. The fiscal year-end date is stored with the metrics.
- An unavailable metric is `None`, and its rule result is `n/a`.
- `metrics.py` is the single source of truth for metric names. No other file hard-codes them. More metrics can be added later by editing that file and the data mapping.
- Data sources: yfinance for prices, fundamentals and earnings dates. SEC EDGAR for filings (free, no API key, contact email required in the User-Agent, maximum 10 requests per second), with the `edgartools` library.
- Data is fetched live when the app runs.
- Storage uses JSON/CSV files.
- The LLM (Gemini API) thesis conversion may only use the allowed metrics and must return JSON that is validated.
- `st.cache_data` is used to limit repeated fetching.
- The application must not be built around or overfitted to specific tickers. It must work for any valid US-listed ticker. Demo tickers will be chosen later.

### Known limitations to document
- yfinance is unofficial and can have missing or delayed data.
- Earnings dates are estimates until companies confirm them.
- New filings are only detected when the app runs.
- Single local user with file storage.
- LLM output can be inaccurate, so numbers are computed in Python.

## 4. Original feature set (full vision)
Features not listed in Section 3 belong to the future scope in Section 5.

1. **Portfolio Monitoring**
- Create and manage personal stock portfolios.
- Add US-listed stocks using ticker symbols.
- Record share quantities and average purchase prices.
- Track current market value and unrealised profit/loss.
- Categorise holdings by industry and sector.
- Visualise portfolio allocation across companies and sectors.
- Monitor historical portfolio performance.

2. **Portfolio-Aware News Intelligence**
- Collect relevant financial news for companies within the investor's portfolio.
- Monitor company-specific developments, including earnings, acquisitions, management changes and regulatory developments.
- Track broader industry developments affecting portfolio holdings.
- Monitor relevant macroeconomic developments.
- Categorise news according to its subject and relevance.
- Generate AI-powered news summaries.
- Explain why a particular development matters to the investor and identify potentially affected holdings.

3. **Company Financial Intelligence**
- Monitor key financial indicators for individual portfolio holdings.
- Track revenue and earnings growth.
- Analyse earnings per share (EPS).
- Monitor gross, operating and net profit margins.
- Track return on equity (ROE).
- Monitor debt levels and cash flow.
- Track valuation indicators such as price-to-earnings (P/E) ratios.
- Visualise historical financial performance.
- Use AI to interpret financial trends and identify potential improvements or deterioration in company performance.

4. **Earnings Intelligence**
- Maintain an earnings calendar for portfolio holdings.
- Display upcoming quarterly and annual financial announcements.
- Track historical earnings announcements.
- Compare current financial results with previous quarters and corresponding periods in previous years.
- Analyse changes in revenue, profitability, EPS and other financial metrics.
- Generate AI-powered earnings summaries.
- Highlight significant improvements, deteriorations and developments requiring further attention.

5. **Portfolio Exposure and Industry Intelligence**
- Analyse portfolio allocation across sectors and industries.
- Identify concentration in individual companies and sectors.
- Monitor shared industry and macroeconomic exposures across holdings.
- Identify developments that could affect multiple portfolio companies.
- Analyse relevant economic indicators, including interest rates, inflation and industry-specific trends.
- Generate AI-powered explanations of how broader developments could affect the investor's portfolio.

6. **Investment Thesis Tracking**
- Allow investors to document their original investment rationale for each stock.
- Store qualitative reasoning and quantitative investment conditions.
- Convert investment assumptions into measurable financial thresholds, such as EPS growth, revenue growth, P/E ratios and ROE.
- Continuously monitor relevant financial indicators against predefined conditions.
- Detect when financial thresholds are breached.
- Analyse earnings announcements and company news to identify developments that could challenge or support the original investment thesis.
- Generate personalised "Review Your Thesis" alerts when significant changes are detected.
- Preserve historical investment theses and their revisions to track how the investor's original reasoning evolves over time.

## 5. Future improvements (outside current scope)
- All original features in Section 4 that are not covered by Section 3.
- Automated email and mobile notifications.
- Brokerage account integrations.
- Advanced macroeconomic scenario analysis.
- Automated investment thesis reassessment.
- Conversational AI investment research assistant.
- Multi-user accounts and cloud-based portfolio synchronisation.
- Automatic detection of new filings on a schedule, and database storage (a hosted version).

## 6. Repository structure (scalability guide)
**Purpose:** this structure is given so the AI understands that the group wants a folder layout designed for scalability. New functions and features should be added as new files inside the folder that matches their purpose, so that existing files never need to be moved or renamed.

**The file and folder names below are dummy examples, not final names.** Use them to understand the intent: one folder per kind of work, small single-purpose files, and shared logic reused by importing functions instead of copying code. Do not treat the exact names as fixed, and do not create files from this list without being asked.

```
holdingsiq/
├── app.py
├── requirements.txt
├── README.md
├── .env
├── config/
│   └── metrics.py
├── data/
│   ├── demo/
│   └── user/
├── src/
│   ├── data_sources/
│   │   ├── prices.py
│   │   ├── fundamentals.py
│   │   ├── earnings.py
│   │   └── filings.py
│   ├── validation/
│   │   ├── tickers.py
│   │   └── cleaning.py
│   ├── analysis/
│   │   ├── rule_checker.py
│   │   └── portfolio_stats.py
│   ├── storage/
│   │   ├── portfolio_store.py
│   │   └── thesis_store.py
│   ├── llm/
│   │   ├── client.py
│   │   ├── thesis_to_rules.py
│   │   └── explain_breach.py
│   └── ui/
│       ├── input_pages.py
│       └── results_pages.py
├── tests/
└── docs/
```

Code-size principle: no code file should become very large (for example 1000+ lines). Each file has one purpose, and code is reused by importing functions from the file that owns them.

## 7. Rules for the AI assistant
- Do not assume, infer or conclude anything that is not explicitly written in this document or in the user's chat prompt.
- If something is missing, unclear or undecided, including any design, library, file, structure, field name, function signature or feature detail, ask the user before proceeding. Do not choose for them.
- Do not add features, safeguards, files, libraries or structure that are not written here without asking first.
- Treat Section 3 as the only scope to be built now. Treat Section 5 as out of scope unless the user says otherwise.
- This document gives context about the project and its features. Task-specific instructions will be given in the chat prompt.
- Do not create files or write code unless explicitly asked.
- Keep each code file focused on one purpose and short, and reuse code by importing functions instead of copying them.
- Explain reasoning briefly, because the user must understand and be able to explain the code.
