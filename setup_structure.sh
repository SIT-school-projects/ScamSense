#!/usr/bin/env bash
# Creates missing files only; never overwrites existing ones.
if [ -e '.env.example' ]; then echo 'skip (exists): .env.example'; else
  cat > '.env.example' <<'SCAMSENSE_EOF_1'
DATABASE_URL=
SECRET_KEY=
LLM_PROVIDER=
LLM_API_KEY=
LLM_MODEL_GENERATE=
LLM_MODEL_CHECK=
BASE_URL=http://localhost:8000
ADMIN_SEED_EMAIL=
ADMIN_SEED_PASSWORD=
SCAMSENSE_EOF_1
  echo 'created: .env.example'; fi
if [ -e '.gitignore' ]; then echo 'skip (exists): .gitignore'; else
  cat > '.gitignore' <<'SCAMSENSE_EOF_2'
.env
__pycache__/
*.pyc
.venv/
venv/
.pytest_cache/
*.sqlite3
.DS_Store
.idea/
.vscode/
SCAMSENSE_EOF_2
  echo 'created: .gitignore'; fi
if [ -e 'README.md' ]; then echo 'skip (exists): README.md'; else
  cat > 'README.md' <<'SCAMSENSE_EOF_3'
# ScamSense

Scam-awareness training + AI-generated tests + verifiable proof-of-completion certificate. HackRift 2026.

See [SPEC.md](SPEC.md) for the full spec (single source of truth).

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in values, never commit .env
uvicorn app.main:app --reload
```

## Run tests
```bash
pytest
```

## Deploy
TODO

## Demo link / test account
TODO
SCAMSENSE_EOF_3
  echo 'created: README.md'; fi
if [ -e 'app/__init__.py' ]; then echo 'skip (exists): app/__init__.py'; else
  mkdir -p 'app'
  cat > 'app/__init__.py' <<'SCAMSENSE_EOF_4'
# placeholder
SCAMSENSE_EOF_4
  echo 'created: app/__init__.py'; fi
if [ -e 'app/ai/__init__.py' ]; then echo 'skip (exists): app/ai/__init__.py'; else
  mkdir -p 'app/ai'
  cat > 'app/ai/__init__.py' <<'SCAMSENSE_EOF_5'
# placeholder
SCAMSENSE_EOF_5
  echo 'created: app/ai/__init__.py'; fi
if [ -e 'app/ai/checker.py' ]; then echo 'skip (exists): app/ai/checker.py'; else
  mkdir -p 'app/ai'
  cat > 'app/ai/checker.py' <<'SCAMSENSE_EOF_6'
# Second-opinion check using a different model; receives official_domain. Owner: A.
SCAMSENSE_EOF_6
  echo 'created: app/ai/checker.py'; fi
if [ -e 'app/ai/generator.py' ]; then echo 'skip (exists): app/ai/generator.py'; else
  mkdir -p 'app/ai'
  cat > 'app/ai/generator.py' <<'SCAMSENSE_EOF_7'
# Build recipe, call LLM, return Question JSON (SPEC.md section 8). Owner: A.
SCAMSENSE_EOF_7
  echo 'created: app/ai/generator.py'; fi
if [ -e 'app/ai/llm.py' ]; then echo 'skip (exists): app/ai/llm.py'; else
  mkdir -p 'app/ai'
  cat > 'app/ai/llm.py' <<'SCAMSENSE_EOF_8'
def complete(system: str, user: str, model: str) -> str:
    """Thin provider wrapper so the LLM can be swapped. Owner: A."""
    raise NotImplementedError
SCAMSENSE_EOF_8
  echo 'created: app/ai/llm.py'; fi
if [ -e 'app/ai/prompts.py' ]; then echo 'skip (exists): app/ai/prompts.py'; else
  mkdir -p 'app/ai'
  cat > 'app/ai/prompts.py' <<'SCAMSENSE_EOF_9'
# Generator + checker prompts as constants (SPEC.md section 8). Owner: A.
SCAMSENSE_EOF_9
  echo 'created: app/ai/prompts.py'; fi
if [ -e 'app/ai/validators.py' ]; then echo 'skip (exists): app/ai/validators.py'; else
  mkdir -p 'app/ai'
  cat > 'app/ai/validators.py' <<'SCAMSENSE_EOF_10'
# Plain-code rules, incl. exactly 2 "Scam: " + 2 "Legitimate: " options. Owner: A.
SCAMSENSE_EOF_10
  echo 'created: app/ai/validators.py'; fi
if [ -e 'app/auth.py' ]; then echo 'skip (exists): app/auth.py'; else
  mkdir -p 'app'
  cat > 'app/auth.py' <<'SCAMSENSE_EOF_11'
# Register/login/session (bcrypt + signed httpOnly cookie). Owner: B.
SCAMSENSE_EOF_11
  echo 'created: app/auth.py'; fi
if [ -e 'app/config.py' ]; then echo 'skip (exists): app/config.py'; else
  mkdir -p 'app'
  cat > 'app/config.py' <<'SCAMSENSE_EOF_12'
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
SCAMSENSE_EOF_12
  echo 'created: app/config.py'; fi
if [ -e 'app/content/training/email.json' ]; then echo 'skip (exists): app/content/training/email.json'; else
  mkdir -p 'app/content/training'
  cat > 'app/content/training/email.json' <<'SCAMSENSE_EOF_13'
{"category": "email", "lesson": [], "examples": [], "mini_question": {}}
SCAMSENSE_EOF_13
  echo 'created: app/content/training/email.json'; fi
if [ -e 'app/content/training/sms.json' ]; then echo 'skip (exists): app/content/training/sms.json'; else
  mkdir -p 'app/content/training'
  cat > 'app/content/training/sms.json' <<'SCAMSENSE_EOF_14'
{"category": "sms", "lesson": [], "examples": [], "mini_question": {}}
SCAMSENSE_EOF_14
  echo 'created: app/content/training/sms.json'; fi
if [ -e 'app/content/training/social_media.json' ]; then echo 'skip (exists): app/content/training/social_media.json'; else
  mkdir -p 'app/content/training'
  cat > 'app/content/training/social_media.json' <<'SCAMSENSE_EOF_15'
{"category": "social_media", "lesson": [], "examples": [], "mini_question": {}}
SCAMSENSE_EOF_15
  echo 'created: app/content/training/social_media.json'; fi
if [ -e 'app/db.py' ]; then echo 'skip (exists): app/db.py'; else
  mkdir -p 'app'
  cat > 'app/db.py' <<'SCAMSENSE_EOF_16'
# DB connection + models (see SPEC.md section 6). Owner: B.
SCAMSENSE_EOF_16
  echo 'created: app/db.py'; fi
if [ -e 'app/main.py' ]; then echo 'skip (exists): app/main.py'; else
  mkdir -p 'app'
  cat > 'app/main.py' <<'SCAMSENSE_EOF_17'
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routes import admin, certificates, pages, tests, training

app = FastAPI(title="ScamSense")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

for r in (pages, training, tests, certificates, admin):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"ok": True}
SCAMSENSE_EOF_17
  echo 'created: app/main.py'; fi
if [ -e 'app/routes/__init__.py' ]; then echo 'skip (exists): app/routes/__init__.py'; else
  mkdir -p 'app/routes'
  cat > 'app/routes/__init__.py' <<'SCAMSENSE_EOF_18'
# placeholder
SCAMSENSE_EOF_18
  echo 'created: app/routes/__init__.py'; fi
if [ -e 'app/routes/admin.py' ]; then echo 'skip (exists): app/routes/admin.py'; else
  mkdir -p 'app/routes'
  cat > 'app/routes/admin.py' <<'SCAMSENSE_EOF_19'
from fastapi import APIRouter

router = APIRouter()

# TODO: implement per SPEC.md section 7
SCAMSENSE_EOF_19
  echo 'created: app/routes/admin.py'; fi
if [ -e 'app/routes/certificates.py' ]; then echo 'skip (exists): app/routes/certificates.py'; else
  mkdir -p 'app/routes'
  cat > 'app/routes/certificates.py' <<'SCAMSENSE_EOF_20'
from fastapi import APIRouter

router = APIRouter()

# TODO: implement per SPEC.md section 7
SCAMSENSE_EOF_20
  echo 'created: app/routes/certificates.py'; fi
if [ -e 'app/routes/pages.py' ]; then echo 'skip (exists): app/routes/pages.py'; else
  mkdir -p 'app/routes'
  cat > 'app/routes/pages.py' <<'SCAMSENSE_EOF_21'
from fastapi import APIRouter

router = APIRouter()

# TODO: implement per SPEC.md section 7
SCAMSENSE_EOF_21
  echo 'created: app/routes/pages.py'; fi
if [ -e 'app/routes/tests.py' ]; then echo 'skip (exists): app/routes/tests.py'; else
  mkdir -p 'app/routes'
  cat > 'app/routes/tests.py' <<'SCAMSENSE_EOF_22'
from fastapi import APIRouter

router = APIRouter()

# TODO: implement per SPEC.md section 7
SCAMSENSE_EOF_22
  echo 'created: app/routes/tests.py'; fi
if [ -e 'app/routes/training.py' ]; then echo 'skip (exists): app/routes/training.py'; else
  mkdir -p 'app/routes'
  cat > 'app/routes/training.py' <<'SCAMSENSE_EOF_23'
from fastapi import APIRouter

router = APIRouter()

# TODO: implement per SPEC.md section 7
SCAMSENSE_EOF_23
  echo 'created: app/routes/training.py'; fi
if [ -e 'app/static/css/style.css' ]; then echo 'skip (exists): app/static/css/style.css'; else
  mkdir -p 'app/static/css'
  cat > 'app/static/css/style.css' <<'SCAMSENSE_EOF_24'
/* ScamSense styles */
SCAMSENSE_EOF_24
  echo 'created: app/static/css/style.css'; fi
if [ -e 'app/static/js/main.js' ]; then echo 'skip (exists): app/static/js/main.js'; else
  mkdir -p 'app/static/js'
  cat > 'app/static/js/main.js' <<'SCAMSENSE_EOF_25'
// ScamSense scripts
SCAMSENSE_EOF_25
  echo 'created: app/static/js/main.js'; fi
if [ -e 'app/templates/admin_generate.html' ]; then echo 'skip (exists): app/templates/admin_generate.html'; else
  mkdir -p 'app/templates'
  cat > 'app/templates/admin_generate.html' <<'SCAMSENSE_EOF_26'
<!-- admin live generation page -->
SCAMSENSE_EOF_26
  echo 'created: app/templates/admin_generate.html'; fi
if [ -e 'app/templates/base.html' ]; then echo 'skip (exists): app/templates/base.html'; else
  mkdir -p 'app/templates'
  cat > 'app/templates/base.html' <<'SCAMSENSE_EOF_27'
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}ScamSense{% endblock %}</title>
  <link rel="stylesheet" href="/static/css/style.css">
</head>
<body>
  {% block content %}{% endblock %}
  <footer>Training aid — certificate reflects course completion. When unsure, contact your bank or the official source directly.</footer>
</body>
</html>
SCAMSENSE_EOF_27
  echo 'created: app/templates/base.html'; fi
if [ -e 'data/backup_questions.json' ]; then echo 'skip (exists): data/backup_questions.json'; else
  mkdir -p 'data'
  cat > 'data/backup_questions.json' <<'SCAMSENSE_EOF_28'
[]
SCAMSENSE_EOF_28
  echo 'created: data/backup_questions.json'; fi
if [ -e 'docs/ARCHITECTURE.md' ]; then echo 'skip (exists): docs/ARCHITECTURE.md'; else
  mkdir -p 'docs'
  cat > 'docs/ARCHITECTURE.md' <<'SCAMSENSE_EOF_29'
# Architecture
TODO: diagram, data model, AI pipeline.
SCAMSENSE_EOF_29
  echo 'created: docs/ARCHITECTURE.md'; fi
if [ -e 'docs/DECISIONS.md' ]; then echo 'skip (exists): docs/DECISIONS.md'; else
  mkdir -p 'docs'
  cat > 'docs/DECISIONS.md' <<'SCAMSENSE_EOF_30'
# Decisions
TODO: why FastAPI, pre-generated pool + live-gen view, checker + official domain, proof of completion, scope cuts.
SCAMSENSE_EOF_30
  echo 'created: docs/DECISIONS.md'; fi
if [ -e 'docs/EVIDENCE.md' ]; then echo 'skip (exists): docs/EVIDENCE.md'; else
  mkdir -p 'docs'
  cat > 'docs/EVIDENCE.md' <<'SCAMSENSE_EOF_31'
# Evidence
TODO: paired before/after scores, checker error rate, number of testers.
SCAMSENSE_EOF_31
  echo 'created: docs/EVIDENCE.md'; fi
if [ -e 'docs/NEXT_STEPS.md' ]; then echo 'skip (exists): docs/NEXT_STEPS.md'; else
  mkdir -p 'docs'
  cat > 'docs/NEXT_STEPS.md' <<'SCAMSENSE_EOF_32'
# Next steps
TODO: phone/links, live AI scammer chat, languages, admin tools, signed certificates, pilot.
SCAMSENSE_EOF_32
  echo 'created: docs/NEXT_STEPS.md'; fi
if [ -e 'requirements.txt' ]; then echo 'skip (exists): requirements.txt'; else
  cat > 'requirements.txt' <<'SCAMSENSE_EOF_33'
fastapi
uvicorn[standard]
jinja2
python-multipart
sqlalchemy
psycopg2-binary
passlib[bcrypt]
itsdangerous
python-dotenv
reportlab
qrcode[pil]
pytest
httpx
SCAMSENSE_EOF_33
  echo 'created: requirements.txt'; fi
if [ -e 'scripts/generate_pool.py' ]; then echo 'skip (exists): scripts/generate_pool.py'; else
  mkdir -p 'scripts'
  cat > 'scripts/generate_pool.py' <<'SCAMSENSE_EOF_34'
"""Fill the question pool offline (recipe -> generator -> validators -> checker -> store)."""
SCAMSENSE_EOF_34
  echo 'created: scripts/generate_pool.py'; fi
if [ -e 'scripts/review_sample.py' ]; then echo 'skip (exists): scripts/review_sample.py'; else
  mkdir -p 'scripts'
  cat > 'scripts/review_sample.py' <<'SCAMSENSE_EOF_35'
"""Print random approved questions for manual spot-check."""
SCAMSENSE_EOF_35
  echo 'created: scripts/review_sample.py'; fi
if [ -e 'scripts/seed_admin.py' ]; then echo 'skip (exists): scripts/seed_admin.py'; else
  mkdir -p 'scripts'
  cat > 'scripts/seed_admin.py' <<'SCAMSENSE_EOF_36'
"""Create the seed admin from ADMIN_SEED_EMAIL / ADMIN_SEED_PASSWORD."""
SCAMSENSE_EOF_36
  echo 'created: scripts/seed_admin.py'; fi
if [ -e 'tests/test_smoke.py' ]; then echo 'skip (exists): tests/test_smoke.py'; else
  mkdir -p 'tests'
  cat > 'tests/test_smoke.py' <<'SCAMSENSE_EOF_37'
from fastapi.testclient import TestClient

from app.main import app


def test_health():
    assert TestClient(app).get("/health").json() == {"ok": True}
SCAMSENSE_EOF_37
  echo 'created: tests/test_smoke.py'; fi
