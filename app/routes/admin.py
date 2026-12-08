"""Admin dashboard API and live generation. Owner: B.

Scope: an org admin sees only their own org's learners. The seeded admin
(no org) sees every learner.
"""
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config, progress
from app.ai import pipeline
from app.auth import admin_user
from app.db import Certificate, Question, TestAttempt, TrainingProgress, User, get_db
from app.limiter import limiter

router = APIRouter()


def _learners(db: Session, admin: User) -> list[User]:
    q = select(User).where(User.role == "learner").order_by(User.name)
    if admin.org_id is not None:
        q = q.where(User.org_id == admin.org_id)
    return list(db.scalars(q).all())


def _last_active(db: Session, user_id: int):
    """Latest training completion or test start/submit (logins are not recorded). Ignores the
    certificate-expiry cycle on purpose: this is activity, not progress."""
    times = [
        db.scalar(select(func.max(TrainingProgress.completed_at)).where(TrainingProgress.user_id == user_id)),
        db.scalar(select(func.max(TestAttempt.started_at)).where(TestAttempt.user_id == user_id)),
        db.scalar(select(func.max(TestAttempt.submitted_at)).where(TestAttempt.user_id == user_id)),
    ]
    times = [t for t in times if t is not None]
    return max(times) if times else None


def _learner_row(db: Session, u: User) -> dict:
    prog = progress.user_progress(db, u.id)
    all_attempts = db.scalar(
        select(func.count())
        .select_from(TestAttempt)
        .where(TestAttempt.user_id == u.id, TestAttempt.submitted_at.is_not(None))
    )
    earned = db.scalar(select(func.count()).select_from(Certificate).where(Certificate.user_id == u.id))
    last = _last_active(db, u.id)
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "org": u.org.name if u.org else None,
        "categories": prog["categories"],
        "all_passed": prog["all_passed"],
        "attempts": all_attempts,
        "has_certificate": progress.valid_certificate(db, u.id) is not None,
        "certificates_earned": earned,
        "last_active": last.isoformat() if last else None,
    }


@router.get("/api/admin/learners")
def admin_learners(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {"learners": [_learner_row(db, u) for u in _learners(db, admin)]}


def _weakest(per_category: list[dict]) -> str | None:
    """Lowest pass rate, but only when 2+ categories have attempts and their rates differ.
    One attempted category, or all tied, is not a 'weakest' (9 Dec)."""
    rated = [c for c in per_category if c["pass_rate"] is not None]
    if len(rated) < 2:
        return None
    rates = [c["pass_rate"] for c in rated]
    if min(rates) == max(rates):
        return None
    return min(rated, key=lambda c: c["pass_rate"])["category"]


@router.get("/api/admin/summary")
def admin_summary(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    learners = _learners(db, admin)
    rows = [_learner_row(db, u) for u in learners]
    ids = [u.id for u in learners]

    attempts = []
    if ids:
        attempts = db.scalars(
            select(TestAttempt).where(TestAttempt.user_id.in_(ids), TestAttempt.submitted_at.is_not(None))
        ).all()

    per_category = []
    for cat in config.ENABLED_CATEGORIES:
        cat_attempts = [a for a in attempts if a.category == cat]
        passes = sum(1 for a in cat_attempts if a.passed)
        per_category.append(
            {
                "category": cat,
                "training_completed": sum(
                    1 for r in rows for c in r["categories"] if c["category"] == cat and c["training_done"]
                ),
                "learners_passed": sum(
                    1 for r in rows for c in r["categories"] if c["category"] == cat and c["passed"]
                ),
                "attempts": len(cat_attempts),
                "pass_rate": round(passes / len(cat_attempts), 3) if cat_attempts else None,
            }
        )

    weakest = _weakest(per_category)
    scored = [a for a in attempts if a.total]
    avg = round(sum(a.score / a.total for a in scored) / len(scored), 3) if scored else None
    return {
        "learners": len(learners),
        "certified": sum(1 for r in rows if r["has_certificate"]),
        "categories": per_category,
        "average_score": avg,  # 0-1 fraction across all submitted attempts
        "weakest_category": weakest,
        "org": admin.org.name if admin.org else None,
        "org_code": admin.org.code if admin.org else None,
    }


def _csv_safe(value) -> str:
    """Stop spreadsheet apps treating a learner's name as a formula."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/api/admin/export.csv")
def admin_export(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    out = io.StringIO()
    w = csv.writer(out)
    header = ["name", "email", "organisation"]
    for cat in config.ENABLED_CATEGORIES:
        header += [f"{cat}_training", f"{cat}_best_score", f"{cat}_passed"]
    header += ["attempts", "has_valid_certificate", "certificates_earned"]
    w.writerow(header)
    for u in _learners(db, admin):
        r = _learner_row(db, u)
        row = [_csv_safe(r["name"]), _csv_safe(r["email"]), _csv_safe(r["org"])]
        for c in r["categories"]:
            row += ["yes" if c["training_done"] else "no", c["best_score"] if c["best_score"] is not None else "", "yes" if c["passed"] else "no"]
        row += [r["attempts"], "yes" if r["has_certificate"] else "no", r["certificates_earned"]]
        w.writerow(row)
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="learners.csv"'},
    )


class GenerateIn(BaseModel):
    category: str | None = None
    difficulty: str | None = None
    save: bool = False


@router.post("/api/admin/generate")
@limiter.limit(config.GENERATE_RATE_LIMIT)
def admin_generate(
    request: Request, body: GenerateIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)
):
    if body.category is not None and body.category not in config.MCQ_CATEGORIES:
        raise HTTPException(422, "Unknown category")
    if body.difficulty is not None and body.difficulty not in ("easy", "medium", "hard"):
        raise HTTPException(422, "difficulty must be easy, medium or hard")

    # Pass the stored messages so the near-duplicate rule works here too, as it does in generate_pool.
    # This page always generates English, so compare only with English questions.
    texts_q = select(Question.message_text).where(Question.lang == "en")
    if body.category is not None:
        texts_q = texts_q.where(Question.category == body.category)
    trace = pipeline.run_pipeline(
        category=body.category, difficulty=body.difficulty, existing_texts=list(db.scalars(texts_q))
    )
    trace["saved_question_id"] = None
    if body.save:
        if trace.get("mock"):
            raise HTTPException(409, "The AI pipeline is still a mock, so nothing was saved")
        if not trace.get("approved"):
            raise HTTPException(409, "The question did not pass validation and the checker, so it was not saved")
        qd = trace["question"]
        q = Question(
            category=qd["category"],
            kind=qd["kind"],
            scam_subtype=qd.get("scam_subtype"),
            brand_name=qd["brand_name"],
            official_domain=qd["official_domain"],
            message_text=qd["message_text"],
            options=qd["options"],
            correct_index=qd["correct_index"],
            red_flags=qd.get("red_flags", []),
            explanation=qd.get("explanation", ""),
            difficulty=qd.get("difficulty", "medium"),
            generator_model=trace.get("generator_model"),
            checker_model=trace["checker"].get("model"),
            checker_agrees=trace["checker"].get("agrees"),
            status="approved",
        )
        db.add(q)
        db.commit()
        trace["saved_question_id"] = q.id
    return trace
