"""Správa karet per loterie: zapnutí, viditelnost zdarma, pořadí a parametry; po uložení přepočet."""
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analysis import spocitej_a_uloz
from app.db import db_relace_pozadavku
from app.deps import vyzaduj_spravce
from app.games import Hra, najdi_hru
from app.karty.konfigurace import nacti_konfiguraci, popis_konfigurace, uloz_konfiguraci
from app.karty.zaklad import ChybaParametru
from app.models import User

audit = logging.getLogger("app.audit")
router = APIRouter(prefix="/api/admin/games", tags=["admin"], dependencies=[Depends(vyzaduj_spravce)])


class PolozkaKarty(BaseModel):
    """Nastavení jedné karty od správce."""

    card_key: str = Field(max_length=64)
    enabled: bool
    public: bool
    position: int = Field(ge=0, le=100_000)
    params: dict = Field(default_factory=dict)


def _hra_nebo_404(slug: str) -> Hra:
    """Hra podle slugu, jinak 404."""
    try:
        return najdi_hru(slug)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámá hra.") from None


@router.get("/{slug}/cards")
def karty_hry(slug: str, db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Registr karet sloučený s konfigurací hry: schéma parametrů, hodnoty, použitelnost."""
    game = _hra_nebo_404(slug)
    return {"game": game.slug, "karty": popis_konfigurace(game, nacti_konfiguraci(db, game))}


@router.put("/{slug}/cards")
def uloz_karty_hry(slug: str, polozky: list[PolozkaKarty], db: Session = Depends(db_relace_pozadavku),
                   user: User = Depends(vyzaduj_spravce)) -> dict:
    """Ověří a uloží nastavení karet, přepočítá statistiky hry a vrátí novou konfiguraci."""
    game = _hra_nebo_404(slug)
    if len({p.card_key for p in polozky}) != len(polozky):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Karta je v seznamu vícekrát.")
    try:
        uloz_konfiguraci(db, game, [p.model_dump() for p in polozky])
    except ChybaParametru as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    audit.info("%s: konfigurace karet %s uložena (%d karet)", user.email, game.slug, len(polozky))
    started = time.monotonic()
    row = spocitej_a_uloz(db, game)
    return {"game": game.slug, "karty": popis_konfigurace(game, nacti_konfiguraci(db, game)),
            "prepocet": {"recomputed": row is not None, "seconds": round(time.monotonic() - started, 2),
                         "draws_count": row.draws_count if row else 0}}
