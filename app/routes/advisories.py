"""Scam Advisory Board: public page /advisories and public JSON /api/advisories."""
import logging
from datetime import date, datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app import config
from app.ai import advisories
from app.db import get_db
from app.i18n import lang_of, translate
from app.limiter import limiter
from app.routes.pages import CurrentUser, render, role_of

log = logging.getLogger(__name__)
router = APIRouter()
LESSON_CATEGORIES = ("sms", "social_media", "email", "phone")


def format_date(lang: str, value: date | datetime | None) -> str:
    if value is None:
        return ""
    return translate(lang, "advisory.date_format", day=value.day,
                     month=translate(lang, f"advisory.month_{value.month}"), year=value.year)


def board(db: Session, lang: str) -> tuple[list[dict], datetime | None]:
    """The newest advisories in `lang`, and when the board was last refreshed. Also starts a
    background refresh when the data is old; a failure here never reaches the learner."""
    advisories.refresh_if_stale(db)
    try:
        rows = advisories.latest(db)
        newest = advisories.newest_fetch(db)
    except Exception:
        log.exception("could not read advisories")
        return [], None
    items = [v for v in (advisories.view(r, lang) for r in rows) if v]
    return items, newest


@router.get("/advisories", response_class=HTMLResponse)
@limiter.limit(config.ADVISORY_RATE_LIMIT)
def advisories_page(request: Request, user=CurrentUser, db: Session = Depends(get_db)):
    lang = lang_of(request)
    items, newest = board(db, lang)
    for item in items:
        published = date.fromisoformat(item["published_date"]) if item["published_date"] else None
        item["date_text"] = format_date(lang, published)
        item["lesson"] = item["category"] if item["category"] in LESSON_CATEGORIES else None
    learner = user is not None and role_of(user) != "admin"
    return render(request, "advisories.html", user, items=items,
                  updated_text=format_date(lang, newest),
                  layout="dash" if learner else "plain",
                  page_title=translate(lang, "nav.advisories"), nav_active="advisories")


@router.get("/api/advisories")
@limiter.limit(config.ADVISORY_RATE_LIMIT)
def advisories_api(request: Request, db: Session = Depends(get_db)):
    items, newest = board(db, lang_of(request))
    return {"advisories": items, "updated_at": newest.isoformat() if newest else None}
