"""Static checks over frontend templates and JavaScript (file scans only).

Req 3.2 (every page template extends base.html) is covered by
``test_template_extends_base`` in tests/test_pages.py and is not repeated here.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "app" / "templates"
JS = ROOT / "app" / "static" / "js"
PAGES_JS = JS / "pages"

JS_FILES = sorted(JS.rglob("*.js"))
PAGE_JS_FILES = sorted(PAGES_JS.glob("*.js"))
TEMPLATE_FILES = sorted(TEMPLATES.glob("*.html"))


def _id(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_files_found():
    assert JS_FILES and PAGE_JS_FILES and TEMPLATE_FILES


# --- Req 2.5: no HTML-string insertion in JS ---------------------------------

UNSAFE_DOM = re.compile(r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b")


@pytest.mark.parametrize("path", JS_FILES, ids=_id)
def test_no_unsafe_dom_apis(path):
    hits = UNSAFE_DOM.findall(_read(path))
    assert not hits, f"{_id(path)} uses {sorted(set(hits))}"


# --- Req 1.8: only local scripts and stylesheets ------------------------------

SCRIPT_SRC = re.compile(r"<script\b[^>]*\bsrc\s*=\s*[\"']([^\"']*)[\"']", re.I)
LINK_HREF = re.compile(r"<link\b[^>]*\bhref\s*=\s*[\"']([^\"']*)[\"']", re.I)
REMOTE = re.compile(r"^(https?:)?//", re.I)


@pytest.mark.parametrize("path", TEMPLATE_FILES, ids=_id)
def test_scripts_and_links_are_local(path):
    text = _read(path)
    for src in SCRIPT_SRC.findall(text):
        assert src.startswith("/static/"), f"{_id(path)}: script src {src!r}"
    for href in LINK_HREF.findall(text):
        assert not REMOTE.match(href), f"{_id(path)}: link href {href!r}"


# --- Req 2.8: page scripts do not hardcode category keys ----------------------

# "email" is also a form field name and input type, so it is only checked in
# pages that have no email form field.
FORM_PAGES = {"register.js", "login.js", "org_register.js"}


def _category_pattern(keys):
    return re.compile(r"([\"'`])(" + "|".join(keys) + r")\1")


@pytest.mark.parametrize("path", PAGE_JS_FILES, ids=_id)
def test_no_hardcoded_category_keys(path):
    keys = ["sms", "social_media", "links", "phone"]
    if path.name not in FORM_PAGES:
        keys.append("email")
    hits = [m.group(0) for m in _category_pattern(keys).finditer(_read(path))]
    assert not hits, f"{_id(path)} hardcodes category keys {hits}"


# --- Req 1.9, 12.8: no accuracy or protection claims --------------------------

CLAIMS = re.compile(r"100%|guarantee|immune|never get scammed", re.I)


@pytest.mark.parametrize("path", TEMPLATE_FILES + JS_FILES, ids=_id)
def test_no_overclaiming_text(path):
    hits = CLAIMS.findall(_read(path))
    assert not hits, f"{_id(path)} contains {hits}"


# --- Req 10.12: the test page has no timer ------------------------------------

TIMER = re.compile(r"setInterval|countdown|count-down|timer", re.I)


@pytest.mark.parametrize(
    "path", [TEMPLATES / "test.html", PAGES_JS / "test.js"], ids=_id
)
def test_test_page_has_no_timer(path):
    hits = TIMER.findall(_read(path))
    assert not hits, f"{_id(path)} contains timer code {hits}"


# --- Req 6.7, 6.12, 8.2: single quiz loader ------------------------------------

LOADING_CSS = ROOT / "app" / "static" / "css" / "loading.css"


def test_test_js_has_quiz_loader():
    text = _read(PAGES_JS / "test.js")
    assert "loading.quiz_title" in text  # the wording is in app/locales/*/redesign.json
    assert re.search(r"role\s*:\s*[\"']status[\"']", text)
    assert "/status" in text


def test_test_js_has_no_message_skeleton():
    assert "messageSkeleton" not in _read(PAGES_JS / "test.js")


def test_loading_css_respects_reduced_motion():
    assert LOADING_CSS.is_file()
    assert "prefers-reduced-motion" in _read(LOADING_CSS)


# --- Scripts must import the translation helpers they call -------------------
# A missing import throws "t is not defined" in the browser and the page hangs on
# its loading text (training page bug, 9 Dec). Node can't catch it without a DOM.

I18N_HELPERS = ("t", "plural", "formatDate", "lang", "speechLang", "setCatalog")


def _imported_names(source):
    names = set()
    for group, _ in re.findall(r"""import\s*\{([^}]*)\}\s*from\s*["']([^"']+)["']""", source):
        names |= {n.strip().split(" as ")[-1].strip() for n in group.split(",") if n.strip()}
    return names


def test_scripts_import_the_i18n_helpers_they_use():
    missing = []
    for path in JS.rglob("*.js"):
        if path.name == "i18n.js":
            continue
        source = path.read_text(encoding="utf-8")
        code = re.sub(r"//[^\n]*", "", source)
        have = _imported_names(source) | set(re.findall(r"(?:function|const|let|var)\s+([A-Za-z_$][\w$]*)", code))
        for helper in I18N_HELPERS:
            if re.search(rf"(?<![\w.$]){helper}\(", code) and helper not in have:
                missing.append(f"{path.relative_to(JS)}: {helper}()")
    assert missing == []


CSS_FILES = sorted((ROOT / "app" / "static" / "css").glob("*.css"))


def test_no_dead_contrast_theme_css():
    for path in CSS_FILES:
        assert '[data-theme="contrast"]' not in _read(path), _id(path)


@pytest.mark.parametrize("path", TEMPLATE_FILES, ids=_id)
def test_svgs_hidden_or_labelled(path):
    for tag in re.findall(r"<svg\b[^>]*>", _read(path)):
        assert re.search(r'aria-hidden="true"|role=|aria-label', tag), f"{_id(path)}: {tag[:80]}"