"""Recipe building + generator call (SPEC.md section 8, steps 1-2). Owner: A."""
import json
import random

from app import config
from app.ai import llm, prompts, validators
from app.ai.llm import complete

BRANDS = {
    "bank": [("Harbor Bank", "harborbank.example"), ("Lion Trust Bank", "liontrustbank.example"),
             ("Maple Savings", "maplesavings.example")],
    "courier": [("SwiftParcel", "swiftparcel.example"), ("QuickBox", "quickbox.example")],
    "telco": [("Horizon Mobile", "horizonmobile.example"), ("NovaTel", "novatel.example")],
    "marketplace": [("BazaarHub", "bazaarhub.example")],
    "government": [("National e-Services Portal", "eservices-portal.example")],
    "employer": [("Northgate Logistics", "northgatelogistics.example")],
    "social": [("Chirply", "chirply.example"), ("FriendSphere", "friendsphere.example")],
}

# category -> kind -> subtype -> brand groups that fit it
SUBTYPES = {
    "sms": {
        "scam": {
            "parcel_fee": ["courier"], "bank_alert": ["bank"], "govt_fine_refund": ["government"],
            "wrong_number": ["marketplace", "bank"], "job_offer": ["employer"],
            "account_expiry": ["government", "telco"], "telco_bill": ["telco"],
            "prize_draw": ["marketplace", "telco"],
        },
        "legit": {
            "appointment_reminder": ["government", "telco"], "requested_otp": ["bank"],
            "delivery_notice": ["courier"],
        },
    },
    "social_media": {
        "scam": {
            "account_takeover_phish": ["social"], "is_this_you_video": ["social"],
            "friend_money_request": ["social"], "fake_giveaway": ["marketplace", "telco"],
            "fake_support": ["bank", "marketplace", "social"], "fake_login_page": ["social"],
        },
        "legit": {
            "official_announcement": ["social", "telco"], "security_tip_post": ["bank", "social"],
            "promo_post_no_login": ["marketplace"],
        },
    },
    "email": {
        "scam": {
            "fake_invoice": ["telco", "courier", "marketplace"], "verify_account": ["bank", "marketplace"],
            "fake_prize": ["marketplace", "telco"], "boss_impersonation": ["employer"],
            "unexpected_attachment": ["courier", "employer"], "lookalike_sender": ["bank", "government"],
        },
        "legit": {
            "monthly_statement": ["bank", "telco"], "order_confirmation": ["marketplace"],
            "requested_password_reset": ["marketplace", "bank"], "hr_announcement": ["employer"],
        },
    },
}

# What each subtype's message must be, so the generator doesn't drift (SMS scams from spec section 9).
SUBTYPE_DESCRIPTIONS = {
    # SMS scam
    "parcel_fee": "parcel on hold, pay a small redelivery fee at a link",
    "bank_alert": "account locked or unusual login, verify now",
    "govt_fine_refund": "unpaid fine or tax refund, claim before a deadline",
    "wrong_number": "friendly 'wrong number' chat that steers towards an investment or romance",
    "job_offer": "easy high-paying job offer, reply to join, later asks for a deposit",
    "account_expiry": "your account expires today, update your details",
    "telco_bill": "bill overdue, service will be cut off",
    "prize_draw": "you won a prize, click to collect",
    # SMS legit
    "appointment_reminder": "reminder of an appointment the recipient booked",
    "requested_otp": "one-time password the recipient just requested, with a reminder never to share it",
    "delivery_notice": "delivery update with no payment request",
    # Social media scam
    "account_takeover_phish": "message from a friend's hijacked account with a link that steals your login",
    "is_this_you_video": "'is this you in this video?' message with a link",
    "friend_money_request": "a friend urgently asking for money or gift cards",
    "fake_giveaway": "fake giveaway post or message asking you to click or pay to claim",
    "fake_support": "fake customer-support account offering to fix a problem",
    "fake_login_page": "message pushing you to log in through a link to keep your account",
    # Social media legit
    "official_announcement": "official account posting a service announcement, no login or payment asked",
    "security_tip_post": "official account sharing a security tip",
    "promo_post_no_login": "official promotion that asks for no login, payment or personal details",
    # Email scam
    "fake_invoice": "fake invoice or payment request",
    "verify_account": "'verify your account or it will be closed' email",
    "fake_prize": "fake prize or sign-up bonus email",
    "boss_impersonation": "boss or colleague asking for an urgent transfer or gift cards",
    "unexpected_attachment": "unexpected attachment you are pushed to open",
    "lookalike_sender": "email from a sender address that imitates the real one",
    # Email legit
    "monthly_statement": "routine monthly statement, view it by logging in yourself",
    "order_confirmation": "confirmation of an order the recipient placed",
    "requested_password_reset": "password reset email the recipient just asked for",
    "hr_announcement": "routine announcement from the employer's HR team",
}

RED_FLAGS = [
    "artificial urgency", "payment request by link", "lookalike domain", "request for OTP or password",
    "too-good-to-be-true reward", "threat of account closure or penalty",
    "request to move to another chat app", "request for gift cards or bank transfer",
]
SAFE_TRAITS = [
    "no request for passwords or OTP", "no payment link", "any link is on the official domain",
    "no deadline pressure", "tells you to use the official app or type the website yourself",
    "refers to something the recipient started themselves",
]
PERSONAS = ["formal corporate", "casual friendly", "urgent/alarmed", "terse automated system message",
            "overly polite"]
DIFFICULTIES = ["easy", "medium", "hard"]


class GenerationError(RuntimeError):
    def __init__(self, message: str, raw: str | None = None):
        super().__init__(message)
        self.raw = raw


def build_recipe(category: str | None = None, difficulty: str | None = None, kind: str | None = None,
                 lang: str = "en", advisory_id: int | None = None, advisory_hint: str | None = None,
                 red_flags: list[str] | None = None) -> dict:
    """`red_flags`: for a scam that doesn't follow an advisory, use these (from RED_FLAGS, at most 2)
    instead of random ones; live tests pass the learner's most-missed flag (adaptive questions, 9 Dec)."""
    category = category or random.choice(config.MCQ_CATEGORIES)
    if category not in SUBTYPES:
        raise ValueError(f"No recipes for category {category!r}")
    kind = kind or random.choice(["scam", "legit"])
    subtype, groups = random.choice(list(SUBTYPES[category][kind].items()))
    trending = kind == "scam" and bool(advisory_hint)  # only scam questions can follow a real scam
    if trending:
        # A real scam needs a stand-in brand of the same kind (a CPF scam needs the government
        # portal, a bank scam a bank), or the trick doesn't fit and the model drifts.
        groups = [brand_group_for(advisory_hint)] or groups
    brand_name, official_domain = random.choice(BRANDS[random.choice(groups)])
    traits = RED_FLAGS if kind == "scam" else SAFE_TRAITS
    chosen = [f for f in (red_flags or []) if f in RED_FLAGS][:2] if kind == "scam" and not trending else []
    return {
        "category": category,
        "kind": kind,
        "scam_subtype": subtype,
        "difficulty": difficulty or random.choice(DIFFICULTIES),
        "brand_name": brand_name,
        "official_domain": official_domain,
        # 1-2 per question (8 Dec). A question that follows a real scam uses that scam's own red flags.
        "red_flags": (advisory_red_flags(advisory_hint) if trending else None)
                     or chosen or random.sample(traits, random.randint(1, 2)),
        "persona": random.choice(PERSONAS),
        "lang": lang,
        "advisory_id": advisory_id if trending else None,
        "advisory_hint": advisory_hint if trending else None,
    }


# Words in a real advisory -> the fictional brand group that can stand in for the impersonated party.
_GROUP_WORDS = [
    ("government", ("cpf", "singpass", "iras", "ica", "moh", "mom", "hdb", "police", "spf", "government",
                    "ministry", "court", "immigration", "tax", "customs", "official")),
    ("bank", ("bank", "dbs", "ocbc", "uob", "posb", "card", "account", "paynow", "transfer", "loan")),
    ("courier", ("parcel", "delivery", "courier", "singpost", "package", "shipment")),
    ("telco", ("singtel", "starhub", "m1", "telco", "mobile line", "sim card", "phone bill")),
    ("employer", ("job", "task", "part-time", "work from home", "employ", "salary", "recruit")),
    ("marketplace", ("carousell", "shopee", "lazada", "marketplace", "seller", "buyer", "e-commerce", "ticket")),
    ("social", ("whatsapp", "telegram", "facebook", "instagram", "tiktok", "friend", "relative", "hijack")),
]


def brand_group_for(advisory_hint: str) -> str:
    """The brand group whose words appear most in the advisory (ties: list order). Default: government."""
    text = (advisory_hint or "").lower()
    scores = [(sum(text.count(w) for w in words), -i, group) for i, (group, words) in enumerate(_GROUP_WORDS)]
    best = max(scores)
    return best[2] if best[0] > 0 else "government"


def advisory_red_flags(advisory_hint: str | None) -> list[str]:
    """Up to 2 red flags from the "Red flags:" line of advisory_hint_text(), or []."""
    for line in (advisory_hint or "").splitlines():
        if line.startswith("Red flags:"):
            flags = [f.strip() for f in line[len("Red flags:"):].split(";") if f.strip()]
            return flags[:2]
    return []


def advisory_hint_text(content: dict) -> str:
    """The English title, scam type, summary and red flags of an advisory as one block of plain data."""
    def clean(value, limit=400):
        text = " ".join(str(value or "").replace("<<<", " ").replace(">>>", " ").split())
        return text[:limit]

    flags = content.get("red_flags") if isinstance(content.get("red_flags"), list) else []
    lines = [f"Title: {clean(content.get('title'), 140)}", f"Scam type: {clean(content.get('scam_type'), 60)}",
             f"Summary: {clean(content.get('summary'))}"]
    if flags:
        lines.append("Red flags: " + "; ".join(clean(f, 160) for f in flags[:4]))
    return "\n".join(lines)


_VERDICT_PREFIX = {"scam": validators.SCAM_PREFIX, "legit": validators.LEGIT_PREFIX,
                   "legitimate": validators.LEGIT_PREFIX}


def normalize_options(options):
    """Turn the model's [{"verdict": "scam"|"legit", "reason": "..."}] into the stored strings
    "Scam: <reason>" / "Legitimate: <reason>". Plain strings (the old format) pass through, and
    anything else is left for the validators to reject. The prefix is structural and stays English."""
    if not isinstance(options, list):
        return options
    out = []
    for opt in options:
        if isinstance(opt, dict):
            prefix = _VERDICT_PREFIX.get(str(opt.get("verdict", "")).strip().lower())
            reason = opt.get("reason")
            if prefix is None or not isinstance(reason, str):
                out.append(opt)  # not a string, so "every option must be a string" fails it
            else:
                out.append(prefix + reason.strip())
        else:
            out.append(opt)
    return out


def _subtype_description(recipe: dict) -> str:
    """With a real advisory, the real scam's trick replaces the subtype's description (otherwise the
    model follows the subtype, e.g. a phone bill, and ignores the advisory)."""
    if _advisory_block(recipe):
        return "the trick of the real reported scam described under 'Real scam to imitate' below"
    return SUBTYPE_DESCRIPTIONS[recipe["scam_subtype"]]


def _advisory_block(recipe: dict) -> str:
    hint = recipe.get("advisory_hint")
    if not hint or recipe.get("kind") != "scam":
        return ""
    return prompts.ADVISORY_BLOCK.format(advisory_hint=hint, brand_name=recipe["brand_name"])


def generate(recipe: dict) -> dict:
    """Call the generator model; return the full Question JSON (section 6). Raises GenerationError."""
    lang = recipe.get("lang") or "en"
    user = prompts.GENERATOR_USER.format(
        category=recipe["category"], kind=recipe["kind"],
        subtype="real_reported_scam" if _advisory_block(recipe) else recipe["scam_subtype"],
        subtype_description=_subtype_description(recipe),
        difficulty=recipe["difficulty"], brand_name=recipe["brand_name"],
        official_domain=recipe["official_domain"], flags=", ".join(recipe["red_flags"]),
        persona=recipe["persona"],
        length_hint=prompts.length_hint(recipe["category"], validators.profile(lang)["length_factor"]),
        option_limit=validators.profile(lang)["option_limit"], language_block=prompts.language_block(lang),
        advisory_block=_advisory_block(recipe),
    )
    with llm.language(lang):  # Chinese/Malay/Tamil go to Adaption's SEA-LION
        raw = complete(prompts.GENERATOR_SYSTEM, user, config.LLM_MODEL_GENERATE)
        used_model = llm.model_for(config.LLM_MODEL_GENERATE)
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GenerationError(f"generator did not return valid JSON: {exc}", raw) from exc
    if not isinstance(body, dict):
        raise GenerationError("generator returned JSON that is not an object", raw)

    if "options" in body:
        body["options"] = normalize_options(body["options"])

    # The recipe owns these fields; the model only writes the content.
    return {
        "category": recipe["category"],
        "kind": recipe["kind"],
        "scam_subtype": recipe["scam_subtype"],
        "difficulty": recipe["difficulty"],
        "lang": lang,
        **body,
        "generator_model": used_model,
    }
