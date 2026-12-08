"""Plain-code rules for generated questions (SPEC.md section 8, step 3). Owner: A.

`run_rules(question, recipe, existing_texts)` returns one `{rule, passed, detail}`
per rule (used in the Generate-live trace). `validate(...)` returns just the
failure messages; an empty list means the question passed every rule.
"""
import difflib
import re

SCAM_PREFIX = "Scam: "
LEGIT_PREFIX = "Legitimate: "

REQUIRED_FIELDS = {
    "brand_name": str,
    "official_domain": str,
    "message_text": str,
    "options": list,
    "correct_index": int,
    "red_flags": list,
    "explanation": str,
}

# Values agreed 7 Dec (SPEC.md section 8, step 3); sms/email/social_media cut 8 Dec for the
# under-14 and elderly audience. links/phone are not built yet and keep the 7 Dec values.
MAX_MESSAGE_CHARS = {"sms": 250, "email": 600, "social_media": 400, "links": 320, "phone": 1500}
MAX_RED_FLAGS = 2            # each question tests 1-2 things (8 Dec)
MIN_REASON_CHARS = 15        # characters after the "Scam: " / "Legitimate: " prefix
DUPLICATE_RATIO = 0.85       # difflib similarity at/above this counts as a near-duplicate
MIN_PHONE_DIGITS = 8         # digit runs this long are treated as phone numbers

# Domain-like tokens: "swiftparcel.example", "https://a.b.example/pay", "x@bank.example".
# Not followed by "@", so the name part of an email address ("m.tan@bank.example") is skipped.
_DOMAIN_RE = re.compile(r"(?<![\w.-])(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w@-])", re.I)
# Rest of an email address's name part after a match, e.g. ".ceo@" in "david.lim.ceo@bank.example".
_EMAIL_NAME_TAIL_RE = re.compile(r"[\w.+-]*@")
# A written name with a title or initial, e.g. "Mr.Tan" or "M.Tan" (capitalised surname).
# "t.me" is still treated as a domain because "me" is lowercase.
_NAME_RE = re.compile(r"(?:Mr|Mrs|Ms|Mdm|Dr|[A-Za-z])\.[A-Z][a-z]+")
# Digit runs allowing spaces, dashes and a leading +, e.g. "+65 9123 4567".
# Runs joined to letters (tracking/reference IDs like "SP123456789") are not phone numbers.
_PHONE_RE = re.compile(r"(?<![A-Za-z0-9])\+?\d[\d\s-]{6,}\d(?![A-Za-z0-9])")
# A number labelled as a reference ("Ref: 2023-0456", "Case No. 2023-0456") is not a phone number.
# "No." alone is not enough ("phone no. 9123 4567" is still a phone number).
_REFERENCE_LABEL_RE = re.compile(
    r"\b(?:ref|reference|case|invoice|order|ticket|booking|transaction|policy|account|acct|id)"
    r"(?:\s*(?:no|number))?\s*[:.#]?\s*$", re.I)


def run_rules(question: dict, recipe: dict, existing_texts: list[str] | None = None) -> list[dict]:
    fields = _check_fields(question)
    results = [_result("All fields present", fields)]
    if fields:
        return results  # the other rules assume the shape is right

    kind = recipe["kind"]
    options = question["options"]
    count = _check_option_count(options)
    results.append(_result("4 unique options", count))
    if not count:
        results += [
            _result("2 Scam / 2 Legitimate options", _check_balance(options)),
            _result("Every option gives a reason", _check_reasons(options)),
            _result("Correct answer matches kind", _check_correct(question, kind)),
        ]
    results += [
        _result("Brand and domain match recipe", _check_recipe_match(question, recipe)),
        _result("Links use .example (legit: official domain only)", _check_links(question, kind)),
        _result("No real phone numbers", _check_phone_numbers(question["message_text"])),
        _result("Message length within limit", _check_length(question["message_text"], recipe["category"])),
        _result("At most 2 red flags", _check_red_flags(question["red_flags"])),
        _result("Not a near-duplicate", _check_duplicate(question["message_text"], existing_texts or [])),
    ]
    return results


def validate(question: dict, recipe: dict, existing_texts: list[str] | None = None) -> list[str]:
    return [r["detail"] for r in run_rules(question, recipe, existing_texts) if not r["passed"]]


def _result(rule: str, errors: list[str]) -> dict:
    return {"rule": rule, "passed": not errors, "detail": "; ".join(errors) or None}


def _check_fields(q: dict) -> list[str]:
    if not isinstance(q, dict):
        return ["question is not a JSON object"]
    errors = []
    for name, typ in REQUIRED_FIELDS.items():
        if name not in q:
            errors.append(f"missing field: {name}")
        elif not isinstance(q[name], typ) or (typ is int and isinstance(q[name], bool)):
            errors.append(f"field {name} should be {typ.__name__}")
        elif typ is str and not q[name].strip():
            errors.append(f"field {name} is empty")
    return errors


def _check_option_count(options: list) -> list[str]:
    if len(options) != 4:
        return [f"expected 4 options, got {len(options)}"]
    if not all(isinstance(o, str) for o in options):
        return ["every option must be a string"]
    if len({o.strip().lower() for o in options}) != 4:
        return ["options are not unique"]
    return []


def _check_balance(options: list[str]) -> list[str]:
    scam = sum(o.startswith(SCAM_PREFIX) for o in options)
    legit = sum(o.startswith(LEGIT_PREFIX) for o in options)
    if scam != 2 or legit != 2:
        return [f"need exactly 2 'Scam: ' and 2 'Legitimate: ' options, got {scam} and {legit}"]
    return []


def _check_reasons(options: list[str]) -> list[str]:
    errors = []
    for i, opt in enumerate(options):
        for prefix in (SCAM_PREFIX, LEGIT_PREFIX):
            if opt.startswith(prefix) and len(opt[len(prefix):].strip()) < MIN_REASON_CHARS:
                errors.append(f"option {i} reason is too short")
    return errors


def _check_correct(q: dict, kind: str) -> list[str]:
    idx = q["correct_index"]
    if not 0 <= idx <= 3:
        return [f"correct_index {idx} is not in 0-3"]
    expected = SCAM_PREFIX if kind == "scam" else LEGIT_PREFIX
    if not q["options"][idx].startswith(expected):
        return [f"correct option must start with {expected.strip()!r} for kind={kind}"]
    return []


def _check_recipe_match(q: dict, recipe: dict) -> list[str]:
    errors = []
    if q["brand_name"] != recipe["brand_name"]:
        errors.append(f"brand_name {q['brand_name']!r} does not match recipe {recipe['brand_name']!r}")
    if q["official_domain"].lower() != recipe["official_domain"].lower():
        errors.append(f"official_domain {q['official_domain']!r} does not match recipe")
    return errors


def _check_links(q: dict, kind: str) -> list[str]:
    errors = []
    official = q["official_domain"].lower()
    text = q["message_text"]
    hosts = {m.group(1).lower() for m in _DOMAIN_RE.finditer(text)
             if not _NAME_RE.fullmatch(m.group(0)) and not _EMAIL_NAME_TAIL_RE.match(text, m.end())}
    for host in sorted(hosts):
        if not host.endswith(".example"):
            errors.append(f"link/domain {host!r} does not use the .example suffix")
        elif kind == "legit" and host != official and not host.endswith("." + official):
            errors.append(f"legit message uses {host!r}, which is not {official} or a subdomain of it")
    return errors


def _check_phone_numbers(text: str) -> list[str]:
    errors = []
    for m in _PHONE_RE.finditer(text):
        match = m.group(0)
        if _REFERENCE_LABEL_RE.search(text[max(0, m.start() - 20):m.start()]):
            continue
        digits = re.sub(r"\D", "", match)
        # Allowed: clearly fake numbers such as "+65 0000 0000" (country code + zeros).
        local = digits[2:] if match.startswith("+") else digits
        if len(digits) >= MIN_PHONE_DIGITS and set(local) != {"0"}:
            errors.append(f"possible real phone number: {match.strip()!r}")
    return errors


def _check_length(text: str, category: str) -> list[str]:
    limit = MAX_MESSAGE_CHARS.get(category)
    if limit is None:
        return [f"unknown category {category!r}"]
    if len(text) >= limit:
        return [f"message is {len(text)} chars; {category} limit is under {limit}"]
    return []


def _check_red_flags(flags: list) -> list[str]:
    if len(flags) > MAX_RED_FLAGS:
        return [f"{len(flags)} red flags; a question tests at most {MAX_RED_FLAGS}"]
    return []


def _check_duplicate(text: str, existing_texts: list[str]) -> list[str]:
    norm = " ".join(text.lower().split())
    for other in existing_texts:
        ratio = difflib.SequenceMatcher(None, norm, " ".join(other.lower().split())).ratio()
        if ratio >= DUPLICATE_RATIO:
            return [f"near-duplicate of an existing question (similarity {ratio:.2f})"]
    return []
