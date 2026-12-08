"""Admin dashboard rules added 9 Dec: weakest category needs 2+ categories, last_active per learner."""
from datetime import datetime

from app.routes.admin import _weakest
from tests.helpers import do_training, register, take_test


def _cat(name, rate):
    return {"category": name, "pass_rate": rate}


def test_weakest_needs_two_rated_categories():
    assert _weakest([_cat("sms", None), _cat("email", 0.5)]) is None
    assert _weakest([_cat("sms", 0.25), _cat("email", 0.75), _cat("phone", None)]) == "sms"


def test_weakest_none_when_all_tied():
    assert _weakest([_cat("sms", 1.0), _cat("email", 1.0)]) is None


def _org_admin(client):
    r = client.post(
        "/api/org/register",
        json={"org_name": "Test Org", "admin_name": "Boss", "email": "boss@example.com", "password": "password123"},
    )
    client.post("/api/logout")
    return r.json()["org_code"]


def _login_admin(client):
    client.post("/api/logout")
    client.post("/api/login", json={"email": "boss@example.com", "password": "password123"})


def test_summary_names_lower_of_two_categories(client, Session, questions):
    code = _org_admin(client)
    register(client, email="l@example.com", org_code=code)
    do_training(client, "sms")
    take_test(client, Session, "sms", right=True)
    do_training(client, "email")
    take_test(client, Session, "email", right=False)
    _login_admin(client)
    assert client.get("/api/admin/summary").json()["weakest_category"] == "email"


def test_last_active_none_then_set(client, Session, questions):
    code = _org_admin(client)
    register(client, email="idle@example.com", name="Idle", org_code=code)
    client.post("/api/logout")
    register(client, email="busy@example.com", name="Busy", org_code=code)
    do_training(client, "sms")
    take_test(client, Session, "sms")
    _login_admin(client)
    rows = {r["email"]: r for r in client.get("/api/admin/learners").json()["learners"]}
    assert rows["idle@example.com"]["last_active"] is None
    busy = datetime.fromisoformat(rows["busy@example.com"]["last_active"])
    from sqlalchemy import select

    from app.db import TestAttempt

    with Session() as db:
        submitted = db.scalar(select(TestAttempt.submitted_at))
    assert busy >= submitted


def test_batched_progress_matches_per_learner(client, Session, questions):
    """progress_for_many (admin dashboard) must give the same answer as user_progress,
    before and after a certificate expires."""
    from tests.helpers import pass_everything
    from tests.test_flow import _age_everything
    from app import progress

    me = register(client)
    pass_everything(client, Session)
    client.post("/api/certificates/issue")
    other = register(client, email="b@example.com", name="Bob")
    do_training(client, "sms")

    def same():
        with Session() as db:
            many = progress.progress_for_many(db, [me["id"], other["id"]])
            for uid in (me["id"], other["id"]):
                assert many[uid]["progress"] == progress.user_progress(db, uid)
                cert = progress.valid_certificate(db, uid)
                assert (many[uid]["valid_certificate"] is None) == (cert is None)
        return many

    assert same()[me["id"]]["valid_certificate"] is not None
    _age_everything(Session)
    after = same()[me["id"]]
    assert after["valid_certificate"] is None and after["progress"]["all_passed"] is False
