# ScamSense

Scam-awareness training + AI-generated tests + verifiable proof-of-completion certificate. HackRift 2026.

See `spec.md` for the full spec (single source of truth).

## Setup (Python 3.12, Docker)

Windows (PowerShell):
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then fill in values, never commit .env
docker compose up -d          # local Postgres on port 5433
```
macOS / Linux: `python3.12 -m venv .venv && source .venv/bin/activate`, then the same `pip`, `cp .env.example .env` and `docker compose up -d`.

The project's Neon database is linked through `neon.ts` (run `neon login`, then `neon env pull` to write `DATABASE_URL` into `.env`). Tests never use it: they always run against the local Docker database.

To develop against the local Docker database instead, set this in `.env`:
```
DATABASE_URL=postgresql+psycopg2://scamsense:scamsense@localhost:5433/scamsense
SECRET_KEY=<any long random string>
ADMIN_SEED_EMAIL=admin@scamsense.example
ADMIN_SEED_PASSWORD=<pick one>
```

Create the tables and starter data, then run:
```powershell
python -m scripts.seed_admin           # creates the admin account from .env
python -m scripts.seed_backup          # loads data/backup_questions.json into the pool
python -m scripts.seed_dev_questions   # DEV ONLY: fake placeholder questions so tests can be tried
uvicorn app.main:app --reload          # http://localhost:8000
```
Tables are created automatically on startup.

### Questions: live AI, backup bank, AI pool (A)
Tests generate their questions live with the AI. If a question isn't ready after 20 s, the test uses the hand-written **backup bank** (`data/backup_questions.json`, 10 per category). Load it into the database once (safe to re-run):
```powershell
python -m scripts.seed_backup
```
`scripts/generate_pool.py` fills an AI question pool that tests no longer use (it's for spot-checks and evidence). Needs `LLM_PROVIDER=groq`, `LLM_API_KEY` (or several keys in `LLM_API_KEYS`), `LLM_MODEL_GENERATE` and `LLM_MODEL_CHECK` in `.env` (models are listed in `docs/QUESTIONS.md`). Scripts write to whatever `DATABASE_URL` points at, so check it first (Neon = the live site).
```powershell
python -m scripts.generate_pool --category sms --target 20 --workers 5 --dry-run   # try it, saves nothing
```
The same `LLM_*` values, including all keys in `LLM_API_KEYS`, must also be set in Render: learner tests and the admin "Generate live" page both call the AI live.

## Scam advisory board (Adaption)
`/advisories` (public, no login) lists the latest scam advisories from official Singapore sources (police.gov.sg, scamshield.gov.sg, scamalert.sg, gov.sg, mas.gov.sg, csa.gov.sg), explained simply in the learner's language, each linking to the original. `GET /api/advisories` returns the same as JSON.

How it works: `app/ai/advisories.py` calls Adaption's Responses API (`POST /api/v1/responses`) with the `web_search` tool limited to those domains and `user_location` SG. An advisory is kept only if its link is on the allowlist and was really returned by the search; stray links and phone numbers are stripped from the text. The text is then translated to zh/ms/ta and stored in the `advisories` table (newest 12 shown).

Refresh: `python -m scripts.refresh_advisories` (manual or cron). Opening the page also starts one background refresh when the newest item is over 12 hours old. With no API key nothing is fetched and the page shows an empty state.

Env vars: `LLM_API_KEY` / `LLM_API_KEYS` (Adaption key) and `ADVISORY_MODEL` (default `qwen-SEA-LION-v5-397b-a17b-plus`).

### Demo data for the admin dashboard
Fills a "Demo School" organisation (`DEMO-2026`) with 20 sample learners: 12 certified, 3 partway, 3 trained only and 2 not started, with activity over the last 14 days. It needs the backup bank loaded first. It writes to whatever `DATABASE_URL` points at, so it prints the target (password hidden) and asks before writing.
```powershell
python -m scripts.seed_backup
python -m scripts.seed_demo_org                    # prints a random password at the end
python -m scripts.seed_demo_org --password <pick one> --reset   # recreate the demo learners
```
Log in as `demo-admin@demo.example` to see the dashboard. Learners are `learner01@demo.example` to `learner20@demo.example` with the same password. Running it again changes nothing; `--reset` only deletes that org's `@demo.example` learners and their data.
## Run tests
Needs the local database running (`docker compose up -d`). Tests use a separate database, `scamsense_test`, which they create themselves.
```powershell
pytest
```

## Deploy (Render free web service + Neon free Postgres)
1. Neon: create a free project, copy its connection string (the `postgresql://...` one).
2. Render: New > Blueprint, point it at this repo (it reads `render.yaml`).
3. In the Render dashboard set `DATABASE_URL` (Neon string), `BASE_URL` (the `https://...onrender.com` address, used in certificate QR codes), `ADMIN_SEED_EMAIL`, `ADMIN_SEED_PASSWORD` and the `LLM_*` values. `SECRET_KEY` is generated for you.
4. From your laptop, with `DATABASE_URL` in `.env` pointing at Neon, run `python -m scripts.seed_admin` and `python -m scripts.seed_backup` once.
5. Free Render services sleep when idle. Open the site a few minutes before any demo.

## Demo link / test account
TODO
