"""Page routing and access-control tests (frontend-pages spec, Req 1.1-1.4, 3.1-3.7)."""

from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.config import ENABLED_CATEGORIES
from app.db import get_db
from app.main import app
from app.routes import pages

DISCLAIMER = (
    "Training aid — certificate reflects course completion. "
    "When unsure, contact your bank or the official source directly."
)
TEMPLATES = Path(__file__).resolve().parent.parent / "app" / "templates"

LEARNER = SimpleNamespace(name="Lee", role="learner")
ADMIN = SimpleNamespace(name="Ada", role="admin")


@pytest.fixture
def client(monkeypatch):
    # Page tests never touch a database: verify is stubbed and get_db yields nothing.
    monkeypatch.setattr(pages, "verify_lookup", lambda code, db: cert_stub("VALID"))
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app, follow_redirects=False)
    app.dependency_overrides.clear()


def login_as(user):
    app.dependency_overrides[pages.current_user_optional] = lambda: user


# Every route from Req 3.1 with a role allowed to see it.
ALLOWED = [
    ("/register", None),
    ("/org/register", None),
    ("/login", None),
    ("/verify/ABC123", None),
    ("/dashboard", LEARNER),
    ("/certificate", LEARNER),
    ("/training/sms", LEARNER),
    ("/test/sms", LEARNER),
    ("/result/1", LEARNER),
    ("/admin", ADMIN),
    ("/admin/generate", ADMIN),
]

PROTECTED = [
    "/dashboard",
    "/certificate",
    "/training/sms",
    "/test/sms",
    "/result/1",
    "/admin",
    "/admin/generate",
]


# --- Req 3.1, 1.1: every page is served and carries the disclaimer ---------


@pytest.mark.parametrize("path,user", ALLOWED)
def test_page_served_with_disclaimer(client, path, user):
    login_as(user)
    r = client.get(path)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert DISCLAIMER in r.text


def test_404_page_has_disclaimer(client):
    login_as(LEARNER)
    r = client.get("/training/links")
    assert r.status_code == 404
    assert DISCLAIMER in r.text


# --- Req 1.2-1.4: navigation matches the role --------------------------------


def test_nav_anonymous(client, monkeypatch):
    html = get_verify(client, monkeypatch, cert_stub("VALID"))
    for href in ('href="/"', 'href="/login"', 'href="/register"'):
        assert href in html
    for absent in ('href="/dashboard"', 'href="/admin"', 'id="logout"'):
        assert absent not in html


def test_nav_learner(client):
    login_as(LEARNER)
    html = client.get("/dashboard").text
    for href in ('href="/dashboard"', 'href="/certificate"', 'id="logout"'):
        assert href in html
    for absent in ('href="/admin"', 'href="/admin/generate"', 'href="/login"'):
        assert absent not in html


def test_nav_admin(client):
    login_as(ADMIN)
    html = client.get("/admin").text
    for href in ('href="/admin"', 'href="/admin/generate"', 'id="logout"'):
        assert href in html
    for absent in ('href="/dashboard"', 'href="/login"'):
        assert absent not in html


# --- Req 3.3: anonymous users are sent to login with `next` ------------------


@pytest.mark.parametrize("path", PROTECTED)
def test_protected_redirects_to_login(client, path):
    r = client.get(path)
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=" + quote(path, safe="")


def test_protected_redirect_keeps_query_string(client):
    r = client.get("/dashboard?x=1&y=2")
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=%2Fdashboard%3Fx%3D1%26y%3D2"


def test_result_non_int_attempt_is_rejected(client):
    login_as(LEARNER)
    assert client.get("/result/abc").status_code == 422


# --- Req 3.4: learners cannot open admin pages -------------------------------


@pytest.mark.parametrize("path", ["/admin", "/admin/generate"])
def test_learner_on_admin_page_goes_to_dashboard(client, path):
    login_as(LEARNER)
    r = client.get(path)
    assert r.status_code == 303
    assert r.headers["location"] == "/dashboard"


# --- Req 3.5: disabled categories return the 404 page ------------------------


@pytest.mark.parametrize("path", ["/training/links", "/test/unknown", "/test/links"])
def test_disabled_category_is_404(client, path):
    assert "links" not in ENABLED_CATEGORIES
    login_as(LEARNER)
    r = client.get(path)
    assert r.status_code == 404
    assert "Page not found" in r.text


@pytest.mark.parametrize("category", ENABLED_CATEGORIES)
def test_enabled_categories_are_served(client, category):
    login_as(LEARNER)
    assert client.get(f"/training/{category}").status_code == 200
    assert client.get(f"/test/{category}").status_code == 200


def test_anonymous_disabled_category_goes_to_login_first(client):
    r = client.get("/test/phone")
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=%2Ftest%2Fphone"


# --- Req 3.6: verify page is public ------------------------------------------


def test_verify_is_public(client, monkeypatch):
    seen = []
    monkeypatch.setattr(pages, "verify_lookup", lambda code, db: seen.append(code) or cert_stub("VALID"))
    r = client.get("/verify/XYZ789")
    assert r.status_code == 200
    assert seen == ["XYZ789"]


# --- Req 3.7: logged-in users skip guest pages -------------------------------


@pytest.mark.parametrize("path", ["/login", "/register", "/org/register"])
@pytest.mark.parametrize("user,home", [(LEARNER, "/dashboard"), (ADMIN, "/admin")])
def test_logged_in_user_redirected_from_guest_pages(client, path, user, home):
    login_as(user)
    r = client.get(path)
    assert r.status_code == 303
    assert r.headers["location"] == home


# --- Req 3.2: every page template extends base.html --------------------------


PAGE_TEMPLATES = sorted(
    p for p in TEMPLATES.glob("*.html") if p.name != "base.html" and not p.name.startswith("_")
)


def test_page_templates_found():
    assert len(PAGE_TEMPLATES) >= 12
    assert not (TEMPLATES / "index.html").exists()  # ui-refresh Req 1.4


@pytest.mark.parametrize("template", PAGE_TEMPLATES, ids=lambda p: p.name)
def test_template_extends_base(template):
    first = template.read_text(encoding="utf-8").lstrip().splitlines()[0]
    assert first.strip() == '{% extends "base.html" %}'


# --- Req 13.1, 13.3-13.7: verify page content --------------------------------


PROOF_LABEL = "proof of training completion"
SECRET_EMAIL = "secret@example.com"


def cert_stub(status, **overrides):
    data = {
        "status": status,
        "name": "Tan Mei Ling",
        "org": "Acme Pte Ltd",
        "email": SECRET_EMAIL,
        "issued": "2026-06-07",
        "expires": "2026-12-07T00:00:00Z",
        "categories": [{"category": "sms", "score": 5}, {"category": "social_media", "score": 4}],
    }
    data.update(overrides)
    return data


def get_verify(client, monkeypatch, result, code="ABC123"):
    monkeypatch.setattr(pages, "verify_lookup", lambda c, db: result)
    r = client.get(f"/verify/{code}")
    found = isinstance(result, dict) and result.get("status") in ("VALID", "EXPIRED")
    assert r.status_code == (200 if found else 404)
    return r.text


@pytest.mark.parametrize("status,kind", [("VALID", "valid"), ("EXPIRED", "expired")])
def test_verify_found_shows_details(client, monkeypatch, status, kind):
    html = get_verify(client, monkeypatch, cert_stub(status))
    assert f"status--{kind}" in html
    assert f">{status}</span>" in html
    for text in ("Tan Mei Ling", "Acme Pte Ltd", "7 Jun 2026", "7 Dec 2026", "SMS", "Social Media", "ABC123"):
        assert text in html
    assert SECRET_EMAIL not in html  # Req 13.6
    assert PROOF_LABEL in html  # Req 13.7


def test_verify_expired_explains_renewal(client, monkeypatch):
    html = get_verify(client, monkeypatch, cert_stub("EXPIRED"))
    assert "has expired" in html


def test_verify_without_org_shows_individual_learner(client, monkeypatch):
    html = get_verify(client, monkeypatch, cert_stub("VALID", org=None))
    assert "Individual learner" in html


def test_verify_category_strings_use_display_names(client, monkeypatch):
    html = get_verify(client, monkeypatch, cert_stub("VALID", categories=["social_media", "phone"]))
    assert "Social Media" in html
    assert "Phone Call" in html


@pytest.mark.parametrize(
    "result",
    [
        {"status": "NOT FOUND"},
        None,
        # Unknown status must never be shown as a found certificate.
        cert_stub("REVOKED"),
    ],
    ids=["not-found", "none", "unknown-status"],
)
def test_verify_not_found_shows_only_status_and_code(client, monkeypatch, result):
    html = get_verify(client, monkeypatch, result, code="NOPE42")
    assert "status--not-found" in html
    assert ">NOT FOUND</span>" in html
    assert "NOPE42" in html
    for absent in ("Tan Mei Ling", "Acme Pte Ltd", "Individual learner", "7 Jun 2026", "7 Dec 2026",
                   "Social Media", SECRET_EMAIL, "REVOKED", "<dl"):
        assert absent not in html


@pytest.mark.parametrize("result", [cert_stub("VALID"), cert_stub("EXPIRED"), {"status": "NOT FOUND"}])
def test_verify_has_no_script_tags(client, monkeypatch, result):
    html = get_verify(client, monkeypatch, result)
    assert "<script" not in html.lower()  # Req 13.1


def test_verify_escapes_learner_name(client, monkeypatch):
    html = get_verify(client, monkeypatch, cert_stub("VALID", name="<b>x</b>"))
    assert "<b>x</b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html


# --- Themes: the "theme" cookie is rendered on <html data-theme> ---------------


@pytest.mark.parametrize("cookie,expected", [
    (None, "system"), ("dark", "dark"), ("light", "light"), ("contrast", "contrast"),
    ('"><script>', "system"), ("DARK", "system"),
])
def test_theme_cookie_sets_data_theme(client, cookie, expected):
    if cookie is not None:
        client.cookies.set("theme", cookie)
    html = client.get("/login").text
    assert f'<html lang="en" data-theme="{expected}">' in html
    assert f'<option value="{expected}" selected>' in html
    assert "<script>" not in html.split("</head>")[0].replace('<script src="/static/js/transitions.js"></script>', "")


def test_verify_page_uses_theme_without_picker_or_scripts(client, monkeypatch):
    client.cookies.set("theme", "contrast")
    html = get_verify(client, monkeypatch, cert_stub("VALID"))
    assert 'data-theme="contrast"' in html
    assert 'id="theme-select"' not in html
    assert "<script" not in html.lower()


# --- Language selector: the "lang" cookie is rendered on <html lang> -----------


@pytest.mark.parametrize("cookie,expected", [
    (None, "en"), ("zh", "zh"), ("ms", "ms"), ("ta", "ta"), ("fr", "en"), ('"><script>', "en"),
])
def test_lang_cookie_sets_html_lang(client, cookie, expected):
    if cookie is not None:
        client.cookies.set("lang", cookie)
    html = client.get("/login").text
    assert f'<html lang="{expected}" data-theme=' in html
    assert f'<option value="{expected}" lang="{expected}" selected>' in html
    assert html.count('id="lang-select"') == 1


def test_lang_selector_on_framed_pages(client):
    login_as(LEARNER)
    assert client.get("/training/sms").text.count('id="lang-select"') == 1


def test_verify_page_stays_english_without_selector(client, monkeypatch):
    client.cookies.set("lang", "ta")
    html = get_verify(client, monkeypatch, cert_stub("VALID"))
    assert '<html lang="en"' in html
    assert 'id="lang-select"' not in html


# --- browser-frame-scope Req 1.1-1.3, 2.1-2.3 and immersive-browser Req 1-2 ----


FRAME_MARKERS = ('class="browser"', 'class="has-browser"')

FRAMED = [("/training/sms", LEARNER), ("/test/sms", LEARNER), ("/result/1", LEARNER)]

AUTH = [("/login", None), ("/register", None), ("/org/register", None)]

DASH = [
    ("/dashboard", LEARNER),
    ("/certificate", LEARNER),
    ("/admin", ADMIN),
    ("/admin/generate", ADMIN),
]

PLAIN = AUTH + DASH


@pytest.mark.parametrize("path,user", FRAMED)
def test_framed_pages_have_browser_frame(client, path, user):
    login_as(user)
    html = client.get(path).text
    for marker in FRAME_MARKERS:
        assert marker in html


# --- immersive-browser Req 1.1-1.4, 2.1-2.2: framed layout and toolbar -------


@pytest.mark.parametrize("path,user", FRAMED)
def test_framed_pages_are_immersive(client, path, user):
    login_as(user)
    r = client.get(path)
    assert r.status_code == 200
    html = r.text
    for absent in ('class="site-header"', 'class="site-footer"',
                   'id="browser-forward"', 'id="browser-reload"', 'id="theme-select"'):
        assert absent not in html
    for present in ('class="browser__status"', 'id="browser-exit"', 'id="browser-back"',
                    'id="theme-cycle"', 'href="#main"', 'id="main"'):
        assert present in html
    # Req 1.2: the Disclaimer sits in the status bar.
    status = html.split('class="browser__status"', 1)[1].split("</p>", 1)[0]
    assert DISCLAIMER in status
    # Req 2.1: exit, back, theme, then the address bar.
    order = [html.index(s) for s in ('id="browser-exit"', 'id="browser-back"',
                                     'id="theme-cycle"', 'class="browser__address"')]
    assert order == sorted(order)


@pytest.mark.parametrize("path,user", PLAIN)
def test_plain_pages_have_no_browser_frame(client, path, user):
    login_as(user)
    r = client.get(path)
    assert r.status_code == 200
    for marker in FRAME_MARKERS:
        assert marker not in r.text
    for present in ('id="main"', 'href="#main"', 'class="site-footer'):
        assert present in r.text
    for absent in ('class="browser__status"', 'id="browser-exit"', 'id="theme-cycle"'):
        assert absent not in r.text


def test_verify_page_has_no_browser_frame(client, monkeypatch):
    html = get_verify(client, monkeypatch, cert_stub("VALID"))
    for marker in FRAME_MARKERS:
        assert marker not in html


def test_disabled_category_404_is_plain(client):
    login_as(LEARNER)
    r = client.get("/test/links")
    assert r.status_code == 404
    for marker in FRAME_MARKERS:
        assert marker not in r.text


@pytest.mark.parametrize("path,user", PLAIN)
def test_theme_picker_rendered_once(client, path, user):
    login_as(user)
    assert client.get(path).text.count('id="theme-select"') == 1


@pytest.mark.parametrize("result", [cert_stub("VALID"), {"status": "NOT FOUND"}])
def test_verify_has_no_theme_picker_or_scripts(client, monkeypatch, result):
    html = get_verify(client, monkeypatch, result)
    assert 'id="theme-select"' not in html
    assert "<script" not in html.lower()


# --- app-designs Req 7.1: page hooks the scripts rely on stay in place -------


def test_app_design_page_hooks(client):
    login_as(LEARNER)
    test_html = client.get("/test/sms").text
    for present in ('id="test-app"', 'id="test-start"', 'id="start-test"', 'id="test-questions"'):
        assert present in test_html
    assert 'id="training-root"' in client.get("/training/sms").text


# --- ui-refresh Req 1.1-1.3, 1.5: root redirect ------------------------------


@pytest.mark.parametrize("user,target", [(None, "/login"), (LEARNER, "/dashboard"), (ADMIN, "/admin")])
def test_root_redirects_by_role(client, user, target):
    login_as(user)
    r = client.get("/")
    assert r.status_code == 303
    assert r.headers["location"] == target


def test_404_page_link_text(client):
    login_as(LEARNER)
    assert "Go back to ScamSense" in client.get("/training/links").text


# --- ui-refresh Req 2.3, 2.4: auth and dash layouts --------------------------


@pytest.mark.parametrize("path,user", AUTH)
def test_auth_layout(client, path, user):
    html = client.get(path).text
    assert 'class="has-auth"' in html
    assert 'class="auth-page"' in html
    assert 'class="auth-brand"' in html
    assert 'class="site-footer auth-footer"' in html
    for absent in ('class="site-header"', 'class="dash-sidebar"', 'class="browser"'):
        assert absent not in html


@pytest.mark.parametrize("path,user", DASH)
def test_dash_layout(client, path, user):
    login_as(user)
    html = client.get(path).text
    assert 'class="has-dash"' in html
    for present in ('class="dash-panel"', 'class="dash-sidebar"', 'class="dash-top"',
                    'class="dash-title"', 'id="logout"'):
        assert present in html
    for absent in ('class="site-header"', 'class="auth-page"', 'class="browser"'):
        assert absent not in html
    # The footer with the Disclaimer sits inside the content area.
    assert html.index('class="dash-main"') < html.index('class="site-footer"')


def test_dash_sidebar_per_role(client):
    login_as(LEARNER)
    html = client.get("/dashboard").text
    for href in ('href="/dashboard#training"', 'href="/dashboard#testing"', 'href="/certificate"'):
        assert href in html
    assert 'href="/admin' not in html
    assert 'aria-current="page"' in html
    login_as(ADMIN)
    html = client.get("/admin").text
    assert 'href="/admin/generate"' in html
    assert 'href="/dashboard' not in html


def test_plain_layout_on_404_and_verify(client, monkeypatch):
    login_as(LEARNER)
    html = client.get("/training/links").text
    for present in ('class="site-header"', 'class="site-footer'):
        assert present in html
    html = get_verify(client, monkeypatch, cert_stub("VALID"))
    # Verify uses the auth layout (sky page + card, like login), 9 Dec.
    assert 'class="auth-page"' in html and 'class="site-header"' not in html


# --- ui-refresh Req 7.1, 7.2: device per category ----------------------------


@pytest.mark.parametrize("category,device", [
    ("sms", "tablet"), ("social_media", "tablet"), ("email", "browser"),
    ("links", "browser"), ("phone", "browser"), ("", "browser"), (None, "browser"),
])
def test_device_for(category, device):
    assert pages.device_for(category) == device


@pytest.mark.parametrize("category,device", [("sms", "tablet"), ("social_media", "tablet"), ("email", "browser")])
@pytest.mark.parametrize("kind", ["training", "test"])
def test_framed_category_pages_set_device(client, kind, category, device):
    login_as(LEARNER)
    assert f'<div class="browser" data-device="{device}">' in client.get(f"/{kind}/{category}").text


def test_result_page_defaults_to_browser_device(client):
    login_as(LEARNER)
    assert 'data-device="browser"' in client.get("/result/1").text


# --- ui-refresh Req 2.6, 2.9 / Property 10: page chrome invariants -----------


EVERY_PAGE = [(p, u) for p, u in ALLOWED if not p.startswith("/verify/")] + [
    ("/training/email", LEARNER),
    ("/test/social_media", LEARNER),
]


@pytest.mark.parametrize("path,user", EVERY_PAGE)
def test_disclaimer_exactly_once(client, path, user):
    login_as(user)
    assert client.get(path).text.count(DISCLAIMER) == 1


@pytest.mark.parametrize("path,user", EVERY_PAGE)
def test_theme_select_once_except_framed(client, path, user):
    login_as(user)
    html = client.get(path).text
    framed = 'class="browser"' in html
    assert html.count('id="theme-select"') == (0 if framed else 1)


@pytest.mark.parametrize("result", [cert_stub("VALID"), cert_stub("EXPIRED"), {"status": "NOT FOUND"}])
def test_verify_disclaimer_once_and_plain(client, monkeypatch, result):
    html = get_verify(client, monkeypatch, result)
    assert html.count(DISCLAIMER) == 1
    assert 'id="theme-select"' not in html
    assert 'id="lang-select"' not in html
    assert 'class="has-auth"' in html and 'class="auth-page"' in html
    assert 'class="site-header"' not in html


def test_404_disclaimer_once_and_theme_picker_once(client):
    login_as(LEARNER)
    html = client.get("/training/links").text
    assert html.count(DISCLAIMER) == 1
    assert html.count('id="theme-select"') == 1
