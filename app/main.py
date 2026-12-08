from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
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
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(StarletteHTTPException)
async def translated_http_error(request: Request, exc: StarletteHTTPException):
    """Error messages in the learner's language (texts listed under error.* in app/locales)."""
    if isinstance(exc.detail, str):
        exc.detail = i18n.translate_error(i18n.lang_of(request), exc.detail)
    return await http_exception_handler(request, exc)

app.mount("/static", StaticFiles(directory="app/static"), name="static")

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
