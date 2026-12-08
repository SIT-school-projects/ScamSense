# Question pipeline: working details

Owner: Person A (AI & Content).

`spec.md` section 8 sets the rules for the question pipeline. This file records the details we decide while building it: exact thresholds, lists, prompt changes and test results. Update this file for those details. Change `spec.md` only for things other people build against, such as JSON shapes, endpoints, tables and scope.

## Code map

| File | What it does |
|---|---|
| `app/ai/llm.py` | `complete(system, user, model)`: calls Groq via `httpx`, JSON mode, 3 retries with backoff |
| `app/ai/prompts.py` | Generator and checker prompts. **The live prompt text lives here.** |
| `app/ai/generator.py` | Recipe lists (`BRANDS`, `SUBTYPES`, `RED_FLAGS`, `SAFE_TRAITS`, `PERSONAS`), `build_recipe()`, `generate()` |
| `app/ai/validators.py` | Code rules. `run_rules()` gives one `{rule, passed, detail}` per rule; `validate()` gives the failures only |
| `app/ai/checker.py` | `check()`: the second model picks an answer without seeing the key |
| `app/ai/pipeline.py` | `run_pipeline()`: recipe → generate → validate → check. Returns the Generate-live trace (spec section 7). Used by `scripts/generate_pool.py` and `POST /api/admin/generate` |
| `scripts/generate_pool.py` | Runs the pipeline until a category has `--target` approved AI questions (3 scam : 2 legit). `--dry-run` saves nothing |
| `tests/test_validators.py` | Tests for every validator rule |

## Models (confirmed 7 Dec)

- Generator: `openai/gpt-oss-120b`
- Checker: `qwen/qwen3.8-27b` (a different model family, as spec section 5 requires)
- `llama-3.3-70b-versatile` is not available on our Groq key.

## Validator thresholds (agreed 7 Dec)

These are constants at the top of `validators.py`.

| Rule | Value |
|---|---|
| Message length limits | SMS < 320, Email < 1200, Social Media < 600, Links < 320, Phone < 1500 characters |
| Reason after "Scam: " / "Legitimate: " | at least 15 characters |
| Near-duplicate | `difflib` similarity ≥ 0.85 |
| Phone number | any run of 8+ digits (covers SG mobile, landline, 1800 and foreign numbers) unless all zeros, e.g. `+65 0000 0000`. Short official hotlines such as 999 and 1799 are allowed. Digits joined to letters, such as the tracking ID `SP123456789`, are not counted (8 Dec) |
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

## Test-run log

| Date | Runs | Approved | Notes |
|---|---|---|---|
| 7 Dec | 3 SMS | 1 | 1 rejected by code checks (a non-`.example` domain and a real-looking phone number); 1 rejected by the checker as ambiguous. Some distractors were obviously silly |
| 7 Dec | 3 SMS | 3 | After change 1: distractors now sound like real misconceptions. Some still describe things not in the message |
| 8 Dec | 3 SMS | 2 | After change 2: 1 rejected for a phone number. 2 approved but still contain distractors about things not in the message |
| 8 Dec | 4 SMS | 3 | After change 3: all amounts in SGD, no years in dates, every message matched its subtype. 1 rejected because the phone check mistook the tracking number `SP123456789` for a phone number |
| 8 Dec | 10 SMS (dry run) | 3 | After change 4 and the tracking-ID fix: 4 failed on Groq's rate limit (8,000 tokens per minute on the free tier), 2 still used the made-up number `123-456-789`, 1 rejected by the checker. No length failures |
| 8 Dec | 10 SMS (dry run) | 7 | After change 5 and the rate-limit fix: no rate-limit or phone failures. 1 non-`.example` link (`swiftparcel.co`), 1 message at 327 chars, 1 rejected by the checker. About 13 s per run |

## Open issues

- [ ] Distractors sometimes describe things not in the message. Proposed fix: add a checker question that rejects such questions.
- [x] The AI sometimes uses the wrong currency (RM instead of SGD). Fixed by change 3.
- [x] The message sometimes doesn't match the subtype (e.g. `requested_otp` came out as a transaction notice). Fixed by change 3.
- [x] The AI writes past dates ("15 Sep 2024"). Fixed by change 3.
- [x] The phone check rejects long tracking or reference numbers such as `SP123456789`, because it treats any 8+ digit run as a phone number. Wasteful (a good question is thrown away), not unsafe. Fixed 8 Dec: digits joined to letters no longer count.
- [x] Where `generate_pool.py` saves. It now writes to Person B's `questions` table in `db.py`.
- [x] Groq's free tier allows 8,000 tokens per minute, and the generator hits it after a few runs. The retry wait (1, 2, 4 s) is too short to recover. Fixed 8 Dec: on a rate-limit error `llm.py` waits as long as Groq asks (at most 30 s), with up to 5 tries.
- [x] The generator still writes the made-up number `123-456-789` despite change 4. Fixed by change 5 (none in the next 10 runs).
