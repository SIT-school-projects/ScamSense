"""POST /api/admin/generate against A's real pipeline, with the LLM faked (no network, no cost)."""
import json
import re

import pytest
from sqlalchemy import select

from app.ai.llm import LLMError
from app.db import Question


def fake_generator(system, user, model):
    """Answers like the generator would, using the brand/domain/kind from the prompt."""
    brand = re.search(r"brand_name: (.+)", user).group(1).strip()
    domain = re.search(r"official_domain: (.+)", user).group(1).strip()
    kind = re.search(r"kind: (\w+)", user).group(1)
    if kind == "scam":
        text = f"{brand}: act within 1 hour or your account closes. Verify: {domain.split('.')[0]}-verify.example/login"
        options = [
            f"Scam: the link does not match {domain} and the deadline is meant to rush you",
            "Scam: real organisations never send any message containing a link at all",
            f"Legitimate: it mentions {brand} by name so it must be genuine",
            "Legitimate: organisations commonly ask you to verify through links in messages",
        ]
        correct = 0
    else:
        text = f"{brand}: your appointment is confirmed for 15 Mar. Details are in the app. No action needed."
        options = [
            "Scam: any message about an appointment is a scam",
            "Scam: the message does not include a phone number so it is fake",
            "Legitimate: no urgency, no link and no request for details; check the official app if unsure",
            "Legitimate: it has a friendly tone, which proves it is real",
        ]
        correct = 2
    return json.dumps(
        {
            "brand_name": brand,
            "official_domain": domain,
            "message_text": text,
            "options": options,
            "correct_index": correct,
            "red_flags": ["urgency"],
            "explanation": "Compare the link with the official domain.",
        }
    )


def make_checker(agree=True):
    def fake_checker(system, user, model):
        assert "correct_index" not in user  # the checker must never be shown the answer key
        # The pipeline shuffles the options, so find the right one by its text.
        right = "does not match" if "does not match" in user else "no urgency, no link"
        best = next(int(m.group(1)) for m in re.finditer(r"^(\d)\) (.*)$", user, re.M) if right in m.group(2))
        return json.dumps(
            {"best_index": best if agree else (best + 1) % 4, "ambiguous": False, "none_correct": False, "reason": "fake"}
        )

    return fake_checker


@pytest.fixture()
def admin_client(client):
    client.post(
        "/api/org/register",
        json={"org_name": "Org", "admin_name": "Boss", "email": "boss@example.com", "password": "password123"},
    )
    return client


def test_llm_outage_returns_trace_not_500(admin_client, monkeypatch):
    def boom(*a, **k):
        raise LLMError("down")

    monkeypatch.setattr("app.ai.generator.complete", boom)
    r = admin_client.post("/api/admin/generate", json={"category": "sms"})
    assert r.status_code == 200
    assert r.json()["approved"] is False and r.json()["question"] is None


def test_stored_questions_feed_the_duplicate_rule(admin_client, Session, monkeypatch):
    """Stored English questions (of the chosen category) are passed to the near-duplicate rule."""
    from app.ai import pipeline
    from app.db import Question
    with Session() as db:
        for lang, cat, text in (("en", "sms", "EN SMS stored"), ("en", "email", "EN EMAIL stored"), ("zh", "sms", "ZH SMS stored")):
            db.add(Question(category=cat, kind="scam", brand_name="SwiftParcel", official_domain="swiftparcel.example",
                            message_text=text, options=["a", "b", "c", "d"], correct_index=0, lang=lang, status="approved"))
        db.commit()
    seen = {}
    monkeypatch.setattr(pipeline, "run_pipeline", lambda **kw: seen.update(kw) or {"mock": False, "approved": False})
    assert admin_client.post("/api/admin/generate", json={"category": "sms"}).status_code == 200
    assert seen["existing_texts"] == ["EN SMS stored"]  # same category, English only

def test_generate_never_saves_a_question(admin_client, Session, monkeypatch):
    """Generate live is inspect-only (9 Dec): even an approved run, or an old client sending
    save=true, adds nothing to the question bank."""
    from app.db import Question
    monkeypatch.setattr("app.ai.generator.complete", fake_generator)
    monkeypatch.setattr("app.ai.checker.complete", make_checker(True))
    with Session() as db:
        before = db.query(Question).count()
    for body in ({"category": "sms"}, {"category": "sms", "save": True}):
        r = admin_client.post("/api/admin/generate", json=body)
        assert r.status_code == 200 and r.json()["approved"] is True
        assert "saved_question_id" not in r.json()
    with Session() as db:
        assert db.query(Question).count() == before

