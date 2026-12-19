"""Vyhodnocení uložených sad proti tahům, které proběhly po jejich uložení (počítá se při čtení)."""
from collections import Counter
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import serializuj_tah
from app.games import Hra
from app.models import Draw, SavedSet

MAX_TAHU = 30  # kolik tahů po uložení se vyhodnocuje
MAX_SAZEK_PO_JEDNE = 100  # do tohoto počtu sázek se vrací výsledek každé sázky zvlášť


def tahy_po(db: Session, hra: Hra, po, limit: int = MAX_TAHU) -> list[Draw]:
    """Nejvýše `limit` tahů hry po čase `po` (chronologicky); první z nich je cílový tah sady."""
    stmt = select(Draw).where(Draw.game == hra.slug)
    if po is not None:
        stmt = stmt.where(Draw.drawn_at > po)
    return list(db.scalars(stmt.order_by(Draw.drawn_at, Draw.line).limit(limit)).all())


def _vysledek_sazky(sazka: dict, hlavni: set[int], tah: dict) -> tuple[str, bool]:
    """Popisek shody sázky („3“ nebo „3+1“ u doplňkových osudí) a zda padla všechna její čísla."""
    m = len(set(sazka["cisla"]) & hlavni)
    dopl = sazka.get("doplnkova") or {}
    if not dopl:
        return str(m), m == len(sazka["cisla"])
    e = sum(len(set(v) & set(tah.get(k, []))) for k, v in dopl.items())
    return f"{m}+{e}", m == len(sazka["cisla"]) and e == sum(len(v) for v in dopl.values())


def vyhodnot(hra: Hra, sada: SavedSet, tahy: Sequence[Draw]) -> dict:
    """Zásahy výběru po osudích a výsledky sázek rozpisu v každém tahu po uložení sady."""
    main = hra.hlavni_osudi
    sazky = (sada.layout or {}).get("sazky") or []
    vybrano = len(sada.numbers.get(main.name, []))
    radky = []
    for d in tahy:
        hlavni = set(d.numbers.get(main.name, []))
        zasahy = {name: sorted(set(vals) & set(d.numbers.get(name, []))) for name, vals in sada.numbers.items()}
        rozdeleni: Counter = Counter()
        plne = 0
        po_jedne = []
        for s in sazky:
            popisek, vse = _vysledek_sazky(s, hlavni, d.numbers)
            rozdeleni[popisek] += 1
            plne += vse
            po_jedne.append(popisek)
        radky.append(serializuj_tah(d) | {
            "zasahy": zasahy, "plne_shody": plne,
            "rozdeleni": [{"shoda": k, "sazek": v} for k, v in sorted(rozdeleni.items(), reverse=True)],
            "sazky": po_jedne if len(sazky) <= MAX_SAZEK_PO_JEDNE else None})
    hlavni_zasahy = [len(r["zasahy"].get(main.name, [])) for r in radky]
    return {
        "cilovy_tah": radky[0] if radky else None,
        "tahy": radky,
        "souhrn": {"tahu": len(radky), "max_zasahu": max(hlavni_zasahy, default=None),
                   "prumer_zasahu": round(sum(hlavni_zasahy) / len(radky), 3) if radky else None,
                   "nahoda_prumer": round(vybrano * main.drawn / main.size, 3),
                   "plne_shody": sum(r["plne_shody"] for r in radky)},
    }
