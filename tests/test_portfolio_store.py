"""Portfolio file handling after moving the JSON helpers to json_io.py.
Files go to a temporary folder, so data/user/ is not touched. No internet needed."""
import json

import pytest

import src.storage.portfolio_store as store

DEMO = [{"ticker": "AAPL", "shares": 40, "avg_cost": 150.0}]


@pytest.fixture
def files(tmp_path, monkeypatch):
    demo = tmp_path / "demo_portfolio.json"
    demo.write_text(json.dumps(DEMO))
    monkeypatch.setattr(store, "DEMO_PATH", demo)
    monkeypatch.setattr(store, "USER_DIR", tmp_path / "user")
    monkeypatch.setattr(store, "USER_PATH", tmp_path / "user" / "portfolio.json")
    return tmp_path


def test_initialize_copies_demo_once(files):
    assert store.initialize_portfolio() is True
    assert store.load_portfolio() == [{"ticker": "AAPL", "shares": 40.0, "avg_cost": 150.0}]
    store.save_portfolio([])
    assert store.initialize_portfolio() is True
    assert store.load_portfolio() == []


def test_save_load_and_reset(files):
    store.initialize_portfolio()
    assert store.save_portfolio([{"ticker": "ko", "shares": 1, "avg_cost": 50}]) is True
    assert store.load_portfolio()[0]["ticker"] == "KO"
    assert store.reset_portfolio_to_demo() is True
    assert store.load_portfolio()[0]["ticker"] == "AAPL"


def test_unreadable_file_returns_none(files):
    store.USER_DIR.mkdir()
    store.USER_PATH.write_text("broken")
    assert store.load_portfolio() is None


def test_real_demo_file_is_valid():
    assert store._read_holdings(store.ROOT / "data" / "demo" / "demo_portfolio.json")
