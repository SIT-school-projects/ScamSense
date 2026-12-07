from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app import auth
from app.db import init_db
from app.limiter import limiter
from app.routes import admin, certificates, pages, tests, training


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # creates any missing tables
    yield


app = FastAPI(title="ScamSense", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

for r in (auth, pages, training, tests, certificates, admin):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"ok": True}
