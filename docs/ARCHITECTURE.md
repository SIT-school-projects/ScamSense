# Architecture

ScamSense is one Python web app (FastAPI) that serves its own HTML pages and a JSON API, backed by one Postgres database. AI is called from the server only; the browser never sees an API key or an answer before the learner has answered.

## Overview

```mermaid
flowchart LR
    subgraph Browser
        P[Pages: HTML + vanilla JS<br/>language + theme cookies]
    end
    subgraph Server["FastAPI app (Render)"]
        R[Routes<br/>auth, training, tests, calls,<br/>certificates, admin, advisories, check]
        AI[AI pipeline<br/>app/ai/*]
        LT[Live test threads<br/>5 slots in parallel<br/>2 scam slots follow real advisories]
        CS[Call simulator<br/>in-memory calls]
        SC[Scam checker<br/>app/ai/scan.py<br/>stores nothing]
        LC[Link and phone checks<br/>app/ai/linkcheck.py<br/>string analysis only]
        AB[Advisory refresh<br/>web search first (disabled), then police sitemap<br/>SEA-LION writes summaries]
    end
    DB[(Postgres<br/>Neon)]
    G[Groq<br/>English generator + checker]
    A[Adaption SEA-LION<br/>zh / ms / ta, advisory summaries,<br/>vision model for /check]
    DS[Adaption dataset<br/>imported offline into<br/>data/backup_questions_adaption*.json]
    P -- JSON API / pages --> R
    R --> LT --> AI
    R --> CS --> AI
    R --> SC
    SC --> LC
    R --> AB
    R --> DB
    LT --> DB
    SC -. reads advisories only .-> DB
    AB --> DB
    AI --> G
    AI --> A
    SC --> A
    LC -. official-alert search (inactive, web search disabled) .-> A
    AB --> A
    A -. fallback on failure .-> G
    DS -. seed_backup.py .-> DB
```

The fallback arrow applies to the question pipeline and the phone call (zh / ms / ta text). The scam checker and the advisory board call Adaption only; if it fails they show an error or the stored advisories. `linkcheck.py` never contacts a submitted link: its only network call would be an Adaption web search about the domain. That search is currently inactive (web search is disabled on our Adaption account), so checks have no official-alert finding and are static only.

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy |
| Frontend | Jinja templates + plain HTML, CSS and JavaScript modules (no framework, no build step) |
| Database | Postgres: Neon free tier in production, Postgres 16 in Docker for local development and tests |
| Auth | Email + password (argon2 hashes), signed session cookie (httpOnly, Secure in production, 7 days), rate limits with `slowapi` |
| AI | Groq for English (generator `openai/gpt-oss-120b`, checker `qwen/qwen3.8-27b`). Adaption: SEA-LION models for Chinese, Malay and Tamil text (`qwen-SEA-LION-v5-397b-a17b-plus` writes, `nemotron-SEA-LION-v4.8-120b-a12b` checks), the same v5 model for advisory summaries and translations (web search for automatic refresh is built but disabled on our account) and with image input for `/check`, and the "Invent" dataset used as backup questions |
| Certificates | `reportlab` PDF with a `qrcode` QR code to the public verify page |
| Hosting | Render free web service (`render.yaml`) |

## Code map

| Folder | What is there |
|---|---|
| `app/main.py` | App setup, security headers, error translation |
| `app/routes/` | `training.py`, `tests.py`, `calls.py`, `certificates.py`, `admin.py`, `advisories.py`, `check.py`, `pages.py` |
| `app/ai/` | `llm.py` (provider routing, key rotation, fallback), `generator.py`, `validators.py`, `checker.py`, `pipeline.py`, `live_test.py` (slots, trending planning), `call_sim.py`, `advisories.py` (Scam Advisory Board), `scan.py` ("Is this a scam?" checker), `linkcheck.py` (static link and phone analysis for `/check`), `prompts.py` |
| `app/progress.py` | Per-category progress and the certificate cycle (expiry means redo) |
| `app/i18n.py`, `app/locales/` | Language cookie and text catalogs for English, Chinese, Malay, Tamil |
| `app/content/training/` | Hand-written lessons, one JSON file per category, with translations (the email lesson has 3 examples) |
| `app/templates/check.html`, `app/static/js/pages/check.js` | The public "Is this a scam?" page (result, link and phone cards, paste button, character counter, "already replied?" help) |
| `app/templates/verify.html`, `certificate.html` | Public verify page (auth layout: same sky page and frosted card as login, English only, no scripts) and the certificate page (PDF-style preview with seal, name, scores and code; share and download card) |
| `data/backup_questions*.json` | Hand-written fallback questions, 10 per category per language (SMS, Social Media, Email) |
| `data/backup_questions_adaption*.json` | 503 more fallback questions from the Adaption dataset (en 162, zh 122, ms 120, ta 99), kept only after our own checks. With the 30 hand-written questions per language, the backup bank holds en 192, zh 152, ms 150, ta 129 |
| `data/adaption/` | Import inputs and outputs: `raw.jsonl`, `progress.jsonl` (resume cache), `import_report.json` (counts, drop reasons, checker agreement) |
| `scripts/` | Seeding (admin, backup banks incl. the Adaption set, demo org via `seed_demo_org.py`), AI pool generation, `import_adaption_dataset.py` (`--fix-domains` recovers rows that had a wrong domain), spot-check sampling (`review_sample.py`), advisory refresh (`refresh_advisories.py`), `add_advisory.py` (`--discover`, `--file`, `--url`) |
| `scripts/eval_*.py`, `data/eval/` | Repeatable evaluations: `eval_check.py` (`/check` on 118 labelled messages), `eval_trending.py` (questions built from advisories), `eval_adaption_quality.py` (Adaption Custom Evals). Results are saved in `data/eval/*.json`; see `docs/EVIDENCE.md` |
| `tests/` | 874 pytest tests (API, every page rendering in `test_pages_render_all.py`, validators, trending, checker, `test_linkcheck.py`, eval scripts, dataset import, AI with fake models) and 186 `node --test` tests in `tests/js/` for page logic. `pages_smoke.test.js` runs every page script against `fake_dom.js` and `fake_api.js` |

## Learner journey

1. Register (optionally with an organisation code) and log in.
2. **Training** per category (SMS, Social Media, Email, Phone Call): lesson, examples, one hand-written question. Answering it correctly unlocks that category's test.
3. **Test** (SMS, Social Media, Email): 5 questions written live by the AI, answered one at a time with feedback after each. Pass mark 4 of 5, unlimited retakes, new questions every time.
4. **Phone test**: one live AI phone call. The learner talks or types, then decides "scam" or "real".
5. After every category is passed: a PDF **certificate** with a unique ID and a QR code. Anyone can check it at `/verify/<code>`.

Two pages work without an account: `/check` ("Is this a scam?") and `/advisories` (Scam Advisory Board). Both link to the matching lesson.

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

Measured locally with 5 keys: first question ready in 5–6 s, all 5 in 6–10 s (English, 8 Dec; not re-measured since trending slots and other languages were added).

#### Adaptive questions

Before any slot starts, `live_test.weak_flags()` lists the red flags this learner has answered wrongly before, in any category, highest miss rate first (`app/ai/flag_stats.py`, the same calculation as the admin dashboard's "most-missed red flags"). `plan_adaptive()` gives up to 2 scam slots (`ADAPTIVE_SLOTS_PER_TEST`) one weak flag each, and the recipe uses that flag instead of random ones. Advisory-based slots are planned afterwards, on the scam slots left over. A learner with no misses gets a normal test. This is plain code with no extra AI call, and the learner is not told.

#### Tests built from real advisories ("trending")

Before the slots start, and after the adaptive slots are planned, `live_test.plan_trending()` picks up to 2 of the scam slots left (`TRENDING_SLOTS_PER_TEST`) and gives each a stored advisory of the same category, published within the last 30 days (`TRENDING_MAX_AGE_DAYS`), newest first, none used twice. It reads only the database, so it needs no network.

- `generator.advisory_hint_text()` turns the advisory's English title, scam type, summary and red flags into a block of plain data. `brand_group_for()` picks a fictional brand of the matching kind (a CPF scam gets a government-style brand), and the advisory's red flags replace the random ones.
- `prompts.ADVISORY_BLOCK` tells the model to copy the trick, not the details, and marks the advisory text as data, not instructions. The usual rules still win: fictional brand, `.example` links, `+65 0000 0000`. The same code rules and the checker still run.
- The question is saved with `questions.advisory_id`. If planning fails or there is no matching advisory, the slots are normal slots.
- `app/routes/tests.py` returns the advisory (source site, date, title, link) only after the learner has answered, because showing it earlier would reveal that the message is a scam. It is shown in the attempt's language, falling back to English.
- Only scam slots can follow an advisory. Legitimate slots never do.
- `pipeline.flag_tags()` stores only red flags from the fixed list in `generator.RED_FLAGS`, so an advisory's own wording does not become a dashboard category.

### Phone call simulator

The server secretly picks a scam caller (about 60%) or a genuine one from a fixed list of scenarios. The AI plays the caller; the browser speaks its lines and listens (speech recognition in Chrome and Edge, typing everywhere). The learner gets up to 8 replies, then gives a verdict. A second model reads the transcript to judge whether personal details were given. Numbers the learner types or says are masked before they reach the AI, and the transcript lives only in server memory until the verdict.

### Adaption dataset import (offline)

`python -m scripts.import_adaption_dataset` turns an Adaption "Invent" practice-message dataset into backup questions. It never touches the database.

1. Download the dataset as JSON Lines (`data/adaption/raw.jsonl`).
2. Keep rows whose message and label fit our rules: category SMS, Social Media or Email, kind scam or legit, a brand and domain pair from our fictional list (`generator.BRANDS`), only `.example` links, no phone number except `+65 0000 0000`.
3. One AI call writes the 4 options (2 Scam, 2 Legitimate); the message itself is never rewritten.
4. The question goes through the same `validators.py` rules and the same independent checker as live questions. Only questions that pass both are kept.
5. Output: `data/backup_questions_adaption[.<lang>].json` and `data/adaption/import_report.json`. Progress is cached per row in `progress.jsonl`, so a rerun resumes. `scripts/seed_backup.py` loads the files into Postgres.

Result of the run: see `docs/EVIDENCE.md`, section 2.

### Admin dashboard

Besides attempt counts and pass rates, the admin page (`/admin`) lists the red flags learners miss most, from `questions.flag_tags` and the answers in `test_attempts` (`admin._red_flag_misses`). Phone calls have no questions, so they do not count.

### Languages

The learner picks English, Chinese, Malay or Tamil. Prompts stay in English and tell the model to write all learner-facing text in the chosen language. Non-English text goes to Adaption's SEA-LION models (built for South-East Asian languages), falling back to Groq. Brand names, `.example` links and the `Scam:` / `Legitimate:` prefixes stay in English inside the data, so the same code rules apply in every language. The certificate, verify page and admin pages stay English. Each test and each question carries its language, and a test only draws backup questions in that language. Details for contributors: `docs/I18N.md`.

### Provider routing (`app/ai/llm.py`)

All AI text goes through `llm.complete()`. Callers wrap the call in `llm.language(lang)`.

| Job | Provider and model |
|---|---|
| English questions, checker, phone caller | Groq (generator `openai/gpt-oss-120b`, checker `qwen/qwen3.8-27b`), keys rotated |
| Chinese, Malay, Tamil questions, checker, phone caller | Adaption SEA-LION (v5 writes, nemotron v4.8 checks). If Adaption fails and a Groq key exists, the call goes to Groq |
| Scam Advisory Board | Adaption SEA-LION chat for summaries and translations of official police advisories read from the police sitemap (`scripts/add_advisory.py`, background refresh). `web_search` limited to government domains is built but disabled on our account |
| "Is this a scam?" | Adaption v5 with image input (`scan.py`, own call, no Groq fallback) |

### Scam Advisory Board

`/advisories` shows the latest 12 scam advisories from official Singapore sites, explained simply in the learner's language. **Refresh:** when the page is opened and the newest alert is over 12 hours old, a background refresh starts (at most one per 12 hours; no new attempt within 30 minutes of the last, even a failed one). It first tries Adaption's Responses API with `web_search` limited to an allowlist (`police.gov.sg`, `scamshield.gov.sg`, `scamalert.sg`, `gov.sg`, `mas.gov.sg`, `csa.gov.sg`); that tool is disabled on our account, so it fails fast. It then falls back to the official police sitemap (`https://www.police.gov.sg/sitemap/sitemap.xml`, a fixed address, never user input), picks advisory pages (slug contains `advisory_on` or `police_advisory`, last 365 days, real date from the URL) not stored yet, at most 3 per run, newest first. It keeps a page only if the address has a scam word (scam, phishing, fraud and similar), the page text mentions scams, and the model confirms it is a scam warning (`is_scam_advisory`); festival or road-closure notices are skipped. Each page is read from allowlisted hosts only (redirects only within them, size caps), and SEA-LION writes the summary, red flags, what-to-do, category and zh/ms/ta translations. On the web-search path an advisory is kept only if its link is on the list and came back from the search. Stray links and phone numbers are removed from the text. English is stored first, then one translation call per language. `python -m scripts.refresh_advisories` runs it by hand. Stored advisories feed the trending questions and the scam checker.

### "Is this a scam?" checker (`/check`)

A public page where anyone pastes a message (up to 2000 characters) and/or uploads a PNG, JPEG or WebP screenshot (up to 4 MB, type checked from the file's first bytes). `POST /api/check` is limited to 6 requests a minute per IP.

1. `scan.candidate_advisories()` ranks the 40 newest stored advisories by word overlap with the message and sends the best 5 as reference.
2. One call to an Adaption vision model (`qwen-SEA-LION-v5-397b-a17b-plus`, override with `CHECK_MODEL`) returns JSON: verdict (`scam`, `legit`, `unsure`), category, 2 to 4 signs, 2 to 4 steps, an advisory link and the text it read.
3. Meanwhile `linkcheck.analyze()` reads the links and phone numbers in the text (see below), and its findings go to the model as plain facts. The reply is validated in code. A bad verdict is an error. A verdict with no signs becomes `unsure`. Links, e-mail addresses and phone numbers (except the 1799 ScamShield helpline) are removed from the text. The advisory link must be one of the 5 we sent.
4. The code applies the link rules (below). The page shows the result in the learner's language, a card for each link and phone number, the matching advisory if any, and a link to the lesson.

The model call uses `max_tokens` 6000 and `reasoning_effort` low (`scan.py`). The model reasons before it answers, and that reasoning counts toward the cap. At 1,200 tokens, genuine messages often used it all and the reply came back empty. The evaluation found this; a regression test is in `tests/test_check.py`.

#### Link and phone checks (`app/ai/linkcheck.py`)

- **Static only.** The submitted link is never fetched, opened, resolved or followed: no HTTP to it, no DNS, no redirect expansion. Everything is string analysis, so a malicious link cannot make our server connect to it.
- **Extraction.** Finds links and bare domains in the text, including obfuscated forms such as `dbs[.]com` or `hxxps://`. At most 5 links and 5 phone numbers.
- **Link findings.** Each link gets codes and a verdict. Danger: IP address, punycode, lookalike of a known domain, a known brand named on another domain, `@` in the address, or listed in an official alert. Warning: shortener, suspicious TLD, no HTTPS, many subdomains, long random name, or a brand named in the message that does not match the link. Info: a `gov.sg` or known brand domain. `unknown` means no red flag was found, not that the link is safe.
- **Phone findings.** Singapore mobile, landline or toll-free, the 1799 ScamShield line, overseas (warning) or unusual. Numbers are shown with all but the last 4 digits masked. A Singapore number does not make a message safe.
- **Defanged display.** Links are shown as `hxxps://host[.]com/path`, never as clickable links.
- **Official-alert search (built, inactive: web search is disabled on our account, so it is skipped and checks are static only).** For up to 2 unrecognised domains per check, one Adaption web search limited to official Singapore sites asks whether the domain appears in a scam alert. A result counts only if its URL is on an allowed site and its text contains the domain. Answers are cached for 6 hours. A failed search means no finding. With a screenshot, the search runs on the text the model read from the image.
- **Verdict rules (`scan.apply_link_rules`).** A danger link makes the verdict `scam`. A warning link turns `legit` into `unsure`. A known-brand link never upgrades a verdict to `legit`.
- Nothing is stored or logged.

The prompt tells the model to be cautious, to answer `unsure` on weak evidence, and never to call a message completely safe. The message and screenshot are marked as untrusted data in the prompt. **Nothing is stored or logged**: the module never writes to the database, and the error log records only the exception type.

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

- `questions.lang` is `en`, `zh`, `ms` or `ta`. A test draws only questions of its own language (`test_attempts.lang`).
- `questions.advisory_id` points to the advisory a trending question followed. It is a plain integer, not a foreign key, so old advisories can be removed. It is `NULL` for normal questions.
- `questions.flag_tags` holds the red flags of a scam question, taken from a fixed list (`[]` for a legitimate question, `NULL` for rows stored before 9 Dec). The admin dashboard uses it to show the most-missed red flags.
- `advisories.content` is `{lang: {title, scam_type, summary, red_flags, what_to_do}}`, English first. `source_url` is unique.
- Backup questions imported from the Adaption dataset are stored like the hand-written ones (`generator_model = "backup"`, status `approved`) so the live test can use them as fallback. Where they came from stays in the JSON files (`source: adaption_invent`).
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
- `/check` is public and calls an AI, so it is rate limited, accepts only text or an image of a checked type and size, treats the content as untrusted data, and removes links and phone numbers from the reply. It does not write scam text; it only judges what the person pastes.
- The trending source is returned only after the answer, with the rest of the review.
- Personal data kept: name, email, organisation and scores. The verify page shows name and organisation, never email. Call transcripts, pasted messages and screenshots are never stored.
