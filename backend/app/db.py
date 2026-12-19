"""Databázový engine, továrna relací a deklarativní základ modelů."""
from collections.abc import Iterator
from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import nacti_nastaveni


class Base(DeclarativeBase):
    """Základ všech ORM modelů (název je konvence SQLAlchemy a Alembicu)."""


def ted_utc() -> datetime:
    """Naivní časové razítko v UTC (sloupce jsou `timestamp without time zone`, vždy v UTC)."""
    return datetime.now(UTC).replace(tzinfo=None)


_engine: Engine | None = None
_factory: sessionmaker | None = None


def nacti_engine() -> Engine:
    """Engine vytvořený líně při prvním použití (sdílený pro celý proces)."""
    global _engine, _factory
    if _engine is None:
        _engine = create_engine(nacti_nastaveni().database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)
        _factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def nova_db_relace() -> Session:
    """Nová databázová relace (volající ji musí zavřít)."""
    nacti_engine()
    assert _factory is not None
    return _factory()


def db_relace_pozadavku() -> Iterator[Session]:
    """Závislost FastAPI: jedna databázová relace na požadavek."""
    db = nova_db_relace()
    try:
        yield db
    finally:
        db.close()


def inicializuj_db() -> None:
    """Aplikuje všechny migrace Alembicu (opakovatelně bez následků)."""
    import logging
    from pathlib import Path

    logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)  # nový Alembic hlásí každý plugin
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    command.upgrade(cfg, "head")


def zahod_engine() -> None:
    """Zahodí uložený engine (testy přesměrují aplikaci na čerstvou databázi)."""
    global _engine, _factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _factory = None
