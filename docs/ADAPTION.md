# How ScamSense uses Adaption (Best Use of Adaption)

ScamSense teaches children under 14 and elderly people in Singapore to spot scams. Adaption is used for four jobs where it helps those learners directly. Groq stays the main provider for English text. Every claim below was checked against the code; file names are given so you can check too.

## What each Adaption feature does for learners

### a) SEA-LION models write and check Chinese, Malay and Tamil
- When a learner starts a test in zh, ms or ta, the question writer, the answer checker and the phone-call scammer run on Adaption's SEA-LION models instead of Groq. Code wraps each call in `with llm.language(lang):` (`app/ai/generator.py`, `app/ai/checker.py`, `app/ai/call_sim.py`), and `app/ai/llm.py` routes non-English calls to Adaption.
- Writer: `ADAPTION_MODEL_GENERATE` (default `qwen-SEA-LION-v5-397b-a17b-plus`). Checker: `ADAPTION_MODEL_CHECK` (default `nemotron-SEA-LION-v4.8-120b-a12b`). The checker is a different model from the writer.
- If Adaption fails and a Groq key exists, the call falls back to Groq (`llm.complete`). If a slot is still empty after 20 s (35 s for Tamil), it is filled from the hand-written backup bank in the same language.
- Why it matters: learners get scam examples in their own language, with local wording.

### b) Web search for the Scam Advisory Board, official Singapore sites only
- `app/ai/advisories.py` calls Adaption's Responses API (`POST /api/v1/responses`) with the `web_search` tool. Allowed domains: `police.gov.sg`, `scamshield.gov.sg`, `scamalert.sg`, `gov.sg`, `mas.gov.sg`, `csa.gov.sg`. The search location is set to SG.
- Code-level source checks, not just prompt rules:
  - An advisory is kept only if its link is on the allowlist (`host_allowed`) **and** was really returned by the search (`real_source_urls`: search results, sources and `url_citation` annotations). The model cannot invent a source.
  - Text is cleaned: links not on the allowlist and phone numbers (8 or more digits) are removed (`clean_text`). Dates in the future are rejected.
- English is stored first. zh/ms/ta versions come from one Adaption chat call per language. The newest 12 are shown at `/advisories` and `GET /api/advisories`.
- Refresh: `python -m scripts.refresh_advisories`, or automatically in the background when someone opens the page and the newest item is over 12 hours old (30 minutes between attempts).
- The same advisories feed **tests built from real scams**: `plan_trending` in `app/ai/live_test.py` makes up to 2 scam slots per test follow an advisory of that category from the last 30 days.

### c) Vision model for the "Is this a scam?" checker
- `/check` (no login) takes pasted text and/or a PNG, JPEG or WebP screenshot up to 4 MB, and asks an Adaption vision-capable model (default `qwen-SEA-LION-v5-397b-a17b-plus`, override with `CHECK_MODEL`) for a verdict: scam, legit or unsure.
- Grounded in advisories: up to 5 stored advisories most related to the message (keyword overlap) are sent as reference. The model may point to one; the code accepts the link only if it is one of the candidates we sent (`app/ai/scan.py`).
- Safety checks in code: the message and screenshot are marked as untrusted data in the prompt; the verdict must be one of three values; a "scam" or "legit" verdict with no reasons becomes "unsure"; links, e-mail addresses and phone numbers are stripped from the answer (only the ScamShield helpline 1799 may appear); the model is told to answer "unsure" when evidence is weak.
- Privacy: the message, screenshot and result are not stored or logged (`app/routes/check.py` logs only the error class). Rate limit: 6 per minute.

### d) Adaptive Data: Invent + Localize for practice messages
- We used Adaption Adaptive Data (Invent, then Localize into Singapore Chinese, Malay and Tamil) to build a dataset of **1,185 practice rows**: 300 English, 285 Chinese, 300 Malay, 300 Tamil (`data/adaption/import_report.json`).
- `scripts/import_adaption_dataset.py` downloads it and keeps a row only if it passes our own rules and checker. **264 rows were kept (22%).**

| Language | Downloaded | Kept | Checker agreed (of those checked) |
|---|---|---|---|
| English | 300 | 83 | 83 of 106 (78.3%) |
| Chinese | 285 | 65 | 65 of 101 (64.4%) |
| Malay | 300 | 65 | 65 of 102 (63.7%) |
| Tamil | 300 | 51 | 51 of 84 (60.7%) |

Why rows were dropped (all languages, 921 total):

| Reason | Rows |
|---|---|
| `unknown_brand` (brand/domain not in our fictional brand list) | 646 |
| `checker_disagrees` (independent checker picked a different answer) | 127 |
| `bad_json` (the AI call for options returned unusable output) | 103 |
| `near_duplicate` | 22 |
| `not_a_message` | 11 |
| `brand_not_in_message` | 6 |
| `validators` (our code rules) | 4 |
| `checker_unusable` | 2 |

The import must not use real brands, so most drops are brand mismatches. Per-language drop reasons are in the report. The kept questions are written to `data/backup_questions_adaption[.<lang>].json` and loaded by `scripts/seed_backup.py` as approved backup-bank questions. They keep their provenance in the files.
- Credit use: about 120 Adaption credits (figure from the team's account; not recorded in the repo).
- The report counts 838 chat calls in total across runs (16 in the last run) for writing options and checking. These are separate from the dataset-building credits.

## Architecture sketch

```
Learner (browser, en/zh/ms/ta)
   |
FastAPI on Render  ---- Neon Postgres (questions, advisories, attempts, certificates)
   |
   |-- Test start --> generator --> validators --> checker --> question shown
   |        en: Groq                    (code rules)   en: Groq (other model)
   |        zh/ms/ta: Adaption SEA-LION                zh/ms/ta: Adaption SEA-LION (other model)
   |        slow/failed: backup bank (hand-written + Adaption-imported)
   |
   |-- Phone call test --> call_sim (AI caller + AI judge), same language routing
   |
   |-- /advisories <-- refresh job --> Adaption Responses API + web_search (6 official domains)
   |                        |--> source allowlist + "really returned" check --> translate zh/ms/ta --> DB
   |                        '--> advisory hints into up to 2 scam slots per test
   |
   '-- /check --> Adaption vision model + 5 related advisories --> validate/clean --> verdict (nothing stored)

Offline: Adaption Adaptive Data (Invent + Localize) --> scripts/import_adaption_dataset.py
         --> validators + checker --> data/backup_questions_adaption*.json --> seed_backup
```

## How to reproduce

Env vars (names only; set values in `.env` and the Render dashboard, never in the repo): `ADAPTION_API_KEY` or `ADAPTION_API_KEYS`, `ADAPTION_MODEL_GENERATE`, `ADAPTION_MODEL_CHECK`, `ADVISORY_MODEL`, optional `CHECK_MODEL`; plus the Groq set `LLM_PROVIDER`, `LLM_API_KEY`/`LLM_API_KEYS`, `LLM_MODEL_GENERATE`, `LLM_MODEL_CHECK`.

```powershell
python -m scripts.refresh_advisories                 # fills the Scam Advisory Board
python -m scripts.import_adaption_dataset            # downloads + filters the dataset (resumable; needs data/adaption/dataset_id.txt)
python -m scripts.import_adaption_dataset --skip-download   # re-filter the saved raw.jsonl only
python -m scripts.seed_backup                        # loads hand-written + Adaption rows
python -m scripts.generate_pool --category sms --lang ta --target 5 --dry-run   # try the SEA-LION writer, saves nothing
uvicorn app.main:app --reload                        # then open /advisories, /check, and start a Tamil test
```

Creating the dataset itself was done in the Adaption platform; the dataset id is in `data/adaption/dataset_id.txt`. This repo only downloads and filters it.

## What we did not do

- **No AutoScientist.** We did not fine-tune a model. A tuned model would need hosting we do not have, and we ran out of time. We chose to use hosted models and spend effort on checking their output.
- No Adaption feature is required for the app to run. Without a key, non-English text falls back to Groq, the advisory board is empty and `/check` says it is unavailable.

## Honest limitations

- Only 22% of the dataset rows passed our filters. Chinese, Malay and Tamil kept 51 to 65 questions each, so they are a supplement to the hand-written bank, not a replacement.
- The checker agrees less often in zh/ms/ta (61% to 64%) than in English (78%). Agreement is not proof of correctness; it is one extra filter. Disagreeing rows were dropped.
- Machine-written zh/ms/ta text has not been reviewed by native speakers yet (`docs/TRANSLATION_REVIEW.md`).
- The screenshot checker can be wrong. It is cautious by design ("unsure" when weak) and always shows the 1799 helpline, but it is not a replacement for official advice.
- Advisory freshness depends on what the search returns and on the 12-hour refresh. Related-advisory matching uses simple keyword overlap.
- The ~120 credit figure and the dataset creation steps happened in the Adaption platform and are not reproducible from this repo alone.
