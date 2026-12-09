"""Import the Adaption "Invent" practice-message dataset as backup questions.

Run:  python -m scripts.import_adaption_dataset [--limit N] [--workers 4] [--skip-download]

1. Polls GET /datasets/{id} until it succeeds (gives up after --wait-minutes), then downloads it
   as JSON Lines to data/adaption/raw.jsonl.
2. Keeps rows whose message and answer key fit our rules (category sms/social_media/email,
   kind scam/legit, a brand + domain pair from generator.BRANDS, only .example links, no phone
   number except +65 0000 0000).
3. One AI call per row writes the 4 options (the message is never rewritten), then the question
   goes through app.ai.validators and app.ai.checker; only questions that pass both are kept.
4. Writes data/backup_questions_adaption[.<lang>].json and data/adaption/import_report.json.

Resumable: every finished row is cached in data/adaption/progress.jsonl (keyed by row index) and
skipped on a rerun. Rows that failed because of an AI error are not cached, so a rerun retries them.
It never touches the database (load the output with scripts/seed_backup.py).
"""
import argparse
import json
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from app import config
from app.ai import checker, generator, llm, validators
from app.ai.llm import LLMError
from app.i18n import PROMPT_NAMES

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ADAPTION_DIR = DATA_DIR / "adaption"
DATASET_ID_FILE = ADAPTION_DIR / "dataset_id.txt"
RAW_FILE = ADAPTION_DIR / "raw.jsonl"
PROGRESS_FILE = ADAPTION_DIR / "progress.jsonl"
REPORT_FILE = ADAPTION_DIR / "import_report.json"
API_BASE = "https://api.prod.adaptionlabs.ai/api/v1"
LANGS = ("en", "zh", "ms", "ta")
CATEGORIES = ("sms", "social_media", "email")  # phone is the call simulator, not a multiple-choice question
SOURCE = "adaption_invent"
GENERATOR_MODEL = "adaption-invent"


def output_file(lang: str) -> Path:
    return DATA_DIR / ("backup_questions_adaption.json" if lang == "en" else f"backup_questions_adaption.{lang}.json")


# ---------- download ----------

def _headers() -> dict:
    if not config.ADAPTION_API_KEYS:
        sys.exit("ADAPTION_API_KEY(S) is not set")
    return {"Authorization": f"Bearer {config.ADAPTION_API_KEYS[0]}"}


def wait_for_dataset(dataset_id: str, wait_minutes: float, poll_seconds: float = 30) -> dict:
    """Poll until the dataset succeeds. Exits on failure or timeout."""
    deadline = time.monotonic() + wait_minutes * 60
    while True:
        resp = httpx.get(f"{API_BASE}/datasets/{dataset_id}", headers=_headers(), timeout=30)
        if resp.status_code != 200:
            sys.exit(f"GET dataset failed: HTTP {resp.status_code}: {resp.text[:200]}")
        record = resp.json()
        progress = record.get("progress") or {}
        print(f"[{time.strftime('%H:%M:%S')}] status={record.get('status')} row_count={record.get('row_count')} "
              f"progress={progress.get('percent')}% ({progress.get('processed_rows')}/{progress.get('total_rows')})",
              flush=True)
        if record.get("status") == "succeeded":
            return record
        if record.get("status") == "failed":
            sys.exit(f"Dataset generation failed: {(record.get('error_data') or {}).get('message')}")
        if time.monotonic() > deadline:
            sys.exit(f"Gave up after {wait_minutes:g} minutes; status is still {record.get('status')!r}. Rerun later.")
        time.sleep(poll_seconds)


def download(dataset_id: str) -> None:
    with httpx.stream("GET", f"{API_BASE}/datasets/{dataset_id}/download", params={"fileFormat": "jsonl"},
                      headers=_headers(), timeout=300) as resp:
        if resp.status_code != 200:
            resp.read()
            sys.exit(f"Download failed: HTTP {resp.status_code}: {resp.text[:200]}")
        RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
        with RAW_FILE.open("wb") as f:
            for chunk in resp.iter_bytes():
                f.write(chunk)
    print(f"Downloaded to {RAW_FILE}")


def read_rows(path: Path = RAW_FILE) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                rows.append({})  # keeps row indexes stable; dropped later as bad_row
    return rows


# ---------- parsing a row ----------

def map_lang(row: dict) -> str | None:
    """'original' -> en; zh-*/ms-*/ta-* (any region) -> zh/ms/ta; anything else -> None."""
    code = str(row.get("target_language_code") or "").strip().lower()
    if code in ("", "original", "en") or code.startswith("en-"):
        name = str(row.get("target_language") or "original").strip().lower()
        return "en" if name in ("original", "english", "") else None
    base = code.replace("_", "-").split("-")[0]
    return base if base in ("zh", "ms", "ta") else None


def parse_completion(value) -> dict | None:
    """The answer key as a dict, leniently (code fences, text around the JSON). None if unusable."""
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    for candidate in (text, text[text.find("{"):text.rfind("}") + 1] if "{" in text else ""):
        if not candidate:
            continue
        try:
            body = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(body, dict):
            return body
    return None


def _norm(value) -> str:
    return re.sub(r"[\s-]+", "_", str(value or "").strip().lower())


# The localized rows sometimes translate the answer key's values (and, in Malay, even its keys).
_CATEGORY_WORDS = {
    "social": "social_media", "socialmedia": "social_media", "social_media_dm": "social_media", "text": "sms",
    "e_mail": "email", "phone_call": "phone", "call": "phone",
    "短信": "sms", "电邮": "email", "电子邮件": "email", "社交媒体": "social_media", "电话": "phone",
    "media_sosial": "social_media", "e_mel": "email", "emel": "email", "mesej": "sms", "panggilan": "phone",
    "மின்னஞ்சல்": "email", "சோஷியல்_மீடியா": "social_media", "சமூக_ஊடகம்": "social_media",
    "குறுஞ்செய்தி": "sms", "தொலைபேசி": "phone",
}
_KIND_WORDS = {
    "legitimate": "legit", "genuine": "legit", "real": "legit", "safe": "legit",
    "诈骗": "scam", "骗局": "scam", "合法": "legit", "真实": "legit", "正规": "legit", "正常": "legit", "正牌": "legit",
    "penipuan": "scam", "sah": "legit", "tulen": "legit",
    "மோசடி": "scam", "உண்மையானது": "legit", "உண்மையான": "legit", "சட்டபூர்வமானது": "legit",
}
_KEY_WORDS = {"kategori": "category", "jenis": "kind", "nama_jenama": "brand_name", "domain_rasmi": "official_domain",
              "penjelasan": "explanation", "tanda_amaran": "red_flags", "tanda_amarah": "red_flags",
              "explenation": "explanation"}


def norm_category(value) -> str:
    cat = _norm(value)
    return _CATEGORY_WORDS.get(cat, cat)


def norm_kind(value) -> str:
    kind = _norm(value)
    return _KIND_WORDS.get(kind, kind)


# ---------- the practice message inside enhanced_prompt ----------
# Many prompts wrap the message in a request ("Assess this SMS for the workshop: "..." Judge if...").
# We take the quoted message out verbatim; we never rewrite it.
_QUOTE_RES = [
    re.compile(r'"([^"]{20,})"'), re.compile(r"“([^”]{20,})”"), re.compile(r"「([^」]{20,})」"),
    re.compile(r"(?:(?<=[\s:：])|^)'(.{20,}?)'(?=[\s.,?!;:)]|$)", re.S),
    re.compile(r"(?:(?<=[\s:：])|^)‘(.{20,}?)’(?=[\s.,?!;:)。，]|$)", re.S),
]
# A leading channel label such as "SMS:" or "电邮：" (the page already shows the category).
_LABEL_RE = re.compile(r"^(?:SMS|Text message|Email|E-mail|E-mel|Emel|Social Media(?: DM| post| message)?|"
                       r"短信|电邮|电子邮件|社交媒体(?:私信|帖子|讯息|信息)?|மின்னஞ்சல்|குறுஞ்செய்தி)\s*[:：]\s*", re.I)
# Words that show an unquoted prompt is a request about a message, not the message itself.
_REQUEST_WORDS = re.compile(
    r"\b(?:analy[sz]e|evaluate|assess|classify|determine|judge|investigate|contextuali[sz]e|generate|"
    r"json|is this a scam|scam or legit|analisis|tentukan sama ada|kenal ?pasti sama ada)\b"
    r"|判断|分析|评估|鉴定|请帮|பகுப்பாய்|மதிப்பிட|தீர்மானி|கண்டறி", re.I)


def extract_message(prompt: str, brand: str = "") -> tuple[str | None, str | None]:
    """(message, None) or (None, drop reason)."""
    text = prompt.strip()
    found = []
    for pattern in _QUOTE_RES:
        for m in pattern.finditer(text):
            segment = m.group(1).strip()
            if segment not in found:
                found.append(segment)
    if len(found) > 1:
        with_brand = [s for s in found if brand and brand in s]
        if len(with_brand) != 1:
            return None, "multiple_messages"
        found = with_brand
    if found:
        message = found[0]
    elif _REQUEST_WORDS.search(text):
        return None, "not_a_message"
    else:
        message = text
    message = _LABEL_RE.sub("", message).strip()
    return (message, None) if message else (None, "empty_message")


BRAND_PAIRS = {(name, domain) for group in generator.BRANDS.values() for name, domain in group}
_DOMAINS_BY_BRAND: dict[str, set[str]] = defaultdict(set)
for _name, _domain in BRAND_PAIRS:
    _DOMAINS_BY_BRAND[_name].add(_domain)
_DOMAIN_SHAPE = re.compile(r"^[a-z0-9][a-z0-9.-]*\.[a-z]{2,}$")


def fix_domain_in_text(text: str, wrong: str, official: str) -> str:
    """Replace exact occurrences of the wrong domain (also with a www. or http(s):// prefix) by the official
    one. A longer domain that merely contains it (shop.wrong.com, wrong.com.sg, x-wrong.com) is left alone."""
    pattern = re.compile(r"(?<![\w@.-])((?:https?://)?(?:www\.)?)" + re.escape(wrong) + r"(?![\w-]|\.\w)", re.I)
    return pattern.sub(lambda m: m.group(1) + official, text)

# Free-text red flag -> fixed tag (generator.RED_FLAGS), checked in order, at most 2 tags.
_FLAG_WORDS = [
    ("lookalike domain", ("lookalike", "look-alike", "fake domain", "fake website", "fake link", "not the official",
                          "misspell", "suspicious link", "unofficial", "domain")),
    ("request for OTP or password", ("otp", "password", "pin", "one-time", "login details", "credentials")),
    ("payment request by link", ("pay", "fee", "payment")),
    ("artificial urgency", ("urgen", "hour", "today", "immediately", "deadline", "right now", "pressure", "rush")),
    ("threat of account closure or penalty", ("clos", "lock", "suspend", "penalt", "fine", "cut off", "threat",
                                              "deactivat", "expire")),
    ("too-good-to-be-true reward", ("prize", "won", "winner", "reward", "too good", "giveaway", "free", "bonus",
                                    "high pay", "easy money")),
    ("request to move to another chat app", ("whatsapp", "telegram", "another app", "chat app", "move to")),
    ("request for gift cards or bank transfer", ("gift card", "transfer", "send money", "lend")),
]


def flag_tags_for(red_flags: list[str]) -> list[str]:
    text = " ".join(red_flags).lower()
    tags = [tag for tag, words in _FLAG_WORDS if any(w in text for w in words)]
    return tags[:2]


def prefilter(row: dict, fix_domains: bool = False) -> tuple[dict | None, str | None]:
    """(question without options, None) for a usable row, or (None, drop reason)."""
    lang = map_lang(row)
    if lang is None:
        return None, "unknown_language"
    prompt = row.get("enhanced_prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return None, "empty_message"
    key = parse_completion(row.get("enhanced_completion"))
    if key is None:
        return None, "bad_json"
    key = {_KEY_WORDS.get(k, k): v for k, v in key.items()}
    category = norm_category(key.get("category"))
    if category == "phone":
        return None, "phone_category"
    if category not in CATEGORIES:
        return None, "unknown_category"
    kind = norm_kind(key.get("kind"))
    if kind not in ("scam", "legit"):
        return None, "unknown_kind"
    brand = str(key.get("brand_name") or "").strip()
    domain = str(key.get("official_domain") or "").strip().lower()
    wrong_domain = None
    if (brand, domain) not in BRAND_PAIRS:
        official = next(iter(_DOMAINS_BY_BRAND[brand])) if len(_DOMAINS_BY_BRAND.get(brand, ())) == 1 else None
        if not (fix_domains and official and _DOMAIN_SHAPE.match(domain)):
            return None, "unknown_brand"
        wrong_domain, domain = domain, official
    message, reason = extract_message(prompt, brand)
    if message is None:
        return None, reason
    if wrong_domain:
        message = fix_domain_in_text(message, wrong_domain, domain)
    if brand not in message:
        return None, "brand_not_in_message"
    flags = key.get("red_flags") or []
    if isinstance(flags, str):
        flags = [flags]
    flags = [str(f).strip() for f in flags if str(f).strip()] if isinstance(flags, list) else []
    flags = flags[:validators.MAX_RED_FLAGS] if kind == "scam" else []
    subtype = _norm(key.get("scam_subtype") or key.get("subtype"))
    if subtype not in generator.SUBTYPES[category][kind]:
        subtype = "adaption_invented"
    difficulty = str(key.get("difficulty") or "").strip().lower()
    question = {
        "category": category, "kind": kind, "scam_subtype": subtype,
        "difficulty": difficulty if difficulty in generator.DIFFICULTIES else "easy",
        "brand_name": brand, "official_domain": domain, "message_text": message,
        "red_flags": flags, "explanation": str(key.get("explanation") or "").strip(), "lang": lang,
    }
    if wrong_domain:
        question["domain_fixed"] = True
    # Same rules as the live pipeline: only .example links (legit: official domain only) and no
    # phone number except +65 0000 0000.
    if validators._check_links(question, kind):
        return None, "real_url_or_domain"
    if validators._check_phone_numbers(message, lang):
        return None, "phone_number"
    return question, None


# ---------- the options call ----------

OPTIONS_SYSTEM = """You write the answer options for a scam-awareness quiz in Singapore for children under 14 and elderly people.
All content is FICTIONAL. Never add real company names, real phone numbers or real URLs.
The message is FIXED: never rewrite, quote at length or translate it. Output ONLY valid JSON."""

OPTIONS_USER = """The learner sees this {category} message and the line "Official domain: {official_domain}".
brand_name: {brand_name}
official_domain: {official_domain}
kind (the true answer): {kind}
Message (fixed, do not change it):
<<<
{message_text}
>>>
Answer key:
red_flags: {red_flags}
explanation: {explanation}

Write exactly 4 options. Rules:
- Exactly 2 options have verdict "scam" and exactly 2 have verdict "legit".
- Exactly ONE option is correct: its verdict is "{kind}" and its reason matches the answer key{correct_hint}.
- The 3 distractors are believable misconceptions real people hold (e.g. "the padlock means it's safe",
  "it has my name so it's real"). They must sound sensible, refer only to things in the message, and
  never praise a scam sign as a safety sign.
- The wrong option with the same verdict as the correct one must give a reason that is false or a myth,
  and must never name a real warning sign that is in the message, or two answers would be right.
- Every reason must logically support its own verdict (a "scam" reason says why it would be a scam).
- Never mention ".example" or a domain ending as evidence; every domain in this course ends in .example.
- Every reason is one short, simple sentence ({option_limit}); keep all 4 similar in length.
- {language_rule}
- Do NOT start a reason with a word meaning "scam" or "legitimate"; the app adds that label.
- correct_index is the 0-based position of the correct option. Put it at a random position.
- Optionally return "explanation": 1-2 plain sentences a child or grandparent can read (in the same
  language). Return it if the answer key's explanation is hard to read or says something not true of
  this message; otherwise leave it out.
JSON: {{"options": [{{"verdict": "scam"|"legit", "reason": str}}, x4], "correct_index": int, "explanation": str (optional)}}"""


def options_prompt(q: dict) -> str:
    lang = q["lang"]
    language_rule = ("Write every reason in English." if lang == "en" else
                     f"Write every reason in {PROMPT_NAMES[lang]}, simple everyday words. Keep the brand name, "
                     f"domains and +65 0000 0000 exactly as given, in Latin letters. JSON keys and verdict values "
                     f"stay in English.")
    return OPTIONS_USER.format(
        category=q["category"], official_domain=q["official_domain"], brand_name=q["brand_name"], kind=q["kind"],
        message_text=q["message_text"], red_flags=", ".join(q["red_flags"]) or "(none: this is a normal message)",
        explanation=q["explanation"] or "(none given)",
        correct_hint=" (name the red flags above, at most 2)" if q["kind"] == "scam" else " (a real safe trait)",
        option_limit=validators.profile(lang)["option_limit"], language_rule=language_rule,
    )


class Counters:
    def __init__(self):
        self.lock = threading.Lock()
        self.ai_calls = 0

    def add(self):
        with self.lock:
            self.ai_calls += 1


def _with_retry(fn, counters: Counters):
    """Call fn once, retrying once on an AI error. Each attempt counts as one AI call."""
    for attempt in range(2):
        counters.add()
        try:
            return fn()
        except (LLMError, checker.CheckerError):
            if attempt == 1:
                raise


def write_options(q: dict, counters: Counters) -> dict:
    """One AI call: the options for the fixed message. Returns the question with options added."""
    def call():
        with llm.language(q["lang"]):  # English -> Groq, others -> Adaption SEA-LION
            raw = llm.complete(OPTIONS_SYSTEM, options_prompt(q), config.LLM_MODEL_GENERATE)
            model = llm.model_for(config.LLM_MODEL_GENERATE)
        body = parse_completion(raw)
        if body is None:
            raise LLMError("options reply is not a JSON object")
        return body, model

    body, model = _with_retry(call, counters)
    out = {**q, "options": generator.normalize_options(body.get("options")), "correct_index": body.get("correct_index"),
           "options_model": model}
    better = body.get("explanation")
    if isinstance(better, str) and better.strip():
        out["explanation"] = better.strip()
    return out


# ---------- the pipeline ----------

def recipe_for(q: dict) -> dict:
    return {k: q[k] for k in ("category", "kind", "brand_name", "official_domain", "lang")}


def load_progress() -> dict[int, dict]:
    done = {}
    if PROGRESS_FILE.exists():
        for line in PROGRESS_FILE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                entry = json.loads(line)
                done[entry["index"]] = entry
    return done


def bank_texts() -> dict[str, list[str]]:
    """message_text of the hand-written backup bank, per language."""
    texts = {}
    for lang in LANGS:
        path = DATA_DIR / ("backup_questions.json" if lang == "en" else f"backup_questions.{lang}.json")
        items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        texts[lang] = [i["message_text"] for i in items]
    return texts


class Importer:
    def __init__(self, done: dict[int, dict], existing: dict[str, list[str]], counters: Counters,
                 options_fn=write_options, check_fn=checker.check, fix_domains=False):
        self.fix_domains = fix_domains
        self.done = done
        self.lock = threading.Lock()
        self.counters = counters
        self.options_fn = options_fn
        self.check_fn = check_fn
        # texts a new question must not nearly duplicate: the bank + questions already accepted
        self.texts = {lang: list(existing.get(lang, [])) for lang in LANGS}
        for entry in done.values():
            if entry["status"] == "kept":
                self.texts[entry["lang"]].append(entry["question"]["message_text"])

    def _duplicate(self, q: dict) -> bool:
        with self.lock:
            return bool(validators._check_duplicate(q["message_text"], self.texts[q["lang"]], q["lang"]))

    def process(self, index: int, row: dict) -> dict | None:
        """The progress entry for one row, or None when an AI error should be retried on a rerun."""
        entry = self._process(index, row)
        if entry is not None and self.fix_domains:
            entry["fix_pass"] = True
        return entry

    def _process(self, index: int, row: dict) -> dict | None:
        base, reason = prefilter(row, self.fix_domains)
        entry = {"index": index, "lang": (base or {}).get("lang") or map_lang(row)}
        if base and base.get("domain_fixed"):
            entry["domain_fixed"] = True
        if base is None:
            return {**entry, "status": "dropped", "reason": reason}
        if self._duplicate(base):  # saves the AI call
            return {**entry, "status": "dropped", "reason": "near_duplicate"}
        try:
            q = self.options_fn(base, self.counters)
        except (LLMError, checker.CheckerError) as exc:
            print(f"row {index}: options failed: {exc}", flush=True)
            return None
        with self.lock:
            errors = validators.validate(q, recipe_for(q), self.texts[q["lang"]])
        if errors:
            reason = "near_duplicate" if all("near-duplicate" in e for e in errors) else "validators"
            return {**entry, "status": "dropped", "reason": reason, "detail": "; ".join(errors)[:300]}
        try:
            verdict = _with_retry(lambda: self.check_fn(q, q["lang"]), self.counters)
        except checker.CheckerError as exc:  # e.g. best_index -1: the checker found no right answer
            return {**entry, "status": "dropped", "reason": "checker_unusable", "checked": True,
                    "checker_agrees": False, "detail": str(exc)[:300]}
        except LLMError as exc:
            print(f"row {index}: checker failed: {exc}", flush=True)
            return None
        entry["checked"] = True
        entry["checker_agrees"] = verdict["agrees"]
        if not verdict["agrees"]:
            return {**entry, "status": "dropped", "reason": "checker_disagrees", "detail": verdict["reason"][:300]}
        with self.lock:  # final duplicate check: another worker may have accepted a similar message meanwhile
            if validators._check_duplicate(q["message_text"], self.texts[q["lang"]], q["lang"]):
                return {**entry, "status": "dropped", "reason": "near_duplicate"}
            self.texts[q["lang"]].append(q["message_text"])
        return {**entry, "status": "kept", "question": to_item(q, verdict["model"])}


def to_item(q: dict, checker_model: str) -> dict:
    """The data/backup_questions*.json item shape, plus provenance."""
    return {
        "category": q["category"], "kind": q["kind"], "scam_subtype": q["scam_subtype"][:50],
        "difficulty": q["difficulty"], "brand_name": q["brand_name"], "official_domain": q["official_domain"],
        "message_text": q["message_text"], "options": q["options"], "correct_index": q["correct_index"],
        "red_flags": q["red_flags"], "flag_tags": flag_tags_for(q["red_flags"]) if q["kind"] == "scam" else [],
        "explanation": q["explanation"], "lang": q["lang"], "source": SOURCE, "generator_model": GENERATOR_MODEL,
        "options_model": q.get("options_model"), "checker_model": checker_model, "checker_agrees": True,
    }


def write_outputs(done: dict[int, dict]) -> dict[str, int]:
    by_lang = defaultdict(list)
    for index in sorted(done, key=lambda i: (bool(done[i].get("domain_fixed")), i)):  # recovered rows go last
        entry = done[index]
        if entry["status"] == "kept":
            by_lang[entry["lang"]].append(entry["question"])
    for lang in LANGS:
        output_file(lang).write_text(json.dumps(by_lang[lang], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {lang: len(by_lang[lang]) for lang in LANGS}


def build_report(rows: list[dict], done: dict[int, dict], ai_calls: int, pending: int) -> dict:
    downloaded = Counter(map_lang(r) or "unknown" for r in rows)
    kept, dropped, checked, agreed = Counter(), Counter(), Counter(), Counter()
    dropped_by_lang = defaultdict(Counter)
    for entry in done.values():
        lang = entry.get("lang") or "unknown"
        if entry["status"] == "kept":
            kept[lang] += 1
        else:
            dropped[entry["reason"]] += 1
            dropped_by_lang[lang][entry["reason"]] += 1
        if entry.get("checked"):
            checked[lang] += 1
            agreed[lang] += bool(entry.get("checker_agrees"))
    return {
        "dataset_id": DATASET_ID_FILE.read_text().strip() if DATASET_ID_FILE.exists() else None,
        "rows_downloaded": sum(downloaded.values()),
        "rows_downloaded_per_language": dict(downloaded),
        "rows_processed": len(done),
        "rows_not_finished": pending,
        "kept_per_language": {lang: kept[lang] for lang in LANGS},
        "dropped_per_reason": dict(dropped.most_common()),
        "dropped_per_language": {lang: dict(c) for lang, c in dropped_by_lang.items()},
        "checker_agreement_per_language": {
            lang: {"checked": checked[lang], "agreed": agreed[lang],
                   "rate": round(agreed[lang] / checked[lang], 3) if checked[lang] else None} for lang in LANGS},
        "ai_calls_this_run": ai_calls,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=None, help="process at most N not-yet-done rows")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--wait-minutes", type=float, default=45)
    parser.add_argument("--fix-domains", action="store_true",
                        help="reprocess rows dropped as unknown_brand: swap a wrong domain for the brand's .example one")
    parser.add_argument("--skip-download", action="store_true", help="use the existing raw.jsonl")
    args = parser.parse_args(argv)

    if not args.skip_download or not RAW_FILE.exists():
        dataset_id = DATASET_ID_FILE.read_text().strip()
        wait_for_dataset(dataset_id, args.wait_minutes)
        download(dataset_id)
    rows = read_rows()
    done = load_progress()
    before = build_report(rows, done, 0, 0) if args.fix_domains else None
    if args.fix_domains:  # only rows dropped as unknown_brand and not yet retried; everything else stays as is
        todo = [i for i in sorted(done) if done[i]["status"] == "dropped" and done[i]["reason"] == "unknown_brand"
                and not done[i].get("fix_pass")]
    else:
        todo = [i for i in range(len(rows)) if i not in done]
    if args.limit is not None:
        todo = todo[:args.limit]
    print(f"{len(rows)} rows, {len(done)} already done, processing {len(todo)}", flush=True)

    counters = Counters()
    importer = Importer(done, bank_texts(), counters, fix_domains=args.fix_domains)
    write_lock = threading.Lock()
    finished = 0

    def work(index: int) -> None:
        nonlocal finished
        entry = importer.process(index, rows[index])
        with write_lock:
            finished += 1
            if entry is not None:
                done[index] = entry
                with PROGRESS_FILE.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            if finished % 25 == 0:
                print(f"  {finished}/{len(todo)} rows, {counters.ai_calls} AI calls", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        list(pool.map(work, todo))

    kept = write_outputs(done)
    report = build_report(rows, done, counters.ai_calls, pending=len(rows) - len(done))
    previous = json.loads(REPORT_FILE.read_text(encoding="utf-8")) if REPORT_FILE.exists() else {}
    report["ai_calls_total"] = previous.get("ai_calls_total", 0) + counters.ai_calls  # over all runs
    if args.fix_domains:
        fixed = [e for e in done.values() if e.get("domain_fixed")]
        checked = [e for e in fixed if e.get("checked")]
        report["fix_domains"] = {
            "rows_reprocessed": sum(1 for e in done.values() if e.get("fix_pass")),
            "recovered_kept": sum(e["status"] == "kept" for e in fixed),
            "recovered_dropped_per_reason": dict(Counter(e["reason"] for e in fixed if e["status"] == "dropped")),
            "still_unknown_brand": sum(1 for e in done.values() if e.get("fix_pass") and e.get("reason") == "unknown_brand"),
            "kept_before": before["kept_per_language"], "kept_after": report["kept_per_language"],
            "dropped_before": before["dropped_per_reason"], "dropped_after": report["dropped_per_reason"],
            "checker_agreement_recovered": {"checked": len(checked), "agreed": sum(bool(e["checker_agrees"]) for e in checked),
                "rate": round(sum(bool(e["checker_agrees"]) for e in checked) / len(checked), 3) if checked else None},
            "ai_calls_this_run": counters.ai_calls,
        }
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Kept {kept}. AI calls made this run: {counters.ai_calls}")


if __name__ == "__main__":
    main()
