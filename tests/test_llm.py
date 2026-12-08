"""app/ai/llm.py provider switch. Fake HTTP replies only: no real AI calls, no credits used."""
import httpx
import pytest

from app import config
from app.ai import llm


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.text = str(body)
        self.headers = {}

    def json(self):
        return self._body


class Calls(list):
    """Requests the fake server received; queue replies in .reply (default: a JSON success)."""

    def __init__(self):
        super().__init__()
        self.reply = []


@pytest.fixture()
def calls(monkeypatch):
    seen = Calls()

    def fake_post(url, json, headers, timeout):
        seen.append({"url": url, "json": json, "headers": headers})
        return seen.reply.pop(0) if seen.reply else FakeResponse(200, {"choices": [{"message": {"content": '{"ok": 1}'}}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(config, "LLM_API_KEYS", ["key-a", "key-b"])
    return seen


@pytest.mark.parametrize("provider,url", [("adaption", llm.ADAPTION_URL), ("groq", llm.GROQ_URL), ("Adaption", llm.ADAPTION_URL)])
def test_provider_picks_its_url(monkeypatch, calls, provider, url):
    monkeypatch.setattr(config, "LLM_PROVIDER", provider)
    assert llm.complete("sys", "user", "some-model") == '{"ok": 1}'
    sent = calls[0]
    assert sent["url"] == url
    assert sent["json"]["model"] == "some-model"
    assert sent["json"]["response_format"] == {"type": "json_object"}
    assert sent["json"]["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]
    assert sent["headers"]["Authorization"] in ("Bearer key-a", "Bearer key-b")  # keys rotate between calls


def test_adaption_keys_rotate(monkeypatch, calls):
    monkeypatch.setattr(config, "LLM_PROVIDER", "adaption")
    llm.complete("s", "u", "m")
    llm.complete("s", "u", "m")
    assert {c["headers"]["Authorization"] for c in calls} == {"Bearer key-a", "Bearer key-b"}


def test_adaption_error_names_the_provider(monkeypatch, calls):
    monkeypatch.setattr(config, "LLM_PROVIDER", "adaption")
    calls.reply.append(FakeResponse(400, {"error": "bad model"}))
    with pytest.raises(llm.LLMError, match="Adaption error 400"):
        llm.complete("s", "u", "m")


def test_adaption_retries_then_succeeds(monkeypatch, calls):
    monkeypatch.setattr(config, "LLM_PROVIDER", "adaption")
    calls.reply.append(FakeResponse(503, {"error": "busy"}))
    assert llm.complete("s", "u", "m") == '{"ok": 1}'
    assert len(calls) == 2


def test_empty_reply_is_an_error(monkeypatch, calls):
    monkeypatch.setattr(config, "LLM_PROVIDER", "adaption")
    calls.reply.append(FakeResponse(200, {"choices": [{"message": {"content": None}}]}))
    with pytest.raises(llm.LLMError, match="empty reply"):
        llm.complete("s", "u", "m")


def test_unknown_provider(monkeypatch, calls):
    monkeypatch.setattr(config, "LLM_PROVIDER", "nope")
    with pytest.raises(llm.LLMError, match="Unsupported"):
        llm.complete("s", "u", "m")
