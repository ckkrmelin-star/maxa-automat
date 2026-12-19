"""Popisné statistiky jednoho osudí: četnosti, mezery, trendy, součty."""
import math
from collections.abc import Sequence

WINDOWS = (20, 50, 100, 500)
EMA_SPAN = 150


def tabulka_cisel(seqs: Sequence[Sequence[int]], size: int, drawn: int,
                  windows: Sequence[int] = WINDOWS) -> list[dict]:
    """Přehled po jednotlivých číslech. `seqs` jsou tahy v chronologickém pořadí."""
    n = len(seqs)
    p = drawn / size
    alpha = 2.0 / (EMA_SPAN + 1)
    counts = [0] * (size + 1)
    last = [-1] * (size + 1)
    gap_sum = [0] * (size + 1)
    gap_cnt = [0] * (size + 1)
    gap_max = [0] * (size + 1)
    ema = [p] * (size + 1)

    for i, draw in enumerate(seqs):
        hit = set(draw)
        for num in range(1, size + 1):
            ema[num] = alpha * (1.0 if num in hit else 0.0) + (1 - alpha) * ema[num]
        for num in hit:
            if last[num] >= 0:
                gap = i - last[num] - 1
                gap_sum[num] += gap
                gap_cnt[num] += 1
                gap_max[num] = max(gap_max[num], gap)
            counts[num] += 1
            last[num] = i

    win_counts = {w: [0] * (size + 1) for w in windows}
    for w in windows:
        for draw in seqs[-w:]:
            for num in draw:
                win_counts[w][num] += 1

    expected = n * p
    sd = math.sqrt(n * p * (1 - p)) if n and p < 1 else 1.0
    short, long_ = min(windows), max(windows)
    rows = []
    for num in range(1, size + 1):
        current_gap = n - last[num] - 1 if last[num] >= 0 else n
        mean_gap = gap_sum[num] / gap_cnt[num] if gap_cnt[num] else None
        short_share = win_counts[short][num] / max(1, min(short, n))
        long_share = win_counts[long_][num] / max(1, min(long_, n))
        rows.append({
            "n": num,
            "count": counts[num],
            "expected": round(expected, 2),
            "z": round((counts[num] - expected) / sd, 2) if sd else 0.0,
            "windows": {str(w): win_counts[w][num] for w in windows},
            "gap": current_gap,
            "mean_gap": round(mean_gap, 2) if mean_gap is not None else None,
            "max_gap": max(gap_max[num], current_gap),
            "ema_pct": round(ema[num] * 100, 2),
            "momentum_pp": round((short_share - long_share) * 100, 2),
        })
    return rows


def teoreticka_mezera(size: int, drawn: int) -> float:
    """Průměrný počet tahů mezi dvěma výskyty jednoho čísla (geometrické rozdělení, bez paměti)."""
    p = drawn / size
    return (1 - p) / p


def statistiky_souctu(seqs: Sequence[Sequence[int]], size: int, drawn: int) -> dict:
    """Pozorované statistiky součtu a počtu sudých proti přesným teoretickým momentům."""
    n = len(seqs)
    sums = [sum(d) for d in seqs]
    evens = [sum(1 for x in d if x % 2 == 0) for d in seqs]
    mean_t = drawn * (size + 1) / 2
    var_t = drawn * (size + 1) * (size - drawn) / 12
    even_pool = size // 2
    even_t = drawn * even_pool / size
    if n == 0:
        return {"draws": 0, "sum_mean_expected": mean_t}
    mean_o = sum(sums) / n
    var_o = sum((s - mean_o) ** 2 for s in sums) / max(1, n - 1)
    dist: dict[str, int] = {}
    for e in evens:
        dist[str(e)] = dist.get(str(e), 0) + 1
    return {
        "draws": n,
        "sum_mean": round(mean_o, 2),
        "sum_mean_expected": round(mean_t, 2),
        "sum_sd": round(math.sqrt(var_o), 2),
        "sum_sd_expected": round(math.sqrt(var_t), 2),
        "sum_z": round((mean_o - mean_t) / math.sqrt(var_t / n), 2) if var_t > 0 else 0.0,
        "even_mean": round(sum(evens) / n, 3),
        "even_mean_expected": round(even_t, 3),
        "even_distribution": dict(sorted(dist.items(), key=lambda kv: int(kv[0]))),
    }


def poradi_na_pozicich(seqs: Sequence[Sequence[int]], size: int, drawn: int, top: int = 3) -> list[dict]:
    """Pro hry, kde záleží na pořadí: nejčastější čísla na každé pozici tažení."""
    from app.stats.hypothesis import testuj_rovnomernost

    out = []
    for pos in range(drawn):
        counts = [0] * (size + 1)
        for d in seqs:
            if pos < len(d):
                counts[d[pos]] += 1
        n = len(seqs)
        # Jedno číslo na pozici a tah: obyčejný test rovnoměrnosti 1 z N.
        test = testuj_rovnomernost(counts[1:], n, size, 1)
        best = sorted(range(1, size + 1), key=lambda x: -counts[x])[:top]
        out.append({
            "position": pos + 1,
            "top": [{"n": x, "count": counts[x]} for x in best],
            "expected": round(n / size, 2),
            "p": test["p"],
        })
    return out
