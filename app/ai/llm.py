"""Thin LLM provider wrapper so the provider can be swapped (SPEC.md section 5). Owner: A.

Everything else calls only `complete(system, user, model) -> str`.
"""
import time

import httpx

from app import config

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
TIMEOUT_SECONDS = 60
MAX_RETRIES = 3
RETRY_STATUSES = {429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    pass


def complete(system: str, user: str, model: str) -> str:
    provider = config.LLM_PROVIDER.lower()
    if provider == "groq":
        return _groq_complete(system, user, model)
    raise LLMError(f"Unsupported LLM_PROVIDER: {config.LLM_PROVIDER!r}")


def _groq_complete(system: str, user: str, model: str) -> str:
    if not config.LLM_API_KEY:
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
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"}

    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = httpx.post(GROQ_URL, json=payload, headers=headers, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            last_error = exc
        else:
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"]
            if resp.status_code not in RETRY_STATUSES:
                raise LLMError(f"Groq error {resp.status_code}: {resp.text[:300]}")
            last_error = LLMError(f"Groq error {resp.status_code}: {resp.text[:300]}")
        time.sleep(2 ** attempt)  # 1s, 2s, 4s backoff
    raise LLMError(f"Groq request failed after {MAX_RETRIES} attempts: {last_error}")
