"""Fill the question pool offline (recipe -> generator -> validators -> checker -> store). Owner: A.

Run:  python -m scripts.generate_pool --category sms --target 40
      python -m scripts.generate_pool --target 40            (every enabled category)
      python -m scripts.generate_pool --category sms --max-runs 3 --dry-run   (try it, save nothing)

Keeps calling the pipeline until the category holds `--target` approved AI questions,
or `--max-runs` pipeline passes have been used. Kinds are kept near 3 scam : 2 legit,
the same mix a test draws (spec section 4).

Saved: approved questions as 'approved'; questions that passed the code rules but that
the checker disagreed with as 'rejected' (never served; kept for the before/after-checker
numbers in docs/EVIDENCE.md). Questions that fail the code rules are not saved.
"""
import argparse
from collections import Counter

from sqlalchemy import func, select

from app import config
from app.ai import pipeline
from app.db import Question, get_session_factory, init_db

SCAM_SHARE = 3 / 5
NOT_AI = ("backup", "dev-placeholder", "test")  # generator_model values not made by the pipeline


def approved_counts(db, category: str) -> Counter:
    rows = db.execute(
        select(Question.kind, func.count())
        .where(Question.category == category, Question.status == "approved",
               Question.generator_model.not_in(NOT_AI))
        .group_by(Question.kind)
    )
    return Counter(dict(rows.all()))


def next_kind(counts: Counter) -> str:
    total = counts["scam"] + counts["legit"]
    return "scam" if counts["scam"] < SCAM_SHARE * (total + 1) else "legit"


def to_row(trace: dict, status: str) -> Question:
    q, c = trace["question"], trace["checker"]
    return Question(
        category=q["category"], kind=q["kind"], scam_subtype=q.get("scam_subtype"),
        brand_name=q["brand_name"], official_domain=q["official_domain"],
        message_text=q["message_text"], options=q["options"], correct_index=q["correct_index"],
        red_flags=q.get("red_flags", []), explanation=q.get("explanation", ""),
        difficulty=q.get("difficulty", "medium"), generator_model=trace["generator_model"],
        checker_model=c["model"], checker_agrees=c["agrees"], status=status,
    )


def outcome(trace: dict) -> str:
    if trace["question"] is None:
        return "generator error"
    if not trace["validation"]["passed"]:
        return "failed code rules"
    if trace["checker"] is None:
        return "checker error"
    return "approved" if trace["approved"] else "checker rejected"


def fill(db, category: str, target: int, max_runs: int, dry_run: bool) -> Counter:
    counts = approved_counts(db, category)
    texts = list(db.scalars(select(Question.message_text).where(Question.category == category)))
    tally = Counter()
    print(f"\n[{category}] approved AI questions now: {counts['scam']} scam, {counts['legit']} legit; target {target}")

    for run in range(1, max_runs + 1):
        if counts["scam"] + counts["legit"] >= target:
            break
        kind = next_kind(counts)
        trace = pipeline.run_pipeline(category=category, kind=kind, existing_texts=texts)
        result = outcome(trace)
        tally[result] += 1

        detail = ""
        if result == "failed code rules":
            detail = " | " + "; ".join(trace["validation"]["errors"])
        elif result == "checker rejected":
            detail = " | checker: " + trace["checker"]["reason"][:150]
        print(f"  run {run:>3} {kind:<5} {trace['recipe']['scam_subtype']:<22} {result}{detail}")

        if result in ("approved", "checker rejected"):
            texts.append(trace["question"]["message_text"])
            if result == "approved":
                counts[kind] += 1
            if not dry_run:
                db.add(to_row(trace, "approved" if result == "approved" else "rejected"))
                db.commit()

    print(f"[{category}] {dict(tally)} -> approved AI questions: {counts['scam']} scam, {counts['legit']} legit"
          + (" (dry run, nothing saved)" if dry_run else ""))
    return tally


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--category", choices=config.ENABLED_CATEGORIES, help="default: every enabled category")
    parser.add_argument("--target", type=int, default=40, help="approved AI questions wanted per category")
    parser.add_argument("--max-runs", type=int, help="pipeline passes per category (default: 3 x target)")
    parser.add_argument("--dry-run", action="store_true", help="run the pipeline but save nothing")
    args = parser.parse_args()

    max_runs = args.max_runs or 3 * args.target
    init_db()
    with get_session_factory()() as db:
        for category in [args.category] if args.category else config.ENABLED_CATEGORIES:
            fill(db, category, args.target, max_runs, args.dry_run)


if __name__ == "__main__":
    main()
