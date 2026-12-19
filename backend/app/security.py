"""Hashování hesel, tokeny relací a jednorázové tokeny."""
import hashlib
import secrets
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.db import ted_utc

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")
SESSION_COOKIE = "session"  # bez Secure (vývoj); v produkci starší název, přijímaný jen přechodně
SESSION_COOKIE_HOST = "__Host-session"  # produkce: jen Secure, Path=/, bez Domain
JWT_ALG = "HS256"


def zahashuj_heslo(password: str) -> str:
    """Hash hesla algoritmem Argon2."""
    return _hasher.hash(password)


def over_heslo(password_hash: str | None, password: str) -> bool:
    """Kontrola v téměř konstantním čase; čas spálí i tehdy, když uživatel neexistuje."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def otisk_hesla(password_hash: str) -> str:
    """Krátký otisk vložený do relace: změna hesla tak zneplatní všechny staré relace."""
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def vytvor_token_relace(user_id: int, password_hash: str, session_version: int, secret: str,
                        ttl_hours: int) -> str:
    """Podepsaný JWT s ID uživatele, otiskem hesla, verzí relací, vlastním ID (jti) a dobou platnosti."""
    now = ted_utc()
    payload = {
        "sub": str(user_id),
        "pwf": otisk_hesla(password_hash),
        "sv": session_version,
        "jti": secrets.token_hex(16),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=ttl_hours)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALG)


def dekoduj_token_relace(token: str, secret: str) -> dict | None:
    """Obsah platného tokenu, nebo None (špatný podpis, vypršení, chybějící údaje)."""
    try:
        return jwt.decode(token, secret, algorithms=[JWT_ALG], options={"require": ["sub", "exp"]})
    except jwt.PyJWTError:
        return None


def novy_jednorazovy_token() -> tuple[str, str]:
    """Vrací (token pro uživatele, jeho sha256 hash k uložení)."""
    token = secrets.token_urlsafe(32)
    return token, zahashuj_token(token)


def zahashuj_token(token: str) -> str:
    """SHA-256 jednorázového tokenu (v databázi je jen hash)."""
    return hashlib.sha256(token.encode()).hexdigest()


def vyprsi_za(hours: float) -> datetime:
    """Okamžik vypršení za daný počet hodin od teď (UTC)."""
    return ted_utc() + timedelta(hours=hours)
