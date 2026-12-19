"""Závislosti FastAPI: přihlášený uživatel, ověřený e-mail, správce, aktivní předplatné, omezení počtu pokusů."""
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import nacti_nastaveni
from app.db import db_relace_pozadavku, ted_utc
from app.models import User
from app.security import SESSION_COOKIE, dekoduj_token_relace, otisk_hesla


def aktualni_uzivatel_nepovinne(request: Request, db: Session = Depends(db_relace_pozadavku)) -> User | None:
    """Uživatel podle cookie relace, nebo None (neplatný token, smazaný účet, změněné heslo)."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    payload = dekoduj_token_relace(token, nacti_nastaveni().jwt_secret)
    if not payload:
        return None
    try:
        user = db.get(User, int(payload["sub"]))
    except (TypeError, ValueError):
        return None
    if user is None or payload.get("pwf") != otisk_hesla(user.password_hash):
        return None
    return user


def vyzaduj_uzivatele(user: User | None = Depends(aktualni_uzivatel_nepovinne)) -> User:
    """Přihlášený uživatel, jinak 401."""
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Přihlaste se prosím.")
    return user


def vyzaduj_overeny_mail(user: User = Depends(vyzaduj_uzivatele)) -> User:
    """Uživatel s potvrzeným e-mailem, jinak 403."""
    if user.email_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Nejprve potvrďte svůj e-mail.")
    return user


def je_spravce(user: User | None) -> bool:
    """Je e-mail uživatele v seznamu APP_ADMIN_EMAILS?"""
    return bool(user and user.email.lower() in nacti_nastaveni().mnozina_mailu_spravcu)


def vyzaduj_spravce(user: User = Depends(vyzaduj_overeny_mail)) -> User:
    """Správce s ověřeným e-mailem, jinak 403."""
    if not je_spravce(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tato část je jen pro správce.")
    return user


def ma_pro(user: User | None) -> bool:
    """Má uživatel právě platné předplatné?"""
    return bool(user and user.subscription and user.subscription.je_aktivni(ted_utc()))


def vyzaduj_pro(user: User = Depends(vyzaduj_uzivatele)) -> User:
    """Uživatel s aktivním předplatným, jinak 402."""
    if not ma_pro(user):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Tato část vyžaduje předplatné.")
    return user


class OmezovacPozadavku:
    """Klouzavé okno v paměti pro každou IP klienta. Stačí pro jednu repliku API."""

    def __init__(self, limit: int, window_seconds: float):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        """Započítá pokus; po překročení limitu vyhodí 429."""
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Příliš mnoho pokusů, zkuste to později.")
        hits.append(now)
        if len(self._hits) > 10_000:  # při zneužití omezí spotřebu paměti
            self._hits.clear()

    def vynuluj(self) -> None:
        """Zapomene všechny pokusy (používají testy)."""
        self._hits.clear()


auth_limiter = OmezovacPozadavku(limit=10, window_seconds=60)
mail_limiter = OmezovacPozadavku(limit=3, window_seconds=600)
