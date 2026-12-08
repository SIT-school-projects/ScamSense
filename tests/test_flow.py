"""End-to-end checks of the backend rules: auth, training lock, grading, certificates, expiry, admin scope."""
import random
import types
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app import config
from app.limiter import limiter
from app.db import Certificate, Question, TestAttempt, TrainingProgress, utcnow
from tests.helpers import answer_all, do_training, pass_everything, register, take_test


# ---------- auth ----------
def test_register_login_logout(client):
    register(client)
    assert client.get("/api/me").json()["user"]["email"] == "a@example.com"
    client.post("/api/logout")
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/login", json={"email": "A@Example.com", "password": "password123"}).status_code == 200
    assert client.post("/api/login", json={"email": "a@example.com", "password": "wrong-pass"}).status_code == 401


def test_duplicate_email_and_bad_org_code(client):
    register(client)
    r = client.post("/api/register", json={"name": "B", "email": "a@example.com", "password": "password123"})
    assert r.status_code == 409
    r = client.post(
        "/api/register", json={"name": "B", "email": "b@example.com", "password": "password123", "org_code": "NOPE-1"}
    )
    assert r.status_code == 422


def test_password_is_hashed(client, Session):
    register(client)
    from app.db import User

    with Session() as db:
        assert db.scalar(select(User)).password_hash.startswith("$argon2")


# ---------- training lock and test rules ----------
def test_test_locked_until_training_done(client, questions):
    register(client)
    assert client.post("/api/tests/sms/start").status_code == 403
    do_training(client, "sms")
    assert client.post("/api/tests/sms/start").status_code == 200


def test_wrong_training_answer_does_not_unlock(client, questions):
    register(client)
    r = client.post("/api/training/sms/answer", json={"choice": 1})
    assert r.json()["correct"] is False
    assert client.post("/api/tests/sms/start").status_code == 403


def test_served_content_never_leaks_answers(client, Session, questions):
    register(client)
    training = client.get("/api/training/sms").json()
    assert "correct_index" not in training["mini_question"] and "explanation" not in training["mini_question"]
    do_training(client, "sms")
    started = client.post("/api/tests/sms/start").json()
    assert set(started) == {"attempt_id", "category", "total"} and started["total"] == config.QUESTIONS_PER_TEST
    served, replies = answer_all(client, Session, started["attempt_id"], lambda n, key: key)
    for n, q in enumerate(served):
        assert set(q) == {"n", "id", "brand_name", "official_domain", "message_text", "options"} and q["n"] == n
    # feedback comes only in the answer reply
    assert {"correct_index", "red_flags", "explanation", "correct"} <= set(replies[0])


def test_grading_pass_and_fail(client, Session, questions):
    register(client)
    do_training(client, "sms")
    bad = take_test(client, Session, "sms", right=False)
    assert bad["score"] == 0 and bad["passed"] is False
    good = take_test(client, Session, "sms", right=True)
    assert good["score"] == 5 and good["passed"] is True
    assert all(item["correct"] for item in good["review"])
    prog = client.get("/api/progress").json()["categories"][0]
    assert prog["passed"] is True and prog["best_score"] == 5


def test_pass_mark_is_four_of_five(client, Session, questions):
    register(client)
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    _, replies = answer_all(client, Session, attempt, lambda n, key: (key + 1) % 4 if n == 0 else key)
    assert [r["finished"] for r in replies] == [False] * 4 + [True]
    assert replies[0]["correct"] is False and replies[-1]["score"] == 4 and replies[-1]["passed"] is True
    assert replies[0]["score"] is None  # no score until the end


def test_mix_is_three_scam_two_legit(client, Session, questions):
    register(client)
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    served, _ = answer_all(client, Session, attempt, lambda n, key: key)
    with Session() as db:
        kinds = [db.get(Question, q["id"]).kind for q in served]
    assert kinds.count("scam") == 3 and kinds.count("legit") == 2


def test_one_at_a_time_rules(client, Session, questions):
    register(client)
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    base = f"/api/tests/{attempt}"
    assert client.get(f"{base}/questions/1").status_code == 409  # question 0 not answered yet
    assert client.post(f"{base}/answer", json={"n": 0, "choice": 0}).status_code == 409  # not served yet
    assert client.get(f"{base}/questions/0").status_code == 200
    assert client.post(f"{base}/answer", json={"n": 0, "choice": 9}).status_code == 422
    assert client.post(f"{base}/answer", json={"n": 7, "choice": 0}).status_code == 422
    assert client.post(f"{base}/answer", json={"n": 0, "choice": 0}).status_code == 200
    assert client.post(f"{base}/answer", json={"n": 0, "choice": 1}).status_code == 409  # can't change it
    assert client.get(f"{base}/questions/5").status_code == 404
    assert client.get(f"{base}/result").status_code == 409  # not finished


def test_cannot_touch_someone_elses_attempt(client, questions):
    register(client, email="a@example.com")
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    client.post("/api/logout")
    register(client, email="b@example.com", name="Bob")
    assert client.get(f"/api/tests/{attempt}/questions/0").status_code == 404
    assert client.post(f"/api/tests/{attempt}/answer", json={"n": 0, "choice": 0}).status_code == 404
    assert client.get(f"/api/tests/{attempt}/result").status_code == 404


def test_new_start_abandons_old_attempt(client, Session, questions):
    register(client)
    do_training(client, "sms")
    first = client.post("/api/tests/sms/start").json()["attempt_id"]
    second = client.post("/api/tests/sms/start").json()["attempt_id"]
    assert first != second
    assert client.get(f"/api/tests/{first}/questions/0").status_code == 404


def test_retake_prefers_unseen_questions(client, Session, questions):
    register(client)
    do_training(client, "sms")
    ids = []
    for _ in range(2):
        attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
        served, _ = answer_all(client, Session, attempt, lambda n, key: key)
        ids.append({q["id"] for q in served})
    assert not ids[0] & ids[1]  # pool is big enough for two disjoint tests


def test_small_pool_returns_503(client):
    register(client)
    do_training(client, "sms")
    assert client.post("/api/tests/sms/start").status_code == 503


def test_ai_pool_questions_are_not_a_fallback(client, Session):
    """Since 8 Dec the fallback is the hand-written backup bank only."""
    from scripts.seed_dev_questions import build

    with Session() as db:
        for kind, n in (("scam", 3), ("legit", 2)):
            for i in range(n):
                db.add(Question(**build("sms", kind, i), generator_model="openai/gpt-oss-120b", status="approved"))
        db.commit()
    register(client)
    do_training(client, "sms")
    assert client.post("/api/tests/sms/start").status_code == 503


# ---------- live generation (fake pipeline, no real AI) ----------
def _fake_trace(category, kind, text, approved=True, lang="en"):
    q = {
        "category": category, "kind": kind, "scam_subtype": "parcel_fee", "difficulty": "easy",
        "brand_name": "SwiftParcel", "official_domain": "swiftparcel.example", "message_text": text,
        "options": ["Scam: reason number one here", "Scam: reason number two here",
                    "Legitimate: reason number three", "Legitimate: reason number four"],
        "correct_index": 0 if kind == "scam" else 2, "red_flags": [],
        "explanation": "Because." if lang == "en" else "因为这样。",
    }
    recipe = {"category": category, "kind": kind, "brand_name": "SwiftParcel",
              "official_domain": "swiftparcel.example", "lang": lang}
    return {"recipe": recipe, "question": q, "generator_model": "fake-gen", "approved": approved,
            "checker": {"model": "fake-check", "agrees": approved}}


@pytest.fixture()
def live(monkeypatch):
    """Turn live generation on, run slot threads synchronously, and fake the pipeline.
    Set `live.fail_first` to make the first N passes fail."""
    from app.ai import live_test, pipeline

    state = types.SimpleNamespace(calls=0, fail_first=0, langs=[])

    def fake_run_pipeline(category=None, kind=None, existing_texts=None, lang="en", **_):
        state.calls += 1
        state.langs.append(lang)
        text = uuid.uuid4().hex + " " + uuid.uuid4().hex  # distinct, so the duplicate check passes
        if lang == "zh":  # random Chinese characters: distinct, and passes the language check
            text = "".join(chr(random.randint(0x4E00, 0x9FA0)) for _ in range(30))
        return _fake_trace(category, kind, text, approved=state.calls > state.fail_first, lang=lang)

    monkeypatch.setattr(config, "LLM_API_KEYS", ["fake-key"])
    monkeypatch.setattr(live_test, "_spawn", lambda fn, *args: fn(*args))
    monkeypatch.setattr(pipeline, "run_pipeline", fake_run_pipeline)
    return state


def test_live_questions_are_generated_and_kept_private(client, Session, live):
    register(client)
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    served, replies = answer_all(client, Session, attempt, lambda n, key: key)
    assert live.calls == 5 and replies[-1]["score"] == 5
    with Session() as db:
        rows = [db.get(Question, q["id"]) for q in served]
    assert all(r.status == "live" and r.generator_model == "fake-gen" for r in rows)
    assert sorted(r.kind for r in rows) == ["legit", "legit", "scam", "scam", "scam"]

    # Another learner with live generation off gets 503: live questions are never a fallback.
    client.post("/api/logout")
    register(client, email="b@example.com", name="Bob")
    do_training(client, "sms")
    config.LLM_API_KEYS = []
    assert client.post("/api/tests/sms/start").status_code == 503


def test_live_failed_pass_is_retried(client, Session, live):
    live.fail_first = 2
    register(client)
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    served, _ = answer_all(client, Session, attempt, lambda n, key: key)
    assert live.calls == 7  # 2 failed passes, then 5 approved
    with Session() as db:
        assert all(db.get(Question, q["id"]).status == "live" for q in served)


def test_live_falls_back_to_pool_after_failed_passes(client, Session, questions, live):
    from app.ai import live_test

    live.fail_first = 10_000  # the AI never gets one approved
    register(client)
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    served, _ = answer_all(client, Session, attempt, lambda n, key: key)
    assert live.calls == 5 * live_test.MAX_PASSES
    with Session() as db:
        assert all(db.get(Question, q["id"]).generator_model == "backup" for q in served)


def test_live_slot_waits_then_overdue_fills_from_pool(client, Session, questions, monkeypatch, live):
    from app.ai import live_test

    monkeypatch.setattr(live_test, "_spawn", lambda fn, *args: None)  # threads never finish
    register(client)
    do_training(client, "sms")
    attempt = client.post("/api/tests/sms/start").json()["attempt_id"]
    assert client.get(f"/api/tests/{attempt}/questions/0").status_code == 202
    with Session() as db:  # pretend the test started long ago
        db.execute(update(TestAttempt).where(TestAttempt.id == attempt)
                   .values(started_at=utcnow() - timedelta(minutes=5)))
        db.commit()
    r = client.get(f"/api/tests/{attempt}/questions/0")
    assert r.status_code == 200 and r.json()["n"] == 0


def _start_attempt(client):
    register(client)
    do_training(client, "sms")
    return client.post("/api/tests/sms/start").json()["attempt_id"]


def _set_slots(Session, attempt_id, ids):
    with Session() as db:
        db.execute(update(TestAttempt).where(TestAttempt.id == attempt_id).values(question_ids=ids))
        db.commit()


def test_status_ready_count_rises_to_all_ready(client, Session, questions, monkeypatch, live):
    from app.ai import live_test

    monkeypatch.setattr(live_test, "_spawn", lambda fn, *args: None)  # slots stay empty until we fill them
    attempt = _start_attempt(client)
    with Session() as db:
        pool = list(db.scalars(select(Question.id).where(Question.category == "sms")))[:5]
    for filled in range(6):
        _set_slots(Session, attempt, pool[:filled] + [None] * (5 - filled))
        r = client.get(f"/api/tests/{attempt}/status")
        assert r.status_code == 200
        assert r.json() == {"total": 5, "ready": filled, "all_ready": filled == 5}


def test_status_has_only_count_fields(client, questions):
    attempt = _start_attempt(client)  # no live key: filled from the pool at once
    body = client.get(f"/api/tests/{attempt}/status").json()
    assert set(body) == {"total", "ready", "all_ready"}
    assert body == {"total": config.QUESTIONS_PER_TEST, "ready": config.QUESTIONS_PER_TEST, "all_ready": True}


def test_status_owner_only_and_needs_login(client, questions):
    attempt = _start_attempt(client)
    client.post("/api/logout")
    assert client.get(f"/api/tests/{attempt}/status").status_code == 401
    register(client, email="b@example.com", name="Bob")
    assert client.get(f"/api/tests/{attempt}/status").status_code == 404
    assert client.get("/api/tests/999999/status").status_code == 404


def test_status_503_when_live_off_and_slots_empty(client, Session, questions):
    attempt = _start_attempt(client)
    _set_slots(Session, attempt, [None] * 5)
    assert client.get(f"/api/tests/{attempt}/status").status_code == 503


def test_status_503_when_overdue_and_pool_cannot_fill(client, Session, monkeypatch, live):
    from app.ai import live_test

    monkeypatch.setattr(live_test, "_spawn", lambda fn, *args: None)
    attempt = _start_attempt(client)  # no pool questions exist
    assert client.get(f"/api/tests/{attempt}/status").json() == {"total": 5, "ready": 0, "all_ready": False}
    with Session() as db:
        db.execute(update(TestAttempt).where(TestAttempt.id == attempt)
                   .values(started_at=utcnow() - timedelta(minutes=5)))
        db.commit()
    assert client.get(f"/api/tests/{attempt}/status").status_code == 503


def test_status_does_not_disturb_question_flow(client, Session, questions):
    attempt = _start_attempt(client)
    assert client.get(f"/api/tests/{attempt}/status").status_code == 200
    assert client.get(f"/api/tests/{attempt}/questions/1").status_code == 409
    _, replies = answer_all(client, Session, attempt, lambda n, key: key)
    assert replies[-1]["passed"] is True
    assert client.get(f"/api/tests/{attempt}/status").json()["all_ready"] is True


def test_unknown_category_404(client):
    register(client)
    assert client.get("/api/training/nope").status_code == 404
    assert client.post("/api/tests/nope/start").status_code == 404


def test_report_flags_after_threshold(client, Session, questions):
    from app.db import Question, User, UserQuestionSeen

    with Session() as db:
        qid = db.scalar(select(Question.id).where(Question.category == "sms"))
    for i in range(config.REPORT_FLAG_THRESHOLD):
        client.post("/api/logout")
        register(client, email=f"u{i}@example.com", name=f"U{i}")
        with Session() as db:  # pretend this learner was shown the question
            uid = db.scalar(select(User.id).where(User.email == f"u{i}@example.com"))
            db.add(UserQuestionSeen(user_id=uid, question_id=qid))
            db.commit()
        with Session() as db:
            assert db.get(Question, qid).status == "approved"
        assert client.post(f"/api/questions/{qid}/report", json={"reason": "wrong"}).status_code == 201
    with Session() as db:
        assert db.get(Question, qid).status == "flagged"

def test_cannot_report_unseen_question(client, questions):
    register(client)
    assert client.post("/api/questions/1/report", json={"reason": "x"}).status_code == 404


# ---------- certificates ----------
def test_certificate_needs_all_categories(client, Session, questions):
    register(client)
    do_training(client, "sms")
    take_test(client, Session, "sms")
    assert client.post("/api/certificates/issue").status_code == 403


def test_certificate_issue_pdf_verify(client, Session, questions):
    register(client, name="Ann Lee")
    pass_everything(client, Session)
    cert = client.post("/api/certificates/issue")
    assert cert.status_code == 200
    code = cert.json()["cert_code"]
    assert code.startswith(f"SS-{utcnow().year}-") and len(code) == len("SS-2026-ABCD1234")
    # asking again returns the same certificate
    assert client.post("/api/certificates/issue").json()["cert_code"] == code

    pdf = client.get(f"/api/certificates/{code}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    client.post("/api/logout")  # verification is public
    v = client.get(f"/api/verify/{code}").json()
    assert v["status"] == "VALID" and v["name"] == "Ann Lee" and "email" not in v
    assert client.get(f"/verify/{code}").status_code == 200
    assert client.get("/api/verify/SS-2026-NOPENOPE").status_code == 404
    assert client.get("/verify/SS-2026-NOPENOPE").status_code == 404


def test_only_owner_can_download_pdf(client, Session, questions):
    register(client)
    pass_everything(client, Session)
    code = client.post("/api/certificates/issue").json()["cert_code"]
    client.post("/api/logout")
    assert client.get(f"/api/certificates/{code}/pdf").status_code == 401
    register(client, email="b@example.com", name="Bob")
    assert client.get(f"/api/certificates/{code}/pdf").status_code == 404


def _age_everything(Session, days_ago_expired=1):
    """Pretend the learner's work and certificate are old, and the certificate expired."""
    with Session() as db:
        db.execute(update(TrainingProgress).values(completed_at=utcnow() - timedelta(days=days_ago_expired + 1)))
        db.execute(update(TestAttempt).values(submitted_at=utcnow() - timedelta(days=days_ago_expired + 1)))
        db.execute(
            update(Certificate).values(
                issued_at=utcnow() - timedelta(days=366 + days_ago_expired),
                expires_at=utcnow() - timedelta(days=days_ago_expired),
            )
        )
        db.commit()


def test_expiry_means_redo_everything(client, Session, questions):
    register(client)
    pass_everything(client, Session)
    old_code = client.post("/api/certificates/issue").json()["cert_code"]

    _age_everything(Session)
    assert client.get(f"/api/verify/{old_code}").json()["status"] == "EXPIRED"
    prog = client.get("/api/progress").json()
    assert prog["all_passed"] is False
    assert all(not c["training_done"] and not c["passed"] for c in prog["categories"])
    assert client.get("/api/me").json()["certificate"] is None
    assert client.post("/api/certificates/issue").status_code == 403
    assert client.post("/api/tests/sms/start").status_code == 403  # training must be redone first

    pass_everything(client, Session)
    new_code = client.post("/api/certificates/issue").json()["cert_code"]
    assert new_code != old_code
    assert client.get(f"/api/verify/{old_code}").json()["status"] == "EXPIRED"  # history kept
    assert client.get(f"/api/verify/{new_code}").json()["status"] == "VALID"
    with Session() as db:
        assert len(db.scalars(select(Certificate)).all()) == 2


# ---------- orgs and admin ----------
def test_org_register_and_admin_scope(client, Session, questions):
    r = client.post(
        "/api/org/register",
        json={"org_name": "Singapore Institute", "admin_name": "Boss", "email": "boss@example.com", "password": "password123"},
    )
    assert r.status_code == 201
    code = r.json()["org_code"]
    assert code == f"SING-{utcnow().year}"

    # a learner in the org, and one outside it
    client.post("/api/logout")
    register(client, email="in@example.com", name="Inside", org_code=code)
    do_training(client, "sms")
    take_test(client, Session, "sms", right=False)
    client.post("/api/logout")
    register(client, email="out@example.com", name="Outside")
    client.post("/api/logout")

    client.post("/api/login", json={"email": "boss@example.com", "password": "password123"})
    summary = client.get("/api/admin/summary").json()
    assert summary["learners"] == 1 and summary["org_code"] == code
    sms = next(c for c in summary["categories"] if c["category"] == "sms")
    assert sms["training_completed"] == 1 and sms["attempts"] == 1 and sms["pass_rate"] == 0.0
    # only one category attempted: not enough data to call one "weakest" (9 Dec)
    assert summary["weakest_category"] is None
    rows = client.get("/api/admin/learners").json()["learners"]
    assert [r["email"] for r in rows] == ["in@example.com"]
    assert rows[0]["last_active"] is not None
    csv_text = client.get("/api/admin/export.csv")
    assert csv_text.status_code == 200 and "in@example.com" in csv_text.text and "out@example.com" not in csv_text.text


def test_learner_cannot_use_admin_api(client):
    register(client)
    for path in ("/api/admin/summary", "/api/admin/learners", "/api/admin/export.csv"):
        assert client.get(path).status_code == 403
    assert client.post("/api/admin/generate", json={}).status_code == 403


def test_csv_blocks_formula_injection():
    from app.routes.admin import _csv_safe

    assert _csv_safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert _csv_safe("+1") == "'+1" and _csv_safe("@x") == "'@x"
    assert _csv_safe("Ann") == "Ann" and _csv_safe(None) == ""

def test_admin_generate_trace_and_save_guard(client):
    client.post(
        "/api/org/register",
        json={"org_name": "Org", "admin_name": "Boss", "email": "boss@example.com", "password": "password123"},
    )
    r = client.post("/api/admin/generate", json={"category": "sms"})
    assert r.status_code == 200
    trace = r.json()
    assert {"recipe", "question", "validation", "checker"} <= set(trace)
    assert client.post("/api/admin/generate", json={"save": True}).status_code == 409  # nothing approved without a configured LLM
    assert client.post("/api/admin/generate", json={"category": "bogus"}).status_code == 422


# ---------- pages ----------
def test_pages_redirect_when_logged_out(client):
    for path in ("/dashboard", "/training/sms", "/certificate", "/admin"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/login").status_code == 200


def test_learner_redirected_from_admin_pages(client):
    register(client)
    r = client.get("/admin", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/dashboard"
    assert client.get("/dashboard").status_code == 200


# ---------- hardening ----------
def test_security_headers(client):
    r = client.get("/login")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"


def test_duplicate_email_race_gives_409_not_500(Session):
    """If two registrations pass the 'email free?' check together, the database unique rule must turn into a 409."""
    import pytest
    from fastapi import HTTPException

    from app.auth import _commit_or_conflict
    from app.db import User

    with Session() as db:
        db.add(User(name="A", email="dup@example.com", password_hash="x"))
        db.commit()
        db.add(User(name="B", email="dup@example.com", password_hash="x"))
        with pytest.raises(HTTPException) as e:
            _commit_or_conflict(db)
        assert e.value.status_code == 409


def test_login_rate_limit(client):
    limiter.enabled = True
    try:
        limiter.reset()
        codes = [
            client.post("/api/login", json={"email": "x@example.com", "password": "nopenope1"}).status_code
            for _ in range(12)
        ]
    finally:
        limiter.enabled = False
    assert codes[:10] == [401] * 10 and 429 in codes[10:]

# ---------- test language (cookie "lang") ----------
def _start(client, lang=None):
    register(client)
    do_training(client, "sms")
    if lang:
        client.cookies.set("lang", lang)
    r = client.post("/api/tests/sms/start")
    return r


def _attempt_lang(Session, attempt_id):
    with Session() as db:
        return db.get(TestAttempt, attempt_id).lang


def test_start_defaults_to_english(client, Session, questions):
    assert _attempt_lang(Session, _start(client).json()["attempt_id"]) == "en"


def test_start_stores_cookie_language_and_ignores_unsupported(client, Session, questions_all_langs):
    assert _attempt_lang(Session, _start(client, "zh").json()["attempt_id"]) == "zh"
    client.cookies.set("lang", "xx")
    assert _attempt_lang(Session, client.post("/api/tests/sms/start").json()["attempt_id"]) == "en"


@pytest.mark.parametrize("lang", ["zh", "ms", "ta"])
def test_fallback_serves_only_the_attempt_language(client, Session, questions_all_langs, lang):
    attempt = _start(client, lang).json()["attempt_id"]
    served, _ = answer_all(client, Session, attempt, lambda n, key: key)
    with Session() as db:
        rows = [db.get(Question, q["id"]) for q in served]
    assert len(rows) == 5 and all(r.lang == lang for r in rows)


def test_no_silent_english_in_a_non_english_test(client, Session, questions):
    """Only English questions exist: a Chinese test must not get them."""
    assert _start(client, "zh").status_code == 503


def test_english_test_ignores_other_language_rows(client, Session):
    from tests.conftest import seed_questions

    seed_questions(Session, langs=("zh",))
    assert _start(client).status_code == 503


def test_live_pipeline_gets_the_attempt_language_and_saves_it(client, Session, live):
    attempt = _start(client, "zh").json()["attempt_id"]
    served, _ = answer_all(client, Session, attempt, lambda n, key: key)
    assert live.langs == ["zh"] * 5
    with Session() as db:
        assert all(db.get(Question, q["id"]).lang == "zh" for q in served)


def test_live_fallback_after_failed_passes_stays_in_language(client, Session, questions_all_langs, live):
    live.fail_first = 10_000
    attempt = _start(client, "ms").json()["attempt_id"]
    served, _ = answer_all(client, Session, attempt, lambda n, key: key)
    with Session() as db:
        assert all(db.get(Question, q["id"]).lang == "ms" for q in served)


def test_tamil_slots_get_a_longer_timeout():
    from app.ai import live_test

    assert live_test.slot_timeout("ta") > live_test.slot_timeout("en") == live_test.SLOT_TIMEOUT_SECONDS