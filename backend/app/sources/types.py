"""Source-independent representation of a parsed drawing and its validation."""
from dataclasses import dataclass, field
from datetime import datetime

from app.games import Game


@dataclass
class DrawIn:
    game: str
    source_id: str
    line: int
    drawn_at: datetime  # local Europe/Prague time, naive
    slot: str | None
    numbers: dict[str, list[int]]
    meta: dict = field(default_factory=dict)


def validation_error(game: Game, draw: DrawIn) -> str | None:
    """Why the draw is invalid (Czech, shown to the administrator), or None when it is fine.

    Every pool needs the right count of distinct numbers within range, the slot must be one the
    game knows, and no unknown pools are allowed.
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


def is_valid(game: Game, draw: DrawIn) -> bool:
    return validation_error(game, draw) is None
