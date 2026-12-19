"""Typy sázek jednotlivých loterií pro rozpis vybraných čísel (jediné místo s pravidly her).

Dva druhy sázek:
- „skupiny“ (MAXA Kombi / Kombi Plus): každá skupina (sólo až pětice) je samostatná sázka a vyhrává
  sama za sebe, když padnou všechna její čísla;
- „sloupce“ (Sportka, MAXA Šestka, Eurojackpot, Euromiliony, Šťastných 10, Keno, Rychlá 6): sloupec
  `velikost` čísel hlavního osudí (+ případně čísla doplňkového osudí), rozepsaný plně (všechny
  kombinace = systémová sázka), zkráceně (krytí všech t-tic) nebo jako jediný tiket.
"""
from dataclasses import dataclass, field

REZIMY = {
    "struktura": "Pevná struktura skupin (např. 1×T + 2×D + 1×S)",
    "vsechny": "Všechny skupiny zvolené velikosti z vybraných čísel",
    "plny": "Plný rozpis (všechny kombinace, systémová sázka)",
    "zkraceny": "Zkrácený rozpis (každá t-tice vybraných čísel aspoň v jednom sloupci)",
    "jeden": "Jeden tiket z prvních čísel výběru",
}
NAZVY_SKUPIN = {1: "sólo", 2: "dvojice", 3: "trojice", 4: "čtveřice", 5: "pětice"}


@dataclass(frozen=True)
class TypSazky:
    """Jeden typ sázky hry. `doplnkova`: osudí -> počet jeho čísel v jednom sloupci."""

    klic: str
    nazev: str
    druh: str  # "skupiny" | "sloupce"
    velikosti: tuple[int, ...]
    popis: str
    rezimy: tuple[str, ...]
    doplnkova: dict[str, int] = field(default_factory=dict)

    def data(self) -> dict:
        """Popis typu pro API (klíče JSON jsou kontrakt s frontendem)."""
        return {"klic": self.klic, "nazev": self.nazev, "druh": self.druh, "velikosti": list(self.velikosti),
                "popis": self.popis, "rezimy": [{"klic": r, "nazev": REZIMY[r]} for r in self.rezimy],
                "doplnkova": self.doplnkova,
                "nazvy_velikosti": {str(k): NAZVY_SKUPIN.get(k, f"{k} čísel") for k in self.velikosti}
                if self.druh == "skupiny" else {}}


SKUPINY = ("struktura", "vsechny")
SLOUPCE = ("plny", "zkraceny", "jeden")
_SKUPINY_MAXA = "Každá skupina je samostatná sázka; vyhrává, když v jednom tahu padnou všechna její čísla."


def _sloupec(klic: str, nazev: str, velikosti: tuple[int, ...], popis: str, **kw) -> TypSazky:
    return TypSazky(klic, nazev, "sloupce", velikosti, popis, SLOUPCE, **kw)


TYPY_SAZEK: dict[str, tuple[TypSazky, ...]] = {
    "maxa": (
        TypSazky("kombi", "Kombi", "skupiny", (1, 2, 3, 4, 5), _SKUPINY_MAXA, SKUPINY),
        TypSazky("kombi_plus", "Kombi Plus", "skupiny", (1, 2, 3, 4, 5), _SKUPINY_MAXA, SKUPINY),
        _sloupec("sestka", "Šestka", (6,), "Sloupec 6 čísel ze 49."),
    ),
    "sportka": (_sloupec("sloupec", "Sloupec / systémová sázka", (6,), "Sloupec 6 čísel ze 49."),),
    "eurojackpot": (_sloupec("sloupec", "Sloupec 5 + 2", (5,), "5 hlavních čísel z 50 a 2 Euro čísla z 12.",
                             doplnkova={"euro": 2}),),
    "euromiliony": (_sloupec("sloupec", "Sloupec 7 + 1", (7,), "7 hlavních čísel z 35 a 1 doplňkové číslo z 5.",
                             doplnkova={"bonus": 1}),),
    "stastnych10": (_sloupec("tiket", "Tiket (1–10 čísel)", tuple(range(1, 11)),
                             "Tiket se zvoleným počtem čísel (1–10) z 80."),),
    "keno": (_sloupec("tiket", "Tiket (1–10 čísel)", tuple(range(1, 11)),
                      "Tiket se zvoleným počtem čísel (1–10) z 60."),),
    "rychla6": (_sloupec("sloupec", "Sloupec 6 čísel", (6,), "6 čísel z 26."),),
}


def typy_hry(slug: str) -> tuple[TypSazky, ...]:
    """Typy sázek hry (prázdné pro hru bez definovaných sázek)."""
    return TYPY_SAZEK.get(slug, ())


def najdi_typ(slug: str, klic: str) -> TypSazky | None:
    """Typ sázky hry podle klíče, nebo None."""
    return next((t for t in typy_hry(slug) if t.klic == klic), None)
