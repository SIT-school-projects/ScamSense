"""Thin LLM provider wrapper so the provider can be swapped (SPEC.md section 5). Owner: A.

Everything else calls only `complete(system, user, model) -> str`.
Main provider (LLM_PROVIDER): "groq". Adaption handles specific jobs only:
- AI text in Chinese, Malay or Tamil goes to Adaption's SEA-LION models (callers wrap the
  call in `with llm.language(lang):`). English always uses the main provider. If Adaption
  fails, the call falls back to the main provider, so nothing breaks.
- adaption_complete() for the Scam Advisory Board.
Both providers speak the OpenAI chat-completions format, so they share one code path.
"""
import logging
import re
import threading
import time
from contextlib import contextmanager

import httpx

from app import config

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
ADAPTION_URL = "https://api.prod.adaptionlabs.ai/api/v1/chat/completions"
PROVIDERS = {"groq": ("Groq", GROQ_URL), "adaption": ("Adaption", ADAPTION_URL)}
TIMEOUT_SECONDS = 60
MAX_RETRIES = 5
MAX_WAIT_SECONDS = 30  # cap on how long we wait when the provider asks us to slow down
RETRY_STATUSES = {429, 500, 502, 503, 504}

# Key rotation (LLM_API_KEYS). Each call takes the next key that Groq isn't rate-limiting;
# a key that gets a 429 is rested for as long as Groq asks. Thread-safe for --workers.
_key_lock = threading.Lock()
_key_turn = 0
_key_rested_until: dict[str, float] = {}


log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


# ---------- language of the text being generated ----------
_ctx = threading.local()


@contextmanager
def language(lang: str | None):
    """Inside this block, complete() writes in `lang`: non-English goes to Adaption."""
    previous = getattr(_ctx, "lang", "en")
    _ctx.lang = lang or "en"
    try:
        yield
    finally:
        _ctx.lang = previous


def current_language() -> str:
    return getattr(_ctx, "lang", "en")


def uses_adaption() -> bool:
    """True when the current language is routed to Adaption."""
    return current_language() != "en" and bool(config.ADAPTION_API_KEYS)


def model_for(model: str) -> str:
    """The model that will actually answer: the SEA-LION model for non-English text."""
    if not uses_adaption():
        return model
    if model and model == config.LLM_MODEL_CHECK and model != config.LLM_MODEL_GENERATE:
        return config.ADAPTION_MODEL_CHECK
    return config.ADAPTION_MODEL_GENERATE


def complete(system: str, user: str, model: str) -> str:
    if uses_adaption():
        try:
            return adaption_complete(system, user, model_for(model))
        except LLMError as exc:
            if not config.LLM_API_KEYS:
                raise
            log.warning("Adaption failed (%s); falling back to %s", exc, config.LLM_PROVIDER)
    provider = config.LLM_PROVIDER.lower()
    if provider in PROVIDERS:
        name, url = PROVIDERS[provider]
        return _chat_complete(name, url, system, user, model, config.LLM_API_KEYS)
    raise LLMError(f"Unsupported LLM_PROVIDER: {config.LLM_PROVIDER!r}")


def adaption_complete(system: str, user: str, model: str) -> str:
    """Ask an Adaption hosted model directly (JSON reply), using ADAPTION_API_KEY(S)."""
    if not config.ADAPTION_API_KEYS:
        raise LLMError("ADAPTION_API_KEY is not set")
    return _chat_complete("Adaption", ADAPTION_URL, system, user, model, config.ADAPTION_API_KEYS)


def _chat_complete(name: str, url: str, system: str, user: str, model: str, keys: list[str]) -> str:
    if not keys:
        raise LLMError("LLM_API_KEY is not set")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        # Both our prompts demand JSON-only output; JSON mode enforces it.
        "response_format": {"type": "json_object"},
    }
    last_error = None
    tries = MAX_RETRIES + len(keys) - 1  # one extra try per extra key
    for attempt in range(tries):
        key, wait = _take_key(keys)
        if wait > 0:
            time.sleep(min(wait, MAX_WAIT_SECONDS))
        headers = {"Authorization": f"Bearer {key}"}
        try:
            resp = httpx.post(url, json=payload, headers=headers, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            last_error = exc
        else:
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"].get("content")
                if not content:
                    raise LLMError(f"{name} returned an empty reply")
                return content
            if resp.status_code not in RETRY_STATUSES:
                raise LLMError(f"{name} error {resp.status_code}: {resp.text[:300]}")
            last_error = LLMError(f"{name} error {resp.status_code}: {resp.text[:300]}")
            if resp.status_code == 429:
                _rest_key(key, _rate_limit_wait(resp, attempt))  # next try uses another key, or waits
                continue
        if attempt < tries - 1:
            time.sleep(2 ** min(attempt, 3))  # 1s, 2s, 4s, 8s backoff
    raise LLMError(f"{name} request failed after {attempt + 1} attempts: {last_error}")


def _take_key(keys: list[str]) -> tuple[str, float]:
    """Next key in turn that isn't resting, and 0. If all are resting: the one free soonest, and the wait."""
    global _key_turn
    with _key_lock:
        now = time.monotonic()
        for i in range(len(keys)):
            key = keys[(_key_turn + i) % len(keys)]
            if _key_rested_until.get(key, 0) <= now:
                _key_turn = (_key_turn + i + 1) % len(keys)
                return key, 0.0
        key = min(keys, key=lambda k: _key_rested_until.get(k, 0))
        return key, _key_rested_until[key] - now


def _rest_key(key: str, seconds: float) -> None:
    with _key_lock:
        _key_rested_until[key] = time.monotonic() + seconds


def _rate_limit_wait(resp: httpx.Response, attempt: int) -> float:
    """Seconds to wait after a 429: what Groq asks for (header or "try again in 3.7s"), capped."""
    wait = None
    try:
        wait = float(resp.headers.get("retry-after", ""))
    except ValueError:
        match = re.search(r"try again in (?:(\d+)m)?([\d.]+)(ms|s)", resp.text)
        if match:
            minutes, amount, unit = match.groups()
            wait = int(minutes or 0) * 60 + float(amount) / (1000 if unit == "ms" else 1)
    if wait is None:
        wait = 2 ** attempt
    return min(wait + 1, MAX_WAIT_SECONDS)
