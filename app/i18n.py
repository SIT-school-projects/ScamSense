"""Languages and translated text (see docs/I18N_PLAN.md).

The learner's choice is saved in the "lang" cookie by the selector in the top bar.
Text lives in app/locales/<lang>.json as flat "key": "text" pairs. A key missing from
a language falls back to English, then to the key itself, so a page never breaks.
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


def lang_of(request: Request | None) -> str:
    """The language saved in the "lang" cookie, or English if it is missing or not supported."""
    value = request.cookies.get("lang") if request is not None else None
    return value if value in LANGS else DEFAULT_LANG


@lru_cache
def catalog(lang: str) -> dict[str, str]:
    path = LOCALES_DIR / f"{lang}.json"
    if lang not in LANGS or not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def translate(lang: str, key: str, **params) -> str:
    """Text for `key` in `lang`, with {name} placeholders filled from `params`."""
    text = catalog(lang).get(key) or catalog(DEFAULT_LANG).get(key) or key
    return text.format(**params) if params else text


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
