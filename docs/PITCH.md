# ScamSense: 5-minute pitch and demo

Based on `spec.md` section 15, updated for the features added since. Anything marked **TO FILL** needs a real value before the pitch. Do not say a statistic without an official source named.

## Before you go on stage
- Open the live site 10 minutes early (Render free sleeps). Link: https://scamsense-49re.onrender.com.
- Two browser tabs already logged in: a **learner** tab (one category not yet done, e.g. Email) and an **admin** tab on `/admin/generate`. Passwords are the ones chosen when you ran `scripts/seed_demo_org.py`.
- A third tab on `/check` (logged out is fine) with a fake lookalike-link SMS ready to paste (see step 6), and a sample screenshot file on the desktop.
- Run `seed_backup` and `scripts.add_advisory` (a few real official advisories) on the live database earlier that day (see README "Before the demo").
- Demo video open locally and a phone hotspot ready.

## Script (5:00)

| Time | Beat | What you say and do |
|---|---|---|
| 0:00 to 0:30 | **Hook** | Show a realistic fake SMS with a fictional brand on screen. "Real or fake? Most of us hesitate. Now imagine you are 9, or 75." |
| 0:30 to 1:00 | **Problem** | Scams reach everyone. Children and elderly people are the learners we built for. Organisations that look after them need training and proof it was done. Statistic: **TO FILL with an official source** (name the source out loud, e.g. an SPF or ScamShield publication). |
| 1:00 to 1:20 | **Solution** | "ScamSense trains people, tests them with scams the AI writes fresh each time and checks before showing, in English, Chinese, Malay and Tamil, and issues a certificate anyone can verify." |
| 1:20 to 3:40 | **Live demo** | See click path below. |
| 3:40 to 4:10 | **How the AI works** | Recipe sets the answer key, generator writes the message, an independent checker model (given the official domain) re-solves it, code rules enforce 2 Scam / 2 Legit options. zh/ms/ta run on Adaption SEA-LION models. The advisory board refreshes itself from the official police sitemap (allowlisted hosts only), with SEA-LION writing the summary and translations; Adaption web search is disabled on our account. |
| 4:10 to 4:35 | **Evidence** | Human before/after scores from the same cohort: **9 people (friends and family, ages 10s to 80s): average 3.6/5 before training, 4.3/5 after; 6 improved, 2 stayed at 5/5, 1 dropped 5 to 4; 8 of 9 passed first try; seniors went 2.0 to 3.7**. Say plainly it's a small, informal sample. What we changed because of it: our oldest tester, in their 80s, needed a friend to translate every question, so we added Singapore's 4 official languages that same night. Automated numbers, measured: 1,185 practice rows built with Adaption Adaptive Data, 503 kept after our checks; Custom Evals 8.32 out of 10; the `/check` page called all 92 scams in a 118-message AI-invented set a scam (0 called legitimate), and was cautious on genuine messages. Say that the set is AI-made and English only. Do not claim more than EVIDENCE.md says. |
| 4:35 to 5:00 | **Future** | Pilot with one school or CCA, native-speaker review of zh/ms/ta, links category, signed certificates, SSO. Close with the ask: "Let us pilot it." |

## Live demo click path (about 2:20)

1. **Language switch (10 s).** Top bar language menu: switch to Chinese or Tamil and back. "Everything the learner sees follows it."
2. **Learner tab, Dashboard** (`/dashboard`). Click **Email** (or the category not yet done) then **Training** (`/training/email`). Scroll the lesson, answer the one training question.
3. **Start the test** (`/test/email`). Say: "This test did not exist ten seconds ago." Answer question 1, show the feedback and the official domain. Answer the rest quickly (pass mark is 4 of 5).
4. **Result page** (`/result/<id>`), then **Certificate** (`/certificate`). Download the PDF and scan the QR, or open `/verify/<code>`.
5. **Phone call test.** Dashboard, **Phone Call**, start the test. Reply to the AI caller in one or two turns (do not type real numbers). Press the hang-up/verdict button and show the judge's feedback. "The AI plays the scammer. Nothing is stored."
6. **Judge moment: `/check`.** First paste a fake SMS with a lookalike link, using a fictional brand and a link that is not a real site (for example "Your parcel is held. Pay the fee at hxxps://post-sg-delivery[.]example"). Show the defanged link and the link findings, then the verdict, signs and what to do. Point at the "Already replied, clicked or paid?" panel. Then ask a judge for a message or screenshot. Say: "It never opens the link. Nothing is stored or logged."
7. **Advisory board** (`/advisories`). "These are real Singapore Police Force scam advisories, explained simply. Each links to the original." (Today the board reads only police.gov.sg: other official sources need Adaption web search, which is disabled on our account.)
8. **Admin tab** (`/admin`): org code `DEMO-2026`, completion, pass rate, weakest category. Then **`/admin/generate`**: click Generate and watch recipe, question, checker verdict appear.

If you only have 90 seconds for the demo, do steps 3, 6 and 8.

## Fallback plan

| Problem | What to do |
|---|---|
| Site is asleep or slow | Open it before. If still slow, switch to the demo video and narrate. |
| Wi-Fi fails | Use phone hotspot. If that fails, play the video and show screenshots. |
| AI is slow or down | Tests still work: a slot not ready after 20 s (35 s Tamil) is filled from the hand-written backup bank, so say "this is the fallback working". Phone call and the AI part of `/check` need the AI; the link and phone-number checks still show, otherwise use the video clip. |
| `/check` gives an error or rate limit (6 per minute) | Use the pre-recorded clip; say that a rate limit protects cost. |
| Advisory board empty or stale | Run `python -m scripts.add_advisory --discover 3` earlier; otherwise show a screenshot of the board. |
| Login problem | Use the backup learner account (`learner01@demo.example`, password chosen at seed time) or register a new one. |
| Video | **TO FILL: demo video link**, also saved locally. |

## Likely judge questions (short, honest answers)

1. **How accurate is the AI?** Every question is checked by a second model and by code rules, and the answer key comes from the recipe, not the writer. In the Adaption import the checker disagreed on 306 rows and we dropped them. After domain recovery the checker agreed on 74% of English rows and about 57% of zh/ms/ta rows, so non-English is weaker. Manual review numbers: **TO FILL from `docs/EVIDENCE.md`**.
2. **Could it be misused to write scams?** Generation is fictional-only: made-up brands, `.example` links, a fixed fake phone number. Test generation is only reachable by a logged-in learner for their own test, and the admin page needs an admin login. It is not a general message writer. A determined person could still write scams by hand; we do not claim to prevent that.
3. **What happens to the messages people paste into `/check`?** Not stored, not logged, nothing written to the database. They are sent to Adaption's model to get the verdict. Links are checked in code and never opened; the per-domain official-site web search is built but inactive (disabled on our account), so link checks are static only. Rate limited to 6 per minute. On 118 AI-invented messages it called all 92 scams a scam and 7 of 26 genuine ones legitimate; it is cautious, so genuine messages are often flagged or unsure.
4. **Privacy for children?** We store email, a password hash and progress. Phone call transcripts live in memory until the verdict, and numbers in replies are masked before they reach the AI. We have not done a formal child-privacy review; a pilot with under-14s would need parental/school consent. **TO FILL: any policy we adopt.**
5. **What does it cost to run?** About 11 AI calls per test on free-tier models, plus the hosted Render and Neon free tiers. Per-test cost beyond free tiers: **TO FILL if known**. Rate limits protect the budget (3 test starts per minute per learner), and the backup bank takes over if limits are hit.
6. **Who would adopt it?** Schools, CCAs, community centres and employers who must train people and keep proof. No pilot is signed: **TO FILL if an informal pilot exists**.
7. **Isn't a certificate with unlimited retakes gameable?** Yes, so it is called proof of training completion, not proof of skill. Each retake has five new questions, and admins see attempts and scores.
8. **What is built and what is future?** Built: training, live tests with checker, adaptive questions on each learner's most-missed red flags, phone call simulator, 4 languages, advisory board, `/check`, certificate and verify, admin dashboard. Future: links category, native-speaker review, signed certificates, SSO, pilot. See `docs/NEXT_STEPS.md`.
9. **Why Adaption?** SEA-LION models are built for South-East Asian languages, so zh/ms/ta questions and callers need less fixing. We built the advisory refresh on Adaption's hosted web search, but it is disabled on our account, so the board falls back to the official police sitemap, with SEA-LION summaries and translations. The vision model reads screenshots. Adaptive Data built 1,185 practice rows, of which 503 passed our checks. Details in `docs/ADAPTION.md`. We did not use AutoScientist.
10. **Are the Chinese, Malay and Tamil translations good?** Written by AI and not yet reviewed by native speakers. A review checklist exists in `docs/TRANSLATION_REVIEW.md`; this is the first next step.

## Spare answers
- *Why not use existing scam-awareness material?* Ours tests with new messages every time, tracks completion per organisation and issues a verifiable certificate.
- *What if the screenshot checker is wrong?* It answers "unsure" when evidence is weak, never says a message is completely safe, and points to the ScamShield helpline 1799.
