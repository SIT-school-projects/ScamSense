# Decisions

The main choices we made during HackRift 2026 (7–10 Dec), why we made them, and what we gave up.

## Who we built for

**Learners: children under 14 and elderly people (decided 8 Dec).** Long, text-heavy training doesn't suit them, so test messages are short (SMS under 250 characters, social media under 400, email under 600), use everyday words, and each question tests only 1–2 red flags. **Buyers: schools, agencies and organisations** that need people trained and need a record that they were.

## Technology

| Decision | Why | Trade-off |
|---|---|---|
| Python FastAPI | The team's strongest language; quick to build a JSON API and serve pages from one app | One process does everything, including AI background work |
| Plain HTML, CSS and JavaScript, no framework | Fastest to build and debug in 3 days, no build step, works on old devices | More hand-written page code |
| Hosted Postgres (Neon) | Free hosts wipe local disk on restart, so SQLite would lose data | Needs a network database even for small data |
| Groq for English AI | Fast, free tier, and offers two different model families | Free-tier rate limits, handled by rotating 5 keys |
| Different model family for the checker | A checker from the same family tends to share the generator's blind spots | A second provider model to manage |

## How the AI is used

**Generate every test live instead of from a fixed bank (changed 8 Dec).** At first, tests drew from a pre-generated pool. We switched to writing 5 new questions the moment a learner starts. Each learner gets questions no one else has seen, so there is no answer key to memorise or share, and a retake is a real second test. Cost: about 11 AI calls per test. With 5 free-tier keys that is roughly 450 tests a day.

**Recipe first, then generate.** The code decides what each question is about (scam or legitimate, which red flags, which fictional brand) before the AI writes it. We know the right answer in advance instead of trusting the AI to tell us.

**A second AI checks the answer key.** A different model reads the question the way a learner would, without the key, and must arrive at the same answer. If it disagrees, or thinks two answers fit, or none does, the question is thrown away. In a dry run of 30 questions it agreed on 29.

**Show the official domain with every question.** Many lessons are "check the link against the real website". Without the brand's real domain on screen, that is a guess. The checker sees the same domain, so it judges the same question the learner sees.

**Four options: always 2 "Scam" and 2 "Legitimate", each with a reason.** With 3 scam and 1 legitimate option, learners can guess by counting. The fixed split forces them to judge the reasons. Code enforces it.

**Shuffle the options in code (8 Dec).** The generator put the right answer first in 69 of 69 questions. Without shuffling, "always pick A" would pass every test.

**Fall back to hand-written questions after 20 seconds (8 Dec).** If the AI is slow or keeps failing for a question, the learner should not wait. That slot takes a hand-written backup question of the same kind and language. We chose the hand-written bank over the AI pool because it has been checked by people.

**Admin "Generate live" page.** Judges and admins can run one pass and see the recipe, the question, each code rule and the checker's verdict. It shows the AI's work instead of asking people to trust it.

**Phone category as a live AI call (8 Dec).** Phone scams happen in conversation, under pressure, which a multiple-choice question can't teach. The AI plays a caller, scam or genuine; the learner talks or types and then decides. Passing needs the right verdict and, for a scam, no personal details given. To protect learners, numbers they type or say are hidden before reaching the AI, and transcripts are never stored. Accepted weakness: with one call per test and unlimited retakes, a guess passes about half the time.

**Four languages (8–9 Dec).** Singapore has four official languages, and learners should be able to train in the one they read best. Everything a learner sees is translated, including AI questions and the phone call. Non-English AI text uses Adaption's SEA-LION models, built for South-East Asian languages, with Groq as fallback. The certificate and admin pages stay English so certificates read the same everywhere. All translations are AI-written and still need native-speaker review (`docs/TRANSLATION_REVIEW.md`).

**Scam Advisory Board (9 Dec).** Learners can read current official warnings, explained simply. To avoid spreading made-up or unsafe content, the search is limited to official Singapore sites, each item links to its source, and stray links and phone numbers are removed.

## Certificates

**"Proof of completion", not proof of skill.** Retakes are unlimited, so the certificate can only honestly say the learner finished the training and passed the checks. It is labelled that way everywhere. Organisations see attempt counts and scores on the admin dashboard.

**Valid 12 months; after that, redo everything.** Scams change, so an old certificate should not count forever. Old certificates stay verifiable as EXPIRED.

**Public verify page and QR code.** Anyone can check a certificate without an account. It shows name, organisation, dates and categories, never email. Codes are random so they can't be guessed, and lookups are rate limited.

## Safety

- Every brand, link and phone number in generated content is fictional (`.example` domains, `+65 0000 0000`), so questions can't be reused as a working scam.
- No endpoint generates scam text on request. Learners never choose what is generated.
- The browser never gets a question's answer before the learner answers.
- The site never claims to make anyone scam-proof.

## Scope cuts

| Cut | Why |
|---|---|
| Links category | We built the Phone call simulator first (8 Dec) and did not reach Links before the feature freeze |
| Adaption classifier as a third checker | Not reached; Adaption was used for languages and the advisory board instead |
| Adaptive difficulty | Needs more learner data than we could collect in 3 days |
| Mobile app, SSO, payments, real SMS/email integration | Out of scope for a hackathon prototype; the website works on phones |
| Timer on tests | Kept simple: no timer |
