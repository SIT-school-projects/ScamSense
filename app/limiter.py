"""Shared rate limiter (keyed by client IP), plus a per-learner key."""
from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

SESSION_COOKIE = "ss_session"  # same as app.auth.COOKIE_NAME (not imported, to avoid a cycle)


def learner_key(request: Request) -> str:
    """Rate-limit per learner (session cookie), so a class sharing one school IP isn't blocked."""
    return request.cookies.get(SESSION_COOKIE) or get_remote_address(request)
