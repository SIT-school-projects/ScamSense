"""Insert obviously-fake PLACEHOLDER questions so the test flow can be tried before A's pool exists.

Run:  python -m scripts.seed_dev_questions [--yes]
They are tagged generator_model='dev-placeholder'. Never use them for the demo or real evidence.
Safe to re-run (skips ones already stored).
"""
import argparse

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



def confirm_target(yes: bool, action: str, input_fn=input) -> bool:
    """Print the target DB (password hidden); ask first unless --yes or the host is local."""
    from sqlalchemy.engine import make_url

    from app import config

    try:
        url = make_url(config.DATABASE_URL)
        shown, host = url.render_as_string(hide_password=True), url.host or ""
    except Exception:
        shown, host = "(DATABASE_URL could not be read)", ""
    print(f"Target database: {shown}")
    if yes or host in ("localhost", "127.0.0.1", "::1"):
        return True
    return input_fn(f"{action} on this database? [y/N] ").strip().lower() == "y"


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


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Insert fake PLACEHOLDER questions into the DATABASE_URL database (dev only).")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt for a non-local database")
    args = parser.parse_args(argv)
    if not confirm_target(args.yes, "Insert placeholder questions"):
        raise SystemExit("Nothing written.")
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
