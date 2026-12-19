"""Store draws: shared by the admin upload API and the CLI file import."""
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.games import Game, get_game
from app.importer import ParseResult, parse_file
from app.models import Draw
from app.sources.types import DrawIn

log = logging.getLogger(__name__)


def store_draws(db: Session, draws: Iterable[DrawIn], batch: int = 1000) -> int:
    """Insert draws, silently skipping ones already stored. Safe when imports overlap."""
    rows = [
        {"game": d.game, "source_id": d.source_id, "line": d.line, "drawn_at": d.drawn_at,
         "slot": d.slot, "numbers": d.numbers, "meta": d.meta or {}}
        for d in draws
    ]
    added = 0
    for i in range(0, len(rows), batch):
        stmt = (pg_insert(Draw).values(rows[i:i + batch])
                .on_conflict_do_nothing(constraint="uq_draw_source").returning(Draw.id))
        added += len(db.execute(stmt).all())
    db.commit()
    return added


def split_existing(db: Session, game: Game, draws: list[DrawIn]) -> tuple[list[DrawIn], int]:
    """Separate draws that are already stored, matched by source key or by (time, slot, line).

    The second key catches draws stored earlier under another source id (older scraper data).
    """
    if not draws:
        return [], 0
    lo = min(d.drawn_at for d in draws) - timedelta(days=1)
    hi = max(d.drawn_at for d in draws) + timedelta(days=1)
    rows = db.execute(select(Draw.source_id, Draw.line, Draw.drawn_at, Draw.slot)
                      .where(Draw.game == game.slug, Draw.drawn_at.between(lo, hi))).all()
    by_source = {(sid, line) for sid, line, _, _ in rows}
    by_time = {(at, slot, line) for _, line, at, slot in rows}
    new = [d for d in draws
           if (d.source_id, d.line) not in by_source and (d.drawn_at, d.slot, d.line) not in by_time]
    return new, len(draws) - len(new)


@dataclass
class ImportReport:
    parsed: int = 0
    valid: int = 0
    inserted: int = 0
    duplicates: int = 0
    error_count: int = 0
    errors: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def import_parsed(db: Session, game: Game, result: ParseResult, dry_run: bool = False) -> ImportReport:
    """Store the valid rows of a parse result (or only count them when dry_run)."""
    new, existing = split_existing(db, game, result.draws)
    report = ImportReport(parsed=result.parsed, valid=len(result.draws) + result.in_file_duplicates,
                          duplicates=existing + result.in_file_duplicates,
                          error_count=result.error_count, errors=result.errors)
    if dry_run:
        report.inserted = 0
        return report
    report.inserted = store_draws(db, new)
    report.duplicates += len(new) - report.inserted  # lost a race with a concurrent import
    return report


def import_file(db: Session, game: Game, path: Path, dry_run: bool = False) -> ImportReport:
    """CLI entry: import a CSV or JSON file (see app.importer for the formats)."""
    return import_parsed(db, game, parse_file(game, path.read_bytes(), path.name), dry_run)


def import_maxa_json(db: Session, path: Path) -> int:
    """Import the historical MAXA file (keys: draws, dates, times). Returns the number of new draws."""
    report = import_file(db, get_game("maxa"), path)
    if report.error_count:
        log.warning("maxa seed: %d invalid rows skipped, first: %s", report.error_count, report.errors[:3])
    return report.inserted
