"""Endpointy správce pro ceny sázek generátoru (bez nastavené ceny se cena rozpisu neukazuje)."""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import db_relace_pozadavku
from app.deps import vyzaduj_spravce
from app.generator.ceny_sazek import CenaSazky, seznam_cen, typy_pro_spravu, uloz_ceny
from app.karty.zaklad import ChybaParametru
from app.models import User

audit = logging.getLogger("app.audit")
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(vyzaduj_spravce)])


class VstupCenySazky(BaseModel):
    """Cena jedné sázky v Kč (size 0 = všechny velikosti skupiny/sloupce)."""

    game: str = Field(max_length=32)
    bet_type: str = Field(max_length=32)
    size: int = Field(ge=0, le=20)
    amount_czk: float = Field(gt=0, le=100_000)


@router.get("/bet-prices")
def ceny_sazek(db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Typy sázek všech her a uložené ceny."""
    return {"hry": typy_pro_spravu(), "ceny": seznam_cen(db)}


@router.put("/bet-prices")
def uloz_ceny_sazek(body: list[VstupCenySazky], user: User = Depends(vyzaduj_spravce),
                    db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Nahradí všechny ceny sázek zadanými řádky (prázdný seznam = žádné ceny)."""
    try:
        pocet = uloz_ceny(db, [CenaSazky(i.game, i.bet_type, i.size, i.amount_czk) for i in body])
    except ChybaParametru as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    audit.info("%s uložil ceny sázek (%d řádků)", user.email, pocet)
    return {"ceny": seznam_cen(db)}
