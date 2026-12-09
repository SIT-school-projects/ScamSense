"""Fetch the latest official scam advisories with Adaption and store them (manual run or cron).

    python -m scripts.refresh_advisories [--yes]

Needs DATABASE_URL, ADAPTION_API_KEY (or ADAPTION_API_KEYS) and, optionally, ADVISORY_MODEL in .env.
Writes to whatever DATABASE_URL points at (Neon = the live site).
"""
import argparse
import sys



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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Fetch the latest official scam advisories and store them in the DATABASE_URL database.")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt for a non-local database")
    args = parser.parse_args(argv)

    from app import config
    from app.ai import advisories
    from app.db import get_session_factory, init_db

    if not config.ADAPTION_API_KEYS:
        print("No API key: set ADAPTION_API_KEY in .env.")
        return 1
    if not confirm_target(args.yes, "Refresh advisories"):
        print("Nothing written.")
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
