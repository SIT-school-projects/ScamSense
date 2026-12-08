"""Translated training lessons (zh, ms, ta) must match the English ones in everything but the words."""
import json

import pytest

from app.routes import training
from tests.helpers import register

CATEGORIES = ["sms", "social_media", "email", "phone"]
LANGS = ["zh", "ms", "ta"]
PREFIXES = ("Scam: ", "Legitimate: ")


def read(category, lang="en"):
    folder = training.CONTENT_DIR if lang == "en" else training.CONTENT_DIR / lang
    return json.loads((folder / f"{category}.json").read_text(encoding="utf-8"))


def all_text(data):
    return json.dumps(data, ensure_ascii=False)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("category", CATEGORIES)
def test_translation_matches_english(category, lang):
    en, tr = read(category), read(category, lang)
    assert tr["category"] == en["category"]
    assert set(tr) == set(en) - {"author_note"}
    assert len(tr["lesson"]) == len(en["lesson"])
    for a, b in zip(en["lesson"], tr["lesson"]):
        assert set(a) == set(b) and b["heading"].strip() and b["body"].strip()
        # same shape of body: paragraphs, bullet lines and numbered lines
        assert a["body"].count("\n\n") == b["body"].count("\n\n")
        assert a["body"].count("\n- ") + a["body"].startswith("- ") == b["body"].count("\n- ") + b["body"].startswith("- ")
        assert a["body"].count("\n") == b["body"].count("\n")
    assert len(tr["examples"]) == len(en["examples"])
    for a, b in zip(en["examples"], tr["examples"]):
        assert b["verdict"] == a["verdict"] in ("scam", "legit")
        assert b.get("brand_name") == a.get("brand_name")
        assert b.get("official_domain") == a.get("official_domain")
        assert set(a) == set(b)
        assert b["message_text"].strip() and b["why"].strip()
        if a["message_text"].startswith("Subject: "):
            assert b["message_text"].startswith("Subject: ")
            assert b["message_text"].count("\n") == a["message_text"].count("\n")
    a, b = en["mini_question"], tr["mini_question"]
    assert b["correct_index"] == a["correct_index"]
    assert len(b["options"]) == len(a["options"]) == 4
    assert b["brand_name"] == a["brand_name"] and b["official_domain"] == a["official_domain"]
    for x, y in zip(a["options"], b["options"]):
        prefix = next(p for p in PREFIXES if x.startswith(p))
        assert y.startswith(prefix) and y[len(prefix):].strip()
    if a["message_text"].startswith("Subject: "):
        assert b["message_text"].startswith("Subject: ")
    assert b["explanation"].strip()


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("category", CATEGORIES)
def test_translation_keeps_urls_and_numbers(category, lang):
    import re

    en, tr = all_text(read(category)), all_text(read(category, lang))
    for domain in set(re.findall(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.example(?:/[a-z/]+)?", en)):
        assert domain in tr, domain
    for code in set(re.findall(r"\b(?:SP-\d+|\d{6})\b|#\d+", en)):
        assert code in tr, code


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("category", CATEGORIES)
def test_translation_does_not_use_english_product_name(category, lang):
    assert "ScamSense" not in all_text(read(category, lang))


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("category", CATEGORIES)
def test_loader_picks_language(category, lang):
    assert training.load_training(category, lang) == read(category, lang)
    assert training.load_training(category, "en") == read(category)
    assert training.load_training(category, "xx") == read(category)


def test_loader_falls_back_when_answer_key_differs(tmp_path, monkeypatch):
    (tmp_path / "zh").mkdir()
    en = read("sms")
    bad = read("sms", "zh")
    bad["mini_question"]["correct_index"] = (en["mini_question"]["correct_index"] + 1) % 4
    (tmp_path / "sms.json").write_text(json.dumps(en), encoding="utf-8")
    (tmp_path / "zh" / "sms.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(training, "CONTENT_DIR", tmp_path)
    training.load_training.cache_clear()
    try:
        assert training.load_training("sms", "zh") == en
        (tmp_path / "zh" / "sms.json").unlink()
        training.load_training.cache_clear()
        assert training.load_training("sms", "zh") == en
    finally:
        training.load_training.cache_clear()


def test_api_returns_cookie_language(client):
    register(client)
    zh = read("sms", "zh")
    client.cookies.set("lang", "zh")
    body = client.get("/api/training/sms").json()
    assert body["title"] == zh["title"]
    assert body["mini_question"]["options"] == zh["mini_question"]["options"]
    assert "correct_index" not in body["mini_question"]


def test_api_defaults_to_english_and_falls_back(client):
    register(client)
    en = read("sms")
    assert client.get("/api/training/sms").json()["title"] == en["title"]
    client.cookies.set("lang", "xx")
    assert client.get("/api/training/sms").json()["title"] == en["title"]


@pytest.mark.parametrize("lang", ["en", "zh", "ms", "ta"])
def test_answer_in_each_language(client, lang):
    register(client)
    client.cookies.set("lang", lang)
    en = read("sms")
    right = en["mini_question"]["correct_index"]
    wrong = client.post("/api/training/sms/answer", json={"choice": (right + 1) % 4})
    assert wrong.json()["correct"] is False
    ok = client.post("/api/training/sms/answer", json={"choice": right}).json()
    assert ok["correct"] is True
    assert ok["explanation"] == read("sms", lang)["mini_question"]["explanation"]
