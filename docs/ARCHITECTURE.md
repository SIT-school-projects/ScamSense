# Architecture

ScamSense is one Python web app (FastAPI) that serves its own HTML pages and a JSON API, backed by one Postgres database. AI is called from the server only; the browser never sees an API key or an answer before the learner has answered.

## Overview

```mermaid
flowchart LR
    subgraph Browser
        P[Pages: HTML + vanilla JS<br/>language + theme cookies]
    end
    subgraph Server["FastAPI app (Render)"]
        R[Routes<br/>auth, training, tests, calls,<br/>certificates, admin, advisories]
        AI[AI pipeline<br/>app/ai/*]
        LT[Live test threads<br/>5 slots in parallel]
        CS[Call simulator<br/>in-memory calls]
    end
    DB[(Postgres<br/>Neon)]
    G[Groq<br/>English generator + checker]
    A[Adaption SEA-LION<br/>zh / ms / ta + web search]
    P -- JSON API / pages --> R
    R --> LT --> AI
    R --> CS --> AI
    R --> DB
    LT --> DB
    AI --> G
    AI --> A
    A -. fallback on failure .-> G
```

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy |
| Frontend | Jinja templates + plain HTML, CSS and JavaScript modules (no framework, no build step) |
| Database | Postgres: Neon free tier in production, Postgres 16 in Docker for local development and tests |
| Auth | Email + password (argon2 hashes), signed session cookie (httpOnly, Secure in production, 7 days), rate limits with `slowapi` |
| AI | Groq for English (generator `openai/gpt-oss-120b`, checker `qwen/qwen3.8-27b`); Adaption SEA-LION models for Chinese, Malay and Tamil and for the advisory board |
| Certificates | `reportlab` PDF with a `qrcode` QR code to the public verify page |
| Hosting | Render free web service (`render.yaml`) |

## Code map

| Folder | What is there |
|---|---|
| `app/main.py` | App setup, security headers, error translation |
| `app/routes/` | `training.py`, `tests.py`, `calls.py`, `certificates.py`, `admin.py`, `advisories.py`, `pages.py` |
| `app/ai/` | `llm.py` (provider wrapper, key rotation), `generator.py`, `validators.py`, `checker.py`, `pipeline.py`, `live_test.py`, `call_sim.py`, `advisories.py`, `prompts.py` |
| `app/progress.py` | Per-category progress and the certificate cycle (expiry means redo) |
| `app/i18n.py`, `app/locales/` | Language cookie and text catalogs for English, Chinese, Malay, Tamil |
| `app/content/training/` | Hand-written lessons, one JSON file per category, with translations |
| `data/backup_questions*.json` | Hand-written fallback questions, 10 per category per language |
| `scripts/` | Seeding (admin, backup bank, demo org), AI pool generation, spot-check sampling, advisory refresh |
| `tests/` | 577 pytest tests (API, pages, validators, AI with fake models) and `node --test` tests for page logic |

## Learner journey

1. Register (optionally with an organisation code) and log in.
2. **Training** per category (SMS, Social Media, Email, Phone Call): lesson, examples, one hand-written question. Answering it correctly unlocks that category's test.
3. **Test** (SMS, Social Media, Email): 5 questions written live by the AI, answered one at a time with feedback after each. Pass mark 4 of 5, unlimited retakes, new questions every time.
4. **Phone test**: one live AI phone call. The learner talks or types, then decides "scam" or "real".
5. After every category is passed: a PDF **certificate** with a unique ID and a QR code. Anyone can check it at `/verify/<code>`.

## AI question pipeline

```mermaid
flowchart LR
    RC[1. Recipe<br/>code picks category, kind,<br/>subtype, brand, 1-2 red flags] --> GEN[2. Generator<br/>writes message + 4 options]
    GEN --> SH[Shuffle options<br/>in code]
    SH --> VAL[3. Code rules<br/>2 Scam / 2 Legitimate,<br/>.example links, length...]
    VAL -- pass --> CHK[4. Checker<br/>different model picks<br/>an answer without the key]
    CHK -- agrees --> OK[Approved: shown to learner]
    VAL -- fail --> RETRY[Try again]
    CHK -- disagrees or ambiguous --> RETRY
```

- **Recipe first.** Code chooses what the question is about (scam or legitimate, which red flags, which fictional brand and its official domain), so the answer key is known before the AI writes anything.
- **Generator** writes the message and 4 options: 2 starting "Scam: " and 2 starting "Legitimate: ", each with a reason.
- **Code rules** (`validators.py`) reject anything off-spec: wrong option split, links not on `.example`, a legitimate message linking off its official domain, real-looking phone numbers, messages too long for the audience, more than 2 red flags, near-duplicates.
- **Checker** is a different model family. It sees the message, the brand and the official domain (what the learner sees) and picks an answer without the key. If it disagrees, or says two answers fit or none does, the question is rejected.
- **Admin "Generate live" page** (`/admin/generate`) runs one pass on demand and shows each step side by side.

### Live tests

When a test starts, the server plans 3 scam + 2 legitimate slots in random order and runs the pipeline for all 5 slots at once in background threads, spreading calls across several API keys. Each approved question is saved with status `live`, for that attempt only. A slot that has no approved question after 20 seconds (35 for Tamil) or 4 failed passes takes a hand-written backup question of the same kind and language. The page shows one loading icon until all 5 are ready.

Measured locally with 5 keys: first question ready in 5–6 s, all 5 in 6–10 s.

### Phone call simulator

The server secretly picks a scam caller (about 60%) or a genuine one from a fixed list of scenarios. The AI plays the caller; the browser speaks its lines and listens (speech recognition in Chrome and Edge, typing everywhere). The learner gets up to 8 replies, then gives a verdict. A second model reads the transcript to judge whether personal details were given. Numbers the learner types or says are masked before they reach the AI, and the transcript lives only in server memory until the verdict.

### Languages

The learner picks English, Chinese, Malay or Tamil. Prompts stay in English and tell the model to write all learner-facing text in the chosen language. Non-English text goes to Adaption's SEA-LION models (built for South-East Asian languages), falling back to Groq. Brand names, `.example` links and the `Scam:` / `Legitimate:` prefixes stay in English inside the data, so the same code rules apply in every language. The certificate, verify page and admin pages stay English.

### Scam Advisory Board

`/advisories` shows the latest scam advisories from official Singapore sites, explained simply in the learner's language. Adaption's web search is limited to an allowlist of government domains; an advisory is kept only if its link is on that list and came back from the search.

## Data model

```
users(id, name, email UNIQUE, password_hash, role, org_id, created_at)
orgs(id, name, code UNIQUE, created_at)
training_progress(id, user_id, category, completed, completed_at)
questions(id, category, kind, scam_subtype, brand_name, official_domain, message_text,
          options[4], correct_index, red_flags[], explanation, difficulty,
          generator_model, checker_model, checker_agrees,
          status [approved | rejected | flagged | live], flag_tags[], lang, created_at)
user_question_seen(user_id, question_id, seen_at)
test_attempts(id, user_id, category, kinds[5], question_ids[5], answers[5],
              score, total, passed, lang, started_at, submitted_at)
certificates(id, cert_code UNIQUE, user_id, issued_at, expires_at, categories, scores)
question_reports(id, question_id, user_id, reason, created_at)
advisories(id, source_url UNIQUE, category, published_date, content, fetched_at)
```

- `live` questions belong to one attempt and are never shown to anyone else.
- A phone test is a normal `test_attempts` row with one "question" (the verdict), so progress, admin statistics and certificates treat it like any other category.
- Certificate codes look like `SS-2026-AB12CD34` and are generated from a cryptographic random source.
- Certificates last 12 months. After one expires, the learner redoes training and tests for a new one; old records are kept as history.

## Security and privacy

- API keys live only in server environment variables.
- The answer to a question is never sent to the browser before the learner answers it (except on the admin-only Generate live page).
- Grading happens on the server.
- No public endpoint generates scam text: generation runs only inside a logged-in learner's test (the learner can't choose what is written), the admin page and offline scripts, all rate limited.
- Everything generated is fictional and non-functional: invented brands, `.example` links, `+65 0000 0000` phone numbers.
- All API text is inserted into pages as plain text (no `innerHTML`; a test enforces this).
- Personal data kept: name, email, organisation and scores. The verify page shows name and organisation, never email. Call transcripts are never stored.
