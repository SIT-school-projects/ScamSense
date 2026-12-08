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
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["key-a", "key-b"])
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


# ---------- routing: Groq is the main provider; Chinese/Malay/Tamil go to Adaption ----------


@pytest.fixture()
def routed(monkeypatch, calls):
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "LLM_API_KEYS", ["groq-key"])
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["adaption-key"])
    monkeypatch.setattr(config, "LLM_MODEL_GENERATE", "groq-gen")
    monkeypatch.setattr(config, "LLM_MODEL_CHECK", "groq-check")
    monkeypatch.setattr(config, "ADAPTION_MODEL_GENERATE", "sealion-gen")
    monkeypatch.setattr(config, "ADAPTION_MODEL_CHECK", "sealion-check")
    return calls


def test_english_stays_on_groq(routed):
    llm.complete("s", "u", "groq-gen")
    with llm.language("en"):
        llm.complete("s", "u", "groq-gen")
    assert [c["url"] for c in routed] == [llm.GROQ_URL, llm.GROQ_URL]
    assert routed[0]["headers"]["Authorization"] == "Bearer groq-key"


@pytest.mark.parametrize("lang", ["zh", "ms", "ta"])
def test_other_languages_go_to_adaption_sealion(routed, lang):
    with llm.language(lang):
        llm.complete("s", "u", "groq-gen")
        llm.complete("s", "u", "groq-check")
        assert llm.model_for("groq-gen") == "sealion-gen"
        assert llm.model_for("groq-check") == "sealion-check"
    assert [c["url"] for c in routed] == [llm.ADAPTION_URL, llm.ADAPTION_URL]
    assert [c["json"]["model"] for c in routed] == ["sealion-gen", "sealion-check"]
    assert routed[0]["headers"]["Authorization"] == "Bearer adaption-key"
    assert llm.current_language() == "en"  # reset after the block


def test_adaption_failure_falls_back_to_groq(routed):
    routed.reply.append(FakeResponse(401, {"error": "bad key"}))
    with llm.language("ta"):
        assert llm.complete("s", "u", "groq-gen") == '{"ok": 1}'
    assert [c["url"] for c in routed] == [llm.ADAPTION_URL, llm.GROQ_URL]
    assert routed[1]["json"]["model"] == "groq-gen"


def test_no_adaption_key_means_groq_for_every_language(monkeypatch, routed):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", [])
    with llm.language("zh"):
        llm.complete("s", "u", "groq-gen")
        assert llm.model_for("groq-gen") == "groq-gen"
    assert routed[0]["url"] == llm.GROQ_URL


def test_adaption_complete_uses_adaption_key_only(routed):
    llm.adaption_complete("s", "u", "advisory-model")
    assert routed[0]["url"] == llm.ADAPTION_URL
    assert routed[0]["headers"]["Authorization"] == "Bearer adaption-key"


def test_generator_records_the_model_that_answered(monkeypatch, routed):
    from app.ai import generator
    generator.generate(generator.build_recipe("sms", kind="scam", lang="ms"))
    assert routed[-1]["url"] == llm.ADAPTION_URL and routed[-1]["json"]["model"] == "sealion-gen"
