"""Learner-facing server error texts are in the English catalog and shown in the learner's language."""
import re
from pathlib import Path

from app import i18n

ROOT = Path(__file__).resolve().parent.parent
FILES = [ROOT / "app" / "auth.py", *(ROOT / "app" / "routes" / f"{n}.py" for n in ("tests", "training", "calls", "certificates"))]
DETAIL = re.compile(r"""HTTPException\(\s*\d+\s*,\s*(?:detail\s*=\s*)?"([^"\\]*(?:\\.[^"\\]*)*)"\s*\)""")
CONSTANT = re.compile(r'^UNAVAILABLE = "([^"]+)"', re.M)  # calls.py raises HTTPException(503, UNAVAILABLE)


def raised_texts():
    found = set()
    for path in FILES:
        source = path.read_text(encoding="utf-8")
        found.update(DETAIL.findall(source))
        found.update(CONSTANT.findall(source))
    return found


def test_every_error_text_is_in_the_english_catalog():
    known = {text for key, text in i18n.catalog("en").items() if key.startswith("error.")}
    assert raised_texts() - known == set()
    assert len(raised_texts()) >= 20


def test_error_files_have_the_same_keys_in_every_language():
    keys = {k for k in i18n.catalog("en") if k.startswith("error.")}
    for lang in ("zh", "ms", "ta"):
        assert {k for k in i18n.catalog(lang) if k.startswith("error.")} == keys
        assert all(i18n.catalog(lang)[k] != i18n.catalog("en")[k] for k in keys)


def test_wrong_login_is_translated(client):
    body = {"email": "nobody@example.com", "password": "wrong-password-1"}
    assert client.post("/api/login", json=body).json()["detail"] == "Wrong email or password"
    client.cookies.set("lang", "zh")
    assert client.post("/api/login", json=body).json()["detail"] == "电子邮件或密码不对"

