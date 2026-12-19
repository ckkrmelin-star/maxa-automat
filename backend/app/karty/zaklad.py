"""Základní typy registru karet: parametr, karta a kontext výpočtu (hra / výřez dat)."""
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.games import Hra, Osudi
from app.models import Draw

TYPY = ("int", "float", "bool", "vyber")


class ChybaParametru(ValueError):
    """Neplatná hodnota parametru karty (zpráva je pro správce)."""


@dataclass(frozen=True)
class Parametr:
    """Jeden nastavitelný parametr karty. `vychozi` může být funkce hry (např. počet vybíraných čísel)."""

    nazev: str
    typ: str
    vychozi: Any
    popisek: str
    min: float | None = None
    max: float | None = None
    moznosti: tuple = ()

    def vychozi_pro(self, hra: Hra) -> Any:
        """Výchozí hodnota pro danou hru."""
        return self.vychozi(hra) if callable(self.vychozi) else self.vychozi

    def over(self, hodnota: Any) -> Any:
        """Zkontroluje typ a rozsah; vrací hodnotu převedenou na správný typ, jinak ChybaParametru."""
        if self.typ == "bool":
            if not isinstance(hodnota, bool):
                raise ChybaParametru(f"{self.nazev}: očekávána hodnota ano/ne.")
            return hodnota
        if self.typ == "vyber":
            if hodnota not in self.moznosti:
                raise ChybaParametru(f"{self.nazev}: povolené hodnoty jsou {', '.join(map(str, self.moznosti))}.")
            return hodnota
        if isinstance(hodnota, bool) or not isinstance(hodnota, int | float) or (
                isinstance(hodnota, float) and not math.isfinite(hodnota)):
            raise ChybaParametru(f"{self.nazev}: očekáváno konečné číslo.")
        if self.typ == "int":
            if hodnota != int(hodnota):
                raise ChybaParametru(f"{self.nazev}: očekáváno celé číslo.")
            hodnota = int(hodnota)
        else:
            try:
                hodnota = float(hodnota)
            except OverflowError:
                raise ChybaParametru(f"{self.nazev}: očekáváno konečné číslo.") from None
        if (self.min is not None and hodnota < self.min) or (self.max is not None and hodnota > self.max):
            raise ChybaParametru(f"{self.nazev}: hodnota musí být v rozsahu {self.min}–{self.max}.")
        return hodnota

    def schema(self, hra: Hra) -> dict:
        """Popis parametru pro administraci."""
        return {"nazev": self.nazev, "typ": self.typ, "vychozi": self.vychozi_pro(hra), "popisek": self.popisek,
                "min": self.min, "max": self.max, "moznosti": list(self.moznosti)}


def vzdy(_hra: Hra) -> bool:
    """Karta dává smysl pro každou hru."""
    return True


@dataclass(frozen=True)
class Karta:
    """Jedna karta registru.

    `rozsah`: „vyrez“ = počítá se pro každý výřez dat (všechny tahy / čas tahu), „hra“ = jednou za hru.
    `jen_vse`: karta rozsahu hry se ukazuje jen u výřezu všech tahů. `sekce`: „hlavni“ nebo „testy“
    (rozbalovací blok statistických testů).
    """

    klic: str
    nazev: str
    vypocet: Callable[[Any, dict], Any]
    parametry: tuple[Parametr, ...] = ()
    plati: Callable[[Hra], bool] = vzdy
    verejna: bool = False
    rozsah: str = "vyrez"
    jen_vse: bool = False
    sekce: str = "hlavni"

    def vychozi_parametry(self, hra: Hra) -> dict:
        """Výchozí hodnoty všech parametrů pro hru."""
        return {p.nazev: p.vychozi_pro(hra) for p in self.parametry}

    def over_parametry(self, hra: Hra, hodnoty: dict | None) -> dict:
        """Doplní chybějící parametry výchozími hodnotami a ověří zadané; neznámé názvy odmítne."""
        hodnoty = hodnoty or {}
        known = {p.nazev: p for p in self.parametry}
        unknown = sorted(set(hodnoty) - set(known))
        if unknown:
            raise ChybaParametru(f"Neznámé parametry: {', '.join(unknown)}.")
        out = self.vychozi_parametry(hra)
        for name, value in hodnoty.items():
            out[name] = known[name].over(value)
        return out


@dataclass
class KontextHry:
    """Data jedné hry pro výpočet karet; `pamet` sdílí mezivýsledky mezi kartami."""

    game: Hra
    draws: Sequence[Draw]
    target_day: int  # den v týdnu příštího tahu (0 = pondělí)
    vyrezy: dict[str, KontextVyrezu] = field(default_factory=dict)
    cache: dict = field(default_factory=dict)

    nazev = "hra"
    slot: str | None = None

    def pamet(self, klic: tuple, fn: Callable[[], Any]) -> Any:
        """Výsledek `fn` uložený pod klíčem (výpočet proběhne jen jednou)."""
        if klic not in self.cache:
            self.cache[klic] = fn()
        return self.cache[klic]

    def posloupnosti(self, pool: Osudi, draws: Sequence[Draw] | None = None) -> list[list[int]]:
        """Čísla daného osudí ze všech tahů, které ho obsahují."""
        return [d.numbers[pool.name] for d in (self.draws if draws is None else draws) if pool.name in d.numbers]


@dataclass
class KontextVyrezu:
    """Jeden výřez dat: všechny tahy (`slot` None) nebo jen jeden čas tahu."""

    hra: KontextHry
    nazev: str
    draws: Sequence[Draw]
    slot: str | None

    @property
    def game(self) -> Hra:
        return self.hra.game

    def pamet(self, klic: tuple, fn: Callable[[], Any]) -> Any:
        """Mezivýsledek výřezu (klíč doplněný o název výřezu)."""
        return self.hra.pamet((self.nazev, *klic), fn)

    def posloupnosti(self, pool: Osudi) -> list[list[int]]:
        """Čísla osudí v tomto výřezu (uložená v paměti)."""
        return self.pamet(("seqs", pool.name), lambda: self.hra.posloupnosti(pool, self.draws))
