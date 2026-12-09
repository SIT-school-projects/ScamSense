"""Every HTML page renders (200) in every language and loads its own page script.

tests/test_pages.py checks access rules in English. This adds the language x page grid and the
script tag, so a template that stops loading its script (the page would sit on "Loading...")
is caught. The scripts themselves are run by tests/js/pages_smoke.test.js. No database is used.
"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app
from app.routes import pages

LEARNER = SimpleNamespace(name="Lee", role="learner")
ADMIN = SimpleNamespace(name="Ada", role="admin")
LANGS = ["en", "zh", "ms", "ta"]

# (path, user, page script that must be loaded, or None for a page without one)
PAGES = [
    ("/register", None, "register.js"),
    ("/org/register", None, "org_register.js"),
    ("/login", None, "login.js"),
    ("/dashboard", LEARNER, "dashboard.js"),
    ("/certificate", LEARNER, "certificate.js"),
    ("/check", LEARNER, "check.js"),
    ("/training/sms", LEARNER, "training.js"),
    ("/training/social_media", LEARNER, "training.js"),
    ("/training/email", LEARNER, "training.js"),
    ("/training/phone", LEARNER, "training.js"),
    ("/test/sms", LEARNER, "test.js"),
    ("/test/email", LEARNER, "test.js"),
    ("/test/phone", LEARNER, "call.js"),
    ("/result/1", LEARNER, "result.js"),
    ("/admin", ADMIN, "admin.js"),
    ("/admin/generate", ADMIN, "admin_generate.js"),
]


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app, follow_redirects=False)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("path,user,script", PAGES)
def test_page_renders_with_its_script(client, path, user, script, lang):
    app.dependency_overrides[pages.current_user_optional] = lambda: user
    client.cookies.set("lang", lang)
    r = client.get(path)
    assert r.status_code == 200, r.text[:300]
    assert r.headers["content-type"].startswith("text/html")
    assert f'/static/js/pages/{script}"' in r.text
    # the other page scripts must not be loaded (test.html picks call.js or test.js by category)
    others = {"call.js", "test.js"} - {script}
    if script in {"call.js", "test.js"}:
        for other in others:
            assert f"/static/js/pages/{other}" not in r.text
    assert f'<html lang="{lang}"' in r.text
    assert 'id="i18n"' in r.text and 'id="category-names"' in r.text
