# Evidence

What we have measured so far. Sections marked **Not collected yet** are still to be done before submission. Their numbers must come from real testers, not estimates.

## 1. Do learners improve? (paired before/after)

**Not collected yet.**

Method: the same people take a separate 5-question pre-test form (5 approved questions) **before** opening ScamSense. Then they complete training and the in-app test. Pairing the two scores shows the change for each person.

| Tester | Before (of 5) | After (of 5) | Change |
|---|---|---|---|
| | | | |

Number of testers: _
Average before: _ / 5. Average after: _ / 5.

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
- 30 questions is a small sample. Re-measure on the next full run.

### Manual spot-check

**Not collected yet.**

Method: two teammates read 30–50 random questions with `python -m scripts.review_sample` and mark each as correct or wrong (wrong answer key, two defensible answers, or misleading content). Run it on questions approved by the checker and on questions it rejected, to show what the checker catches.

| Set | Questions read | Errors found | Error rate |
|---|---|---|---|
| Approved by the checker | | | |
| Rejected by the checker | | | |

## 3. Speed

Measured locally on 8 Dec with 5 Groq keys:

| What | Time |
|---|---|
| First test question ready | 5–6 s |
| All 5 test questions ready | 6–10 s |
| Phone call: first caller line | about 1.2 s |
| Phone call: each reply | about 1.3–1.4 s |
| Phone call: verdict and debrief | about 0.7 s |

Not yet re-measured on the live Render deployment.

## 4. Automated tests

577 backend tests (pytest) and the page-logic tests (`node --test`) pass. They cover the code rules (including the 2 Scam / 2 Legitimate split), grading, answer hiding, certificate issue and verification, the call simulator's number masking, and translations. AI calls in tests use fake models, so results do not depend on an API.
