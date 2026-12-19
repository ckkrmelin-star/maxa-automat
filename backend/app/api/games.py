"""Veřejná data her a statistiky jen pro předplatitele."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import posledni_analyza, pro_pohled, serializuj_tah, verejny_pohled
from app.db import db_relace_pozadavku
from app.deps import vyzaduj_pristup_ke_hre
from app.games import GAMES, Hra, najdi_hru
from app.models import Draw, User

router = APIRouter(prefix="/api/games", tags=["games"])


def _hra_nebo_404(slug: str) -> Hra:
    """Hra podle slugu, jinak 404."""
    try:
        return najdi_hru(slug)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámá hra.") from None


@router.get("")
def seznam_her(response: Response) -> list[dict]:
    """Seznam podporovaných her."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return [g.verejna_data() for g in GAMES.values()]


@router.get("/{slug}/draws")
def posledni_tahy(slug: str, response: Response, limit: int = Query(20, ge=1, le=100),
                  db: Session = Depends(db_relace_pozadavku)) -> list[dict]:
    """Posledních `limit` tahů hry."""
    game = _hra_nebo_404(slug)
    rows = db.scalars(select(Draw).where(Draw.game == game.slug)
                      .order_by(Draw.drawn_at.desc(), Draw.line.desc()).limit(limit)).all()
    response.headers["Cache-Control"] = "public, max-age=60"
    return [serializuj_tah(d) for d in rows]


@router.get("/{slug}/stats")
def verejne_statistiky(slug: str, response: Response, db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Bezplatná část poslední analýzy."""
    game = _hra_nebo_404(slug)
    row = posledni_analyza(db, game.slug)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Statistiky zatím nejsou spočítané.")
    response.headers["Cache-Control"] = "public, max-age=60"
    return verejny_pohled(row.data)


@router.get("/{slug}/pro")
def pro_statistiky(slug: str, response: Response, slice: str = Query("all", max_length=16),
                   _user: User = Depends(vyzaduj_pristup_ke_hre), db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Všechny zapnuté karty jednoho výřezu (všechny tahy nebo jeden čas tahu) pro předplatitele hry."""
    game = _hra_nebo_404(slug)
    row = posledni_analyza(db, game.slug)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Statistiky zatím nejsou spočítané.")
    data = pro_pohled(row.data, slice)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámý výřez dat.")
    response.headers["Cache-Control"] = "private, no-store"
    return data
