"""Starting, serving, grading and reporting tests. Owner: B.

Live tests (8 Dec, SPEC.md section 7): start creates the attempt and the AI fills its 5 slots in
the background (app/ai/live_test.py); the page fetches question n when it is ready and answers
one question at a time, getting feedback after each.
"""
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app import config, progress
from app.ai import advisories, live_test
from app.auth import current_user, has_control_chars
from app.i18n import lang_of
from app.db import (
    Advisory,
    Question,
    QuestionReport,
    TestAttempt,
    User,
    UserQuestionSeen,
    get_db,
    utcnow,
)
from app.limiter import learner_key, limiter
from app.routes.training import check_category

router = APIRouter()


def _public(q: Question) -> dict:
    """What the browser may see before the question is answered: no answer, no flags, no explanation."""
    return {
        "id": q.id,
        "brand_name": q.brand_name,
        "official_domain": q.official_domain,
        "message_text": q.message_text,
        "options": q.options,
    }


def _source(db: Session, q: Question, lang: str) -> dict | None:
    """The real advisory a question followed, for after the answer only (it would give away "scam")."""
    if q.advisory_id is None:
        return None
    row = db.get(Advisory, q.advisory_id)
    shown = advisories.view(row, lang or "en") if row else None
    if shown is None:
        return None
    return {
        "advisory_url": row.source_url,
        "source_host": urlsplit(row.source_url).hostname or "",
        "published_date": shown["published_date"],
        "title": shown.get("title", ""),
    }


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
                "source": _source(db, q, attempt.lang),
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


def _mcq_attempt(db: Session, attempt_id: int, user: User) -> TestAttempt:
    """Like _own_attempt, but a phone-call attempt (no question ids) is not a question test."""
    attempt = _own_attempt(db, attempt_id, user)
    if attempt.category == config.CALL_CATEGORY or not attempt.question_ids:
        raise HTTPException(404, "Attempt not found")
    return attempt


class AnswerIn(BaseModel):
    n: int
    choice: int


class ReportIn(BaseModel):
    reason: str = Field(default="", max_length=500)

    @field_validator("reason")
    @classmethod
    def _no_control_chars(cls, value: str) -> str:
        if has_control_chars(value):
            raise ValueError("Text contains control characters")
        return value


@router.post("/api/tests/{category}/start")
@limiter.limit(config.TEST_START_RATE_LIMIT, key_func=learner_key)
def start_test(
    request: Request, category: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    check_category(category)
    if category == config.CALL_CATEGORY:
        raise HTTPException(409, "The phone test is a call: use POST /api/calls/start")
    since = progress.cycle_start(db, user.id)
    if not progress.training_done(db, user.id, category, since):
        raise HTTPException(403, "Complete the training for this category first")
    live = live_test.live_enabled()
    lang = lang_of(request)
    if not live and not live_test.pool_has_enough(db, category, lang):
        raise HTTPException(503, "Not enough questions for this category yet")

    # One active attempt per user per category: starting a new one abandons (deletes) the old unfinished one.
    db.execute(
        delete(TestAttempt).where(
            TestAttempt.user_id == user.id,
            TestAttempt.category == category,
            TestAttempt.submitted_at.is_(None),
        )
    )
    kinds = live_test.plan_kinds()
    attempt = TestAttempt(
        user_id=user.id, category=category, kinds=kinds, lang=lang,
        question_ids=[None] * len(kinds), answers=[None] * len(kinds), total=len(kinds),
    )
    db.add(attempt)
    db.commit()

    if live:
        live_test.start_filling(sessionmaker(bind=db.get_bind(), expire_on_commit=False), attempt.id, kinds)
    else:
        live_test.fill_from_pool(db, attempt.id, list(range(len(kinds))))
    return {"attempt_id": attempt.id, "category": category, "total": attempt.total}


@router.get("/api/tests/{attempt_id}/status")
def attempt_status(attempt_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """How many question slots are filled. No question or answer data."""
    attempt = _mcq_attempt(db, attempt_id, user)
    live_test.fill_overdue(db, attempt)
    ready = sum(1 for q in attempt.question_ids if q is not None)
    all_ready = ready == attempt.total
    if not all_ready and (not live_test.live_enabled() or live_test.is_overdue(attempt)):
        raise HTTPException(503, "Could not prepare this test. Please start the test again.")
    return {"total": attempt.total, "ready": ready, "all_ready": all_ready}


@router.get("/api/tests/{attempt_id}/questions/{n}")
def get_question(attempt_id: int, n: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = _mcq_attempt(db, attempt_id, user)
    if not 0 <= n < attempt.total:
        raise HTTPException(404, "Question not found")
    if n > 0 and attempt.answers[n - 1] is None:
        raise HTTPException(409, "Answer the previous question first")
    live_test.fill_overdue(db, attempt)
    qid = attempt.question_ids[n]
    if qid is None:
        if live_test.live_enabled() and not live_test.is_overdue(attempt):
            return JSONResponse({"status": "generating"}, status_code=202)
        raise HTTPException(503, "Could not prepare this question. Please start the test again.")
    q = db.get(Question, qid)
    seen = db.scalar(select(UserQuestionSeen).where(
        UserQuestionSeen.user_id == user.id, UserQuestionSeen.question_id == qid))
    if seen is None:
        db.add(UserQuestionSeen(user_id=user.id, question_id=qid))
        try:
            db.commit()
        except IntegrityError:  # a parallel request for the same question stored it first
            db.rollback()
    return {"n": n, **_public(q)}


@router.post("/api/tests/{attempt_id}/answer")
def answer_question(
    attempt_id: int, body: AnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    attempt = db.scalar(select(TestAttempt).where(TestAttempt.id == attempt_id).with_for_update())
    if (attempt is None or attempt.user_id != user.id or attempt.category == config.CALL_CATEGORY
            or not attempt.question_ids):
        raise HTTPException(404, "Attempt not found")
    n = body.n
    if not 0 <= n < attempt.total or body.choice not in (0, 1, 2, 3):
        raise HTTPException(422, f"n must be 0-{attempt.total - 1} and choice 0-3")
    if attempt.answers[n] is not None:
        raise HTTPException(409, "This question was already answered")
    if attempt.question_ids[n] is None or (n > 0 and attempt.answers[n - 1] is None):
        raise HTTPException(409, "This question is not ready yet")
    seen = db.scalar(select(UserQuestionSeen).where(
        UserQuestionSeen.user_id == user.id, UserQuestionSeen.question_id == attempt.question_ids[n]))
    if seen is None:  # answer only what was served
        raise HTTPException(409, "This question is not ready yet")

    q = db.get(Question, attempt.question_ids[n])
    answers = list(attempt.answers)
    answers[n] = body.choice
    attempt.answers = answers  # reassign so SQLAlchemy sees the JSON change
    finished = all(a is not None for a in answers)
    if finished:
        qs = {x.id: x for x in db.scalars(select(Question).where(Question.id.in_(attempt.question_ids)))}
        attempt.score = sum(1 for qid, a in zip(attempt.question_ids, answers) if qs[qid].correct_index == a)
        attempt.passed = attempt.score >= config.PASS_MARK
        attempt.submitted_at = utcnow()
    db.commit()
    return {
        "n": n, "id": q.id, "chosen": body.choice, "correct_index": q.correct_index,
        "correct": body.choice == q.correct_index, "red_flags": q.red_flags, "explanation": q.explanation,
        "source": _source(db, q, attempt.lang), "finished": finished, "score": attempt.score if finished else None,
        "passed": attempt.passed if finished else None,
    }


@router.get("/api/tests/{attempt_id}/result")
def get_result(attempt_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    attempt = _own_attempt(db, attempt_id, user)
    if attempt.submitted_at is None:
        raise HTTPException(409, "Finish the test to see the result")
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
