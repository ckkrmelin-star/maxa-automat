"""Sestavení, uložení a výřezy předpočítaných statistik jedné hry."""
import logging
import time
from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import nacti_nastaveni
from app.db import ted_utc
from app.games import Hra
from app.karty.konfigurace import nacti_konfiguraci
from app.karty.registr import NastaveniKarty, aktivni_karty, sluc_konfiguraci
from app.karty.zaklad import KontextHry, KontextVyrezu
from app.models import Analysis, Draw

log = logging.getLogger(__name__)
KEEP_ANALYSES = 5


def serializuj_tah(d: Draw) -> dict:
    """Tah pro JSON odpověď API."""
    return {"drawn_at": d.drawn_at.isoformat(timespec="minutes"), "slot": d.slot, "line": d.line,
            "numbers": d.numbers, "meta": d.meta or {}}


def nacti_tahy(db: Session, game: Hra, limit: int) -> list[Draw]:
    """Posledních `limit` tahů hry v chronologickém pořadí."""
    stmt = (select(Draw).where(Draw.game == game.slug)
            .order_by(Draw.drawn_at.desc(), Draw.line.desc()).limit(limit))
    return list(reversed(db.scalars(stmt).all()))


def vytvor_kontext(game: Hra, draws: Sequence[Draw]) -> KontextHry:
    """Kontext výpočtu: všechny tahy a výřezy podle času tahu (u rychlých her jen všechny tahy)."""
    day = datetime.now(ZoneInfo("Europe/Prague")).weekday()
    hra = KontextHry(game, draws, day)
    hra.vyrezy["all"] = KontextVyrezu(hra, "all", draws, None)
    by_slot: dict[str, list[Draw]] = {}
    for d in draws:
        if d.slot:
            by_slot.setdefault(d.slot, []).append(d)
    if not game.quick:
        for slot in game.slots:
            if by_slot.get(slot):
                hra.vyrezy[slot] = KontextVyrezu(hra, slot, by_slot[slot], slot)
    return hra


def sestav_analyzu(game: Hra, draws: Sequence[Draw], konfigurace: list[NastaveniKarty] | None = None) -> dict:
    """Kompletní analýza hry: data zapnutých karet pro každý výřez (nebo jednou za hru) a jejich pořadí."""
    konfigurace = konfigurace if konfigurace is not None else sluc_konfiguraci(game)
    hra = vytvor_kontext(game, draws)
    karty = aktivni_karty(game, konfigurace)
    karty_hry: dict[str, object] = {}
    slices = {name: {"draws": len(v.draws), "karty": {}} for name, v in hra.vyrezy.items()}
    for n in karty:
        started = time.monotonic()
        if n.karta.rozsah == "hra":
            data = n.karta.vypocet(hra, n.params)
            if data is not None:
                karty_hry[n.klic] = data
        else:
            for name, vyrez in hra.vyrezy.items():
                data = n.karta.vypocet(vyrez, n.params)
                if data is not None:
                    slices[name]["karty"][n.klic] = data
        log.debug("%s: karta %s za %.2f s", game.slug, n.klic, time.monotonic() - started)
    return {
        "game": game.slug,
        "computed_at": ted_utc().isoformat(timespec="seconds") + "Z",
        "draws_count": len(draws),
        "first_draw_at": draws[0].drawn_at.isoformat(timespec="minutes") if draws else None,
        "last_draw_at": draws[-1].drawn_at.isoformat(timespec="minutes") if draws else None,
        "last_draws": [serializuj_tah(d) for d in draws[-10:][::-1]],
        "karty": [{"klic": n.klic, "nazev": n.karta.nazev, "verejna": n.public, "sekce": n.karta.sekce,
                   "rozsah": n.karta.rozsah, "jen_vse": n.karta.jen_vse} for n in karty],
        "karty_hry": karty_hry,
        "slices": slices,
    }


def spocitej_a_uloz(db: Session, game: Hra) -> Analysis | None:
    """Spočítá analýzu, uloží ji a promaže staré; bez tahů vrací None."""
    settings = nacti_nastaveni()
    started = time.monotonic()
    draws = nacti_tahy(db, game, settings.analysis_max_draws)
    if not draws:
        log.warning("%s: žádné tahy, analýzu přeskakuji", game.slug)
        return None
    data = sestav_analyzu(game, draws, nacti_konfiguraci(db, game))
    row = Analysis(game=game.slug, draws_count=len(draws), data=data)
    db.add(row)
    db.commit()
    _promaz_stare(db, game.slug)
    log.info("%s: analýza %d tahů za %.1f s", game.slug, len(draws), time.monotonic() - started)
    return row


def _promaz_stare(db: Session, slug: str) -> None:
    """Ponechá jen posledních KEEP_ANALYSES analýz hry."""
    keep = select(Analysis.id).where(Analysis.game == slug).order_by(Analysis.computed_at.desc(),
                                                                     Analysis.id.desc()).limit(KEEP_ANALYSES)
    keep_ids = set(db.scalars(keep).all())
    db.execute(delete(Analysis).where(Analysis.game == slug, Analysis.id.not_in(keep_ids)))
    db.commit()


def posledni_analyza(db: Session, slug: str) -> Analysis | None:
    """Nejnovější uložená analýza hry, nebo None."""
    stmt = (select(Analysis).where(Analysis.game == slug)
            .order_by(Analysis.computed_at.desc(), Analysis.id.desc()).limit(1))
    return db.scalars(stmt).first()


def ma_strukturu_karet(analyza: Analysis | None) -> bool:
    """Je uložená analýza ve formátu s kartami (karty, karty_hry a karty v každém výřezu)?

    Starší formát (před kartami) frontend nezobrazí, dokud se statistiky nepřepočítají.
    """
    data = analyza.data if analyza is not None else None
    if not isinstance(data, dict) or not isinstance(data.get("karty"), list) or "karty_hry" not in data:
        return False
    slices = data.get("slices")
    return isinstance(slices, dict) and all(isinstance(sl, dict) and "karty" in sl for sl in slices.values())


HLAVICKA = ("game", "computed_at", "draws_count", "first_draw_at", "last_draw_at", "last_draws")


def karty_vyrezu(data: dict, slice_name: str, jen_verejne: bool) -> list[dict]:
    """Karty jednoho výřezu v nastaveném pořadí: [{klic, nazev, verejna, sekce, data}]."""
    out = []
    sl = data["slices"][slice_name]
    for meta in data.get("karty", []):
        if jen_verejne and not meta["verejna"]:
            continue
        if meta["rozsah"] == "hra":
            if meta["jen_vse"] and slice_name != "all":
                continue
            value = data.get("karty_hry", {}).get(meta["klic"])
        else:
            value = sl.get("karty", {}).get(meta["klic"])
        if value is not None:
            out.append({k: meta[k] for k in ("klic", "nazev", "verejna", "sekce")} | {"data": value})
    return out


def verejny_pohled(data: dict) -> dict:
    """Veřejná část: hlavička a veřejné karty každého výřezu."""
    slices = {name: {"draws": sl["draws"], "karty": karty_vyrezu(data, name, True)}
              for name, sl in data["slices"].items()}
    return {k: data.get(k) for k in HLAVICKA} | {"slices": slices}


def pro_pohled(data: dict, slice_name: str) -> dict | None:
    """Data pro předplatitele: všechny zapnuté karty jednoho výřezu; neznámý výřez -> None."""
    sl = data["slices"].get(slice_name)
    if sl is None:
        return None
    return {"game": data["game"], "computed_at": data["computed_at"], "slice": slice_name, "draws": sl["draws"],
            "karty": karty_vyrezu(data, slice_name, False)}
