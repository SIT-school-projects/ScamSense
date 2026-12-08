"""Languages and translated text (see docs/I18N_PLAN.md).

The learner's choice is saved in the "lang" cookie by the selector in the top bar.
Text lives in flat "key": "text" JSON files:
    app/locales/<lang>.json          shared page text
    app/locales/<lang>/<area>.json   one file per area (dashboard, test, call, errors...)
All files of a language are merged; a key may live in only one file. A key missing from a
language falls back to English, then to the key itself, so a page never breaks.
The certificate PDF, the verify page and the admin pages stay English (team decision).
"""
import json
from functools import lru_cache
from pathlib import Path

from fastapi import Request
from jinja2 import pass_context
from markupsafe import Markup, escape

# code -> name written in that language (what the selector shows)
LANGS = {"en": "English", "zh": "中文", "ms": "Bahasa Melayu", "ta": "தமிழ்"}
DEFAULT_LANG = "en"
LOCALES_DIR = Path(__file__).resolve().parent / "locales"
# Language names for AI prompts (the AI writes questions and calls in the learner's language).
PROMPT_NAMES = {
    "en": "English",
    "zh": "Simplified Chinese as used in Singapore",
    "ms": "Malay as used in Singapore (Bahasa Melayu, not Indonesian)",
    "ta": "Tamil as used in Singapore (simple, everyday spoken style)",
}


def lang_of(request: Request | None) -> str:
    """The language saved in the "lang" cookie, or English if it is missing or not supported."""
    value = request.cookies.get("lang") if request is not None else None
    return value if value in LANGS else DEFAULT_LANG


def locale_files(lang: str) -> list[Path]:
    files = [LOCALES_DIR / f"{lang}.json"]
    folder = LOCALES_DIR / lang
    if folder.is_dir():
        files += sorted(folder.glob("*.json"))
    return [f for f in files if f.exists()]


@lru_cache
def catalog(lang: str) -> dict[str, str]:
    """Every key of one language, merged from all its files. Raises if a key is in two files."""
    if lang not in LANGS:
        return {}
    merged: dict[str, str] = {}
    for path in locale_files(lang):
        for key, text in json.loads(path.read_text(encoding="utf-8")).items():
            if key in merged:
                raise ValueError(f"translation key {key!r} is defined twice ({path.name})")
            merged[key] = text
    return merged


def translate(lang: str, key: str, **params) -> str:
    """Text for `key` in `lang`, with {name} placeholders filled from `params`."""
    text = catalog(lang).get(key) or catalog(DEFAULT_LANG).get(key) or key
    return text.format(**params) if params else text


@lru_cache
def client_catalog(lang: str) -> dict[str, str]:
    """What the page scripts get (base.html #i18n): English with the chosen language on top."""
    return {**catalog(DEFAULT_LANG), **catalog(lang)}


# ---------- server error messages ----------
# Routes raise HTTPException with English text. Keys starting "error." in the English catalog
# hold those exact texts, so the error handler in app/main.py can show them in the learner's
# language without changing every route.


@lru_cache
def _error_keys() -> dict[str, str]:
    return {text: key for key, text in catalog(DEFAULT_LANG).items() if key.startswith("error.")}


def translate_error(lang: str, detail: str) -> str:
    key = _error_keys().get(detail)
    return translate(lang, key) if key else detail


# ---------- Jinja helpers (registered in app/routes/pages.py) ----------


@pass_context
def page_lang(context) -> str:
    """Language of the page being drawn. A page can pin one with force_lang (verify is always English)."""
    return context.get("force_lang") or lang_of(context.get("request"))


@pass_context
def jinja_t(context, key: str, **params) -> Markup:
    """{{ t("key", name=value) }} in templates. The text is escaped; a value built in the
    template as markup (e.g. a {% set %} block with <strong>) is inserted as markup."""
    text = translate(page_lang(context), key)
    return escape(text).format(**params) if params else escape(text)


@pass_context
def jinja_client_catalog(context) -> dict[str, str]:
    return client_catalog(page_lang(context))
