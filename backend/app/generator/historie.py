"""Historie skupin a sloupců rozpisu: kolikrát padla všechna čísla společně v jednom tahu vůči férové náhodě.

Postup jako `VLASTNI_SKUPINY` v původním vypocet.py: počet tahů, ve kterých padla všechna čísla
skupiny, očekávání n · C(N−k, d−k) / C(N, d), dvoustranný Poissonův test a BH korekce napříč
všemi skupinami rozpisu. Popisné srovnání historie, ne odhad budoucích tahů.
"""
import math
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.games import Hra, Osudi
from app.models import Draw
from app.stats.hypothesis import bh_korekce, poissonova_p_dvoustranna

MAX_SKUPIN_HISTORIE = 500
MAX_TAHU_HISTORIE = 20_000


def nacti_historii(db: Session, hra: Hra, limit: int = MAX_TAHU_HISTORIE) -> list[list[int]]:
    """Čísla hlavního osudí posledních `limit` tahů hry (všechny časy tahu)."""
    name = hra.hlavni_osudi.name
    stmt = (select(Draw.numbers).where(Draw.game == hra.slug)
            .order_by(Draw.drawn_at.desc(), Draw.line.desc()).limit(limit))
    return [n[name] for n in db.scalars(stmt) if name in n]


def _bitove_mapy(seqs: Sequence[Sequence[int]], size: int) -> list[int]:
    """Pro každé číslo celé číslo, jehož bit i je 1, když číslo padlo v tahu i."""
    maps = [0] * (size + 1)
    for i, d in enumerate(seqs):
        bit = 1 << i
        for x in d:
            maps[x] |= bit
    return maps


def pravdepodobnost_vsech(pool: Osudi, k: int) -> float:
    """Pravděpodobnost, že v jednom tahu padnou všechna čísla k-prvkové skupiny."""
    return math.comb(pool.size - k, pool.drawn - k) / math.comb(pool.size, pool.drawn)


def dopln_historii(hra: Hra, seqs: Sequence[Sequence[int]], sazky: list[dict]) -> dict:
    """Doplní do každé sázky `historie` {spolecne, ocekavano, p, q}; vrací souhrn (počet tahů, zda spočteno)."""
    pool = hra.hlavni_osudi
    skupiny = sorted({tuple(s["cisla"]) for s in sazky if len(s["cisla"]) <= pool.drawn})
    if not seqs or not skupiny:
        return {"tahu": len(seqs), "spocteno": False, "duvod": "Bez historie nebo skupin k porovnání."}
    if len(skupiny) > MAX_SKUPIN_HISTORIE:
        return {"tahu": len(seqs), "spocteno": False,
                "duvod": f"Historie se počítá nejvýše pro {MAX_SKUPIN_HISTORIE} různých skupin."}
    maps = _bitove_mapy(seqs, pool.size)
    vysledky = []
    for skupina in skupiny:
        bits = -1
        for x in skupina:
            bits &= maps[x]
        spolecne = bits.bit_count() if bits != -1 else 0
        ocekavano = len(seqs) * pravdepodobnost_vsech(pool, len(skupina))
        vysledky.append((skupina, spolecne, ocekavano, poissonova_p_dvoustranna(spolecne, ocekavano)))
    qs = bh_korekce([v[3] for v in vysledky])
    podle = {v[0]: {"spolecne": v[1], "ocekavano": round(v[2], 2), "p": round(v[3], 4), "q": round(q, 4)}
             for v, q in zip(vysledky, qs, strict=True)}
    for s in sazky:
        s["historie"] = podle.get(tuple(s["cisla"]))
    return {"tahu": len(seqs), "spocteno": True, "skupin": len(skupiny),
            "vyznamnych": sum(1 for h in podle.values() if h["q"] < 0.05)}
