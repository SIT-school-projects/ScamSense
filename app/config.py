import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "")
SECRET_KEY = os.getenv("SECRET_KEY", "")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL_GENERATE = os.getenv("LLM_MODEL_GENERATE", "")
LLM_MODEL_CHECK = os.getenv("LLM_MODEL_CHECK", "")
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")

ENABLED_CATEGORIES = ["sms", "social_media", "email"]
QUESTIONS_PER_TEST = 5
SCAM_PER_TEST = 3
LEGIT_PER_TEST = 2
PASS_MARK = 4
CERT_VALIDITY_DAYS = 365
