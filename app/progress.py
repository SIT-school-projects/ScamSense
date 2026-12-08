"""Learner progress rules shared by the routes (SPEC.md sections 3, 4, 11).

Expiry rule: once a certificate expires, the learner starts again. Nothing is
deleted; training completions and attempts only count if they happened AFTER
the expiry time of the learner's most recent expired certificate.
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.db import Certificate, TestAttempt, TrainingProgress, User, utcnow


def cycle_start(db: Session, user_id: int) -> datetime | None:
    """Latest expiry time among this user's expired certificates (None if never expired)."""
    now = utcnow()
    expiries = db.scalars(
        select(Certificate.expires_at).where(Certificate.user_id == user_id, Certificate.expires_at <= now)
    ).all()
    return max(expiries) if expiries else None


def training_done(db: Session, user_id: int, category: str, since: datetime | None) -> bool:
    row = db.scalar(
        select(TrainingProgress).where(
            TrainingProgress.user_id == user_id, TrainingProgress.category == category
        )
    )
    if row is None or not row.completed or row.completed_at is None:
        return False
    return since is None or row.completed_at > since


def counted_attempts(db: Session, user_id: int, category: str, since: datetime | None) -> list[TestAttempt]:
    """Submitted attempts that count towards the current cycle."""
    q = select(TestAttempt).where(
        TestAttempt.user_id == user_id,
        TestAttempt.category == category,
        TestAttempt.submitted_at.is_not(None),
    )
    if since is not None:
        q = q.where(TestAttempt.submitted_at > since)
    return list(db.scalars(q).all())


def category_progress(db: Session, user_id: int, category: str, since: datetime | None) -> dict:
    attempts = counted_attempts(db, user_id, category, since)
    best = max(attempts, key=lambda a: a.score or 0, default=None)
    done = training_done(db, user_id, category, since)
    return {
        "category": category,
        "training_done": done,
        "unlocked": done,
        "best_score": best.score if best else None,
        "total": best.total if best else config.test_total(category),
        "passed": any(a.passed for a in attempts),
        "attempts": len(attempts),
    }


def user_progress(db: Session, user_id: int) -> dict:
    since = cycle_start(db, user_id)
    cats = [category_progress(db, user_id, c, since) for c in config.ENABLED_CATEGORIES]
    return {"categories": cats, "all_passed": all(c["passed"] for c in cats)}


def progress_for_many(db: Session, user_ids: list[int]) -> dict[int, dict]:
    """The same as user_progress (plus each user's certificates and attempts) for many users,
    in 3 queries instead of about 10 per user. Used by the admin dashboard: on a remote
    database the per-user queries made it take about 17 s for 20 learners (9 Dec)."""
    out = {uid: {"trainings": {}, "attempts": [], "certs": []} for uid in user_ids}
    if not user_ids:
        return {}
    for t in db.scalars(select(TrainingProgress).where(TrainingProgress.user_id.in_(user_ids))):
        out[t.user_id]["trainings"][t.category] = t
    for a in db.scalars(select(TestAttempt).where(TestAttempt.user_id.in_(user_ids))):
        out[a.user_id]["attempts"].append(a)
    for c in db.scalars(select(Certificate).where(Certificate.user_id.in_(user_ids))):
        out[c.user_id]["certs"].append(c)

    now = utcnow()
    for data in out.values():
        expired = [c.expires_at for c in data["certs"] if c.expires_at <= now]
        since = max(expired) if expired else None  # cycle_start
        cats = []
        for cat in config.ENABLED_CATEGORIES:
            t = data["trainings"].get(cat)
            done = bool(t and t.completed and t.completed_at and (since is None or t.completed_at > since))
            counted = [  # counted_attempts
                a for a in data["attempts"]
                if a.category == cat and a.submitted_at is not None and (since is None or a.submitted_at > since)
            ]
            best = max(counted, key=lambda a: a.score or 0, default=None)
            cats.append({
                "category": cat,
                "training_done": done,
                "unlocked": done,
                "best_score": best.score if best else None,
                "total": best.total if best else config.test_total(cat),
                "passed": any(a.passed for a in counted),
                "attempts": len(counted),
            })
        valid = [c for c in data["certs"] if c.expires_at > now]
        data["progress"] = {"categories": cats, "all_passed": all(c["passed"] for c in cats)}
        data["valid_certificate"] = max(valid, key=lambda c: c.issued_at) if valid else None
    return out


def valid_certificate(db: Session, user_id: int) -> Certificate | None:
    return db.scalar(
        select(Certificate)
        .where(Certificate.user_id == user_id, Certificate.expires_at > utcnow())
        .order_by(Certificate.issued_at.desc())
    )


def cert_summary(cert: Certificate | None) -> dict | None:
    if cert is None:
        return None
    return {
        "cert_code": cert.cert_code,
        "issued_at": cert.issued_at.isoformat(),
        "expires_at": cert.expires_at.isoformat(),
        "categories": cert.categories,
    }


def profile(db: Session, user: User) -> dict:
    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "org": {"name": user.org.name, "code": user.org.code} if user.org else None,
        },
        "progress": user_progress(db, user.id),
        "certificate": cert_summary(valid_certificate(db, user.id)),
    }
