"""Insert obviously-fake PLACEHOLDER questions so the test flow can be tried before A's pool exists.

Run:  python -m scripts.seed_dev_questions
They are tagged generator_model='dev-placeholder'. Never use them for the demo or real evidence.
Safe to re-run (skips ones already stored).
"""
from sqlalchemy import select

from app import config
from app.db import Question, get_session_factory, init_db

BRANDS = [
    ("Harbor Bank", "harborbank.example"),
    ("SwiftParcel", "swiftparcel.example"),
    ("BazaarHub", "bazaarhub.example"),
    ("NovaTel", "novatel.example"),
]
SCAM_PER_CATEGORY = 8
LEGIT_PER_CATEGORY = 5


def build(category: str, kind: str, n: int) -> dict:
    brand, domain = BRANDS[n % len(BRANDS)]
    tag = f"[dev placeholder {category} {kind} #{n}]"
    if kind == "scam":
        text = f"{tag} {brand}: act within 1 hour or your account is closed. Verify: {domain.split('.')[0]}-verify.example/login"
        options = [
            f"Scam: the link does not match {domain} and the deadline is meant to rush you",
            "Scam: real organisations never send any message containing a link",
            f"Legitimate: it mentions {brand} by name so it must be genuine",
            "Legitimate: organisations commonly ask you to verify through links in messages",
        ]
        explanation = f"The link is not {domain} and the message uses urgency."
    else:
        text = f"{tag} {brand}: your appointment is confirmed for tomorrow. Details are in the app. No action needed."
        options = [
            "Scam: any message about an appointment is a scam",
            "Scam: the message does not include a phone number",
            "Legitimate: no urgency, no link and no request for personal details; check the official app if unsure",
            "Legitimate: it has a friendly tone, which proves it is real",
        ]
        explanation = "It asks for nothing and contains no link."
    return {
        "category": category,
        "kind": kind,
        "brand_name": brand,
        "official_domain": domain,
        "message_text": text,
        "options": options,
        "correct_index": 0 if kind == "scam" else 2,
        "red_flags": ["urgency", "lookalike link"] if kind == "scam" else [],
        "explanation": explanation,
        "scam_subtype": "bank_alert" if kind == "scam" else None,
    }


def main() -> None:
    init_db()
    added = 0
    with get_session_factory()() as db:
        for cat in config.ENABLED_CATEGORIES:
            for kind, count in (("scam", SCAM_PER_CATEGORY), ("legit", LEGIT_PER_CATEGORY)):
                for n in range(count):
                    data = build(cat, kind, n)
                    if db.scalar(select(Question.id).where(Question.message_text == data["message_text"])):
                        continue
                    db.add(Question(**data, generator_model="dev-placeholder", status="approved"))
                    added += 1
        db.commit()
    print(f"Added {added} placeholder questions.")


if __name__ == "__main__":
    main()
