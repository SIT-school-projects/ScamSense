"""--help on the DB-writing scripts must print usage and exit without touching the database."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ["refresh_advisories", "seed_backup", "seed_admin", "seed_dev_questions", "seed_demo_org"]


@pytest.mark.parametrize("name", SCRIPTS)
def test_help_exits_without_database(name):
    env = {**os.environ, "DATABASE_URL": "postgresql+psycopg2://x:y@127.0.0.1:1/none"}
    result = subprocess.run(
        [sys.executable, "-m", f"scripts.{name}", "--help"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "usage" in result.stdout.lower()
    assert "Target database" not in result.stdout