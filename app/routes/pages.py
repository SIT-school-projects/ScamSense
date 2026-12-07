"""HTML page routes: access control and template rendering (frontend-pages spec, Req 3)."""

from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import ENABLED_CATEGORIES

# --- Adapter for functions owned by B -------------------------------------
# Until app.auth / app.routes.certificates provide these, fall back to stubs:
# every visitor is anonymous and every certificate code is NOT FOUND.
try:
    from app.auth import current_user_optional
except ImportError:

    def current_user_optional(request: Request):
        return None


try:
    from app.routes.certificates import verify_lookup
except ImportError:

    def verify_lookup(code: str) -> dict:
        return {"status": "NOT FOUND"}


# Tests switch users with:
#     app.dependency_overrides[pages.current_user_optional] = lambda: some_user
# Routes depend on this module-level name directly, so B's real function keeps
# any sub-dependencies of its own. Stub verify with
#     monkeypatch.setattr(pages, "verify_lookup", fake)
# (the verify route looks it up through the module globals at call time).
# ---------------------------------------------------------------------------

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


def render(request: Request, template: str, user, status_code: int = 200, **ctx) -> HTMLResponse:
    context = {
        "user": user,
        "category_names": CATEGORY_NAMES,
        "enabled_categories": list(ENABLED_CATEGORIES),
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
    return render(request, "index.html", user)


def _guest_page(request: Request, user, template: str):
    if user is not None:
        return redirect(home_for(user))
    return render(request, template, user)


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
def verify_page(request: Request, code: str, user=CurrentUser):
    result = verify_lookup(code)
    return render(request, "verify.html", user, code=code, result=result)


# --- Learner pages ---------------------------------------------------------


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request, user=CurrentUser):
    return require_user(request, user) or render(request, "dashboard.html", user)


@router.get("/certificate", response_class=HTMLResponse)
def certificate_page(request: Request, user=CurrentUser):
    return require_user(request, user) or render(request, "certificate.html", user)


def _category_page(request: Request, user, category: str, template: str):
    # Session first, so anonymous users learn nothing about enabled categories.
    denied = require_user(request, user)
    if denied:
        return denied
    if category not in ENABLED_CATEGORIES:
        return render(request, "404.html", user, status_code=404)
    return render(request, template, user, category=category)


@router.get("/training/{category}", response_class=HTMLResponse)
def training_page(request: Request, category: str, user=CurrentUser):
    return _category_page(request, user, category, "training.html")


@router.get("/test/{category}", response_class=HTMLResponse)
def test_page(request: Request, category: str, user=CurrentUser):
    return _category_page(request, user, category, "test.html")


@router.get("/result/{attempt_id}", response_class=HTMLResponse)
def result_page(request: Request, attempt_id: int, user=CurrentUser):
    return require_user(request, user) or render(request, "result.html", user, attempt_id=attempt_id)


# --- Admin pages -----------------------------------------------------------


@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, user=CurrentUser):
    return require_admin(request, user) or render(request, "admin.html", user)


@router.get("/admin/generate", response_class=HTMLResponse)
def admin_generate_page(request: Request, user=CurrentUser):
    return require_admin(request, user) or render(request, "admin_generate.html", user)
