"""Na zdroji nezávislá podoba rozebraného tahu a jeho kontrola."""
from dataclasses import dataclass, field
from datetime import datetime

from app.games import Hra


@dataclass
class VstupniTah:
    """Tah připravený k uložení (ještě bez ID v databázi)."""

    game: str
    source_id: str
    line: int
    drawn_at: datetime  # místní čas Europe/Prague, bez časové zóny
    slot: str | None
    numbers: dict[str, list[int]]
    meta: dict = field(default_factory=dict)


def chyba_validace(game: Hra, draw: VstupniTah) -> str | None:
    """Proč je tah neplatný (text pro správce), nebo None, když je v pořádku.

    Každé osudí musí mít správný počet různých čísel v rozsahu, čas tahu musí být jeden
    z těch, které hra zná, a neznámá osudí nejsou povolena.
    """
    if not isinstance(draw.numbers, dict):
        return "Čísla musí být zadána po osudích."
    unknown = set(draw.numbers) - {p.name for p in game.pools}
    if unknown:
        return f"Neznámý osudí: {', '.join(sorted(unknown))}."
    for pool in game.pools:
        nums = draw.numbers.get(pool.name)
        if not isinstance(nums, list) or not nums:
            return f"{pool.label}: chybí čísla."
        if not all(isinstance(n, int) and not isinstance(n, bool) for n in nums):
            return f"{pool.label}: čísla musí být celá čísla."
        if len(nums) != pool.drawn:
            return f"{pool.label}: očekáváno {pool.drawn} čísel, zadáno {len(nums)}."
        if not all(1 <= n <= pool.size for n in nums):
            return f"{pool.label}: čísla musí být v rozsahu 1–{pool.size}."
        if len(set(nums)) != len(nums):
            return f"{pool.label}: čísla se nesmí opakovat."
    if draw.slot is not None and draw.slot not in game.slots:
        allowed = ", ".join(game.slots) if game.slots else "žádný (hra nemá časy tahů)"
        return f"Neplatný čas tahu „{draw.slot}“, povoleno: {allowed}."
    if draw.line < 1 or draw.line > 9:
        return "Řádek (line) musí být 1–9."
    return None


def je_platny(game: Hra, draw: VstupniTah) -> bool:
    """Projde tah kontrolou?"""
    return chyba_validace(game, draw) is None
