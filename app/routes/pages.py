"""HTML pages. B wires the routes and access rules; C owns the templates."""
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import optional_user
from app import config
from app.db import User, get_db
from app.limiter import limiter
from app.routes.certificates import verify_data
from app.routes.training import check_category

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _render(request: Request, name: str, user: User | None = None, **ctx) -> HTMLResponse:
    return templates.TemplateResponse(request, name, {"user": user, **ctx})


def _login_redirect() -> RedirectResponse:
    return RedirectResponse("/login", status_code=303)


# ----- public -----
@router.get("/", response_class=HTMLResponse)
def index(request: Request, user: User | None = Depends(optional_user)):
    return _render(request, "index.html", user)


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, user: User | None = Depends(optional_user)):
    return _render(request, "register.html", user)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: User | None = Depends(optional_user)):
    return _render(request, "login.html", user)


@router.get("/verify/{code}", response_class=HTMLResponse)
@limiter.limit(config.VERIFY_RATE_LIMIT)
def verify_page(code: str, request: Request, db: Session = Depends(get_db)):
    data = verify_data(db, code)
    return templates.TemplateResponse(
        request, "verify.html", {"user": None, "code": code, "cert": data}, status_code=404 if data["status"] == "NOT_FOUND" else 200
    )


# ----- learner pages (login required; the page's own JS calls /api/*) -----
@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, user: User | None = Depends(optional_user)):
    if user is None:
        return _login_redirect()
    return _render(request, "dashboard.html", user)


@router.get("/training/{category}", response_class=HTMLResponse)
def training_page(category: str, request: Request, user: User | None = Depends(optional_user)):
    if user is None:
        return _login_redirect()
    check_category(category)
    return _render(request, "training.html", user, category=category)


@router.get("/test/{category}", response_class=HTMLResponse)
def test_page(category: str, request: Request, user: User | None = Depends(optional_user)):
    if user is None:
        return _login_redirect()
    check_category(category)
    return _render(request, "test.html", user, category=category)


@router.get("/result/{attempt_id}", response_class=HTMLResponse)
def result_page(attempt_id: int, request: Request, user: User | None = Depends(optional_user)):
    if user is None:
        return _login_redirect()
    return _render(request, "result.html", user, attempt_id=attempt_id)


@router.get("/certificate", response_class=HTMLResponse)
def certificate_page(request: Request, user: User | None = Depends(optional_user)):
    if user is None:
        return _login_redirect()
    return _render(request, "certificate.html", user)


# ----- admin pages -----
@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, user: User | None = Depends(optional_user)):
    if user is None:
        return _login_redirect()
    if user.role != "admin":
        return RedirectResponse("/dashboard", status_code=303)
    return _render(request, "admin.html", user)


@router.get("/admin/generate", response_class=HTMLResponse)
def admin_generate_page(request: Request, user: User | None = Depends(optional_user)):
    if user is None:
        return _login_redirect()
    if user.role != "admin":
        return RedirectResponse("/dashboard", status_code=303)
    return _render(request, "admin_generate.html", user)
