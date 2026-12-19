"""Převod modelu po jednotlivých číslech z původní aplikace (index.html `computeLocalRegimeModel`).

Pro každé číslo: EMA 150, okna 20/50/100/500, mezery, hazard, momentum, přechody z posledního
tahu (Markovovy zásahy), spoluvýskyt s posledním tahem, režim vlny, skóre vlny, skóre reportu
a hlasy 8 metrik. Konstanty vázané na 6/49 jsou vyjádřené přes p = k/N, takže MAXA dává
původní čísla a ostatní hry dostanou stejná pravidla přeškálovaná na své osudí.
"""
import math
from collections.abc import Sequence
from dataclasses import dataclass

ALPHA = 2.0 / 151.0
P_MAXA = 6 / 49


@dataclass(frozen=True)
class ParametryModelu:
    """Nastavitelné konstanty modelu po číslech; výchozí hodnoty = původní aplikace."""

    pick: int
    ema: int = 150  # délka EMA v tazích (alfa = 2 / (ema + 1))
    okno_kratke: int = 20  # okno „c20“: režimy, momentum, zmrzlá čísla
    okno_stredni: int = 50  # okno „c50“
    okno_dlouhe: int = 100  # okno „c100“
    okno_momentum: int = 500  # okno „c500“: dlouhodobý podíl pro momentum
    zmrzle_mezera: float = 18.0  # zmrzlé = 0× v krátkém okně a mezera >= práh (MAXA, přeškálováno)
    hazard_vyhlazeni: float = 1.0  # pseudopočet v empirickém hazardu

    @property
    def alfa(self) -> float:
        """Vyhlazovací koeficient EMA."""
        return 2.0 / (self.ema + 1)

    @property
    def okna(self) -> tuple[int, int, int, int]:
        """Okna pro sloupce c20 / c50 / c100 / c500."""
        return (self.okno_kratke, self.okno_stredni, self.okno_dlouhe, self.okno_momentum)

REGIME_CLASS = {"ROZJETÁ VLNA": "green", "ZDRAVÝ NÁVRAT": "blue", "ZMRZLÉ": "red", "ÚTLUM": "amber",
                "NEUTRÁLNÍ": "muted"}


class Prahy:
    """Původní prahy režimů (MAXA) přeškálované: četnosti poměrem p/p_maxa, mezery poměrem p_maxa/p."""

    def __init__(self, size: int, drawn: int, zmrzle_mezera: float = 18):
        p = drawn / size
        s, g = p / P_MAXA, P_MAXA / p
        self.c100_wave, self.c20_wave, self.gap_wave = 15 * s, 3 * s, 4 * g
        self.c100_ret, self.ema_ret, self.c500_ret = 13 * s, 13.0 * s, 68 * s
        self.c20_ret, self.gap_ret_lo, self.gap_ret_hi = 2 * s, 3 * g, 9 * g
        self.gap_frozen, self.mom_damp, self.gap_damp = zmrzle_mezera * g, -3.0 * s, 12 * g
        self.gap_cap = round(35 * g)

    def je_zmrzle(self, c20: int, gap: int) -> bool:
        return c20 == 0 and gap >= self.gap_frozen

    def rezim(self, c20: int, c100: int, c500: int, gap: int, ema: float, mom: float) -> str:
        if c100 >= self.c100_wave and c20 >= self.c20_wave and gap <= self.gap_wave:
            return "ROZJETÁ VLNA"
        if ((c100 >= self.c100_ret or ema >= self.ema_ret or c500 >= self.c500_ret) and c20 >= self.c20_ret
                and self.gap_ret_lo <= gap <= self.gap_ret_hi):
            return "ZDRAVÝ NÁVRAT"
        if self.je_zmrzle(c20, gap):
            return "ZMRZLÉ"
        if mom < self.mom_damp or gap >= self.gap_damp:
            return "ÚTLUM"
        return "NEUTRÁLNÍ"


def serad_sestupne(rows: list[dict], key: str) -> list[dict]:
    """Stabilní sestupné řazení podle jednoho klíče (stejně jako JS `sort((a, b) => b.k - a.k)`)."""
    return sorted(rows, key=lambda r: -r[key])


def matice(seqs: Sequence[Sequence[int]], size: int) -> tuple[list[list[int]], list[list[int]]]:
    """Přechody a -> b mezi po sobě jdoucími tahy a spoluvýskyt a, b v jednom tahu."""
    trans = [[0] * (size + 1) for _ in range(size + 1)]
    cooc = [[0] * (size + 1) for _ in range(size + 1)]
    prev: Sequence[int] | None = None
    for d in seqs:
        for a in d:
            row = cooc[a]
            for b in d:
                if a != b:
                    row[b] += 1
        if prev is not None:
            for a in prev:
                row = trans[a]
                for b in d:
                    row[b] += 1
        prev = d
    return trans, cooc


def radky_cisel(seqs: Sequence[Sequence[int]], size: int, drawn: int, pick: int,
                pm: ParametryModelu | None = None) -> tuple[list[dict], dict]:
    """Všechny metriky původního modelu po číslech; vrací (řádky v pořadí čísel, matice)."""
    pm = pm or ParametryModelu(pick)
    n = len(seqs)
    p = drawn / size
    th = Prahy(size, drawn, pm.zmrzle_mezera)
    alpha = pm.alfa
    ema = [p] * (size + 1)
    last = [-1] * (size + 1)
    gaps: list[list[int]] = [[] for _ in range(size + 1)]
    for idx, d in enumerate(seqs):
        hit = set(d)
        for c in range(1, size + 1):
            h = c in hit
            ema[c] = alpha * (1.0 if h else 0.0) + (1 - alpha) * ema[c]
            if h:
                if last[c] >= 0:
                    gaps[c].append(idx - last[c] - 1)
                last[c] = idx
    trans, cooc = matice(seqs, size)
    windows = [[0] * (size + 1) for _ in pm.okna]
    for w, cnt in zip(pm.okna, windows, strict=True):
        for d in seqs[-w:]:
            for x in d:
                cnt[x] += 1
    total = [0] * (size + 1)
    for d in seqs:
        for x in d:
            total[x] += 1
    lens = [max(1, min(w, n)) for w in pm.okna]
    last_draw = seqs[-1]
    default_gap = round((1 - p) / p, 2)
    prior = round(1 / p, 2)
    rows = []
    for c in range(1, size + 1):
        gap = n - 1 - last[c] if last[c] >= 0 else n
        gh = gaps[c]
        avg_gap = round(sum(gh) / len(gh), 2) if gh else default_gap
        reached = sum(1 for g in gh if g >= gap)
        ended = sum(1 for g in gh if g == gap)
        hazard = round((ended + pm.hazard_vyhlazeni) / (reached + pm.hazard_vyhlazeni * prior) * 100.0, 2)
        ratio = round(gap / max(0.1, avg_gap), 2)
        c20, c50, c100, c500 = (cnt[c] for cnt in windows)
        mom = round((c20 / lens[0] - c500 / lens[3]) * 100.0, 2)
        ema_pct = round(ema[c] * 100.0, 2)
        mkv = sum(trans[a][c] for a in last_draw)
        co = sum(cooc[a][c] for a in last_draw)
        regime = th.rezim(c20, c100, c500, gap, ema_pct, mom)
        bonus = 2.0 if 0.5 <= ratio <= 1.4 else (-1.5 if ratio > 2.5 else 0.0)
        score = ema_pct * 2.1 + mom * 0.40 + (mkv / max(1, n)) * 170.0 + hazard * 0.25 + bonus
        score -= 7.5 if regime == "ZMRZLÉ" else (2.5 if regime == "ÚTLUM" else 0.0)
        rep = ((total[c] / max(1, n)) * 120.0 + (c100 / lens[2]) * 80.0 + (mkv / max(1, n)) * 220.0
               + (co / max(1, n)) * 160.0 + min(gap, th.gap_cap) * 0.45 + ema_pct * 0.9)
        rows.append({"c": c, "c20": c20, "c50": c50, "c100": c100, "c500": c500, "cAll": total[c],
                     "gap": gap, "avgGap": avg_gap, "maxGap": max(gh) if gh else gap, "gapRatio": ratio,
                     "hazard": hazard, "mom": mom, "ema": ema_pct, "mkvHits": mkv, "coocHits": co,
                     "rezim": regime, "cls": REGIME_CLASS[regime], "skore": round(score, 2),
                     "repScore": round(rep, 2), "hlasy": 0, "rankVlna": 0, "rankRep": 0,
                     "lastGap": gh[-1] if gh else None})
    for key in ("ema", "c50", "c100", "c500", "mom", "hazard", "repScore", "gap"):
        for r in serad_sestupne(rows, key)[:pick]:
            r["hlasy"] += 1
    for i, r in enumerate(sorted(rows, key=lambda r: (-r["hlasy"], -r["repScore"]))):
        r["rankRep"] = i + 1
    for i, r in enumerate(serad_sestupne(rows, "skore")):
        r["rankVlna"] = i + 1
    return rows, {"trans": trans, "cooc": cooc}


def _skupiny(order: list[int]) -> dict:
    return {"troj": sorted(order[0:3]), "troj2": sorted(order[3:6]), "dvoj": sorted(order[0:2]),
            "dvoj2": sorted(order[2:4]), "sola": order[0:4]}


def rozloz_kombi_plus(eight: Sequence[int], cooc: list[list[int]]) -> dict:
    """Původní `rozlozKombiPlus`: nejsilněji spoluvyskytující se trojice, pak dvě dvojice, zbytek sóla."""
    pool = sorted(eight)
    best_t, best = pool[:3], -1
    for i in range(len(pool)):
        for j in range(i + 1, len(pool)):
            for k in range(j + 1, len(pool)):
                sc = cooc[pool[i]][pool[j]] + cooc[pool[i]][pool[k]] + cooc[pool[j]][pool[k]]
                if sc > best:
                    best, best_t = sc, [pool[i], pool[j], pool[k]]

    def nejlepsi_dvojice(rest: list[int]) -> list[int]:
        out, top = rest[:2], -1
        for i in range(len(rest)):
            for j in range(i + 1, len(rest)):
                if cooc[rest[i]][rest[j]] > top:
                    top, out = cooc[rest[i]][rest[j]], [rest[i], rest[j]]
        return out

    rem1 = [x for x in pool if x not in best_t]
    d1 = nejlepsi_dvojice(rem1)
    rem2 = [x for x in rem1 if x not in d1]
    d2 = nejlepsi_dvojice(rem2)
    return {"osmicka": pool, "T": best_t, "D1": d1, "D2": d2, "S": [x for x in rem2 if x not in d2]}


TOURNAMENT = (
    ("T1", "Strukturovaná", "Nejsilnější vazby celé historie (1×T + 2×D + 1×S)."),
    ("T2", "Čistě HOT", "Absolutně nejčastější čísla vybraného řetězce."),
    ("T3", "Čistě COLD", "Nejdéle netažená čísla (nejdelší aktuální mezery)."),
    ("T4", "Hybrid HOT + COLD", "Polovina nejčastějších + polovina nejdéle netažených."),
    ("T5", "Kitchen Sink", "Součet pořadí: frekvence + mezera + přechod po minulém tahu."),
)


def turnaj(rows: list[dict], cooc: list[list[int]], pick: int) -> list[dict]:
    hot = [r["c"] for r in sorted(rows, key=lambda r: (-r["cAll"], r["c"]))]
    cold = [r["c"] for r in sorted(rows, key=lambda r: (-r["gap"], r["c"]))]
    trans = [r["c"] for r in sorted(rows, key=lambda r: (-r["mkvHits"], r["c"]))]
    t4: list[int] = list(dict.fromkeys(hot[: pick // 2]))
    for c in cold:
        if len(t4) < pick and c not in t4:
            t4.append(c)
    pos = {name: {c: i for i, c in enumerate(lst)} for name, lst in (("h", hot), ("c", cold), ("t", trans))}
    t5 = [c for c in sorted(hot, key=lambda c: (pos["h"][c] + pos["c"][c] + pos["t"][c], c))][:pick]
    cand = list(dict.fromkeys(hot[: pick + 2] + trans[:pick]))[: pick + 4]
    link = {c: sum(cooc[c][o] for o in cand if o != c) for c in cand}
    t1 = sorted(cand, key=lambda c: (-link[c], c))[:pick]
    picks = (t1, hot[:pick], cold[:pick], t4, t5)
    return [{"kod": k, "nazev": nm, "popis": ds, **rozloz_kombi_plus(sel, cooc)}
            for (k, nm, ds), sel in zip(TOURNAMENT, picks, strict=True)]


def nejcastejsi_dvojice(seqs: Sequence[Sequence[int]], top: int = 3) -> list[dict]:
    """Nejčastější dvojice v jednom tahu (karta 14)."""
    counts: dict[tuple[int, int], int] = {}
    for d in seqs:
        s = sorted(d)
        for i in range(len(s)):
            for j in range(i + 1, len(s)):
                key = (s[i], s[j])
                counts[key] = counts.get(key, 0) + 1
    best = sorted(counts.items(), key=lambda kv: -kv[1])[:top]
    return [{"cisla": list(k), "pocet": v} for k, v in best]


def model_vlny(seqs: Sequence[Sequence[int]], size: int, drawn: int, pick: int,
               pm: ParametryModelu | None = None) -> tuple[dict, dict]:
    """Vše, co potřebují původní karty 1–15 a 19. Vrací (veřejný model, interní matice)."""
    rows, mats = radky_cisel(seqs, size, drawn, pick, pm)
    by_vlna = serad_sestupne(rows, "skore")
    by_rep = sorted(rows, key=lambda r: (-r["hlasy"], -r["repScore"]))
    active = [r for r in by_vlna if r["rezim"] != "ZMRZLÉ"]
    by_combo = sorted(active, key=lambda r: -(r["skore"] + r["repScore"] * 0.65 + r["hlasy"] * 2.2))
    top_n = pick + 2
    vlna_top = {r["c"] for r in by_vlna[:top_n]}
    model = {
        "pick": pick,
        "draws": len(seqs),
        "last_numbers": sorted(seqs[-1]),
        "rows": rows,
        "vlna": _skupiny([r["c"] for r in active]),
        "rep": _skupiny([r["c"] for r in by_rep]),
        "combo": _skupiny([r["c"] for r in by_combo]),
        "byRep": [r["c"] for r in by_rep],
        "byCombo": [r["c"] for r in by_combo],
        "byVlna": [r["c"] for r in by_vlna],
        "active": [r["c"] for r in active],
        "shodaTop": sorted(c for c in (r["c"] for r in by_rep[:top_n]) if c in vlna_top),
        "topPairs": nejcastejsi_dvojice(seqs),
        "fallbackDesitka": sorted(r["c"] for r in by_combo[:top_n]),
        "fallbackOsmicka": sorted(r["c"] for r in by_rep[:pick]),
        "tournament": turnaj(rows, mats["cooc"], pick),
        "random_hit_pct": round(100 * drawn / size, 2),
    }
    return model, mats


def ortogonalni_rozpis(model: dict) -> dict:
    """Původní `buildOrthogonalSplit`: 3 dle EMA, 3 dle Markovových zásahů, 3 dle nejdelší mezery, bez opakování."""
    rows = model["rows"]
    t1 = [r["c"] for r in sorted(rows, key=lambda r: (-r["ema"], -r["skore"]))[:3]]
    t2 = [r["c"] for r in sorted((r for r in rows if r["c"] not in t1),
                                 key=lambda r: (-r["mkvHits"], -r["repScore"]))[:3]]
    used = set(t1) | set(t2)
    cold = [r["c"] for r in sorted((r for r in rows if r["c"] not in used),
                                   key=lambda r: (-r["gap"], -r["hazard"]))[:3]]
    return {"source": model["last_numbers"], "t1": sorted(t1), "t2": sorted(t2), "d1": sorted(cold[:2]),
            "s1": cold[2:3]}


def z_okna(count: int, window: int, size: int, drawn: int) -> float:
    p = drawn / size
    exp = window * p
    return (count - exp) / math.sqrt(max(1.0, exp * (1 - p)))
