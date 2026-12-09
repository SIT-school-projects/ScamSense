# ScamSense

Scam-awareness training + AI-generated tests + verifiable proof-of-completion certificate. HackRift 2026.

See `spec.md` for the full spec (single source of truth).

## What it does
- **Training** in 4 categories (SMS, Social Media, Email, Phone Call): short lessons, examples and one fixed question each.
- **Live AI tests.** Each test is written by the AI when the learner starts it, then verified by an independent checker and code rules before it is shown. A hand-written backup bank covers slow or failed AI calls. Pass mark is 4 out of 5.
- **Tests built from real advisories.** Up to 2 scam questions per test follow a recent official Singapore advisory (`TRENDING_SLOTS_PER_TEST`, advisories under 30 days old).
- **Phone call simulator.** The Phone Call test is one AI-played call. The learner chats, then decides if it was a scam. Fictional numbers and brands only.
- **4 languages:** English, Chinese, Malay and Tamil (`docs/I18N.md`).
- **Scam Advisory Board** (`/advisories`): latest scam advisories from official Singapore sites, explained simply, with a link to the original.
- **"Is this a scam?" checker** (`/check`, no login): paste a message or upload a screenshot. Code checks the links (lookalikes, wrong-domain brands, shorteners, risky endings, IP and punycode, the `@` trick, no https, many subdomains, random labels) and phone numbers (shown masked), and never opens a link. Links are shown defanged. A per-domain official-alert lookup (Adaption web search) is built but inactive, because web search is disabled on our Adaption account, so link checks are static only. It also shows an "Already replied, clicked or paid?" panel. Nothing is stored or logged. It never says a message is completely safe.
- **Certificate and verify:** PDF proof of completion with a unique ID and QR code, a certificate page with a PDF-style preview and a share card, and a public verify page (English, no scripts).
- **Organisation admin dashboard:** org code, learners, completion, pass rates, weakest category, CSV export, and the "Generate live" page.

The Adaption features are written up in `docs/ADAPTION.md`. The 5-minute pitch is in `docs/PITCH.md`.

## Evidence (details in `docs/EVIDENCE.md`)
- **Learners:** 9 testers (friends and family, ages 20s to 80s) scored an average of **2.4/5 before** training and **4.1/5 after**; all improved and 7 of 9 passed first try. Small, informal sample. Our oldest tester (80s) needed a friend to translate the English site, so we added Chinese, Malay and Tamil.
- **"Is this a scam?":** caught all 92 scam messages in a 118-message labelled test set (0 missed); cautious with genuine messages.
- **Question quality:** Adaption Custom Evals scored a sample of 80 questions **8.32/10**; every question passes code rules and a second AI checker before a learner sees it.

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
Tests generate their questions live with the AI. If a question isn't ready after 20 s, the test uses the hand-written **backup bank** (`data/backup_questions*.json`: 30 hand-written questions per language, plus the imported Adaption rows). Load it into the database once (safe to re-run):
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

Status (9 Dec): the board refreshes itself without web search. Adaption's hosted `web_search` is still **disabled on our account**, so when the board page is opened and the newest alert is over 12 hours old, a background refresh tries web search, fails fast, and falls back to the official police sitemap (`https://www.police.gov.sg/sitemap/sitemap.xml`, a fixed address). It picks advisory pages (slug contains `advisory_on` or `police_advisory`, last 365 days, real date from the URL) that are not stored yet, at most 3 per run, newest first. Each official page is read (allowlisted hosts only, redirects only within them, size caps) and Adaption SEA-LION writes the plain summary, red flags, what-to-do, the category and the zh/ms/ta translations. The board holds 15 real police advisories (Mar to Dec 2026). Stored in the `advisories` table (newest 12 shown).

Web search stays the first choice once Adaption enables it: `app/ai/advisories.py` calls Adaption's Responses API (`POST /api/v1/responses`) with the `web_search` tool limited to the allowlisted domains and `user_location` SG. An advisory is kept only if its link is on the allowlist and was really returned by the search; stray links and phone numbers are stripped from the text. It would add other official sources (ScamShield, MAS, CSA).

Refresh runs at most every 12 hours, and a new attempt starts no sooner than 30 minutes after the last one, even a failed one. By hand: `python -m scripts.add_advisory --discover N` (reads the sitemap), `--file data/advisories_curated.json`, or `--url <official URL> --published YYYY-MM-DD`. `python -m scripts.refresh_advisories` runs the refresh. Failures leave stored advisories alone.

Env vars: `ADAPTION_API_KEY` / `ADAPTION_API_KEYS` (comma-separated, one per team account) and `ADVISORY_MODEL` (default `qwen-SEA-LION-v5-397b-a17b-plus`).

### Adaption (hackathon partner)
Adaption handles specific jobs; Groq (`LLM_*`) stays the main provider. Without an Adaption key the app still runs: Chinese/Malay/Tamil AI text falls back to Groq, the advisory board is empty, and `/check` returns "not available".
- `ADAPTION_API_KEY` / `ADAPTION_API_KEYS`: key(s) for the SEA-LION models, the advisory summaries/translations and the screenshot checker.
- `ADAPTION_MODEL_GENERATE` (default `qwen-SEA-LION-v5-397b-a17b-plus`) and `ADAPTION_MODEL_CHECK` (default `nemotron-SEA-LION-v4.8-120b-a12b`): writer and checker for zh/ms/ta questions and the phone caller.
- `ADVISORY_MODEL`: model that searches official sites. `CHECK_MODEL` (optional) overrides the model used by `/check`.
- Adaption is used for: SEA-LION for zh/ms/ta (Groq fallback), SEA-LION summaries/translations of official police advisories, vision (`/check` screenshots), and Adaptive Data Invent + Localize (practice messages). Hosted web search is built but disabled on our account; the board uses the police sitemap instead.

Practice-message dataset: `python -m scripts.import_adaption_dataset` downloads the dataset made with Adaption Adaptive Data (Invent + Localize), filters it through our validators and checker, and writes `data/backup_questions_adaption*.json`. Add `--fix-domains` to recover rows dropped as an unknown brand. 1,185 rows became 503 checked questions (en 162, zh 122, ms 120, ta 99). `python -m scripts.seed_backup` loads them; the live backup bank is then en 192, zh 152, ms 150, ta 129. Details and numbers: `docs/ADAPTION.md`, `docs/EVIDENCE.md`, `data/adaption/import_report.json`.

### Evaluation scripts
They call the AI and write only to `data/eval/` or `data/adaption/`, never the database. Results are summarised in `docs/EVIDENCE.md`.
```powershell
python -m scripts.eval_check invent        # estimate cost, then invent the labelled message set
python -m scripts.eval_check run           # run every message through /check logic
python -m scripts.eval_trending            # do advisory-based questions follow the advisory?
python -m scripts.eval_adaption_quality    # Adaption Custom Evals score of our rows (8.32 / 10)
```
Latest: `/check` on 118 AI-invented messages caught 92 of 92 scams with 0 called legitimate; of 26 genuine messages 7 were called legitimate, 12 not sure and 7 scam. These are not real-world accuracy figures.

### Demo data for the admin dashboard
Fills a "Demo School" organisation (`DEMO-2026`) with 20 sample learners: 12 certified, 3 partway, 3 trained only and 2 not started, with activity over the last 14 days. It needs the backup bank loaded first. It writes to whatever `DATABASE_URL` points at, so it prints the target (password hidden) and asks before writing.
```powershell
python -m scripts.seed_backup
python -m scripts.seed_demo_org                    # prints a random password at the end
python -m scripts.seed_demo_org --password <pick one> --reset   # recreate the demo learners
```
Log in as `demo-admin@demo.example` to see the dashboard. Learners are `learner01@demo.example` to `learner20@demo.example` with the same password. Running it again changes nothing; `--reset` only deletes that org's `@demo.example` learners and their data.
## Run tests
Needs the local database running (`docker compose up -d`, port 5433). Tests use a separate database, `scamsense_test`, which they create themselves. Run one test run at a time: parallel runs share that database and fail.
```powershell
.\.venv\Scripts\python.exe -m pytest -q -W ignore   # 845 Python tests
npm test                                            # 186 JavaScript tests
```
`tests/js/pages_smoke.test.js` runs every page script in a fake browser. `tests/test_pages_render_all.py` renders every page in all 4 languages.
## Deploy (Render free web service + Neon free Postgres)
1. Neon: create a free project, copy its connection string (the `postgresql://...` one).
2. Render: New > Blueprint, point it at this repo (it reads `render.yaml`).
3. In the Render dashboard set `DATABASE_URL` (Neon string), `BASE_URL` (the `https://...onrender.com` address, used in certificate QR codes), `ADMIN_SEED_EMAIL`, `ADMIN_SEED_PASSWORD` and the `LLM_*` and `ADAPTION_*` values (include `ADAPTION_API_KEYS` if you use several keys). `SECRET_KEY` is generated for you.
4. From your laptop, with `DATABASE_URL` in `.env` pointing at Neon, run `python -m scripts.seed_admin` and `python -m scripts.seed_backup` once.
5. Free Render services sleep when idle. Open the site a few minutes before any demo.

## Demo link and test accounts
Live link: https://scamsense-49re.onrender.com

**Demo admin and demo learners.** Run `python -m scripts.seed_demo_org` against the database the live site uses (it prints the target and asks first). The password is chosen when you seed: pass `--password <pick one>` or let the script print a random one at the end. Keep it out of the repo.
- Admin: `demo-admin@demo.example` (organisation "Demo School", code `DEMO-2026`)
- Learners: `learner01@demo.example` to `learner20@demo.example`, same password. Some are certified, some partway, some not started.
- For a fresh learner flow, register a new account on the live site instead.

### Before the demo
- [ ] Open the live site 5 to 10 minutes early (Render free sleeps when idle; the first request is slow).
- [ ] `python -m scripts.seed_backup` against the live database (all 4 languages, plus the Adaption rows).
- [ ] Open `/advisories`: the board refreshes itself (it should list real police advisories). `python -m scripts.add_advisory --discover 3` adds more on demand, so `/advisories` and the "real advisory" test questions have items.
- [ ] `python -m scripts.seed_demo_org` if the admin dashboard should show data.
- [ ] Render env vars set: `DATABASE_URL`, `BASE_URL`, `ADMIN_SEED_EMAIL`, `ADMIN_SEED_PASSWORD`, `LLM_PROVIDER`, `LLM_API_KEY` or `LLM_API_KEYS`, `LLM_MODEL_GENERATE`, `LLM_MODEL_CHECK`, `ADAPTION_API_KEY` or `ADAPTION_API_KEYS`, `ADAPTION_MODEL_GENERATE`, `ADAPTION_MODEL_CHECK`, `ADVISORY_MODEL`.
- [ ] Run `python -m scripts.seed_demo_org` (see above) and check `DEMO-2026` shows learners.
- [ ] Try one test in English and one in another language, one phone call, and one `/check` (paste a fake lookalike-link SMS, also try a screenshot).
- [ ] Run `.\.venv\Scripts\python.exe -m pytest -q -W ignore` and `npm test` once before presenting.
- [ ] Check `ADAPTION_API_KEYS` has enough credit for the demo: advisories, `/check` and zh/ms/ta tests all use it.
- [ ] Have the demo video and backup account ready (see `docs/PITCH.md`).
