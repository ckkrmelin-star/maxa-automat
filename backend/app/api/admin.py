"""Administrator endpoints: manual upload of draw data, single draw add/delete, recompute.

Draw data is entered by hand (the operators' sites block automated downloads). Every write is
written to the `app.audit` log with the administrator's e-mail.
"""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.analysis import compute_and_store
from app.config import get_settings
from app.db import get_db
from app.deps import require_admin
from app.games import Game, get_game
from app.importer import ParseResult, RowError, build_draw, csv_template, parse_file
from app.ingest import import_parsed
from app.models import Analysis, Draw, User

log = logging.getLogger(__name__)
audit = logging.getLogger("app.audit")
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _game(slug: str) -> Game:
    try:
        return get_game(slug)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámá hra.") from None


def _count(db: Session, game: Game) -> int:
    return db.scalar(select(func.count()).select_from(Draw).where(Draw.game == game.slug)) or 0


def _recompute(db: Session, game: Game) -> dict:
    """Recompute the statistics; a failure is reported but does not undo the stored draws."""
    try:
        row = compute_and_store(db, game)
    except Exception:  # noqa: BLE001  the data is stored; the next recompute can retry
        db.rollback()
        log.exception("%s: recompute after admin change failed", game.slug)
        return {"recomputed": False, "draws_count": _count(db, game)}
    if row is None:  # no draws left: drop the stale statistics
        db.execute(delete(Analysis).where(Analysis.game == game.slug))
        db.commit()
    return {"recomputed": True, "draws_count": _count(db, game)}


def _admin_draw(d: Draw) -> dict:
    return {"id": d.id, "drawn_at": d.drawn_at.isoformat(timespec="minutes"), "slot": d.slot, "line": d.line,
            "numbers": d.numbers, "source_id": d.source_id, "manual": bool((d.meta or {}).get("manual"))}


@router.post("/games/{slug}/import")
def import_draws(slug: str, file: UploadFile = File(...), dry_run: bool = Form(False),
                 dry_run_query: bool = Query(False, alias="dry_run"),
                 admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    game = _game(slug)
    limit = get_settings().upload_max_bytes
    raw = file.file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"Soubor je větší než {limit // (1024 * 1024)} MB.")
    if not raw.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Soubor je prázdný.")
    dry = dry_run or dry_run_query
    result = parse_file(game, raw, file.filename or "")
    report = import_parsed(db, game, result, dry_run=dry).as_dict()
    report["dry_run"] = dry
    if dry:
        report["draws_count"] = _count(db, game)
        return report
    audit.info("admin=%s import game=%s file=%r parsed=%d inserted=%d duplicates=%d errors=%d",
               admin.email, game.slug, file.filename, report["parsed"], report["inserted"],
               report["duplicates"], report["error_count"])
    if report["inserted"]:
        report |= _recompute(db, game)
    else:
        report |= {"recomputed": False, "draws_count": _count(db, game)}
    return report


class DrawBody(BaseModel):
    drawn_at: str = Field(min_length=8, max_length=40)
    slot: str | None = Field(default=None, max_length=16)
    line: int | None = Field(default=None, ge=1, le=9)
    numbers: dict[str, list[int]]


@router.post("/games/{slug}/draws", status_code=201)
def add_draw(slug: str, body: DrawBody, admin: User = Depends(require_admin),
             db: Session = Depends(get_db)) -> dict:
    game = _game(slug)
    try:
        item = build_draw(game, drawn_at=body.drawn_at, slot=body.slot, line=body.line, numbers=body.numbers)
    except RowError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    result = ParseResult(draws=[item], parsed=1)
    report = import_parsed(db, game, result)
    if not report.inserted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tento tah už je uložený.")
    stored = db.scalars(select(Draw).where(Draw.game == game.slug, Draw.source_id == item.source_id,
                                           Draw.line == item.line)).one()
    audit.info("admin=%s add game=%s draw_id=%d drawn_at=%s slot=%s numbers=%s", admin.email, game.slug,
               stored.id, item.drawn_at.isoformat(), item.slot, item.numbers)
    return {"draw": _admin_draw(stored)} | _recompute(db, game)


@router.delete("/games/{slug}/draws/{draw_id}")
def delete_draw(slug: str, draw_id: int, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)) -> dict:
    game = _game(slug)
    draw = db.get(Draw, draw_id)
    if draw is None or draw.game != game.slug:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tah nenalezen.")
    info = _admin_draw(draw)
    db.delete(draw)
    db.commit()
    audit.info("admin=%s delete game=%s draw_id=%d drawn_at=%s slot=%s numbers=%s", admin.email, game.slug,
               draw_id, info["drawn_at"], info["slot"], info["numbers"])
    return {"deleted": info} | _recompute(db, game)


@router.get("/games/{slug}/draws")
def list_draws(slug: str, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
               db: Session = Depends(get_db)) -> dict:
    game = _game(slug)
    rows = db.scalars(select(Draw).where(Draw.game == game.slug)
                      .order_by(Draw.drawn_at.desc(), Draw.line.desc(), Draw.id.desc())
                      .limit(limit).offset(offset)).all()
    return {"total": _count(db, game), "limit": limit, "offset": offset, "items": [_admin_draw(d) for d in rows]}


@router.get("/template/{slug}.csv")
def template(slug: str) -> Response:
    game = _game(slug)
    return Response(csv_template(game), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="sablona-{game.slug}.csv"',
                             "Cache-Control": "no-store"})


@router.post("/games/{slug}/recompute")
def recompute(slug: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    game = _game(slug)
    result = _recompute(db, game)
    audit.info("admin=%s recompute game=%s draws=%d ok=%s", admin.email, game.slug, result["draws_count"],
               result["recomputed"])
    return result
