"""scripts/seed_demo_org.py: demo data shape, re-run/reset safety, admin view, CLI prompt."""
import pytest
from sqlalchemy import func, select

from app import config, progress
from app.db import User
from scripts import seed_demo_org as demo
from tests.helpers import register

PASSWORD = "demo-pass-123"


def _seed(Session, **kw):
    with Session() as db:
        return demo.seed_demo(db, PASSWORD, **kw)


def test_counts_and_progress_match_profiles(Session, questions):
    result = _seed(Session)
    assert result["learners"] == 20 and result["certified"] == 12
    with Session() as db:
        learners = db.scalars(select(User).where(User.role == "learner").order_by(User.email)).all()
        by_profile = {}
        for u, profile in zip(learners, demo.PROFILES):
            prog = progress.user_progress(db, u.id)
            has_cert = progress.valid_certificate(db, u.id) is not None
            by_profile.setdefault(profile, []).append((prog, has_cert))
    assert all(p["all_passed"] and cert for p, cert in by_profile["certified"])
    assert all(not p["all_passed"] and not cert for p, cert in by_profile["partway"])
    assert all(any(c["passed"] for c in p["categories"]) for p, _ in by_profile["partway"])
    assert all(not any(c["attempts"] for c in p["categories"]) for p, _ in by_profile["trained"])
    assert all(not any(c["training_done"] for c in p["categories"]) for p, _ in by_profile["new"])


def test_rerun_skips_and_reset_recreates(client, Session, questions):
    register(client, email="real@example.com")  # a non-demo user must survive a reset
    _seed(Session)
    assert _seed(Session) == {"skipped": True}
    assert _seed(Session, reset=True)["learners"] == 20
    with Session() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.email.like("%@demo.example"))) == 21
        assert db.scalar(select(User).where(User.email == "real@example.com")) is not None


def test_demo_admin_dashboard(client, Session, questions):
    client.post("/api/logout")
    register(client, email="outsider@example.com")
    client.post("/api/logout")
    _seed(Session)
    r = client.post("/api/login", json={"email": demo.ADMIN_EMAIL, "password": PASSWORD})
    assert r.status_code == 200
    summary = client.get("/api/admin/summary").json()
    assert summary["org_code"] == demo.ORG_CODE
    assert summary["learners"] == 20 and summary["certified"] == 12
    assert summary["weakest_category"] in ("email", config.CALL_CATEGORY)
    rows = client.get("/api/admin/learners").json()["learners"]
    assert "outsider@example.com" not in [r["email"] for r in rows]
    assert sum(1 for r in rows if r["last_active"] is None) == 2  # the two "not started" learners


def test_missing_backup_bank_writes_nothing(Session):
    with pytest.raises(demo.MissingBackupBank):
        _seed(Session)
    with Session() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


def test_cli_no_writes_without_yes_and_hides_password(monkeypatch, capsys):
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql+psycopg2://u:supersecretpw@db.example:5432/x")
    monkeypatch.setattr(demo, "init_db", lambda: pytest.fail("must not touch the database"))
    assert demo.main([], input_fn=lambda prompt: "n") == 1
    out = capsys.readouterr().out
    assert "supersecretpw" not in out and "db.example" in out and "Nothing written" in out
