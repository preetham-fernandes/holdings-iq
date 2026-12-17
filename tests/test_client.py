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

# --- busy Gemini: one retry, then a reason the page can show ----------------------------

class _Busy(Exception):
    """Like google.genai.errors.ServerError: the HTTP status is in .code."""
    def __init__(self, code):
        super().__init__(f"{code} UNAVAILABLE. The model is overloaded.")
        self.code = code


def install_flaky(monkeypatch, errors, text="ok"):
    """Each new client raises the next error in errors, then returns text."""
    calls = []

    class Fake:
        def __init__(self, api_key=None, http_options=None):
            self.models = self

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def generate_content(self, model, contents):
            calls.append(contents)
            if len(calls) <= len(errors):
                raise errors[len(calls) - 1]
            return _Response(text)

    monkeypatch.setattr(client.genai, "Client", Fake)
    monkeypatch.setattr(client.time, "sleep", lambda seconds: None)   # tests do not wait
    return calls


@pytest.mark.parametrize("code", [503, 429])
def test_busy_error_is_tried_once_more(monkeypatch, tmp_path, code):
    write_env(tmp_path, "GEMINI_API_KEY=k\n")
    calls = install_flaky(monkeypatch, [_Busy(code)], text="done")
    assert client.call_gemini("hello") == "done"
    assert len(calls) == 2 and client.last_failure() is None


def test_busy_twice_returns_none_and_says_busy(monkeypatch, tmp_path):
    write_env(tmp_path, "GEMINI_API_KEY=k\n")
    calls = install_flaky(monkeypatch, [_Busy(503), _Busy(503)])
    assert client.call_gemini("hello") is None
    assert len(calls) == 2 and client.last_failure() == client.BUSY


def test_other_errors_are_not_retried(monkeypatch, tmp_path):
    write_env(tmp_path, "GEMINI_API_KEY=k\n")
    calls = install_flaky(monkeypatch, [ValueError("bad request")])
    assert client.call_gemini("hello") is None
    assert len(calls) == 1 and client.last_failure() == client.FAILED


def test_busy_is_recognised_from_the_message_too():
    assert client.is_busy(RuntimeError("503 UNAVAILABLE. high demand"))
    assert client.is_busy(RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert not client.is_busy(RuntimeError("400 INVALID_ARGUMENT"))
