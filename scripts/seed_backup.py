"""Load data/backup_questions.json into the questions table as approved questions.

Run:  python -m scripts.seed_backup
Safe to re-run: a question already stored (same category + message_text) is skipped.
Each item uses the Question JSON shape from SPEC.md section 6.
"""
import json
from pathlib import Path

from sqlalchemy import select

from app.db import Question, get_session_factory, init_db

BACKUP_FILE = Path(__file__).resolve().parent.parent / "data" / "backup_questions.json"
REQUIRED = ("category", "kind", "brand_name", "official_domain", "message_text", "options", "correct_index", "explanation")


def check(item: dict) -> str | None:
    """Return a problem description, or None if the item is usable."""
    missing = [k for k in REQUIRED if k not in item]
    if missing:
        return f"missing {missing}"
    if item["kind"] not in ("scam", "legit"):
        return "kind must be scam or legit"
    if len(item["options"]) != 4 or item["correct_index"] not in (0, 1, 2, 3):
        return "needs exactly 4 options and correct_index 0-3"
    return None


def main() -> None:
    items = json.loads(BACKUP_FILE.read_text(encoding="utf-8"))
    init_db()
    added = skipped = 0
    with get_session_factory()() as db:
        for item in items:
            problem = check(item)
            if problem:
                print(f"Skipping an item: {problem}")
                skipped += 1
                continue
            exists = db.scalar(
                select(Question.id).where(
                    Question.category == item["category"], Question.message_text == item["message_text"]
                )
            )
            if exists:
                skipped += 1
                continue
            db.add(
                Question(
                    category=item["category"],
                    kind=item["kind"],
                    scam_subtype=item.get("scam_subtype"),
                    brand_name=item["brand_name"],
                    official_domain=item["official_domain"],
                    message_text=item["message_text"],
                    options=item["options"],
                    correct_index=item["correct_index"],
                    red_flags=item.get("red_flags", []),
                    explanation=item["explanation"],
                    difficulty=item.get("difficulty", "medium"),
                    generator_model="backup",
                    status="approved",
                )
            )
            added += 1
        db.commit()
    print(f"Added {added}, skipped {skipped}.")


if __name__ == "__main__":
    main()
