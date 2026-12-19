"""Kalendářní srovnání a srovnání časů tahu: mění den v týdnu, měsíc, rok nebo čas tahu tažená čísla?"""
import math
from collections.abc import Sequence
from datetime import datetime

from app.stats.hypothesis import bh_korekce, dvoustranna_normalni_p, testuj_kontingenci, testuj_rovnomernost

MIN_CATEGORY_DRAWS = 30
WEEKDAYS = ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle")
MONTHS = ("leden", "únor", "březen", "duben", "květen", "červen", "červenec", "srpen", "září", "říjen",
          "listopad", "prosinec")
HOLIDAYS = {(12, 24), (12, 25), (12, 26), (12, 31), (1, 1)}


def _cetnosti(seqs: Sequence[Sequence[int]], size: int) -> list[int]:
    counts = [0] * (size + 1)
    for d in seqs:
        for x in d:
            counts[x] += 1
    return counts


def testuj_kategorie(groups: dict[str, list[Sequence[int]]], size: int, drawn: int, top: int = 4) -> dict | None:
    """Kontingenční chí-kvadrát kategorie × číslo, korigovaný na losování bez vracení."""
    kept = {k: v for k, v in groups.items() if len(v) >= MIN_CATEGORY_DRAWS}
    if len(kept) < 2:
        return None
    counts = {k: _cetnosti(v, size) for k, v in kept.items()}
    scale = (size - 1) / (size - drawn) if drawn < size else 1.0
    test = testuj_kontingenci([c[1:] for c in counts.values()], scale)
    cats = []
    for k, c in counts.items():
        best = sorted(range(1, size + 1), key=lambda x: (-c[x], x))[:top]
        cats.append({"name": k, "draws": len(kept[k]), "top": [{"n": x, "count": c[x]} for x in best]})
    return {**test, "p": round(test["p"], 4), "categories": cats,
            "skipped": sorted(k for k in groups if k not in kept)}


def rovnomernost_po_letech(groups: dict[str, list[Sequence[int]]], size: int, drawn: int) -> list[dict]:
    rows = []
    for year, seqs in sorted(groups.items()):
        if len(seqs) < MIN_CATEGORY_DRAWS:
            continue
        test = testuj_rovnomernost(_cetnosti(seqs, size)[1:], len(seqs), size, drawn)
        rows.append({"year": year, "draws": len(seqs), "stat": test["stat"], "p": test["p"]})
    for row, q in zip(rows, bh_korekce([r["p"] for r in rows]), strict=True):
        row["p"], row["q"] = round(row["p"], 4), round(q, 4)
    return rows


def kalendarni_statistiky(seqs: Sequence[Sequence[int]], dates: Sequence[datetime], size: int, drawn: int,
                          top: int = 4) -> dict:
    """Den v týdnu, měsíc, rok a svátky; `top` = kolik nejčastějších čísel v každé kategorii."""
    by: dict[str, dict[str, list[Sequence[int]]]] = {"weekday": {}, "month": {}, "year": {}, "holiday": {}}
    for d, dt in zip(seqs, dates, strict=True):
        by["weekday"].setdefault(WEEKDAYS[dt.weekday()], []).append(d)
        by["month"].setdefault(MONTHS[dt.month - 1], []).append(d)
        by["year"].setdefault(str(dt.year), []).append(d)
        by["holiday"].setdefault("svátek" if (dt.month, dt.day) in HOLIDAYS else "běžný den", []).append(d)
    order = {"weekday": WEEKDAYS, "month": MONTHS}
    for key, names in order.items():
        by[key] = {k: by[key][k] for k in names if k in by[key]}
    out = {key: testuj_kategorie(groups, size, drawn, top) for key, groups in by.items()}
    out["years"] = rovnomernost_po_letech(by["year"], size, drawn)
    tested = [v for k, v in out.items() if k != "years" and v]
    for row, q in zip(tested, bh_korekce([v["p"] for v in tested]), strict=True):
        row["q"] = round(q, 4)
    return out


def _welchuv_test(a: Sequence[float], b: Sequence[float]) -> dict:
    na, nb = len(a), len(b)
    ma, mb = sum(a) / na, sum(b) / nb
    va = sum((x - ma) ** 2 for x in a) / (na - 1)
    vb = sum((x - mb) ** 2 for x in b) / (nb - 1)
    se = math.sqrt(va / na + vb / nb)
    z = (ma - mb) / se if se else 0.0
    return {"means": [round(ma, 3), round(mb, 3)], "z": round(z, 2), "p": dvoustranna_normalni_p(z)}


def struktura_podle_casu_tahu(slot_seqs: dict[str, Sequence[Sequence[int]]], size: int, drawn: int) -> dict | None:
    """Porovná průměrný součet, počet lichých a počet nízkých mezi prvními dvěma časy tahu (Welchovo z)."""
    slots = [k for k, v in slot_seqs.items() if len(v) >= MIN_CATEGORY_DRAWS]
    if len(slots) < 2 or drawn >= size:
        return None
    a, b = slot_seqs[slots[0]], slot_seqs[slots[1]]
    half = size // 2
    features = {
        "sum": ("Průměrný součet", sum),
        "odd": ("Průměrně lichých", lambda d: sum(1 for x in d if x % 2)),
        "low": (f"Průměrně nízkých (1–{half})", lambda d: sum(1 for x in d if x <= half)),
    }
    rows = []
    for key, (label, fn) in features.items():
        rows.append({"feature": key, "label": label, **_welchuv_test([fn(d) for d in a], [fn(d) for d in b])})
    for row, q in zip(rows, bh_korekce([r["p"] for r in rows]), strict=True):
        row["p"], row["q"] = round(row["p"], 4), round(q, 4)
    return {"slots": [slots[0], slots[1]], "draws": [len(a), len(b)], "rows": rows}
