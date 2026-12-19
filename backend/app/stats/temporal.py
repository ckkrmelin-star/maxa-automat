"""Sériové (časové) vlastnosti posloupnosti tahů: říká minulost něco o příštím tahu?

Při férové loterii jsou tahy nezávislé, takže každý test zde má známé nulové rozdělení.
"""
import math
from collections.abc import Sequence

from app.stats.hypothesis import (
    bh_korekce,
    chi2_p_hodnota,
    dvoustranna_normalni_p,
    hypergeometricka_pravdepodobnost,
    mann_kendall_test,
    pearsonova_korelace,
    testuj_behy,
    testuj_dobrou_shodu,
    testuj_kontingenci,
)
from app.stats.structure import kvantilove_tridy, rozdeleni_souctu

MAX_LAG = 10
TREND_WINDOWS = (5, 10, 20)
RECENT_WINDOWS = (100, 500, 1000)
HAZARD_BINS = 8


def _zaokrouhli_s_q(rows: list[dict]) -> None:
    for row, q in zip(rows, bh_korekce([r["p"] for r in rows]), strict=True):
        row["p"], row["q"] = round(row["p"], 4), round(q, 4)


def prekryv_se_zpozdenim(seqs: Sequence[Sequence[int]], size: int, drawn: int, max_lag: int = MAX_LAG) -> list[dict]:
    """Čísla společná tahu t a tahu t-lag proti hypergeometrickému rozdělení."""
    n = len(seqs)
    masks = [sum(1 << x for x in d) for d in seqs]
    probs = [hypergeometricka_pravdepodobnost(size, drawn, drawn, x) for x in range(drawn + 1)]
    rows = []
    for lag in range(1, max(1, min(max_lag, n // 100)) + 1):
        if n - lag < 30:
            break
        observed = [0] * (drawn + 1)
        for a, b in zip(masks[lag:], masks[:-lag], strict=True):
            observed[(a & b).bit_count()] += 1
        m = n - lag
        test = testuj_dobrou_shodu(observed, probs)
        rows.append({"lag": lag, "mean": round(sum(i * o for i, o in enumerate(observed)) / m, 3),
                     "mean_expected": round(drawn * drawn / size, 3), "observed": observed,
                     "stat": test["stat"], "df": test["df"], "p": test["p"]})
    _zaokrouhli_s_q(rows)
    return rows


def trendy_cisel(seqs: Sequence[Sequence[int]], size: int, top: int = 5) -> dict | None:
    """Mannův-Kendallův trend podílu každého čísla napříč chronologickými okny (+ BH), pro několik počtů oken."""
    n = len(seqs)
    sweep, main = [], None
    for windows in TREND_WINDOWS:
        block = n // windows
        if block < 50:
            continue
        start = n - block * windows
        shares = [[0] * windows for _ in range(size + 1)]
        for w in range(windows):
            for d in seqs[start + w * block: start + (w + 1) * block]:
                for x in d:
                    shares[x][w] += 1
        rows = []
        for x in range(1, size + 1):
            mk = mann_kendall_test(shares[x])
            if mk:
                rows.append({"n": x, "tau": mk["tau"], "p": mk["p"]})
        _zaokrouhli_s_q(rows)
        sig = sorted(r["n"] for r in rows if r["q"] < 0.05)
        sweep.append({"windows": windows, "block": block, "significant": len(sig), "numbers": sig,
                      "raw_significant": sum(1 for r in rows if r["p"] < 0.05)})
        if windows == 10 or main is None:
            main = {"windows": windows, "block": block,
                    "rising": sorted(rows, key=lambda r: -r["tau"])[:top],
                    "falling": sorted(rows, key=lambda r: r["tau"])[:top]}
    if main is None:
        return None
    return {**main, "sweep": sweep}


def statistiky_mezer(seqs: Sequence[Sequence[int]], size: int, drawn: int,
                     hazard_bins: int = HAZARD_BINS) -> dict | None:
    """Uzavřené mezery (tahy mezi dvěma výskyty čísla): geometrická shoda, hazard a korelace mezera–mezera."""
    p = drawn / size
    if p >= 1:
        return None
    last: dict[int, int] = {}
    per_number: dict[int, list[int]] = {}
    for i, d in enumerate(seqs):
        for x in d:
            if x in last:
                per_number.setdefault(x, []).append(i - last[x] - 1)
            last[x] = i
    gaps = [g for lst in per_number.values() for g in lst]
    if len(gaps) < 100:
        return None
    limit = max(2, math.ceil(math.log(0.01) / math.log(1 - p)))
    hist = [0] * (limit + 1)
    for g in gaps:
        hist[min(g, limit)] += 1
    probs = [p * (1 - p) ** g for g in range(limit)] + [(1 - p) ** limit]
    gof = testuj_dobrou_shodu(hist, probs)
    mean = sum(gaps) / len(gaps)

    # Hazard: kolik z mezer, které dosáhly délky g, skončilo právě v g? Férové tahy dávají p pro každé g.
    at_least = [0] * (limit + 2)
    for g in range(limit, -1, -1):
        at_least[g] = at_least[g + 1] + hist[g]
    width = max(1, math.ceil(limit / hazard_bins))
    hazard = []
    for lo in range(0, limit, width):
        hi = min(limit - 1, lo + width - 1)
        events = sum(hist[g] for g in range(lo, hi + 1))
        risk = sum(at_least[g] for g in range(lo, hi + 1))
        if risk == 0:
            continue
        z = (events - risk * p) / math.sqrt(risk * p * (1 - p))
        hazard.append({"from": lo, "to": hi, "at_risk": risk, "hazard": round(events / risk, 4),
                       "z": round(z, 2), "p": dvoustranna_normalni_p(z)})
    _zaokrouhli_s_q(hazard)

    xs, ys = [], []
    for lst in per_number.values():
        xs.extend(lst[:-1])
        ys.extend(lst[1:])
    corr = pearsonova_korelace(xs, ys)
    if corr:
        corr["p"] = round(corr["p"], 4)
    return {"count": len(gaps), "mean": round(mean, 2), "mean_expected": round((1 - p) / p, 2),
            "gof": {**gof, "p": round(gof["p"], 4), "tail_from": limit},
            "hazard_expected": round(p, 4), "hazard": hazard, "corr": corr}


def haarova_vlnka(values: Sequence[float]) -> dict | None:
    """Energie Haarových detailních koeficientů po měřítkách vs. bílý šum (každá úroveň ~ chi2 s n_j st. volnosti)."""
    n = 1 << (len(values).bit_length() - 1) if values else 0
    if n < 64:
        return None
    x = list(values[-n:])
    mean = sum(x) / n
    var = sum((v - mean) ** 2 for v in x) / (n - 1)
    if var <= 0:
        return None
    approx = [(v - mean) / math.sqrt(var) for v in x]
    levels, scale = [], 1
    while len(approx) >= 8:
        detail = [(a - b) / math.sqrt(2) for a, b in zip(approx[0::2], approx[1::2], strict=True)]
        approx = [(a + b) / math.sqrt(2) for a, b in zip(approx[0::2], approx[1::2], strict=True)]
        scale *= 2
        energy = sum(d * d for d in detail)
        df = len(detail)
        upper = chi2_p_hodnota(energy, df)
        levels.append({"scale": scale, "coefficients": df, "energy_ratio": round(energy / df, 3),
                       "p": min(1.0, 2 * min(upper, 1 - upper))})
    _zaokrouhli_s_q(levels)
    return {"draws": n, "levels": levels}


def seriova_struktura(seqs: Sequence[Sequence[int]], size: int, drawn: int) -> list[dict]:
    """Závisí třída strukturního znaku v tahu t na jeho třídě v tahu t-1?"""
    if drawn < 2 or drawn >= size or len(seqs) < 100:
        return []
    half = size // 2
    features = {
        "sum": ("Součet", rozdeleni_souctu(size, drawn), sum),
        "odd": ("Počet lichých",
                {x: hypergeometricka_pravdepodobnost(size, (size + 1) // 2, drawn, x) for x in range(drawn + 1)},
                lambda d: sum(1 for v in d if v % 2)),
        "low": (f"Počet nízkých (1–{half})",
                {x: hypergeometricka_pravdepodobnost(size, half, drawn, x) for x in range(drawn + 1)},
                lambda d: sum(1 for v in d if v <= half)),
    }
    rows = []
    for key, (label, pmf, fn) in features.items():
        mapping, probs, _ = kvantilove_tridy({v: p for v, p in pmf.items() if p > 0}, 3)
        cls = [mapping[fn(d)] for d in seqs]
        table = [[0] * 3 for _ in range(3)]
        for a, b in zip(cls[:-1], cls[1:], strict=True):
            table[a][b] += 1
        test = testuj_kontingenci(table)
        rows.append({"feature": key, "label": label, **test})
    _zaokrouhli_s_q(rows)
    return rows


def nedavne_vs_historie(seqs: Sequence[Sequence[int]], size: int, drawn: int, top: int = 3) -> list[dict]:
    """Nedávné okno W tahů proti všem dřívějším tahům: četnosti čísel a průměrný součet."""
    n = len(seqs)
    var_sum = drawn * (size + 1) * (size - drawn) / 12
    scale = (size - 1) / (size - drawn) if drawn < size else 1.0
    out = []
    for w in RECENT_WINDOWS:
        hist_n = n - w
        if hist_n < max(200, w):
            continue
        cw, ch = [0] * (size + 1), [0] * (size + 1)
        for d in seqs[:hist_n]:
            for x in d:
                ch[x] += 1
        for d in seqs[hist_n:]:
            for x in d:
                cw[x] += 1
        test = testuj_kontingenci([cw[1:], ch[1:]], scale)
        z = {}
        for x in range(1, size + 1):
            ph = ch[x] / hist_n
            sd = math.sqrt(w * ph * (1 - ph) * (1 + w / hist_n)) if 0 < ph < 1 else 0
            z[x] = (cw[x] - w * ph) / sd if sd else 0.0
        order = sorted(range(1, size + 1), key=lambda x: -z[x])
        sum_w = sum(sum(d) for d in seqs[hist_n:]) / w
        sum_h = sum(sum(d) for d in seqs[:hist_n]) / hist_n
        z_sum = (sum_w - sum_h) / math.sqrt(var_sum * (1 / w + 1 / hist_n)) if var_sum > 0 else 0.0
        out.append({"window": w, "history": hist_n, **test, "p": round(test["p"], 4),
                    "over": [{"n": x, "observed": cw[x], "expected": round(w * ch[x] / hist_n, 1),
                              "z": round(z[x], 2)} for x in order[:top]],
                    "under": [{"n": x, "observed": cw[x], "expected": round(w * ch[x] / hist_n, 1),
                               "z": round(z[x], 2)} for x in order[::-1][:top]],
                    "sum_window": round(sum_w, 2), "sum_history": round(sum_h, 2), "sum_z": round(z_sum, 2),
                    "sum_p": round(dvoustranna_normalni_p(z_sum), 4)})
    return out


def serie_souctu(seqs: Sequence[Sequence[int]]) -> dict:
    """Runs testy, Mannův-Kendallův trend a Haarova vlnka součtů tahů."""
    sums = [sum(d) for d in seqs]
    median = sorted(sums)[len(sums) // 2]
    runs = {"sum_median": testuj_behy([s >= median for s in sums]),
            "sum_parity": testuj_behy([s % 2 == 0 for s in sums])}
    for r in runs.values():
        if r:
            r["p"] = round(r["p"], 4)
    trend = mann_kendall_test(sums)
    if trend:
        trend["p"] = round(trend["p"], 4)
    return {"runs": runs, "sum_trend": trend, "wavelet": haarova_vlnka(sums)}


def seriove_statistiky(seqs: Sequence[Sequence[int]], size: int, drawn: int) -> dict | None:
    """Všechny sériové testy jednoho osudí (karty je počítají po částech)."""
    if len(seqs) < 50:
        return None
    return {
        "lags": prekryv_se_zpozdenim(seqs, size, drawn) if drawn < size else [],
        **serie_souctu(seqs),
        "number_trends": trendy_cisel(seqs, size) if drawn < size else None,
        "gaps": statistiky_mezer(seqs, size, drawn),
        "structure_serial": seriova_struktura(seqs, size, drawn),
        "windows": nedavne_vs_historie(seqs, size, drawn) if drawn < size else [],
    }
