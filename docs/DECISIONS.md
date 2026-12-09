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
| Groq as the main AI provider (English) | Fast, free tier, and offers two different model families. A live test needs 5 questions in about 10 seconds, so latency matters most here | Free-tier rate limits, handled by rotating 5 keys |
| Adaption for languages, search and the dataset | SEA-LION models are built for South-East Asian languages, which the Groq models we use are not. Adaption also offers a dataset service and image input, which we use for the dataset and the scam checker, and SEA-LION summaries for the advisory board. Hosted web search is built in but disabled on our account (found 9 Dec), so the board refreshes from the official police sitemap instead (web search stays the first choice once enabled). We kept Adaption to these jobs instead of moving everything: English on Groq already met our speed target, and our Adaption credit budget is limited (about 120 credits) | Two providers to manage. If Adaption fails, non-English question generation falls back to Groq, but the scam checker and advisory board have no fallback |
| Different model family for the checker | A checker from the same family tends to share the generator's blind spots | A second provider model to manage |

## How the AI is used

**Generate every test live instead of from a fixed bank (changed 8 Dec).** At first, tests drew from a pre-generated pool. We switched to writing 5 new questions the moment a learner starts. Each learner gets questions no one else has seen, so there is no answer key to memorise or share, and a retake is a real second test. Cost: about 11 AI calls per test. With 5 free-tier keys that is roughly 450 tests a day.

**Recipe first, then generate.** The code decides what each question is about (scam or legitimate, which red flags, which fictional brand) before the AI writes it. We know the right answer in advance instead of trusting the AI to tell us.

**A second AI checks the answer key.** A different model reads the question the way a learner would, without the key, and must arrive at the same answer. If it disagrees, or thinks two answers fit, or none does, the question is thrown away. In a dry run of 30 questions it agreed on 29.

**Show the official domain with every question.** Many lessons are "check the link against the real website". Without the brand's real domain on screen, that is a guess. The checker sees the same domain, so it judges the same question the learner sees.

**Four options: always 2 "Scam" and 2 "Legitimate", each with a reason.** With 3 scam and 1 legitimate option, learners can guess by counting. The fixed split forces them to judge the reasons. Code enforces it.

**Shuffle the options in code (8 Dec).** The generator put the right answer first in 69 of 69 questions. Without shuffling, "always pick A" would pass every test.

**Fall back to hand-written questions after 20 seconds (8 Dec).** If the AI is slow or keeps failing for a question, the learner should not wait. That slot takes a hand-written backup question of the same kind and language. Tamil gets 35 seconds because its output is longer. We chose the hand-written bank over the AI pool because the team wrote and read it (the Chinese, Malay and Tamil versions are AI translations awaiting native review). The 503 imported dataset questions were later added to this bank (backup totals: en 192, zh 152, ms 150, ta 129); they passed the code rules and the checker but no person has read them yet.

**Admin "Generate live" page.** Judges and admins can run one pass and see the recipe, the question, each code rule and the checker's verdict. It shows the AI's work instead of asking people to trust it.

**Tag each scam question with its red flags, and show the most-missed ones to admins (9 Dec).** Because the code picks the red flags before the AI writes (recipe first), each scam question can be tagged for free. The admin dashboard counts, per flag, how often learners got it wrong, so an organisation sees what to teach next (for example, "lookalike domain"). Only flags from our fixed list are counted, so a trending question's own wording does not create new categories. Phone calls are not counted.

**Phone category as a live AI call (8 Dec).** Phone scams happen in conversation, under pressure, which a multiple-choice question can't teach. The AI plays a caller, scam or genuine; the learner talks or types and then decides. Passing needs the right verdict and, for a scam, no personal details given. To protect learners, numbers they type or say are hidden before reaching the AI, and transcripts are never stored. Accepted weakness: with one call per test and unlimited retakes, a guess passes about half the time.

**Four languages (8–9 Dec).** Singapore has four official languages, and learners should be able to train in the one they read best. Everything a learner sees is translated, including AI questions and the phone call. Non-English AI text uses Adaption's SEA-LION models, built for South-East Asian languages, with Groq as fallback. The certificate and admin pages stay English so certificates read the same everywhere. All translations are AI-written and still need native-speaker review (`docs/TRANSLATION_REVIEW.md`).

**Scam Advisory Board (9 Dec).** Learners can read current official warnings, explained simply. To avoid spreading made-up or unsafe content, the search is limited to official Singapore sites, each item links to its source, and stray links and phone numbers are removed. An item is kept only if its link was really returned by the search, so the model cannot invent a source. Because web search is disabled on our account, the board refreshes from the official police sitemap instead: a fixed address, allowlisted hosts only, and a scam-only filter (scam word in the address, scam text on the page, and the model confirms it is a scam warning). It holds 14 real police advisories and shows the newest 12.

**Questions adapt to the red flags a learner misses (9 Dec).** A learner who keeps missing "lookalike domain" should practise it more, not get another random mix. When a test starts, up to 2 of the 3 scam questions are built around the red flags this learner has answered wrongly before, in any category, most-missed first. We chose red flags rather than difficulty because each question is already tagged with its red flags, so this needs no new data. Picking the flags is plain counting, so it runs in code with no extra AI call; the questions are then written and checked as usual, by Adaption's SEA-LION models in Chinese, Malay and Tamil. These slots come before advisory-based ones, because a learner's own gaps matter more to them than this week's news. The learner is not told why a question was chosen, so nothing new needs translating. Cost: none extra. Not covered: misses on genuine messages, which have no red flag to target.

**Tests built from real advisories.** Scams change weekly, and a fixed question bank goes out of date. Up to 2 of the 3 scam questions in a test (those not taken by adaptive questions) now copy the trick of a stored advisory from the last 30 days, in the same category. Only the trick is copied; brand, links and numbers stay fictional, and the same code rules and checker apply. We limited it to 2 slots so most of a test stays on the basics, and to scam slots because a legitimate message has no real counterpart. Without a matching advisory, a slot is normal.

**The advisory source is shown only after the learner answers.** A real source next to the message would give away that it is a scam. After answering, the learner sees the site, date and a link, which shows "this really happened" and lets them read the official warning.

**"Is this a scam?" checker stores nothing.** People will paste real messages with names, numbers and bank details. We do not need them to run the checker or to show it works, so the module never writes to the database, and the error log holds only the exception type. The page says so. This also means we cannot measure the checker's accuracy on real use, which is a cost we accepted. The checker is cautious by design: weak evidence gives "unsure", a verdict needs reasons, and the page never says a message is completely safe. It adds a rate limit (6 a minute per IP), a size and type limit on uploads, and removes links and numbers from the reply (except the 1799 helpline). It grounds its answer in the stored advisories instead of the model's memory, and may only link to an advisory we sent it.

**Links and phone numbers in `/check` are analysed as text and never visited (9 Dec).** Anyone can paste a link, and many are scam links. Opening one from our server would let a stranger make it connect to an address they choose (server-side request forgery), could trigger a scammer's tracking or a malware download, and would show the scammer that the link was checked. So `linkcheck.py` only reads the string: lookalike and brand-on-another-domain checks, IP addresses, punycode, shorteners, risky endings, no HTTPS, and the type of phone number. Links are shown defanged (`hxxps://host[.]com`) and never as clickable links. The one network call is a search of official Singapore scam alerts about the domain, sent to Adaption, not to the link, and cached for 6 hours. Cost: we cannot see where a short link leads or whether a new domain is live, so the page says "no red flag found" rather than "safe". Code overrides the model in one direction only: a dangerous link forces "scam", a risky link stops "legit" (it becomes "unsure"), and a known-brand link never upgrades a verdict to "legit".

**The checker prefers "unsure" to a confident "legit" (9 Dec).** A scam called safe can cost someone their savings; a genuine message called unsure costs a moment of doubt. The prompt asks for caution, and a verdict needs reasons. The evaluation on 118 labelled messages shows the result: 0 of 92 scams called legit, but only 7 of 26 genuine messages called legit, 12 unsure and 7 called scam (`docs/EVIDENCE.md`). We accepted that for now and listed reducing the false alarms in `docs/NEXT_STEPS.md`.

**`reasoning_effort` low and a 6000-token cap for `/check` (9 Dec).** The model reasons before it answers, and that reasoning counts toward the output cap. With a 1,200-token cap, genuine messages (often about 2,500 tokens of reasoning) came back with an empty answer. Raising the cap to 6000 fixed the empty replies; `low` reasoning keeps the reply fast and leaves room for the JSON. Trade-off: less reasoning may lower accuracy on tricky messages, which the evaluation did not test separately.

**The verify page shares the login look but stays English and script-free (9 Dec).** People reach it by scanning the QR code on a certificate, often on a phone and without an account. It now uses the same sky page and frosted card as the login page, with a status icon, a details grid and category chips, so it looks like part of the product. It stays English so a certificate reads the same everywhere, and it has no scripts and no language picker so it works without JavaScript and cannot leak anything (it shows name and organisation, never email).

**The Adaption dataset goes through our own checks.** We cannot trust any dataset's answer key without looking, and a wrong key teaches the wrong thing. So each row has to fit our rules (fictional brand with its domain, `.example` links, no real phone numbers), get options written by our model, pass the code validators and be confirmed by the independent checker. Of 1,185 rows, 264 passed the first time (22%). Most drops were a wrong real-looking domain for a fictional brand, so a recovery run (`--fix-domains`) swapped in the brand's `.example` domain and re-ran the same checks, which brought the total to 503 (42%). We prefer a small bank we can stand behind to a large one we cannot. The results are in `docs/EVIDENCE.md`.

**Imported questions are fallback questions only.** They join the hand-written backup bank, which fills a slot when the live AI is slow. They are not shown as new live questions, and live generation still runs first.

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
| Links category (training and test) | We built the Phone call simulator first (8 Dec) and did not reach it before the feature freeze. The `/check` page does analyse links, but there is no lesson or test on them |
| Adaption classifier as a third checker | Not reached; Adaption was used for languages, the advisory board, the scam checker and the dataset instead |
| Storing checked messages to improve the scam checker | Deliberate: privacy first (see above) |
| Reading QR codes in screenshots | `/check` reads text in an image but does not decode QR codes |
| Native-speaker review of translations and imported questions | Not done in 3 days; listed in `docs/NEXT_STEPS.md` |
| Adaptive difficulty (easy/medium/hard) | Needs more learner data than we could collect in 3 days. Adaptive red flags were built instead (see above) |
| Mobile app, SSO, payments, real SMS/email integration | Out of scope for a hackathon prototype; the website works on phones (mobile layout and a quiz loader were added on 9 Dec) |
| Timer on tests | Kept simple: no timer |

## Why four languages
We added English, Chinese, Malay and Tamil (Singapore's official languages) because of our testing on 8 Dec. Our oldest tester, a friend's grandparent in their 80s, could not use the English-only site alone: the friend had to translate every message on the spot, and not well. Elderly people are one of the two groups we built for, so the course has to work in the language they read. Everything a learner sees follows their choice. The certificate PDF, verify page and admin pages stay English so anyone can check a certificate.
