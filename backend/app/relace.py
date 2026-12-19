"""Relace v cookie: vydání, ověření, průběžné obnovení a odhlášení.

Token relace (JWT) platí APP_SESSION_TTL_HOURS. Zneplatní ho:
  - odhlášení: jeho `jti` se zapíše do tabulky revoked_sessions (do vypršení tokenu),
  - „odhlásit všude“: zvýší se users.session_version (token nese `sv`),
  - změna hesla: změní se otisk hesla (`pwf`).
Když tokenu zbývá méně než polovina platnosti, vydá se při dalším požadavku nový (klouzavé obnovení).

V produkci (Secure cookie) se cookie jmenuje `__Host-session`: prohlížeč ji přijme jen se Secure,
Path=/ a bez Domain, takže ji nepodvrhne ani subdoména. Starší cookie `session` se přechodně
přijímá a při prvním požadavku se vymění za novou; po uplynutí jedné doby platnosti od nasazení
(viz README) lze její čtení odstranit.
"""
from datetime import timedelta

from fastapi import Request, Response
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import Nastaveni, nacti_nastaveni
from app.db import ted_utc
from app.models import RevokedSession, User
from app.security import (
    SESSION_COOKIE,
    SESSION_COOKIE_HOST,
    dekoduj_token_relace,
    otisk_hesla,
    vytvor_token_relace,
)


def nazev_cookie(settings: Nastaveni) -> str:
    """Název cookie relace: s prefixem __Host- jen tam, kde je cookie Secure (produkce)."""
    return SESSION_COOKIE_HOST if settings.cookie_secure else SESSION_COOKIE


def token_z_pozadavku(request: Request) -> tuple[str | None, str | None]:
    """(token, název cookie, ze které pochází); nová cookie má přednost před starší."""
    for nazev in (SESSION_COOKIE_HOST, SESSION_COOKIE):
        if token := request.cookies.get(nazev):
            return token, nazev
    return None, None


def nastav_relaci(response: Response, user: User) -> None:
    """Vydá nový token relace do cookie (a smaže případnou cookie se starším názvem)."""
    s = nacti_nastaveni()
    token = vytvor_token_relace(user.id, user.password_hash, user.session_version or 0, s.jwt_secret,
                                s.session_ttl_hours)
    nazev = nazev_cookie(s)
    if nazev != SESSION_COOKIE:
        response.delete_cookie(SESSION_COOKIE, path="/", secure=s.cookie_secure, httponly=True, samesite="lax")
    response.set_cookie(nazev, token, max_age=s.session_ttl_hours * 3600, httponly=True,
                        secure=s.cookie_secure, samesite="lax", path="/")


def smaz_cookie(response: Response) -> None:
    """Smaže cookie relace pod oběma názvy."""
    s = nacti_nastaveni()
    for nazev in {nazev_cookie(s), SESSION_COOKIE}:
        response.delete_cookie(nazev, path="/", secure=s.cookie_secure, httponly=True, samesite="lax")


def over_relaci(db: Session, token: str) -> tuple[User, dict] | None:
    """Uživatel a obsah tokenu pro platnou relaci, jinak None.

    Neplatná je relace se špatným podpisem nebo prošlá, smazaného uživatele, se starým otiskem hesla,
    se starou verzí relací nebo odhlášená.
    """
    payload = dekoduj_token_relace(token, nacti_nastaveni().jwt_secret)
    if not payload:
        return None
    try:
        user = db.get(User, int(payload["sub"]))
    except (TypeError, ValueError):
        return None
    if user is None or payload.get("pwf") != otisk_hesla(user.password_hash):
        return None
    if payload.get("sv", 0) != (user.session_version or 0):
        return None
    jti = payload.get("jti")
    if jti and db.get(RevokedSession, str(jti)) is not None:
        return None
    return user, payload


def potrebuje_obnovu(payload: dict, nazev_cookie_pozadavku: str | None) -> bool:
    """Má se relace obnovit? Když zbývá méně než polovina platnosti, nebo přišla pod starým názvem."""
    s = nacti_nastaveni()
    if nazev_cookie_pozadavku != nazev_cookie(s):
        return True
    zbyva = int(payload.get("exp", 0)) - int(ted_utc().timestamp())
    return zbyva < s.session_ttl_hours * 3600 / 2


def odvolej_relaci(db: Session, user: User, payload: dict) -> None:
    """Zneplatní jednu relaci (podle jti); token bez jti (starší formát) zneplatní všechny relace."""
    now = ted_utc()
    db.execute(delete(RevokedSession).where(RevokedSession.expires_at < now))  # úklid prošlých
    jti = payload.get("jti")
    if jti:
        vyprsi = now + timedelta(seconds=max(0, int(payload.get("exp", 0)) - int(now.timestamp())))
        db.merge(RevokedSession(jti=str(jti), expires_at=vyprsi))
    else:
        zneplatni_vsechny_relace(user)
    db.commit()


def zneplatni_vsechny_relace(user: User) -> None:
    """„Odhlásit všude“: zvýší verzi relací uživatele (volající commituje)."""
    user.session_version = (user.session_version or 0) + 1
