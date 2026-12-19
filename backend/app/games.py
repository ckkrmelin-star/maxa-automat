"""Supported games and their number pools."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Pool:
    name: str  # key in Draw.numbers
    label: str
    size: int  # numbers 1..size
    drawn: int  # how many numbers one drawing produces
    ordered: bool = False  # the drawing order itself matters (Rychlá 6)


@dataclass(frozen=True)
class Game:
    slug: str
    name: str
    operator: str
    source: str  # "allwyn" | "maxa"
    pools: tuple[Pool, ...]
    quick: bool = False  # drawn every few minutes
    slots: tuple[str, ...] = ()  # possible values of Draw.slot
    slot_label: str | None = None

    @property
    def main(self) -> Pool:
        return self.pools[0]

    def to_public(self) -> dict:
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


_MAIN_49_6 = Pool("main", "Hlavní čísla", 49, 6)

GAMES: dict[str, Game] = {
    g.slug: g
    for g in (
        Game("maxa", "Maxa (denní)", "MAXA", "maxa", (_MAIN_49_6,),
             slots=("odpoledne", "vecer"), slot_label="Čas tahu"),
        Game("sportka", "Sportka", "Allwyn", "allwyn", (_MAIN_49_6,),
             slots=("tah1", "tah2"), slot_label="Tah"),
        Game("eurojackpot", "Eurojackpot", "Allwyn", "allwyn",
             (Pool("main", "Hlavní čísla", 50, 5), Pool("euro", "Euro čísla", 12, 2))),
        Game("euromiliony", "Euromiliony", "Allwyn", "allwyn",
             (Pool("main", "Hlavní čísla", 35, 7), Pool("bonus", "Doplňkové číslo", 5, 1))),
        Game("stastnych10", "Šťastných 10", "Allwyn", "allwyn",
             (Pool("main", "Tažená čísla", 80, 20),),
             slots=("poledne", "vecer"), slot_label="Čas tahu"),
        Game("keno", "Keno", "Allwyn", "allwyn", (Pool("main", "Tažená čísla", 60, 12),), quick=True),
        Game("rychla6", "Rychlá 6", "Allwyn", "allwyn",
             (Pool("main", "Pořadí tažených čísel", 26, 22, ordered=True),), quick=True),
    )
}


def get_game(slug: str) -> Game:
    try:
        return GAMES[slug]
    except KeyError:
        raise KeyError(f"Unknown game: {slug}") from None


def default_pick(pool: Pool) -> int:
    """How many numbers a backtested strategy picks (8 of 49 like the original app)."""
    return max(1, min(pool.drawn, round(pool.size * 0.16)))
