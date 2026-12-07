"""Training lessons, mini-question, /api/me and /api/progress. Owner: B."""
import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, progress
from app.auth import current_user
from app.db import TrainingProgress, User, get_db, utcnow

router = APIRouter()

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content" / "training"


def check_category(category: str) -> str:
    if category not in config.ENABLED_CATEGORIES:
        raise HTTPException(404, "Unknown category")
    return category


@lru_cache(maxsize=None)
def load_training(category: str) -> dict:
    path = CONTENT_DIR / f"{category}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(503, "Training content is not available yet")
    mq = data.get("mini_question") or {}
    if len(mq.get("options", [])) != 4 or mq.get("correct_index") not in (0, 1, 2, 3):
        raise HTTPException(503, "Training content is not available yet")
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
def get_training(category: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    check_category(category)
    data = load_training(category)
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
    category: str, body: AnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    check_category(category)
    mq = load_training(category)["mini_question"]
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
