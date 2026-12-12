"""call_gemini's optional system message, JSON reply and temperature. SDK faked, no key."""
import pytest

import src.llm.client as client


@pytest.fixture
def fake(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("GEMINI_API_KEY=test-key\n")
    monkeypatch.setattr(client, "ENV_PATH", tmp_path / ".env")
    calls = []

    class Fake:
        def __init__(self, api_key=None, http_options=None):
            self.models = self

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def generate_content(self, model, contents, **kwargs):
            calls.append(kwargs)
            return type("R", (), {"text": '{"rules": []}'})()

    monkeypatch.setattr(client.genai, "Client", Fake)
    return calls


def test_without_options_the_call_is_unchanged(fake):
    assert client.call_gemini("hi") == '{"rules": []}'
    assert fake == [{}]                                   # no config passed at all


def test_system_json_and_temperature(fake):
    client.call_gemini("hi", system="Only JSON.", json_output=True, temperature=0)
    config = fake[0]["config"]
    assert config.system_instruction == "Only JSON."
    assert config.response_mime_type == "application/json" and config.temperature == 0


def test_system_alone_keeps_plain_text(fake):
    client.call_gemini("hi", system="Be brief.")
    config = fake[0]["config"]
    assert config.response_mime_type is None and config.temperature is None
