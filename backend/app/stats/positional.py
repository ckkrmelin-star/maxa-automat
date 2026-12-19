"""Pořádkové statistiky seřazeného tahu: jaké hodnoty padají na 1., 2. … nejmenší pozici."""
import math
from collections.abc import Sequence

from app.stats.hypothesis import bh_korekce, testuj_dobrou_shodu
from app.stats.structure import kvantilove_tridy

POSITION_BINS = 10


def rozdeleni_poradove_statistiky(i: int, size: int, drawn: int) -> dict[int, float]:
    """P(i-té nejmenší = m) = C(m-1, i-1) * C(N-m, k-i) / C(N, k)."""
    total = math.comb(size, drawn)
    return {m: math.comb(m - 1, i - 1) * math.comb(size - m, drawn - i) / total
            for m in range(i, size - drawn + i + 1)}


def poradove_statistiky(seqs: Sequence[Sequence[int]], size: int, drawn: int, top: int = 3) -> dict | None:
    """Pro každou pozici seřazeného tahu: pozorované vs. přesné rozdělení, plus průměrné rozestupy sousedů."""
    n = len(seqs)
    if drawn < 2 or drawn >= size or n < 30:
        return None
    sorted_draws = [sorted(d) for d in seqs]
    positions = []
    for i in range(1, drawn + 1):
        pmf = rozdeleni_poradove_statistiky(i, size, drawn)
        values = [d[i - 1] for d in sorted_draws]
        counts: dict[int, int] = {}
        for v in values:
            counts[v] = counts.get(v, 0) + 1
        mapping, probs, _ = kvantilove_tridy(pmf, min(POSITION_BINS, len(pmf)))
        binned = [0] * len(probs)
        for v, c in counts.items():
            binned[mapping[v]] += c
        test = testuj_dobrou_shodu(binned, probs)
        best = sorted(counts, key=lambda v: (-counts[v], v))[:top]
        positions.append({
            "position": i,
            "mean": round(sum(values) / n, 2),
            "mean_expected": round(i * (size + 1) / (drawn + 1), 2),
            "top": [{"n": v, "count": counts[v], "expected": round(n * pmf.get(v, 0), 1)} for v in best],
            "stat": test["stat"], "df": test["df"], "p": test["p"],
        })
    for row, q in zip(positions, bh_korekce([r["p"] for r in positions]), strict=True):
        row["p"], row["q"] = round(row["p"], 4), round(q, 4)

    # Rozestupy („delta systém“): při férovém tahu má každý rozestup stejný průměr (N+1)/(k+1).
    deltas = []
    for j in range(drawn):
        total = sum(d[j] - (d[j - 1] if j else 0) for d in sorted_draws)
        deltas.append({"position": j + 1, "mean": round(total / n, 2)})
    return {"positions": positions, "deltas": deltas, "delta_expected": round((size + 1) / (drawn + 1), 2),
            "significant": sum(1 for r in positions if r["q"] < 0.05)}
