# HoldingsIQ – Stay invested. Stay informed.

AI-powered investment intelligence for long-term US equity investors. Enter your
portfolio and the thesis behind each holding. The app turns each thesis into
measurable rules, checks them against live financial data, and uses Gemini to
explain any breach.

FIN42330 Python for Financial Data Science – Group Project, Section B.

## Requirements
- Python 3.14.2
- Internet access
- A Gemini API key

## Setup
1. Clone the repo and enter the folder.
2. Create and activate a virtual environment:
   - macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate`
   - Windows: `py -m venv .venv` then `.venv\Scripts\Activate.ps1`
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and fill in your keys:
   - `GEMINI_API_KEY=` <your key>
   - <SEC EDGAR contact email key, if you decide to use one>

## Run
`` streamlit run app.py ``

## Known limitations
- yfinance is unofficial and can have missing or delayed data.
- Earnings dates are estimates until companies confirm them.
- New filings are only detected when the app runs.
- Single local user with file storage.
- LLM output can be inaccurate, so all numbers are computed in Python.

A hosted version could overcome these.

