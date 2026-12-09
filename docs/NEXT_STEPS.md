# Next steps

What we would do after the hackathon, roughly in order.

## Before a real pilot

1. **Native-speaker review of the Chinese, Malay and Tamil text.** All translations were written by AI. The checklist is in `docs/TRANSLATION_REVIEW.md`. Extend it to the 341 imported Chinese, Malay and Tamil dataset questions, the advisory translations and the `/check` answers, and review a sample of the 162 imported English questions too (one imported question had a wrong reason, see `docs/EVIDENCE.md`).
2. **Expert review of the training lessons** against official guidance (Singapore Police Force, ScamShield, CSA).
3. **Pilot with one organisation**, such as a school, community centre or senior activity centre. Measure before/after scores at a larger scale than our hackathon testers.
4. **Move AI generation to a job queue.** Today each test runs its AI work in background threads of the web process. A queue would survive restarts and scale across servers.
5. **Measure question quality per language.** Approval rates for live generation are measured for English only. For the imported dataset, checker agreement is measured per language (56.6% to 73.6%), but not whether the answer keys are right; that needs the manual spot-check in `docs/EVIDENCE.md`.
6. **Measure the quality of trending questions.** Today we only test that the feature works. Read a sample for two things: does the question follow the real advisory's trick, and is the answer key right. Then compare approval rates of trending and normal questions.
7. **Reduce false alarms in `/check` on genuine messages.** On our 118-message set it called 7 of 26 genuine messages a scam (27%) and left 12 unsure (46%), while catching 92 of 92 scams. Try tighter prompts (for example, how to treat official domains and the usual wording of OTP or delivery notices), test again on the same set, and keep unsafe misses at 0. The set is small and AI-invented, so grow it with more genuine messages and add Chinese, Malay and Tamil messages.
8. **Run per-criterion Custom Evals** once the Adaption rate limit clears (`python -m scripts.eval_adaption_quality run` resumes). Only the overall score (8.32 / 10) exists today; per-criterion and per-language scores would show where the weak spots are.
9. **Real advisories for the trending evaluation.** The board now holds 14 real police advisories, so re-run `scripts/eval_trending.py` against them (the earlier run used 5 synthetic advisories), then have a person check the answer keys. `python -m scripts.add_advisory --discover N` adds more.
10. **Enable Adaption web search (on the stack or the account).** It is disabled on our account ("Requested tools are not available: web_search (disabled)"). The board already refreshes from the police sitemap, so enabling it now only adds other official sources (ScamShield, MAS, CSA) and turns on the per-domain official-alert lookup in `/check` (`reported_official` in `app/ai/linkcheck.py`).

## Content

- **Links category (training and test, not built):** spotting fake links, including lookalike domains, subdomain tricks, shortened links, QR codes and the "padlock means safe" myth. The `/check` page already analyses links in code (`app/ai/linkcheck.py`), which could supply the examples and the red-flag names.
- **More scam types** as new ones appear. The Scam Advisory Board already tracks current official warnings, which could suggest new lesson topics and question recipes.
- **Recover more dropped dataset rows.** The `--fix-domains` run brought the kept total from 264 to 503 of 1,185. Still dropped: 306 `checker_disagrees`, 189 `unknown_brand`, 103 `bad_json`. Adding brands could save some `unknown_brand` rows, and the `bad_json` rows could be retried. They would still have to pass the code rules and the checker.
- **Balance the imported bank.** The dataset leaned toward SMS scams (in the first 264 kept rows, English had 41 of 83 SMS scams and only 8 social media questions). We have not recounted it for the 503. Ask for more social media and legitimate examples in the next dataset run.
- **Better wrong answers:** add a checker question that rejects options describing things that aren't in the message.

## Learning

- **Adaptive questions (built 9 Dec):** up to 2 of the 3 scam questions per test already practise the learner's most-missed red flags (`docs/QUESTIONS.md`). Next: measure with the real AI whether those questions really test the targeted flag, also target learners who wrongly call genuine messages scams, and consider adapting difficulty.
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
- **Adaption Custom Evals** (run once, overall score only, see item 8 above): extend them to per-criterion and per-language scores, so we can compare models or prompts per language instead of reading samples by hand.
- **Scam checker ("Is this a scam?", built):** a per-person rate limit (today it is per IP, which a school sharing one address could hit), a "was this helpful?" button that stores no message text, **reading QR codes in screenshots** (the model reads text in an image, but a QR code's link is not decoded or analysed), and a fallback model for when Adaption is down. Links typed in the message are already analysed in code (`linkcheck.py`).
- **Refresh the dataset** on a schedule and re-run the same checks, so the backup bank follows new scam types.

## Privacy

- Data-retention settings per organisation, and a PDPA-aligned privacy notice.
- Learner account deletion on request.

## From our testers (8 Dec)
- Explain more clearly why some messages are genuine (for example OTP notices that mention the bank), asked for by our oldest tester.
- Larger message text on phones when checking links.
- Test with children under 14 and more elderly learners: our sheet did not record whether any of the three teenage testers were under 14, and only 3 of 9 testers were 50 or older.
- Re-test with elderly learners in Chinese, Malay and Tamil, now that no one has to translate for them (our 80s tester needed a friend to translate).
