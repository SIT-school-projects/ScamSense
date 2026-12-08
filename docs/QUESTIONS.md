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
| `app/ai/pipeline.py` | `run_pipeline()`: recipe → generate → validate → check. Returns the Generate-live trace (spec section 7). Used by `scripts/generate_pool.py` and `POST /api/admin/generate` |
| `scripts/generate_pool.py` | Runs the pipeline until a category has `--target` approved AI questions (3 scam : 2 legit). `--dry-run` saves nothing. `--workers N` runs N passes at once (8 Dec); questions made at the same time are re-checked for near-duplicates before saving |
| `scripts/review_sample.py` | Prints random pool questions with the answer key for the manual spot-check. `--all`, `--status rejected`, `--seed` |
| `tests/test_validators.py` | Tests for every validator rule |

## Models (confirmed 7 Dec)

- Generator: `openai/gpt-oss-120b`
- Checker: `qwen/qwen3.8-27b` (a different model family, as spec section 5 requires)
- `llama-3.3-70b-versatile` is not available on our Groq key.

## Audience (decided 8 Dec)

Questions are written for **children under 14 and elderly people**. So messages are short and use everyday words, and each question tests **1–2 red flags at most** (one red flag per question is fine). Example of what to avoid: an email of 730 characters whose answer names three red flags at once (WhatsApp, lookalike link, unrealistic reward). `spec.md` sections 0 and 8 were updated to match.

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

## Open issues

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
