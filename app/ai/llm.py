"""Thin LLM provider wrapper so the provider can be swapped (SPEC.md section 5). Owner: A.

Everything else calls only `complete(system, user, model) -> str`.
"""
import re
import time

import httpx

from app import config

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
TIMEOUT_SECONDS = 60
MAX_RETRIES = 5
MAX_WAIT_SECONDS = 30  # cap on how long we wait when Groq asks us to slow down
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
            if resp.status_code == 429 and attempt < MAX_RETRIES - 1:
                time.sleep(_rate_limit_wait(resp, attempt))
                continue
        if attempt < MAX_RETRIES - 1:
            time.sleep(2 ** attempt)  # 1s, 2s, 4s, 8s backoff
    raise LLMError(f"Groq request failed after {MAX_RETRIES} attempts: {last_error}")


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
