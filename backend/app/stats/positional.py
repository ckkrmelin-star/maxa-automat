"""Order statistics of a sorted draw: which values appear at the 1st, 2nd ... smallest position."""
import math
from collections.abc import Sequence

from app.stats.hypothesis import bh_adjust, gof_test
from app.stats.structure import quantile_classes

POSITION_BINS = 10


def order_stat_pmf(i: int, size: int, drawn: int) -> dict[int, float]:
    """P(i-th smallest = m) = C(m-1, i-1) * C(N-m, k-i) / C(N, k)."""
    total = math.comb(size, drawn)
    return {m: math.comb(m - 1, i - 1) * math.comb(size - m, drawn - i) / total
            for m in range(i, size - drawn + i + 1)}


def order_stats(seqs: Sequence[Sequence[int]], size: int, drawn: int, top: int = 3) -> dict | None:
    """Per position of the sorted draw: observed vs exact distribution, plus mean gaps between neighbours."""
    n = len(seqs)
    if drawn < 2 or drawn >= size or n < 30:
        return None
    sorted_draws = [sorted(d) for d in seqs]
    positions = []
    for i in range(1, drawn + 1):
        pmf = order_stat_pmf(i, size, drawn)
        values = [d[i - 1] for d in sorted_draws]
        counts: dict[int, int] = {}
        for v in values:
            counts[v] = counts.get(v, 0) + 1
        mapping, probs, _ = quantile_classes(pmf, min(POSITION_BINS, len(pmf)))
        binned = [0] * len(probs)
        for v, c in counts.items():
            binned[mapping[v]] += c
        test = gof_test(binned, probs)
        best = sorted(counts, key=lambda v: (-counts[v], v))[:top]
        positions.append({
            "position": i,
            "mean": round(sum(values) / n, 2),
            "mean_expected": round(i * (size + 1) / (drawn + 1), 2),
            "top": [{"n": v, "count": counts[v], "expected": round(n * pmf.get(v, 0), 1)} for v in best],
            "stat": test["stat"], "df": test["df"], "p": test["p"],
        })
    for row, q in zip(positions, bh_adjust([r["p"] for r in positions]), strict=True):
        row["p"], row["q"] = round(row["p"], 4), round(q, 4)

    # Spacings ("delta system"): under a fair draw every spacing has the same mean (N+1)/(k+1).
    deltas = []
    for j in range(drawn):
        total = sum(d[j] - (d[j - 1] if j else 0) for d in sorted_draws)
        deltas.append({"position": j + 1, "mean": round(total / n, 2)})
    return {"positions": positions, "deltas": deltas, "delta_expected": round((size + 1) / (drawn + 1), 2),
            "significant": sum(1 for r in positions if r["q"] < 0.05)}
