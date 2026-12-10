"""Recent SEC filings of a company, with plain-English labels (CONTRACT section 8).

get_company_filings(ticker): Company filings result or None. Uses the filing list from
SEC EDGAR (one download for most companies) and, for buyback sentences, the press release
of up to two recent 8-Ks. Needs EDGAR_IDENTITY in .env, like annual EPS.
Network access is kept in the _fetch functions, so the rest can be tested offline.
"""
import logging
import time
from datetime import datetime, timedelta, timezone

from config.filing_items import BUYBACK_ITEMS, FILING_FORMS
from src.analysis.event_calcs import buyback_sentence, filing_labels, item_codes
from src.data_sources.filings import _edgar_identity
from src.validation.tickers import normalise_ticker

logger = logging.getLogger(__name__)

SOURCE = "SEC EDGAR"
WINDOW_DAYS = 365
MAX_FILINGS = 10           # newest first, shown on the Thesis page
BUYBACK_FILINGS = 2        # recent 8-Ks whose press release is searched


def _filing_table(company, since):
    """EDGAR filings of the wanted forms since `since`. Large filers (banks file thousands of
    prospectus supplements a year) have their history split into pages; only the pages
    that reach back to `since` are downloaded, not the whole history."""
    data = company.data
    pages = [p for p in getattr(data, "_files", []) or [] if str(p.get("filingTo", "")) >= since]
    if pages:
        started = time.time()
        try:
            import pyarrow as pa
            from edgar.config import SEC_DATA_URL
            from edgar.entity.data import extract_company_filings_table
            from edgar.entity.filings import EntityFilings
            from edgar.httprequests import download_json
            url = f"{SEC_DATA_URL}/submissions/"
            tables = [data.filings.data] + [
                extract_company_filings_table(download_json(url + p["name"])) for p in pages]
            data.filings = EntityFilings(pa.concat_tables(tables),
                                         cik=data.cik, company_name=data.name)
            logger.info("Loaded %d older EDGAR pages for %s in %.1fs.", len(pages), data.name,
                        time.time() - started)
        except Exception as exc:   # edgartools internals changed: load the whole history
            logger.info("Paged filing list failed (%s: %s); loading all.", type(exc).__name__, exc)
            return company.get_filings(form=FILING_FORMS, filing_date=f"{since}:")
    return company.get_filings(form=FILING_FORMS, filing_date=f"{since}:",
                               trigger_full_load=False)


def _fetch_filings(symbol, since):
    """Network: list of EDGAR filing objects, newest first, or None."""
    from edgar import Company, set_identity  # imported here: no work at module import

    identity = _edgar_identity()
    if not identity or "username@email.com" in identity:
        logger.warning("EDGAR_IDENTITY is not set in .env, so SEC filings are not shown.")
        return None
    set_identity(identity)
    for name in dict.fromkeys((symbol, symbol.replace("-", "."))):  # SEC writes BRK.B
        try:
            table = _filing_table(Company(name), since)
        except Exception as exc:  # edgartools raises many types; none may reach the UI
            logger.info("EDGAR filings for %s failed: %s: %s", name, type(exc).__name__, exc)
            continue
        if table is not None:
            filings = [table[i] for i in range(len(table))]
            return sorted(filings, key=lambda f: str(f.filing_date), reverse=True)
    return None


def _press_release_text(filing):
    """Network: text of the press releases (exhibits 99.x) attached to an 8-K."""
    parts = []
    for attachment in filing.attachments:
        if str(attachment.document_type).upper().startswith("EX-99"):
            parts.append(attachment.text() or "")
    return "\n".join(parts)


def _find_buyback(filings):
    """{"date", "text", "url"} from the newest 8-K press release that mentions a buyback."""
    searched = 0
    for filing in filings:
        items = set(item_codes(filing.items))
        if not str(filing.form).startswith("8-K") or not items & BUYBACK_ITEMS:
            continue
        try:
            sentence = buyback_sentence(_press_release_text(filing))
        except Exception as exc:
            logger.info("Press release of %s failed: %s: %s", filing.accession_no,
                        type(exc).__name__, exc)
            sentence = None
        if sentence:
            return {"date": str(filing.filing_date), "text": sentence, "url": filing.homepage_url}
        searched += 1
        if searched == BUYBACK_FILINGS:
            break
    return None


def get_company_filings(ticker):
    """Company filings result or None (no EDGAR_IDENTITY, unknown company, or a failure).
    An empty list means EDGAR answered and there were no such filings in the last year."""
    symbol = normalise_ticker(ticker)
    if symbol is None:
        return None
    since = (datetime.now(timezone.utc).date() - timedelta(days=WINDOW_DAYS)).isoformat()
    filings = _fetch_filings(symbol, since)
    if filings is None:
        return None
    rows = [{"date": str(f.filing_date), "form": str(f.form),
             "items": item_codes(getattr(f, "items", "")),
             "labels": filing_labels(f.form, getattr(f, "items", "")), "url": f.homepage_url}
            for f in filings[:MAX_FILINGS]]
    return {"ticker": symbol, "filings": rows, "buyback": _find_buyback(filings),
            "source": SOURCE, "data_mode": "live",
            "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds")}
