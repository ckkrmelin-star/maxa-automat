"""Endpointy účtu: registrace, přihlášení, odhlášení, ověření e-mailu, obnova hesla, smazání."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ceny import nazev_produktu
from app.config import nacti_nastaveni
from app.db import db_relace_pozadavku, ted_utc
from app.deps import auth_limiter, je_spravce, mail_limiter, pristupne_hry, vyzaduj_uzivatele
from app.mailer import mail_obnovy_hesla, mail_overeni
from app.models import AuthToken, User
from app.security import (
    SESSION_COOKIE,
    novy_jednorazovy_token,
    over_heslo,
    vyprsi_za,
    vytvor_token_relace,
    zahashuj_heslo,
    zahashuj_token,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

PASSWORD = Field(min_length=10, max_length=256)


class PrihlasovaciUdaje(BaseModel):
    """E-mail a heslo (názvy polí jsou kontrakt s frontendem)."""

    email: EmailStr
    password: str = PASSWORD


class VstupMailu(BaseModel):
    """Samotný e-mail (žádost o obnovu hesla)."""

    email: EmailStr


class VstupTokenu(BaseModel):
    """Jednorázový token z odkazu v e-mailu."""

    token: str = Field(min_length=10, max_length=200)


class VstupObnovyHesla(VstupTokenu):
    """Token a nové heslo."""

    password: str = PASSWORD


class VstupHesla(BaseModel):
    """Současné heslo pro potvrzení smazání účtu."""

    password: str = Field(min_length=1, max_length=256)


def data_uzivatele(user: User) -> dict:
    """Údaje o přihlášeném uživateli pro frontend (klíče JSON jsou kontrakt)."""
    now = ted_utc()
    pristup = pristupne_hry(user, now)
    return {
        "email": user.email,
        "verified": user.email_verified_at is not None,
        "pro": len(pristup) > 0,
        "pristup": pristup,
        "predplatna": [{
            "product": s.product, "name": nazev_produktu(s.product), "plan": s.plan, "status": s.status,
            "valid_until": s.valid_until.isoformat() + "Z" if s.valid_until else None,
            "active": s.je_aktivni(now),
        } for s in user.subscriptions],
        "can_manage_billing": bool(user.stripe_customer_id and any(s.stripe_subscription_id
                                                                   for s in user.subscriptions)),
        "admin": je_spravce(user) and user.email_verified_at is not None,
    }


def _nastav_relaci(response: Response, user: User) -> None:
    """Nastaví cookie relace s podepsaným tokenem."""
    s = nacti_nastaveni()
    token = vytvor_token_relace(user.id, user.password_hash, s.jwt_secret, s.session_ttl_hours)
    response.set_cookie(SESSION_COOKIE, token, max_age=s.session_ttl_hours * 3600, httponly=True,
                        secure=s.cookie_secure, samesite="lax", path="/")


def _vydej_token(db: Session, user: User, kind: str, hours: float) -> str:
    """Vydá jednorázový token (uloží jen jeho hash) a vrátí ho."""
    token, digest = novy_jednorazovy_token()
    db.add(AuthToken(user_id=user.id, kind=kind, token_hash=digest, expires_at=vyprsi_za(hours)))
    db.commit()
    return token


def _spotrebuj_token(db: Session, token: str, kind: str) -> User:
    """Ověří a spotřebuje jednorázový token; vrátí jeho uživatele, jinak 400."""
    row = db.scalars(select(AuthToken).where(AuthToken.token_hash == zahashuj_token(token),
                                             AuthToken.kind == kind)).first()
    if row is None or row.used_at is not None or row.expires_at < ted_utc():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Odkaz je neplatný nebo vypršel.")
    row.used_at = ted_utc()
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Účet už neexistuje.")
    return user


@router.post("/register", status_code=201, dependencies=[Depends(auth_limiter)])
def registrace(body: PrihlasovaciUdaje, response: Response, db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Založí účet, pošle ověřovací e-mail a rovnou přihlásí."""
    email = body.email.lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Účet s tímto e-mailem už existuje.")
    user = User(email=email, password_hash=zahashuj_heslo(body.password))
    db.add(user)
    db.commit()
    mail_overeni(nacti_nastaveni(), user.email, _vydej_token(db, user, "verify", 24))
    _nastav_relaci(response, user)
    return data_uzivatele(user)


@router.post("/login", dependencies=[Depends(auth_limiter)])
def prihlaseni(body: PrihlasovaciUdaje, response: Response, db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Přihlásí uživatele e-mailem a heslem."""
    user = db.scalars(select(User).where(User.email == body.email.lower())).first()
    if not over_heslo(user.password_hash if user else None, body.password) or user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nesprávný e-mail nebo heslo.")
    _nastav_relaci(response, user)
    return data_uzivatele(user)


@router.post("/logout", status_code=204)
def odhlaseni(response: Response) -> None:
    """Smaže cookie relace."""
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def ja(user: User = Depends(vyzaduj_uzivatele)) -> dict:
    """Údaje o přihlášeném uživateli."""
    return data_uzivatele(user)


@router.post("/verify")
def over_mail(body: VstupTokenu, db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Potvrdí e-mailovou adresu tokenem z odkazu."""
    user = _spotrebuj_token(db, body.token, "verify")
    user.email_verified_at = user.email_verified_at or ted_utc()
    db.commit()
    return {"verified": True}


@router.post("/verify/resend", status_code=204, dependencies=[Depends(mail_limiter)])
def znovu_posli_overeni(user: User = Depends(vyzaduj_uzivatele), db: Session = Depends(db_relace_pozadavku)) -> None:
    """Znovu pošle ověřovací e-mail, pokud ještě není potvrzený."""
    if user.email_verified_at is None:
        mail_overeni(nacti_nastaveni(), user.email, _vydej_token(db, user, "verify", 24))


@router.post("/password-reset/request", status_code=204, dependencies=[Depends(mail_limiter)])
def zadost_o_obnovu_hesla(body: VstupMailu, db: Session = Depends(db_relace_pozadavku)) -> None:
    """Vždy 204, aby endpoint neprozradil, které e-maily mají účet."""
    user = db.scalars(select(User).where(User.email == body.email.lower())).first()
    if user:
        mail_obnovy_hesla(nacti_nastaveni(), user.email, _vydej_token(db, user, "reset", 1))


@router.post("/password-reset/confirm")
def potvrzeni_obnovy_hesla(body: VstupObnovyHesla, response: Response,
                           db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Nastaví nové heslo tokenem z odkazu a přihlásí."""
    user = _spotrebuj_token(db, body.token, "reset")
    user.password_hash = zahashuj_heslo(body.password)
    user.email_verified_at = user.email_verified_at or ted_utc()  # vlastnictví schránky se právě prokázalo
    db.commit()
    _nastav_relaci(response, user)
    return data_uzivatele(user)


@router.delete("/me", status_code=204, dependencies=[Depends(auth_limiter)])
def smazani_uctu(body: VstupHesla, response: Response, user: User = Depends(vyzaduj_uzivatele),
                 db: Session = Depends(db_relace_pozadavku)) -> None:
    """Výmaz podle GDPR. Nejdřív zruší všechna běžící předplatná ve Stripe."""
    if not over_heslo(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nesprávné heslo.")
    from app.billing import zrus_predplatne

    for sub in user.subscriptions:
        if sub.stripe_subscription_id and sub.status in ("active", "trialing", "past_due"):
            zrus_predplatne(nacti_nastaveni(), sub.stripe_subscription_id)
    db.delete(user)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
