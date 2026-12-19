"""Struktura jednoho tahu: parita, nízká/vysoká, součty, rozpětí, sousední čísla, desítky.

Každé pozorované rozdělení se porovnává s přesným rozdělením při férovém losování
k z N bez vracení (hypergeometrické / kombinatorické vzorce).
"""
import math
from collections.abc import Sequence
from functools import lru_cache

from app.stats.hypothesis import (
    bh_korekce,
    chi2_p_hodnota,
    dvoustranna_normalni_p,
    hypergeometricka_pravdepodobnost,
    testuj_dobrou_shodu,
)

CONSEC_WINDOWS = (100, 500, 1000)
N_CLASSES = 5


@lru_cache(maxsize=32)
def rozdeleni_souctu(size: int, drawn: int) -> dict[int, float]:
    """Přesné rozdělení součtu `drawn` různých čísel z 1..size (dynamické programování)."""
    max_sum = sum(range(size - drawn + 1, size + 1))
    dp = [[0.0] * (max_sum + 1) for _ in range(drawn + 1)]
    dp[0][0] = 1.0
    for v in range(1, size + 1):
        for j in range(min(drawn, v), 0, -1):
            prev, cur = dp[j - 1], dp[j]
            # cur[s] += prev[s - v] pro každé s >= v
            cur[v:] = [a + b for a, b in zip(cur[v:], prev[: max_sum + 1 - v], strict=True)]
    total = math.comb(size, drawn)
    return {s: c / total for s, c in enumerate(dp[drawn]) if c}


def rozdeleni_rozpeti(size: int, drawn: int) -> dict[int, float]:
    """P(max - min = r) = (N - r) * C(r - 1, k - 2) / C(N, k)."""
    total = math.comb(size, drawn)
    return {r: (size - r) * math.comb(r - 1, drawn - 2) / total for r in range(drawn - 1, size)}


def rozdeleni_sousedu(size: int, drawn: int) -> list[float]:
    """P(c sousedních dvojic) pro c = 0..k-1; tah s r běhy má k - r sousedních dvojic."""
    total = math.comb(size, drawn)
    out = [0.0] * drawn
    for runs in range(1, drawn + 1):
        out[drawn - runs] = math.comb(drawn - 1, runs - 1) * math.comb(size - drawn + 1, runs) / total
    return out


def kvantilove_tridy(pmf: dict[int, float], k: int = N_CLASSES) -> tuple[dict[int, int], list[float], list[str]]:
    """Rozdělí diskrétní rozdělení do k tříd s přibližně stejnou pravděpodobností."""
    mapping: dict[int, int] = {}
    cum = 0.0
    for v in sorted(pmf):
        mapping[v] = min(k - 1, int((cum + pmf[v] / 2) * k))
        cum += pmf[v]
    probs = [0.0] * k
    bounds: list[list[int]] = [[] for _ in range(k)]
    for v, c in mapping.items():
        probs[c] += pmf[v]
        bounds[c].append(v)
    labels = [f"{min(b)}–{max(b)}" if b else "–" for b in bounds]
    return mapping, probs, labels


def _tabulka_rozdeleni(values: Sequence[int], probs: Sequence[float], labels: Sequence[str]) -> dict:
    n = len(values)
    observed = [0] * len(probs)
    for v in values:
        observed[v] += 1
    test = testuj_dobrou_shodu(observed, probs)
    return {
        "rows": [{"label": lab, "observed": o, "expected": round(n * p, 1), "share": round(o / n, 4) if n else 0,
                  "share_expected": round(p, 4)} for lab, o, p in zip(labels, observed, probs, strict=True)],
        **test, "p": round(test["p"], 4),
    }


def pocetni_znak(counts: Sequence[int], size: int, good: int, drawn: int) -> dict:
    """Kolik tažených čísel padne do podmnožiny `good` čísel (lichá, nízká …)."""
    probs = [hypergeometricka_pravdepodobnost(size, good, drawn, x) for x in range(drawn + 1)]
    n = len(counts)
    dist = _tabulka_rozdeleni(counts, probs, [str(x) for x in range(drawn + 1)])
    return {**dist, "mean": round(sum(counts) / n, 3) if n else None,
            "mean_expected": round(drawn * good / size, 3)}


def tridni_znak(values: Sequence[int], pmf: dict[int, float]) -> dict:
    mapping, probs, labels = kvantilove_tridy(pmf)
    n = len(values)
    mean_t = sum(v * p for v, p in pmf.items())
    return {**_tabulka_rozdeleni([mapping[v] for v in values], probs, labels),
            "mean": round(sum(values) / n, 2) if n else None, "mean_expected": round(mean_t, 2)}


def sousedni_dvojice(draw: Sequence[int]) -> int:
    s = sorted(draw)
    return sum(1 for a, b in zip(s[:-1], s[1:], strict=True) if b == a + 1)


def statistiky_sousedu(seqs: Sequence[Sequence[int]], size: int, drawn: int) -> dict:
    pmf = rozdeleni_sousedu(size, drawn)
    pairs = [sousedni_dvojice(d) for d in seqs]
    top = min(drawn - 1, 3)
    probs = pmf[:top] + [sum(pmf[top:])]
    labels = [str(c) for c in range(top)] + [f"{top}+"]
    dist = _tabulka_rozdeleni([min(c, top) for c in pairs], probs, labels)
    p_any = 1 - pmf[0]
    windows = []
    for w in (*CONSEC_WINDOWS, len(seqs)):
        if w > len(seqs) or w < 30 or any(x["window"] == w for x in windows):
            continue
        share = sum(1 for c in pairs[-w:] if c) / w
        z = (share - p_any) / math.sqrt(p_any * (1 - p_any) / w) if 0 < p_any < 1 else 0.0
        windows.append({"window": w, "share": round(share, 4), "z": round(z, 2), "p": dvoustranna_normalni_p(z)})
    for row, q in zip(windows, bh_korekce([r["p"] for r in windows]), strict=True):
        row["p"], row["q"] = round(row["p"], 4), round(q, 4)
    n = len(seqs)
    mean_t = sum(c * p for c, p in enumerate(pmf))
    return {**dist, "share_any": round(sum(1 for c in pairs if c) / n, 4), "share_any_expected": round(p_any, 4),
            "mean": round(sum(pairs) / n, 3), "mean_expected": round(mean_t, 3), "windows": windows}


def statistiky_desitek(seqs: Sequence[Sequence[int]], size: int, drawn: int, width: int = 10) -> dict:
    """Součty po desítkách (1–10, 11–20, …) proti očekávání vícerozměrného hypergeometrického rozdělení."""
    n = len(seqs)
    groups = [(lo, min(size, lo + width - 1)) for lo in range(1, size + 1, width)]
    totals = [0] * len(groups)
    for d in seqs:
        for x in d:
            totals[(x - 1) // width] += 1
    fpc = (size - drawn) / (size - 1)
    rows, stat = [], 0.0
    for (lo, hi), obs in zip(groups, totals, strict=True):
        g = hi - lo + 1
        e = n * drawn * g / size
        var = n * drawn * (g / size) * (1 - g / size) * fpc
        stat += (obs - e) ** 2 / e if e else 0.0
        rows.append({"label": f"{lo}–{hi}", "observed": obs, "expected": round(e, 1),
                     "per_draw": round(obs / n, 3), "per_draw_expected": round(drawn * g / size, 3),
                     "z": round((obs - e) / math.sqrt(var), 2) if var > 0 else 0.0})
    stat /= fpc  # hrubý Pearson ~ (N-k)/(N-1) * chi2(G-1) pro vícerozměrné hypergeometrické četnosti
    df = len(groups) - 1
    return {"rows": rows, "stat": round(stat, 2), "df": df, "p": round(chi2_p_hodnota(stat, df), 4)}


def nejcastejsi_v_rozsahu(seqs: Sequence[Sequence[int]], lo: int, hi: int, top: int = 5) -> list[dict]:
    counts = [0] * (hi + 1)
    for d in seqs:
        for x in d:
            if lo <= x <= hi:
                counts[x] += 1
    best = sorted(range(lo, hi + 1), key=lambda x: (-counts[x], x))[:top]
    return [{"n": x, "count": counts[x]} for x in best]


def statistiky_struktury(seqs: Sequence[Sequence[int]], size: int, drawn: int) -> dict | None:
    """Všechna strukturní rozdělení jednoho osudí; None tam, kde nedávají smysl (k < 2, k = N)."""
    if drawn < 2 or drawn >= size or len(seqs) < 10:
        return None
    half = size // 2
    odd = [sum(1 for x in d if x % 2) for d in seqs]
    low = [sum(1 for x in d if x <= half) for d in seqs]
    out = {
        "odd": pocetni_znak(odd, size, (size + 1) // 2, drawn),
        "low": {**pocetni_znak(low, size, half, drawn), "boundary": half,
                "top_low": nejcastejsi_v_rozsahu(seqs, 1, half),
                "top_high": nejcastejsi_v_rozsahu(seqs, half + 1, size)},
        "sum_classes": tridni_znak([sum(d) for d in seqs], rozdeleni_souctu(size, drawn)),
        "range_classes": tridni_znak([max(d) - min(d) for d in seqs], rozdeleni_rozpeti(size, drawn)),
        "consecutive": statistiky_sousedu(seqs, size, drawn),
    }
    if size >= 20:
        out["groups"] = statistiky_desitek(seqs, size, drawn)
    return out


def profil_tahu(draw: Sequence[int], size: int, drawn: int) -> dict | None:
    """Kde leží jeden tah v teoretických rozděleních (percentily, pravděpodobnosti)."""
    if drawn < 2 or drawn >= size:
        return None
    s = sum(draw)
    pmf = rozdeleni_souctu(size, drawn)
    below = sum(p for v, p in pmf.items() if v < s)
    rng = max(draw) - min(draw)
    rpmf = rozdeleni_rozpeti(size, drawn)
    half = size // 2
    odd = sum(1 for x in draw if x % 2)
    low = sum(1 for x in draw if x <= half)
    pairs = sousedni_dvojice(draw)
    return {
        "sum": s, "sum_percentile": round(100 * (below + pmf.get(s, 0) / 2), 1),
        "range": rng, "range_percentile": round(100 * (sum(p for v, p in rpmf.items() if v < rng)
                                                       + rpmf.get(rng, 0) / 2), 1),
        "odd": odd, "odd_p": round(hypergeometricka_pravdepodobnost(size, (size + 1) // 2, drawn, odd), 4),
        "low": low, "low_p": round(hypergeometricka_pravdepodobnost(size, half, drawn, low), 4),
        "adjacent_pairs": pairs, "adjacent_p": round(rozdeleni_sousedu(size, drawn)[pairs], 4),
    }


def sance_na_shodu(size: int, drawn: int, ticket: int) -> list[dict]:
    """Přesná pravděpodobnost, že tiket s `ticket` čísly trefí právě m tažených čísel."""
    rows = []
    for m in range(min(ticket, drawn), -1, -1):
        p = hypergeometricka_pravdepodobnost(size, drawn, ticket, m)
        if p > 0:
            rows.append({"matches": m, "p": p, "one_in": round(1 / p, 1)})
    return rows
