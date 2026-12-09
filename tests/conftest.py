"""Test setup: a throwaway Postgres database (scamsense_test) on the LOCAL docker database.

Needs the local database running:  docker compose up -d
Override with TEST_DATABASE_URL if needed. Tests never touch DATABASE_URL (which may point at Neon).
"""
import os

# Tests talk to the app over plain http. With ENVIRONMENT=production (e.g. from a local .env)
# the session cookie is Secure and never sent back, so every logged-in test would fail.
# Set before importing app: load_dotenv() does not override variables that already exist.
os.environ["ENVIRONMENT"] = "development"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app import config
from app.db import Base, get_db
from app.limiter import limiter
from app.main import app
from scripts.seed_dev_questions import build

TEST_DB_NAME = os.getenv("TEST_DB_NAME", "scamsense_test")  # set per worker to run test runs in parallel
LOCAL_URL = "postgresql+psycopg2://scamsense:scamsense@localhost:5433/scamsense"


def fake_call_ai(system, user, model):
    """Fake AI for the call simulator: a polite caller, and a judge that says details were given
    when the transcript has a hidden number. Records every prompt in fake_call_ai.prompts."""
    import json

    from app.ai import call_sim

    fake_call_ai.prompts.append(user)
    if system == call_sim.JUDGE_SYSTEM:
        gave = "Learner:" in user and call_sim.HIDDEN in user.split("Learner:", 1)[1]
        return json.dumps({"gave_details": gave, "what_they_gave": ["a code"] if gave else [],
                           "red_flags": ["asks for a code"], "good_moves": [], "tip": "Hang up."})
    return json.dumps({"line": "Hello, this is your bank calling.", "hang_up": False})


fake_call_ai.prompts = []


@pytest.fixture(scope="session")
def engine():
    url = make_url(os.getenv("TEST_DATABASE_URL", LOCAL_URL))
    admin_engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DB_NAME}).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    admin_engine.dispose()
    test_engine = create_engine(url.set(database=TEST_DB_NAME))
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture()
def Session(engine):
    # empty every table before each test
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture()
def client(Session, monkeypatch):
    # Never call the real AI from tests (your .env may hold real keys): with no key, tests
    # fill from the pool. Tests of the live path switch it on with a fake pipeline.
    monkeypatch.setattr(config, "LLM_API_KEYS", [])
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", [])  # never call real Adaption from tests
    # The phone call simulator gets a fake caller and judge (see fake_call_ai).
    from app.ai import call_sim

    monkeypatch.setattr(call_sim, "available", lambda: True)
    monkeypatch.setattr(call_sim, "_ask", fake_call_ai)
    fake_call_ai.prompts = []
    def _get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    limiter.enabled = False
    yield TestClient(app)  # no "with": skips the startup hook so the real DB is never touched
    app.dependency_overrides.clear()


def seed_questions(Session, langs=("en",), scam=8, legit=5, categories=None) -> None:
    """Seed placeholder backup-bank questions (scam + legit per enabled category) for each language.
    Non-English rows get the same shape as English ones with a language tag in the text, so tests
    can tell them apart; they are saved with Question.lang set."""
    from app.db import Question

    with Session() as db:
        for lang in langs:
            for cat in categories or config.ENABLED_CATEGORIES:
                for kind, n in (("scam", scam), ("legit", legit)):
                    for i in range(n):
                        data = build(cat, kind, i)
                        if lang != "en":
                            data["message_text"] = f"[{lang}] " + data["message_text"]
                        db.add(Question(**data, lang=lang, generator_model="backup", status="approved"))
        db.commit()


@pytest.fixture()
def questions(Session):
    """Seed placeholder backup-bank questions: 8 scam + 5 legit in every enabled category (English)."""
    seed_questions(Session)


@pytest.fixture()
def questions_all_langs(Session):
    """The same bank in English, Chinese, Malay and Tamil (Question.lang set on every row)."""
    seed_questions(Session, langs=("en", "zh", "ms", "ta"))