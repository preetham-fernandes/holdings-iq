# AI reflection log

Concrete cases from building the HoldingsIQ news, sentiment, price comparison and Stock page features with an AI coding assistant, for the "reflections on AI" part of the report. Each case says what happened, how it was caught and what it shows. The group should add cases from the other parts of the project (rule checking, thesis form, events and filings) in the same format, and use its own words in the report.

## How the work was organised

- A written **contract** (`CONTRACT.md`) fixed the names and shapes of all data passed between files, and the **specification** told the assistant not to assume anything and to ask before deciding. In practice the assistant proposed, a group member approved or changed, and only then was code written.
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
