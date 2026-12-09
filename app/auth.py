"""Register / login / session (argon2 hashes + signed httpOnly cookie). Owner: B."""
import re
import secrets
import string
from datetime import datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.db import Org, User, get_db
from app.limiter import limiter

router = APIRouter()

COOKIE_NAME = "ss_session"
_hasher = PasswordHasher()
# Verified against when the email is unknown, so login timing doesn't reveal which emails exist.
_DUMMY_HASH = _hasher.hash("not-a-real-password")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _serializer() -> URLSafeTimedSerializer:
    if not config.SECRET_KEY:
        raise RuntimeError("SECRET_KEY is not set.")
    return URLSafeTimedSerializer(config.SECRET_KEY, salt="session")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def set_session_cookie(response: Response, user_id: int) -> None:
    max_age = config.SESSION_DAYS * 24 * 3600
    response.set_cookie(
        COOKIE_NAME,
        _serializer().dumps({"uid": user_id}),
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=config.ENVIRONMENT == "production",
    )


def _user_from_request(request: Request, db: Session) -> User | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=config.SESSION_DAYS * 24 * 3600)
    except BadSignature:
        return None
    return db.get(User, data.get("uid"))


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    return _user_from_request(request, db)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _user_from_request(request, db)
    if user is None:
        raise HTTPException(401, "Not logged in")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admin only")
    return user


# ---------- request models ----------
# NUL and other C0 control characters (tab, newline and carriage return are fine) make Postgres fail.
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def has_control_chars(value: str) -> bool:
    return bool(CONTROL_CHARS.search(value))


def _no_control_chars(value):
    if isinstance(value, str) and has_control_chars(value):
        raise ValueError("Text contains control characters")
    return value


def _strip_names(value):
    return value.strip() if isinstance(value, str) else value


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)
    org_code: str | None = Field(default=None, max_length=40)

    _clean = field_validator("name", "email", "password", "org_code", mode="before")(_no_control_chars)
    _strip = field_validator("name", mode="before")(_strip_names)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)

    _clean = field_validator("email", "password", mode="before")(_no_control_chars)


class OrgRegisterIn(BaseModel):
    org_name: str = Field(min_length=1, max_length=200)
    admin_name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)

    _clean = field_validator("org_name", "admin_name", "email", "password", mode="before")(_no_control_chars)
    _strip = field_validator("org_name", "admin_name", mode="before")(_strip_names)


def _clean_email(email: str) -> str:
    email = email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    return email


def make_org_code(db: Session, org_name: str) -> str:
    """e.g. 'Singapore Institute of Tech' -> 'SIOT-2026' (adds a random suffix if taken)."""
    words = re.findall(r"[A-Za-z]+", org_name)
    prefix = "".join(w[0] for w in words).upper()[:4] or "ORG"
    if len(prefix) < 3 and words:
        prefix = words[0][:4].upper()
    base = f"{prefix}-{datetime.now().year}"
    code = base
    while db.scalar(select(Org).where(Org.code == code)):
        code = f"{base}-{''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(3))}"
    return code


def _commit_or_conflict(db: Session) -> None:
    """Two people registering the same email at once: the database rejects the second; answer 409, not 500."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email is already registered")


# ---------- routes ----------
@router.post("/api/register", status_code=201)
@limiter.limit(config.AUTH_RATE_LIMIT)
def register(request: Request, body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    email = _clean_email(body.email)
    org = None
    if body.org_code and body.org_code.strip():
        org = db.scalar(select(Org).where(Org.code == body.org_code.strip().upper()))
        if org is None:
            raise HTTPException(422, "Unknown organisation code")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "That email is already registered")
    user = User(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role="learner",
        org_id=org.id if org else None,
    )
    db.add(user)
    _commit_or_conflict(db)
    set_session_cookie(response, user.id)
    return {"id": user.id, "name": user.name, "role": user.role}


@router.post("/api/login")
@limiter.limit(config.AUTH_RATE_LIMIT)
def login(request: Request, body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None:
        verify_password(_DUMMY_HASH, body.password)
        raise HTTPException(401, "Wrong email or password")
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(401, "Wrong email or password")
    set_session_cookie(response, user.id)
    return {"id": user.id, "name": user.name, "role": user.role}


@router.post("/api/logout")
def logout(response: Response, user: User = Depends(current_user)):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.post("/api/org/register", status_code=201)
@limiter.limit(config.AUTH_RATE_LIMIT)
def register_org(request: Request, body: OrgRegisterIn, response: Response, db: Session = Depends(get_db)):
    email = _clean_email(body.email)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "That email is already registered")
    org = Org(name=body.org_name.strip(), code=make_org_code(db, body.org_name))
    db.add(org)
    db.flush()
    admin = User(
        name=body.admin_name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        role="admin",
        org_id=org.id,
    )
    db.add(admin)
    _commit_or_conflict(db)
    set_session_cookie(response, admin.id)
    return {"org_name": org.name, "org_code": org.code, "admin_id": admin.id}
