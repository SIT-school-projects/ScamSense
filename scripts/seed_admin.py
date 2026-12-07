"""Create the seed admin from ADMIN_SEED_EMAIL / ADMIN_SEED_PASSWORD.

Run:  python -m scripts.seed_admin
The seed admin has no organisation, so it can see every learner.
"""
from sqlalchemy import select

from app import config
from app.auth import hash_password
from app.db import User, get_session_factory, init_db


def main() -> None:
    if not config.ADMIN_SEED_EMAIL or not config.ADMIN_SEED_PASSWORD:
        raise SystemExit("Set ADMIN_SEED_EMAIL and ADMIN_SEED_PASSWORD in .env first.")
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
