"""Endpointy správce: ruční nahrání dat tahů, přidání a smazání jednoho tahu, přepočet.

Data tahů se zadávají ručně (weby provozovatelů blokují automatické stahování). Každý zápis
se zaznamená do logu `app.audit` spolu s e-mailem správce.
"""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.analysis import spocitej_a_uloz
from app.config import nacti_nastaveni
from app.db import db_relace_pozadavku
from app.deps import vyzaduj_spravce
from app.games import Hra, najdi_hru
from app.importer import ChybaRadku, VysledekRozboru, rozeber_soubor, sablona_csv, sestav_tah
from app.ingest import importuj_rozebrane
from app.models import Analysis, Draw, User

log = logging.getLogger(__name__)
audit = logging.getLogger("app.audit")
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(vyzaduj_spravce)])


def _hra_nebo_404(slug: str) -> Hra:
    """Hra podle slugu, jinak 404."""
    try:
        return najdi_hru(slug)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámá hra.") from None


def _pocet_tahu(db: Session, game: Hra) -> int:
    """Počet uložených tahů hry."""
    return db.scalar(select(func.count()).select_from(Draw).where(Draw.game == game.slug)) or 0


def _prepocitej(db: Session, game: Hra) -> dict:
    """Přepočítá statistiky; selhání se nahlásí, ale uložené tahy nevrací zpět."""
    try:
        row = spocitej_a_uloz(db, game)
    except Exception:  # noqa: BLE001  data jsou uložená; další přepočet to může zkusit znovu
        db.rollback()
        log.exception("%s: přepočet po změně správcem selhal", game.slug)
        return {"recomputed": False, "draws_count": _pocet_tahu(db, game)}
    if row is None:  # nezbyly žádné tahy: zahodíme zastaralé statistiky
        db.execute(delete(Analysis).where(Analysis.game == game.slug))
        db.commit()
    return {"recomputed": True, "draws_count": _pocet_tahu(db, game)}


def _tah_pro_spravce(d: Draw) -> dict:
    """Tah pro tabulku ve správě (včetně ID a příznaku ručního zadání)."""
    return {"id": d.id, "drawn_at": d.drawn_at.isoformat(timespec="minutes"), "slot": d.slot, "line": d.line,
            "numbers": d.numbers, "source_id": d.source_id, "manual": bool((d.meta or {}).get("manual"))}


@router.post("/games/{slug}/import")
def import_tahu(slug: str, file: UploadFile = File(...), dry_run: bool = Form(False),
                dry_run_query: bool = Query(False, alias="dry_run"),
                admin: User = Depends(vyzaduj_spravce), db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Nahraje soubor CSV/JSON; zkušební běh jen kontroluje, jinak uloží a přepočítá."""
    game = _hra_nebo_404(slug)
    limit = nacti_nastaveni().upload_max_bytes
    raw = file.file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"Soubor je větší než {limit // (1024 * 1024)} MB.")
    if not raw.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Soubor je prázdný.")
    dry = dry_run or dry_run_query
    result = rozeber_soubor(game, raw, file.filename or "")
    report = importuj_rozebrane(db, game, result, dry_run=dry).jako_slovnik()
    report["dry_run"] = dry
    if dry:
        report["draws_count"] = _pocet_tahu(db, game)
        return report
    audit.info("admin=%s import game=%s file=%r parsed=%d inserted=%d duplicates=%d errors=%d",
               admin.email, game.slug, file.filename, report["parsed"], report["inserted"],
               report["duplicates"], report["error_count"])
    if report["inserted"]:
        report |= _prepocitej(db, game)
    else:
        report |= {"recomputed": False, "draws_count": _pocet_tahu(db, game)}
    return report


class TeloTahu(BaseModel):
    """Jeden ručně zadaný tah (názvy polí jsou kontrakt s frontendem)."""

    drawn_at: str = Field(min_length=8, max_length=40)
    slot: str | None = Field(default=None, max_length=16)
    line: int | None = Field(default=None, ge=1, le=9)
    numbers: dict[str, list[int]]


@router.post("/games/{slug}/draws", status_code=201)
def pridani_tahu(slug: str, body: TeloTahu, admin: User = Depends(vyzaduj_spravce),
                 db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Přidá jeden ručně zadaný tah a přepočítá statistiky."""
    game = _hra_nebo_404(slug)
    try:
        item = sestav_tah(game, drawn_at=body.drawn_at, slot=body.slot, line=body.line, numbers=body.numbers)
    except ChybaRadku as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    result = VysledekRozboru(draws=[item], parsed=1)
    report = importuj_rozebrane(db, game, result)
    if not report.inserted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tento tah už je uložený.")
    stored = db.scalars(select(Draw).where(Draw.game == game.slug, Draw.source_id == item.source_id,
                                           Draw.line == item.line)).one()
    audit.info("admin=%s add game=%s draw_id=%d drawn_at=%s slot=%s numbers=%s", admin.email, game.slug,
               stored.id, item.drawn_at.isoformat(), item.slot, item.numbers)
    return {"draw": _tah_pro_spravce(stored)} | _prepocitej(db, game)


@router.delete("/games/{slug}/draws/{draw_id}")
def smazani_tahu(slug: str, draw_id: int, admin: User = Depends(vyzaduj_spravce),
                 db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Smaže jeden tah a přepočítá statistiky."""
    game = _hra_nebo_404(slug)
    draw = db.get(Draw, draw_id)
    if draw is None or draw.game != game.slug:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tah nenalezen.")
    info = _tah_pro_spravce(draw)
    db.delete(draw)
    db.commit()
    audit.info("admin=%s delete game=%s draw_id=%d drawn_at=%s slot=%s numbers=%s", admin.email, game.slug,
               draw_id, info["drawn_at"], info["slot"], info["numbers"])
    return {"deleted": info} | _prepocitej(db, game)


@router.get("/games/{slug}/draws")
def seznam_tahu(slug: str, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Stránkovaný seznam tahů hry, od nejnovějšího."""
    game = _hra_nebo_404(slug)
    rows = db.scalars(select(Draw).where(Draw.game == game.slug)
                      .order_by(Draw.drawn_at.desc(), Draw.line.desc(), Draw.id.desc())
                      .limit(limit).offset(offset)).all()
    return {"total": _pocet_tahu(db, game), "limit": limit, "offset": offset,
            "items": [_tah_pro_spravce(d) for d in rows]}


@router.get("/template/{slug}.csv")
def sablona(slug: str) -> Response:
    """Šablona CSV pro danou hru ke stažení."""
    game = _hra_nebo_404(slug)
    return Response(sablona_csv(game), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="sablona-{game.slug}.csv"',
                             "Cache-Control": "no-store"})


@router.post("/games/{slug}/recompute")
def prepocet(slug: str, admin: User = Depends(vyzaduj_spravce), db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Ruční přepočet statistik hry."""
    game = _hra_nebo_404(slug)
    result = _prepocitej(db, game)
    audit.info("admin=%s recompute game=%s draws=%d ok=%s", admin.email, game.slug, result["draws_count"],
               result["recomputed"])
    return result
