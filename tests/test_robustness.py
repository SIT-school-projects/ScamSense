"""Bad input and odd requests give clean 4xx answers, not 500s."""
import pytest
from sqlalchemy import select

from app import config
from app.db import Question, UserQuestionSeen
from app.limiter import limiter
from tests.helpers import do_training, register

GOOD = {"name": "Ann", "email": "a@example.com", "password": "password123"}


# ---------- control characters ----------
@pytest.mark.parametrize("field", ["name", "email", "password", "org_code"])
def test_register_rejects_nul(client, field):
    body = {**GOOD, "org_code": "X-1", field: "ab\x00cd"}
    assert client.post("/api/register", json=body).status_code == 422


def test_register_rejects_other_control_chars_but_allows_tab(client):
    assert client.post("/api/register", json={**GOOD, "name": "A\x1bB"}).status_code == 422
    assert client.post("/api/register", json={**GOOD, "name": "A\tB"}).status_code == 201


@pytest.mark.parametrize("field", ["org_name", "admin_name", "email", "password"])
def test_org_register_rejects_nul(client, field):
    body = {"org_name": "Org", "admin_name": "Admin", "email": "o@example.com", "password": "password123"}
    body[field] = "ab\x00cd"
    assert client.post("/api/org/register", json=body).status_code == 422


@pytest.mark.parametrize("field", ["email", "password"])
def test_login_rejects_nul(client, field):
    body = {"email": "a@example.com", "password": "password123", field: "a\x00b"}
    assert client.post("/api/login", json=body).status_code == 422


def test_call_say_and_check_reject_nul(client, monkeypatch):
    register(client)
    do_training(client, "phone")
    attempt_id = client.post("/api/calls/start").json()["attempt_id"]
    assert client.post(f"/api/calls/{attempt_id}/say", json={"text": "hi\x00"}).status_code == 422
    r = client.post("/api/check", data={"text": "hello\x00world"})
    assert r.status_code == 422


def test_report_reason_rejects_nul(client, Session, questions):
    register(client)
    do_training(client, "email")
    attempt_id = client.post("/api/tests/email/start").json()["attempt_id"]
    q = client.get(f"/api/tests/{attempt_id}/questions/0").json()
    assert client.post(f"/api/questions/{q['id']}/report", json={"reason": "a\x00b"}).status_code == 422
    assert client.post(f"/api/questions/{q['id']}/report", json={"reason": "wrong"}).status_code == 201


# ---------- blank names ----------
def test_whitespace_only_names_rejected(client):
    assert client.post("/api/register", json={**GOOD, "name": "   "}).status_code == 422
    org = {"org_name": "Org", "admin_name": "Admin", "email": "o@example.com", "password": "password123"}
    assert client.post("/api/org/register", json={**org, "org_name": "  "}).status_code == 422
    assert client.post("/api/org/register", json={**org, "admin_name": "\t "}).status_code == 422


# ---------- 404 page ----------
HTML = {"accept": "text/html"}


def test_unknown_page_is_html_404(client):
    r = client.get("/no-such-page", headers=HTML)
    assert r.status_code == 404
    assert "text/html" in r.headers["content-type"]


def test_unknown_page_and_api_stay_json_without_html_accept(client):
    r = client.get("/api/no-such-thing", headers=HTML)
    assert r.status_code == 404 and r.json() == {"detail": "Not Found"}
    assert client.get("/no-such-page", headers={"accept": "application/json"}).json() == {"detail": "Not Found"}


def test_bad_result_id_is_html_404(client):
    r = client.get("/result/abc", headers=HTML)
    assert r.status_code == 404
    assert "text/html" in r.headers["content-type"]


# ---------- 429 ----------
def test_rate_limit_body_and_header(client):
    limiter.enabled = True
    try:
        limiter.reset()
        body = {"email": "x@example.com", "password": "wrong-password-1"}
        codes = [client.post("/api/login", json=body) for _ in range(12)]
        r = next(x for x in codes if x.status_code == 429)
    finally:
        limiter.enabled = False
        limiter.reset()
    assert r.json() == {"detail": "Too many attempts. Please wait a minute and try again."}
    assert r.headers["retry-after"] == "60"


# ---------- tests routes ----------
def test_duplicate_seen_insert_is_harmless(client, Session, questions, monkeypatch):
    """Two requests both saw 'not seen yet'; the second insert hits the unique constraint."""
    uid = register(client)["id"]
    do_training(client, "email")
    attempt_id = client.post("/api/tests/email/start").json()["attempt_id"]
    first = client.get(f"/api/tests/{attempt_id}/questions/0")
    assert first.status_code == 200
    with Session() as db:
        db.execute(UserQuestionSeen.__table__.delete())
        db.commit()
    from sqlalchemy.orm import Session as OrmSession

    real_scalar = OrmSession.scalar
    state = {"racing": True}

    def stale_scalar(self, stmt, *a, **k):  # the "seen?" lookup finds nothing, then a rival row appears
        out = real_scalar(self, stmt, *a, **k)
        if state["racing"] and "user_question_seen" in str(stmt):
            state["racing"] = False
            with Session() as other:
                other.add(UserQuestionSeen(user_id=uid, question_id=first.json()["id"]))
                other.commit()
            return None
        return out

    monkeypatch.setattr(OrmSession, "scalar", stale_scalar)
    again = client.get(f"/api/tests/{attempt_id}/questions/0")
    assert again.status_code == 200, again.text
    with Session() as db:
        assert len(db.scalars(select(UserQuestionSeen)).all()) == 1


def test_phone_attempt_is_not_a_question_test(client):
    register(client)
    do_training(client, "phone")
    attempt_id = client.post("/api/calls/start").json()["attempt_id"]
    assert client.get(f"/api/tests/{attempt_id}/questions/0").status_code == 404
    assert client.get(f"/api/tests/{attempt_id}/status").status_code == 404
    r = client.post(f"/api/tests/{attempt_id}/answer", json={"n": 0, "choice": 0})
    assert r.status_code == 404 and r.json()["detail"] == "Attempt not found"


# ---------- /api/check size ----------
def test_check_refuses_oversized_request_early(client):
    big = b"\x89PNG" + b"0" * (6 * 1024 * 1024)
    r = client.post("/api/check", data={"text": "hi"}, files={"image": ("a.png", big, "image/png")})
    assert r.status_code == 413
    assert r.json()["detail"] == "The screenshot is too big. Please use one under 4 MB."
    client.cookies.set("lang", "ms")
    r = client.post("/api/check", data={"text": "hi"}, files={"image": ("a.png", big, "image/png")})
    assert r.status_code == 413 and r.json()["detail"] != "The screenshot is too big. Please use one under 4 MB."
