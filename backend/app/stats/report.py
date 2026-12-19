"""Převod hodnot, které původní aplikace brala z `vypocet.py` / `pokrocile_analyzy_modul.py`:
finální desítka (karta 4), bod konvergence (karta 18), poziční maxima, přechody po posledním
tahu a nejčastější dvojice/trojice (karty 20–22), nejčastější Markovovy přechody (karta ZDARMA)."""
import math
from collections import Counter
from collections.abc import Sequence
from itertools import combinations

MAX_TRIPLE_WORK = 3_000_000
MAX_FINAL_WORK = 1_500_000  # finální desítka a bod konvergence přepočítávají trojice několikrát


def spocitej_dvojice_a_trojice(sample: Sequence[Sequence[int]]) -> tuple[dict, dict]:
    """Četnosti dvojic a trojic; Counter drží pořadí prvního vložení jako původní slovníky."""
    pairs: Counter = Counter()
    triples: Counter = Counter()
    for d in sample:
        pairs.update(combinations(d, 2))
        triples.update(combinations(d, 3))
    return pairs, triples


def vyber_z_vazeb(pairs: dict, triples: dict, hot: list[int], delayed: list[int], target: int,
                  best_triple: tuple | None = None) -> dict:
    """Původní `vyber_z_vazeb`: nejsilnější trojice + dvojice + jedno studené sólo, doplněno horkými čísly."""
    pool: set[int] = set()
    triple: list[int] = []
    if best_triple is not None:
        triple = list(best_triple)
    elif triples:
        triple = list(max(triples.items(), key=lambda kv: kv[1])[0])  # první maximum = stabilní pořadí
    if triple:
        pool.update(triple)
    cap, max_pairs = target - 1, max((target - 4) // 2, 0)
    chosen: list[list[int]] = []
    used: set[int] = set()
    for key, _ in sorted(pairs.items(), key=lambda kv: kv[1], reverse=True):
        lst = list(key)
        if len(pool.union(lst)) <= cap and not (used & set(lst)):
            chosen.append(lst)
            pool.update(lst)
            used.update(lst)
        if len(chosen) >= max_pairs:
            break
    solo = []
    for c in delayed:
        if c not in pool:
            solo.append(c)
            pool.add(c)
            break
    result = sorted(pool)
    if len(result) < target:
        for c in hot:
            if c not in result:
                result.append(c)
            if len(result) >= target:
                break
        result = sorted(result[:target])
    return {"cisla": result, "trojice": triple, "dvojice": chosen, "solo": solo}


def horka_a_opozdena(recent_first: Sequence[Sequence[int]], size: int) -> tuple[list[int], list[int]]:
    counts: dict[int, int] = {}
    gaps = {c: len(recent_first) for c in range(1, size + 1)}
    for idx, d in enumerate(recent_first):
        for c in d:
            counts[c] = counts.get(c, 0) + 1
            if gaps[c] == len(recent_first):
                gaps[c] = idx
    hot = [c for c, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)]
    delayed = [c for c, _ in sorted(gaps.items(), key=lambda kv: kv[1], reverse=True)]
    return hot, delayed


def finalni_desitka(seqs: Sequence[Sequence[int]], size: int, drawn: int, pick: int, kratky: int = 200,
                    dlouhy: int = 1000, krok: int = 20) -> dict | None:
    """Karta 4 a bod konvergence z karty 18 (horizonty 200 / 1000 / vše, vážené sjednocení)."""
    n = len(seqs)
    if n < 30 or drawn < 3 or n * math.comb(drawn, 3) > MAX_FINAL_WORK:
        return None
    recent = [sorted(d) for d in reversed(seqs)]
    hot, delayed = horka_a_opozdena(recent, size)
    horizons = {}
    sums_p: dict[tuple, int] = {}
    sums_t: dict[tuple, int] = {}
    for name, sample in (("h200", recent[:kratky]), ("h1000", recent[:dlouhy]), ("all", recent)):
        p_d, t_d = spocitej_dvojice_a_trojice(sample)
        horizons[name] = vyber_z_vazeb(p_d, t_d, hot, delayed, pick)
        for k, v in t_d.items():
            sums_t[k] = sums_t.get(k, 0) + v
        for k, v in p_d.items():
            sums_p[k] = sums_p.get(k, 0) + v
    ten = vyber_z_vazeb(sums_p, sums_t, hot, delayed, pick + 2)
    target = horizons["all"]["cisla"]
    point, run_p, run_t, start = n, {}, {}, 0
    order: dict[tuple, int] = {}  # pořadí vložení každé trojice, kvůli původnímu rozhodování shod
    best: tuple | None = None
    for w in range(10, n, krok):
        p_add, t_add = spocitej_dvojice_a_trojice(recent[start:w])
        for k, v in p_add.items():
            run_p[k] = run_p.get(k, 0) + v
        for k, v in t_add.items():
            if k not in run_t:
                order[k] = len(order)
            run_t[k] = run_t.get(k, 0) + v
            if best is None or run_t[k] > run_t[best] or (run_t[k] == run_t[best] and order[k] < order[best]):
                best = k
        start = w
        if vyber_z_vazeb(run_p, run_t, hot, delayed, pick, best)["cisla"] == target:
            point = w
            break
    return {"final_ten": ten, "horizons": horizons, "convergence_point": point}


def pokrocile_analyzy(seqs: Sequence[Sequence[int]], size: int, drawn: int, cloud: bool, window: int = 1000,
                      top: int = 8) -> dict:
    """Karty 20–22. `cloud` = varianta, kterou originál počítal v Pythonu pro „všechny tahy“;
    jinak varianta z prohlížeče, použitá pro odpolední/večerní režim."""
    sorted_draws = [sorted(d) for d in seqs]
    n = len(sorted_draws)
    win = sorted_draws[-min(window, n):]
    positions = []
    for j in range(drawn):
        cnt = Counter(d[j] for d in win)
        best = cnt.most_common(3) if cloud else sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        positions.append({"pozice": j + 1, "top": [{"cislo": c, "pocet": v, "podil_pct": round(100 * v / len(win), 1)}
                                                   for c, v in best]})
    trans = [[0] * (size + 1) for _ in range(size + 1)]
    occ = [0] * (size + 1)
    for prev, nxt in zip(sorted_draws[:-1], sorted_draws[1:], strict=False):
        for a in prev:
            occ[a] += 1
            row = trans[a]
            for b in nxt:
                row[b] += 1
    p = drawn / size
    last = sorted_draws[-1]
    cells, score = [], [0.0] * (size + 1)
    for a in last:
        trials = occ[a] if cloud else sum(trans[a]) / drawn
        if trials <= (0 if cloud else 10):
            continue
        exp = trials * p
        sd = math.sqrt(max(exp * (1 - p), 1e-9)) if cloud else math.sqrt(trials * p * (1 - p))
        own = []
        for b in range(1, size + 1):
            z = (trans[a][b] - exp) / max(0.01, sd)
            if cloud or z > 0:
                score[b] += z
            own.append({"zdroj": a, "cil": b, "z": round(z, 2), "pozorovano": trans[a][b], "ocekavano": round(exp, 1)})
        if cloud:
            cells.append(max(own, key=lambda c: (c["z"], c["cil"])))
        else:
            cells.extend(own)
    if not cloud:
        cells.sort(key=lambda c: (-c["z"], -c["pozorovano"]))
    followers = sorted((b for b in range(1, size + 1) if score[b] > 0 or cloud), key=lambda b: -score[b])[:top]
    sample = sorted_draws if cloud else win
    tops = []
    for r in (2, 3):
        cnt: Counter = Counter()
        if len(sample) * math.comb(drawn, r) <= MAX_TRIPLE_WORK:
            for d in sample:
                cnt.update(combinations(d, r))
        exp = len(sample) * math.comb(drawn, r) / math.comb(size, r)
        tops.append([{"cisla": list(k), "pozorovano": v, "ocekavano": round(exp, 1),
                      "pomer": round(v / max(0.1, exp), 2)} for k, v in cnt.most_common(5)])
    return {"pozicni_top": positions, "sousedni_prechody": cells[:top],
            "doporucene_prechody": [{"cislo": b, "skore_z": round(score[b], 2)} for b in followers],
            "kombi_dvojice": tops[0], "kombi_trojice": tops[1], "okno": len(win)}


def nejcastejsi_markovovy_prechody(seqs: Sequence[Sequence[int]], top: int = 5) -> dict:
    """Nejčastější přechody a -> b uvnitř jednoho řetězce tahů (karta ZDARMA)."""
    cnt: Counter = Counter()
    for prev, nxt in zip(seqs[:-1], seqs[1:], strict=False):
        for a in prev:
            for b in nxt:
                cnt[(a, b)] += 1
    best = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
    return {"draws": len(seqs), "top": [{"from": a, "to": b, "count": c} for (a, b), c in best]}
