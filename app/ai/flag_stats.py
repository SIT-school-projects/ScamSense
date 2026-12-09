"""Misses per red flag (questions.flag_tags). Owner: A.

Shared by the admin dashboard ("most-missed red flags", 9 Dec) and live tests, which give a
learner more questions on the red flags they miss (adaptive questions, SPEC.md section 8, step 7).
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.db import Question, TestAttempt


def red_flag_misses(db: Session, user_ids: list[int]) -> list[dict]:
    """Per red flag: how many tagged questions these learners answered and how many they got wrong,
    sorted by miss rate (highest first; ties: more seen first). Phone calls have no questions."""
    if not user_ids:
        return []
    attempts = db.scalars(
        select(TestAttempt).where(TestAttempt.user_id.in_(user_ids), TestAttempt.category.in_(config.MCQ_CATEGORIES))
    ).all()
    answered = [  # (question_id, choice) for every answered slot
        (qid, choice)
        for a in attempts
        for qid, choice in zip(a.question_ids or [], a.answers or [])
        if qid is not None and choice is not None
    ]
    ids = {qid for qid, _ in answered}
    questions = {
        q.id: q for q in db.scalars(select(Question).where(Question.id.in_(ids), Question.flag_tags.is_not(None)))
    } if ids else {}
    seen: dict[str, int] = {}
    missed: dict[str, int] = {}
    for qid, choice in answered:
        q = questions.get(qid)
        if q is None:
            continue
        for flag in q.flag_tags or []:
            seen[flag] = seen.get(flag, 0) + 1
            if choice != q.correct_index:
                missed[flag] = missed.get(flag, 0) + 1
    rows = [
        {"flag": f, "seen": n, "missed": missed.get(f, 0), "miss_rate": round(missed.get(f, 0) / n, 3)}
        for f, n in seen.items()
    ]
    return sorted(rows, key=lambda r: (-r["miss_rate"], -r["seen"], r["flag"]))
