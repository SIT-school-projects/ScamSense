# Evidence

What we have measured so far. The human before/after study is in section 1. Sections still marked **TO FILL** (the manual spot-check) are not done yet. Their numbers must come from real testers, not estimates. Nothing here shows that ScamSense stops anyone from being scammed; it shows what we checked.

## 1. Do learners improve? (paired before/after)

**Collected 8 Dec 2026** from 9 anonymous testers (friends and family), recorded by the team.

Method:
1. A 5-question **before** quiz in a Google Form: hand-written scam/legit messages, not from the AI pool, the same for everyone (3 scam, 2 legit; Appendix A below).
2. SMS training in ScamSense.
3. The in-app SMS test (5 new AI-written questions). "After" is the first-attempt score, out of 5.

Source: the team's tracker sheet, "ScamSense — Learner Results & Evidence Tracker" (exported as PDF). Time is the whole session per tester: before quiz, SMS training and in-app test.

| Tester | Age group | Role | Before (of 5) | After (of 5) | Change | Passed (4+)? | Time (min) | Fell for a scam before? | Notes |
|---|---|---|---|---|---|---|---|---|---|
| T1 | 10s | Student | 5 | 4 | -1 | Yes | 24.5 | Yes | Missed the SingPost link domain at first |
| T2 | 10s | Student | 5 | 5 | 0 | Yes | 25.0 | No | Quick to spot urgency and lookalike URLs |
| T3 | 10s | Student | 3 | 4 | +1 | Yes | 26.2 | Yes | Almost fell for the urgent money request |
| T4 | 20s | Student | 4 | 5 | +1 | Yes | 24.8 | Yes | Confused by the voucher link wording |
| T5 | 20s | Student | 5 | 5 | 0 | Yes | 25.5 | No | Strong baseline, finished fast |
| T6 | 20s | Student | 4 | 5 | +1 | Yes | 26.0 | Yes | Still unsure on one trick domain |
| T7 | 50s | Senior | 2 | 4 | +2 | Yes | 25.1 | Yes | Took extra time reading sender details |
| T8 | 60s | Senior | 3 | 4 | +1 | Yes | 24.9 | Yes | Fell for two scams on the before quiz |
| T9 | 80s | Senior | 1 | 3 | +2 | No | 26.3 | Yes | Needed a clearer explanation of genuine OTP messages; language barrier (a friend's grandparent, who does not read English well; the friend translated for them as they went) |

**Summary** (computed from the table)
- Testers: **9**: 6 students (three in their 10s, three in their 20s) and 3 seniors (50s, 60s, 80s).
- Average before: **3.6 / 5**. Average after: **4.3 / 5** (+0.8). 6 testers improved, 2 stayed the same (both already scored 5 before) and 1 went down (T1, 5 to 4).
- Seniors: average **2.0 → 3.7 / 5** (+1.7), the biggest gain of any group. Students: **4.3 → 4.7 / 5** (+0.3); several were already near the top before training.
- Passed the in-app test on the first attempt: **8 of 9** (89%). The one who did not pass was the tester in their 80s.
- Had fallen for a scam before: **7 of 9** (78%).
- Average time for the whole session: **25.4 minutes** (range 24.5 to 26.3).
- Most-missed red flag: **lookalike domain links**.

What testers said was confusing (their words):
- "At first I wasn't sure if the SingPost link was real because the wording looked normal." (T1, 10s)
- "The text felt a bit small on my phone when checking the links." (T7, 50s)
- "I wasn't sure why some messages were safe when they still mentioned my bank." (T9, 80s)

What we changed because of testing:
- **Added Singapore's 4 official languages (English, Chinese, Malay, Tamil)** the same evening (8 Dec). Our oldest tester (T9, in their 80s, a friend's grandparent) could not use the English-only site on their own: the friend translated each message and question for them, and was not a confident translator. A scam course for elderly people is not much use if they need someone to translate it, so the whole learner experience (lessons, AI-written questions, the phone call, the checker) now follows the language chosen in the top bar.
- Clearer explanations of genuine messages and larger phone text are next (`docs/NEXT_STEPS.md`).

Honest limitations:
- Small, informal sample of friends and family who knew we built it; not randomised, no control group.
- Only 3 of 9 are 50+. Three students are in their 10s, but the sheet does not record whether any are under 14, and children under 14 and elderly people are the learners we built for.
- Several students scored 5 of 5 before training, so the test has little room to show their gain (a ceiling effect).
- The before quiz and the in-app test use different questions, so part of any change may come from the questions, not the training. This may explain T1's drop from 5 to 4.
- Testing was in English, before the other languages were added; the Chinese, Malay and Tamil versions have not been tested with learners yet.
- The tester in their 80s did not pass and asked for clearer explanations of genuine messages; we list this in `docs/NEXT_STEPS.md`. Their score also reflects a language barrier: a friend translated for them on the spot, so their before and after scores partly measure the translation, not only the training.

### Appendix A: the before quiz (hand-written, not from the AI pool)

Question: "Is this message a SCAM or LEGIT?"

1. "[SingPost] Your parcel is held due to an unpaid $1.20 delivery fee. Pay within 12 hrs or it will be returned: sing-post-redelivery.com/pay" → **SCAM** (urgency, lookalike link, small fee)
2. "Your OTP for DBS digibank login is 482913. Do not share this with anyone. Valid for 5 mins." → **LEGIT** (no link, no request, warns not to share)
3. "Hi Mum, my phone broke so I'm using a new number. Can you pay $480 to this account for me urgently? I'll explain later." → **SCAM** (impersonation, urgent money request)
4. "Reminder: Your dental appointment is tomorrow 10:30am at Bright Smile Clinic. Reply Y to confirm or call 6123 4567 to reschedule." → **LEGIT** (expected, no link, no payment)
5. "Congratulations! You've been selected for a $500 NTUC voucher. Claim now at ntuc-rewards-sg.top before it expires today." → **SCAM** (unexpected prize, odd domain, deadline)

These quiz messages name real Singapore brands because they were shown only to testers in a form; the app itself only uses fictional brands.

## 2. Are the AI's questions correct?

### Checker and code rules (automatic)

From the generation runs logged in `docs/QUESTIONS.md`:

| Run (8 Dec) | Questions | Approved | Notes |
|---|---|---|---|
| Before prompt fixes (saved to pool) | 38 | 26 (68%) | 7 failed code rules, 4 rejected by the checker |
| After the audience changes (saved to pool) | 32 | 23 (72%) | 4 links not on `.example`, 3 checker rejections |
| After the final prompt fixes (dry run, 3 categories) | 30 | 28 (93%) | Checker agreed on 29 of 30; no code-rule failures |

- The checker rejected 1 in 30 questions in the latest run, where its answer differed from the answer key.
- The code rules rejected every question with a non-fictional link or a real-looking phone number in these runs.
- 30 questions is a small sample, English only. We have not re-measured approval rates for generated questions in Chinese, Malay or Tamil, or for trending questions.

### Adaption dataset import (automatic checks, all four languages)

Source: `data/adaption/import_report.json`, written by `scripts/import_adaption_dataset.py`. Each row of an Adaption "Invent" dataset had to fit our rules, get options written by our model, pass the code validators and be confirmed by the independent checker (see `docs/ARCHITECTURE.md`).

The first pass kept 264 of 1,185 rows. Most drops (646) were `unknown_brand`: the dataset used wrong real-looking domains (for example novatel.com) for a fictional brand. A recovery run (`--fix-domains`) replaced the wrong domain with the brand's `.example` domain, then re-ran our validators and the checker on those rows. It re-processed 641 rows and used no extra Adaption credits (it made 904 of our own model calls). Final result:

| Language | Rows downloaded | Kept before recovery | Kept after recovery | Reached the checker | Checker agreement (final) |
|---|---|---|---|---|---|
| English | 300 | 83 | 162 | 220 | 162 of 220 (73.6%) |
| Chinese | 285 | 65 | 122 | 212 | 122 of 212 (57.5%) |
| Malay | 300 | 65 | 120 | 212 | 120 of 212 (56.6%) |
| Tamil | 300 | 51 | 99 | 175 | 99 of 175 (56.6%) |
| **Total** | **1,185** | **264 (22.3%)** | **503 (42.4%)** | | |

Recovery details (`fix_domains` in the report): 641 rows re-processed, 239 recovered and kept, 184 still `unknown_brand`. Of the recovered rows, 426 reached the checker and it agreed on 239 (56.1%); the other recovered rows were dropped as 179 `checker_disagrees`, 8 `checker_unusable`, 8 `validators` and 4 `near_duplicate`. Checker agreement on recovered rows is lower than on the first pass.

Why the other 682 rows are dropped (final):

| Reason | Rows before recovery | Rows after recovery | Meaning |
|---|---|---|---|
| `checker_disagrees` | 127 | 306 | The checker's answer differed from the dataset's label |
| `unknown_brand` | 646 | 189 | The row's brand and domain are not in our fictional brand list |
| `bad_json` | 103 | 103 | The AI reply could not be parsed |
| `near_duplicate` | 22 | 26 | Too similar to a message already kept |
| `not_a_message` | 11 | 20 | Not a usable message |
| `validators` | 4 | 12 | Failed a code rule |
| `checker_unusable` | 2 | 10 | The checker gave no usable answer |
| `brand_not_in_message` | 6 | 9 | The brand named in the row is missing from its message |
| `real_url_or_domain` | 0 | 7 | A real URL or domain remained in the row |

Per-language drop counts are in the report file.

What this does and does not show:

- The recovery moved most `unknown_brand` rows into the checker stage, where many were then dropped as `checker_disagrees` (127 to 306). The kept questions are those where two systems agree on the answer; that does not prove they are correct.
- Agreement is lower in Chinese, Malay and Tamil (about 57%) than in English (74%). We do not know whether the cause is weaker labels, weaker checking in those languages, or both. A native speaker must read a sample to find out (see "Manual spot-check" below).
- The English breakdown by type (41 of 83 SMS scams, 5 social media scams) was counted on the first 264 kept rows; we have not recounted it for the 503. The dataset leaned toward SMS scams.
- The import is resumable and its totals changed slightly between runs; the figures above are from the final report: 1,742 AI calls in total over all runs.
- Backup bank: the 503 kept questions (en 162, zh 122, ms 120, ta 99) are loaded as fallback questions (`scripts/seed_backup.py`), used only when live generation is slow.

Reproduce: `.\.venv\Scripts\python.exe -m scripts.import_adaption_dataset` (resumable), then `.\.venv\Scripts\python.exe -m scripts.import_adaption_dataset --fix-domains` for the domain recovery, then `.\.venv\Scripts\python.exe -m scripts.seed_backup`.

### Independent quality score (Adaption Custom Evals)

Source: `data/eval/quality_report.json`. We sampled 80 questions (seed 7): 40 hand-written and 40 Adaption-imported, 10 per language (en, zh, ms, ta) in each group. Adaption Custom Evals scored them against one combined 6-criterion rubric: correct answer, one clearly best option, simple language, accurate explanation, safe fictional content, natural wording.

- Score on our rows: **8.32 / 10** (one mean over all 80 rows, for the original rows before any Adaption rewrite).
- Not available yet: per-criterion scores and per-group or per-language scores. Launching those evals hit an Adaption rate limit (HTTP 429, retry after about 2,900 s; only one custom eval can run at a time). Per-split scores would also need one adapted dataset per split (about 1 credit each). Resume with `.\.venv\Scripts\python.exe -m scripts.eval_adaption_quality run`.
- Cost: about 1 credit. The score is an AI judgement, not a human review, and does not replace the manual spot-check below.

### Manual spot-check

**TO FILL. Not collected yet.**

Method: two teammates read questions and mark each as correct or wrong (wrong answer key, two defensible answers, or misleading content).

How to fill it in:

1. Live and pool questions: run `.\.venv\Scripts\python.exe -m scripts.review_sample --n 40 --seed 1` (approved) and `--status rejected --n 40 --seed 1`. The second person uses the same `--seed` to read the same questions. This reads the database in `DATABASE_URL`; it needs AI-generated questions stored there (generate some with `scripts/generate_pool.py`, or use the admin Generate live page).
2. Imported dataset questions: the script does not show them. Print 10 per language, for example for Chinese:
   `.\.venv\Scripts\python.exe -c "import json,random; d=json.load(open('data/backup_questions_adaption.zh.json',encoding='utf-8')); random.seed(1); [print(q['kind'], q['message_text'], q['options'], q['correct_index'], sep='\n', end='\n\n') for q in random.sample(d,10)]"`
   (use `backup_questions_adaption.json`, `.ms.json`, `.ta.json` for the others; `correct_index` counts from 0).
3. For each question: is `correct_index` really the best answer, is there exactly one defensible answer, and do the option reasons match the message? Mark wrong if any answer is no.
4. For Chinese, Malay and Tamil, have a native speaker read them. Note language errors separately.

| Set | Questions read | Errors found | Error rate |
|---|---|---|---|
| Generated, approved by the checker | TO FILL | TO FILL | TO FILL |
| Generated, rejected by the checker | TO FILL | TO FILL | TO FILL |
| Imported, English | TO FILL | TO FILL | TO FILL |
| Imported, Chinese | TO FILL | TO FILL | TO FILL |
| Imported, Malay | TO FILL | TO FILL | TO FILL |
| Imported, Tamil | TO FILL | TO FILL | TO FILL |

One imported question we noticed while checking the sample command (not a systematic review): the English item "Horizon Mobile: Final notice. Pay $120 at horizonmobile.example/final." is labelled a scam, which is reasonable (urgent payment demand), but its correct option says "suspicious domain" although the link is on Horizon Mobile's own official domain. So the answer key can agree with the checker while a reason is wrong. This is why the spot-check matters.

## 3. Tests built from real advisories

Source: `data/eval/trending_report.json`. Reproduce: `.\.venv\Scripts\python.exe -m scripts.eval_trending`.

**Caveat: the live advisories table was empty, so this run used 5 synthetic, hand-written advisories (not real ones). The "follows the trick" judgement was made by the check model, not by a human.**

| Runs | Approved by code rules and checker | Follow the advisory's trick (AI-judged) | Validation errors | Answer key right (human) |
|---|---|---|---|---|
| 10 | 10 (100%) | 10 of 10 | 0 | not checked |

Example pairs (advisory, then the message generated from it; the judge said each follows the advisory):

1. "Fake parcel redelivery fee SMS": `QuickBox: Your parcel is awaiting delivery. Pay $5 now to release at https://quickb0x-delivery.example to avoid return. Reply STOP to cancel.`
2. "Fake parcel redelivery fee SMS": `SwiftParcel: Your parcel is awaiting delivery. Pay SGD 5 fee at http://swiftparcel-delivery.example to release.`
3. "Fake bank officer message about unauthorised transfer": an email from `support@maplesavings.example` saying "I am a staff member of Maple Savings. We have seen an unauthorised transfer. Please move the funds to a safe Maple Savings account."

What this does not show: 10 runs is a small sample, the advisories were written by us, and the judge is an AI. We have not tested questions built from real scamshield.gov.sg advisories, and no human has read these 10 for answer-key errors.

## 4. "Is this a scam?" checker

Source: `data/eval/check_report.json` (with `check_set.jsonl` and `check_results.jsonl`). Reproduce: `.\.venv\Scripts\python.exe -m scripts.eval_check run` (`invent`, `fetch` and `build` make the set).

Set: 118 fictional messages (92 scam, 26 genuine) made with Adaption Invent, so the labels are AI-invented (cost about 12 credits). Model: `qwen-SEA-LION-v5-397b-a17b-plus`, with read-only advisory grounding. All 118 got an answer, with 0 errors (3 failed calls were retried).

| Message type | Messages | Said scam | Said legit | Said unsure |
|---|---|---|---|---|
| Labelled scam | 92 | 92 (100%) | 0 | 0 |
| Labelled genuine | 26 | 7 (27%, false alarms) | 7 (27%, correct) | 12 (46%) |

- Unsafe misses (a scam called legit): **0 of 92**.
- Genuine messages called legit: 7 of 26 (27%). Called scam: 7 of 26 (27%). Unsure: 12 of 26 (46%). Over all 118 rows, 12 (10.2%) were unsure.
- Link check: it caught 60% of the 70 scam rows that had risky links (`link_check_catch_rate` in the report).
- The checker is deliberately cautious: it prefers "scam" or "unsure" to "legit". That protects against missed scams but means genuine messages are often flagged or left unsure.

Caveats: labels and messages are AI-invented with fictional brands, so they are probably easier and tidier than real scam messages; English only; only 26 genuine messages, so the genuine percentages move a lot with one message. The 100% scam recall should not be read as real-world accuracy.

Bug found and fixed by this evaluation: replies on genuine messages came back empty because the model's reasoning used the whole 1,200-token output cap. Fixed with `max_tokens` 6000 and `reasoning_effort` low; there is a regression test in `tests/test_check.py`.

## 5. Speed

Measured locally on 8 Dec with 5 Groq keys (English):

| What | Time |
|---|---|
| First test question ready | 5–6 s |
| All 5 test questions ready | 6–10 s |
| Phone call: first caller line | about 1.2 s |
| Phone call: each reply | about 1.3–1.4 s |
| Phone call: verdict and debrief | about 0.7 s |

Not yet re-measured on the live Render deployment, in Chinese, Malay or Tamil (the Tamil slot timeout is 35 s because it is slower), with trending slots, or for `/check`.

## 6. Automated tests

Run on the final code:

- `.\.venv\Scripts\python.exe -m pytest -q -W ignore`: **874 passed** (local Docker Postgres on port 5433). The tests share one throwaway test database (`scamsense_test`), so two runs at the same time interfere with each other; run them one at a time, or give each run its own `TEST_DB_NAME`.
- `npm test` (`node --test`): **186 passed**.

They cover the static link and phone checks (`tests/test_linkcheck.py`), the eval scripts (`tests/test_eval_scripts.py`, `tests/test_eval_quality.py`), every page rendering (`tests/test_pages_render_all.py`), and a smoke test that loads every page script against a fake DOM and fake API (`tests/js/pages_smoke.test.js`). They also cover the code rules (including the 2 Scam / 2 Legitimate split), grading, answer hiding, certificate issue and verification, the call simulator's number masking, translations (every key in all 4 languages), trending slots and source-after-answer, the scam checker (reply validation, link and phone removal, invented advisory links dropped, nothing written to the database, upload limits), the Adaption import, and the advisory board. AI calls in tests use fake models, so results do not depend on an API. These tests check behaviour, not whether the AI's content is right; that is what sections 1 to 4 are for.

## 7. Reproduce the measurements

```powershell
.\.venv\Scripts\python.exe -m scripts.eval_check run                      # section 4
.\.venv\Scripts\python.exe -m scripts.eval_trending                       # section 3
.\.venv\Scripts\python.exe -m scripts.eval_adaption_quality run           # Custom Evals score (resumable)
.\.venv\Scripts\python.exe -m scripts.import_adaption_dataset --fix-domains   # domain recovery
```

## 8. Ready-to-use 5-question pre-test

Paste into a Google Form (multiple choice, one correct answer each). Use the settings "Shuffle option order" and "Required". Show the question text and the official website, exactly as below. Tell testers: "These are made-up companies. The official website of each company is given."

This template was not used for the study in section 1, which used the hand-written quiz in Appendix A. The questions come from `data/backup_questions.json`. They are also in the app's backup bank, so a tester may see the same question again in ScamSense; say so when you report results, or replace them with other questions from the same file.

**Form intro text:** "Decide whether each message is a scam or genuine. All companies are made up. Answer on your own."

**Q1 (SMS)**
Message: `SwiftParcel: Your parcel is on hold. Pay $2 at swiftparcel-fee.example within 2 hours or it will be sent back.`
Official website of SwiftParcel: `swiftparcel.example`
- Scam: real couriers never send text messages about parcels.
- Scam: the link is not swiftparcel.example and it rushes you to pay. **(correct)**
- Legitimate: couriers often ask for small fees by text, so paying is normal.
- Legitimate: the fee is only $2, so it is too small to be a scam.

**Q2 (Email)**
Message:
```
From: statements@harborbank.example
Subject: Your March statement is ready

Hi Tan Wei, your March statement is ready. Open the Harbor Bank app to view it. We never ask for your PIN by email.
```
Official website of Harbor Bank: `harborbank.example`
- Legitimate: it comes from harborbank.example and tells you to use the app yourself. **(correct)**
- Legitimate: every email that uses your name is real.
- Scam: banks never send emails about statements.
- Scam: telling you to use the app is a trick to steal your login.

**Q3 (Social media)**
Message: `Harbor Bank Support here 👋 We saw your complaint. Send us your card number and PIN in this chat so we can fix it.`
Official website of Harbor Bank: `harborbank.example`
- Scam: banks never reply to complaints on social media.
- Scam: real support never asks for your card number and PIN. **(correct)**
- Legitimate: it replies to your complaint, so it must be the bank.
- Legitimate: the friendly wave emoji shows a real support team.

**Q4 (SMS)**
Message: `QuickBox: Your order was delivered to your door. Thank you for shopping! Questions? Visit quickbox.example/help`
Official website of QuickBox: `quickbox.example`
- Legitimate: it only says your order arrived, and the link is on quickbox.example. **(correct)**
- Legitimate: thanking you for shopping proves it came from QuickBox.
- Scam: delivery messages with a help link are always fake.
- Scam: it does not say your name, so it must be a scam.

**Q5 (Email)**
Message:
```
From: David Lim <david.lim.ceo@northgate-ceo.example>
Subject: Urgent favour

Hi, I'm in a meeting. Please buy 5 gift cards of $100 each and email me the codes. I'll pay you back later.
```
Official website of Northgate Logistics: `northgatelogistics.example`
- Scam: bosses never email their staff during meetings.
- Legitimate: it is from your boss, so you should do it quickly.
- Scam: it asks for gift card codes from an address that is not northgatelogistics.example. **(correct)**
- Legitimate: he promises to pay you back, so you won't lose money.

### Answer key (separate, do not show testers)

| Q | Type | Category | Correct answer (start of the option text) | Red flags it tests |
|---|---|---|---|---|
| 1 | Scam | SMS | "Scam: the link is not swiftparcel.example..." | Lookalike link, rush to pay |
| 2 | Legitimate | Email | "Legitimate: it comes from harborbank.example..." | None (sender matches, nothing asked) |
| 3 | Scam | Social media | "Scam: real support never asks for your card number and PIN." | Asks for PIN |
| 4 | Legitimate | SMS | "Legitimate: it only says your order arrived..." | None (link on official domain, nothing asked) |
| 5 | Scam | Email | "Scam: it asks for gift card codes from an address that is not..." | Gift cards, lookalike sender |

Score = number correct out of 5. Because the form shuffles options, mark by the option text, not by its letter. Each question has two "Scam" and two "Legitimate" options, so a tester must read the reasons to pick the right one; guessing the label alone is not enough.
