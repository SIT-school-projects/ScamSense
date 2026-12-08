"""Training lessons, mini-question, /api/me and /api/progress. Owner: B."""
import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, progress
from app.auth import current_user
from app.db import TrainingProgress, User, get_db, utcnow
from app.i18n import DEFAULT_LANG, lang_of

router = APIRouter()

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content" / "training"


def check_category(category: str) -> str:
    if category not in config.ENABLED_CATEGORIES:
        raise HTTPException(404, "Unknown category")
    return category


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def _valid_mq(data: dict | None) -> bool:
    mq = (data or {}).get("mini_question") or {}
    return len(mq.get("options", [])) == 4 and mq.get("correct_index") in (0, 1, 2, 3)


@lru_cache(maxsize=None)
def load_training(category: str, lang: str = DEFAULT_LANG) -> dict:
    """The lesson in the learner's language. A missing or mismatched translation falls back to English."""
    english = _read(CONTENT_DIR / f"{category}.json")
    if not _valid_mq(english):
        raise HTTPException(503, "Training content is not available yet")
    if lang == DEFAULT_LANG:
        return english
    data = _read(CONTENT_DIR / lang / f"{category}.json")
    # a translation must keep the answer key and option count, or the answer check would be wrong
    if not _valid_mq(data) or data["mini_question"]["correct_index"] != english["mini_question"]["correct_index"]:
        return english
    return data


class AnswerIn(BaseModel):
    choice: int


@router.get("/api/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return progress.profile(db, user)


@router.get("/api/progress")
def my_progress(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return progress.user_progress(db, user.id)


@router.get("/api/training/{category}")
def get_training(
    category: str, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    check_category(category)
    data = load_training(category, lang_of(request))
    mq = data["mini_question"]
    since = progress.cycle_start(db, user.id)
    return {
        "category": category,
        "title": data.get("title", category),
        "lesson": data.get("lesson", []),
        "examples": data.get("examples", []),
        # correct_index and explanation are withheld until the learner answers
        "mini_question": {
            "message_text": mq.get("message_text", ""),
            "brand_name": mq.get("brand_name"),
            "official_domain": mq.get("official_domain"),
            "options": mq["options"],
        },
        "completed": progress.training_done(db, user.id, category, since),
    }


@router.post("/api/training/{category}/answer")
def answer_training(
    category: str, body: AnswerIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    check_category(category)
    mq = load_training(category, lang_of(request))["mini_question"]
    if body.choice not in (0, 1, 2, 3):
        raise HTTPException(422, "choice must be 0-3")
    correct = body.choice == mq["correct_index"]
    if correct:
        row = db.scalar(
            select(TrainingProgress).where(
                TrainingProgress.user_id == user.id, TrainingProgress.category == category
            )
        )
        if row is None:
            row = TrainingProgress(user_id=user.id, category=category)
            db.add(row)
        row.completed = True
        row.completed_at = utcnow()  # re-set on every correct answer, so a redo after expiry counts
        db.commit()
    return {"correct": correct, "explanation": mq.get("explanation", "")}

