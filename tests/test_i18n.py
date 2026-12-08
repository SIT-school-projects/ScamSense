"""Translation catalogs (app/locales/*.json) and the t() helper. No database needed."""
import json
import re
import string
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import i18n
from app.main import app

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "app" / "templates"
LANGS = list(i18n.LANGS)


def load(lang):
    return json.loads((i18n.LOCALES_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def placeholders(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_every_language_has_a_catalog():
    for lang in LANGS:
        assert load(lang), lang


@pytest.mark.parametrize("lang", [l for l in LANGS if l != "en"])
def test_same_keys_as_english(lang):
    en, other = load("en"), load(lang)
    assert set(other) == set(en), {"missing": set(en) - set(other), "extra": set(other) - set(en)}


@pytest.mark.parametrize("lang", LANGS)
def test_no_empty_text_and_same_placeholders(lang):
    en, other = load("en"), load(lang)
    for key, text in other.items():
        assert text.strip(), key
        assert placeholders(text) == placeholders(en[key]), key


def test_every_key_used_in_templates_exists():
    en = load("en")
    used = set()
    for path in TEMPLATES.glob("*.html"):
        used |= set(re.findall(r"""\bt\(\s*["']([a-z_]+\.[a-z0-9_]+)["']""", path.read_text(encoding="utf-8")))
    assert used, "no t() calls found"
    assert used - set(en) == set()


def test_translate_falls_back_to_english_then_key():
    assert i18n.translate("ta", "nav.login") == load("ta")["nav.login"]
    assert i18n.translate("xx", "nav.login") == "Log in"
    assert i18n.translate("zh", "no.such_key") == "no.such_key"
    assert i18n.translate("en", "question.official_domain", domain="a.example") == "Official domain: a.example"


@pytest.mark.parametrize("lang", LANGS)
def test_login_page_in_each_language(lang):
    # The landing page was removed (9 Dec): "/" redirects, so check the sign-in page.
    client = TestClient(app)
    client.cookies.set("lang", lang)
    html = client.get("/login").text
    assert f'<html lang="{lang}"' in html
    assert load(lang)["form.email"] in html
    assert load(lang)["base.disclaimer"] in html
