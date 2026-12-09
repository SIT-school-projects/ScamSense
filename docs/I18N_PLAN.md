# Multi-language plan (en, zh, ms, ta)

## Status (current, 9 Dec)

Built as planned: `lang` cookie, 4 locale catalogs split into area files, translated training lessons, per-language backup banks, translated server errors, language-tagged questions and attempts, the language selector. The original plan below is unchanged.

What changed from the plan:
- **AI provider for zh, ms, ta:** these languages now go to Adaption's SEA-LION model (`qwen-SEA-LION-v5-397b-a17b-plus`) for the generator, checker and phone-call caller, with Groq as the fallback. English stays on Groq. Routing is in `app/ai/llm.py`.
- **More locale areas:** besides `pages`, `quiz`, `call`, `errors`, `redesign`, there are now `check`, `trending` and `advisories` (every language has the same keys per file).
- **Backup banks:** each language has 30 hand-written questions plus an Adaption-imported bank (`data/backup_questions_adaption*.json`: en 162, zh 122, ms 120, ta 99). The import report is `data/adaption/import_report.json`.
- **English only (unchanged):** certificate PDF, verify page and admin pages.
- **Tests added:** a static check that scripts import the i18n helpers they use, a page-by-language render test and JS page smoke tests.
- **Still open:** native-speaker review of all zh/ms/ta text (`docs/TRANSLATION_REVIEW.md`); per-language approval rates for live generation are not measured.

Status: IMPLEMENTED (draft translations). Learner-facing text, training lessons, AI test questions, the phone-call simulator, the backup bank and server errors follow the "lang" cookie. English only by decision: certificate PDF, verify page, admin pages. All zh/ms/ta text is AI-written and still needs native-speaker review before launch (the agents' term lists to check are in the commit history). Still to do: update `spec.md` section 2, run `python -m scripts.seed_backup` on each database to load the translated backup bank, and measure per-language AI approval rates with `generate_pool --lang <x> --dry-run`.

## Decisions (from the team)
| # | Decision |
|---|---|
| Languages | The 4 Singapore official languages: English (`en`), Simplified Chinese (`zh`), Malay (`ms`), Tamil (`ta`) |
| Scope | Everything: UI, training lessons, AI-generated test questions, AI phone-call simulator, backup bank |
| Option prefixes | "Scam:" / "Legitimate:" stay as structured data. Only the displayed label is translated |
| Certificate | PDF stays English only. The public `/verify` page also stays English (assumption, see Open items) |
| Selector | Language selector in the top bar, built LAST |
| Priority | Core feature: all of the above must be done |

## Design

### 1. Language resolution
Order: `lang` cookie, then `User.lang`, then `Accept-Language`, then `en`. Always checked against `SUPPORTED_LANGS`.
- New `app/i18n.py`: `SUPPORTED_LANGS`, `LANG_NAMES`, `parse_accept_language()` (q-values, `zh-CN`/`zh-Hans`/`zh-TW` all map to `zh`, never raises), `lang_of(request)`, `translate(lang, key, **vars)` (fallback chain: selected, then `en`, then the key itself; `{name}` placeholders; `.one`/`.other` plural keys).
- Model on the existing theme cookie (`pages.py` `theme_of`, `main.js`, `lib/theme.js`). Difference: changing language reloads the page, because text is server-rendered.
- `User.lang` column (`String(5)`, default `en`) added with `ALTER TABLE users ADD COLUMN IF NOT EXISTS lang VARCHAR(5) NOT NULL DEFAULT 'en'` in `init_db`. `PUT /api/me/lang` sets cookie and column.
- `<html lang="{{ lang }}">` in `base.html` (replaces the hardcoded `en`).

### 2. UI strings (about 130 template strings, about 340 JS strings)
- Format: flat JSON catalogs `app/locales/{en,zh,ms,ta}.json`, dotted keys, `{name}` placeholders, `.one`/`.other` plurals. No gettext/Babel (no build step, same catalog needed in the browser).
- Server: Jinja global `t` bound per request. Client: catalog inlined as `<script type="application/json" id="i18n">` (same pattern as `#category-names`), only `client.*` keys. This satisfies the static test (no non-`/static/` script src).
- Client: `app/static/js/lib/i18n.js` (pure, Node-testable): `t`, `plural`, `setCatalog`, `formatDate` via `Intl.DateTimeFormat`. All DOM insertion stays `textContent`/`el()` (static test bans `innerHTML`).
- Whole-sentence templates only, no string concatenation (word order differs). Examples to fix: `result.js:153`, `training.js:35`, `call.js:140`, `admin.js:121,132`.
- `CATEGORY_NAMES` and `THEMES` labels move into the catalog. `date_dmy` and `toLocaleDateString("en-GB")` use the active language. `lib/validate.js` `MESSAGES` become keys.
- Speech (`call.js:32,187`): map `en-SG`, `zh-CN`, `ms-MY`, `ta-IN`. Tamil voices are often missing, so keep the text-only fallback.

### 3. Server errors
Add a stable `code` next to `detail` through a small `api_error()` helper (about 47 sites, about 38 distinct strings). `errorText` looks up `code` in the client catalog and falls back to `detail`. Existing tests that check status codes keep working. Non-JS pages (`/verify`, 404) use server-side Jinja `t`. The `tests.py:157` f-string needs a param. Admin API errors can stay English.

### 4. Training content
`app/content/training/{lang}/{category}.json` (move the current files to `en/`). `training.py` picks the file by language, falls back to `en`, and the `lru_cache` key becomes `(category, lang)`. `tests/helpers.py` reads `TRAINING_DIR/{category}.json` and must be updated. Parity rule: same option count and same `correct_index` as `en`.

### 5. AI questions in the learner's language
- `TestAttempt.lang` and `Question.lang` (`VARCHAR(8) NOT NULL DEFAULT 'en'`) with `ALTER ... IF NOT EXISTS` plus an index on `(lang, category, kind, status)`.
- Flow: `start` takes an optional body `lang` (validated, else `User.lang`, else `en`) and stores it on the attempt, so switching the UI mid-test changes nothing. Then `live_test._fill_slot` reads `attempt.lang`, `run_pipeline(lang=...)`, `recipe["lang"]`, `generator`, `validators`, `checker`, `_save_live`.
- Prompts stay in English and add "Write ALL learner-facing text in {language}". Specify the register: Singapore Simplified Chinese, Singapore Malay (not Indonesian), simple spoken Tamil. Localise currency and date examples. Brands and `.example` domains stay Latin.
- Options: the model returns `[{verdict, reason}]`. `generate()` converts them to the stored string form `"Scam: <reason>"` / `"Legitimate: <reason>"`, so the stored `list[str]` shape and old rows are unchanged. Add `validators.parse_option()`. Display labels come from the catalog (`localize_option`), used in `tests._public` and the review, and in `training.js:46`.
- Per-language `LANG_PROFILE` in validators and prompts: max message length and "words" limits (use characters for `zh`), `MIN_REASON_CHARS`, reference-label words (编号, no. rujukan, Tamil equivalent), duplicate check (character 3-gram Jaccard for `zh`, retuned threshold), slot timeout (Tamil is slower than the current 20 s).
- Same-language `existing_texts` for the duplicate check (`admin.py:152`, `generate_pool.py:74`).

### 6. Security fixes required for non-English (do first, they also protect English)
- `validators.py:33` `_DOMAIN_RE`: `\w` lookarounds treat CJK and Tamil letters as word characters, so a real link glued to Chinese text is not detected. Use ASCII-only classes. The same regex drives `call_sim.clean_line`, so scam caller lines could carry real links.
- `call_sim.mask_numbers` only knows English digit words. Add Chinese (一二三…零〇幺), Malay (kosong, satu, dua…) and Tamil digit words, and handle CJK digit runs that have no separators. Otherwise a spoken OTP reaches the LLM and the privacy claim breaks.

### 7. Phone-call simulator
`lang` in `start_call`, stored on the attempt and in the in-memory call. `caller_line` and `judge` prompts add the language instruction and per-language word limits (`call_sim.py:60,93`). The "say digits as words" example (`:62`) is localised. `HIDDEN` stays internal, with a localised display. `calls.py` summaries move to codes plus catalog text. The `or "Hello?"` and judge fallbacks (`:191`, `:210`) are localised.

### 8. Fallback and backup banks
- `data/backup_questions.{zh,ms,ta}.json`, same shape as the English file, each item has a `source_key` (hash of the English message).
- `scripts/translate_backup.py`: the model translates only message, reasons, red flags and explanation. Brand, domain, amounts, option order, prefixes and `correct_index` are copied from the English item. Then run the language-aware validators and the checker in the target language, requiring `best_index == correct_index`.
- Rows load with `status="pending"` and become `approved` only after native review. `seed_backup.py` loads all files and includes `lang` in the dedupe key.
- `_fallback_filter`, `pool_has_enough`, `fill_from_pool` and `generate_pool.py` filter by `lang`.
- If a language bank is empty or unreviewed: that language shows a clear "AI test unavailable in this language" message (503) or falls back to English with a visible notice. Never silently.

### 9. Fonts and layout
No CDN fonts (static test). Extend the `--font` stack with `"Microsoft YaHei", "PingFang SC", "Noto Sans SC", "Noto Sans Tamil", "Nirmala UI"`, or set it per `html[lang]`. Tamil needs `line-height` about 1.6. Review `nowrap`/ellipsis spots (`.browser__tab-title`, `.browser__path`, option tags, `style.css` L139, 348, 473, 651, 1197-1204) and the 80-char cut in `test.js:51` for Malay and Tamil (30 to 50% longer than English).

### 10. Translation production (content)
Pipeline: freeze the English source and a glossary (ScamShield, SingPost, PayNow, SPF, Ah Long, official numbers/URLs stay unchanged). Translate with two engines (Google Cloud Translation and SEA-LION or Gemini; both free at this volume). Back-translate with a different model and flag drift in numbers, negations ("never share your OTP") and the Scam/Legit label. Anything flagged goes to human review.
- UI strings: ship on machine output after the checks above, with the reviewers' names logged.
- Training lessons and the backup bank: native-speaker review required (SIT classmates, one Google Sheet per language: English, translation, OK/fix, note, about 15 minutes each). Record reviewers in `docs/EVIDENCE.md`.
- A language without a reviewer by the freeze stays hidden from the selector.

### 11. Adaption angle (optional, for Best Use of Adaption; core flow never depends on it)
Use Adaption's `localize` endpoint (`SG` + `zh`/`ms`/`ta`, with `MY`+`ms` and `IN`+`ta` as controls) on the roughly 40-60 seed scam/legit messages. Run `estimate=true` first. Compare against plain `translate` and Google NMT, have native reviewers score each output, and report the pass and edit rates. Publish the reviewed multilingual set. Unverified: the `SG` pairs, the credit cost, whether the $1,250 credits cover it, and Tamil/Malay quality. Ask at the 8 Dec workshop.

## Build order (each phase ends with `pytest` and `npm test` green)
| Phase | Work | Parallel agents |
|---|---|---|
| 0 | Verify before committing: Tamil/Malay quality of Groq models (10 sample strings), Adaption `localize` pairs and cost, DeepL not needed | research |
| 1 | Security fixes (section 6) with tests, English-safe | backend |
| 2 | `app/i18n.py`, `User.lang` migration, `lang_of`, Accept-Language parser, catalog parity tests, `lib/i18n.js` + tests | backend + frontend |
| 3 | Convert templates and JS to `t()` (`en.json` first, tests stay green), error codes | frontend (split by file group), backend |
| 4 | AI pipeline `lang` plumbing, structured options, `LANG_PROFILE`, call simulator, DB `lang` columns | backend (AI) |
| 5 | Translation pipeline, produce `zh`/`ms`/`ta` catalogs, training files, backup banks (status `pending`) | content |
| 6 | Native review, promote reviewed rows, per-language `generate_pool --dry-run` approval-rate check | humans |
| 7 | Fonts and layout pass in all 4 languages | frontend |
| 8 | Language selector in the top bar (on hold until all above work) | frontend |
| 9 | Update `spec.md`, `docs/DECISIONS.md`, `docs/EVIDENCE.md`, README | docs |

## Tests to add
Catalog key and placeholder parity across languages; every `t("…")` key used in templates and JS exists in `en`; language resolution matrix (cookie, user, header, default, invalid); Accept-Language parsing including a never-raises property test; training JSON shape and `correct_index` parity per language; `GET /api/training/{cat}` per language; `init_db` adds the new columns; `start` with `lang` stores it, defaults to `en`, rejects invalid (422); fallback and the 503 check are filtered by `lang`; option label localisation; validators per language (fixtures, length, reference labels, duplicate check, CJK-adjacent links); `mask_numbers` for zh/ms/ta; call prompts contain the language instruction; JS `errorText` with a code and with a missing key.

Existing tests that need changes: `test_pages.py` (`<html lang>` assertion at L310), `tests/js/api.test.js` (English fallbacks, L7-29), `tests/js/theme.test.js:23`, `test_frontend_static.py` (overclaiming-word regex is English only, add per-language terms; `timer` word ban in `test.html`/`test.js`), `tests/helpers.py` (training path), `conftest.py` `questions` fixture (add `lang`).

## Risks
- Tamil (and to a lesser degree Malay) generation quality and checker agreement on the current Groq models. Measure approval rate per language before launch. Consider English-first then translate-and-recheck for Tamil (one extra call per question).
- Latency and rate limits: Tamil output is longer. 10 or more AI calls per test across 5 keys, up to 40 with retries. Tune per-language timeouts.
- Distractors that translate into something ambiguous. The checker is the only guard, so native review of the backup bank matters.
- Mistranslated safety advice is a harm, not a cosmetic bug. The review step is not optional for training and backup content.

## Open items (assumptions made, change if wrong)
1. `/verify` page stays English, same as the certificate. If you want it translated, it is a small server-side Jinja change.
2. Admin pages: UI translated in phase 3 for consistency, admin API error messages stay English.
3. Translated questions are not linked to their English originals for the "seen" tracking (`translation_of` column skipped unless wanted).
