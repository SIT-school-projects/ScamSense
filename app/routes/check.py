"""Is this a scam? Public page /check and POST /api/check (see app/ai/scan.py).

Nothing the person sends is stored or logged, and nothing is written to the database.
"""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import advisories, llm, scan
from app.auth import has_control_chars
from app.db import Advisory, get_db
from app.i18n import lang_of, translate
from app.limiter import limiter
from app.routes.pages import CurrentUser, render, role_of

log = logging.getLogger(__name__)
router = APIRouter()

# Whole request (one 4 MB screenshot plus the text and multipart framing). Larger is refused
# from the Content-Length header, before the body is read (see app/main.py).
MAX_REQUEST_BYTES = 5 * 1024 * 1024
TOO_BIG = "The screenshot is too big. Please use one under 4 MB."


@router.get("/check", response_class=HTMLResponse)
def check_page(request: Request, user=CurrentUser):
    learner = user is not None and role_of(user) != "admin"
    return render(request, "check.html", user, layout="dash" if learner else "plain",
                  page_title=translate(lang_of(request), "check.title"), nav_active="",
                  check_active=True, max_text=scan.MAX_TEXT,
                  max_image_mb=scan.MAX_IMAGE_BYTES // (1024 * 1024))


def _advisory_view(db: Session, url: str | None, lang: str) -> dict | None:
    if not url:
        return None
    try:
        row = db.scalar(select(Advisory).where(Advisory.source_url == url))
        item = advisories.view(row, lang) if row else None
    except Exception:
        log.exception("could not read advisory")
        return None
    if not item:
        return None
    return {"title": item.get("title", ""), "summary": item.get("summary", ""),
            "source_url": item["source_url"], "lang": item["lang"]}


@router.post("/api/check")
@limiter.limit(scan.RATE_LIMIT)
def check_api(request: Request, text: str = Form(""), image: UploadFile | None = File(None),
              db: Session = Depends(get_db)):
    lang = lang_of(request)
    text = (text or "").strip()
    if has_control_chars(text):
        raise HTTPException(422, "Please remove unusual control characters and try again.")
    if len(text) > scan.MAX_TEXT:
        raise HTTPException(400, "The message is too long. Paste the first 2000 characters.")
    picture = None
    if image is not None and image.filename:
        data = image.file.read(scan.MAX_IMAGE_BYTES + 1)
        if len(data) > scan.MAX_IMAGE_BYTES:
            raise HTTPException(413, TOO_BIG)
        mime = scan.image_type(data)
        if not data or mime is None:
            raise HTTPException(400, "Please upload a PNG, JPEG or WebP screenshot.")
        picture = (mime, data)
    if not text and picture is None:
        raise HTTPException(422, "Paste a message or add a screenshot to check.")
    if not scan.available():
        raise HTTPException(503, "The scam checker is not available right now. Please try again later.")
    try:
        result = scan.check(db, lang, text, picture)
    except (llm.LLMError, scan.ScanError) as exc:
        log.warning("scam check failed: %s", exc.__class__.__name__)  # never the message or the reply
        raise HTTPException(502, "We could not check this message. Please try again.") from None
    category = result["category"]
    return {
        "verdict": result["verdict"],
        "category": category,
        "signs": result["signs"],
        "what_to_do": result["what_to_do"],
        "advisory": _advisory_view(db, result["advisory_url"], lang),
        "lesson": category if category in scan.LESSON_CATEGORIES else None,
        "read_text": result["read_text"] if picture else "",
        "links": result["links"],
        "phones": result["phones"],
    }
