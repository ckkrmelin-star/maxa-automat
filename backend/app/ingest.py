"""Ukládání tahů: společné pro nahrávání přes API správce i pro import souboru z CLI."""
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.games import Hra, najdi_hru
from app.importer import VysledekRozboru, rozeber_soubor
from app.models import Draw
from app.sources.types import VstupniTah

log = logging.getLogger(__name__)


def uloz_tahy(db: Session, draws: Iterable[VstupniTah], batch: int = 1000) -> int:
    """Vloží tahy a tiše přeskočí už uložené. Bezpečné i při souběžných importech."""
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


def oddel_existujici(db: Session, game: Hra, draws: list[VstupniTah]) -> tuple[list[VstupniTah], int]:
    """Oddělí už uložené tahy — shoda podle zdrojového klíče nebo podle (čas, čas tahu, řádek).

    Druhý klíč zachytí tahy uložené dřív pod jiným zdrojovým ID (starší stažená data).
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
class VysledekImportu:
    """Souhrn importu; jako_slovnik() je odpověď API (klíče jsou kontrakt s frontendem)."""

    parsed: int = 0
    valid: int = 0
    inserted: int = 0
    duplicates: int = 0
    error_count: int = 0
    errors: list[dict] = field(default_factory=list)

    def jako_slovnik(self) -> dict:
        """Kopie polí jako slovník pro JSON."""
        return dict(self.__dict__)


def importuj_rozebrane(db: Session, game: Hra, result: VysledekRozboru, dry_run: bool = False) -> VysledekImportu:
    """Uloží platné řádky výsledku rozboru (při dry_run je jen spočítá)."""
    new, existing = oddel_existujici(db, game, result.draws)
    report = VysledekImportu(parsed=result.parsed, valid=len(result.draws) + result.in_file_duplicates,
                             duplicates=existing + result.in_file_duplicates,
                             error_count=result.error_count, errors=result.errors)
    if dry_run:
        report.inserted = 0
        return report
    report.inserted = uloz_tahy(db, new)
    report.duplicates += len(new) - report.inserted  # souběžný import byl rychlejší
    return report


def importuj_soubor(db: Session, game: Hra, path: Path, dry_run: bool = False) -> VysledekImportu:
    """Vstup z CLI: import souboru CSV nebo JSON (formáty popisuje app.importer)."""
    return importuj_rozebrane(db, game, rozeber_soubor(game, path.read_bytes(), path.name), dry_run)


def importuj_historii_maxa(db: Session, path: Path) -> int:
    """Importuje historický soubor MAXA (klíče draws, dates, times). Vrací počet nových tahů."""
    report = importuj_soubor(db, najdi_hru("maxa"), path)
    if report.error_count:
        log.warning("historie MAXA: přeskočeno %d neplatných řádků, první: %s", report.error_count, report.errors[:3])
    return report.inserted
