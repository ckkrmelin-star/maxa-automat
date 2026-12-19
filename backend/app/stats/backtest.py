"""Postupný zpětný test jednoduchých pravidel výběru proti čisté náhodě.

V každém hodnoceném tahu t vidí každé pravidlo jen tahy před t. Výsledek ukazuje
průměrný počet zásahů s 95% intervalem spolehlivosti vedle hodnoty očekávané
u náhodného výběru, takže je vidět, že „vítězné“ pravidlo leží v mezích šumu.
"""
import math
import random
from collections import deque
from collections.abc import Sequence

from app.stats.hypothesis import dvoustranna_normalni_p, interval_spolehlivosti_prumeru

RULES = {
    "hot_all": "Nejčastější čísla (celá historie)",
    "hot_100": "Nejčastější čísla (posledních {okno} tahů)",
    "cold": "Nejdéle netažená čísla",
    "transition": "Nejčastější následníci předchozího tahu",
    "ema": "Nejvyšší EMA ~{ema} tahů (jádro modelu „Živá vlna“)",
    "hybrid": "Hybrid: polovina nejčastějších + polovina nejdéle netažených",
    "consensus": "Konsenzus pravidel (součet pořadí, jádro „hlasování“)",
    "random": "Náhodný výběr (kontrola)",
}
EMA_SPAN = 150


def _nejlepsi(scores: Sequence[float], pick: int, size: int) -> list[int]:
    return sorted(range(1, size + 1), key=lambda x: (-scores[x], x))[:pick]


def _hybridni_vyber(hot: list[int], cold: list[int], pick: int) -> list[int]:
    chosen: list[int] = []
    for x in hot[: (pick + 1) // 2] + cold:
        if x not in chosen:
            chosen.append(x)
        if len(chosen) == pick:
            break
    return chosen


def _konsenzus(rankings: list[list[int]], pick: int, size: int) -> list[int]:
    """Bordovo hlasování přes úplná pořadí: nižší součet pořadí = silnější konsenzus."""
    score = [0.0] * (size + 1)
    for ranking in rankings:
        for pos, x in enumerate(ranking):
            score[x] -= pos
    return _nejlepsi(score, pick, size)


def postupny_zpetny_test(seqs: Sequence[Sequence[int]], size: int, drawn: int, pick: int,
                         warmup: int | None = None, max_steps: int = 2000, seed: int = 12345,
                         ema_span: int = EMA_SPAN, okno_horka: int = 100, max_warmup: int = 500) -> dict | None:
    """`okno_horka` = okno pravidla „nejčastější v posledních tazích“, `max_warmup` = horní mez zahřívání."""
    n = len(seqs)
    warmup = warmup if warmup is not None else min(max_warmup, n // 4)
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
    alpha = 2.0 / (ema_span + 1)
    ema = [drawn / size] * (size + 1)

    def zapocitej(i: int) -> None:
        draw = seqs[i]
        hit = set(draw)
        for x in range(1, size + 1):
            ema[x] = alpha * (1.0 if x in hit else 0.0) + (1 - alpha) * ema[x]
        for x in draw:
            counts[x] += 1
            last[x] = i
            win_counts[x] += 1
        window.append(draw)
        if len(window) > okno_horka:
            for x in window.popleft():
                win_counts[x] -= 1
        if i > 0:
            for a in seqs[i - 1]:
                row = follow[a]
                for b in draw:
                    row[b] += 1

    for i in range(warmup):
        zapocitej(i)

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
            full = {name: _nejlepsi(sc, size, size) for name, sc in
                    (("hot_all", counts), ("hot_100", win_counts), ("cold", gaps), ("transition", trans))}
            picks = {name: ranking[:pick] for name, ranking in full.items()}
            picks["ema"] = _nejlepsi(ema, pick, size)
            picks["hybrid"] = _hybridni_vyber(full["hot_all"], full["cold"], pick)
            picks["consensus"] = _konsenzus(list(full.values()), pick, size)
            picks["random"] = rng.sample(range(1, size + 1), pick)
            for rule, chosen in picks.items():
                hits[rule].append(sum(1 for x in chosen if x in target))
        zapocitej(t)

    expected = pick * drawn / size
    # Hypergeometrický rozptyl zásahů pro pevný výběr `pick` čísel.
    var = pick * (drawn / size) * ((size - drawn) / size) * ((size - pick) / (size - 1)) if size > 1 else 0
    sd = math.sqrt(var)
    rules = []
    for rule, values in hits.items():
        steps = len(values)
        mean = sum(values) / steps if steps else 0.0
        lo, hi = interval_spolehlivosti_prumeru(mean, sd, steps)
        z = (mean - expected) / (sd / math.sqrt(steps)) if steps and sd else 0.0
        rules.append({
            "rule": rule,
            "label": RULES[rule].format(okno=okno_horka, ema=ema_span),
            "steps": steps,
            "mean_hits": round(mean, 4),
            "ci95": [round(lo, 4), round(hi, 4)],
            "z": round(z, 2),
            "p": round(dvoustranna_normalni_p(z), 4),
        })
    return {"pick": pick, "warmup": warmup, "stride": stride, "expected_hits": round(expected, 4),
            "rules": rules}
