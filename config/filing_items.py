"""SEC filings shown on the Thesis page, and the plain-English label for each.

Single source of truth for which forms are fetched and how 8-K item codes are named.
Item codes: SEC Form 8-K instructions. Item 9.01 only lists the attached exhibits.
"""

# Forms fetched from SEC EDGAR (amendments such as 8-K/A are included automatically).
# Not fetched: 424B prospectus supplements, S-3 and S-8 registrations (for banks these are
# thousands of structured-note filings a year, and none is a corporate action by itself),
# Form 4 insider trades (future work), and Schedule 13D: EDGAR lists a 13D both under the
# company it is about and under the investor that filed it (e.g. Berkshire Hathaway), and
# telling the two apart needs another download per filing.
FILING_FORMS = ["8-K", "DEF 14A", "SC TO-I", "NT 10-K", "NT 10-Q"]

FORM_LABELS = {
    "DEF 14A": "Proxy filed: annual meeting coming",
    "SC TO-I": "Tender offer to buy back shares",
    "NT 10-K": "Late annual report notice",
    "NT 10-Q": "Late quarterly report notice",
}

ITEM_LABELS = {
    "1.01": "New material agreement",
    "1.02": "Material agreement ended",
    "1.03": "Bankruptcy or receivership",
    "2.01": "Acquisition or sale of assets completed",
    "2.02": "Results announced",
    "2.03": "New debt or borrowing",
    "2.04": "Debt payment brought forward",
    "2.05": "Restructuring or exit costs",
    "2.06": "Asset write-down (impairment)",
    "3.01": "Listing problem or transfer",
    "3.02": "Private share sale",
    "3.03": "Change to shareholder rights",
    "4.01": "Auditor changed",
    "4.02": "Past results no longer reliable (restatement)",
    "5.01": "Change in control",
    "5.02": "Leadership or board change",
    "5.03": "Bylaws or fiscal year changed",
    "5.07": "Shareholder vote results",
    "5.08": "Shareholder nomination dates",
    "7.01": "Other announcement (Reg FD)",
    "8.01": "Other company event",
}

SKIP_ITEMS = {"9.01"}
OTHER_EVENT = "Other company event"

# 8-K items whose press release is searched for buyback sentences.
BUYBACK_ITEMS = {"2.02", "7.01", "8.01"}

# Filings flagged as alerts (CONTRACT section 12): events that can change a thesis.
# Not flagged: results (2.02), leadership changes (5.02), bylaws (5.03), vote results (5.07),
# other announcements (7.01, 8.01) and proxies, which every company files routinely.
ALERT_ITEMS = {"1.01", "1.02", "1.03", "2.01", "2.03", "2.04", "2.05", "2.06", "3.01", "3.02",
               "3.03", "4.01", "4.02", "5.01"}
ALERT_FORMS = {"SC TO-I", "NT 10-K", "NT 10-Q"}
