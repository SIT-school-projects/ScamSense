from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routes import admin, certificates, pages, tests, training

app = FastAPI(title="ScamSense")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

for r in (pages, training, tests, certificates, admin):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"ok": True}
