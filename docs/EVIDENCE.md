# Evidence

What we have measured so far. Sections marked **TO FILL** are still to be done before submission. Their numbers must come from real testers, not estimates. Nothing here shows that ScamSense stops anyone from being scammed; it shows what we checked.

## 1. Do learners improve? (paired before/after)

**TO FILL. Not collected yet.**

Method: the same people take a separate 5-question pre-test form **before** opening ScamSense (questions and answer key in section 7, ready to paste into a Google Form). Then they complete training and the in-app test for one category. Pairing the two scores shows the change for each person.

How to fill it in:

1. Ask 8 to 15 people (ideally including a few children and older adults) to take the pre-test. Record a name or initials, so you can pair results. Do not coach them.
2. The same person then opens ScamSense, does the SMS training and passes (or retakes) the SMS test. Write down their score on the **first** attempt, out of 5, from their result page or the admin dashboard.
3. Because the pre-test and the in-app test are different questions, say so in the writeup. Do not call it a controlled study.
4. Fill the table. Average = sum of scores / number of testers. Report people who got worse too.

| Tester | Age group | Before (of 5) | After, first attempt (of 5) | Change |
|---|---|---|---|---|
| TO FILL | | | | |

Number of testers: TO FILL.
Average before: TO FILL / 5. Average after: TO FILL / 5.

Also record, if you can: how many testers said the lessons or the language were easy to follow (one yes/no question on the form).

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

| Language | Rows downloaded | Reached the checker | Checker agreed | Kept | Checker agreement |
|---|---|---|---|---|---|
| English | 300 | 106 | 83 | 83 | 78.3% |
| Chinese | 285 | 101 | 65 | 65 | 64.4% |
| Malay | 300 | 102 | 65 | 65 | 63.7% |
| Tamil | 300 | 84 | 51 | 51 | 60.7% |
| **Total** | **1,185** | | | **264 (22.3%)** | |

Why the other 921 rows were dropped:

| Reason | Rows | Meaning |
|---|---|---|
| `unknown_brand` | 646 | The row's brand and domain are not in our fictional brand list |
| `checker_disagrees` | 127 | The checker's answer differed from the dataset's label |
| `bad_json` | 103 | The AI reply could not be parsed |
| `near_duplicate` | 22 | Too similar to a message already kept |
| `not_a_message` | 11 | Not a usable message |
| `brand_not_in_message` | 6 | The brand named in the row is missing from its message |
| `validators` | 4 | Failed a code rule |
| `checker_unusable` | 2 | The checker gave no usable answer |

Per-language drop counts are in the report file.

What this does and does not show:

- The code rules and the checker removed 4 in 5 rows. The kept questions are those where two systems agree on the answer; that does not prove they are correct.
- Agreement is lower in Chinese, Malay and Tamil than in English. We do not know whether the cause is weaker labels, weaker checking in those languages, or both. A native speaker must read a sample to find out (see "Manual spot-check" below).
- The kept set leans toward SMS scams (English: 41 of 83 are SMS scams, 5 are social media scams), because the dataset did too.
- The import is resumable and its totals changed slightly between runs (an earlier log shows Malay 64 kept); the figures above are from the final report: 838 AI calls in total over all runs.
- The 264 kept questions are loaded as fallback questions (`scripts/seed_backup.py`), used only when live generation is slow.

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

**TO FILL. Not measured yet.** The feature works in tests (`tests/test_trending.py`), but we have not measured how good the questions are. How: generate 20 trending questions (start a test in a category that has a recent advisory, or use `/admin/generate`), and for each judge: does the message follow the trick of the advisory, and is the answer key right?

| Questions read | Follow the advisory's trick | Answer key right | Notes |
|---|---|---|---|
| TO FILL | | | |

## 4. "Is this a scam?" checker

**TO FILL. Not measured yet.** The page works and is tested with a fake model (`tests/test_check.py`), but we have not measured how often the real model is right. How: collect 20 or more messages whose status you know for certain (real scam examples from `scamshield.gov.sg` advisories, and genuine messages from your own phone with personal details removed), paste each into `/check`, and record the verdict. "Unsure" is not wrong, but count it separately. Do not use this table to claim accuracy beyond the sample.

| Message type | Messages | Said scam | Said legit | Said unsure |
|---|---|---|---|---|
| Known scams | TO FILL | | | |
| Known genuine | TO FILL | | | |

Remember: a verdict of "legit" on a real scam is the worst outcome. List any such cases.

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

- `.\.venv\Scripts\python.exe -m pytest -q -W ignore`: **682 passed** (local Docker Postgres).
- `npm test` (`node --test`): **64 passed**.

They cover the code rules (including the 2 Scam / 2 Legitimate split), grading, answer hiding, certificate issue and verification, the call simulator's number masking, translations (every key in all 4 languages), trending slots and source-after-answer, the scam checker (reply validation, link and phone removal, invented advisory links dropped, nothing written to the database, upload limits), the Adaption import, and the advisory board. AI calls in tests use fake models, so results do not depend on an API. These tests check behaviour, not whether the AI's content is right; that is what sections 1 to 4 are for.

## 7. Ready-to-use 5-question pre-test

Paste into a Google Form (multiple choice, one correct answer each). Use the settings "Shuffle option order" and "Required". Show the question text and the official website, exactly as below. Tell testers: "These are made-up companies. The official website of each company is given."

The questions come from `data/backup_questions.json`. They are also in the app's backup bank, so a tester may see the same question again in ScamSense; say so when you report results, or replace them with other questions from the same file.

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
