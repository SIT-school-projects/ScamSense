"""Database connection and tables (SPEC.md section 6). Owner: B."""
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from app import config


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Org(Base):
    __tablename__ = "orgs"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(40), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10), default="learner")  # 'learner' | 'admin'
    org_id: Mapped[int | None] = mapped_column(ForeignKey("orgs.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    org: Mapped[Org | None] = relationship()


class TrainingProgress(Base):
    __tablename__ = "training_progress"
    __table_args__ = (UniqueConstraint("user_id", "category"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    category: Mapped[str] = mapped_column(String(30))
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(30), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # 'scam' | 'legit'
    scam_subtype: Mapped[str | None] = mapped_column(String(50), nullable=True)
    brand_name: Mapped[str] = mapped_column(String(100))
    official_domain: Mapped[str] = mapped_column(String(100))
    message_text: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON)
    correct_index: Mapped[int] = mapped_column(Integer)
    red_flags: Mapped[list] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text, default="")
    difficulty: Mapped[str] = mapped_column(String(10), default="medium")
    generator_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    checker_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    checker_agrees: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # 'approved' (pool) | 'rejected' | 'flagged' | 'live' (made for one learner's test, never reused)
    status: Mapped[str] = mapped_column(String(10), default="approved", index=True)
    lang: Mapped[str] = mapped_column(String(8), default="en", server_default="en", index=True)  # en|zh|ms|ta
    # The stored advisory a live question follows (Advisory.id), or None. Plain int, no FK: advisories may be pruned.
    advisory_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 9 Dec: the scam's red flags from the fixed list generator.RED_FLAGS (red_flags is the AI's free
    # text). The admin dashboard counts misses per tag. [] for legit; NULL for older questions.
    flag_tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserQuestionSeen(Base):
    __tablename__ = "user_question_seen"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TestAttempt(Base):
    __tablename__ = "test_attempts"
    __test__ = False  # stop pytest trying to collect this class
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(30))
    # Live tests (8 Dec): one entry per slot. kinds = planned 'scam'/'legit'; question_ids[i] is
    # None until slot i is filled; answers[i] is None until answered.
    kinds: Mapped[list | None] = mapped_column(JSON, nullable=True)
    question_ids: Mapped[list] = mapped_column(JSON)
    answers: Mapped[list | None] = mapped_column(JSON, nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total: Mapped[int] = mapped_column(Integer)
    lang: Mapped[str] = mapped_column(String(8), default="en", server_default="en")  # language of this test
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Certificate(Base):
    __tablename__ = "certificates"
    id: Mapped[int] = mapped_column(primary_key=True)
    cert_code: Mapped[str] = mapped_column(String(30), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    categories: Mapped[list] = mapped_column(JSON)
    scores: Mapped[dict] = mapped_column(JSON)

    user: Mapped[User] = relationship()


class QuestionReport(Base):
    __tablename__ = "question_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Advisory(Base):
    """One official scam advisory, explained simply (app/ai/advisories.py). Kept after it stops
    being the newest; the board shows the latest 12."""
    __tablename__ = "advisories"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_url: Mapped[str] = mapped_column(String(1000), unique=True)
    category: Mapped[str] = mapped_column(String(30), default="other")
    published_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # {lang: {title, scam_type, summary, red_flags, what_to_do}}
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


_engine = None
_SessionLocal = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        if not config.DATABASE_URL:
            raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
        _engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_session_factory():
    get_engine()
    return _SessionLocal


def get_db():
    """FastAPI dependency: one DB session per request."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create any missing tables, and add columns that came later. Run on app startup."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    with engine.begin() as conn:  # create_all never alters an existing table
        conn.execute(text("ALTER TABLE test_attempts ADD COLUMN IF NOT EXISTS kinds JSON"))
        conn.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS lang VARCHAR(8) NOT NULL DEFAULT 'en'"))
        conn.execute(text("ALTER TABLE test_attempts ADD COLUMN IF NOT EXISTS lang VARCHAR(8) NOT NULL DEFAULT 'en'"))
        conn.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS advisory_id INTEGER"))
        conn.execute(text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS flag_tags JSON"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_questions_lang ON questions (lang)"))
