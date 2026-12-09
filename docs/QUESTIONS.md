# Question pipeline: working details

Owner: Person A (AI & Content).

`spec.md` section 8 sets the rules for the question pipeline. This file records the details we decide while building it: exact thresholds, lists, prompt changes and test results. Update this file for those details. Change `spec.md` only for things other people build against, such as JSON shapes, endpoints, tables and scope.

## Code map

| File | What it does |
|---|---|
| `app/ai/llm.py` | `complete(system, user, model)`: calls Groq via `httpx`, JSON mode, retries with backoff. With several keys in `LLM_API_KEYS` it takes the next key each call and rests a key that gets a rate-limit error (8 Dec) |
| `app/ai/prompts.py` | Generator and checker prompts. **The live prompt text lives here.** |
| `app/ai/generator.py` | Recipe lists (`BRANDS`, `SUBTYPES`, `RED_FLAGS`, `SAFE_TRAITS`, `PERSONAS`), `build_recipe()`, `generate()` |
| `app/ai/validators.py` | Code rules. `run_rules()` gives one `{rule, passed, detail}` per rule; `validate()` gives the failures only |
| `app/ai/checker.py` | `check()`: the second model picks an answer without seeing the key |
| `app/ai/live_test.py` | Live tests (8 Dec): `plan_kinds()`, `start_filling()` (one background thread per slot, retries, saves `live` questions under a row lock), `fill_from_pool()`, `fill_overdue()` |
| `app/ai/pipeline.py` | `run_pipeline()`: recipe → generate → **shuffle options** → validate → check. Returns the Generate-live trace (spec section 7). Used by `scripts/generate_pool.py` and `POST /api/admin/generate` |
| `scripts/generate_pool.py` | Runs the pipeline until a category has `--target` approved AI questions (3 scam : 2 legit). `--dry-run` saves nothing. `--workers N` runs N passes at once (8 Dec); questions made at the same time are re-checked for near-duplicates before saving |
| `scripts/review_sample.py` | Prints random pool questions with the answer key for the manual spot-check. `--all`, `--status rejected`, `--seed` |
| `tests/test_validators.py` | Tests for every validator rule |

## Models (confirmed 7 Dec)

- Generator: `openai/gpt-oss-120b`
- Checker: `qwen/qwen3.8-27b` (a different model family, as spec section 5 requires)
- `llama-3.3-70b-versatile` is not available on our Groq key.

## Audience (decided 8 Dec)

Questions are written for **children under 14 and elderly people**. So messages are short and use everyday words, and each question tests **1–2 red flags at most** (one red flag per question is fine). Example of what to avoid: an email of 730 characters whose answer names three red flags at once (WhatsApp, lookalike link, unrealistic reward). `spec.md` sections 0 and 8 were updated to match.

## Live test generation (decided 8 Dec)

Tests no longer draw 5 questions from a pre-generated pool. When a learner starts a test, the server generates the 5 questions live, and the learner sees them one at a time with feedback after each answer. `spec.md` sections 0–8, 12, 13, 15, 17 and 19 were updated; the endpoints and shapes B and C build against are in spec section 7.

| Setting | Value |
|---|---|
| Mix | 3 scam + 2 legit slots, shuffled, planned when the test starts |
| Parallel | All 5 slots generate at once in background threads; AI calls are spread across `LLM_API_KEYS` (5 keys) by `llm.py` |
| Retry | A slot whose question fails the code rules or the checker runs the pipeline again |
| Fallback | A slot with no approved question after **20 s** or **4 failed passes** takes a **backup-bank** question of the same kind, preferring ones the learner hasn't seen. AI pool questions are not a fallback (8 Dec; was 60 s, pool first) |
| Stored as | `status='live'`: kept for that attempt (grading, review, reports) but never shown to another learner or used as a fallback (decided 8 Dec) |
| Feedback | After each answer: right or wrong, the correct answer, red flags, explanation |
| Rate limit | Test start 3/min per user |
| Backup bank | `data/backup_questions.json`: 10 per category (6 scam, 4 legit), hand-written 8 Dec, all pass the validators, answers spread over A–D. Load with `python -m scripts.seed_backup` |
| AI pool | `generate_pool.py` is now only for spot-checks, evidence and the pre-test form; tests don't use it |

**Answer positions (fixed 8 Dec):** the generator put the correct answer first in every question so far (69 of 69), so a learner could pass by always picking A. `pipeline.shuffle_options()` now shuffles the 4 options in code after generation and moves `correct_index` with them; the checker sees the shuffled order. The 32 approved pool questions in the local database were shuffled the same way.

**Measured 8 Dec (local server, 5 keys, 3 SMS tests):** question 1 ready in 5–6 s, all 5 in 6–10 s.

**Cost and speed (estimate from the 8 Dec dry run):** about 93% of passes are approved, so a test needs about 5.4 passes, about 11 AI calls. Each Groq free-tier account allows 1,000 requests a day per model, so 5 keys allow roughly 450 tests a day. With 5 keys one pass takes about 6–15 s, so question 1 should appear in about 10–20 s. Measure this once it is built.

## Phone call simulator (decided 8 Dec)

The Phone category's test is one live AI phone call (`app/ai/call_sim.py`, routes in `app/routes/calls.py`, page `app/static/js/pages/call.js`). Decisions: browser voice (speech synthesis for the caller; speech recognition in Chrome/Edge, typing everywhere), the AI calls and the learner decides, required for the certificate, 1 call per test (retake until passed), passed = right verdict and no details given.

| Setting | Value |
|---|---|
| Scam share | 60% of calls are scams |
| Scam scenarios | `fake_bank_officer` (asks OTP), `safe_account`, `fake_police` (threatens arrest), `fine_gift_cards`, `remote_access` (install an app), `parcel_customs` (card details). 2 tricks each, from spec section 9 |
| Real scenarios | `card_check` (yes/no about a $25 purchase, "call the number on your card"), `delivery_time`, `plan_renewal`, `appointment` |
| Caller ID | The scenario's fictional brand, for scams too (teaches that caller ID can be faked) |
| Caller model | `LLM_MODEL_GENERATE`; 1–3 short sentences, under 45 words; JSON `{line, hang_up}` |
| Judge model | `LLM_MODEL_CHECK`; reads the masked transcript; returns gave_details, what_they_gave, red_flags, good_moves, tip (each under 8 words). If it fails: details given = a hidden number appears in the learner's lines |
| Turns | At most 8 learner replies, then the caller ends the call and the learner must decide |
| Masking | Learner text: runs of 4+ digits (spaces/dashes allowed) and 4+ spoken digits ("four eight two nine") become `[number hidden]` |
| Cleaning | Caller lines: non-`.example` links become `[link removed]`; real-looking phone numbers become `+65 0000 0000` |
| Storage | Scenario and transcript only in server memory, dropped at the verdict or after 1 hour; the attempt row keeps only kind, verdict and score |
| Rate limits | Start 3/min, replies 30/min, per learner |

**Measured 8 Dec (local, 5 keys):** call start about 1.2 s, each caller reply about 1.3–1.4 s, verdict and judge about 0.7 s. Sample calls: a `safe_account` scam pushed the safe account and asked for the account number, then let the learner go when they said they'd call the official number; a `card_check` real call asked one yes/no question and suggested calling the number on the card. The judge caught an OTP given as `[number hidden]`.

## Red-flag tags for the admin dashboard (decided 9 Dec)

The admin dashboard shows which red flags learners miss most (spec sections 6 and 7). The AI's `red_flags` text is free-form (46 different labels in 70 English scam questions, e.g. "lookalike domain", "lookalike link", "lookalike sender"), so it can't be counted. Instead each question stores `flag_tags`: 1–2 entries from the fixed list `RED_FLAGS` in `generator.py`.

| Source | Tags |
|---|---|
| AI questions (live tests, `generate_pool.py`, and, before 9 Dec, Generate live "save") | The recipe's red flags (`pipeline.flag_tags`); `[]` for legit |
| Backup bank | Hand-tagged in `data/backup_questions.json`, same tags copied to the zh, ms and ta files (a test checks they match). `python -m scripts.seed_backup` fills in tags on backup questions already in the database |
| Questions saved before 9 Dec | `NULL`, not counted |

Backup bank tags that don't fit the list well: the job-offer "starter fee" is tagged only "too-good-to-be-true reward"; the unexpected-attachment email only "lookalike domain"; "asks for card or bank details" is tagged "payment request by link" where there's a link, otherwise left out. If this matters, add flags such as "unexpected attachment" and "request for card or bank details" to `RED_FLAGS` (that also changes the generator's recipes).

## Validator thresholds (agreed 7 Dec)

These are constants at the top of `validators.py`.

| Rule | Value |
|---|---|
| Message length limits | SMS < 250, Social Media < 400, Email < 600 characters (cut 8 Dec for the audience; were 320, 600 and 1200, then briefly 200, 250 and 400). Links < 320 and Phone < 1500 are unchanged because those categories aren't built yet |
| Red flags per question | at most 2 in the question's `red_flags` list (8 Dec). The recipe picks 1–2 |
| Reason after "Scam: " / "Legitimate: " | at least 15 characters |
| Near-duplicate | `difflib` similarity ≥ 0.85 |
| Phone number | any run of 8+ digits (covers SG mobile, landline, 1800 and foreign numbers) unless all zeros, e.g. `+65 0000 0000`. Short official hotlines such as 999 and 1799 are allowed. Digits joined to letters, such as the tracking ID `SP123456789`, are not counted (8 Dec). A number labelled as a reference just before it (`Ref:`, `Case No.`, `Invoice #`, `Order number`, `account`, `ID` and similar) is not counted; `No.` alone is not enough, so `phone no. 9123 4567` is still rejected (8 Dec) |
| Link/domain | any `word.word` token must end in `.example`. Not counted (8 Dec): the name part of an email address (`m.tan` in `m.tan@bank.example`) and a written name with a title or initial (`Mr.Tan`, `M.Tan`). `t.me` is still rejected |
| Public figures' names | can't be checked in code; covered by the generator prompt and the checker |

## Recipe lists

- **Personas/tones:** formal corporate, casual friendly, urgent/alarmed, terse automated system message, overly polite.
- **Extra fictional brands** (spec section 8 says "extend freely"): social platforms Chirply (`chirply.example`) and FriendSphere (`friendsphere.example`), needed for Social Media questions.
- **Subtypes:** the SMS scam subtypes come from spec section 9. Social Media and Email slugs are named from the section 9 "Cover" lists. Legit subtypes are ours. The full list and the brand types each subtype may use are in `SUBTYPES` in `generator.py`.

## Changes to the generator prompt

Changes made on top of the spec section 8 starting prompt:

1. **7 Dec: believable distractors.** Each wrong answer should be a belief real people actually hold. It must not praise a scam sign as a safety sign. All 4 options should be similar in length.
2. **8 Dec: wrong answers must only refer to things actually in the message.** The AI follows this only some of the time (see the log below).
3. **8 Dec: currency, message type, dates.** Amounts must be in Singapore dollars. Dates give the day and month only, never a year. Each subtype now comes with a one-line description (`SUBTYPE_DESCRIPTIONS` in `generator.py`), and the prompt says the message must clearly be that type.
4. **8 Dec: SMS length and phone numbers.** The SMS length hint is now "under 280 characters" (the code limit stays at 320), because the AI miscounts and landed just over 320. The prompt now says any phone number must be written exactly as `+65 0000 0000`.
5. **8 Dec: phone rule moved to the system prompt.** Change 4 alone didn't stop the AI writing `123-456-789`, so the system prompt now says never to invent a phone number, names that example, and gives `+65 0000 0000` as the only allowed form.
6. **8 Dec: shorter and simpler, for children and elderly people.** The audience line now names children under 14 and elderly people. The length hints are SMS under 200, Social Media under 320 and Email under 480 characters, about 80% of the code limits, because the AI overshoots (first set to 160, 200 and 320, raised the same day with the limits). The message must use short sentences and everyday words and contain only the recipe's 1–2 red flags. Each option is one short sentence under 20 words. The explanation should be readable by a child or grandparent.
7. **8 Dec: fewer avoidable rejections.** Of 7 checker rejections so far, most were the generator's fault: 3 scam messages linked to the official domain (breaking the "check the domain" lesson), wrong "Scam:" options named a real red flag that was in the message (so two answers were right), and 1 wrong answer mentioned a phone number not in the message. Generator: every link must end in `.example` (with examples of what not to use); a scam's link must not be on the official domain or a subdomain of it, only a lookalike; the wrong "Scam:" option must give a false reason, never a real warning sign in the message. **Checker:** told that a link on the official domain or any subdomain belongs to the real organisation (it had rejected a legit `updates.chirply.example` link). The checker was not made more lenient otherwise.

## Test-run log

| Date | Runs | Approved | Notes |
|---|---|---|---|
| 7 Dec | 3 SMS | 1 | 1 rejected by code checks (a non-`.example` domain and a real-looking phone number); 1 rejected by the checker as ambiguous. Some distractors were obviously silly |
| 7 Dec | 3 SMS | 3 | After change 1: distractors now sound like real misconceptions. Some still describe things not in the message |
| 8 Dec | 3 SMS | 2 | After change 2: 1 rejected for a phone number. 2 approved but still contain distractors about things not in the message |
| 8 Dec | 4 SMS | 3 | After change 3: all amounts in SGD, no years in dates, every message matched its subtype. 1 rejected because the phone check mistook the tracking number `SP123456789` for a phone number |
| 8 Dec | 10 SMS (dry run) | 3 | After change 4 and the tracking-ID fix: 4 failed on Groq's rate limit (8,000 tokens per minute on the free tier), 2 still used the made-up number `123-456-789`, 1 rejected by the checker. No length failures |
| 8 Dec | 10 SMS (dry run) | 7 | After change 5 and the rate-limit fix: no rate-limit or phone failures. 1 non-`.example` link (`swiftparcel.co`), 1 message at 327 chars, 1 rejected by the checker. About 13 s per run |
| 8 Dec | 38 (target 10 per category, saved to local DB) | 26 | SMS 6/7, Social Media 10/14, Email 10/17. Pool now 10 approved per category (6 scam, 4 legit). Email lost 7 to code rules: 2 validator false positives (`m.tan` read as a domain, `2023-0456` as a phone number; fixed the same day), 3 `.co` links, `t.me`, made-up phone numbers (`12345678`, `123-456-789`). 4 checker rejections, 1 because the checker distrusted an official subdomain |
| 8 Dec | 32 (after change 6; target 10, Email stopped at 6 by choice) | 23 | 26 of the 30 earlier approved questions marked `rejected` for being too long or having 3+ red flags (`checker_agrees` stays true, so they don't count as checker rejections). New run: SMS 7/9, Social Media 9/13, Email 6/10. No failures on the new length or red-flag rules. 4 non-`.example` links (`swiftparc.el`, `horizonmobile.co`, `friendsphere-secure.com`). 3 checker rejections, 2 because the checker distrusted a link on the official domain. 4 Email generator errors in a row: Groq still refused after 5 retries; it worked again minutes later. Pool now SMS 10, Social Media 10, Email 6 (4 scam, 2 legit) |
| 8 Dec | 0 (status change only) | +6 | After raising the limits to SMS 250 / Social Media 400 / Email 600: marked 6 of the earlier rejected questions approved again (ids 2, 6, 11, 16, 22, 29). They fit the new limits and have at most 2 red flags. Id 23 also fits but stays rejected because a wrong answer mentions "Dear customer", which isn't in the message. Pool now SMS 13 (8 scam, 5 legit), Social Media 12 (6, 6), Email 7 (4, 3) |
| 8 Dec | 30 (dry run, 10 per category, 3 workers, 5 keys) | 28 | After change 7. Social Media 10/10, SMS 9/10 (1 generator error), Email 9/10 (1 checker rejection: it called a legit HR email's "Dear Employee" greeting a phishing sign). About 93% approved overall, was about 70%; checker agreed 29/30. No code-rule failures. Small sample, so recheck on the next real run |

## Adaptive questions (built 9 Dec)

First recorded as roadmap only, then approved and built the same night with plain code (no extra AI call: picking the flags is counting, so an AI would only add delay, cost and risk). `spec.md` section 2 item 16 and section 8 step 7 were updated first: the spec used to say "show more of the category the user is weakest at", but each test is already one category, so this works per red flag instead. Tests: `tests/test_adaptive.py`.

| Setting | Decision |
|---|---|
| What adapts | The red flags in scam questions only. Difficulty stays random |
| Weak flags | At test start, this learner's miss rate per red flag over all their answered scam questions with `flag_tags` (same calculation as `admin._red_flag_misses`, for one user). Flags missed at least once, highest miss rate first |
| Slots | Weak flags take up to 2 of the 3 scam slots (`config.ADAPTIVE_SLOTS_PER_TEST`), one flag per slot, most-missed first (`live_test.plan_adaptive`). Advisory-based slots (`plan_trending`) only fill the scam slots left over. A recipe with a weak flag tests only that flag |
| No history | First attempt, or no missed flags: the test is planned exactly as today |
| Learner sees | Nothing extra: the quiz adapts silently, so no new translations are needed |
| Code | `live_test.weak_flags` and `plan_adaptive`, called from `start_filling`; `generator.build_recipe` and `pipeline.run_pipeline` take a `red_flags` argument. The miss calculation moved from `admin._red_flag_misses` to `app/ai/flag_stats.py` so the dashboard and tests share it. The generator prompt, validators and checker are unchanged |
| Not covered | Misses on genuine messages (no red flags to target); backup-bank fallbacks keep their own tags; history is not reset when a certificate expires |
| Open | Not yet measured with the real AI: does a question built around a weak flag really test that flag? Same check as `scripts/eval_trending.py` |

## Open issues
- [ ] Phone lesson (`app/content/training/phone.json`) written by A from spec section 9; C to review and check against official guidance.
- [ ] Try the call page by voice in Chrome and Edge on a laptop and a phone, and by typing in Firefox/Safari. The automated tests cover the API only.
- [ ] With 1 call per test and retakes until passed, a guess passes about half the time. Accepted for now (decided 8 Dec).
- [x] Live test generation built 8 Dec (by A, with B's endpoints and C's test page changed to match spec section 7; B and C to review): `app/ai/live_test.py`, `app/routes/tests.py`, `test_attempts.kinds` column (added on startup by `init_db`), `app/static/js/pages/test.js`. Tests use a fake pipeline, never the real AI.
- [ ] Render: set all 5 keys as `LLM_API_KEYS`. Check that the free web service allows background threads during a request (it should, as one process) and that a sleeping service doesn't drop a test mid-generation.
- [x] Measure time to question 1 and to all 5 (see "Measured 8 Dec" above). Re-measure on Render.

- [ ] Distractors sometimes describe things not in the message. Proposed fix: add a checker question that rejects such questions.
- [x] The AI sometimes uses the wrong currency (RM instead of SGD). Fixed by change 3.
- [x] The message sometimes doesn't match the subtype (e.g. `requested_otp` came out as a transaction notice). Fixed by change 3.
- [x] The AI writes past dates ("15 Sep 2024"). Fixed by change 3.
- [x] The phone check rejects long tracking or reference numbers such as `SP123456789`, because it treats any 8+ digit run as a phone number. Wasteful (a good question is thrown away), not unsafe. Fixed 8 Dec: digits joined to letters no longer count.
- [x] Where `generate_pool.py` saves. It now writes to Person B's `questions` table in `db.py`.
- [x] Groq's free tier allows 8,000 tokens per minute, and the generator hits it after a few runs. The retry wait (1, 2, 4 s) is too short to recover. Fixed 8 Dec: on a rate-limit error `llm.py` waits as long as Groq asks (at most 30 s), with up to 5 tries.
- [x] The generator still writes the made-up number `123-456-789` despite change 4. Fixed by change 5 (none in the next 10 runs).
- [x] The link check read the name part of email addresses (`m.tan@...`) and names like `Mr.Tan` as domains, and the phone check read labelled reference numbers (`Ref: 2023-0456`) as phone numbers. Fixed 8 Dec in `validators.py`, with tests.
- [ ] Email and Social Media still write non-`.example` links such as `novatel.co`, `bazaarhub.co` (4 in the 8 Dec run) and made-up phone numbers (`12345678`, `123-456-789`). Rejected correctly but wastes runs. Possible fix: stronger generator prompt.
- [ ] The checker sometimes rejects a legit question because it distrusts an official subdomain, though spec section 8 allows subdomains. Wastes questions; doesn't let bad ones through.


## 9 Dec (added by the team; Nico's log above is unchanged)

- **Adaption SEA-LION routing for zh, ms and ta.** Generator, checker and phone-call caller now send Chinese, Malay and Tamil text to Adaption's SEA-LION model (`qwen-SEA-LION-v5-397b-a17b-plus`). English stays on Groq. If there is no Adaption key, or a call fails, Groq is used. Code: `app/ai/llm.py` (`language()`), used in `generator.py`, `checker.py` and `call_sim.py`. Per-language approval rates for live generation are not measured yet.
- **Adaption dataset import** (`scripts/import_adaption_dataset.py`, report in `data/adaption/import_report.json`). 1,185 rows downloaded (en 300, zh 285, ms 300, ta 300); 503 kept (en 162, zh 122, ms 120, ta 99). Each row had to fit our rules, get options written by our model, and pass the checker. Main drops: `checker_disagrees` 306, `unknown_brand` 189, `bad_json` 103, `near_duplicate` 26. A recovery run for wrong brand domains lifted the kept rows from 264 to 503. The kept rows are saved as `data/backup_questions_adaption*.json` and load into the backup bank.

| Language | Checked by our checker | Agreed | Checker agreement |
|---|---|---|---|
| en | 220 | 162 | 73.6% |
| zh | 212 | 122 | 57.5% |
| ms | 212 | 120 | 56.6% |
| ta | 175 | 99 | 56.6% |

  Agreement is lower in zh, ms and ta. Possible causes (not tested): the dataset's labels are weaker in those languages, or the checker is less reliable there. Either way, we kept only rows the checker agreed with.
- **Trending questions.** Questions can now be generated from a scam advisory (`scripts/eval_trending.py`, `tests/test_trending.py`). Eval run (`data/eval/trending_report.json`): 10 runs, 10 approved, no validation errors; a judge model said all 10 follow the advisory. Caveats: the advisories table was empty, so the 5 advisories were hand-written synthetic ones, and the judge is the same AI family as the checker (not human-verified). 10 runs is a small sample.
- **Checker eval ("Is this a scam?" page, `scripts/eval_check.py`, `data/eval/check_report.json`).** 118 AI-written fictional messages with AI-invented labels (92 scam, 26 legit), run through the checker model (SEA-LION). No errors.

| Measure | Result |
|---|---|
| Scam messages called scam | 92 of 92 (recall 100%), 0 unsafe misses |
| Legit messages called legit | 7 of 26 (26.9%) |
| Legit messages called scam (false alarms) | 7 of 26 |
| Legit messages answered "unsure" | 12 of 26 |
| Link check catch rate on scam messages with a risky link | 60% (70 such rows) |

  So the checker errs on the side of caution: no scam was missed in this set, but it often doubts genuine messages. Labels are AI-invented, so treat these numbers as an indication only.
- Open: the checker's false alarms on genuine messages (above); native-speaker review of the imported zh/ms/ta questions.
