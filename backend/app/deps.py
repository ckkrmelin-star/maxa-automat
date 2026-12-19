"""Závislosti FastAPI: přihlášený uživatel, ověřený e-mail, správce, přístup ke hře, omezení počtu pokusů."""
import time
from collections import OrderedDict, deque
from datetime import datetime

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import nacti_nastaveni
from app.db import db_relace_pozadavku, ted_utc
from app.games import GAMES
from app.models import User
from app.relace import nastav_relaci, over_relaci, potrebuje_obnovu, token_z_pozadavku


def aktualni_uzivatel_nepovinne(request: Request, response: Response,
                                db: Session = Depends(db_relace_pozadavku)) -> User | None:
    """Uživatel podle cookie relace, nebo None (neplatný či odhlášený token, smazaný účet, změněné heslo).

    Relaci, které zbývá méně než polovina platnosti, rovnou obnoví (nová cookie v odpovědi).
    """
    token, nazev = token_z_pozadavku(request)
    if not token:
        return None
    platna = over_relaci(db, token)
    if platna is None:
        return None
    user, payload = platna
    if potrebuje_obnovu(payload, nazev):
        nastav_relaci(response, user)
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


BALICEK = "vse"  # produkt „Všechny loterie“


def ma_pristup(uzivatel: User | None, slug: str, ted: datetime | None = None) -> bool:
    """Má uživatel v okamžiku `ted` aktivní předplatné hry `slug` nebo balíčku všech loterií?"""
    if uzivatel is None:
        return False
    ted = ted or ted_utc()
    return any(s.product in (slug, BALICEK) and s.je_aktivni(ted) for s in uzivatel.subscriptions)


def pristupne_hry(uzivatel: User | None, ted: datetime | None = None) -> list[str]:
    """Slugy her, ke kterým má uživatel přístup (balíček se rozbalí na všechny hry)."""
    if uzivatel is None:
        return []
    ted = ted or ted_utc()
    aktivni = {s.product for s in uzivatel.subscriptions if s.je_aktivni(ted)}
    if BALICEK in aktivni:
        return list(GAMES)
    return [slug for slug in GAMES if slug in aktivni]


def ma_pro(user: User | None) -> bool:
    """Má uživatel přístup aspoň k jedné hře?"""
    return bool(pristupne_hry(user))


def vyzaduj_pristup_ke_hre(slug: str, user: User = Depends(vyzaduj_uzivatele)) -> User:
    """Závislost pro cesty s parametrem `{slug}`: přístup ke hře, jinak 404 (neznámá hra) / 402."""
    if slug not in GAMES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámá hra.")
    if not ma_pristup(user, slug):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Tato část vyžaduje předplatné této loterie.")
    return user


def vyzaduj_pro(user: User = Depends(vyzaduj_uzivatele)) -> User:
    """Zastaralé (nahrazuje ho vyzaduj_pristup_ke_hre): aktivní předplatné čehokoli, jinak 402."""
    if not ma_pro(user):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Tato část vyžaduje předplatné.")
    return user


def ip_klienta(request: Request) -> str:
    """IP klienta; z X-Forwarded-For jen přes důvěryhodnou proxy (APP_TRUSTED_PROXIES, app.main)."""
    return request.client.host if request.client else "unknown"


class OmezovacPozadavku:
    """Klouzavé okno v paměti pro každý klíč (IP klienta, e-mail). Stačí pro jednu repliku API.

    Počet klíčů je omezený; při překročení se zapomenou nejdéle nepoužité (ne všechny najednou).
    """

    def __init__(self, limit: int, window_seconds: float, max_klicu: int = 10_000):
        self.limit = limit
        self.window = window_seconds
        self.max_klicu = max_klicu
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def _okno(self, klic: str) -> deque[float]:
        hits = self._hits.get(klic)
        if hits is None:
            hits = self._hits[klic] = deque()
            while len(self._hits) > self.max_klicu:
                self._hits.popitem(last=False)
        self._hits.move_to_end(klic)
        now = time.monotonic()
        while hits and now - hits[0] > self.window:
            hits.popleft()
        return hits

    def je_vycerpany(self, klic: str) -> bool:
        """Došel klíči limit pokusů (bez započítání dalšího)?"""
        return len(self._okno(klic)) >= self.limit

    def zapocitej(self, klic: str) -> None:
        """Započítá pokus pro klíč; po překročení limitu vyhodí 429."""
        if self.je_vycerpany(klic):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Příliš mnoho pokusů, zkuste to později.")
        self._hits[klic].append(time.monotonic())

    def zapomen(self, klic: str) -> None:
        """Zapomene pokusy jednoho klíče (např. po úspěšném přihlášení)."""
        self._hits.pop(klic, None)

    def __call__(self, request: Request) -> None:
        """Závislost FastAPI: limit podle IP klienta."""
        self.zapocitej(ip_klienta(request))

    def vynuluj(self) -> None:
        """Zapomene všechny pokusy (používají testy)."""
        self._hits.clear()


# Podle IP klienta
auth_limiter = OmezovacPozadavku(limit=10, window_seconds=60)
mail_limiter = OmezovacPozadavku(limit=3, window_seconds=600)
# Podle cílového účtu: neúspěšná přihlášení k jednomu e-mailu (proti hádání hesla z mnoha IP)
# a maily na jednu adresu (proti zahlcení schránky oběti resetovacími nebo ověřovacími maily).
prihlaseni_mail_limiter = OmezovacPozadavku(limit=10, window_seconds=900)
cilovy_mail_limiter = OmezovacPozadavku(limit=3, window_seconds=3600)
OMEZOVACE = (auth_limiter, mail_limiter, prihlaseni_mail_limiter, cilovy_mail_limiter)
