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


def test_generate_saves_approved_question(admin_client, Session, monkeypatch):
    monkeypatch.setattr("app.ai.generator.complete", fake_generator)
    monkeypatch.setattr("app.ai.checker.complete", make_checker(True))
    r = admin_client.post("/api/admin/generate", json={"category": "sms", "difficulty": "easy", "save": True})
    assert r.status_code == 200, r.text
    trace = r.json()
    assert trace["approved"] is True and trace["mock"] is False
    assert trace["validation"]["passed"] is True and trace["checker"]["agrees"] is True
    with Session() as db:
        q = db.get(Question, trace["saved_question_id"])
        assert q.status == "approved" and q.category == "sms" and q.checker_agrees is True


def test_generate_without_save_stores_nothing(admin_client, Session, monkeypatch):
    monkeypatch.setattr("app.ai.generator.complete", fake_generator)
    monkeypatch.setattr("app.ai.checker.complete", make_checker(True))
    r = admin_client.post("/api/admin/generate", json={"category": "email"})
    assert r.status_code == 200 and r.json()["saved_question_id"] is None
    with Session() as db:
        assert db.scalars(select(Question)).all() == []


def test_checker_disagreement_is_not_saved(admin_client, Session, monkeypatch):
    monkeypatch.setattr("app.ai.generator.complete", fake_generator)
    monkeypatch.setattr("app.ai.checker.complete", make_checker(False))
    r = admin_client.post("/api/admin/generate", json={"category": "sms", "save": True})
    assert r.status_code == 200 and r.json()["saved_question_id"] is None and "Not saved" in r.json()["save_note"]
    assert r.json()["checker"]["agrees"] is False  # the trace is still returned so the page can show why
    with Session() as db:
        assert db.scalars(select(Question)).all() == []


def test_llm_outage_returns_trace_not_500(admin_client, monkeypatch):
    def boom(*a, **k):
        raise LLMError("down")

    monkeypatch.setattr("app.ai.generator.complete", boom)
    r = admin_client.post("/api/admin/generate", json={"category": "sms"})
    assert r.status_code == 200
    assert r.json()["approved"] is False and r.json()["question"] is None
    r = admin_client.post("/api/admin/generate", json={"category": "sms", "save": True})
    assert r.status_code == 200 and r.json()["saved_question_id"] is None


def test_stored_questions_feed_the_duplicate_rule(admin_client, monkeypatch):
    """Repeated runs must eventually be refused as near-duplicates of what is already stored."""
    monkeypatch.setattr("app.ai.generator.complete", fake_generator)
    monkeypatch.setattr("app.ai.checker.complete", make_checker(True))
    assert admin_client.post("/api/admin/generate", json={"category": "sms", "save": True}).status_code == 200
    results = [admin_client.post("/api/admin/generate", json={"category": "sms", "save": True}).json() for _ in range(15)]
    refused = [r for r in results if r["saved_question_id"] is None]
    assert refused and refused[0]["validation"]["passed"] is False  # stopped by the near-duplicate rule
