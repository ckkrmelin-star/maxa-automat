"""Převod původního „Auditu úspěšnosti modelů“ (karta 27): postupný zpětný test pravidel výběru.

V kroku t vidí každé pravidlo jen předchozích (nejvýše) 500 tahů, přesně jako původní
JavaScript. Statistiky okna se aktualizují přírůstkově, takže 500 kroků zůstává levných.
Výsledek se porovnává s náhodným výběrem stejné velikosti (přesné hypergeometrické hodnoty).
"""
import math
from collections.abc import Sequence

from app.stats.hypothesis import dvoustranna_normalni_p, hypergeometricka_pravdepodobnost
from app.stats.wave import ParametryModelu, Prahy

WINDOW = 500
MODELS = (
    ("vlna", "1. Živá Vlna & Momentum (TOP {pick})"),
    ("rep", "2. Maxa Report – Křížový průnik (TOP {pick})"),
    ("combo", "3. Spojený průnik Vlna + Report (TOP {pick})"),
    ("orto9", "4. Ortogonální rozpis Kombi Plus (9 čísel)"),
    ("cold", "T3. Čistě COLD – nejdelší mezery (TOP {pick})"),
    ("ksink", "T5. Kitchen Sink – kombinace (TOP {pick})"),
)


def ohodnot_radky(c20: list[int], c100: list[int], c500: list[int], gap: list[int], mkv: list[int], ema: list[float],
                  n_hist: int, len20: int, len100: int, th: Prahy) -> list[dict]:
    rows = []
    for c in range(1, len(c20)):
        mom = (c20[c] / len20 - c500[c] / n_hist) * 100.0
        ema_pct = ema[c] * 100.0
        frozen = th.je_zmrzle(c20[c], gap[c])
        sc_v = ema_pct * 2.1 + mom * 0.4 + (mkv[c] / n_hist) * 170.0 - (7.5 if frozen else 0.0)
        sc_r = ((c500[c] / n_hist) * 120.0 + (c100[c] / len100) * 80.0 + (mkv[c] / n_hist) * 220.0
                + min(gap[c], th.gap_cap) * 0.45 + ema_pct * 0.9)
        rows.append({"c": c, "c500": c500[c], "gap": gap[c], "mkv": mkv[c], "ema": ema_pct, "zmrzle": frozen,
                     "scV": sc_v, "scR": sc_r, "scC": sc_v + sc_r * 0.65})
    return rows


def radky_okna(hist: Sequence[Sequence[int]], size: int, drawn: int, fixed_denoms: bool = False,
               pm: ParametryModelu | None = None) -> list[dict]:
    """Přímé (nepřírůstkové) ohodnocení jednoho okna historie; reference pro testy a kartu 28."""
    pm = pm or ParametryModelu(1)
    n = len(hist)
    th = Prahy(size, drawn, pm.zmrzle_mezera)
    alpha = pm.alfa
    short, long_ = pm.okno_kratke, pm.okno_dlouhe
    ema = [drawn / size] * (size + 1)
    last = [-1] * (size + 1)
    tr = [[0] * (size + 1) for _ in range(size + 1)]
    for i, d in enumerate(hist):
        hit = set(d)
        for c in range(1, size + 1):
            h = c in hit
            ema[c] = alpha * (1.0 if h else 0.0) + (1 - alpha) * ema[c]
            if h:
                last[c] = i
        if i:
            for a in hist[i - 1]:
                for b in d:
                    tr[a][b] += 1
    counts = {w: [0] * (size + 1) for w in (short, long_, n)}
    for w, cnt in counts.items():
        for d in hist[-w:]:
            for x in d:
                cnt[x] += 1
    gap = [n - 1 - last[c] if last[c] >= 0 else n for c in range(size + 1)]
    mkv = [sum(tr[a][c] for a in hist[-1]) for c in range(size + 1)]
    len20, len100 = (short, long_) if fixed_denoms else (min(short, n), min(long_, n))
    return ohodnot_radky(counts[short], counts[long_], counts[n], gap, mkv, ema, n, len20, len100, th)


def predikce(rows: list[dict], pick: int) -> dict[str, list[int]]:
    def nejlepsi(key: str, only_active: bool) -> list[int]:
        pool = [r for r in rows if not (only_active and r["zmrzle"])]
        return [r["c"] for r in sorted(pool, key=lambda r: -r[key])[:pick]]

    used: list[int] = [r["c"] for r in sorted((r for r in rows if not r["zmrzle"]), key=lambda r: -r["ema"])[:3]]
    used += [r["c"] for r in sorted((r for r in rows if not r["zmrzle"] and r["c"] not in used),
                                    key=lambda r: -r["mkv"])[:3]]
    used += [r["c"] for r in sorted((r for r in rows if r["c"] not in used), key=lambda r: -r["gap"])[:3]]
    order = {k: {r["c"]: i for i, r in enumerate(sorted(rows, key=lambda r, k=k: -r[k]))}
             for k in ("c500", "gap", "mkv")}
    ksink = sorted(rows, key=lambda r: order["c500"][r["c"]] + order["gap"][r["c"]] + order["mkv"][r["c"]])
    return {"vlna": nejlepsi("scV", True), "rep": nejlepsi("scR", False), "combo": nejlepsi("scC", True), "orto9": used,
            "cold": [r["c"] for r in sorted(rows, key=lambda r: (-r["gap"], r["c"]))[:pick]],
            "ksink": [r["c"] for r in ksink[:pick]]}


def _nahodna_zakladna(size: int, drawn: int, ticket: int) -> dict:
    pmf = [hypergeometricka_pravdepodobnost(size, drawn, ticket, m) for m in range(min(ticket, drawn) + 1)]
    mean = ticket * drawn / size
    var = sum((m - mean) ** 2 * p for m, p in enumerate(pmf))
    return {"avg": mean, "hit1": 1 - pmf[0], "hit2": 1 - pmf[0] - (pmf[1] if len(pmf) > 1 else 0), "sd": math.sqrt(var)}


def audit_modelu(seqs: Sequence[Sequence[int]], size: int, drawn: int, pick: int, pm: ParametryModelu | None = None,
                 okno: int = WINDOW, kroky: int = WINDOW) -> dict | None:
    """`okno` = kolik předchozích tahů vidí pravidlo, `kroky` = kolik posledních tahů se testuje."""
    pm = pm or ParametryModelu(pick)
    n = len(seqs)
    steps = min(kroky, max(0, n - 60))
    if steps < 10:
        return None
    th = Prahy(size, drawn, pm.zmrzle_mezera)
    alpha = pm.alfa
    short, long_ = pm.okno_kratke, pm.okno_dlouhe
    start_step = n - steps
    cum = [[0] * (size + 1)]
    for d in seqs:
        row = cum[-1][:]
        for x in d:
            row[x] += 1
        cum.append(row)
    lo = max(0, start_step - okno)
    ema = [drawn / size] * (size + 1)
    last = [-1] * (size + 1)
    tr = [[0] * (size + 1) for _ in range(size + 1)]
    decay = alpha * (1 - alpha) ** okno
    p0 = drawn / size

    def pridej_tah(i: int, dropping: Sequence[int] | None) -> None:
        hit = set(seqs[i])
        old = set(dropping) if dropping is not None else ()
        for c in range(1, size + 1):
            e = (1 - alpha) * ema[c] + (alpha if c in hit else 0.0)
            if dropping is not None:
                e += decay * (p0 - (1.0 if c in old else 0.0))
            ema[c] = e
        for x in hit:
            last[x] = i

    for i in range(lo, start_step):
        pridej_tah(i, None)
        if i > lo:
            for a in seqs[i - 1]:
                for b in seqs[i]:
                    tr[a][b] += 1
    stats = {k: {"hits": 0, "hit1": 0, "hit2": 0, "max": 0, "last": []} for k, _ in MODELS}
    for step in range(start_step, n):
        w_lo = max(0, step - okno)
        n_hist = step - w_lo
        cur = cum[step]
        c20 = [cur[c] - cum[max(w_lo, step - short)][c] for c in range(size + 1)]
        c100 = [cur[c] - cum[max(w_lo, step - long_)][c] for c in range(size + 1)]
        c500 = [cur[c] - cum[w_lo][c] for c in range(size + 1)]
        gap = [step - 1 - last[c] if last[c] >= w_lo else n_hist for c in range(size + 1)]
        prev = seqs[step - 1]
        mkv = [sum(tr[a][c] for a in prev) for c in range(size + 1)]
        rows = ohodnot_radky(c20, c100, c500, gap, mkv, ema, n_hist, min(short, n_hist), min(long_, n_hist), th)
        target = set(seqs[step])
        for key, chosen in predikce(rows, pick).items():
            hits = [x for x in chosen if x in target]
            st = stats[key]
            st["hits"] += len(hits)
            st["hit1"] += len(hits) >= 1
            st["hit2"] += len(hits) >= 2
            st["max"] = max(st["max"], len(hits))
            if step == n - 1:
                st["last"] = sorted(hits)
        # posun okna o jeden tah
        dropping = seqs[w_lo] if n_hist == okno else None
        pridej_tah(step, dropping)
        tr_prev = seqs[step - 1]
        for a in tr_prev:
            for b in seqs[step]:
                tr[a][b] += 1
        if dropping is not None:
            for a in seqs[w_lo]:
                for b in seqs[w_lo + 1]:
                    tr[a][b] -= 1
    out = []
    for key, label in MODELS:
        size_k = min(9, size) if key == "orto9" else pick
        base = _nahodna_zakladna(size, drawn, size_k)
        st = stats[key]
        avg = st["hits"] / steps
        z = (avg - base["avg"]) / (base["sd"] / math.sqrt(steps)) if base["sd"] else 0.0
        out.append({"key": key, "label": label.format(pick=pick), "size": size_k,
                    "last_hits": st["last"], "avg": round(avg, 3), "hit1_pct": round(100 * st["hit1"] / steps, 1),
                    "hit2_pct": round(100 * st["hit2"] / steps, 1), "max": st["max"],
                    "random_avg": round(base["avg"], 3), "random_hit1_pct": round(100 * base["hit1"], 1),
                    "random_hit2_pct": round(100 * base["hit2"], 1), "z": round(z, 2),
                    "p": round(dvoustranna_normalni_p(z), 4)})
    return {"steps": steps, "window": okno, "rows": out}
