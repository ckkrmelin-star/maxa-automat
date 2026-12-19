"""Profile of the most recent draw against the history before it (purely descriptive)."""
import math
from collections.abc import Sequence

from app.stats.hypothesis import hypergeom_pmf, poisson_two_sided
from app.stats.structure import draw_profile


def last_draw_profile(seqs: Sequence[Sequence[int]], size: int, drawn: int) -> dict | None:
    """For each number of the last draw: rank by frequency, gap before the draw and its record gap;
    then how unusual the draw's structure is and how many earlier draws shared many numbers with it."""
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

    # Analogues: earlier draws sharing at least `need` numbers with the last draw.
    need = max(2, math.ceil(drawn / 2))
    mask = sum(1 << x for x in last)
    overlaps = [(sum(1 << x for x in d) & mask).bit_count() for d in history]
    observed = sum(1 for o in overlaps if o >= need)
    p_need = sum(hypergeom_pmf(size, drawn, drawn, k) for k in range(need, drawn + 1))
    expected = h * p_need
    best = max(overlaps) if overlaps else 0
    return {
        "numbers": numbers,
        "expected_count": round(h * drawn / size, 1),
        "structure": draw_profile(last, size, drawn),
        "analogues": {"need": need, "observed": observed, "expected": round(expected, 2),
                      "p": round(poisson_two_sided(observed, expected), 4) if expected > 0 else 1.0,
                      "max_overlap": best, "max_overlap_count": sum(1 for o in overlaps if o == best)},
    }
