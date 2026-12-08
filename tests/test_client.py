"""Offline tests for the Gemini client. The SDK is faked: no internet or key needed."""
import logging

import pytest

import src.llm.client as client


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    monkeypatch.setattr(client, "ENV_PATH", tmp_path / ".env")
    monkeypatch.delenv(client.KEY_NAME, raising=False)


def write_env(tmp_path, text):
    (tmp_path / ".env").write_text(text)


class _Response:
    def __init__(self, text):
        self.text = text


def install_fake(monkeypatch, text="ok", error=None):
    created = []

    class Fake:
        def __init__(self, api_key=None, http_options=None):
            self.api_key, self.http_options, self.calls = api_key, http_options, []
            self.models = self
            created.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def generate_content(self, model, contents):
            self.calls.append((model, contents))
            if error:
                raise error
            return _Response(text)

    monkeypatch.setattr(client.genai, "Client", Fake)
    return created


# --- key present or missing ---------------------------------------------------

def test_missing_key_is_not_present_and_makes_no_call(monkeypatch):
    created = install_fake(monkeypatch)
    assert client.gemini_key_present() is False
    assert client.call_gemini("hello") is None
    assert created == []


def test_empty_key_value_counts_as_missing(monkeypatch, tmp_path):
    write_env(tmp_path, "GEMINI_API_KEY=\n")
    assert client.gemini_key_present() is False


def test_key_is_read_from_env_file_and_cleaned(monkeypatch, tmp_path):
    write_env(tmp_path, 'GEMINI_API_KEY=" abc123 "\n')
    created = install_fake(monkeypatch)
    assert client.gemini_key_present() is True
    client.call_gemini("hello")
    assert created[0].api_key == "abc123"


def test_environment_variable_is_a_fallback(monkeypatch):
    monkeypatch.setenv(client.KEY_NAME, "env-key")
    assert client.gemini_key_present() is True


def test_env_file_wins_over_environment_variable(monkeypatch, tmp_path):
    write_env(tmp_path, "GEMINI_API_KEY=file-key\n")
    monkeypatch.setenv(client.KEY_NAME, "env-key")
    created = install_fake(monkeypatch)
    client.call_gemini("hello")
    assert created[0].api_key == "file-key"


# --- calls ------------------------------------------------------------------------

def test_successful_call_returns_trimmed_text(monkeypatch, tmp_path):
    write_env(tmp_path, "GEMINI_API_KEY=k\n")
    created = install_fake(monkeypatch, text="  hello there \n")
    assert client.call_gemini("say hi") == "hello there"
    assert created[0].calls == [(client.MODEL_NAME, "say hi")]
    assert created[0].http_options.timeout == client.TIMEOUT_SECONDS * 1000


@pytest.mark.parametrize("prompt", ["", "   ", None, 123])
def test_empty_or_invalid_prompt_makes_no_call(monkeypatch, tmp_path, prompt):
    write_env(tmp_path, "GEMINI_API_KEY=k\n")
    created = install_fake(monkeypatch)
    assert client.call_gemini(prompt) is None
    assert created == []


def test_api_error_returns_none_and_hides_the_key(monkeypatch, tmp_path, caplog):
    write_env(tmp_path, "GEMINI_API_KEY=secret123\n")
    install_fake(monkeypatch, error=RuntimeError("request failed for key secret123"))
    with caplog.at_level(logging.ERROR):
        assert client.call_gemini("hello") is None
    assert "Gemini call failed" in caplog.text
    assert "secret123" not in caplog.text


@pytest.mark.parametrize("text", [None, "", "   "])
def test_empty_reply_returns_none(monkeypatch, tmp_path, text):
    write_env(tmp_path, "GEMINI_API_KEY=k\n")
    install_fake(monkeypatch, text=text)
    assert client.call_gemini("hello") is None