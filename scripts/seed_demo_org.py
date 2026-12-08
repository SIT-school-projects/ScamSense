"""DEMO ONLY: create "Demo School" (DEMO-2026) with sample learners so the admin dashboard has data.

Run:  python -m scripts.seed_demo_org [--password P] [--reset] [--yes]
Needs the backup bank first:  python -m scripts.seed_backup
Writes to whatever DATABASE_URL points at (Neon = the live site), so it shows the target and asks first.

- 1 admin (demo-admin@demo.example) and 20 learners (learner01@demo.example ...), all with one password.
  Without --password a random one is printed at the end. Nothing is hardcoded.
- Mostly successful: 12 certified, 3 partway, 3 trained only, 2 not started. Email and Phone get the
  most failed attempts, so the dashboard has a clear weakest category. Activity spans the last 14 days.
- Re-running does nothing. --reset deletes and recreates only this org's @demo.example users and their
  data (training, attempts, seen questions, certificates, reports). Questions are never touched.
"""
import argparse
import random
import secrets
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import config
from app.auth import hash_password
from app.db import (
    Certificate, Org, Question, QuestionReport, TestAttempt, TrainingProgress, User,
    UserQuestionSeen, get_session_factory, init_db, utcnow,
)
from app.routes.certificates import new_cert_code

ORG_NAME = "Demo School"
ORG_CODE = "DEMO-2026"
EMAIL_DOMAIN = "@demo.example"
ADMIN_EMAIL = "demo-admin" + EMAIL_DOMAIN
DAYS_BACK = 14

FIRST = ["Aisha", "Ben", "Chloe", "Daniel", "Emma", "Farid", "Grace", "Hui Min", "Isaac", "Jia Wen",
         "Kumar", "Li Ting", "Marcus", "Nur", "Oliver", "Priya", "Qi Xuan", "Rahul", "Siti", "Wei Jie"]
LAST = ["Tan", "Lim", "Ng", "Lee", "Wong", "Rahman", "Kumar", "Chua", "Goh", "Ong", "Teo", "Koh"]

# Profile per learner, in learner order. Fail patterns are fixed (not random) so Email and Phone
# are always the weakest: certified learners i fail Email first when i is even, Phone when i % 3 == 0.
PROFILES = ["certified"] * 12 + ["partway"] * 3 + ["trained"] * 3 + ["new"] * 2


class MissingBackupBank(RuntimeError):
    pass


def describe_target(url: str) -> str:
    """The database URL with the password hidden, for the confirmation prompt."""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception:
        return "(DATABASE_URL could not be read)"


def _demo_users(db: Session, org: Org) -> list[User]:
    return list(db.scalars(
        select(User).where(User.org_id == org.id, User.email.like(f"%{EMAIL_DOMAIN}"), User.role == "learner")
    ))


def _delete_users(db: Session, user_ids: list[int]) -> None:
    if not user_ids:
        return
    for table in (QuestionReport, UserQuestionSeen, Certificate, TestAttempt, TrainingProgress):
        db.execute(delete(table).where(table.user_id.in_(user_ids)))
    db.execute(delete(User).where(User.id.in_(user_ids)))


def _backup_bank(db: Session) -> dict:
    """{category: {"scam": [Question], "legit": [Question]}} for the multiple-choice categories."""
    bank = {}
    for cat in config.MCQ_CATEGORIES:
        bank[cat] = {}
        for kind, need in (("scam", config.SCAM_PER_TEST), ("legit", config.LEGIT_PER_TEST)):
            qs = list(db.scalars(
                select(Question).where(Question.category == cat, Question.kind == kind,
                                       Question.status == "approved", Question.generator_model == "backup")
                .order_by(Question.id)
            ))
            if len(qs) < need:
                raise MissingBackupBank(
                    f"Not enough backup questions for {cat} ({kind}). Run python -m scripts.seed_backup first."
                )
            bank[cat][kind] = qs
    return bank


class _Clock:
    """Hands out increasing timestamps between a start time and shortly before now."""

    def __init__(self, rng: random.Random, start, end):
        self.rng, self.t, self.end = rng, start, end

    def step(self, lo_min=20, hi_min=60 * 20):
        self.t = min(self.t + timedelta(minutes=self.rng.uniform(lo_min, hi_min)), self.end)
        return self.t


def _mcq_attempt(db, rng, bank, user, cat, passed, clock, seen):
    # choose 3 scam + 2 legit, preferring questions this learner hasn't seen yet
    picked = []
    for kind, need in (("scam", config.SCAM_PER_TEST), ("legit", config.LEGIT_PER_TEST)):
        pool = bank[cat][kind]
        fresh = [q for q in pool if q.id not in seen]
        rng.shuffle(fresh)
        rest = [q for q in pool if q.id in seen]
        picked += (fresh + rest)[:need]
    rng.shuffle(picked)
    total = config.QUESTIONS_PER_TEST
    score = rng.choice([config.PASS_MARK, total, total]) if passed else rng.choice([2, 3, 3])
    wrong = set(rng.sample(range(total), total - score))
    answers = [(q.correct_index + 1) % 4 if i in wrong else q.correct_index for i, q in enumerate(picked)]
    started = clock.step()
    submitted = clock.step(2, 6)
    db.add(TestAttempt(
        user_id=user.id, category=cat, kinds=[q.kind for q in picked], question_ids=[q.id for q in picked],
        answers=answers, score=score, total=total, passed=score >= config.PASS_MARK,
        started_at=started, submitted_at=submitted,
    ))
    for q in picked:
        if q.id not in seen:
            seen.add(q.id)
            db.add(UserQuestionSeen(user_id=user.id, question_id=q.id, seen_at=started))
    return score


def _phone_attempt(db, rng, user, passed, clock):
    kind = "scam" if rng.random() < 0.6 else "legit"
    right = "scam" if kind == "scam" else "real"
    wrong = "real" if kind == "scam" else "scam"
    started = clock.step()
    db.add(TestAttempt(
        user_id=user.id, category=config.CALL_CATEGORY, kinds=[kind], question_ids=[],
        answers=[right if passed else wrong], score=1 if passed else 0, total=config.CALLS_PER_TEST,
        passed=passed, started_at=started, submitted_at=clock.step(2, 6),
    ))
    return 1 if passed else 0


def _train(db, user, cat, clock):
    db.add(TrainingProgress(user_id=user.id, category=cat, completed=True, completed_at=clock.step()))


def _take(db, rng, bank, user, cat, fails, clock, seen):
    """`fails` failed attempts, then a pass. Returns the best score."""
    best = 0
    for i in range(fails + 1):
        passed = i == fails
        if cat == config.CALL_CATEGORY:
            best = max(best, _phone_attempt(db, rng, user, passed, clock))
        else:
            best = max(best, _mcq_attempt(db, rng, bank, user, cat, passed, clock, seen))
    return best


def seed_demo(db: Session, password: str, reset: bool = False, rng: random.Random | None = None) -> dict:
    """Create the demo org's data. Returns counts, or {"skipped": True} if it already exists."""
    rng = rng or random.Random(2026)
    bank = _backup_bank(db)  # fail early, before writing anything
    cats = list(config.ENABLED_CATEGORIES)

    org = db.scalar(select(Org).where(Org.code == ORG_CODE))
    if org is None:
        org = Org(name=ORG_NAME, code=ORG_CODE)
        db.add(org)
        db.flush()
    existing = _demo_users(db, org)
    if existing and not reset:
        return {"skipped": True}
    _delete_users(db, [u.id for u in existing])

    pw_hash = hash_password(password)
    admin = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
    if admin is None:
        db.add(User(name="Demo Admin", email=ADMIN_EMAIL, password_hash=pw_hash, role="admin", org_id=org.id))
    else:
        admin.password_hash = pw_hash  # so the password just printed always works

    now = utcnow()
    end = now - timedelta(minutes=30)
    counts = {"learners": 0, "attempts": 0, "certified": 0}
    names = rng.sample([f"{f} {rng.choice(LAST)}" for f in FIRST], len(PROFILES))

    for i, profile in enumerate(PROFILES):
        start = now - timedelta(days=rng.uniform(4, DAYS_BACK))
        clock = _Clock(rng, start, end)
        user = User(name=names[i], email=f"learner{i + 1:02d}{EMAIL_DOMAIN}", password_hash=pw_hash,
                    role="learner", org_id=org.id, created_at=start)
        db.add(user)
        db.flush()
        counts["learners"] += 1
        seen: set[int] = set()

        if profile == "certified":
            fails = {c: 0 for c in cats}
            fails["email"] = 1 if i % 2 == 0 else 0
            fails[config.CALL_CATEGORY] = 1 if i % 3 == 0 else 0
            if i == 5:
                fails["sms"] = 1
            if i == 7:
                fails["social_media"] = 1
            scores = {}
            for cat in cats:
                _train(db, user, cat, clock)
                scores[cat] = _take(db, rng, bank, user, cat, fails.get(cat, 0), clock, seen)
                counts["attempts"] += fails.get(cat, 0) + 1
            issued = clock.step(1, 10)
            db.add(Certificate(cert_code=new_cert_code(db), user_id=user.id, issued_at=issued,
                               expires_at=issued + timedelta(days=config.CERT_VALIDITY_DAYS),
                               categories=cats, scores=scores))
            counts["certified"] += 1
        elif profile == "partway":
            # pass the first 1-3 categories, then fail Email or Phone (not passed yet)
            n_pass = 1 + (i % 3)
            for cat in cats[:n_pass]:
                _train(db, user, cat, clock)
                _take(db, rng, bank, user, cat, 0, clock, seen)
                counts["attempts"] += 1
            stuck = "email" if "email" not in cats[:n_pass] else config.CALL_CATEGORY
            _train(db, user, stuck, clock)
            if stuck == config.CALL_CATEGORY:
                _phone_attempt(db, rng, user, False, clock)
            else:
                _mcq_attempt(db, rng, bank, user, stuck, False, clock, seen)
            counts["attempts"] += 1
        elif profile == "trained":
            for cat in cats[: 1 + (i % len(cats))]:
                _train(db, user, cat, clock)
        # "new": registered, nothing else

    db.commit()
    return counts


def main(argv=None, input_fn=input) -> int:
    parser = argparse.ArgumentParser(description="DEMO ONLY: seed the Demo School org with sample learners.")
    parser.add_argument("--password", help="password for the demo admin and learners (default: random)")
    parser.add_argument("--reset", action="store_true", help="delete and recreate the demo learners")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args(argv)

    if args.password is not None and len(args.password) < 8:
        print("--password must be at least 8 characters (the login rule).")
        return 2
    if not config.DATABASE_URL:
        print("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
        return 2

    print(f"Target database: {describe_target(config.DATABASE_URL)}")
    if args.reset:
        print(f"--reset: demo learners in {ORG_CODE} and all their data will be deleted and recreated.")
    if not args.yes:
        if input_fn("Write demo data to this database? [y/N] ").strip().lower() != "y":
            print("Nothing written.")
            return 1

    password = args.password or secrets.token_urlsafe(9)
    init_db()
    with get_session_factory()() as db:
        try:
            result = seed_demo(db, password, reset=args.reset)
        except MissingBackupBank as e:
            print(e)
            return 2
    if result.get("skipped"):
        print(f"{ORG_CODE} already has demo learners; nothing changed. Use --reset to recreate them.")
        return 0
    print(f"Created {result['learners']} learners ({result['certified']} certified), "
          f"{result['attempts']} test attempts in {ORG_NAME} ({ORG_CODE}).")
    print(f"Log in as {ADMIN_EMAIL} with password: {password}")
    print(f"Learners: learner01{EMAIL_DOMAIN} to learner{len(PROFILES):02d}{EMAIL_DOMAIN}, same password.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
