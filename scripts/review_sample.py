"""Print random questions from the pool for the manual spot-check (SPEC.md section 8, step 6). Owner: A.

Run:  python -m scripts.review_sample                          (10 random approved, any category)
      python -m scripts.review_sample --category email --n 20
      python -m scripts.review_sample --status rejected        (what the checker threw out)
      python -m scripts.review_sample --n 40 --seed 1          (same sample again, e.g. for a 2nd reviewer)
      python -m scripts.review_sample --all                    (every matching question, in id order)

Only AI-generated questions are shown (not the backup bank or dev placeholders).
Reads the database in DATABASE_URL; changes nothing.
"""
import argparse
import random
import sys
import textwrap

from sqlalchemy import select

from app import config
from app.db import Question, get_session_factory

NOT_AI = ("backup", "dev-placeholder", "test")  # same as scripts/generate_pool.py
WIDTH = 100


def show(q: Question, number: int, total: int) -> None:
    print("=" * WIDTH)
    print(f"[{number}/{total}] id {q.id} | {q.category} | {q.kind} | {q.scam_subtype} | {q.difficulty} | {q.status}")
    print(f"Brand: {q.brand_name}    Official domain: {q.official_domain}")
    print("-" * WIDTH)
    for line in q.message_text.splitlines() or [""]:
        print(textwrap.fill(line, WIDTH, initial_indent="  ", subsequent_indent="  ") or "")
    print("-" * WIDTH)
    for i, option in enumerate(q.options):
        mark = "->" if i == q.correct_index else "  "
        print(textwrap.fill(f"{mark} {'ABCD'[i]}. {option}", WIDTH, subsequent_indent="      "))
    print(f"\nRed flags: {', '.join(q.red_flags) or '-'}")
    print(textwrap.fill(f"Explanation: {q.explanation}", WIDTH))
    agrees = {True: "agrees", False: "disagrees", None: "not run"}[q.checker_agrees]
    print(f"Models: generator {q.generator_model}, checker {q.checker_model} ({agrees})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--category", choices=config.ENABLED_CATEGORIES, help="default: every category")
    parser.add_argument("--status", choices=["approved", "rejected", "flagged", "live"], default="approved")
    parser.add_argument("--n", type=int, default=10, help="how many to show (default 10)")
    parser.add_argument("--seed", type=int, help="fix the random sample so it can be repeated")
    parser.add_argument("--all", action="store_true", help="show every matching question, in id order")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")  # messages may contain characters the Windows console lacks
    query = select(Question).where(Question.status == args.status,
                                   Question.generator_model.not_in(NOT_AI)).order_by(Question.id)
    if args.category:
        query = query.where(Question.category == args.category)

    with get_session_factory()() as db:
        questions = list(db.scalars(query))
    if not args.all:
        questions = random.Random(args.seed).sample(questions, min(args.n, len(questions)))

    if not questions:
        print("No matching questions.")
        return
    for number, q in enumerate(questions, 1):
        show(q, number, len(questions))
    print("=" * WIDTH)
    print(f"{len(questions)} question(s) shown. '->' marks the answer key.")


if __name__ == "__main__":
    main()
