# ScamSense: feature list

ScamSense teaches people to spot scams, tests them with messages the AI writes fresh for every test, and gives a verifiable certificate as proof of completion. It is built for children under 14 and elderly people in Singapore, and for the schools and organisations that train them.

## For learners

### Accounts
- Register with name, email and password, plus an optional organisation code from a school or employer.
- Log in and log out. Sessions last 7 days.
- Show/hide password button on the login and register forms.

### Dashboard
- A progress summary: training done, tests passed, attempts, and certificate status.
- Training and Testing tabs, with one card per category.
- Progress bar and best score per category.
- Links to scam alerts and "Is this a scam?".

### Training (4 categories: SMS, Social Media, Email, Phone Call)
- A hand-written lesson for each category, shown inside a realistic app mock-up: a phone messaging app, a social media DM, an email inbox, or a phone call.
- Worked examples of scam and real messages, each explaining why.
- One practice question. The category is marked complete when it is answered correctly, and retries are allowed.
- Completing the training unlocks that category's test.

### AI-written tests (SMS, Social Media, Email)
- Every test has 5 new questions written live by AI the moment the learner starts it: 3 scams and 2 real messages, shuffled.
- Every question is checked before it is shown:
  - code rules: fictional brands only, `.example` links only, no real phone numbers, and the 4 answers split 2 "Scam" and 2 "Legitimate"
  - a second AI that answers without seeing the answer key and must agree with it
- Each question shows the brand's official domain, so links can be compared fairly.
- One question at a time. After each answer the learner sees whether it was right, the correct answer, the red flags and the explanation.
- **Adaptive questions:** up to 2 of the 3 scam questions practise the red flags this learner has missed most often in earlier tests (any category), most-missed first. It is plain code with no extra AI call, and the learner is not told. A learner with no misses gets a normal test.
- **Tests built from real scams:** up to 2 of the scam questions left after the adaptive ones follow a recent official Singapore advisory, using the same trick with a fictional brand. After answering, the learner sees "Based on a real scam reported on <date>" with a link to the source.
- Pass mark is 4 out of 5. Retakes are unlimited, and every attempt gets new questions.
- No time limit.
- If the AI is slow, a backup bank of 623 checked questions fills in, in the test's language (English 192, Chinese 152, Malay 150, Tamil 129).
- A "Report this question" button. A question is hidden once 3 learners report it.

### Phone call test (Phone Call category)
- One live AI phone call. The caller may be a scammer or a real caller.
- The call screen looks like a phone call, with a ringtone before it connects. The browser speaks the caller's lines. The learner talks (speech recognition in Chrome or Edge) or types, up to 8 replies.
- The learner hangs up and decides: scam or real.
- To pass, the verdict must be right and no details may be given away during a scam call. A second AI judges this.
- Afterwards: a review of the red flags, the good moves, what was given away, and a tip.
- Safety:
  - numbers the learner types or says are hidden before they reach the AI, including spoken digits in Chinese, Malay and Tamil
  - the call is never saved
  - a warning beforehand: never give real details, even here

### Results
- A result page with the score, pass or fail, and a review of every question.
- A link to the certificate once every category is passed.

### Certificate
- Issued when every category is passed.
- An on-screen preview drawn like the PDF, with a seal: name, organisation, a score per category (the phone call shows as out of 1), issue and expiry dates, and the code.
- A share and download card: download the PDF certificate (A4) with a unique random code and a QR code, and copy the verification link.
- Valid for 12 months, with a countdown shown. After it expires, the learner redoes the training and tests.
- Before passing everything: a progress card per category with "next step" buttons, and a locked preview.

## For anyone (no login)

### Certificate verification (`/verify/<code>`)
- Opens from the QR code or a link. It uses the same sky background and frosted card as the login page, with a status icon, a details grid and category chips. It works without JavaScript.
- Shows VALID, EXPIRED or NOT FOUND, the learner's name, organisation, dates and completed categories. The email address is never shown.
- English only, to match the PDF.

### Scam alerts board (`/advisories`)
- The latest scam advisories from official Singapore sources: police.gov.sg, scamshield.gov.sg, scamalert.sg, gov.sg, mas.gov.sg and csa.gov.sg.
- Each one is explained simply, with red flags and what to do, in the learner's language.
- Each links to the original advisory and to the matching lesson.
- Status: the board refreshes itself. When the page is opened and the newest alert is over 12 hours old, a background refresh (at most every 12 hours, retry no sooner than 30 minutes after an attempt) tries Adaption web search first. It is disabled on our account, so it falls back to the official police sitemap: up to 3 new advisory pages per run, newest first, last 365 days, real date from the URL, allowlisted hosts only. It keeps a page only if the address has a scam word (scam, phishing, fraud and similar), the page text mentions scams, and the model confirms it is a scam warning (`is_scam_advisory`); festival or road-closure notices are skipped. SEA-LION writes the summary, red flags, what-to-do, category and zh/ms/ta translations. 14 real police advisories (Mar to Dec 2026) are stored; the board shows the newest 12. Manual: `scripts/add_advisory.py --discover N`, `--file`, or `--url ... --published`.
- Web search (built, first choice once Adaption enables it): keeps an advisory only if its link was really returned by the search; would add ScamShield, MAS and CSA.

### "Is this a scam?" checker (`/check`)
- Paste a suspicious message (up to 2,000 characters, with a paste button and a counter), or upload a screenshot (WhatsApp, SMS, email or social media).
- **Link checks in code, before the AI answers.** Each link (up to 5) is checked from its text alone: lookalike of a known brand, a brand name in the wrong domain, link shorteners, risky domain endings, IP addresses and punycode, the `@` trick, no https, many subdomains, and long random labels. Links on gov.sg or a known brand get a note, never a "safe" label. The link is never opened.
- Links are shown defanged (for example `hxxps://example[.]com`) so a tap cannot open them.
- **Phone number checks:** up to 5 numbers (Singapore and overseas formats) are checked for patterns. Numbers are shown masked. The ScamShield number 1799 is recognised.
- **Official alerts search (built, inactive):** for a suspicious domain, an Adaption web search would look at official Singapore sites for an alert about it. It is skipped because web search is disabled on our account, so link checks are static only. It never visits the link.
- Verdict rules in code: a dangerous link (for example a lookalike of a known brand) makes the verdict "likely scam", and a risky link stops the AI from answering "looks legitimate".
- The answer comes in the learner's language:
  - a verdict: likely scam, looks legitimate, or not sure
  - the signs it found
  - what to do next, including the ScamShield helpline 1799
  - an "Already replied, clicked or paid?" panel with next steps
  - the matching official advisory, and the lesson to read
- Nothing is saved: not the message, the screenshot or the result.
- Says "not sure" when the evidence is weak, and never claims something is completely safe. Limit: 6 checks per minute.
- Measured on 118 AI-invented English messages (`docs/EVIDENCE.md`): all 92 scams were caught and none was called legitimate. It is cautious on genuine messages: of 26, 7 were called legitimate, 12 not sure and 7 scam. This is not real-world accuracy.

## For organisations (admins)
- Register an organisation and get a code to share with learners, for example `SIT-2026`.
- Admin dashboard:
  - number of learners and number certified
  - training completion and pass rate per category
  - average score and weakest category
  - **most-missed red flags**
- Learner table with progress, certificate status and last active time, plus search and sort.
- CSV export of learners.
- **"Generate live" page:** runs one AI question through the whole pipeline (recipe, generated question, code checks, checker verdict), shown side by side, for demos.
- Demo data script: a "Demo School" (`DEMO-2026`) with 20 sample learners.

## Languages and accessibility
- **4 languages:** English, Chinese, Malay and Tamil (Singapore's official languages). Chosen in the top bar and remembered.
- Everything a learner sees follows the chosen language:
  - pages and buttons
  - lessons
  - AI test questions
  - the phone call
  - scam alerts, the checker and error messages
- The product name is also translated: 识骗通, Celik Penipuan, மோசடி விழிப்பு.
- English only, on purpose: the certificate PDF, the verify page and the admin pages.
- **Themes:** System, Light and Dark.
- Screen-reader friendly: skip link, labels and live announcements.
- Respects reduced motion. Works on phones and laptops, with a mobile layout.

## AI and Adaption
- **Groq** (main): English questions, the checker and the phone caller.
- **Adaption** (hackathon partner):
  - **SEA-LION models** write and check the Chinese, Malay and Tamil questions and run the phone caller, falling back to Groq if Adaption fails.
  - **SEA-LION summaries and translations** for the scam alerts board (official police advisories).
  - **Web search** (built, disabled on our account) for other official sources on the board and the official-alert lookup in `/check`.
  - **A vision model** that reads screenshots for "Is this a scam?".
  - **Adaptive Data (Invent and Localize):** built 1,185 Singapore-style practice messages in 4 languages. Our own checks kept 264, and after recovering rows with an unknown brand, 503 (English 162, Chinese 122, Malay 120, Tamil 99). These were added to the backup bank. Custom Evals scored the rows 8.32 out of 10.

## Safety and privacy
- No endpoint writes scam text on request. Generation only happens inside a learner's test (the learner can't choose what is generated) and on the admin page.
- Generated scams are fictional and can't be used as written: fake brands, `.example` links, and +65 0000 0000.
- Answers are never sent to the browser before the learner answers.
- Passwords are hashed with argon2. Session cookies are signed and httpOnly.
- Rate limits on login, register, test start, call replies, verify, alerts and the checker.
- Security headers on every page.
- Data stored is kept to a minimum: name, email, organisation and scores.

## Under the hood
- Python FastAPI, Postgres (Neon), plain HTML, CSS and JavaScript. Deployed on Render.
- 874 Python tests and 186 JavaScript tests, including tests that run every page script in a fake browser (`tests/js/pages_smoke.test.js`) and render every page in all 4 languages (`tests/test_pages_render_all.py`).
- Evaluation scripts: `eval_check.py`, `eval_trending.py` and `eval_adaption_quality.py` (see `docs/EVIDENCE.md`).

