"""Load data/backup_questions.json into the questions table as approved questions.

Run:  python -m scripts.seed_backup [--yes]
Loads the English file and data/backup_questions.<lang>.json for zh, ms and ta (items get Question.lang).
Safe to re-run: a question already stored (same lang + category + message_text) is skipped; if it
has no flag_tags yet (stored before 9 Dec), its tags are filled in from the file.
Each item uses the Question JSON shape from SPEC.md section 6.
Also loads the questions imported from the Adaption "Invent" dataset
(data/backup_questions_adaption[.<lang>].json, made by scripts/import_adaption_dataset.py). They are
stored like the hand-written bank (generator_model "backup", status "approved") so the live test can
use them as fallback, with their checker_model / checker_agrees. Provenance stays in the files.
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import select

from app.db import Question, get_session_factory, init_db

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BACKUP_FILE = DATA_DIR / "backup_questions.json"
LANG_FILES = {"en": BACKUP_FILE, **{lang: DATA_DIR / f"backup_questions.{lang}.json" for lang in ("zh", "ms", "ta")}}
ADAPTION_FILES = {"en": DATA_DIR / "backup_questions_adaption.json",
                  **{lang: DATA_DIR / f"backup_questions_adaption.{lang}.json" for lang in ("zh", "ms", "ta")}}
REQUIRED = ("category", "kind", "brand_name", "official_domain", "message_text", "options", "correct_index", "explanation")



def confirm_target(yes: bool, action: str, input_fn=input) -> bool:
    """Print the target DB (password hidden); ask first unless --yes or the host is local."""
    from sqlalchemy.engine import make_url

    from app import config

    try:
        url = make_url(config.DATABASE_URL)
        shown, host = url.render_as_string(hide_password=True), url.host or ""
    except Exception:
        shown, host = "(DATABASE_URL could not be read)", ""
    print(f"Target database: {shown}")
    if yes or host in ("localhost", "127.0.0.1", "::1"):
        return True
    return input_fn(f"{action} on this database? [y/N] ").strip().lower() == "y"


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


def load_items(files: dict | None = None) -> list[dict]:
    """Every hand-written backup item with its language set ("en" for the English file)."""
    items = []
    for lang, path in (files or LANG_FILES).items():
        if not path.exists():
            continue
        for item in json.loads(path.read_text(encoding="utf-8")):
            items.append({**item, "lang": lang})
    return items


def load_adaption_items() -> list[dict]:
    """The questions imported from the Adaption dataset (none if the files are not there yet)."""
    return load_items(ADAPTION_FILES)


def seed(db, items: list[dict]) -> tuple[int, int]:
    """Add the items not stored yet. Returns (added, skipped). The caller commits."""
    added = skipped = 0
    for item in items:
        problem = check(item)
        if problem:
            print(f"Skipping an item: {problem}")
            skipped += 1
            continue
        exists = db.scalar(
            select(Question).where(
                Question.lang == item["lang"],
                Question.category == item["category"],
                Question.message_text == item["message_text"],
            )
        )
        if exists:
            if exists.flag_tags is None:
                exists.flag_tags = item.get("flag_tags", [])
            skipped += 1
            continue
        db.add(
            Question(
                lang=item["lang"],
                category=item["category"],
                kind=item["kind"],
                scam_subtype=item.get("scam_subtype"),
                brand_name=item["brand_name"],
                official_domain=item["official_domain"],
                message_text=item["message_text"],
                options=item["options"],
                correct_index=item["correct_index"],
                red_flags=item.get("red_flags", []),
                flag_tags=item.get("flag_tags", []),
                explanation=item["explanation"],
                difficulty=item.get("difficulty", "medium"),
                generator_model="backup",  # live_test.BACKUP_MODEL: eligible as fallback
                checker_model=item.get("checker_model"),
                checker_agrees=item.get("checker_agrees"),
                status="approved",
            )
        )
        added += 1
    return added, skipped


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Load the backup question bank into the DATABASE_URL database (safe to re-run).")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt for a non-local database")
    args = parser.parse_args(argv)
    if not confirm_target(args.yes, "Seed backup questions"):
        print("Nothing written.")
        return 1
    items = load_items() + load_adaption_items()
    init_db()
    with get_session_factory()() as db:
        added, skipped = seed(db, items)
        db.commit()
    print(f"Added {added}, skipped {skipped}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
