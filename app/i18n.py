"""Language choice (see docs/I18N_PLAN.md). For now only the selector exists:
it saves the learner's choice in a "lang" cookie. Translated text comes later."""
from fastapi import Request

# code -> name written in that language (what the selector shows)
LANGS = {"en": "English", "zh": "中文", "ms": "Bahasa Melayu", "ta": "தமிழ்"}
DEFAULT_LANG = "en"


def lang_of(request: Request | None) -> str:
    """The language saved in the "lang" cookie, or English if it is missing or not supported."""
    value = request.cookies.get("lang") if request is not None else None
    return value if value in LANGS else DEFAULT_LANG
