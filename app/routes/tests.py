"""Starting, grading and reporting tests. Owner: B."""
import random

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import config, progress
from app.auth import current_user
from app.db import (
    Question,
    QuestionReport,
    TestAttempt,
    User,
    UserQuestionSeen,
    get_db,
    utcnow,
)
from app.routes.training import check_category

router = APIRouter()


def _public(q: Question) -> dict:
    """What the browser may see before submission: no answer, no flags, no explanation."""
    return {
        "id": q.id,
        "brand_name": q.brand_name,
        "official_domain": q.official_domain,
        "message_text": q.message_text,
        "options": q.options,
    }


def _draw(db: Session, user_id: int, category: str, kind: str, n: int) -> list[Question]:
    """Pick n approved questions of one kind, preferring ones this user has not seen."""
    pool = db.scalars(
        select(Question).where(
            Question.category == category, Question.kind == kind, Question.status == "approved"
        )
    ).all()
    seen = set(db.scalars(select(UserQuestionSeen.question_id).where(UserQuestionSeen.user_id == user_id)))
    unseen = [q for q in pool if q.id not in seen]
    seen_qs = [q for q in pool if q.id in seen]
    random.shuffle(unseen)
    random.shuffle(seen_qs)
    picked = (unseen + seen_qs)[:n]
    if len(picked) < n:
        raise HTTPException(503, "Not enough questions in the pool for this category yet")
    return picked


def _review(db: Session, attempt: TestAttempt) -> list[dict]:
    qs = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(attempt.question_ids)))}
    out = []
    for qid, chosen in zip(attempt.question_ids, attempt.answers or []):
        q = qs[qid]
        out.append(
            {
                **_public(q),
                "chosen": chosen,
                "correct_index": q.correct_index,
                "correct": chosen == q.correct_index,
                "explanation": q.explanation,
                "red_flags": q.red_flags,
            }
        )
    return out


def _result(db: Session, attempt: TestAttempt) -> dict:
    return {
        "attempt_id": attempt.id,
        "category": attempt.category,
        "score": attempt.score,
        "total": attempt.total,
        "passed": attempt.passed,
        "pass_mark": config.PASS_MARK,
        "review": _review(db, attempt),
    }


def _own_attempt(db: Session, attempt_id: int, user: User) -> TestAttempt:
    attempt = db.get(TestAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(404, "Attempt not found")
    return attempt


class SubmitIn(BaseModel):
    answers: list[int]


class ReportIn(BaseModel):
    reason: str = Field(default="", max_length=500)


@router.post("/api/tests/{category}/start")
def start_test(category: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    check_category(category)
    since = progress.cycle_start(db, user.id)
    if not progress.training_done(db, user.id, category, since):
        raise HTTPException(403, "Complete the training for this category first")

    questions = _draw(db, user.id, category, "scam", config.SCAM_PER_TEST) + _draw(
        db, user.id, category, "legit", config.LEGIT_PER_TEST
    )
    random.shuffle(questions)

    # One active attempt per user per category: starting a new one abandons (deletes) the old unsubmitted one.
    db.execute(
        delete(TestAttempt).where(
            TestAttempt.user_id == user.id,
            TestAttempt.category == category,
            TestAttempt.submitted_at.is_(None),
        )
    )
    attempt = TestAttempt(
        user_id=user.id,
        category=category,
        question_ids=[q.id for q in questions],
        total=len(questions),
    )
    db.add(attempt)
    already_seen = set(db.scalars(select(UserQuestionSeen.question_id).where(UserQuestionSeen.user_id == user.id)))
    for q in questions:
        if q.id not in already_seen:
            db.add(UserQuestionSeen(user_id=user.id, question_id=q.id))
    db.commit()
    return {"attempt_id": attempt.id, "category": category, "questions": [_public(q) for q in questions]}


@router.post("/api/tests/{attempt_id}/submit")
def submit_test(
    attempt_id: int, body: SubmitIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    attempt = _own_attempt(db, attempt_id, user)
    if attempt.submitted_at is not None:
        raise HTTPException(409, "This attempt was already submitted")
    if len(body.answers) != attempt.total or any(a not in (0, 1, 2, 3) for a in body.answers):
        raise HTTPException(422, f"Send exactly {attempt.total} answers, each 0-3")

    qs = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(attempt.question_ids)))}
    score = sum(1 for qid, a in zip(attempt.question_ids, body.answers) if qs[qid].correct_index == a)
    attempt.answers = body.answers
    attempt.score = score
    attempt.passed = score >= config.PASS_MARK
    attempt.submitted_at = utcnow()
    db.commit()
    return _result(db, attempt)


@router.get("/api/tests/{attempt_id}/result")
def get_result(attempt_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = _own_attempt(db, attempt_id, user)
    if attempt.submitted_at is None:
        raise HTTPException(409, "Submit the test to see the result")
    return _result(db, attempt)


@router.post("/api/questions/{question_id}/report", status_code=201)
def report_question(
    question_id: int, body: ReportIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    q = db.get(Question, question_id)
    seen = db.scalar(
        select(UserQuestionSeen).where(
            UserQuestionSeen.user_id == user.id, UserQuestionSeen.question_id == question_id
        )
    )
    if q is None or seen is None:  # you can only report questions you were shown
        raise HTTPException(404, "Question not found")
    already = db.scalar(
        select(QuestionReport).where(QuestionReport.user_id == user.id, QuestionReport.question_id == question_id)
    )
    if already is None:
        db.add(QuestionReport(question_id=question_id, user_id=user.id, reason=body.reason.strip()))
        db.flush()
        reporters = db.scalar(
            select(func.count(func.distinct(QuestionReport.user_id))).where(QuestionReport.question_id == question_id)
        )
        if reporters >= config.REPORT_FLAG_THRESHOLD and q.status == "approved":
            q.status = "flagged"
        db.commit()
    return {"ok": True}
