"""Scam Advisory Board: latest official Singapore scam advisories, explained simply.

Adaption's Responses API (POST /api/v1/responses) runs the model with the hosted `web_search`
tool limited to official domains. We then keep only items whose source URL is on the
allowlist AND was really returned by the search (web_search_call results or url_citation
annotations), so the model cannot invent a source. Text is cleaned of stray links and phone
numbers. English is stored first; zh/ms/ta come from one chat call per language.

Nothing here may break the rest of the app: callers swallow `AdvisoryError`.
"""
import json
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.ai import llm
from app.db import Advisory, get_session_factory
from app.i18n import LANGS, PROMPT_NAMES

log = logging.getLogger(__name__)

RESPONSES_URL = "https://api.prod.adaptionlabs.ai/api/v1/responses"
ALLOWED_DOMAINS = ["police.gov.sg", "scamshield.gov.sg", "scamalert.sg", "gov.sg", "mas.gov.sg", "csa.gov.sg"]
CATEGORIES = ("sms", "social_media", "email", "phone", "other")
TIMEOUT_SECONDS = 120
MAX_ITEMS = 8
SHOW_LATEST = 12
STALE_AFTER = timedelta(hours=12)
RETRY_AFTER = timedelta(minutes=30)  # after an attempt (even a failed one), don't start another sooner
TEXT_FIELDS = ("title", "scam_type", "summary")
LIST_FIELDS = ("red_flags", "what_to_do")
LIMITS = {"title": 140, "scam_type": 60, "summary": 400, "item": 160}
MAX_LIST = {"red_flags": 4, "what_to_do": 3}


class AdvisoryError(RuntimeError):
    pass


# ---------- URLs and text cleaning ----------


def host_allowed(url: str) -> bool:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        return False
    return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)


def normalize_url(url: str) -> str:
    """For comparing URLs: no fragment, no trailing slash, lowercase scheme and host."""
    parts = urlsplit(url.strip())
    path = parts.path.rstrip("/")
    query = f"?{parts.query}" if parts.query else ""
    return f"{parts.scheme.lower()}://{(parts.netloc or '').lower()}{path}{query}"


_URL_RE = re.compile(r"(?:https?://|www\.)[^\s)\]>\"']+", re.I)
_PHONE_RE = re.compile(r"(?<![\w.])\+?\d[\d \-]{6,}\d(?![\w])")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _drop_phone(match: re.Match) -> str:
    """Remove phone-like numbers (8 or more digits), but not ISO dates."""
    text = match.group(0)
    if _DATE_RE.fullmatch(text.strip()) or sum(c.isdigit() for c in text) < 8:
        return text
    return ""


def clean_text(text: object, limit: int) -> str:
    """One line of plain text: links not on the allowlist and phone numbers removed, length capped."""
    if not isinstance(text, str):
        return ""

    def link(match: re.Match) -> str:
        url = match.group(0).rstrip(".,;:!?")
        full = url if url.lower().startswith("http") else "https://" + url
        return match.group(0) if host_allowed(full) else ""

    text = _URL_RE.sub(link, text)
    text = _PHONE_RE.sub(_drop_phone, text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def clean_list(value: object, name: str) -> list[str]:
    if not isinstance(value, list):
        return []
    items = (clean_text(v, LIMITS["item"]) for v in value)
    return [i for i in items if i][: MAX_LIST[name]]


def parse_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None
    return parsed if parsed <= date.today() + timedelta(days=1) else None


# ---------- the Responses API call ----------


def build_request(lang: str = "en") -> dict:
    language = PROMPT_NAMES.get(lang, PROMPT_NAMES["en"])
    instructions = (
        "You help children and elderly people in Singapore understand scams. Search ONLY the official "
        "Singapore sources you are given for the most recent scam advisories and alerts. Never invent an "
        "advisory, a link or a date. Use simple, short words (reading age 10). Do not include phone "
        "numbers or links inside the text fields. Reply with JSON only."
    )
    prompt = (
        f"Find up to {MAX_ITEMS} of the most recent scam advisories. Write all text in {language}. "
        'Reply with JSON: {"advisories": [{"title": str, "scam_type": str (short name of the scam), '
        f'"category": one of {", ".join(CATEGORIES)} (the channel scammers use), '
        '"summary": str (2 plain sentences), "red_flags": [2 to 4 short strings], '
        '"what_to_do": [2 to 3 short strings], "source_url": str (the exact page you found it on), '
        '"published_date": "YYYY-MM-DD" or null}]}'
    )
    return {
        "model": config.ADVISORY_MODEL,
        "instructions": instructions,
        "input": prompt,
        "tools": [{
            "type": "web_search",
            "search_context_size": "high",
            "filters": {"allowed_domains": list(ALLOWED_DOMAINS)},
            "user_location": {"type": "approximate", "country": "SG"},
        }],
        "temperature": 0.2,
        "max_output_tokens": 4000,
    }


def _call_responses(payload: dict) -> dict:
    keys = config.ADAPTION_API_KEYS
    if not keys:
        raise AdvisoryError("no API key set")
    key, wait = llm._take_key(keys)
    if wait > 0:
        time.sleep(min(wait, llm.MAX_WAIT_SECONDS))
    try:
        resp = httpx.post(RESPONSES_URL, json=payload, headers={"Authorization": f"Bearer {key}"},
                          timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise AdvisoryError(f"Adaption request failed: {exc}") from exc
    if resp.status_code != 200:
        raise AdvisoryError(f"Adaption error {resp.status_code}: {resp.text[:300]}")
    try:
        return resp.json()
    except ValueError as exc:
        raise AdvisoryError("Adaption returned something that is not JSON") from exc


def real_source_urls(response: dict) -> set[str]:
    """URLs the search really returned: web_search_call results/sources and url_citation annotations."""
    urls: set[str] = set()

    def add(value: object) -> None:
        if isinstance(value, str) and value.strip():
            try:
                urls.add(normalize_url(value))
            except ValueError:
                pass

    for item in response.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "web_search_call":
            for result in item.get("results") or []:
                if isinstance(result, dict):
                    add(result.get("url"))
            for source in (item.get("action") or {}).get("sources") or []:
                add(source.get("url") if isinstance(source, dict) else source)
        for part in item.get("content") or []:
            for note in (part.get("annotations") or []) if isinstance(part, dict) else []:
                if isinstance(note, dict) and note.get("type") == "url_citation":
                    add(note.get("url"))
    return urls


def response_text(response: dict) -> str:
    if isinstance(response.get("output_text"), str) and response["output_text"].strip():
        return response["output_text"]
    parts = []
    for item in response.get("output") or []:
        if isinstance(item, dict) and item.get("type") == "message":
            parts += [p.get("text") or "" for p in item.get("content") or [] if isinstance(p, dict)]
    return "".join(parts)


def extract_json(text: str):
    """The JSON object or list in a model reply (it may be wrapped in a code fence or prose)."""
    text = text.strip()
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except ValueError:
                continue
    raise AdvisoryError("the reply held no JSON")


def parse_response(response: dict) -> list[dict]:
    """Advisories from a Responses API reply, with the anti-made-up rules applied."""
    data = extract_json(response_text(response))
    raw_items = data.get("advisories") if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        raise AdvisoryError("the reply held no advisory list")
    real = real_source_urls(response)
    seen: set[str] = set()
    items = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        url = raw.get("source_url")
        if not isinstance(url, str) or not host_allowed(url) or len(url.strip()) > 1000:
            continue
        key = normalize_url(url)
        if key not in real or key in seen:  # not returned by the search, or a duplicate
            continue
        item = {name: clean_text(raw.get(name), LIMITS[name]) for name in TEXT_FIELDS}
        if not (item["title"] and item["summary"]):
            continue
        for name in LIST_FIELDS:
            item[name] = clean_list(raw.get(name), name)
        category = raw.get("category") if raw.get("category") in CATEGORIES else "other"
        seen.add(key)
        items.append({**item, "category": category, "source_url": url.strip(),
                      "published_date": parse_date(raw.get("published_date"))})
    return items[:MAX_ITEMS]


def fetch(lang: str = "en") -> list[dict]:
    """Ask Adaption for the latest official advisories (text written in `lang`)."""
    return parse_response(_call_responses(build_request(lang)))


# ---------- translations ----------


def translate_items(items: list[dict], lang: str) -> list[dict] | None:
    """The text fields of `items` in `lang`, same order, or None if the AI's reply is unusable."""
    if lang == "en" or not items:
        return None
    source = [{k: it[k] for k in (*TEXT_FIELDS, *LIST_FIELDS)} for it in items]
    system = (
        f"You translate scam advisories into {PROMPT_NAMES[lang]}, for children and elderly readers. "
        "Use simple, everyday words. Keep brand names, organisation names and numbers as written. "
        "Do not add links or phone numbers. Reply with JSON only."
    )
    user = ('Translate every text value. Return {"items": [...]} with the same number of items, in the same '
            "order, with the same keys (title, scam_type, summary, red_flags, what_to_do).\n"
            + json.dumps({"items": source}, ensure_ascii=False))
    try:
        data = extract_json(llm.adaption_complete(system, user, config.ADVISORY_MODEL))
        rows = data.get("items") if isinstance(data, dict) else data
        if not isinstance(rows, list) or len(rows) != len(items):
            return None
        out = []
        for row in rows:
            if not isinstance(row, dict):
                return None
            one = {name: clean_text(row.get(name), LIMITS[name]) for name in TEXT_FIELDS}
            for name in LIST_FIELDS:
                one[name] = clean_list(row.get(name), name)
            if not (one["title"] and one["summary"]):
                return None
            out.append(one)
        return out
    except (AdvisoryError, llm.LLMError, ValueError, KeyError) as exc:
        log.warning("advisory translation to %s failed: %s", lang, exc)
        return None


# ---------- storage ----------


def _text_content(item: dict) -> dict:
    return {k: item[k] for k in (*TEXT_FIELDS, *LIST_FIELDS)}


def upsert(db: Session, items: list[dict], translations: dict[str, list[dict]] | None = None) -> int:
    """Save English items (and any translations, same order) by source_url. Returns how many rows."""
    now = datetime.now(timezone.utc)
    for index, item in enumerate(items):
        row = db.scalar(select(Advisory).where(Advisory.source_url == item["source_url"]))
        content = dict(row.content) if row else {}
        content["en"] = _text_content(item)
        for lang, rows in (translations or {}).items():
            if rows and index < len(rows):
                content[lang] = rows[index]
        if row is None:
            db.add(Advisory(source_url=item["source_url"], category=item["category"],
                            published_date=item.get("published_date"), content=content, fetched_at=now))
        else:
            row.category = item["category"]
            row.published_date = item.get("published_date") or row.published_date
            row.content = content
            row.fetched_at = now
    db.commit()
    return len(items)


MAX_NEW_PER_REFRESH = 3  # pages read and summarised per background run (about 30 s of AI each)


def refresh(db: Session) -> int:
    """Fetch, translate and store. Tries Adaption web search first; if that fails (it is disabled
    on our account), reads new advisories from the police sitemap instead (advisory_pages).
    Raises AdvisoryError when nothing could be stored."""
    try:
        items = fetch("en")
        if not items:
            raise AdvisoryError("no verified advisories in the reply")
    except AdvisoryError as exc:
        log.info("advisory web search unavailable (%s); reading the police sitemap", exc)
        return refresh_from_sitemap(db)
    translations = {lang: rows for lang in LANGS if lang != "en"
                    if (rows := translate_items(items, lang))}
    return upsert(db, items, translations)


def refresh_from_sitemap(db: Session, limit: int = MAX_NEW_PER_REFRESH) -> int:
    """Add up to `limit` advisories we don't have yet, newest first, from the police sitemap."""
    from app.ai import advisory_pages  # imported here: it imports this module

    have = {u.lower() for u in db.scalars(select(Advisory.source_url))}
    new = [e for e in advisory_pages.discover() if e["url"].lower() not in have][:limit]
    items = []
    for entry in new:
        try:
            item = advisory_pages.build_item(entry)
        except (advisory_pages.PageError, llm.LLMError, ValueError) as exc:
            log.warning("could not add advisory %s: %s", entry.get("url"), exc)
            continue
        item.pop("_from", None)
        items.append(item)
    if not items:
        raise AdvisoryError("no new advisories in the police sitemap")
    translations = {lang: rows for lang in LANGS if lang != "en"
                    if (rows := translate_items(items, lang))}
    return upsert(db, items, translations)


def latest(db: Session, limit: int = SHOW_LATEST) -> list[Advisory]:
    return list(db.scalars(
        select(Advisory)
        .order_by(Advisory.published_date.desc().nullslast(), Advisory.fetched_at.desc())
        .limit(limit)))


def newest_fetch(db: Session) -> datetime | None:
    return db.scalar(select(Advisory.fetched_at).order_by(Advisory.fetched_at.desc()).limit(1))


def view(row: Advisory, lang: str) -> dict | None:
    """One row as the page and API show it, in `lang` (English if that translation is missing)."""
    text = (row.content or {}).get(lang) or (row.content or {}).get("en")
    if not text:
        return None
    return {**text, "category": row.category, "source_url": row.source_url,
            "published_date": row.published_date.isoformat() if row.published_date else None,
            "lang": lang if (row.content or {}).get(lang) else "en"}


# ---------- background refresh when the board is opened ----------

_lock = threading.Lock()
_last_attempt: datetime | None = None


def _run_refresh() -> None:
    try:
        db = get_session_factory()()
        try:
            refresh(db)
        finally:
            db.close()
    except Exception:  # never let advisories affect anything else
        log.exception("advisory refresh failed")
    finally:
        _lock.release()


def refresh_if_stale(db: Session) -> bool:
    """Start ONE background refresh if there is an API key and the newest advisory is over 12
    hours old (or there are none). Never blocks, never raises. True if a thread was started."""
    global _last_attempt
    try:
        if not config.ADAPTION_API_KEYS:
            return False
        newest = newest_fetch(db)
        now = datetime.now(timezone.utc)
        if newest is not None:
            newest = newest if newest.tzinfo else newest.replace(tzinfo=timezone.utc)
            if now - newest < STALE_AFTER:
                return False
        if not _lock.acquire(blocking=False):
            return False
        if _last_attempt and now - _last_attempt < RETRY_AFTER:
            _lock.release()
            return False
        _last_attempt = now
        try:
            threading.Thread(target=_run_refresh, name="advisory-refresh", daemon=True).start()
        except Exception:
            _lock.release()
            raise
        return True
    except Exception:
        log.exception("could not start advisory refresh")
        return False
