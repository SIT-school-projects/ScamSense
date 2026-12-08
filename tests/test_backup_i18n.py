"""Backup question banks in zh, ms and ta match the English bank (see docs/I18N_PLAN.md section 8)."""
import json
import re
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db import Question
from scripts import seed_backup

DATA = Path(__file__).resolve().parent.parent / "data"
EN = json.loads((DATA / "backup_questions.json").read_text(encoding="utf-8"))
LANGS = ["zh", "ms", "ta"]
SAME = ("category", "kind", "scam_subtype", "difficulty", "brand_name", "official_domain", "correct_index")
URL = re.compile(r"[A-Za-z0-9@_-]+(?:\.[A-Za-z0-9_-]+)+(?:/[A-Za-z0-9._/-]*)?", re.ASCII)
NUMBER = re.compile(r"\d[\d,]*")


def load(lang):
    return json.loads((DATA / f"backup_questions.{lang}.json").read_text(encoding="utf-8"))


def facts(text):
    return sorted(u.rstrip(".") for u in URL.findall(text)), sorted(NUMBER.findall(text))


@pytest.mark.parametrize("lang", LANGS)
def test_same_items_as_english(lang):
    items = load(lang)
    assert len(items) == len(EN)
    for en, tr in zip(EN, items):
        assert tr["lang"] == lang
        for field in SAME:
            assert tr.get(field) == en.get(field), (lang, en["message_text"][:40], field)
        assert len(tr["options"]) == 4
        assert len(tr["red_flags"]) == len(en["red_flags"])
        assert tr["message_text"] != en["message_text"]


@pytest.mark.parametrize("lang", LANGS)
def test_prefixes_urls_and_numbers_are_kept(lang):
    for en, tr in zip(EN, load(lang)):
        for eo, to in zip(en["options"], tr["options"]):
            prefix = eo.split(": ", 1)[0] + ": "
            assert prefix in ("Scam: ", "Legitimate: ")
            assert to.startswith(prefix) and len(to) > len(prefix)
            assert eo.startswith(prefix)
        assert facts(tr["message_text"]) == facts(en["message_text"]), (lang, en["message_text"][:40])
        if en["message_text"].startswith("From: "):
            assert tr["message_text"].startswith("From: ")
            assert "\nSubject: " in tr["message_text"]


@pytest.mark.parametrize("lang", LANGS)
def test_no_english_product_name_and_no_empty_text(lang):
    for tr in load(lang):
        texts = [tr["message_text"], tr["explanation"], *tr["options"], *tr["red_flags"]]
        assert all(t.strip() for t in texts)
        assert not any("ScamSense" in t for t in texts)


def test_seeding_sets_lang_and_is_idempotent(Session):
    items = seed_backup.load_items()
    assert len(items) == len(EN) * 4
    with Session() as db:
        added, _ = seed_backup.seed(db, items)
        db.commit()
        assert added == len(items)
        counts = dict(db.execute(select(Question.lang, func.count()).group_by(Question.lang)).all())
        assert counts == {"en": len(EN), "zh": len(EN), "ms": len(EN), "ta": len(EN)}
        assert db.scalar(select(func.count()).where(Question.generator_model != "backup")) == 0
        assert db.scalar(select(func.count()).where(Question.status != "approved")) == 0
    with Session() as db:
        added, skipped = seed_backup.seed(db, items)
        db.commit()
        assert (added, skipped) == (0, len(items))
        assert db.scalar(select(func.count()).select_from(Question)) == len(items)



def test_backup_flag_tags_use_the_fixed_list_and_match_across_languages():
    from app.ai.generator import RED_FLAGS

    for lang in ("en", *LANGS):
        items = [i for i in seed_backup.load_items() if i["lang"] == lang]
        for en, item in zip(EN, items):
            assert item["flag_tags"] == en["flag_tags"]
            assert all(t in RED_FLAGS for t in item["flag_tags"])
            assert (1 <= len(item["flag_tags"]) <= 2) if item["kind"] == "scam" else item["flag_tags"] == []


def test_reseeding_fills_missing_flag_tags(Session):
    from sqlalchemy import update

    items = seed_backup.load_items()
    with Session() as db:
        seed_backup.seed(db, items)
        db.commit()
        db.execute(update(Question).values(flag_tags=None))  # as stored before 9 Dec
        db.commit()
    with Session() as db:
        seed_backup.seed(db, items)
        db.commit()
        assert db.scalar(select(func.count()).where(Question.flag_tags.is_(None))) == 0
