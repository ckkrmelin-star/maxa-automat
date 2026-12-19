"""Podporované hry a jejich osudí."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Osudi:
    """Jedno osudí hry (např. hlavní čísla, Euro čísla)."""

    name: str  # klíč v Draw.numbers
    label: str
    size: int  # čísla 1..size
    drawn: int  # kolik čísel vylosuje jeden tah
    ordered: bool = False  # záleží i na pořadí tažení (Rychlá 6)


@dataclass(frozen=True)
class Hra:
    """Loterijní hra: osudí, provozovatel a možné časy tahů."""

    slug: str
    name: str
    operator: str
    source: str  # "allwyn" | "maxa"
    pools: tuple[Osudi, ...]
    quick: bool = False  # losuje se každých pár minut
    slots: tuple[str, ...] = ()  # možné hodnoty Draw.slot (čas tahu)
    slot_label: str | None = None

    @property
    def hlavni_osudi(self) -> Osudi:
        """První osudí hry — hlavní čísla."""
        return self.pools[0]

    def verejna_data(self) -> dict:
        """Popis hry pro API (klíče JSON jsou kontrakt s frontendem)."""
        return {
            "slug": self.slug,
            "name": self.name,
            "operator": self.operator,
            "quick": self.quick,
            "slots": list(self.slots),
            "slot_label": self.slot_label,
            "pools": [
                {"name": p.name, "label": p.label, "size": p.size, "drawn": p.drawn, "ordered": p.ordered}
                for p in self.pools
            ],
        }


_MAIN_49_6 = Osudi("main", "Hlavní čísla", 49, 6)

GAMES: dict[str, Hra] = {
    g.slug: g
    for g in (
        Hra("maxa", "Maxa (denní)", "MAXA", "maxa", (_MAIN_49_6,),
            slots=("odpoledne", "vecer"), slot_label="Čas tahu"),
        Hra("sportka", "Sportka", "Allwyn", "allwyn", (_MAIN_49_6,),
            slots=("tah1", "tah2"), slot_label="Tah"),
        Hra("eurojackpot", "Eurojackpot", "Allwyn", "allwyn",
            (Osudi("main", "Hlavní čísla", 50, 5), Osudi("euro", "Euro čísla", 12, 2))),
        Hra("euromiliony", "Euromiliony", "Allwyn", "allwyn",
            (Osudi("main", "Hlavní čísla", 35, 7), Osudi("bonus", "Doplňkové číslo", 5, 1))),
        Hra("stastnych10", "Šťastných 10", "Allwyn", "allwyn",
            (Osudi("main", "Tažená čísla", 80, 20),),
            slots=("poledne", "vecer"), slot_label="Čas tahu"),
        Hra("keno", "Keno", "Allwyn", "allwyn", (Osudi("main", "Tažená čísla", 60, 12),), quick=True),
        Hra("rychla6", "Rychlá 6", "Allwyn", "allwyn",
            (Osudi("main", "Pořadí tažených čísel", 26, 22, ordered=True),), quick=True),
    )
}


def najdi_hru(slug: str) -> Hra:
    """Hra podle slugu; neznámý slug vyhodí KeyError."""
    try:
        return GAMES[slug]
    except KeyError:
        raise KeyError(f"Neznámá hra: {slug}") from None


def vychozi_pocet_vyberu(pool: Osudi) -> int:
    """Kolik čísel vybírá testovaná strategie (8 ze 49 jako v původní aplikaci)."""
    return max(1, min(pool.drawn, round(pool.size * 0.16)))
