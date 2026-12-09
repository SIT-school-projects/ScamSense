"""Phone test: one AI phone call per attempt (SPEC.md section 7, added 8 Dec). Owner: B (built by A).

The attempt is a normal test_attempts row (category 'phone', total 1), so progress, the
dashboard, admin stats and certificates work unchanged. The call itself (scenario and
transcript) lives only in memory in app/ai/call_sim.py and is dropped at the verdict.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import config, progress
from app.ai import call_sim
from app.ai.llm import LLMError
from app.auth import current_user, has_control_chars
from app.db import TestAttempt, User, get_db, utcnow
from app.i18n import lang_of, translate
from app.limiter import learner_key, limiter

router = APIRouter()
CATEGORY = config.CALL_CATEGORY
UNAVAILABLE = "The call simulator is not available right now. Please try again later."


class SayIn(BaseModel):
    text: str = Field(min_length=1, max_length=call_sim.MAX_REPLY_CHARS)

    @field_validator("text")
    @classmethod
    def _no_control_chars(cls, value: str) -> str:
        if has_control_chars(value):
            raise ValueError("Text contains control characters")
        return value


class VerdictIn(BaseModel):
    verdict: str  # "scam" | "real"


def _open_call(db: Session, attempt_id: int, user: User) -> tuple[TestAttempt, dict]:
    attempt = db.get(TestAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id or attempt.category != CATEGORY:
        raise HTTPException(404, "Call not found")
    if attempt.submitted_at is not None:
        raise HTTPException(409, "This call is already over")
    call = call_sim.get_call(attempt_id)
    if call is None:  # server restarted or the call was left open too long
        raise HTTPException(410, "This call was lost. Please start a new call.")
    return attempt, call


@router.post("/api/calls/start")
@limiter.limit(config.TEST_START_RATE_LIMIT, key_func=learner_key)
def start_call(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if CATEGORY not in config.ENABLED_CATEGORIES:
        raise HTTPException(404, "Unknown category")
    since = progress.cycle_start(db, user.id)
    if not progress.training_done(db, user.id, CATEGORY, since):
        raise HTTPException(403, "Complete the training for this category first")
    if not call_sim.available():
        raise HTTPException(503, UNAVAILABLE)

    # One active attempt per category: a new call abandons an unfinished one.
    old = list(db.scalars(select(TestAttempt.id).where(
        TestAttempt.user_id == user.id, TestAttempt.category == CATEGORY, TestAttempt.submitted_at.is_(None))))
    for attempt_id in old:
        call_sim.end_call(attempt_id)
    db.execute(delete(TestAttempt).where(TestAttempt.id.in_(old)))

    kind = call_sim.pick_kind()
    lang = lang_of(request)
    attempt = TestAttempt(user_id=user.id, category=CATEGORY, kinds=[kind], question_ids=[],
                          answers=[None], total=config.CALLS_PER_TEST, lang=lang)
    db.add(attempt)
    db.commit()
    call = call_sim.new_call(attempt.id, kind, lang)
    try:
        line = call_sim.caller_line(call)
    except LLMError:
        call_sim.end_call(attempt.id)
        db.delete(attempt)
        db.commit()
        raise HTTPException(503, UNAVAILABLE)
    return {"attempt_id": attempt.id, "caller_id": call["brand"], "line": line,
            "ended": call["ended"], "turns_left": call_sim.MAX_LEARNER_TURNS}


@router.post("/api/calls/{attempt_id}/say")
@limiter.limit(config.CALL_TURN_RATE_LIMIT, key_func=learner_key)
def say(request: Request, attempt_id: int, body: SayIn, user: User = Depends(current_user),
        db: Session = Depends(get_db)):
    _, call = _open_call(db, attempt_id, user)
    if call["ended"]:
        raise HTTPException(409, "The caller has hung up. Decide: scam or real?")
    heard, hidden = call_sim.add_learner_line(call, body.text)
    try:
        line = call_sim.caller_line(call)
    except LLMError:
        call["turns"].pop()  # let the learner try the same reply again
        call["learner_turns"] -= 1
        raise HTTPException(503, "The line is bad. Please say that again.")
    heard = heard.replace(call_sim.HIDDEN, translate(call["lang"], "callapi.hidden"))
    return {"heard": heard, "numbers_hidden": hidden, "line": line, "ended": call["ended"],
            "turns_left": max(0, call_sim.MAX_LEARNER_TURNS - call["learner_turns"])}


@router.post("/api/calls/{attempt_id}/verdict")
def verdict(attempt_id: int, body: VerdictIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.verdict not in ("scam", "real"):
        raise HTTPException(422, "verdict must be 'scam' or 'real'")
    attempt, call = _open_call(db, attempt_id, user)
    review = call_sim.judge(call)
    was_scam = call["kind"] == "scam"
    right = (body.verdict == "scam") == was_scam
    passed = right and not review["gave_details"]

    attempt.answers = [body.verdict]
    attempt.score = 1 if passed else 0
    attempt.passed = passed
    attempt.submitted_at = utcnow()
    db.commit()
    call_sim.end_call(attempt_id)  # the transcript is never stored

    lang = call["lang"]
    if not right:
        summary = translate(lang, "callapi.wrong_scam" if was_scam else "callapi.wrong_real")
    elif review["gave_details"]:
        summary = translate(lang, "callapi.gave_details")
    else:
        summary = translate(lang, "callapi.well_done_scam" if was_scam else "callapi.well_done_real")
    return {"attempt_id": attempt.id, "passed": passed, "your_verdict": body.verdict,
            "caller_was": "scam" if was_scam else "real", "caller_id": call["brand"], "summary": summary,
            "gave_details": review["gave_details"], "what_they_gave": review["what_they_gave"],
            "red_flags": review["red_flags"], "good_moves": review["good_moves"], "tip": review["tip"]}
