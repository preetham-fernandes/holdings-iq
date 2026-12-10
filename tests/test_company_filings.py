"""get_company_filings with SEC EDGAR replaced by small fake filings. No network."""
from types import SimpleNamespace

import pytest

import src.data_sources.company_filings as company_filings


def filing(day, form, items="", text=None):
    return SimpleNamespace(filing_date=day, form=form, items=items, accession_no=f"acc-{day}",
                           homepage_url=f"https://www.sec.gov/{day}-index.html", text=text)


FILINGS = [
    filing("2026-12-09", "8-K", "3.02,9.01"),
    filing("2026-10-29", "8-K", "2.02,9.01", text="We repurchased 1 million shares for $100 "
                                                  "million in the quarter."),
    filing("2026-04-27", "DEF 14A"),
]


@pytest.fixture
def fake(monkeypatch):
    calls = {"press": []}
    data = {"filings": FILINGS}
    monkeypatch.setattr(company_filings, "_fetch_filings", lambda symbol, since: data["filings"])

    def press(f):
        calls["press"].append(f.filing_date)
        if f.text == "boom":
            raise RuntimeError("download failed")
        return f.text or ""
    monkeypatch.setattr(company_filings, "_press_release_text", press)
    return data, calls


def test_filings_result(fake):
    result = company_filings.get_company_filings("rivn")
    assert result["ticker"] == "RIVN" and result["source"] == "SEC EDGAR"
    assert [f["labels"] for f in result["filings"]] == [
        ["Private share sale"], ["Results announced"], ["Proxy filed: annual meeting coming"]]
    assert result["filings"][0] == {"date": "2026-12-09", "form": "8-K",
                                    "items": ["3.02", "9.01"],
                                    "labels": ["Private share sale"],
                                    "url": "https://www.sec.gov/2026-12-09-index.html"}
    assert result["buyback"] == {"date": "2026-10-29", "url": "https://www.sec.gov/2026-10-29-index.html",
                                 "text": "We repurchased 1 million shares for $100 million in the quarter."}


def test_only_results_and_announcement_8ks_are_searched(fake):
    _, calls = fake
    company_filings.get_company_filings("RIVN")
    assert calls["press"] == ["2026-10-29"]        # 3.02 and the proxy are not opened


def test_at_most_two_press_releases_are_searched(fake):
    data, calls = fake
    data["filings"] = [filing(f"2026-0{m}-01", "8-K", "8.01", "Nothing here.") for m in (9, 8, 7)]
    assert company_filings.get_company_filings("XOM")["buyback"] is None
    assert len(calls["press"]) == 2


def test_failed_press_release_is_skipped(fake):
    data, _ = fake
    data["filings"] = [filing("2026-11-01", "8-K", "7.01", "boom"), FILINGS[1]]
    assert company_filings.get_company_filings("XOM")["buyback"]["date"] == "2026-10-29"


def test_no_filings_is_an_empty_list(fake):
    data, _ = fake
    data["filings"] = []
    result = company_filings.get_company_filings("KO")
    assert result["filings"] == [] and result["buyback"] is None


def test_unavailable_is_none(fake):
    data, _ = fake
    data["filings"] = None
    assert company_filings.get_company_filings("KO") is None
    assert company_filings.get_company_filings("") is None


def test_only_the_newest_ten_are_listed(fake):
    data, _ = fake
    data["filings"] = [filing(f"2026-{m:02d}-01", "8-K", "5.02") for m in range(12, 0, -1)]
    assert len(company_filings.get_company_filings("NVDA")["filings"]) == 10


@pytest.mark.parametrize("identity", ["", "Your full name username@email.com"])
def test_no_edgar_identity_means_no_download(monkeypatch, identity):
    monkeypatch.setattr(company_filings, "_edgar_identity", lambda: identity)
    import edgar
    monkeypatch.setattr(edgar, "Company", lambda name: pytest.fail("EDGAR was called"))
    assert company_filings.get_company_filings("AAPL") is None
