# Next steps

What we would do after the hackathon, roughly in order.

## Before a real pilot

1. **Native-speaker review of the Chinese, Malay and Tamil text.** All translations were written by AI. The checklist is in `docs/TRANSLATION_REVIEW.md`. Extend it to the 181 imported Chinese, Malay and Tamil dataset questions, the advisory translations and the `/check` answers, and review a sample of the 83 imported English questions too (one imported question had a wrong reason, see `docs/EVIDENCE.md`).
2. **Expert review of the training lessons** against official guidance (Singapore Police Force, ScamShield, CSA).
3. **Pilot with one organisation**, such as a school, community centre or senior activity centre. Measure before/after scores at a larger scale than our hackathon testers.
4. **Move AI generation to a job queue.** Today each test runs its AI work in background threads of the web process. A queue would survive restarts and scale across servers.
5. **Measure question quality per language.** Approval rates for live generation are measured for English only. For the imported dataset, checker agreement is measured per language (60.7% to 78.3%), but not whether the answer keys are right; that needs the manual spot-check in `docs/EVIDENCE.md`.
6. **Measure the quality of trending questions.** Today we only test that the feature works. Read a sample for two things: does the question follow the real advisory's trick, and is the answer key right. Then compare approval rates of trending and normal questions.
7. **Measure the scam checker on known messages,** and set a target for how often it may say "legit" on a real scam (it should be very rare). It stores nothing, so this needs a hand-made test set, not user data.

## Content

- **Links category (not built):** spotting fake links, including lookalike domains, subdomain tricks, shortened links, QR codes and the "padlock means safe" myth. Designed in the spec, not built.
- **More scam types** as new ones appear. The Scam Advisory Board already tracks current official warnings, which could suggest new lesson topics and question recipes.
- **Recover the dropped dataset rows.** 646 of 1,185 rows (55%) were dropped only because their brand is not in our fictional brand list. Adding brands, or mapping a row's brand to the nearest one we have, could bring many back. They would still have to pass the code rules and the checker. Another 103 rows failed JSON parsing and could be retried.
- **Balance the imported bank.** It is mostly SMS scams (English: 41 of 83) and has only 8 social media questions in English. Ask for more social media and legitimate examples in the next dataset run.
- **Better wrong answers:** add a checker question that rejects options describing things that aren't in the message.

## Learning

- **Adaptive difficulty:** give more questions on the red flags a learner keeps missing. The data is already recorded per red flag.
- **Several calls per Phone test**, so a guess no longer passes half the time.
- **Spoken lessons** for learners who find reading hard.

## Organisations

- Admin tools: reminders to learners who haven't finished, certificate expiry reminders, revoking a certificate, multiple admins per organisation.
- Single sign-on for schools and companies.
- Reports over time: is the organisation's weakest red flag improving?

## Certificates

- Digitally signed certificates that can be checked offline.
- Proctored assessment levels for organisations that need proof of skill, not just completion.

## Further AI work

- Train a small scam/legitimate classifier on Adaption as a third check on the answer key, and report how often it agrees.
- **Adaption Custom Evals** (if our plan includes them): turn our checks (answer-key rules, a rubric for the explanation) into repeatable evaluations, so we can compare models or prompts per language instead of reading samples by hand.
- **Scam checker ("Is this a scam?", built):** a per-person rate limit (today it is per IP, which a school sharing one address could hit), a "was this helpful?" button that stores no message text, reading links and QR codes in screenshots, and a fallback model for when Adaption is down.
- **Refresh the dataset** on a schedule and re-run the same checks, so the backup bank follows new scam types.

## Privacy

- Data-retention settings per organisation, and a PDPA-aligned privacy notice.
- Learner account deletion on request.
