"""Thesis storage and versions. Files go to a temporary folder; the ticker check and the
portfolio are replaced with fakes, so no internet is needed and data/user/ is not touched."""
import json

import pytest

import src.storage.thesis_store as store
from src.validation.tickers import NOT_FOUND, PROVIDER_TIMEOUT, VALID, TickerCheck

HELD = [{"ticker": "AAPL", "shares": 10.0, "avg_cost": 150.0}]
ROE = {"metric": "roe", "operator": ">", "value": 0.15}
PE = {"metric": "trailing_pe", "operator": "<", "value": 40}


def record(ticker="AAPL", version=1, **changes):
    base = {"ticker": ticker, "version": version, "status": "purchased", "text": "Moat.",
            "rules": [ROE], "created": "2026-12-01T09:00:00+00:00"}
    return {**base, **changes}


@pytest.fixture
def files(tmp_path, monkeypatch):
    """Point the store at a temporary demo file and user folder."""
    demo = tmp_path / "demo_theses.json"
    demo.write_text(json.dumps([record(), record(version=2, text="Moat v2."),
                                record("NVDA", status="considering", rules=[])]))
    monkeypatch.setattr(store, "DEMO_PATH", demo)
    monkeypatch.setattr(store, "USER_DIR", tmp_path / "user")
    monkeypatch.setattr(store, "USER_PATH", tmp_path / "user" / "theses.json")
    monkeypatch.setattr(store, "load_portfolio", lambda: HELD)
    # save_thesis runs validate_thesis, which checks tickers not in the portfolio online
    monkeypatch.setattr(store, "check_ticker", fake_check(VALID))
    return tmp_path


def fake_check(status, calls=None):
    def check(symbol):
        if calls is not None:
            calls.append(symbol)
        return TickerCheck(symbol, status)
    return check


def write_user(files, data):
    store.USER_DIR.mkdir(exist_ok=True)
    store.USER_PATH.write_text(json.dumps(data))


def saved_on_disk():
    return json.loads(store.USER_PATH.read_text())


# --- first run, reset, clear (same pattern as the portfolio) -----------------

def test_initialize_copies_demo(files):
    assert store.initialize_theses() is True
    assert len(saved_on_disk()) == 3


def test_initialize_never_overwrites(files):
    write_user(files, [])
    assert store.initialize_theses() is True
    assert saved_on_disk() == []


def test_initialize_fails_if_demo_invalid(files):
    store.DEMO_PATH.write_text("not json")
    assert store.initialize_theses() is False
    assert not store.USER_PATH.exists()


def test_clear_then_reset(files):
    store.initialize_theses()
    assert store.clear_theses() is True
    assert store.load_theses() == []
    assert store.reset_theses_to_demo() is True
    assert len(store.load_theses()) == 3


def test_real_demo_file_is_valid():
    demo = store._read_theses(store.ROOT / "data" / "demo" / "demo_theses.json")
    assert demo is not None
    assert {r["status"] for r in demo} == {"purchased", "considering"}
    assert any(not r["rules"] for r in demo)          # one "not monitored" thesis
    assert any(r["version"] == 2 for r in demo)       # one ticker with history


# --- reading the user file -------------------------------------------------

@pytest.mark.parametrize("bad", [
    {"oops": 1},                                            # not a list
    [record(version=2)],                                    # starts at 2
    [record(), record(version=3)],                          # gap
    [record(), record()],                                   # repeated
    [record(version=True)],                                 # bool is not a version
    [record(created="2026-12-01T09:00:00")],                # no UTC offset
    [record(created="yesterday")],
    [record(text="   ")],
    [record(status="sold")],
    [record(rules=[{"metric": "roe", "operator": ">", "value": "0.1"}])],
    [record(rules=[ROE, {"metric": "roe", "operator": "<", "value": 0.1}])],  # contradiction
])
def test_invalid_user_file_returns_none(files, bad):
    write_user(files, bad)
    assert store.load_theses() is None


def test_missing_user_file_returns_none(files):
    assert store.load_theses() is None


def test_ticker_normalised_on_read(files):
    write_user(files, [record("brk.b")])
    assert store.load_theses()[0]["ticker"] == "BRK-B"


# --- latest version ---------------------------------------------------------

def test_get_latest_thesis(files):
    store.initialize_theses()
    assert store.get_latest_thesis(" aapl ")["version"] == 2
    assert store.get_latest_thesis("MSFT") is None
    assert store.get_latest_thesis("!!") is None


# --- saving versions --------------------------------------------------------

def test_first_save_is_version_1_with_utc_timestamp(files):
    write_user(files, [])
    saved = store.save_thesis("msft", "  Cloud growth. ", [ROE], "considering")
    assert saved["ticker"] == "MSFT" and saved["version"] == 1
    assert saved["text"] == "Cloud growth."
    assert saved["created"].endswith("+00:00")
    assert saved_on_disk() == [saved]


def test_edit_creates_next_version_and_keeps_old(files):
    store.initialize_theses()
    saved = store.save_thesis("AAPL", "Moat v3.", [ROE], "purchased")
    assert saved["version"] == 3
    assert [r["version"] for r in store.load_theses() if r["ticker"] == "AAPL"] == [1, 2, 3]


@pytest.mark.parametrize("text, rules", [
    ("Moat.", [ROE, PE]),          # same content, rules in another order
    ("  Moat.  ", [PE, ROE]),      # plus extra spaces around the text
    ("Moat.", [{**PE, "value": 40.0}, ROE]),   # 40 and 40.0 are the same number
])
def test_no_change_creates_no_version(files, text, rules):
    write_user(files, [record(rules=[ROE, PE])])
    saved = store.save_thesis("AAPL", text, rules, "purchased")
    assert saved["version"] == 1
    assert len(saved_on_disk()) == 1


def test_status_change_is_an_edit(files):
    write_user(files, [record(status="considering")])
    assert store.save_thesis("AAPL", "Moat.", [ROE], "purchased")["version"] == 2


def test_text_only_thesis_allowed(files):
    write_user(files, [])
    assert store.save_thesis("KO", "Brand moat.", [], "purchased")["rules"] == []


@pytest.mark.parametrize("ticker, text, rules, status", [
    ("AAPL", "", [ROE], "purchased"),
    ("AAPL", "Moat.", None, "purchased"),
    ("AAPL", "Moat.", [ROE], "maybe"),
    ("", "Moat.", [ROE], "purchased"),
    ("AAPL", "Moat.", [{"metric": "roe", "operator": ">", "value": 15, "x": 1},
                       {"metric": "roe", "operator": "<", "value": 0.1}], "purchased"),
])
def test_invalid_save_returns_none_and_writes_nothing(files, ticker, text, rules, status):
    write_user(files, [])
    assert store.save_thesis(ticker, text, rules, status) is None
    assert saved_on_disk() == []


def test_save_fails_if_user_file_unreadable(files):
    store.USER_DIR.mkdir()
    store.USER_PATH.write_text("broken")
    assert store.save_thesis("AAPL", "Moat.", [ROE], "purchased") is None
    assert store.USER_PATH.read_text() == "broken"


# --- validate_thesis (what the UI calls before saving) ---------------------

def draft(**changes):
    return {"ticker": "AAPL", "status": "purchased", "text": "Moat.", "rules": [ROE], **changes}


def test_held_ticker_not_checked_online(files, monkeypatch):
    calls = []
    monkeypatch.setattr(store, "check_ticker", fake_check(VALID, calls))
    clean, warnings = store.validate_thesis(draft())
    assert clean["ticker"] == "AAPL" and warnings == [] and calls == []


def test_not_held_ticker_checked_online(files, monkeypatch):
    calls = []
    monkeypatch.setattr(store, "check_ticker", fake_check(VALID, calls))
    clean, warnings = store.validate_thesis(draft(ticker="nvda", status="considering"))
    assert clean["ticker"] == "NVDA" and warnings == [] and calls == ["NVDA"]


def test_unknown_ticker_rejected(files, monkeypatch):
    monkeypatch.setattr(store, "check_ticker", fake_check(NOT_FOUND))
    clean, error = store.validate_thesis(draft(ticker="ZZZZZ", status="considering"))
    assert clean is None and "not recognised" in error


def test_provider_failure_asks_to_retry(files, monkeypatch):
    monkeypatch.setattr(store, "check_ticker", fake_check(PROVIDER_TIMEOUT))
    clean, error = store.validate_thesis(draft(ticker="NVDA", status="considering"))
    assert clean is None and "internet connection" in error


def test_offline_error_comes_before_network(files, monkeypatch):
    calls = []
    monkeypatch.setattr(store, "check_ticker", fake_check(VALID, calls))
    clean, error = store.validate_thesis(draft(ticker="NVDA", text=" "))
    assert clean is None and "empty" in error and calls == []


@pytest.mark.parametrize("ticker, status, expected", [
    ("NVDA", "purchased", "isn't on your Portfolio page. Add it on the Portfolio page"),
    ("AAPL", "considering", "marked as considering. If you bought it"),
])
def test_status_mismatch_warns(files, monkeypatch, ticker, status, expected):
    monkeypatch.setattr(store, "check_ticker", fake_check(VALID))
    clean, warnings = store.validate_thesis(draft(ticker=ticker, status=status))
    assert clean is not None and len(warnings) == 1 and expected in warnings[0]


def test_rule_warnings_passed_through(files, monkeypatch):
    clean, warnings = store.validate_thesis(
        draft(rules=[{"metric": "revenue_growth", "operator": ">", "value": 15}]))
    assert clean is not None and "outside -100% to 100%" in warnings[0]


def test_unreadable_portfolio_skips_status_warning(files, monkeypatch):
    monkeypatch.setattr(store, "load_portfolio", lambda: None)
    monkeypatch.setattr(store, "check_ticker", fake_check(VALID))
    clean, warnings = store.validate_thesis(draft())
    assert clean is not None and warnings == []
