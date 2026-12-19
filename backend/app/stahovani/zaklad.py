"""Rozhraní zdroje tahů a společný postup: stáhnout → zkontrolovat → uložit.

Zdroj jen stáhne a rozebere tahy jedné hry do `VstupniTah`. Kontrolu, odstranění duplicit,
uložení a přepočet statistik dělá tento modul a CLI (`python -m app.cli stahni`).
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol, runtime_checkable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.games import Hra, najdi_hru
from app.importer import _na_mistni_cas
from app.ingest import oddel_existujici, uloz_tahy
from app.models import Draw
from app.sources.types import VstupniTah, chyba_validace

log = logging.getLogger(__name__)

# O kolik dřív než poslední uložený tah se má stahovat znovu (opravy a zpožděné zveřejnění).
PREKRYV = timedelta(days=2)
MAX_DELKA_ZDROJOVEHO_ID = 64  # sloupec draws.source_id


@runtime_checkable
class Zdroj(Protocol):
    """Zdroj tahů jedné hry.

    `hra` je slug z `app.games.GAMES`. `stahni(od)` vrátí tahy vylosované od `od` (včetně;
    místní pražský čas bez zóny), při `od=None` celou dostupnou historii. Vrátit víc tahů
    nevadí — už uložené se přeskočí. Při chybě sítě nebo formátu má výjimku vyhodit.
    """

    hra: str

    def stahni(self, od: datetime | None) -> list[VstupniTah]: ...


@dataclass
class VysledekStahovani:
    """Počty z jednoho běhu jednoho zdroje."""

    hra: str
    od: datetime | None = None
    stazeno: int = 0
    platnych: int = 0
    neplatnych: int = 0
    novych: int = 0  # ještě neuložené (při suchém běhu se nevkládají)
    vlozeno: int = 0
    duplicit: int = 0


def spocitej_od(db: Session, hra: str, prekryv: timedelta = PREKRYV) -> datetime | None:
    """Čas posledního uloženého tahu hry minus překryv; None, když hra nemá žádné tahy."""
    posledni = db.scalar(select(func.max(Draw.drawn_at)).where(Draw.game == hra))
    return posledni - prekryv if posledni else None


def _chyba_tahu(hra: Hra, tah: VstupniTah) -> str | None:
    """Proč tah ze zdroje nejde uložit, nebo None. Navíc ke kontrole z app.sources.types."""
    if not isinstance(tah, VstupniTah):
        return f"zdroj vrátil {type(tah).__name__} místo VstupniTah"
    if tah.game != hra.slug:
        return f"tah patří hře „{tah.game}“, zdroj je pro „{hra.slug}“"
    if not isinstance(tah.source_id, str) or not tah.source_id.strip():
        return "chybí source_id"
    if len(tah.source_id) > MAX_DELKA_ZDROJOVEHO_ID:
        return f"source_id je delší než {MAX_DELKA_ZDROJOVEHO_ID} znaků"
    if not isinstance(tah.drawn_at, datetime):
        return "drawn_at musí být datetime"
    if not isinstance(tah.meta, dict):
        return "meta musí být slovník"
    return chyba_validace(hra, tah)


def zkontroluj_tahy(hra: Hra, tahy: list[VstupniTah]) -> tuple[list[VstupniTah], int]:
    """Vrátí platné tahy (bez duplicit v dávce, čas převedený na pražský) a počet neplatných.

    Neplatné tahy se zalogují a přeskočí, ostatní se uloží.
    """
    platne: list[VstupniTah] = []
    videne: set[tuple[str, int]] = set()
    neplatnych = 0
    for tah in tahy:
        chyba = _chyba_tahu(hra, tah)
        if chyba:
            neplatnych += 1
            log.warning("%s: přeskakuji neplatný tah %s: %s", hra.slug, getattr(tah, "source_id", "?"), chyba)
            continue
        klic = (tah.source_id, tah.line)
        if klic in videne:
            continue
        videne.add(klic)
        tah.drawn_at = _na_mistni_cas(tah.drawn_at)
        platne.append(tah)
    return platne, neplatnych


def stahni_a_uloz(db: Session, zdroj: Zdroj, od: datetime | None = None,
                  suchy_beh: bool = False) -> VysledekStahovani:
    """Stáhne tahy ze zdroje, zkontroluje je a nové uloží (při suchém běhu jen spočítá).

    `od` neuvedené = poslední uložený tah minus `PREKRYV`. Výjimky zdroje propadnou volajícímu.
    """
    hra = najdi_hru(zdroj.hra)
    if od is None:
        od = spocitej_od(db, hra.slug)
    vysledek = VysledekStahovani(hra=hra.slug, od=od)
    tahy = list(zdroj.stahni(od))
    vysledek.stazeno = len(tahy)
    platne, vysledek.neplatnych = zkontroluj_tahy(hra, tahy)
    vysledek.platnych = len(platne)
    nove, _ = oddel_existujici(db, hra, platne)
    vysledek.novych = len(nove)
    vysledek.duplicit = vysledek.stazeno - vysledek.neplatnych - len(nove)
    if not suchy_beh and nove:
        vysledek.vlozeno = uloz_tahy(db, nove)
        vysledek.duplicit += len(nove) - vysledek.vlozeno  # souběžný běh byl rychlejší
    return vysledek
