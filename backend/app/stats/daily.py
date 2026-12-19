"""Převod původních karet 28 (denní rozbor posledního tahu + skupiny A–F + sedmička)
a 16 (poslední tah: pořadí podle četnosti, mezera před tahem, nejsilnější přechody)."""
import math
from collections.abc import Sequence
from datetime import datetime

from app.stats.audit import radky_okna
from app.stats.hypothesis import bh_korekce, chi2_p_hodnota
from app.stats.wave import ParametryModelu

DAY_ADJ = ("pondělním", "úterním", "středečním", "čtvrtečním", "pátečním", "sobotním", "nedělním")


def poisson_horni_p(obs: int, lam: float) -> float:
    """P(X >= obs) pro X ~ Poisson(lam); 1, když obs <= lam (jednostranně, jako v originálu)."""
    if obs <= lam or lam <= 0:
        return 1.0
    return max(0.0, min(1.0, 1.0 - chi2_p_hodnota(2 * lam, 2 * obs)))


def _nejsilnejsi_prechod(seqs: Sequence[Sequence[int]], a: int, size: int, drawn: int) -> dict:
    counts = [0] * (size + 1)
    for prev, nxt in zip(seqs[:-1], seqs[1:], strict=False):
        if a in prev:
            for b in nxt:
                counts[b] += 1
    total = sum(counts)
    exp = total / drawn * (drawn / size)
    best = max(range(1, size + 1), key=lambda b: (counts[b], -b))
    return {"to": best, "observed": counts[best], "expected": round(exp, 1), "p": poisson_horni_p(counts[best], exp)}


def tabulka_posledniho_tahu(rows: list[dict], last: Sequence[int], all_seqs: Sequence[Sequence[int]],
                            same_seqs: Sequence[Sequence[int]] | None, size: int, drawn: int) -> dict:
    """Karta 16: přechody přes všechny tahy a přes řetězec tahů ve stejném čase dne."""
    rank = {r["c"]: i + 1 for i, r in enumerate(sorted(rows, key=lambda r: (-r["cAll"], r["c"])))}
    by_c = {r["c"]: r for r in rows}
    out = []
    for c in sorted(last):
        r = by_c[c]
        item = {"n": c, "rank": rank[c], "count": r["cAll"], "gap_before": r["lastGap"],
                "all": _nejsilnejsi_prechod(all_seqs, c, size, drawn)}
        if same_seqs is not None:
            item["same"] = _nejsilnejsi_prechod(same_seqs, c, size, drawn)
        out.append(item)
    for key in ("all", "same"):
        items = [o for o in out if key in o]
        for o, q in zip(items, bh_korekce([o[key]["p"] for o in items]), strict=True):
            o[key]["q"] = round(q, 4)
            o[key]["p"] = round(o[key]["p"], 4)
    return {"numbers": sorted(last), "rows": out, "size": size}


def _lisi_se(a: list[int], b: list[int]) -> bool:
    return sorted(a) != sorted(b)


def denni_analyza(model: dict, seqs: Sequence[Sequence[int]], dates: Sequence[datetime], size: int, drawn: int,
                  target_day: int, target_label: str, pm: ParametryModelu | None = None,
                  okno_auditu: int = 500) -> dict:
    """Karta 28. `target_day` je den v týdnu (0 = pondělí) příštího tahu."""
    pick = model["pick"]
    pm = pm or ParametryModelu(pick)
    p = drawn / size
    n = len(seqs)
    rows = {r["c"]: r for r in model["rows"]}
    day_counts = [0] * (size + 1)
    for d, dt in zip(seqs, dates, strict=True):
        if dt.weekday() == target_day:
            for x in d:
                day_counts[x] += 1
    day_rank = {c: i + 1 for i, c in enumerate(sorted(range(1, size + 1), key=lambda c: (-day_counts[c], c)))}
    exp500 = min(pm.okno_momentum, n) * p
    std500 = math.sqrt(max(1.0, exp500 * (1 - p)))
    top_vlna = set(model["byVlna"][: pick + 2])
    core = []
    for c in model["byCombo"][:pick]:
        r = rows[c]
        core.append({"c": c, "rankRep": r["rankRep"], "hlasy": r["hlasy"], "dayRank": day_rank[c],
                     "dayCount": day_counts[c], "c500": r["c500"], "z500": round((r["c500"] - exp500) / std500, 1),
                     "c100": r["c100"], "c20": r["c20"], "ema": r["ema"], "gap": r["gap"], "avgGap": r["avgGap"],
                     "inTopVlna": c in top_vlna, "rezim": r["rezim"], "cls": r["cls"]})
    c_top = model["byCombo"][:pick]
    r_top = [c for c in model["byRep"] if rows[c]["rezim"] != "ZMRZLÉ"][:pick]
    v_top = model["active"][:pick]
    shared = [c for c in c_top if c in r_top and c in v_top]
    vl, rep, combo = model["vlna"], model["rep"], model["combo"]
    g_a = sorted(shared[:3] if len(shared) >= 3 else combo["troj"])
    g_b = rep["troj"] if _lisi_se(rep["troj"], g_a) else rep["troj2"]
    g_c = combo["dvoj"]
    g_d = vl["dvoj2"] if _lisi_se(vl["dvoj2"], g_c) else combo["dvoj2"]
    g_e = rep["dvoj"] if _lisi_se(rep["dvoj"], g_c) and _lisi_se(rep["dvoj"], g_d) else rep["dvoj2"]
    g_f = [core[0]["c"]] if core else combo["sola"][:1]
    s = [x["c"] for x in core[:6]]

    def vyber_na(i: int, fallback: int) -> int | None:
        return s[i] if i < len(s) else (s[fallback] if fallback < len(s) else None)

    seven = {"T1": sorted(x for x in s[:3]), "D1": sorted(x for x in (vyber_na(0, 0), vyber_na(3, 1)) if x),
             "D2": sorted(x for x in (vyber_na(1, 1), vyber_na(2, 2)) if x),
             "D3": sorted(x for x in (vyber_na(4, 0), vyber_na(5, 2)) if x), "S1": g_f}

    last = sorted(seqs[-1])
    prev = set(seqs[-2]) if n >= 2 else set()
    ended = []
    for c in last:
        gap = 0
        for k in range(n - 2, -1, -1):
            if c in seqs[k]:
                break
            gap += 1
        ended.append({"c": c, "gap": gap})
    ended.sort(key=lambda x: -x["gap"])
    evaluation = None
    if n > 65:
        prow = radky_okna(seqs[max(0, n - okno_auditu - 1): n - 1], size, drawn, fixed_denoms=True, pm=pm)
        p_rep = sorted(prow, key=lambda r: -r["scR"])
        p_com = sorted((r for r in prow if not r["zmrzle"]), key=lambda r: -r["scC"])
        groups = [("A (Trojice)", p_com[0:3]), ("B (Trojice)", p_com[3:6]), ("C (Dvojice)", p_com[0:2]),
                  ("D (Dvojice)", p_com[2:4]), ("E (Dvojice)", p_rep[0:2]), ("F (Sólo)", p_com[0:1])]
        evaluation = []
        for code, sel in groups:
            nums = sorted(r["c"] for r in sel)
            evaluation.append({"kod": code, "nums": nums, "hits": [x for x in nums if x in last]})
    frozen = [{"c": c, "gap": rows[c]["gap"]} for c in model["byRep"][:6] if rows[c]["rezim"] == "ZMRZLÉ"]
    return {
        "last": last, "target": target_label, "day_adj": DAY_ADJ[target_day], "core": core,
        "groups": {"A": g_a, "B": g_b, "C": g_c, "D": g_d, "E": g_e, "F": g_f, "seven": seven},
        "repeats": sorted(c for c in last if c in prev), "longest_ended": ended[0] if ended else None,
        "evaluation": evaluation, "frozen_warning": frozen,
    }
