# Next steps

What we would do after the hackathon, roughly in order.

## Before a real pilot

1. **Native-speaker review of the Chinese, Malay and Tamil text.** All translations were written by AI. The checklist is in `docs/TRANSLATION_REVIEW.md`.
2. **Expert review of the training lessons** against official guidance (Singapore Police Force, ScamShield, CSA).
3. **Pilot with one organisation**, such as a school, community centre or senior activity centre. Measure before/after scores at a larger scale than our hackathon testers.
4. **Move AI generation to a job queue.** Today each test runs its AI work in background threads of the web process. A queue would survive restarts and scale across servers.
5. **Measure question quality per language.** Approval rates and checker agreement are measured for English only.

## Content

- **Links category:** spotting fake links, including lookalike domains, subdomain tricks, shortened links, QR codes and the "padlock means safe" myth. Designed in the spec, not built.
- **More scam types** as new ones appear. The Scam Advisory Board already tracks current official warnings, which could suggest new lesson topics and question recipes.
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
- Real-time scam checking: let learners paste a message they received and get advice. This needs careful safety design, since it would analyse real messages.

## Privacy

- Data-retention settings per organisation, and a PDPA-aligned privacy notice.
- Learner account deletion on request.
