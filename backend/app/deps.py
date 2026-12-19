"""FastAPI dependencies: current user, verified e-mail, admin, active subscription, rate limits."""
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.models import User
from app.security import SESSION_COOKIE, decode_session_token, password_fingerprint


def current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    payload = decode_session_token(token, get_settings().jwt_secret)
    if not payload:
        return None
    try:
        user = db.get(User, int(payload["sub"]))
    except (TypeError, ValueError):
        return None
    if user is None or payload.get("pwf") != password_fingerprint(user.password_hash):
        return None
    return user


def require_user(user: User | None = Depends(current_user_optional)) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Přihlaste se prosím.")
    return user


def require_verified(user: User = Depends(require_user)) -> User:
    if user.email_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nejprve potvrďte svůj e-mail.")
    return user


def is_admin(user: User | None) -> bool:
    return bool(user and user.email.lower() in get_settings().admin_email_set)


def require_admin(user: User = Depends(require_verified)) -> User:
    if not is_admin(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tato část je jen pro správce.")
    return user


def has_pro(user: User | None) -> bool:
    return bool(user and user.subscription and user.subscription.is_active(utcnow()))


def require_pro(user: User = Depends(require_user)) -> User:
    if not has_pro(user):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Tato část vyžaduje předplatné.")
    return user


class RateLimiter:
    """In-memory sliding window per client IP. Good enough for a single API replica."""

    def __init__(self, limit: int, window_seconds: float):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Příliš mnoho pokusů, zkuste to později.")
        hits.append(now)
        if len(self._hits) > 10_000:  # bound memory under abuse
            self._hits.clear()

    def reset(self) -> None:
        self._hits.clear()


auth_limiter = RateLimiter(limit=10, window_seconds=60)
mail_limiter = RateLimiter(limit=3, window_seconds=600)
