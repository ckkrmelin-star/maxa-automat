"""Endpointy účtu: registrace, přihlášení, odhlášení, ověření e-mailu, obnova hesla, smazání.

Registrace u existujícího e-mailu vrací 409 (ne jednotnou odpověď): frontend po registraci rovnou
přihlašuje a jednotná odpověď by to znemožnila. Výčet účtů tím brzdí limit podle IP.
Maily se odesílají až po odpovědi (BackgroundTasks), takže doba odpovědi na žádost o obnovu
hesla neprozrazuje, zda účet existuje.
"""
import logging

import stripe
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.billing import zamkni_uzivatele, zrus_zakaznika
from app.ceny import nazev_produktu
from app.config import nacti_nastaveni
from app.db import db_relace_pozadavku, ted_utc
from app.deps import (
    auth_limiter,
    cilovy_mail_limiter,
    je_spravce,
    mail_limiter,
    prihlaseni_mail_limiter,
    pristupne_hry,
    vyzaduj_uzivatele,
)
from app.mailer import mail_obnovy_hesla, mail_overeni
from app.models import AuthToken, User
from app.relace import (
    nastav_relaci,
    odvolej_relaci,
    over_relaci,
    smaz_cookie,
    token_z_pozadavku,
    zneplatni_vsechny_relace,
)
from app.security import novy_jednorazovy_token, over_heslo, vyprsi_za, zahashuj_heslo, zahashuj_token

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


def _vydej_token(db: Session, user: User, kind: str, hours: float) -> str:
    """Vydá jednorázový token (uloží jen jeho hash) a vrátí ho; prošlé tokeny přitom smaže."""
    db.execute(delete(AuthToken).where(AuthToken.expires_at < ted_utc()))
    token, digest = novy_jednorazovy_token()
    db.add(AuthToken(user_id=user.id, kind=kind, token_hash=digest, expires_at=vyprsi_za(hours)))
    db.commit()
    return token


def _spotrebuj_token(db: Session, token: str, kind: str) -> User:
    """Atomicky spotřebuje jednorázový token a zneplatní ostatní tokeny stejného druhu; vrátí uživatele.

    UPDATE … WHERE used_at IS NULL RETURNING: ze dvou souběžných požadavků se stejným tokenem
    uspěje jen jeden. Neplatný, použitý nebo prošlý token → 400.
    """
    now = ted_utc()
    user_id = db.scalar(update(AuthToken).where(
        AuthToken.token_hash == zahashuj_token(token), AuthToken.kind == kind,
        AuthToken.used_at.is_(None), AuthToken.expires_at > now,
    ).values(used_at=now).returning(AuthToken.user_id))
    if user_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Odkaz je neplatný nebo vypršel.")
    db.execute(update(AuthToken).where(AuthToken.user_id == user_id, AuthToken.kind == kind,
                                       AuthToken.used_at.is_(None)).values(used_at=now))
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Účet už neexistuje.")
    return user


def _posli_overeni(db: Session, user: User, ulohy: BackgroundTasks) -> None:
    """Naplánuje ověřovací mail, pokud adresa nedostala v poslední hodině už tři."""
    klic = f"verify:{user.email}"
    if cilovy_mail_limiter.je_vycerpany(klic):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Příliš mnoho pokusů, zkuste to později.")
    cilovy_mail_limiter.zapocitej(klic)
    ulohy.add_task(mail_overeni, nacti_nastaveni(), user.email, _vydej_token(db, user, "verify", 24))


@router.post("/register", status_code=201, dependencies=[Depends(auth_limiter)])
def registrace(body: PrihlasovaciUdaje, response: Response, ulohy: BackgroundTasks,
               db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Založí účet, pošle ověřovací e-mail a rovnou přihlásí."""
    email = body.email.lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Účet s tímto e-mailem už existuje.")
    user = User(email=email, password_hash=zahashuj_heslo(body.password))
    db.add(user)
    db.commit()
    _posli_overeni(db, user, ulohy)
    nastav_relaci(response, user)
    return data_uzivatele(user)


@router.post("/login", dependencies=[Depends(auth_limiter)])
def prihlaseni(body: PrihlasovaciUdaje, response: Response, db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Přihlásí uživatele e-mailem a heslem. Neúspěšné pokusy se počítají i pro každý e-mail zvlášť."""
    email = body.email.lower()
    if prihlaseni_mail_limiter.je_vycerpany(email):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Příliš mnoho pokusů, zkuste to později.")
    user = db.scalars(select(User).where(User.email == email)).first()
    if not over_heslo(user.password_hash if user else None, body.password) or user is None:
        prihlaseni_mail_limiter.zapocitej(email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nesprávný e-mail nebo heslo.")
    prihlaseni_mail_limiter.zapomen(email)
    nastav_relaci(response, user)
    return data_uzivatele(user)


@router.post("/logout", status_code=204)
def odhlaseni(request: Request, response: Response, db: Session = Depends(db_relace_pozadavku)) -> None:
    """Zneplatní relaci na serveru (stará cookie už neplatí) a smaže cookie."""
    token, _ = token_z_pozadavku(request)
    if token and (platna := over_relaci(db, token)):
        odvolej_relaci(db, *platna)
    smaz_cookie(response)


@router.post("/logout-all", status_code=204)
def odhlaseni_vsude(response: Response, user: User = Depends(vyzaduj_uzivatele),
                    db: Session = Depends(db_relace_pozadavku)) -> None:
    """Zneplatní všechny relace uživatele na všech zařízeních."""
    zneplatni_vsechny_relace(user)
    db.commit()
    smaz_cookie(response)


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
def znovu_posli_overeni(ulohy: BackgroundTasks, user: User = Depends(vyzaduj_uzivatele),
                        db: Session = Depends(db_relace_pozadavku)) -> None:
    """Znovu pošle ověřovací e-mail, pokud ještě není potvrzený."""
    if user.email_verified_at is None:
        _posli_overeni(db, user, ulohy)


@router.post("/password-reset/request", status_code=204, dependencies=[Depends(mail_limiter)])
def zadost_o_obnovu_hesla(body: VstupMailu, ulohy: BackgroundTasks,
                          db: Session = Depends(db_relace_pozadavku)) -> None:
    """Vždy 204, aby endpoint neprozradil, které e-maily mají účet (ani limitem na adresu)."""
    email = body.email.lower()
    user = db.scalars(select(User).where(User.email == email)).first()
    klic = f"reset:{email}"
    if user is None or cilovy_mail_limiter.je_vycerpany(klic):
        return
    cilovy_mail_limiter.zapocitej(klic)
    ulohy.add_task(mail_obnovy_hesla, nacti_nastaveni(), user.email, _vydej_token(db, user, "reset", 1))


@router.post("/password-reset/confirm")
def potvrzeni_obnovy_hesla(body: VstupObnovyHesla, response: Response,
                           db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Nastaví nové heslo tokenem z odkazu a přihlásí (staré relace změna hesla zneplatní)."""
    user = _spotrebuj_token(db, body.token, "reset")
    user.password_hash = zahashuj_heslo(body.password)
    user.email_verified_at = user.email_verified_at or ted_utc()  # vlastnictví schránky se právě prokázalo
    db.commit()
    nastav_relaci(response, user)
    return data_uzivatele(user)


@router.delete("/me", status_code=204, dependencies=[Depends(auth_limiter)])
def smazani_uctu(body: VstupHesla, response: Response, user: User = Depends(vyzaduj_uzivatele),
                 db: Session = Depends(db_relace_pozadavku)) -> None:
    """Výmaz podle GDPR. Nejdřív ve Stripe zruší všechna předplatná zákazníka a zákazníka smaže.

    Když Stripe selže, účet se nesmaže (502), aby platby nepokračovaly bez účtu. Řádek uživatele
    je po celou dobu zamčený, takže souběžná objednávka počká a pak už uživatele nenajde.
    """
    if not over_heslo(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nesprávné heslo.")
    user = zamkni_uzivatele(db, user.id)
    if user is None:
        smaz_cookie(response)
        return
    if user.stripe_customer_id:
        try:
            zrus_zakaznika(nacti_nastaveni(), user.stripe_customer_id)
        except stripe.StripeError:
            db.rollback()
            log.exception("Výmaz účtu %d: zrušení zákazníka ve Stripe selhalo", user.id)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                "Předplatné se teď nepodařilo zrušit u platební brány, účet proto zůstal "
                                "beze změny. Zkuste to prosím později.") from None
    db.delete(user)
    db.commit()
    smaz_cookie(response)
