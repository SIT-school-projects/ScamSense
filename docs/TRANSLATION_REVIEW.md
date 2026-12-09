# Translation review checklist (Chinese, Malay, Tamil)

For a native-speaker volunteer. You do not need to be a developer. You need a text editor
(Notepad or VS Code) and about 2 to 3 hours, which you can split into sittings.

## 1. Why this matters, and what is in scope

ScamSense teaches scam awareness to children under 14 and to elderly people in Singapore.
The Chinese (zh), Malay (ms) and Tamil (ta) texts were all written by AI. No person has
checked them yet. A wrong word can reverse a safety rule ("never share your OTP" turned into
"share your OTP"), or confuse a learner so they pick the wrong answer. Awkward or stiff
wording also makes a lesson harder for a child or a grandparent to follow.

**In scope:** every text a learner sees: buttons, lessons, test questions, error messages,
phone-call test instructions, the "Is this a scam?" checker page (`/check`), the scam
advisories page, the trending-question labels and the certificate page text.

**Out of scope (stays English on purpose):** the certificate PDF, the public verify page and
the admin pages.

Language targets: **zh** = Simplified Chinese as used in Singapore. **ms** = Malay as used in
Singapore (not Indonesian). **ta** = Tamil as used in Singapore.

## 2. What to review first

| Priority | What | Why | Files |
|---|---|---|---|
| A | Safety advice: the "Is this a scam?" page text, training lessons and the hand-written backup test questions | This is the safety advice. `check.json` is the highest risk: it tells people what to do about a message they may have received (call the bank, do not click, report). A wrong "do" or "do not" can cause real harm. Check negations ("never", "do not"), numbers, hotline numbers, and that the correct option is still clearly right and the wrong options clearly wrong. | `app/locales/<lang>/check.json`, `app/content/training/<lang>/*.json`, `data/backup_questions.<lang>.json` |
| A- | Scam advisories and trending labels | Real-world warnings shown to learners. | `app/locales/<lang>/advisories.json`, `app/locales/<lang>/trending.json` |
| B | Error messages, and the test and phone-call instructions | Learners see these when something goes wrong or when they must act fast. | `app/locales/<lang>/errors.json`, `app/locales/<lang>/call.json`, and the `test.*` keys in `app/locales/<lang>.json` |
| C | The rest of the screen text | Buttons, menus, headings, dashboard, results, certificate page. | `app/locales/<lang>.json`, `app/locales/<lang>/pages.json` (includes the `certpage.*` certificate page keys), `quiz.json`, `redesign.json` |
| D (sample only) | Adaption-imported backup questions | Large banks (zh 122, ms 120, ta 99 questions). Each passed our code rules and the checker, but the checker agreed with the dataset labels on only about 57% of the non-English rows it saw, so spot-check a random sample rather than reading all. | `data/backup_questions_adaption.<lang>.json` |

`<lang>` is `zh`, `ms` or `ta`. The English source for each file is the same name without the
language: `app/locales/en.json`, `app/locales/en/*.json`, `app/content/training/*.json`,
`data/backup_questions.json`, `data/backup_questions_adaption.json`. The keys are identical, so open the English and your language
side by side.

Things to check in every line: meaning matches English, natural wording for the age group
(simple words for children and elderly readers), polite but not stiff, same word used for the
same idea everywhere.

## 3. What NOT to change

The app and its tests rely on these. Leave them exactly as they are:

- **Keys** (the text before the colon, such as `"dash.start":`). Change only the text after it.
- **`{placeholders}`** such as `{name}`, `{n}`, `{score}`. Keep them, spelled the same. You may
  move them to suit your language's word order.
- **Brand names** (SwiftParcel, Harbor Bank, Lion Trust Bank, Maple Savings, QuickBox,
  BazaarHub, Horizon Mobile, NovaTel, Chirply, FriendSphere and so on).
- **Web addresses ending in `.example`**, phone numbers and amounts (`$2`, `$1.80`, `24 hours`
  can be written in your language, but the number must stay the same).
- **The English prefixes** `Scam: `, `Legitimate: ` at the start of every answer option, and
  `Subject: ` at the start of an email message. The app reads them. Write your translation
  after the prefix.
- **The order of the 4 options.** The app records which one is correct by position. Do not
  reorder them. Other fields: `category`, `kind`, `correct_index`, `lang`, `verdict`.
- **JSON punctuation:** the straight double quotes `"` around text, commas at line ends, and
  `\n` (a line break). If you need a quote inside a sentence, use your language's own quotes
  (for example “ ” in Chinese), not a plain `"`.
- The API words `'scam'` and `'real'` inside `error.verdict_values` and the text `POST
  /api/calls/start` in `error.phone_test_is_call`.

Do not write the English name "ScamSense" in any language. The product name is the key
`brand.name`.

## 4. Decisions to confirm (do this before line-by-line review)

Please first agree these with the other reviewers of your language, then apply them
consistently. Fill the empty column. Counts below were taken from the files on the day this
checklist was written. "UI" means the files in `app/locales`, "lessons" means the training
files, and "backup" means the backup questions.

### 4.1 Product name (`brand.name` in `app/locales/<lang>.json`)

| Language | Current name | Meaning | OK / better name |
|---|---|---|---|
| zh | 识骗通 | "know scams, get through" | |
| ms | Celik Penipuan | "scam-literate" (celik = aware) | |
| ta | மோசடி விழிப்பு | "scam awareness" | |

### 4.2 Core terms: Chinese (zh)

| English | Term(s) used now | OK / better word |
|---|---|---|
| scam (the thing) | 骗局 (27), 诈骗 (9, mostly in UI) | |
| scammer | 骗子 (14) | |
| real / legitimate | 真实 (UI, 14), 真的 (lessons, 29), 真正 (30), 正规 (2, the "Legitimate" label in `quiz.json`) | |
| official domain / website | 官方域名 (5, lessons), 官方网址 (4, UI), 官方网站 (4) | |
| OTP | OTP (7), 一次性密码 (6), 验证码 (6) | |
| phishing | 网络钓鱼 (2, with "(phishing)") | |
| link | 链接 (91) | |
| dashboard | 我的主页 / 主页 (5), 管理面板 (admin) | |
| certificate | 证书 (28) | |
| training | 培训 (23), 学习 (8, in `quiz.json`) | |
| test | 测试 (31), 测验 (15, in `quiz.json` and errors) | |
| pass mark | 及格分数 / 及格线 (8), 通过 / 未通过 (pass / not pass, 21) | |
| red flag | 危险信号 (7, lessons), 可疑迹象 (2), 警告信号 (2) | |
| organisation | 机构 (20) | |
| learner | 学员 (5) | |
| caller | 来电者 (15) | |
| email | 电子邮件 (25, UI and backup), 电邮 (12, lessons) | |
| "you" | 您 (271, UI and backup), 你 (160, lessons and `quiz.json`) | |
| bank account | 账户 (60), 户口 (2) | |
| safe account | 安全账户 (8), 安全户口 (1) | |

### 4.3 Core terms: Malay (ms)

| English | Term(s) used now | OK / better word |
|---|---|---|
| scam (the thing) | penipuan (24) | |
| scammer | penipu (31) | |
| real / legitimate | sebenar (57), asli (15), sah (17, includes "valid"), tulen (1). The "Legitimate" label in `quiz.json` is "Sah". | |
| official domain / website | domain rasmi (7), laman web rasmi (5) | |
| OTP | OTP (9), "kod sekali guna" (3), "kata laluan sekali guna" (1) | |
| phishing | pancingan data (2, with "(phishing)" once) | |
| link | pautan (67) | |
| dashboard | papan pemuka (7, UI) | |
| certificate | sijil (16) | |
| training | latihan (22) | |
| lesson / course | pelajaran (2) / kursus (2) | |
| test / quiz | ujian (26) / kuiz (5) | |
| pass mark | markah lulus (3), lulus (13), gagal / belum lulus | |
| red flag | tanda amaran (3), tanda bahaya (1) | |
| organisation | organisasi (17) | |
| learner | pelajar (8) | |
| caller | pemanggil (11) | |
| email | e-mel (27) | |
| "you" | anda (407); awak (6, in a boss and a friend message) | |
| greeting | Hai (8), Helo (3), Hello (2) | |

### 4.4 Core terms: Tamil (ta)

| English | Term(s) used now | OK / better word |
|---|---|---|
| scam | மோசடி (47); "scammer" மோசடிக்காரர் | |
| real / legitimate | உண்மை / உண்மையான (76 / 66); the "Legitimate" label is உண்மையானது | |
| fake | போலி (42) | |
| official domain / website | அதிகாரப்பூர்வ டொமைன் (UI), இணையதளம் (9) / இணையதள முகவரி | |
| OTP | OTP (9, Latin letters), ஒருமுறை கடவுச்சொல் (1), ஒருமுறை குறியீடு (1) | |
| PIN | PIN (6, Latin letters) | |
| phishing | ஃபிஷிங் (2, with "(phishing)" once) | |
| link | இணைப்பு (84) | |
| dashboard | முகப்புப் பலகை (4), நிர்வாகப் பலகை (admin) | |
| certificate | சான்றிதழ் (16) | |
| training | பயிற்சி (33) | |
| course / lesson | பாடநெறி (2) / பாடம் (1) | |
| test / quiz | தேர்வு (23) / வினாடி வினா (5) | |
| pass mark | தேர்ச்சி மதிப்பெண் (UI), தேர்ச்சி (24) | |
| red flag | எச்சரிக்கை அறிகுறி (10), எச்சரிக்கை அடையாளம் (1) | |
| organisation | நிறுவனம் (see 4.5) | |
| learner | கற்பவர் (4) | |
| caller | அழைப்பாளர் (7), அழைப்பவர் (6) | |
| email | மின்னஞ்சல் (24) | |
| card | அட்டை (24), கார்டு (8) | |

### 4.5 Risky terms flagged by earlier AI reviewers: are they really there?

Counts are over all learner text of that language. Please give your verdict in the last
column ("fine", "change to ...").

| Lang | Concern | Present? | Where and how many | Verdict |
|---|---|---|---|---|
| ta | பாடநெறி (course) may be too formal | Yes | 2: `base.disclaimer`, `index.intro`. The lesson is called பாடம் (1, `training.loading`). | |
| ta | நிறுவனம் used for organisation, brand and official source | Yes | 50 uses of நிறுவன-: organisation (registration pages, about 21 in UI), company or brand (delivery or phone company in lessons and backup, about 29), "official body" (`base.disclaimer`, `index.step3_body`) | |
| ta | Button labels are bare commands, body text is polite | Yes | Polite "-ங்கள்" endings: 65. Formal "-வும்" endings: 9 (`call.*`, `base.skip`). Bare labels such as உள்நுழை, அனுப்பு, திற, மறை: about 30 (counted by eye). Three styles are mixed. | |
| ta | OTP and PIN left in Latin script | Yes | OTP 9, PIN 6, plus AI 7, QR 1, PDF 1, SMS 3 | |
| ta | ஒருமுறை குறியீடு for OTP | Yes | "ஒருமுறை குறியீடு (OTP)" in `sms.json` lesson 2, and "ஒருமுறை குறியீட்டை" in the `phone.json` example. OTP is also written "ஒருமுறை கடவுச்சொல் (OTP)" (`phone.json`), "ஒருமுறை பயன்படுத்தும் குறியீடுகள்" (backup item 8) and bare "OTP-ஐ". So there are 4 forms. | |
| ta | இணைப்பு means both link and connection | Yes | 84 uses. Mostly link. Also "attachment" (இணைப்புக் கோப்பு, about 8), and "connection / phone line" in `error.bad_line`, `api.network`, backup item 5 | |
| zh | 课程 for both course and lesson | Yes | 5 uses. Course: `base.disclaimer`, `index.intro` (2). Lesson: `index.step1_body`, `training.loading`. | |
| zh | "怎么进行" for "How it works" | Yes | 1: `index.how` | |
| zh | 电邮 vs 电子邮件 inconsistent | Yes | 电邮 12 (all in `training/zh/email.json`). 电子邮件 25 (UI and backup). | |
| zh | Months written 三月 / 十二月 | Yes | 7 uses in 5 backup questions (items 7, 19, 20, 27, 30), written like "三月14日" and "十二月25日" (Chinese month, Arabic day). Consider 3月14日. | |
| ms | "pancingan data" for phishing | Yes | 2, both in `training/ms/email.json` (the lesson also adds "(phishing)" once) | |
| ms | "Papan pemuka" for dashboard | Yes | 7, all in UI | |
| ms | Abbreviated months (Dis, Apr, Mac) | Partly | "1 Dis" (backup item 19) and "5 Apr" (item 20) are abbreviations. "14 Mac" (item 7) and "Penyata Mac" (item 27) are the full word Mac. | |

### 4.6 Other inconsistencies noticed while preparing this list

Please check these too. They are suggestions, not decisions.

- **zh:** "you" is 您 in the UI and backup questions but 你 in lessons and `quiz.json`, even
  inside one lesson. 测试 vs 测验 for "test". 培训 vs 学习 for "training". 户口 vs 账户 and
  安全户口 (`call.trick.safe_account.2`) vs 安全账户. 真实 / 真的 / 真正 / 正规 for "real".
  Is 您 or 你 right for children?
- **ms:** "real" is sebenar, asli, sah or tulen (`error.caller_hung_up` says "tulen",
  elsewhere "sebenar"). Greetings Hello / Helo / Hai. "Latihan" means both "training" and
  "practice".
- **ta:** அழைப்பாளர் vs அழைப்பவர் for "caller". அதிகாரப்பூர்வ (21) vs அதிகாரபூர்வ (7, in
  backup questions). அட்டை vs கார்டு for "card". `error.choice_range` uses தேர்வு for "choice",
  but தேர்வு also means "test". "திறங்கள்" appears 6 times (for example backup item 27);
  please check the spelling of this command form.

## 5. How much there is to review

Counts are the same for all three languages unless noted. "Keys" are single UI texts.

### 5.1 UI text (priority A, B and C)

Key counts per language file, checked on 9 Dec. All three languages have the same keys as English.

| File (per language) | Keys | Priority |
|---|---|---|
| `app/locales/<lang>/check.json` (checker page, findings for links and phone numbers, 6 `error.*` keys) | 83 | A |
| `app/locales/<lang>/advisories.json` | 25 | A- |
| `app/locales/<lang>/trending.json` | 3 | A- |
| `app/locales/<lang>/errors.json` | 29 | B |
| `app/locales/<lang>/call.json` | 85 | B |
| `app/locales/<lang>.json` (includes `test.*` keys) | 109 | B for `test.*`, C for the rest |
| `app/locales/<lang>/pages.json` (includes 38 `certpage.*` certificate page keys) | 110 | C |
| `app/locales/<lang>/quiz.json` | 72 | C |
| `app/locales/<lang>/redesign.json` | 38 | C |
| **Total** | **554 keys** | |

### 5.2 Training lessons (priority A): 4 files per language

| File (`app/content/training/<lang>/`) | Lesson sections | Examples | Practice question |
|---|---|---|---|
| `email.json` | 4 | 3 | 1 (4 options) |
| `phone.json` | 5 | 4 | 1 (4 options) |
| `sms.json` | 5 | 5 | 1 (4 options) |
| `social_media.json` | 4 | 6 | 1 (4 options) |
| **Total** | **18** | **18** | **4** |

Each file also has a title. The `phone.json` English file has an `author_note` that is not
translated and does not need review. Each example has a `message_text` and a `why`.

### 5.3 Backup test questions (priority A and D)

**Hand-written (priority A): `data/backup_questions.<lang>.json`.** 30 questions: 10 SMS, 10 social media, 10 email (18 scams, 12 legitimate). Each has a
message, 4 options (start with `Scam: ` or `Legitimate: `), 0 to 2 red flags and an
explanation. Item number = position in the file, 1 to 30. You can split them: items 1 to
10 (SMS), 11 to 20 (social media), 21 to 30 (email).

**Adaption-imported (priority D): `data/backup_questions_adaption.<lang>.json`.** Same
format. Counts: zh 122, ms 120, ta 99 (English has 162 and needs no review). They come from
an Adaption dataset, and our pipeline wrote the options. Item number = position in the file.

### 5.4 Time estimate (per language)

The estimates below were made before `check.json`, `advisories.json`, `trending.json`, the certificate page keys and the imported banks existed. They cover only the original parts. Add time for those; no estimate has been made yet.

| Part | zh and ms | ta (longer script, more checking) |
|---|---|---|
| A: 4 lesson files | about 60 min (15 min each) | about 75 min |
| A: 30 backup questions | about 45 min (1.5 min each) | about 55 min |
| B: errors, calls, test instructions | about 25 min | about 30 min |
| C: rest of the UI | about 25 min | about 30 min |
| Terms in section 4 | about 15 min | about 20 min |
| **Total** | **about 2.5 hours** | **about 3 hours** |

Suggested split for two people: person 1 does section 4, then the lessons and SMS and email
backup questions. Person 2 does social media backup questions, then B and C.

## 6. How to send your fixes

**Option 1: edit the JSON file yourself** (best if you are comfortable). Open the file, change
only the text after the colon, follow section 3, and save as UTF-8 (VS Code does this by
default). Then ask a developer teammate to run the check below, or run it yourself.

**Option 2: fill a table** and give it to the team. One row per fix:

| File | Key or item number | Current text | Suggested text | Reason |
|---|---|---|---|---|
| `data/backup_questions.ms.json` | item 19, message | ... | ... | "Dis" is an abbreviation |
| `app/locales/zh/errors.json` | `error.bad_line` | ... | ... | too formal for elderly readers |

Use the key for UI files (for example `dash.start`), and for lessons use the section and
field (for example `lesson 3, body`, `example 2, why`, `practice question, option 2`). For
backup questions use the item number and field (`message`, `option 1`, `explanation`).

**After editing the files, run the checks** from the project folder:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_i18n.py tests/test_training_i18n.py tests/test_backup_i18n.py
```

If a test fails, you most likely changed a key, a `{placeholder}`, a `.example` address, a
number, the `Scam: ` / `Legitimate: ` / `Subject: ` prefix, or a quote or comma. Undo that
edit and try again. The tests cannot judge whether the language is good. That is your job.

## 7. Sign-off (copy into `docs/EVIDENCE.md` for the judges)

Fill one table per language when you finish. List the files you actually checked. If you
checked only part of a file, write which items.

### Chinese (zh, Simplified, Singapore usage)

| Reviewer name | Native speaker of | Date | Files checked | Section 4 decisions agreed (Y/N) | Changes made (count) |
|---|---|---|---|---|---|
| | | | | | |

### Malay (ms, Singapore usage)

| Reviewer name | Native speaker of | Date | Files checked | Section 4 decisions agreed (Y/N) | Changes made (count) |
|---|---|---|---|---|---|
| | | | | | |

### Tamil (ta)

| Reviewer name | Native speaker of | Date | Files checked | Section 4 decisions agreed (Y/N) | Changes made (count) |
|---|---|---|---|---|---|
| | | | | | |

Checklist before signing: lessons and backup questions (A) done; errors and call/test
instructions (B) done; rest of the UI (C) done; section 4 terms agreed and applied; the
pytest command above passes.
