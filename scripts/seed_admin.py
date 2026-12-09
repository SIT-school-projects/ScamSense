"""Create the seed admin from ADMIN_SEED_EMAIL / ADMIN_SEED_PASSWORD.

Run:  python -m scripts.seed_admin [--yes]
The seed admin has no organisation, so it can see every learner.
"""
import argparse

from sqlalchemy import select

from app import config
from app.auth import hash_password
from app.db import User, get_session_factory, init_db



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


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Create the seed admin from ADMIN_SEED_EMAIL / ADMIN_SEED_PASSWORD in the DATABASE_URL database.")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt for a non-local database")
    args = parser.parse_args(argv)
    if not config.ADMIN_SEED_EMAIL or not config.ADMIN_SEED_PASSWORD:
        raise SystemExit("Set ADMIN_SEED_EMAIL and ADMIN_SEED_PASSWORD in .env first.")
    if not confirm_target(args.yes, "Create the admin"):
        raise SystemExit("Nothing written.")
    init_db()
    with get_session_factory()() as db:
        email = config.ADMIN_SEED_EMAIL.strip().lower()
        if db.scalar(select(User).where(User.email == email)):
            print(f"{email} already exists, nothing to do.")
            return
        db.add(User(name="Admin", email=email, password_hash=hash_password(config.ADMIN_SEED_PASSWORD), role="admin"))
        db.commit()
        print(f"Created admin {email}")


if __name__ == "__main__":
    main()
