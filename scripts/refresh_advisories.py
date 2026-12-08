"""Fetch the latest official scam advisories with Adaption and store them (manual run or cron).

    python -m scripts.refresh_advisories

Needs DATABASE_URL, ADAPTION_API_KEY (or ADAPTION_API_KEYS) and, optionally, ADVISORY_MODEL in .env.
Writes to whatever DATABASE_URL points at (Neon = the live site).
"""
import sys

from app import config
from app.ai import advisories
from app.db import get_session_factory, init_db


def main() -> int:
    if not config.ADAPTION_API_KEYS:
        print("No API key: set ADAPTION_API_KEY in .env.")
        return 1
    init_db()
    with get_session_factory()() as db:
        try:
            count = advisories.refresh(db)
        except Exception as exc:
            print(f"Refresh failed: {exc}")
            return 1
    print(f"Saved {count} advisories.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
