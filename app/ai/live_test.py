"""Live test generation (SPEC.md sections 4 and 8, step 7; decided 8 Dec). Owner: A.

When a learner starts a test, `plan_kinds()` picks 3 scam + 2 legit slots and `start_filling()`
runs one background thread per slot. Each thread runs the pipeline (recipe -> generator ->
validators -> checker) until its slot has an approved question, which is saved with
status 'live' (never shown to anyone else). A slot with no approved question after
SLOT_TIMEOUT_SECONDS or MAX_PASSES failed passes takes a question from the hand-written
backup bank instead (`fill_from_pool`; decided 8 Dec: backup bank only, not the AI pool).
Without any LLM key the routes fill every slot from the backup bank at once.

Before the threads start, up to 2 scam slots get one of the learner's most-missed red flags
(`plan_adaptive`, 9 Dec), then up to 2 of the scam slots left over follow a real advisory
(`plan_trending`).

Slots are written under a row lock on the attempt, because 5 threads update the same row.
"""
import logging
import random
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import config
from app.ai import flag_stats, generator, pipeline, validators
from app.db import Advisory, Question, TestAttempt, UserQuestionSeen, utcnow

log = logging.getLogger(__name__)

SLOT_TIMEOUT_SECONDS = 20   # then the slot is filled from the backup bank (8 Dec, was 60)
SLOT_TIMEOUT_BY_LANG = {"ta": 35}  # Tamil output is longer and slower; other languages use the default
MAX_PASSES = 4              # failed pipeline passes per slot before falling back
GRACE_SECONDS = 10          # extra time before a page request fills a still-empty slot itself
BACKUP_MODEL = "backup"     # generator_model of data/backup_questions.json rows (scripts/seed_backup.py)

_executor = ThreadPoolExecutor(max_workers=25, thread_name_prefix="live-test")


def live_enabled() -> bool:
    return bool(config.LLM_API_KEYS)


def slot_timeout(lang: str | None) -> int:
    return SLOT_TIMEOUT_BY_LANG.get(lang or "en", SLOT_TIMEOUT_SECONDS)


def plan_kinds() -> list[str]:
    kinds = ["scam"] * config.SCAM_PER_TEST + ["legit"] * config.LEGIT_PER_TEST
    random.shuffle(kinds)
    return kinds


def _advisory_date(row: Advisory) -> date:
    return row.published_date or row.fetched_at.date()


def plan_trending(db: Session, category: str, kinds: list[str]) -> dict[int, int]:
    """Which slots follow a real advisory: {slot: advisory_id}. Only scam slots (at most
    TRENDING_SLOTS_PER_TEST), only advisories of this category from the last TRENDING_MAX_AGE_DAYS,
    newest first, none twice. Empty when nothing fits. No network."""
    scam_slots = [i for i, k in enumerate(kinds) if k == "scam"]
    if not scam_slots or config.TRENDING_SLOTS_PER_TEST <= 0:
        return {}
    oldest = date.today() - timedelta(days=config.TRENDING_MAX_AGE_DAYS)
    rows = [r for r in db.scalars(select(Advisory).where(Advisory.category == category))
            if (r.content or {}).get("en") and _advisory_date(r) >= oldest]
    rows.sort(key=lambda r: (_advisory_date(r), r.fetched_at), reverse=True)
    n = min(config.TRENDING_SLOTS_PER_TEST, len(scam_slots), len(rows))
    return dict(zip(random.sample(scam_slots, n), (r.id for r in rows[:n])))


def weak_flags(db: Session, user_id: int) -> list[str]:
    """Red flags this learner has missed at least once in earlier tests (any category), highest
    miss rate first. Only flags from the fixed list, so a recipe can use them. No network."""
    return [r["flag"] for r in flag_stats.red_flag_misses(db, [user_id])
            if r["missed"] > 0 and r["flag"] in generator.RED_FLAGS]


def plan_adaptive(kinds: list[str], weak: list[str]) -> dict[int, str]:
    """Which scam slots practise a weak red flag: {slot: flag}. One flag per slot, the most-missed
    first, at most ADAPTIVE_SLOTS_PER_TEST slots. Empty when the learner has missed nothing (9 Dec)."""
    scam_slots = [i for i, k in enumerate(kinds) if k == "scam"]
    n = min(max(config.ADAPTIVE_SLOTS_PER_TEST, 0), len(scam_slots), len(weak))
    return dict(zip(random.sample(scam_slots, n), weak[:n]))


def _hint_for(session_factory: sessionmaker, advisory_id: int | None) -> str | None:
    if advisory_id is None:
        return None
    with session_factory() as db:
        row = db.get(Advisory, advisory_id)
        content = (row.content or {}).get("en") if row else None
    return generator.advisory_hint_text(content) if content else None


def start_filling(session_factory: sessionmaker, attempt_id: int, kinds: list[str]) -> None:
    """Start one background thread per slot. Returns at once. First, up to 2 scam slots practise
    the learner's most-missed red flags (plan_adaptive); then up to 2 of the scam slots left over
    follow a real advisory (plan_trending). A failure in either just means normal slots."""
    adaptive: dict[int, str] = {}
    trending: dict[int, int] = {}
    try:
        with session_factory() as db:
            attempt = db.get(TestAttempt, attempt_id)
            if attempt is not None:
                adaptive = plan_adaptive(kinds, weak_flags(db, attempt.user_id))
    except Exception:
        log.exception("could not plan adaptive slots for attempt %s", attempt_id)
    try:
        with session_factory() as db:
            attempt = db.get(TestAttempt, attempt_id)
            if attempt is not None:
                # Adaptive slots are taken, so advisories only see the other scam slots.
                left = ["taken" if i in adaptive else k for i, k in enumerate(kinds)]
                trending = plan_trending(db, attempt.category, left)
    except Exception:
        log.exception("could not plan trending slots for attempt %s", attempt_id)
    for slot, kind in enumerate(kinds):
        if slot in trending:
            _spawn(_fill_slot, session_factory, attempt_id, slot, kind, trending[slot])
        elif slot in adaptive:
            _spawn(_fill_slot, session_factory, attempt_id, slot, kind, None, [adaptive[slot]])
        else:
            _spawn(_fill_slot, session_factory, attempt_id, slot, kind)


def _spawn(fn, *args) -> None:
    """Separate so tests can run slots synchronously."""
    _executor.submit(fn, *args)


def _fill_slot(session_factory: sessionmaker, attempt_id: int, slot: int, kind: str,
               advisory_id: int | None = None, red_flags: list[str] | None = None) -> None:
    try:
        hint = _hint_for(session_factory, advisory_id)
        if hint is None:
            advisory_id = None
        extra = {"advisory_id": advisory_id, "advisory_hint": hint} if hint else {}
        if red_flags:
            extra["red_flags"] = red_flags
        deadline = None
        for _ in range(MAX_PASSES):
            if deadline is not None and time.monotonic() >= deadline:
                break
            with session_factory() as db:
                attempt = db.get(TestAttempt, attempt_id)
                if attempt is None or attempt.question_ids[slot] is not None:
                    return  # abandoned, or already filled
                category, lang, siblings = attempt.category, attempt.lang or "en", _sibling_texts(db, attempt)
            if deadline is None:
                deadline = time.monotonic() + slot_timeout(lang)
            trace = pipeline.run_pipeline(category=category, kind=kind, existing_texts=siblings, lang=lang, **extra)
            if trace["approved"] and _save_live(session_factory, attempt_id, slot, trace):
                return
        with session_factory() as db:
            fill_from_pool(db, attempt_id, [slot])
    except Exception:  # a background thread must never die silently
        log.exception("live test slot %s of attempt %s failed", slot, attempt_id)


def _sibling_texts(db: Session, attempt: TestAttempt) -> list[str]:
    ids = [i for i in attempt.question_ids if i is not None]
    return list(db.scalars(select(Question.message_text).where(Question.id.in_(ids)))) if ids else []


def _lang_of_attempt(attempt: TestAttempt) -> str:
    return attempt.lang or "en"


def _locked_attempt(db: Session, attempt_id: int) -> TestAttempt | None:
    return db.scalar(select(TestAttempt).where(TestAttempt.id == attempt_id).with_for_update())


def _save_live(session_factory: sessionmaker, attempt_id: int, slot: int, trace: dict) -> bool:
    """Store an approved question as 'live' and put it in the slot. False if a sibling is a near-copy."""
    q, c = trace["question"], trace["checker"]
    with session_factory() as db:
        attempt = _locked_attempt(db, attempt_id)
        if attempt is None or attempt.question_ids[slot] is not None:
            db.rollback()
            return True  # nothing left to do for this slot
        # Siblings generated at the same time can't see each other during generation.
        recipe = {**trace["recipe"], "lang": _lang_of_attempt(attempt)}
        if validators.validate(q, recipe, _sibling_texts(db, attempt)):
            db.rollback()
            return False
        row = Question(
            category=q["category"], kind=q["kind"], scam_subtype=q.get("scam_subtype"),
            brand_name=q["brand_name"], official_domain=q["official_domain"],
            message_text=q["message_text"], options=q["options"], correct_index=q["correct_index"],
            red_flags=q.get("red_flags", []), explanation=q.get("explanation", ""),
            difficulty=q.get("difficulty", "medium"), generator_model=trace["generator_model"],
            checker_model=c["model"], checker_agrees=c["agrees"], status="live",
            lang=_lang_of_attempt(attempt), advisory_id=recipe.get("advisory_id"),
            flag_tags=pipeline.flag_tags(trace),
        )
        db.add(row)
        db.flush()
        _set_slot(attempt, slot, row.id)
        db.commit()
        return True


def _set_slot(attempt: TestAttempt, slot: int, question_id: int) -> None:
    ids = list(attempt.question_ids)
    ids[slot] = question_id
    attempt.question_ids = ids  # reassign so SQLAlchemy sees the JSON change


def _fallback_filter(category: str, kind: str, lang: str = "en"):
    """Fallback questions: the hand-written backup bank in the attempt's language (never another
    language), if not flagged by reports."""
    return (Question.category == category, Question.kind == kind, Question.lang == lang,
            Question.status == "approved", Question.generator_model == BACKUP_MODEL)


def pool_has_enough(db: Session, category: str, lang: str = "en") -> bool:
    """True if the backup bank in this language alone can fill a test (3 scam + 2 legit)."""
    need = {"scam": config.SCAM_PER_TEST, "legit": config.LEGIT_PER_TEST}
    for kind, n in need.items():
        found = db.scalars(select(Question.id).where(*_fallback_filter(category, kind, lang)).limit(n))
        if len(list(found)) < n:
            return False
    return True


def fill_from_pool(db: Session, attempt_id: int, slots: list[int]) -> None:
    """Fill the given empty slots with backup-bank questions of the planned kind, unseen
    ones first. A slot stays empty only if the bank has nothing of that kind left."""
    attempt = _locked_attempt(db, attempt_id)
    if attempt is None:
        db.rollback()
        return
    seen = set(db.scalars(select(UserQuestionSeen.question_id).where(UserQuestionSeen.user_id == attempt.user_id)))
    for slot in slots:
        if attempt.question_ids[slot] is not None:
            continue
        kind = attempt.kinds[slot]
        taken = {i for i in attempt.question_ids if i is not None}
        pool = [q for q in db.scalars(select(Question).where(*_fallback_filter(attempt.category, kind, attempt.lang or "en")))
                if q.id not in taken]
        random.shuffle(pool)
        pool.sort(key=lambda q: q.id in seen)
        if pool:
            _set_slot(attempt, slot, pool[0].id)
    db.commit()


def is_overdue(attempt: TestAttempt) -> bool:
    limit = timedelta(seconds=slot_timeout(attempt.lang) + GRACE_SECONDS)
    return utcnow() - attempt.started_at > limit


def fill_overdue(db: Session, attempt: TestAttempt) -> None:
    """Called on page requests: if a slot is still empty long after the deadline (e.g. its
    thread died or the server restarted), fill it from the pool now."""
    empty = [i for i, qid in enumerate(attempt.question_ids) if qid is None]
    if empty and is_overdue(attempt):
        fill_from_pool(db, attempt.id, empty)
        db.refresh(attempt)

