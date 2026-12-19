"""Profil posledního tahu vůči historii před ním (čistě popisně)."""
import math
from collections.abc import Sequence

from app.stats.hypothesis import hypergeometricka_pravdepodobnost, poissonova_p_dvoustranna
from app.stats.structure import profil_tahu


def profil_posledniho_tahu(seqs: Sequence[Sequence[int]], size: int, drawn: int) -> dict | None:
    """Pro každé číslo posledního tahu: pořadí podle četnosti, mezera před tahem a rekordní mezera;
    dále jak neobvyklá je struktura tahu a kolik dřívějších tahů s ním sdílelo mnoho čísel."""
    n = len(seqs)
    if n < 30 or drawn >= size:
        return None
    last, history = seqs[-1], seqs[:-1]
    counts = [0] * (size + 1)
    last_seen = [-1] * (size + 1)
    max_gap = [0] * (size + 1)
    for i, d in enumerate(history):
        for x in d:
            gap = i - last_seen[x] - 1
            max_gap[x] = max(max_gap[x], gap)
            counts[x] += 1
            last_seen[x] = i
    order = sorted(range(1, size + 1), key=lambda x: (-counts[x], x))
    rank = {x: i + 1 for i, x in enumerate(order)}
    h = len(history)
    numbers = []
    for x in sorted(last):
        gap = h - last_seen[x] - 1
        mean_gap = round(h / counts[x] - 1, 1) if counts[x] else None
        numbers.append({"n": x, "count": counts[x], "rank": rank[x], "gap_before": gap,
                        "max_gap": max(max_gap[x], gap), "mean_gap": mean_gap})

    # Analogie: dřívější tahy, které s posledním tahem sdílejí aspoň `need` čísel.
    need = max(2, math.ceil(drawn / 2))
    mask = sum(1 << x for x in last)
    overlaps = [(sum(1 << x for x in d) & mask).bit_count() for d in history]
    observed = sum(1 for o in overlaps if o >= need)
    p_need = sum(hypergeometricka_pravdepodobnost(size, drawn, drawn, k) for k in range(need, drawn + 1))
    expected = h * p_need
    best = max(overlaps) if overlaps else 0
    return {
        "numbers": numbers,
        "expected_count": round(h * drawn / size, 1),
        "structure": profil_tahu(last, size, drawn),
        "analogues": {"need": need, "observed": observed, "expected": round(expected, 2),
                      "p": round(poissonova_p_dvoustranna(observed, expected), 4) if expected > 0 else 1.0,
                      "max_overlap": best, "max_overlap_count": sum(1 for o in overlaps if o == best)},
    }
