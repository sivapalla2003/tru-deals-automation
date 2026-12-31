"""Authentication, Argon2 password hashing, HTTP-only DB sessions, CSRF, and rate limiting."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import AdminSession, AdminUser
from app.security.secrets import constant_time_equals

_ph = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def _hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def create_session(
    db: Session,
    user: AdminUser,
    response: Response,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> AdminSession:
    settings = get_settings()
    raw_token = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = _utcnow() + timedelta(hours=settings.session_ttl_hours)

    session = AdminSession(
        user_id=user.id,
        token_hash=_hash_session_token(raw_token),
        csrf_token=csrf_token,
        user_agent=(user_agent or "")[:500] or None,
        ip_address=(ip_address or "")[:64] or None,
        expires_at=expires_at,
    )
    db.add(session)
    user.last_login_at = _utcnow()
    db.commit()
    db.refresh(session)

    cookie_secure = settings.session_cookie_secure or settings.is_production
    max_age = settings.session_ttl_hours * 3600

    # Session cookie: HTTP-only, SameSite=Lax
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    # CSRF cookie: readable by JS frontend to echo in X-CSRF-Token header
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    return session


def destroy_session(db: Session, request: Request, response: Response) -> None:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        token_hash = _hash_session_token(raw_token)
        existing = db.execute(
            select(AdminSession).where(AdminSession.token_hash == token_hash)
        ).scalar_one_or_none()
        if existing:
            db.delete(existing)
            db.commit()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> AdminSession:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    token_hash = _hash_session_token(raw_token)
    session = db.execute(
        select(AdminSession).where(AdminSession.token_hash == token_hash)
    ).scalar_one_or_none()

    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
        )

    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < _utcnow():
        db.delete(session)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired. Please log in again.",
        )

    # CSRF check on state-changing HTTP methods
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        csrf_header = request.headers.get("x-csrf-token")
        if not constant_time_equals(csrf_header, session.csrf_token):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed.",
            )

    return session


def get_current_admin(
    session: AdminSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AdminUser:
    user = db.get(AdminUser, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator account is inactive or missing.",
        )
    return user


def validate_password_strength(password: str) -> None:
    if len(password) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 10 characters long.",
        )
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_upper and has_lower and has_digit):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain uppercase letters, lowercase letters, and at least one digit.",
        )


# Simple thread-safe sliding-window rate limiter for sensitive endpoints
class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait before trying again.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()
