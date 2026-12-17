# AI reflection log

Concrete cases from building HoldingsIQ with an AI coding assistant, for the "reflections on AI" part of the report. Each case says what happened, how it was caught and what it shows. The first tables cover the news, sentiment, price comparison and Stock page features; the section "Rule checking, events, Gemini features and the pages" covers the rest. The group should use its own words in the report.

## How the work was organised

- A written **contract** (`docs/CONTRACT.md`) fixed the names and shapes of all data passed between files, and the **specification** told the assistant not to assume anything and to ask before deciding. In practice the assistant proposed, a group member approved or changed, and only then was code written.
- The assistant wrote code and tests in a sandbox with no internet, so its tests used stand-ins for Yahoo, Finnhub, Marketaux and Streamlit. Every feature was then run by a group member on a real computer with real keys.

## Where AI helped

| Case | What happened | What it shows |
|---|---|---|
| Key leaking into error text | The assistant noticed that the `requests` library puts the full web address, including the API key, in its error messages, which would have written the key to the log. It replaced such errors with only the error type and status code, and tested that the key never appears. | AI can anticipate problems that are easy to miss, but a person still has to read what it wrote. |
| Stale data kept as fresh | While designing the caches, the assistant saw that Streamlit's cache would keep a saved copy (used because the live fetch failed) for the whole cache time, so old data could look fresh for hours. It added a rule: a failed fetch or a saved copy is never cached and is retried after 5 minutes. | The contract rule "old data must never be returned as live" had to be enforced in the screen layer as well as in the data functions. |
| Tests with stand-ins | For each module the assistant wrote and ran tests with fake data: filter rules, failure and saved-copy paths, sentiment scoring, chart layout, page flows. | Useful for logic and edge cases, but not proof that the real services behave the same way (see below). |
| Structure and consistency | Splitting the Thesis page into reusable pieces let the same views appear on the Stock page without copying code. | Clear file responsibilities made AI-generated changes small and easy to review. |

## Where AI fell short, or needed correcting

| Case | What happened | How it was caught | What it shows |
|---|---|---|---|
| Source dropped after testing | The first plan used Alpha Vantage news sentiment. A real call returned a message that the endpoint is premium only, so it was dropped for Finnhub, Marketaux and a local FinBERT model. | Running the real API | A plan that looks right on paper can fail on a provider's plan limits. AI cannot know current plan limits unless it checks. |
| A contract rule that could not work | The contract said a news article is relevant if the cleaned company name appears in the text. But the cleaning function only removed the SEC state suffix, so "Apple Inc." would never match a headline saying "Apple". | The assistant reviewing the helper code before running anything | Specifications written by AI can contain errors; a new function was added to remove endings such as Inc. and Corp. |
| An unfounded assumption | The assistant suggested the header price could reuse a price already cached on the Portfolio page. The Portfolio page showed no prices, and the price function had not been written. | The assistant asking which module held the price function, and the group member's answer | Despite the "do not assume" rule, the assistant guessed. Asking and checking the files fixed it. |
| Could not run the real thing | The assistant could not run Streamlit, Yahoo or the news APIs, and said so. Whether `fast_info.last_price` works, how the charts look, and how long FinBERT takes could only be confirmed on the group member's computer. | Real runs and screenshots | Tests with stand-ins catch logic errors, not integration errors. A person must run the app. |
| Relevance of news | The first relevance filter kept a fund-holdings story because the company name appeared in its summary. Industry news for Coca-Cola showed an Australian rice grower and an Indian ice-cream maker. For the first, the assistant offered a stricter rule (name required in the title) and the group chose to keep the filter as it was and accept the limit. For the second, a US-only filter on industry news was proposed and approved. | Reading real output | Keyword matching measures mentions, not relevance. Some limits were accepted and documented instead of fixed. |
| Sentiment is not about the stock | A headline about PepsiCo falling scored strongly negative and was counted in the average for Coca-Cola. | Reading real output | A model that reads only the headline cannot tell whom the news is about. The app labels this as a reading of the headline, not a fact. |
| Slower process | Many decisions were asked and approved one by one. | Throughout | The "ask before deciding" rule prevented unwanted changes but slowed the work. A written contract made later steps faster. |

## Rule checking, events, Gemini features and the pages

From the running log kept while building ticker checks, fundamentals, corporate events, the two Gemini features and the page layout. "Live test" means a group member ran the code against the real service.

| Case | What happened | How it was caught | What it shows |
|---|---|---|---|
| Ticker check against the spec | The first ticker check used the saved price copy, so a cached ticker passed during a provider outage, and it accepted ETFs. Both conflicted with the specification. Rewritten to check a US-listed equity and to return False on outages. | Reviewing the code against the specification | AI-written code can quietly ignore a written requirement; the spec has to be checked line by line. |
| Every HTTP error treated as an outage | Yahoo answers HTTP 404 for an unknown symbol (ZZZZZ), which the first version reported as "provider down". Now 404 means not found, 429 means rate limited, anything else is a provider error, with five tests. | Live test | The AI assumed how an API behaves instead of checking; a one-line probe would have shown it. |
| A data source changed under us | On 7 Dec Yahoo stopped sending "Total Revenue" for all 8 demo tickers (only "Operating Revenue"), so revenue metrics came back empty. A logged fallback to Operating Revenue was added and compared with the 4 Dec figures: equal for 7 tickers, RDDT about 6% lower (documented). | Live test | Free data sources change without notice. Tests with stand-ins cannot catch this; regular live runs can. |
| Probe before coding | The first plan fetched prospectus filings (424B) as possible share offerings. A probe showed JPM filed 24,246 of them in a year (structured notes, not corporate events) and the list took 21.5 seconds. 424B was dropped, and for large filers only the EDGAR pages reaching back one year are downloaded. | Probing EDGAR before writing the feature | Measuring real data first saved building a slow and noisy feature. |
| Buyback keyword too loose | The first buyback search matched cash-flow table lines ("Repurchases of common stock (86,390)"). Lines with numbers in brackets are skipped, an action word is required, and the app says "Buyback mentioned", not confirmed. | Reading real output | Keyword search finds mentions, not facts; the wording in the app has to say so. |
| Units in the system message | "Keeping debt under 20%" became Debt to equity < 20x, because the first system message had no unit example for debt to equity. The message now shows "debt under 20% of equity" → 0.2, and Python converts such a percentage and tells the user. | Live test | A prompt needs worked examples for every unit, and Python should still check the answer. |
| Not repeatable at temperature 0 | Gemini's list of statements it did not turn into rules changed between runs (one sentence was cut to "Cloud growth should keep"). That list is now worked out in Python from whole sentences. | Running the same thesis twice | Temperature 0 does not make a model deterministic; anything that must be stable is computed in code. |
| Negative equity | RDDT had negative shareholders' equity in 2022-2023, so a net loss showed as a positive ROE. The figures are kept as computed, as the contract says, but marked with a star and a note. | Reading the past years table | A correct formula can still mislead; the app explains the figure instead of hiding it. |
| Enter in the forms | In the thesis form, Enter would press the first button ("Suggest rules from text") and call Gemini; in the company picker, an "add what I typed" option would have saved a company name as a ticker on Enter. Both forms now ignore Enter, and a ticker that is not in the list goes in a separate box. | Trying the form with the keyboard | Small interaction details only show up when a person uses the page; tests then lock them in. |
| Gemini busy | During a live test "Explain with AI" failed twice with 503 "high demand" and then worked, but the page showed the same message as for a reply that failed the number check. Now a busy (503) or rate-limited (429) call is tried once more after 2 seconds, and the page says "Gemini is busy right now. Try again in a minute." | Live test | A free-tier API fails in ways a sandbox never shows, and one vague error message hides two different problems. |
| Company names missing | The Portfolio cards showed a name only after that stock had been opened once, because names came from a Yahoo request made during the rule checks. Names now come from the SEC company list bundled with edgartools (offline), the same list as the company picker. | Using the app | Data that the page shows should not depend on what the user happened to click before. |
| Merged work broke tests and went online | After two members' work was merged, two tests failed (a tab name and a new function argument), and the page tests started calling Yahoo and the news APIs because the new data sources had no stand-ins. The stand-ins were added, so all 500+ tests run offline. | Running the full test suite after the merge | Tests are only a safety net if they are run after every merge and do not depend on the internet. |

## What AI is deliberately not trusted with in the product

- **Pass or breach.** Python decides.
- **Numbers.** Every figure and date is calculated in Python. A Gemini reply with a number that is not in its facts is not shown.
- **Creating rules from nothing.** A suggested rule must use a number the investor wrote.
- **Advice and prediction.** The system message forbids buy, sell or hold advice, price targets and forecasts.

## Cost, privacy and regulation

- **Cost.** Gemini is called only when the user presses a button, uses a cheaper model and temperature 0. FinBERT runs on the user's computer at no cost. Finnhub and Marketaux are used on free plans, which limits how much news can be fetched.
- **Privacy.** The thesis text, rule results and headlines shown to the model come from the user's own inputs and public data. API keys stay in the local `.env` file and are kept out of logs. Data is stored in local files.
- **Regulation.** The app helps an investor review their own reasoning. It does not recommend trades, and sentiment scores are labelled as readings of headlines.

## Template for the group's own cases

| Case | What happened | How it was caught | What it shows |
|---|---|---|---|
| | | | |
