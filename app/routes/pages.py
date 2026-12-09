"""HTML page routes: access control and template rendering (frontend-pages spec, Req 3)."""

from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from sqlalchemy.orm import Session

from app.auth import optional_user as current_user_optional
from app.config import CALL_CATEGORY, ENABLED_CATEGORIES, VERIFY_RATE_LIMIT
from app.db import get_db
from app.i18n import LANGS, jinja_client_catalog, jinja_t, lang_of, page_lang, translate
from app.limiter import limiter
from app.routes.certificates import verify_data


def verify_lookup(code: str, db: Session) -> dict:
    """B's verify_data, in the shape verify.html reads (spec.md section 7)."""
    data = verify_data(db, code)
    if data.get("status") not in ("VALID", "EXPIRED"):
        return {"status": "NOT FOUND"}
    return {
        "status": data["status"],
        "name": data.get("name"),
        "org": data.get("org"),
        "issued": data.get("issued_at"),
        "expires": data.get("expires_at"),
        "categories": data.get("categories") or [],
    }


# Tests switch users with:
#     app.dependency_overrides[pages.current_user_optional] = lambda: some_user
# and stub verify with
#     monkeypatch.setattr(pages, "verify_lookup", lambda code, db: {...})
# (the verify route looks it up through the module globals at call time).

CATEGORY_NAMES = {
    "sms": "SMS",
    "social_media": "Social Media",
    "email": "Email",
    "links": "Links",
    "phone": "Phone Call",
}

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def date_dmy(value):
    """Format a date, datetime or ISO string as '7 Dec 2026'; pass anything else through."""
    d = value
    if isinstance(value, str):
        text = value.strip()
        try:
            d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                d = date.fromisoformat(text[:10])
            except ValueError:
                return value
    if isinstance(d, (date, datetime)):
        return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"
    return value


templates.env.filters["date_dmy"] = date_dmy

# Display themes. main.js stores the choice in the "theme" cookie; the server
# renders it on <html data-theme> so there is no flash and /verify needs no JS.
THEMES = {"system": "System", "light": "Light", "dark": "Dark", "contrast": "High contrast"}


def theme_of(request: Request | None) -> str:
    value = request.cookies.get("theme") if request is not None else None
    return value if value in THEMES else "system"


templates.env.globals["theme_of"] = theme_of
templates.env.globals["THEMES"] = THEMES
templates.env.globals["lang_of"] = lang_of
templates.env.globals["LANGS"] = LANGS
templates.env.globals["t"] = jinja_t
templates.env.globals["page_lang"] = page_lang
templates.env.globals["client_catalog"] = jinja_client_catalog

router = APIRouter()

CurrentUser = Depends(current_user_optional)


def role_of(user) -> str | None:
    """Role of a User object or dict; None for anonymous."""
    if user is None:
        return None
    if isinstance(user, dict):
        return user.get("role")
    return getattr(user, "role", None)


def home_for(user) -> str:
    return "/admin" if role_of(user) == "admin" else "/dashboard"


DEVICE_BY_CATEGORY = {"sms": "tablet", "social_media": "tablet"}


def device_for(category: str | None) -> str:
    return DEVICE_BY_CATEGORY.get(category or "", "browser")


def render(request: Request, template: str, user, status_code: int = 200, **ctx) -> HTMLResponse:
    lang = ctx.get("force_lang") or lang_of(request)
    context = {
        "layout": "plain",
        "device": "browser",
        "page_title": "",
        "nav_active": "",
        "user": user,
        # Translated for the page language; page scripts also read these (base.html #category-names).
        "category_names": {k: translate(lang, f"category.{k}") or v for k, v in CATEGORY_NAMES.items()},
        "enabled_categories": list(ENABLED_CATEGORIES),
        "call_category": CALL_CATEGORY,  # the phone call simulator; not a question category
        **ctx,
    }
    return templates.TemplateResponse(request, template, context, status_code=status_code)


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def require_user(request: Request, user) -> RedirectResponse | None:
    """None when logged in, else a 303 to the login page with `next` set."""
    if user is not None:
        return None
    target = request.url.path
    if request.url.query:
        target += "?" + request.url.query
    return redirect("/login?next=" + quote(target, safe=""))


def require_admin(request: Request, user) -> RedirectResponse | None:
    denied = require_user(request, user)
    if denied:
        return denied
    if role_of(user) != "admin":
        return redirect("/dashboard")
    return None


# --- Public pages ----------------------------------------------------------


@router.get("/", response_class=HTMLResponse)
def index(request: Request, user=CurrentUser):
    if user is None:
        return redirect("/login")
    return redirect(home_for(user))


def _guest_page(request: Request, user, template: str):
    if user is not None:
        return redirect(home_for(user))
    return render(request, template, user, layout="auth")


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, user=CurrentUser):
    return _guest_page(request, user, "register.html")


@router.get("/org/register", response_class=HTMLResponse)
def org_register_page(request: Request, user=CurrentUser):
    return _guest_page(request, user, "org_register.html")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user=CurrentUser):
    return _guest_page(request, user, "login.html")


@router.get("/verify/{code}", response_class=HTMLResponse)
@limiter.limit(VERIFY_RATE_LIMIT)  # B: makes guessing certificate codes impractical
def verify_page(request: Request, code: str, user=CurrentUser, db: Session = Depends(get_db)):
    result = verify_lookup(code, db) or {"status": "NOT FOUND"}
    if result.get("status") not in ("VALID", "EXPIRED"):
        result = {"status": "NOT FOUND"}
    status_code = 404 if result.get("status") == "NOT FOUND" else 200
    # Always English, to match the English-only certificate PDF (team decision).
    return render(request, "verify.html", user, status_code=status_code, code=code, result=result,
                  force_lang="en", layout="auth")  # same sky page and card as the login page


# --- Learner pages ---------------------------------------------------------


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request, user=CurrentUser):
    return require_user(request, user) or render(
        request, "dashboard.html", user, layout="dash", page_title=translate(lang_of(request), "nav.dashboard"), nav_active="dashboard"
    )


@router.get("/certificate", response_class=HTMLResponse)
def certificate_page(request: Request, user=CurrentUser):
    return require_user(request, user) or render(
        request, "certificate.html", user, layout="dash", page_title=translate(lang_of(request), "nav.certificate"), nav_active="certificate"
    )


def _category_page(request: Request, user, category: str, template: str):
    # Session first, so anonymous users learn nothing about enabled categories.
    denied = require_user(request, user)
    if denied:
        return denied
    if category not in ENABLED_CATEGORIES:
        return render(request, "404.html", user, status_code=404)
    # Training and test pages are drawn inside the browser frame.
    return render(
        request, template, user, category=category, browser=True, device=device_for(category)
    )


@router.get("/training/{category}", response_class=HTMLResponse)
def training_page(request: Request, category: str, user=CurrentUser):
    return _category_page(request, user, category, "training.html")


@router.get("/test/{category}", response_class=HTMLResponse)
def test_page(request: Request, category: str, user=CurrentUser):
    return _category_page(request, user, category, "test.html")


@router.get("/result/{attempt_id}", response_class=HTMLResponse)
def result_page(request: Request, attempt_id: int, user=CurrentUser):
    return require_user(request, user) or render(
        request, "result.html", user, attempt_id=attempt_id, browser=True
    )


# --- Admin pages -----------------------------------------------------------


@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, user=CurrentUser):
    return require_admin(request, user) or render(
        request, "admin.html", user, layout="dash", page_title="Admin", nav_active="admin"
    )


@router.get("/admin/generate", response_class=HTMLResponse)
def admin_generate_page(request: Request, user=CurrentUser):
    return require_admin(request, user) or render(
        request,
        "admin_generate.html",
        user,
        layout="dash",
        page_title="Generate live",
        nav_active="generate",
    )
