import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "")
# Neon/Supabase/Render hand out "postgres://..." or "postgresql://..."; SQLAlchemy needs the driver named.
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len(_prefix):]
        break
SECRET_KEY = os.getenv("SECRET_KEY", "")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
# Optional: several keys, comma-separated, for faster offline pool generation (llm.py rotates
# through them). Falls back to LLM_API_KEY, so a server with only that set works unchanged.
LLM_API_KEYS = [k.strip() for k in os.getenv("LLM_API_KEYS", "").split(",") if k.strip()] or (
    [LLM_API_KEY] if LLM_API_KEY else [])
LLM_MODEL_GENERATE = os.getenv("LLM_MODEL_GENERATE", "")
LLM_MODEL_CHECK = os.getenv("LLM_MODEL_CHECK", "")
# Adaption (hackathon partner) is used for SPECIFIC jobs only; Groq stays the main provider:
#   - AI text in Chinese, Malay and Tamil (test questions, checker, phone caller), with the
#     SEA-LION models built for South-East Asian languages; falls back to Groq if Adaption fails
#   - the Scam Advisory Board: tries web search (disabled on our account), then reads the police
#     sitemap (app/ai/advisory_pages.py); also its translations
ADAPTION_API_KEY = os.getenv("ADAPTION_API_KEY", "")
ADAPTION_API_KEYS = [k.strip() for k in os.getenv("ADAPTION_API_KEYS", "").split(",") if k.strip()] or (
    [ADAPTION_API_KEY] if ADAPTION_API_KEY else [])
ADAPTION_MODEL_GENERATE = os.getenv("ADAPTION_MODEL_GENERATE", "qwen-SEA-LION-v5-397b-a17b-plus")
ADAPTION_MODEL_CHECK = os.getenv("ADAPTION_MODEL_CHECK", "nemotron-SEA-LION-v4.8-120b-a12b")
# Scam Advisory Board (app/ai/advisories.py): the Adaption model that searches official sources.
ADVISORY_MODEL = os.getenv("ADVISORY_MODEL", "qwen-SEA-LION-v5-397b-a17b-plus")
ADVISORY_RATE_LIMIT = "30/minute"
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
ADMIN_SEED_EMAIL = os.getenv("ADMIN_SEED_EMAIL", "")
ADMIN_SEED_PASSWORD = os.getenv("ADMIN_SEED_PASSWORD", "")

# "production" turns on the Secure flag for the session cookie.
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

ENABLED_CATEGORIES = ["sms", "social_media", "email", "phone"]
# "phone" (8 Dec) is the call simulator: one AI phone call per test, not multiple-choice questions.
CALL_CATEGORY = "phone"
MCQ_CATEGORIES = [c for c in ENABLED_CATEGORIES if c != CALL_CATEGORY]
CALLS_PER_TEST = 1
QUESTIONS_PER_TEST = 5
SCAM_PER_TEST = 3
LEGIT_PER_TEST = 2
# Tests built from this week's real scams (app/ai/live_test.py): up to 2 scam slots per test follow a
# stored advisory no older than 30 days.
TRENDING_SLOTS_PER_TEST = 2
TRENDING_MAX_AGE_DAYS = 30
# Adaptive questions (9 Dec): up to 2 scam slots per test practise the learner's most-missed red flags.
# They are planned before the advisory slots, which only use the scam slots left over.
ADAPTIVE_SLOTS_PER_TEST = 2
PASS_MARK = 4


def test_total(category: str) -> int:
    """Questions (or calls) in one test of this category."""
    return CALLS_PER_TEST if category == CALL_CATEGORY else QUESTIONS_PER_TEST


CERT_VALIDITY_DAYS = 365

SESSION_DAYS = 7
REPORT_FLAG_THRESHOLD = 3  # distinct reporters before a question is hidden (status=flagged)
AUTH_RATE_LIMIT = "10/minute"
GENERATE_RATE_LIMIT = "5/minute"
TEST_START_RATE_LIMIT = "3/minute"  # per learner; each live test costs about 11 AI calls
CALL_TURN_RATE_LIMIT = "30/minute"  # per learner, for call simulator replies
VERIFY_RATE_LIMIT = "60/minute"  # makes guessing certificate codes impractical
