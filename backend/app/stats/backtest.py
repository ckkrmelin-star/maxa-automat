"""Walk-forward backtest of simple selection rules against pure chance.

At each evaluated draw t, every rule only sees draws before t. The result shows
the mean number of hits with a 95 % confidence interval next to the value
expected from a random pick, so a "winning" rule is visibly within noise.
"""
import math
import random
from collections import deque
from collections.abc import Sequence

from app.stats.hypothesis import mean_ci, two_sided_normal_p

RULES = {
    "hot_all": "Nejčastější čísla (celá historie)",
    "hot_100": "Nejčastější čísla (posledních 100 tahů)",
    "cold": "Nejdéle netažená čísla",
    "transition": "Nejčastější následníci předchozího tahu",
    "ema": "Nejvyšší EMA ~150 tahů (jádro modelu „Živá vlna“)",
    "hybrid": "Hybrid: polovina nejčastějších + polovina nejdéle netažených",
    "consensus": "Konsenzus pravidel (součet pořadí, jádro „hlasování“)",
    "random": "Náhodný výběr (kontrola)",
}
EMA_SPAN = 150


def _top(scores: Sequence[float], pick: int, size: int) -> list[int]:
    return sorted(range(1, size + 1), key=lambda x: (-scores[x], x))[:pick]


def _hybrid(hot: list[int], cold: list[int], pick: int) -> list[int]:
    chosen: list[int] = []
    for x in hot[: (pick + 1) // 2] + cold:
        if x not in chosen:
            chosen.append(x)
        if len(chosen) == pick:
            break
    return chosen


def _consensus(rankings: list[list[int]], pick: int, size: int) -> list[int]:
    """Borda count over complete rankings: lower summed rank = stronger consensus."""
    score = [0.0] * (size + 1)
    for ranking in rankings:
        for pos, x in enumerate(ranking):
            score[x] -= pos
    return _top(score, pick, size)


def walk_forward(seqs: Sequence[Sequence[int]], size: int, drawn: int, pick: int,
                 warmup: int | None = None, max_steps: int = 2000, seed: int = 12345) -> dict | None:
    n = len(seqs)
    warmup = warmup if warmup is not None else min(500, n // 4)
    if n - warmup < 30:
        return None
    stride = max(1, math.ceil((n - warmup) / max_steps))
    rng = random.Random(seed)

    counts = [0] * (size + 1)
    last = [-1] * (size + 1)
    window: deque[Sequence[int]] = deque()
    win_counts = [0] * (size + 1)
    follow = [[0] * (size + 1) for _ in range(size + 1)]
    hits: dict[str, list[int]] = {k: [] for k in RULES}
    alpha = 2.0 / (EMA_SPAN + 1)
    ema = [drawn / size] * (size + 1)

    def absorb(i: int) -> None:
        draw = seqs[i]
        hit = set(draw)
        for x in range(1, size + 1):
            ema[x] = alpha * (1.0 if x in hit else 0.0) + (1 - alpha) * ema[x]
        for x in draw:
            counts[x] += 1
            last[x] = i
            win_counts[x] += 1
        window.append(draw)
        if len(window) > 100:
            for x in window.popleft():
                win_counts[x] -= 1
        if i > 0:
            for a in seqs[i - 1]:
                row = follow[a]
                for b in draw:
                    row[b] += 1

    for i in range(warmup):
        absorb(i)

    for t in range(warmup, n):
        if (t - warmup) % stride == 0:
            target = set(seqs[t])
            prev = seqs[t - 1]
            gaps = [0] + [t - last[x] if last[x] >= 0 else t + 1 for x in range(1, size + 1)]
            trans = [0] * (size + 1)
            for a in prev:
                row = follow[a]
                for b in range(1, size + 1):
                    trans[b] += row[b]
            full = {name: _top(sc, size, size) for name, sc in
                    (("hot_all", counts), ("hot_100", win_counts), ("cold", gaps), ("transition", trans))}
            picks = {name: ranking[:pick] for name, ranking in full.items()}
            picks["ema"] = _top(ema, pick, size)
            picks["hybrid"] = _hybrid(full["hot_all"], full["cold"], pick)
            picks["consensus"] = _consensus(list(full.values()), pick, size)
            picks["random"] = rng.sample(range(1, size + 1), pick)
            for rule, chosen in picks.items():
                hits[rule].append(sum(1 for x in chosen if x in target))
        absorb(t)

    expected = pick * drawn / size
    # Hypergeometric variance of hits for a fixed pick of `pick` numbers.
    var = pick * (drawn / size) * ((size - drawn) / size) * ((size - pick) / (size - 1)) if size > 1 else 0
    sd = math.sqrt(var)
    rules = []
    for rule, values in hits.items():
        steps = len(values)
        mean = sum(values) / steps if steps else 0.0
        lo, hi = mean_ci(mean, sd, steps)
        z = (mean - expected) / (sd / math.sqrt(steps)) if steps and sd else 0.0
        rules.append({
            "rule": rule,
            "label": RULES[rule],
            "steps": steps,
            "mean_hits": round(mean, 4),
            "ci95": [round(lo, 4), round(hi, 4)],
            "z": round(z, 2),
            "p": round(two_sided_normal_p(z), 4),
        })
    return {"pick": pick, "warmup": warmup, "stride": stride, "expected_hits": round(expected, 4),
            "rules": rules}
