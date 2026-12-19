"""Ceny sázek (spravuje je správce): načtení, uložení a cena rozpisu.

Cena se hledá pro (hra, typ sázky, velikost skupiny/sloupce), jinak pro velikost 0 (= všechny
velikosti). Chybí-li cena některé sázky rozpisu, celková cena se neukazuje.
"""
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.games import GAMES
from app.generator.typy_sazek import najdi_typ, typy_hry
from app.karty.zaklad import ChybaParametru
from app.models import BetPrice

MAX_CENA_HAL = 10_000_000  # 100 000 Kč za jednu sázku


@dataclass(frozen=True)
class CenaSazky:
    """Jedna cena ze vstupu správce (Kč, nejvýše na haléře)."""

    game: str
    bet_type: str
    size: int
    amount_czk: float


def nacti_ceny(db: Session, game: str) -> dict[tuple[str, int], int]:
    """Ceny hry: (typ sázky, velikost) -> haléře."""
    rows = db.scalars(select(BetPrice).where(BetPrice.game == game)).all()
    return {(r.bet_type, r.size): r.amount_hal for r in rows}


def cena_sazky(ceny: dict[tuple[str, int], int], typ: str, velikost: int) -> int | None:
    """Cena jedné sázky v haléřích, nebo None, když ji správce nenastavil."""
    return ceny.get((typ, velikost), ceny.get((typ, 0)))


def dopln_ceny(db: Session, game: str, typ: str, sazky: list[dict]) -> float | None:
    """Doplní do sázek `cena` (Kč) a vrátí celkovou cenu v Kč, nebo None, když některá cena chybí."""
    ceny = nacti_ceny(db, game)
    celkem = 0
    for s in sazky:
        hal = cena_sazky(ceny, typ, s["velikost"])
        s["cena"] = hal / 100 if hal is not None else None
        celkem = None if hal is None or celkem is None else celkem + hal
    return celkem / 100 if celkem is not None and sazky else None


def seznam_cen(db: Session) -> list[dict]:
    """Všechny uložené ceny pro administraci."""
    rows = db.scalars(select(BetPrice).order_by(BetPrice.game, BetPrice.bet_type, BetPrice.size)).all()
    return [{"game": r.game, "bet_type": r.bet_type, "size": r.size, "amount_czk": r.amount_hal / 100} for r in rows]


def typy_pro_spravu() -> list[dict]:
    """Hry a jejich typy sázek pro tabulku v administraci."""
    return [{"slug": slug, "name": hra.name, "typy": [t.data() for t in typy_hry(slug)]}
            for slug, hra in GAMES.items() if typy_hry(slug)]


def uloz_ceny(db: Session, ceny: list[CenaSazky]) -> int:
    """Nahradí všechny ceny sázek zadanými (nejdřív ověří všechny řádky); chyba -> ChybaParametru."""
    videne = set()
    radky = []
    for c in ceny:
        typ = najdi_typ(c.game, c.bet_type)
        if typ is None:
            raise ChybaParametru(f"Neznámý typ sázky: {c.game}/{c.bet_type}.")
        if c.size != 0 and c.size not in typ.velikosti:
            raise ChybaParametru(f"Neplatná velikost {c.size} u {c.game}/{c.bet_type}.")
        hal = round(c.amount_czk * 100)
        if not 0 < hal <= MAX_CENA_HAL or abs(hal - c.amount_czk * 100) > 1e-6:
            raise ChybaParametru(f"Neplatná cena u {c.game}/{c.bet_type}: kladná částka nejvýše na haléře.")
        if (c.game, c.bet_type, c.size) in videne:
            raise ChybaParametru(f"Duplicitní řádek: {c.game}/{c.bet_type}/{c.size}.")
        videne.add((c.game, c.bet_type, c.size))
        radky.append(BetPrice(game=c.game, bet_type=c.bet_type, size=c.size, amount_hal=hal))
    db.execute(delete(BetPrice))
    db.add_all(radky)
    db.commit()
    return len(radky)
