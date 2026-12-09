from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import auth, config, i18n
from app.db import init_db
from app.limiter import limiter
from app.routes import admin, advisories, calls, certificates, check, pages, tests, training


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.ENVIRONMENT == "production" and len(config.SECRET_KEY) < 16:
        raise RuntimeError("SECRET_KEY must be set to a long random value in production")
    init_db()  # creates any missing tables
    yield


IS_PROD = config.ENVIRONMENT == "production"
app = FastAPI(
    title="ScamSense",
    lifespan=lifespan,
    docs_url=None if IS_PROD else "/docs",  # no public API explorer in production
    redoc_url=None,
    openapi_url=None if IS_PROD else "/openapi.json",
)
app.state.limiter = limiter


async def rate_limited(request: Request, exc: RateLimitExceeded):
    """429 as {"detail": ...} in the learner's language, with Retry-After like the other errors."""
    return JSONResponse(
        {"detail": i18n.translate(i18n.lang_of(request), "api.wait")},
        status_code=429,
        headers={"Retry-After": "60"},  # every limit is per minute
    )


app.add_exception_handler(RateLimitExceeded, rate_limited)


def _wants_html_page(request: Request) -> bool:
    return not request.url.path.startswith("/api/") and "text/html" in request.headers.get("accept", "")


def _not_found_page(request: Request):
    from app.routes.pages import render  # late: pages imports a lot

    return render(request, "404.html", None, status_code=404)


@app.exception_handler(StarletteHTTPException)
async def translated_http_error(request: Request, exc: StarletteHTTPException):
    """Error messages in the learner's language (texts listed under error.* in app/locales)."""
    if exc.status_code == 404 and _wants_html_page(request):
        return _not_found_page(request)
    if isinstance(exc.detail, str):
        exc.detail = i18n.translate_error(i18n.lang_of(request), exc.detail)
    return await http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    """A bad path value on a page (GET /result/abc) is a missing page for a browser."""
    if _wants_html_page(request):
        return _not_found_page(request)
    return await request_validation_exception_handler(request, exc)

app.mount("/static", StaticFiles(directory="app/static"), name="static")

@app.middleware("http")
async def refuse_oversized_check(request, call_next):
    """Refuse a huge /api/check upload from its Content-Length, before the body is parsed."""
    if request.method == "POST" and request.url.path == "/api/check":
        try:
            size = int(request.headers.get("content-length", "0"))
        except ValueError:
            size = 0
        if size > check.MAX_REQUEST_BYTES:
            detail = i18n.translate_error(i18n.lang_of(request), check.TOO_BIG)
            return JSONResponse({"detail": detail}, status_code=413)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


for r in (auth, pages, advisories, check, training, tests, calls, certificates, admin):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"ok": True}
