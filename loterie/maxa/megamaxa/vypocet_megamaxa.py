#!/usr/bin/env python3
"""
Výpočet pro Mega Maxu — podle filozofie loterií Maxy (maxa.cz / Tipsport):
 6 čísel z 49 + Mega číslo. Historie je krátká (~170 tahů), proto jsou
 metody přizpůsobené krátké historii (nižší warmup, krátká EMA okna).

Obsahu maxa filozofie, které se počítají:
  * chi² test rovnoměrnosti
  * frekvence (celá historie + okna 20/50) → HOT / COLD
  * gapy: aktuální, historické rekordy + hazard (odhad pravděpodobnosti zlomu)
  * Markov 1. řádu (následníci posledního tahu)
  * EMA trendy (N=20, N=50) + momentum
  * sedminy (bloky 7×7)
  * dvojice
  * turnaj strategií (walk-forward): hot × cold × gap × markov × konsenzus × náhoda
  * statistiky Mega čísla (1–10)
  * konsenzus (vážené hlasování)

Upload: PRO payload → tabulka `predikce`, FREE payload → `public_stats`,
vždy se sloupcem lottery_id = 'megamaxa'.
"""
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SDILENE_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "..", "..", "sdilene_moduly"))
if SDILENE_DIR not in sys.path:
    sys.path.insert(0, SDILENE_DIR)
from vlna_momentum_modul import vlna_momentum_loterie

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ARCHIV = os.path.join(BASE_DIR, "megamaxa_archiv.json")
LOTTERY_ID = "megamaxa"
NAZEV = "Mega Maxa"

N_CISEL = 49          # rozsah hlavních čísel 1–49
K_TAhu = 6            # tažených čísel na tah
ROZSAH_MEGA = 10      # Mega číslo 1–10
WARMUP = 60           # zahřívání pro turnaj (krátká historie)


# --------------------------------------------------------------------------
#  Pomocné statistické funkce
# --------------------------------------------------------------------------
def chi2_uniformity(counts_list, expected):
    if expected <= 0 or len(counts_list) < 2:
        return 0.0, 1.0
    chi2 = sum(((c - expected) ** 2) / expected for c in counts_list)
    df = len(counts_list) - 1
    z = ((chi2 / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
    p_val = 0.5 * math.erfc(z / math.sqrt(2))
    return round(chi2, 2), round(max(0.0, min(1.0, p_val)), 4)


def nacti_tahy():
    with open(ARCHIV, "r", encoding="utf-8") as f:
        raw = json.load(f)
    tahy = []
    for item in raw:
        cisla = [int(x) for x in (item.get("hlavni_cisla") or item.get("hlavni_poradi") or [])]
        if len(cisla) != K_TAhu:
            continue
        mega = item.get("mega_cislo")
        iso = item.get("iso_datum") or item.get("datum")
        den = None
        if iso:
            try:
                den = datetime.strptime(str(iso), "%Y-%m-%d").weekday()  # 0=po, 3=ct, 6=ne
            except Exception:
                den = None
        tahy.append({
            "datum": item.get("datum"),
            "iso": iso,
            "cisla": sorted(cisla),
            "mega": int(mega) if mega is not None else None,
            "den_tydne": den,
        })
    tahy.sort(key=lambda t: t["iso"] or "")
    return tahy


def rozdel_retezce(tahy):
    """Rozdělí tahy na celou historii / čtvrtek / neděli (jako Maxa 2× denně odpoledne/večer)."""
    ct = [t for t in tahy if t.get("den_tydne") == 3]
    ne = [t for t in tahy if t.get("den_tydne") == 6]
    return {
        "vše": tahy,
        "čtvrtek": ct,
        "neděle": ne,
    }


def hlavni_analyza(tahy):
    """Hlavní čísla (1–49) — kompletní maxa-filozofie analýza."""
    n = len(tahy)
    cetnost = Counter()
    for t in tahy:
        cetnost.update(t["cisla"])
    serazene = sorted(range(1, N_CISEL + 1), key=lambda c: (-cetnost[c], c))
    expected = (n * K_TAhu) / N_CISEL
    chi2_stat, chi2_p = chi2_uniformity([cetnost[c] for c in range(1, N_CISEL + 1)], expected)

    # gapy + hazard (empirická pravděpodobnost zlomu gapu této délky)
    posledni_vyskyt = {}
    gap_histogram = defaultdict(list)   # cislo -> seznam gapů
    for i, t in enumerate(tahy):
        for c in t["cisla"]:
            if c in posledni_vyskyt:
                gap = i - posledni_vyskyt[c] - 1
                gap_histogram[c].append(gap)
            posledni_vyskyt[c] = i
    aktualni_gap = {c: (n - 1 - posledni_vyskyt[c]) if c in posledni_vyskyt else n
                    for c in range(1, N_CISEL + 1)}
    vsechny_gapy = [g for gapy in gap_histogram.values() for g in gapy]

    def hazard(c):
        """Podíl gapů v historii čísla, které trvaly >= aktuální gap →
        pravděpodobnost, že mezera ještě není 'přerostlá'."""
        gs = gap_histogram.get(c, [])
        if not gs or aktualni_gap[c] <= 0:
            return 0.0
        return round(sum(1 for g in gs if g >= aktualni_gap[c]) / len(gs), 3)

    rekordy = {c: max(gap_histogram.get(c, [aktualni_gap[c]])) for c in range(1, N_CISEL + 1)}

    # Markov 1. řádu
    prechody = defaultdict(Counter)
    for i in range(n - 1):
        for a in tahy[i]["cisla"]:
            for b in tahy[i + 1]["cisla"]:
                prechody[a][b] += 1
    posledni = tahy[-1]["cisla"]
    markov_posledni = []
    for z in sorted(posledni):
        markov_posledni.append({
            "z": z,
            "naslednici": [{"cislo": m, "pocet": cnt} for m, cnt in prechody[z].most_common(3)],
        })
    markov_tip = sorted({x["cislo"] for m in markov_posledni for x in m["naslednici"]})[:6]

    # EMA trendy (N=20, 50) + momentum
    a20, a50 = 2 / 21.0, 2 / 51.0
    ema20 = [K_TAhu / N_CISEL] * (N_CISEL + 1)
    ema50 = [K_TAhu / N_CISEL] * (N_CISEL + 1)
    for t in tahy:
        s = set(t["cisla"])
        for c in range(1, N_CISEL + 1):
            x = 1.0 if c in s else 0.0
            ema20[c] = a20 * x + (1 - a20) * ema20[c]
            ema50[c] = a50 * x + (1 - a50) * ema50[c]
    ema_top = sorted(range(1, N_CISEL + 1), key=lambda c: (-ema20[c], c))[:8]
    momentum_top = sorted(range(1, N_CISEL + 1), key=lambda c: (-(ema20[c] - ema50[c]), c))[:8]

    # sedminy (bloky 1–7, 8–14, … 43–49)
    sedm = lambda c: (c - 1) // 7
    sedminy_cetnost = Counter()
    for t in tahy:
        for c in t["cisla"]:
            sedminy_cetnost[sedm(c)] += 1
    sedminy_data = [
        {"blok": f"{s * 7 + 1}–{s * 7 + 7}", "pocet": sedminy_cetnost[s], "prumer": round(sedminy_cetnost[s] / n, 2)}
        for s in range(7)
    ]

    # dvojice
    dvojice = Counter()
    for t in tahy:
        dvojice.update(combinations(t["cisla"], 2))

    # konsenzus (vážené hlasování: frekvence + gap tlak + markov + EMA)
    body = Counter()
    for i, c in enumerate(serazene[:12]):
        body[c] += (12 - i) * 1.0
    for i, c in enumerate(sorted(range(1, N_CISEL + 1), key=lambda x: -aktualni_gap[x])[:12]):
        body[c] += (12 - i) * 0.9
    for z in posledni:
        for m, cnt in prechody[z].most_common(6):
            body[m] += min(cnt, 30) / 10.0
    for i, c in enumerate(ema_top[:8]):
        body[c] += (8 - i) * 0.4
    konsenzus_detail = [{"cislo": c, "body": round(b, 1)} for c, b in body.most_common(8)]

    # ---- turnaj strategií (walk-forward) --------------------------------
    def tipy(t_idx, strategie):
        okno50 = tahy[max(0, t_idx - 50):t_idx]
        f50 = Counter(x for d in okno50 for x in d["cisla"])
        fall = Counter(x for d in tahy[:t_idx] for x in d["cisla"])
        if strategie == "hot":
            return sorted(range(1, N_CISEL + 1), key=lambda c: (-fall[c], c))[:6]
        if strategie == "cold":
            ls = {}
            for i, d in enumerate(tahy[:t_idx]):
                for x in d["cisla"]:
                    ls[x] = i
            return sorted(range(1, N_CISEL + 1), key=lambda c: ((t_idx - 1 - ls[c]) if c in ls else t_idx, -c))[:6]
        if strategie == "gap":
            ls = {}
            for i, d in enumerate(tahy[:t_idx]):
                for x in d["cisla"]:
                    ls[x] = i
            return sorted(range(1, N_CISEL + 1), key=lambda c: -((t_idx - 1 - ls[c]) if c in ls else t_idx))[:6]
        if strategie == "markov":
            pred = tahy[t_idx - 1]["cisla"]
            mk = Counter()
            for i in range(t_idx - 1):
                for a in tahy[i]["cisla"]:
                    if a in pred:
                        mk.update(tahy[i + 1]["cisla"])
            return sorted(range(1, N_CISEL + 1), key=lambda c: (-mk[c], -f50[c], c))[:6]
        if strategie == "ema":
            return ema_tip(tahy[:t_idx])[:6]
        if strategie == "konsenzus":
            hlasy = Counter()
            for lst in (tipy(t_idx, "hot"), tipy(t_idx, "gap"), tipy(t_idx, "markov")):
                for i, c in enumerate(lst):
                    hlasy[c] += 6 - i
            return [c for c, _ in hlasy.most_common(6)]
        return random.sample(range(1, N_CISEL + 1), 6)

    def ema_tip(historie):
        e20 = [K_TAhu / N_CISEL] * (N_CISEL + 1)
        for d in historie:
            s = set(d["cisla"])
            for c in range(1, N_CISEL + 1):
                e20[c] = a20 * (1.0 if c in s else 0.0) + (1 - a20) * e20[c]
        return sorted(range(1, N_CISEL + 1), key=lambda c: (-e20[c], c))

    random.seed(42)
    strategie = ["hot", "cold", "gap", "markov", "ema", "konsenzus", "random"]
    vysledky = {s: {"trefy": 0, "tahy": 0, "ge3": 0} for s in strategie}
    for t in range(WARMUP, n, 3):
        dalsi = set(tahy[t]["cisla"])
        for s in strategie:
            tip = set(tipy(t, s))
            tr = len(tip & dalsi)
            vysledky[s]["trefy"] += tr
            vysledky[s]["tahy"] += 1
            if tr >= 3:
                vysledky[s]["ge3"] += 1
    ocekavana = K_TAhu * K_TAhu / N_CISEL  # 0.7347
    turnaj = [
        {
            "strategie": s,
            "prumer": round(vysledky[s]["trefy"] / max(1, vysledky[s]["tahy"]), 4),
            "odchylka": round(vysledky[s]["trefy"] / max(1, vysledky[s]["tahy"]) - ocekavana, 4),
            "ge3": vysledky[s]["ge3"],
            "n": vysledky[s]["tahy"],
        }
        for s in strategie
    ]
    turnaj.sort(key=lambda x: -x["prumer"])

    return {
        "pravidla": {"pocet_cisel": K_TAhu, "rozsah": f"1–{N_CISEL}", "extra_nazev": "Mega číslo"},
        "obdobi": {"od": tahy[0]["datum"], "do": tahy[-1]["datum"]},
        "statistiky": {
            "chi2": {"statistika": chi2_stat, "p": chi2_p,
                     "zaver": ("Rozdělení odpovídá fér loterii (p ≥ 0,05)."
                               if chi2_p >= 0.05 else
                               "Nerovnoměrnost na hranici významnosti (p < 0,05) — u krátké historie "
                               "jde typicky o náhodnou fluktuaci.")},
            "nejcastejsi": [{"cislo": c, "pocet": cetnost[c]} for c in serazene[:10]],
            "nejmene": [{"cislo": c, "pocet": cetnost[c]} for c in serazene[-10:][::-1]],
        },
        "gapy": {
            "aktualni_top": [{"cislo": c, "mezera": aktualni_gap[c], "hazard": hazard(c)}
                             for c in sorted(range(1, N_CISEL + 1),
                                             key=lambda x: (-aktualni_gap[x], x))[:10]],
            "rekordy": [{"cislo": c, "rekord": rekordy[c]}
                        for c in sorted(range(1, N_CISEL + 1), key=lambda x: (-rekordy[x], x))[:10]],
        },
        "dvojice": [{"cisla": list(p), "pocet": cnt} for p, cnt in dvojice.most_common(10)],
        "markov_posledni": markov_posledni,
        "ema_trendy": {
            "ema20_top": ema_top,
            "momentum_top": momentum_top,
            "popis": "EMA 20 = krátkodobý trend, momentum = EMA20 vůči EMA50 (zrychlení).",
        },
        "sedminy": sedminy_data,
        "turnaj": turnaj,
        "predikce": {
            "hot": {"cisla": serazene[:6], "popis": "6 nejčastějších čísel historie"},
            "cold": {"cisla": sorted(range(1, N_CISEL + 1), key=lambda c: (-aktualni_gap[c], c))[:6],
                     "popis": "6 nejdéle nepadlých čísel"},
            "konsenzus": {"cisla": [d["cislo"] for d in konsenzus_detail], "detail": konsenzus_detail,
                          "popis": "vážený souhlas frekvence + mezer + přechodů + EMA"},
            "markov_tip": {"cisla": markov_tip,
                           "popis": "nejčastější následníci čísel posledního tahu"},
        },
    }


def rozbor_posledniho_tahu(tahy):
    """Rozbor POSLEDNÍHO tahu (port z vypocet_klasik.py): každé číslo →
    pořadí frekvence, gap před tahem, nejsilnější přechod (s p-hodnotou)."""
    if not tahy:
        return None
    tahy_cisla = [t["cisla"] for t in tahy]
    n = len(tahy_cisla)
    posledni = tahy_cisla[-1]
    rozsah, k = N_CISEL, K_TAhu

    freq = Counter(x for t in tahy_cisla for x in t)
    serazene = sorted(range(1, rozsah + 1), key=lambda c: (-freq[c], c))
    rank = {c: i + 1 for i, c in enumerate(serazene)}

    trans = defaultdict(Counter)
    for i in range(n - 1):
        for a in tahy_cisla[i]:
            for b in tahy_cisla[i + 1]:
                trans[a][b] += 1

    def poisson_p(obs, lam):
        if lam <= 0 or obs <= 0:
            return 1.0
        term = math.exp(-lam)
        cdf = term
        for kk in range(1, obs):
            term *= lam / kk
            cdf += term
        return max(0.0, min(1.0, 1.0 - cdf))

    lam = n * k / rozsah / (rozsah / k)

    detail = []
    for c in sorted(posledni):
        predchozi_idx = None
        for i in range(n - 1):
            if c in tahy_cisla[i]:
                predchozi_idx = i
        gap_pred = (n - 2 - predchozi_idx) if predchozi_idx is not None else None

        top_prechod = trans[c].most_common(1)
        prechod = None
        if top_prechod:
            m, cnt = top_prechod[0]
            prechod = {"na": m, "pocet": cnt, "p": round(poisson_p(cnt, lam), 4)}

        detail.append({
            "cislo": c,
            "poradi_freq": rank.get(c, "-"),
            "celkem_padlo": freq[c],
            "gap_pred_tahem": gap_pred,
            "nejsilnejsi_prechod": prechod,
        })

    return {
        "datum": tahy[-1]["datum"],
        "cisla": sorted(posledni),
        "mega": tahy[-1]["mega"],
        "extra": [tahy[-1]["mega"]] if tahy[-1]["mega"] is not None else [],
        "detail": detail,
    }


def krizovy_konsenzus_10(analyza, vlna):
    """Křížový konsenzus 10 sledovaných sekcí — vyvážené váhy (EMA + Přechody + Gapy).

    Automatický vážený průnik 10 klíčových sekcí reportu se zesílenou regresní
    pojistkou dlouhých mezer (gapů) a sjednocenou vahou EMA trendů.
    Skóre čísla = součet vah sekcí vážený pozicí v nich + gapová pojistka.
    """
    v = vlna.get("vše", {}) if vlna else {}
    tab = v.get("tabulka") or []

    def top_vlny(klic, n=8):
        return [x for x in (v.get(klic) or [])][:n]

    ema = list(analyza["ema_trendy"]["ema20_top"])[:8]
    mom = list(analyza["ema_trendy"]["momentum_top"])[:8]
    markov = list(analyza["predikce"]["markov_tip"]["cisla"])[:8]
    hot = [x["cislo"] for x in analyza["statistiky"]["nejcastejsi"][:8]]
    cold = [x["cislo"] for x in analyza["gapy"]["aktualni_top"][:8]]
    kons = list(analyza["predikce"]["konsenzus"]["cisla"])[:8]

    # nejteplejší sedmina (blok s nejvyšší cetností) → jejích 7 čísel
    sed = analyza["sedminy"]
    nej_idx = max(range(len(sed)), key=lambda i: sed[i]["pocet"])
    sedm_cisla = [nej_idx * 7 + i for i in range(1, 8)]

    sekce = [
        ("HOT frekvence",          hot,                        1.0),
        ("COLD dlouhé gapy",       cold,                       0.9),
        ("Hazard zlomu mezery",    top_vlny("hazard_top"),     1.1),
        ("EMA 20 trend",           ema,                        1.2),   # sjednocená váha EMA
        ("Momentum EMA20/EMA50",   mom,                        1.2),   # sjednocená váha EMA
        ("Markovovy přechody",     markov,                     1.1),
        ("Rozjetá vlna",           top_vlny("rozjeta_vlna"),   1.0),
        ("Zdravý návrat",          top_vlny("zdravy_navrat"),  1.0),
        (f"Nejteplejší sedmina {sed[nej_idx]['blok']}", sedm_cisla, 0.7),
        ("Základní konsenzus",     kons,                       1.0),
    ]

    body = defaultdict(float)
    pritomnost = defaultdict(list)
    for nazev, cisla, vaha in sekce:
        n = max(1, len(cisla))
        for i, c in enumerate(cisla):
            body[c] += vaha * (n - i) / n
            pritomnost[c].append(nazev)

    # zesílená regresní pojistka dlouhých mezer:
    # čísla s gapem výrazně nad průměrem dostávají bonus úměrný gapu (strop 3×)
    pojistka_detail = []
    if tab:
        avg_gap = sum(x["gap"] for x in tab) / max(1, len(tab))
        for x in tab:
            if x["gap"] > avg_gap * 1.5:
                bonus = round(0.6 * min(x["gap"] / max(avg_gap, 1e-9), 3.0), 2)
                body[x["cislo"]] += bonus
                pojistka_detail.append({"cislo": x["cislo"], "gap": x["gap"], "bonus": bonus})

    gap_map = {x["cislo"]: x["gap"] for x in tab}
    serazene = sorted(body.items(), key=lambda kv: (-kv[1], kv[0]))
    detail = [{
        "cislo": c,
        "body": round(b, 2),
        "sekci": len(pritomnost.get(c, [])),
        "gap": gap_map.get(c),
    } for c, b in serazene[:10]]

    return {
        "cisla": [c for c, _ in serazene[:K_TAhu]],
        "detail": detail,
        "pojistka": pojistka_detail[:5],
        "sekce": [{"nazev": n, "cisla": cs, "vaha": w} for n, cs, w in sekce],
        "popis": "Automatický vážený průnik 10 klíčových sekcí reportu — sjednocená váha "
                 "EMA trendů, Markovovy přechody, hazard i COLD gapy, plus zesílená "
                 "regresní pojistka dlouhých mezer.",
    }


def ml_fft_analyza(tahy):
    """ML logistická regrese (L2 regularizace, online SGD, walk-forward)
    + FFT spektrální analýza dominantních cyklů — top 6 čísel."""
    n = len(tahy)
    if n < 100:
        return None
    tahy_cisla = [t["cisla"] for t in tahy]
    rozsah, k = N_CISEL, K_TAhu
    base = k / rozsah

    def sigm(z):
        return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))

    a20, a50 = 2 / 21.0, 2 / 51.0
    ema20 = [base] * (rozsah + 1)
    ema50 = [base] * (rozsah + 1)
    trans = defaultdict(Counter)
    last_seen = {c: -1 for c in range(1, rozsah + 1)}

    w = [0.0, 0.1, 0.1, 0.0, 0.1, 0.1, 0.0, 0.2]
    # lr=0.01 + warmup 80: pri kratke historii (~170 tahu) vyssi lr zanasi drift
    # (walk-forward skore padalo pod nahodu); s timto nastavenim je model stabilni
    lr, lam = 0.01, 0.0025
    start = 80
    ml_hits = ml_tests = 0

    for t in range(n):
        if t >= start:
            dalsi = set(tahy_cisla[t])
            prev = tahy_cisla[t - 1]
            prev2 = tahy_cisla[t - 2] if t >= 2 else prev
            probs = {}
            for c in range(1, rozsah + 1):
                gap = (t - 1 - last_seen[c]) if last_seen[c] >= 0 else t
                fx = [
                    1.0,
                    (ema20[c] - base) * 10,
                    (ema50[c] - base) * 20,
                    min(40, gap) / 20.0 - 0.4,
                    sum(trans[a][c] for a in prev) / max(1, t) * 5,
                    sum(trans[a][c] for a in prev2) / max(1, t) * 10,
                    0.0,
                    0.2,
                ]
                ph = sigm(sum(wi * xi for wi, xi in zip(w, fx)))
                probs[c] = ph
                err = (1.0 if c in dalsi else 0.0) - ph
                w[0] += lr * err
                for j in range(1, 8):
                    w[j] += lr * (err * fx[j] - lam * w[j])
            top6 = sorted(probs, key=lambda c: (-probs[c], c))[:6]
            ml_hits += len(set(top6) & dalsi)
            ml_tests += 1

        # aktualizace stavu o tah t (vždy)
        s = set(tahy_cisla[t])
        for c in range(1, rozsah + 1):
            x = 1.0 if c in s else 0.0
            ema20[c] = a20 * x + (1 - a20) * ema20[c]
            ema50[c] = a50 * x + (1 - a50) * ema50[c]
        if t >= 1:
            for a in tahy_cisla[t - 1]:
                for b in tahy_cisla[t]:
                    trans[a][b] += 1
        for c in tahy_cisla[t]:
            last_seen[c] = t

    # finální ranking pro příští tah (stav po celé historii)
    prev, prev2 = tahy_cisla[-1], tahy_cisla[-2]
    hodnoceni = []
    for c in range(1, rozsah + 1):
        gap = (n - 1 - last_seen[c]) if last_seen[c] >= 0 else n
        fx = [1.0, (ema20[c] - base) * 10, (ema50[c] - base) * 20,
              min(40, gap) / 20.0 - 0.4,
              sum(trans[a][c] for a in prev) / n * 5,
              sum(trans[a][c] for a in prev2) / n * 10, 0.0, 0.2]
        hodnoceni.append((round(sigm(sum(wi * xi for wi, xi in zip(w, fx))) * 100, 2), c))
    hodnoceni.sort(reverse=True)

    # FFT spektrální cykly (celá historie)
    fft_list = []
    for c in range(1, rozsah + 1):
        sig = [1.0 if c in d else 0.0 for d in tahy_cisla]
        ms = sum(sig) / len(sig)
        sc = [x - ms for x in sig]
        tp = sum(x * x for x in sc) or 1.0
        bp, bper = 0.0, 0.0
        for kk in range(3, len(sc) // 4):
            ang = 2.0 * math.pi * kk / len(sc)
            re = sum(sc[i] * math.cos(ang * i) for i in range(len(sc)))
            im = sum(sc[i] * math.sin(ang * i) for i in range(len(sc)))
            pw = (re * re + im * im) / (len(sc) * tp)
            if pw > bp:
                bp, bper = pw, round(len(sc) / kk, 1)
        fft_list.append({
            "cislo": c, "perioda": bper, "sila_pct": round(bp * 100, 1),
            "gap": (n - 1 - last_seen[c]) if last_seen[c] >= 0 else n,
        })
    fft_list.sort(key=lambda x: (-x["sila_pct"], x["cislo"]))

    return {
        "ml_sloupec": [c for _, c in hodnoceni[:k]],
        "ml_top": [{"cislo": c, "pravd_pct": p} for p, c in hodnoceni[:10]],
        "ml_score": round(ml_hits / max(1, ml_tests), 4),
        "fft_top": fft_list[:8],
        "popis": "Logistická regrese s L2 regularizací se učí tah od tahu (walk-forward); "
                 "skóre = průměrná shoda top 6 tipů s dalším tahem. FFT hledá dominantní "
                 "periodu výskytu čísla (nízká síla = bez výrazného cyklu).",
    }


def mega_analyza(tahy):
    """Statistiky Mega čísla (1–10)."""
    n = len(tahy)
    megas = [t["mega"] for t in tahy if t["mega"] is not None]
    if not megas:
        return {}
    cetnost = Counter(megas)
    serazene = sorted(range(1, ROZSAH_MEGA + 1), key=lambda c: (-cetnost[c], c))
    posledni_vyskyt = {}
    for i, m in enumerate(megas):
        posledni_vyskyt[m] = i
    aktualni = {c: (len(megas) - 1 - posledni_vyskyt[c]) if c in posledni_vyskyt else len(megas)
                for c in range(1, ROZSAH_MEGA + 1)}
    chi2_stat, chi2_p = chi2_uniformity([cetnost[c] for c in range(1, ROZSAH_MEGA + 1)], len(megas) / ROZSAH_MEGA)
    return {
        "rozsah": f"1–{ROZSAH_MEGA}",
        "nejcastejsi": [{"cislo": c, "pocet": cetnost[c]} for c in serazene[:5]],
        "posledni": megas[-1],
        "aktualni_gapy_top": [{"cislo": c, "mezera": aktualni[c]}
                              for c in sorted(range(1, ROZSAH_MEGA + 1), key=lambda x: -aktualni[x])[:5]],
        "chi2": {"statistika": chi2_stat, "p": chi2_p},
    }


def _analyza_balicek(tahy, cas_ted, s_historii=True):
    """Vypočítá kompletní analýzu pro jeden řetězec tahů (vše / čtvrtek / neděle)."""
    analyza = hlavni_analyza(tahy)
    mega = mega_analyza(tahy)

    def tvar(t):
        den = {3: "čtvrtek", 6: "neděle"}.get(t.get("den_tydne"), "tah")
        return {"datum": t["datum"], "cas": den, "cisla": t["cisla"],
                "extra": [t["mega"]] if t["mega"] is not None else []}

    out = {
        "cas_vypoctu": cas_ted,
        "celkem_tahu": len(tahy),
        "posledni_tah": tvar(tahy[-1]),
    }
    if s_historii:
        out["historie_10"] = [tvar(t) for t in reversed(tahy[-10:])]
    out.update(analyza)
    out["extra_statistiky"] = mega
    out["rozbor_posledniho_tahu"] = rozbor_posledniho_tahu(tahy)

    # Vlna & Momentum (sdílený modul) pro tento řetězec — klíč "vše" = zde zvolený řetězec
    out["vlna_momentum"] = vlna_momentum_loterie(
        {"vše": [t["cisla"] for t in tahy]}, k=6, rozsah=49
    )
    out["krizovy_konsenzus"] = krizovy_konsenzus_10(analyza, out["vlna_momentum"])
    out["ml_fft"] = ml_fft_analyza(tahy)
    return out


def main():
    print("=" * 60)
    print("  MEGA MAXA — VÝPOČET DLE FILOZOFIE MAXY")
    print("=" * 60)
    tahy = nacti_tahy()
    print(f"Načteno {len(tahy)} tahů ({tahy[0]['datum']} – {tahy[-1]['datum']}).")

    retezce = rozdel_retezce(tahy)
    cas_ted = datetime.now().strftime("%d.%m.%Y %H:%M")

    # Hlavní (celá historie) + oddělené řetězce čtvrtek / neděle
    analyza_all = _analyza_balicek(retezce["vše"], cas_ted, s_historii=True)
    analyza_ct = _analyza_balicek(retezce["čtvrtek"], cas_ted, s_historii=True) if len(retezce["čtvrtek"]) >= 30 else None
    analyza_ne = _analyza_balicek(retezce["neděle"], cas_ted, s_historii=True) if len(retezce["neděle"]) >= 30 else None

    print(f"Řetězce: vše={len(retezce['vše'])}, čtvrtek={len(retezce['čtvrtek'])}, neděle={len(retezce['neděle'])}")

    def tvar(t):
        den = {3: "čtvrtek", 6: "neděle"}.get(t.get("den_tydne"), "tah")
        return {"datum": t["datum"], "cas": den, "cisla": t["cisla"],
                "extra": [t["mega"]] if t["mega"] is not None else []}

    payload_pro = {
        "loteria": NAZEV,
        "rodina": "maxa",
        "cas_vypoctu": cas_ted,
        "celkem_tahu": len(tahy),
        "historie_10": analyza_all.get("historie_10", []),
        "posledni_tah": analyza_all.get("posledni_tah"),
        "retezce_meta": {
            "vse": len(retezce["vše"]),
            "ctvrtek": len(retezce["čtvrtek"]),
            "nedele": len(retezce["neděle"]),
        },
    }
    # zpětná kompatibilita: kořen = celá historie (stávající frontend)
    payload_pro.update(analyza_all)
    # nové: explicitní řetězce pro klikací přepínač
    payload_pro["retezce"] = {
        "vše": analyza_all,
        "čtvrtek": analyza_ct,
        "neděle": analyza_ne,
    }

    def free_balicek(tahy_r, an):
        return {
            "cas_vypoctu": cas_ted,
            "celkem_tahu": len(tahy_r),
            "historie_2": [tvar(t) for t in reversed(tahy_r[-2:])],
            "top_nejcastejsi": [{"cislo": x["cislo"], "pocet": x["pocet"]}
                                for x in an["statistiky"]["nejcastejsi"][:5]],
            "nejmene_tazene": [{"cislo": x["cislo"], "pocet": x["pocet"]}
                               for x in an["statistiky"]["nejmene"][:5]],
            "nejdelsi_gapy": [{"cislo": g["cislo"], "mezera": g["mezera"]}
                              for g in an["gapy"]["aktualni_top"][:5]],
        }

    # FREE payload: kořen = celá historie (zpětná kompatibilita) + řetězce pro přepínač
    payload_free = {"loteria": NAZEV}
    payload_free.update(free_balicek(tahy, analyza_all))
    payload_free["retezce_meta"] = payload_pro["retezce_meta"]
    payload_free["retezce"] = {
        "vše": free_balicek(retezce["vše"], analyza_all),
        "čtvrtek": free_balicek(retezce["čtvrtek"], analyza_ct) if analyza_ct else None,
        "neděle": free_balicek(retezce["neděle"], analyza_ne) if analyza_ne else None,
    }

    print(f"chi² = {analyza_all['statistiky']['chi2']['statistika']} (p = {analyza_all['statistiky']['chi2']['p']})")
    print(f"Konsenzus (vše): {analyza_all['predikce']['konsenzus']['cisla']}")
    if analyza_ct:
        print(f"Konsenzus (čtvrtek): {analyza_ct['predikce']['konsenzus']['cisla']}")
    if analyza_ne:
        print(f"Konsenzus (neděle): {analyza_ne['predikce']['konsenzus']['cisla']}")
    print(f"Turnaj top 3 (vše): " + ", ".join(
        f"{t['strategie']} ({t['prumer']:.4f})" for t in analyza_all["turnaj"][:3]))

    upload_do_supabase(payload_pro, payload_free)
    print("=" * 60)


def upload_do_supabase(payload_pro, payload_free):
    supa_url = os.environ.get("SUPABASE_URL")
    supa_key = os.environ.get("SUPABASE_KEY")
    if not (supa_url and supa_key):
        print("[SKIP] SUPABASE_URL/KEY nejsou nastavené — upload přeskočen.")
        return
    from supabase import create_client
    sb = create_client(supa_url, supa_key)
    chyba_pro = None
    try:
        sb.table("predikce").insert({"lottery_id": LOTTERY_ID, "data": payload_pro}).execute()
    except Exception as e_pro:
        chyba_pro = e_pro
        print(f"!! Chyba PRO uploadu: {e_pro}")
    try:
        sb.table("public_stats").insert({"lottery_id": LOTTERY_ID, "data": payload_free}).execute()
    except Exception as e_free:
        print(f"!! Chyba FREE uploadu: {e_free}")
    if chyba_pro is None:
        print("[CLOUD] Mega Maxa: data odeslána do Supabase (PRO i FREE).")
    else:
        print("[CLOUD] Mega Maxa: FREE data odeslána; PRO upload selhal (viz výše).")


if __name__ == "__main__":
    main()
