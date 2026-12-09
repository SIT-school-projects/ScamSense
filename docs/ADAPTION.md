# How ScamSense uses Adaption (Best Use of Adaption)

ScamSense teaches children under 14 and elderly people in Singapore to spot scams. Adaption is used for the jobs below where it helps those learners directly.

**What is live:** SEA-LION for zh/ms/ta questions, checking and the phone caller; SEA-LION vision for `/check` screenshots; SEA-LION summaries and translations of official advisories found in the police sitemap (Scam Advisory Board); Adaptive Data Invent + Localize (503 kept questions); Custom Evals (8.32/10); an Invent eval set for `/check` accuracy. **Built but not live:** Adaption hosted web search (other official sources for the board, and the per-domain official lookup in `/check`), because it is disabled on our account. Groq stays the main provider for English text. Every claim below was checked against the code; file names are given so you can check too.

## What each Adaption feature does for learners

### a) SEA-LION models write and check Chinese, Malay and Tamil
- When a learner starts a test in zh, ms or ta, the question writer, the answer checker and the phone-call scammer run on Adaption's SEA-LION models instead of Groq. Code wraps each call in `with llm.language(lang):` (`app/ai/generator.py`, `app/ai/checker.py`, `app/ai/call_sim.py`), and `app/ai/llm.py` routes non-English calls to Adaption.
- Writer: `ADAPTION_MODEL_GENERATE` (default `qwen-SEA-LION-v5-397b-a17b-plus`). Checker: `ADAPTION_MODEL_CHECK` (default `nemotron-SEA-LION-v4.8-120b-a12b`). The checker is a different model from the writer.
- If Adaption fails and a Groq key exists, the call falls back to Groq (`llm.complete`). If a slot is still empty after 20 s (35 s for Tamil), it is filled from the hand-written backup bank in the same language.
- Why it matters: learners get scam examples in their own language, with local wording.

### b) Scam Advisory Board: automatic refresh from the police sitemap (SEA-LION); web search is the first choice once enabled
- **Status (9 Dec, verified with real runs):** Adaption's hosted `web_search` tool is **disabled on our Adaption account** ("Requested tools are not available: web_search (disabled)"; `code_execution`, chat, vision, Adaptive Data and Custom Evals work). The refresh tries it first, fails fast, then reads the official Singapore Police Force sitemap (`https://www.police.gov.sg/sitemap/sitemap.xml`, a fixed address, never user input). It picks advisory pages (slug contains `advisory_on` or `police_advisory`, last 365 days, real date from the URL) not stored yet, at most 3 per run (`MAX_NEW_PER_REFRESH`), newest first. It keeps a page only if the address has a scam word (scam, phishing, fraud and similar), the page text mentions scams, and the model confirms it is a scam warning (`is_scam_advisory`); festival or road-closure notices are skipped. Each official page is read (allowlisted hosts only, redirects only within them, size caps) and Adaption SEA-LION (chat, no web search) writes the plain summary, red flags, what-to-do, the category and the zh/ms/ta translations. The board holds 14 real police advisories (Mar to Dec 2026) and shows the newest 12. By hand: `python -m scripts.add_advisory --discover N`, `--file data/advisories_curated.json`, or `--url <official URL> --published YYYY-MM-DD`.
- The per-domain official-alert lookup in `/check` (`reported_official`, `app/ai/linkcheck.py`) is inactive for the same reason (it fails safely), so link checks are static only.
- **Web search (first choice once Adaption enables it):** the design below. It works without code changes once enabled and would add other official sources (ScamShield, MAS, CSA).
- `app/ai/advisories.py` calls Adaption's Responses API (`POST /api/v1/responses`) with the `web_search` tool. Allowed domains: `police.gov.sg`, `scamshield.gov.sg`, `scamalert.sg`, `gov.sg`, `mas.gov.sg`, `csa.gov.sg`. The search location is set to SG.
- Code-level source checks, not just prompt rules:
  - An advisory is kept only if its link is on the allowlist (`host_allowed`) **and** was really returned by the search (`real_source_urls`: search results, sources and `url_citation` annotations). The model cannot invent a source.
  - Text is cleaned: links not on the allowlist and phone numbers (8 or more digits) are removed (`clean_text`). Dates in the future are rejected.
- English is stored first (SEA-LION writes it from the official page in the sitemap flow). zh/ms/ta versions come from one Adaption chat call per language. The newest 12 are shown at `/advisories` and `GET /api/advisories`.
- Automatic refresh (live through the sitemap fallback): `python -m scripts.refresh_advisories`, or in the background when someone opens the page and the newest item is over 12 hours old (`STALE_AFTER`; at least 30 minutes between attempts, `RETRY_AFTER`).
- The same advisories feed **tests built from real scams**: `plan_trending` in `app/ai/live_test.py` makes up to 2 scam slots per test follow an advisory of that category from the last 30 days.

### c) Vision model for the "Is this a scam?" checker
- `/check` (no login) takes pasted text and/or a PNG, JPEG or WebP screenshot up to 4 MB, and asks an Adaption vision-capable model (default `qwen-SEA-LION-v5-397b-a17b-plus`, override with `CHECK_MODEL`) for a verdict: scam, legit or unsure.
- Grounded in advisories: up to 5 stored advisories most related to the message (keyword overlap) are sent as reference. The model may point to one; the code accepts the link only if it is one of the candidates we sent (`app/ai/scan.py`).
- Safety checks in code: the message and screenshot are marked as untrusted data in the prompt; the verdict must be one of three values; a "scam" or "legit" verdict with no reasons becomes "unsure"; links, e-mail addresses and phone numbers are stripped from the answer (only the ScamShield helpline 1799 may appear); the model is told to answer "unsure" when evidence is weak.
- Privacy: the message, screenshot and result are not stored or logged (`app/routes/check.py` logs only the error class). Rate limit: 6 per minute.

### d) Adaptive Data: Invent + Localize for practice messages
- We used Adaption Adaptive Data (Invent, then Localize into Singapore Chinese, Malay and Tamil) to build a dataset of **1,185 practice rows**: 300 English, 285 Chinese, 300 Malay, 300 Tamil (`data/adaption/import_report.json`).
- `scripts/import_adaption_dataset.py` downloads it and keeps a row only if it passes our own rules and checker. The first pass kept 264 rows (22%). Many rows were dropped only because the dataset used a wrong real-looking domain (for example novatel.com) for a fictional brand. A recovery run (`--fix-domains`) replaced those with the brand's `.example` domain and re-ran our validators and checker, with no extra Adaption credits. **After recovery 503 rows are kept (42%).**

| Language | Downloaded | Kept before | Kept after recovery | Checker agreed (of those checked) |
|---|---|---|---|---|
| English | 300 | 83 | 162 | 162 of 220 (73.6%) |
| Chinese | 285 | 65 | 122 | 122 of 212 (57.5%) |
| Malay | 300 | 65 | 120 | 120 of 212 (56.6%) |
| Tamil | 300 | 51 | 99 | 99 of 175 (56.6%) |

Why rows were dropped (all languages, 682 in total after recovery):

| Reason | Rows |
|---|---|
| `checker_disagrees` (independent checker picked a different answer) | 306 |
| `unknown_brand` (brand/domain not in our fictional brand list) | 189 |
| `bad_json` (the AI call for options returned unusable output) | 103 |
| `near_duplicate` | 26 |
| `not_a_message` | 20 |
| `validators` (our code rules) | 12 |
| `checker_unusable` | 10 |
| `brand_not_in_message` | 9 |
| `real_url_or_domain` | 7 |

The import must not use real brands. Recovery cut `unknown_brand` drops from 646 to 189, but many recovered rows were then dropped by the checker (`checker_disagrees` rose from 127 to 306). Per-language drop reasons are in the report. The 503 kept questions are written to `data/backup_questions_adaption[.<lang>].json` and loaded by `scripts/seed_backup.py` as approved backup-bank questions. They keep their provenance in the files.
- The report counts 1,742 chat calls in total across runs (904 in the recovery run) for writing options and checking. These are separate from the dataset-building credits.

### e) Custom Evals: independent quality score
- We sampled 80 questions (40 hand-written, 40 Adaption-imported; 10 per language in each group) and had Adaption Custom Evals score them on a combined 6-criterion rubric: correct answer, one clearly best option, simple language, accurate explanation, safe fictional content, natural wording.
- Result: **8.32 / 10** on our rows (`data/eval/quality_report.json`), for about 1 credit.
- Per-criterion and per-group scores are not available yet: the launch hit an Adaption rate limit. Resume with `python -m scripts.eval_adaption_quality run`. This is an AI score, not a human review.

### f) "Is this a scam?" accuracy evaluation, built with Invent
- We used Invent to make 118 labelled fictional messages (92 scam, 26 genuine), about 12 credits, and ran the `/check` logic on them with `qwen-SEA-LION-v5-397b-a17b-plus` and read-only advisory grounding (`scripts/eval_check.py`, `data/eval/check_report.json`).
- All 92 scams were caught (0 scams called legit). On the 26 genuine messages: 7 called legit (27%), 12 unsure (46%), 7 called scam (27%). The link check caught 60% of the 70 scam rows with risky links.
- The checker is deliberately cautious. Caveats: labels and messages are AI-invented, English only, and the genuine set is small.
- The evaluation found a bug: replies on genuine messages came back empty because the model's reasoning used the whole 1,200-token cap. Fixed with `max_tokens` 6000 and `reasoning_effort` low, with a regression test in `tests/test_check.py`.

### g) Trending-test evaluation
- 10 runs of advisory-based question generation (`scripts/eval_trending.py`, `data/eval/trending_report.json`): 10 approved (100%), and 10 of 10 followed the advisory's trick as judged by the check model (not a human).
- Caveat: the live advisories table was empty, so the run used 5 synthetic hand-written advisories.

### Credit summary
About 120 credits for the dataset, about 12 for the evaluation message set, about 1 for Custom Evals, plus small live usage. These figures come from the team's account and are not recorded in the repo. The domain recovery used no extra Adaption credits.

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
    |-- /advisories <-- scripts/add_advisory.py (--discover / --file / --url): official page --> SEA-LION chat --> DB
    |            <-- refresh job: web_search first (disabled), then police sitemap --> official pages --> SEA-LION chat --> DB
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
python -m scripts.add_advisory --url <official URL> --published YYYY-MM-DD   # adds one real advisory to the board
python -m scripts.refresh_advisories                 # refresh now: web search first (disabled on our account), then the police sitemap
python -m scripts.import_adaption_dataset            # downloads + filters the dataset (resumable; needs data/adaption/dataset_id.txt)
python -m scripts.import_adaption_dataset --skip-download   # re-filter the saved raw.jsonl only
python -m scripts.import_adaption_dataset --fix-domains     # recover rows with wrong brand domains
python -m scripts.eval_check run                     # "Is this a scam?" evaluation (invent / fetch / build / run)
python -m scripts.eval_trending                      # trending-test evaluation
python -m scripts.eval_adaption_quality run          # Custom Evals score (resumable)
python -m scripts.seed_backup                        # loads hand-written + Adaption rows
python -m scripts.generate_pool --category sms --lang ta --target 5 --dry-run   # try the SEA-LION writer, saves nothing
uvicorn app.main:app --reload                        # then open /advisories, /check, and start a Tamil test
```

Creating the dataset itself was done in the Adaption platform; the dataset id is in `data/adaption/dataset_id.txt`. This repo only downloads and filters it.

## What we did not do

- **No AutoScientist.** We did not fine-tune a model. A tuned model would need hosting we do not have, and we ran out of time. We chose to use hosted models and spend effort on checking their output.
- No Adaption feature is required for the app to run. Without a key, non-English text falls back to Groq, the advisory board is empty and `/check` says it is unavailable.

## Honest limitations

- Only 42% of the dataset rows passed our filters (22% before domain recovery). Chinese, Malay and Tamil kept 99 to 122 questions each, so they are a supplement to the hand-written bank, not a replacement.
- The checker agrees less often in zh/ms/ta (about 57%) than in English (74%). Agreement is not proof of correctness; it is one extra filter. Disagreeing rows were dropped.
- Machine-written zh/ms/ta text has not been reviewed by native speakers yet (`docs/TRANSLATION_REVIEW.md`).
- The screenshot checker can be wrong. It is cautious by design ("unsure" when weak) and always shows the 1799 helpline, but it is not a replacement for official advice.
- Adaption web search is disabled on our account, so the board only covers police advisories found in the sitemap (3 new per run); ScamShield, MAS and CSA are not read. The per-domain official lookup in `/check` is inactive. Related-advisory matching uses simple keyword overlap.
- The ~120 credit figure and the dataset creation steps happened in the Adaption platform and are not reproducible from this repo alone.
