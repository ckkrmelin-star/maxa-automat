"""Vztahy mezi čísly: přechody mezi tahy a spoluvýskyt v jednom tahu.

Každý výsledek nese q-hodnoty korigované na mnohonásobné testování, protože výběr
„nejsilnější“ z tisíců dvojic vždy něco najde čistě náhodou.
"""
import math
from collections import Counter
from collections.abc import Sequence
from itertools import combinations

from app.stats.hypothesis import bh_korekce, dvoustranna_normalni_p, poissonova_p_dvoustranna, testuj_rovnomernost

MAX_COMBO_WORK = 3_000_000  # nad tolik přírůstků se počítání kombinací přeskočí
MAX_MARKOV_WORK = 4_000_000  # nad tolik přírůstků se úplná matice přechodů přeskočí


def prechody_z_posledniho(seqs: Sequence[Sequence[int]], size: int, drawn: int, top: int = 5) -> dict:
    """Jak často číslo b následovalo v dalším tahu po čísle a, pro každé a z posledního tahu."""
    n = len(seqs)
    if n < 3:
        return {"sources": [], "tests": 0, "significant": 0}
    p = drawn / size
    follow: dict[int, Counter] = {}
    occurrences: Counter = Counter()
    for prev, nxt in zip(seqs[:-1], seqs[1:], strict=False):
        nxt_set = set(nxt)
        for a in prev:
            occurrences[a] += 1
            follow.setdefault(a, Counter()).update(nxt_set)

    last = sorted(set(seqs[-1]))
    cells = []
    for a in last:
        occ = occurrences[a]
        expected = occ * p
        sd = math.sqrt(occ * p * (1 - p)) if occ and p < 1 else 0.0
        for b in range(1, size + 1):
            obs = follow.get(a, Counter())[b]
            z = (obs - expected) / sd if sd else 0.0
            cells.append({"from": a, "to": b, "observed": obs, "expected": round(expected, 2),
                          "z": round(z, 2), "p": dvoustranna_normalni_p(z)})
    qs = bh_korekce([c["p"] for c in cells])
    for c, q in zip(cells, qs, strict=True):
        c["q"] = round(q, 4)
        c["p"] = round(c["p"], 4)

    sources = []
    for a in last:
        own = sorted((c for c in cells if c["from"] == a), key=lambda c: -c["z"])
        sources.append({"from": a, "occurrences": occurrences[a], "top": own[:top]})
    return {"sources": sources, "tests": len(cells), "significant": sum(1 for c in cells if c["q"] < 0.05)}


def nejcastejsi_kombinace(seqs: Sequence[Sequence[int]], size: int, drawn: int, r: int,
                          top: int = 10) -> dict | None:
    """Nejčastější společně tažené r-tice s Poissonovou p a BH q přes všechny r-tice."""
    n = len(seqs)
    if n == 0 or r > drawn:
        return None
    per_draw = math.comb(drawn, r)
    if per_draw * n > MAX_COMBO_WORK:
        return None
    counter: Counter = Counter()
    for d in seqs:
        counter.update(combinations(sorted(d), r))

    total = math.comb(size, r)
    expected = n * per_draw / total
    # Mnoho r-tic má stejnou četnost, takže každou různou p stačí spočítat jednou.
    hist = Counter(counter.values())
    if total > len(counter):
        hist[0] = total - len(counter)
    p_by_count = {k: poissonova_p_dvoustranna(k, expected) for k in hist}

    # BH přes všechny r-tice bez jejich rozepsání: r-tice se stejnou četností sdílejí jednu p-hodnotu
    # a uvnitř takového bloku je nejmenší q dosaženo na nejvyšším pořadí bloku.
    m = total
    q_by_count: dict[int, float] = {}
    blocks = sorted(hist, key=lambda k: p_by_count[k])
    rank_hi = 0
    raw = []
    for k in blocks:
        rank_hi += hist[k]
        raw.append((k, min(1.0, p_by_count[k] * m / rank_hi)))
    running = 1.0
    for k, q in reversed(raw):
        running = min(running, q)
        q_by_count[k] = running

    best = counter.most_common(top)
    return {
        "r": r,
        "tuples": total,
        "expected": round(expected, 3),
        "significant": sum(cnt for k, cnt in hist.items() if q_by_count[k] < 0.05),
        "top": [
            {"numbers": list(t), "observed": c, "ratio": round(c / expected, 2) if expected else None,
             "p": round(p_by_count[c], 4), "q": round(q_by_count[c], 4)}
            for t, c in best
        ],
    }


def porovnej_casy_tahu(slot_seqs: dict[str, Sequence[Sequence[int]]], size: int, drawn: int) -> dict | None:
    """Chí-kvadrát homogenity: dávají různé časy tahu stejné četnosti čísel?"""
    slots = {k: v for k, v in slot_seqs.items() if v}
    if len(slots) < 2:
        return None
    table = {}
    for name, seqs in slots.items():
        counts = [0] * (size + 1)
        for d in seqs:
            for x in d:
                counts[x] += 1
        table[name] = counts
    col_tot = [sum(table[s][x] for s in table) for x in range(size + 1)]
    grand = sum(col_tot)
    stat = 0.0
    for counts in table.values():
        row_tot = sum(counts)
        for x in range(1, size + 1):
            e = row_tot * col_tot[x] / grand if grand else 0
            if e > 0:
                stat += (counts[x] - e) ** 2 / e
    from app.stats.hypothesis import chi2_p_hodnota

    scale = (size - 1) / (size - drawn) if drawn < size else 1.0
    df = (len(table) - 1) * (size - 1)
    return {
        "slots": {
            name: {"draws": len(slots[name]),
                   "top": sorted(range(1, size + 1), key=lambda x: -counts[x])[:5]}
            for name, counts in table.items()
        },
        "stat": round(stat * scale, 2),
        "df": df,
        "p": round(chi2_p_hodnota(stat * scale, df), 4),
    }


def _matice_nasledniku(seqs: Sequence[Sequence[int]], size: int) -> tuple[list[list[int]], list[int]]:
    follow = [[0] * (size + 1) for _ in range(size + 1)]
    occ = [0] * (size + 1)
    for prev, nxt in zip(seqs[:-1], seqs[1:], strict=False):
        for a in prev:
            occ[a] += 1
            row = follow[a]
            for b in nxt:
                row[b] += 1
    return follow, occ


def _markovovy_radky(follow: list[list[int]], occ: list[int], size: int, drawn: int) -> list[dict]:
    rows = []
    for a in range(1, size + 1):
        if occ[a] < 20:
            continue
        test = testuj_rovnomernost(follow[a][1:], occ[a], size, drawn)
        rows.append({"from": a, "occurrences": occ[a], "stat": test["stat"], "p": test["p"]})
    for row, q in zip(rows, bh_korekce([r["p"] for r in rows]), strict=True):
        row["q"] = q
    return rows


def testuj_markov(seqs: Sequence[Sequence[int]], size: int, drawn: int, epochs: int = 4, top: int = 5) -> dict | None:
    """Markovův test 1. řádu: je pro každé číslo a následující tah po a stále rovnoměrný? (+ BH, po epochách)."""
    n = len(seqs)
    if n < 100 or drawn >= size or n * drawn * drawn > MAX_MARKOV_WORK:
        return None
    follow, occ = _matice_nasledniku(seqs, size)
    rows = _markovovy_radky(follow, occ, size, drawn)
    p = drawn / size
    cells = [(follow[a][b], a, b) for a in range(1, size + 1) for b in range(1, size + 1) if occ[a]]
    cells.sort(key=lambda c: (-c[0], c[1], c[2]))
    epoch_rows = []
    size_e = n // epochs
    if size_e >= 200:
        for e in range(epochs):
            part = seqs[e * size_e: n if e == epochs - 1 else (e + 1) * size_e]
            er = _markovovy_radky(*_matice_nasledniku(part, size), size, drawn)
            epoch_rows.append({"epoch": e + 1, "draws": len(part), "tested": len(er),
                               "raw_significant": sum(1 for r in er if r["p"] < 0.05),
                               "significant": sum(1 for r in er if r["q"] < 0.05)})
    strongest = sorted(rows, key=lambda r: r["p"])[:top]
    return {
        "tested": len(rows),
        "raw_significant": sum(1 for r in rows if r["p"] < 0.05),
        "significant": sum(1 for r in rows if r["q"] < 0.05),
        "strongest": [{**r, "p": round(r["p"], 4), "q": round(r["q"], 4)} for r in strongest],
        "top": [{"from": a, "to": b, "observed": c, "expected": round(occ[a] * p, 1)} for c, a, b in cells[:top]],
        "epochs": epoch_rows,
    }
