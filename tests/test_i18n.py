"""Translation catalogs (app/locales) and the t() helpers. No database needed."""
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
STATIC_JS = ROOT / "app" / "static" / "js"
LANGS = list(i18n.LANGS)
OTHER_LANGS = [lang for lang in LANGS if lang != "en"]
# Admin pages stay English (team decision), so their scripts need no keys.
ENGLISH_ONLY_JS = {"admin.js", "admin_generate.js"}
KEY_RE = r"""\b(?:t|plural)\(\s*["'`]([a-z_]+(?:\.[a-z0-9_]+)+)["'`]"""


def load(lang):
    return i18n.catalog(lang)


def placeholders(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_every_language_has_a_catalog():
    for lang in LANGS:
        assert load(lang), lang


def test_area_files_match_across_languages():
    """Every area file in en/ exists in each other language, with the same keys."""
    en_dir = i18n.LOCALES_DIR / "en"
    for en_file in sorted(en_dir.glob("*.json")):
        en_keys = set(json.loads(en_file.read_text(encoding="utf-8")))
        for lang in OTHER_LANGS:
            other = i18n.LOCALES_DIR / lang / en_file.name
            assert other.exists(), f"missing {lang}/{en_file.name}"
            assert set(json.loads(other.read_text(encoding="utf-8"))) == en_keys, f"{lang}/{en_file.name}"


@pytest.mark.parametrize("lang", OTHER_LANGS)
def test_same_keys_as_english(lang):
    en, other = load("en"), load(lang)
    assert set(other) == set(en), {"missing": set(en) - set(other), "extra": set(other) - set(en)}


@pytest.mark.parametrize("lang", LANGS)
def test_no_empty_text_and_same_placeholders(lang):
    en, other = load("en"), load(lang)
    for key, text in other.items():
        assert text.strip(), key
        assert placeholders(text) == placeholders(en[key]), key


@pytest.mark.parametrize("lang", OTHER_LANGS)
def test_translations_hold_no_product_name_in_english(lang):
    """The product name is translated too (brand.name)."""
    for key, text in load(lang).items():
        assert "ScamSense" not in text, key


def test_every_key_used_in_templates_exists():
    en = load("en")
    used = set()
    for path in TEMPLATES.glob("*.html"):
        used |= set(re.findall(KEY_RE, path.read_text(encoding="utf-8")))
    assert used, "no t() calls found"
    assert used - set(en) == set()


def test_every_key_used_in_page_scripts_exists():
    en = load("en")
    missing = {}
    for path in STATIC_JS.rglob("*.js"):
        if path.name == "i18n.js":  # the helper itself; its comments hold example keys
            continue
        keys = set(re.findall(KEY_RE, path.read_text(encoding="utf-8"))) - set(en)
        if keys:
            missing[str(path.relative_to(STATIC_JS))] = sorted(keys)
    assert missing == {}


def test_plural_keys_come_in_pairs():
    en = load("en")
    for key in en:
        if key.endswith(".one"):
            assert key[:-4] + ".other" in en, key
        if key.endswith(".other"):
            assert key[:-6] + ".one" in en, key


def test_translate_falls_back_to_english_then_key():
    assert i18n.translate("ta", "nav.login") == load("ta")["nav.login"]
    assert i18n.translate("xx", "nav.login") == "Log in"
    assert i18n.translate("zh", "no.such_key") == "no.such_key"
    assert i18n.translate("en", "question.official_domain", domain="a.example") == "Official domain: a.example"


def test_error_texts_are_translated():
    errors = {k: v for k, v in load("en").items() if k.startswith("error.")}
    for key, english in errors.items():
        assert i18n.translate_error("en", english) == english
        assert i18n.translate_error("zh", english) == load("zh")[key]
    assert i18n.translate_error("zh", "some text nobody listed") == "some text nobody listed"


@pytest.mark.parametrize("lang", LANGS)
def test_login_page_in_each_language(lang):
    # The landing page was removed (9 Dec): "/" redirects, so check the sign-in page.
    client = TestClient(app)
    client.cookies.set("lang", lang)
    html = client.get("/login").text
    assert f'<html lang="{lang}"' in html
    assert load(lang)["form.email"] in html
    assert load(lang)["base.disclaimer"] in html
    title = html.split("<title>", 1)[1].split("</title>", 1)[0]
    assert load(lang)["brand.name"] in title
    assert 'id="i18n"' in html
