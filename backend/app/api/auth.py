"""Account endpoints: register, login, logout, e-mail verification, password reset, deletion."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.deps import auth_limiter, has_pro, is_admin, mail_limiter, require_user
from app.mailer import reset_mail, verification_mail
from app.models import AuthToken, User
from app.security import (
    SESSION_COOKIE,
    create_session_token,
    expires_in,
    hash_password,
    hash_token,
    new_one_time_token,
    verify_password,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

PASSWORD = Field(min_length=10, max_length=256)


class Credentials(BaseModel):
    email: EmailStr
    password: str = PASSWORD


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ResetIn(TokenIn):
    password: str = PASSWORD


class PasswordIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)


def me_payload(user: User) -> dict:
    sub = user.subscription
    return {
        "email": user.email,
        "verified": user.email_verified_at is not None,
        "pro": has_pro(user),
        "plan": sub.plan if sub else None,
        "status": sub.status if sub else None,
        "valid_until": sub.valid_until.isoformat() + "Z" if sub and sub.valid_until else None,
        "can_manage_billing": bool(user.stripe_customer_id and sub and sub.stripe_subscription_id),
        "admin": is_admin(user) and user.email_verified_at is not None,
    }


def _set_session(response: Response, user: User) -> None:
    s = get_settings()
    token = create_session_token(user.id, user.password_hash, s.jwt_secret, s.session_ttl_hours)
    response.set_cookie(SESSION_COOKIE, token, max_age=s.session_ttl_hours * 3600, httponly=True,
                        secure=s.cookie_secure, samesite="lax", path="/")


def _issue_token(db: Session, user: User, kind: str, hours: float) -> str:
    token, digest = new_one_time_token()
    db.add(AuthToken(user_id=user.id, kind=kind, token_hash=digest, expires_at=expires_in(hours)))
    db.commit()
    return token


def _consume_token(db: Session, token: str, kind: str) -> User:
    row = db.scalars(select(AuthToken).where(AuthToken.token_hash == hash_token(token),
                                             AuthToken.kind == kind)).first()
    if row is None or row.used_at is not None or row.expires_at < utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Odkaz je neplatný nebo vypršel.")
    row.used_at = utcnow()
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Účet už neexistuje.")
    return user


@router.post("/register", status_code=201, dependencies=[Depends(auth_limiter)])
def register(body: Credentials, response: Response, db: Session = Depends(get_db)) -> dict:
    email = body.email.lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Účet s tímto e-mailem už existuje.")
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    verification_mail(get_settings(), user.email, _issue_token(db, user, "verify", 24))
    _set_session(response, user)
    return me_payload(user)


@router.post("/login", dependencies=[Depends(auth_limiter)])
def login(body: Credentials, response: Response, db: Session = Depends(get_db)) -> dict:
    user = db.scalars(select(User).where(User.email == body.email.lower())).first()
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nesprávný e-mail nebo heslo.")
    _set_session(response, user)
    return me_payload(user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(user: User = Depends(require_user)) -> dict:
    return me_payload(user)


@router.post("/verify")
def verify(body: TokenIn, db: Session = Depends(get_db)) -> dict:
    user = _consume_token(db, body.token, "verify")
    user.email_verified_at = user.email_verified_at or utcnow()
    db.commit()
    return {"verified": True}


@router.post("/verify/resend", status_code=204, dependencies=[Depends(mail_limiter)])
def resend_verification(user: User = Depends(require_user), db: Session = Depends(get_db)) -> None:
    if user.email_verified_at is None:
        verification_mail(get_settings(), user.email, _issue_token(db, user, "verify", 24))


@router.post("/password-reset/request", status_code=204, dependencies=[Depends(mail_limiter)])
def request_reset(body: EmailIn, db: Session = Depends(get_db)) -> None:
    """Always 204, so the endpoint does not reveal which e-mails have an account."""
    user = db.scalars(select(User).where(User.email == body.email.lower())).first()
    if user:
        reset_mail(get_settings(), user.email, _issue_token(db, user, "reset", 1))


@router.post("/password-reset/confirm")
def confirm_reset(body: ResetIn, response: Response, db: Session = Depends(get_db)) -> dict:
    user = _consume_token(db, body.token, "reset")
    user.password_hash = hash_password(body.password)
    user.email_verified_at = user.email_verified_at or utcnow()  # the inbox was just proven
    db.commit()
    _set_session(response, user)
    return me_payload(user)


@router.delete("/me", status_code=204, dependencies=[Depends(auth_limiter)])
def delete_account(body: PasswordIn, response: Response, user: User = Depends(require_user),
                   db: Session = Depends(get_db)) -> None:
    """GDPR erasure. Cancels a running Stripe subscription first."""
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nesprávné heslo.")
    sub = user.subscription
    if sub and sub.stripe_subscription_id and sub.status in ("active", "trialing", "past_due"):
        from app.billing import cancel_subscription

        cancel_subscription(get_settings(), sub.stripe_subscription_id)
    db.delete(user)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
