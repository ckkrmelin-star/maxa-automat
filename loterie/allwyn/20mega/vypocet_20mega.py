#!/usr/bin/env python3
"""
Výpočet pro 20 Mega (Allwyn) — 20 čísel z 80, denní losování.
Protože se losuje 20 z 80 (25 %), analýza se liší od klasických loterií:
  * frekvence čísel (1–80)
  * gapy + hazard
  * Křížový konsenzus 10 metod
  * Rozbor posledního tahu
  * Vlna & Momentum
  * Suma (součet 20 čísel) analýza
"""
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SDILENE_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "..", "..", "sdilene_moduly"))
if SDILENE_DIR not in sys.path:
    sys.path.insert(0, SDILENE_DIR)
from vlna_momentum_modul import vlna_momentum_riad
from turnaj_strategii_modul import turnaj_strategii_t1_t5

ARCHIV = os.path.join(BASE_DIR, "20mega_archiv.json")
LOTTERY_ID = "20mega"
NAZEV = "20 Mega"
K = 20
ROZSAH = 80


def nacti_tahy():
    with open(ARCHIV, "r", encoding="utf-8") as f:
        raw = json.load(f)
    tahy = []
    for item in raw:
        cisla = [int(x) for x in (item.get("cisla") or [])]
        if len(cisla) == K:
            tahy.append({
                "datum": item.get("datum"),
                "iso": item.get("iso_datum"),
                "cisla": sorted(cisla),
                "poradi": [int(x) for x in (item.get("cisla_poradi") or [])],
                "soucet": item.get("soucet", sum(cisla)),
            })
    tahy.sort(key=lambda t: t["iso"] or "")
    return tahy


def konzensus_10_metod_20mega(tahy):
    """Křížový konsenzus 10 metod pro 20 Mega (20 z 80)."""
    n = len(tahy)
    if n < 30:
        return None

    w50 = tahy[-50:]
    posledni = tahy[-1]

    freq_all = Counter(x for t in tahy for x in t["cisla"])
    freq50 = Counter(x for t in w50 for x in t["cisla"])

    last_idx = {}
    gap_hist = defaultdict(list)
    for i, t in enumerate(tahy):
        for x in t["cisla"]:
            if x in last_idx:
                gap_hist[x].append(i - last_idx[x] - 1)
            last_idx[x] = i
    gaps = {c: (n - 1 - last_idx[c]) if c in last_idx else n for c in range(1, ROZSAH + 1)}
    exp_gap = (ROZSAH - K) / K  # 3.0

    ema50 = [K / ROZSAH] * (ROZSAH + 1)
    a50 = 2.0 / 51.0
    trans = defaultdict(Counter)
    for i, t in enumerate(tahy):
        s_t = set(t["cisla"])
        for c in range(1, ROZSAH + 1):
            ema50[c] = a50 * (1.0 if c in s_t else 0.0) + (1 - a50) * ema50[c]
        if i > 0:
            for a in tahy[i - 1]["cisla"]:
                for b in t["cisla"]:
                    trans[a][b] += 1

    def hazard(c):
        gh = gap_hist.get(c, [])
        if not gh or gaps[c] <= 0:
            return 0.0
        dosazeno = sum(1 for g in gh if g >= gaps[c])
        padlo = sum(1 for g in gh if g == gaps[c])
        return round(((padlo + 1.0) / (dosazeno + exp_gap + 1.0)) * 100.0, 2)

    desitky = lambda c: (c - 1) // 10
    desitky50 = Counter(desitky(x) for t in w50 for x in t["cisla"])
    horke_desitky = {b for b, _ in desitky50.most_common(4)}

    def poisson_p(obs, lam):
        if lam <= 0 or obs <= 0:
            return 1.0
        term = math.exp(-lam)
        cdf = term
        for kk in range(1, obs):
            term *= lam / kk
            cdf += term
        return max(0.0, min(1.0, 1.0 - cdf))

    metody = [
        ("Frekvence – celá historie", f"nejčastější čísla za celou historii ({n} tahů)",
         sorted(range(1, ROZSAH + 1), key=lambda c: (-freq_all[c], c))),
        ("Frekvence – 50 losování", "nejčastější čísla v posledních 50 losováních",
         sorted(range(1, ROZSAH + 1), key=lambda c: (-freq50[c], -freq_all[c], c))),
        ("Gap tlak (COLD)", "čísla nejdéle nepadlá – tlak návratu",
         sorted(range(1, ROZSAH + 1), key=lambda c: (-gaps[c], c))),
        ("EMA 50 (vlna)", "krátkodobý trend výskytu",
         sorted(range(1, ROZSAH + 1), key=lambda c: (-ema50[c], c))),
        ("Markovovi následníci", "nejčastější pokračování po číslech posledního tahu",
         sorted(range(1, ROZSAH + 1),
                key=lambda c: (-sum(trans[a][c] for a in posledni["cisla"]), -freq50[c], c))),
        ("Opakování", "čísla z posledního tahu, která se často opakují",
         sorted(set(posledni["cisla"]),
                key=lambda c: (-freq50[c], c))),
        ("Desítky – horké bloky", "čísla z 4 nejhorkějších desítek (okno 50)",
         sorted((c for c in range(1, ROZSAH + 1) if desitky(c) in horke_desitky),
                key=lambda c: (-freq50[c], c))),
        ("Hazard zlomu mezery", "pravděpodobnost, že číslo právě ukončí gap",
         sorted(range(1, ROZSAH + 1), key=lambda c: (-hazard(c), -freq50[c], c))),
        ("Součtová rovnováha", "čísla doplňující sumu k průměru 810",
         sorted(range(1, ROZSAH + 1),
                key=lambda c: abs(posledni["soucet"] + c - 810),
                reverse=False)),
        ("Zrcadlová čísla", "čísla 81−n z posledního tahu",
         sorted(set(81 - x for x in posledni["cisla"] if 1 <= 81 - x <= ROZSAH),
                key=lambda c: (-freq50[c], c))),
    ]

    body = Counter()
    podpora = defaultdict(list)
    for nazev, popis, serazene in metody:
        for i, c in enumerate(serazene[:10]):
            body[c] += 10 - i
            podpora[c].append(nazev)

    top10 = [{"cislo": c, "body": b, "podpora": podpora[c]}
             for c, b in body.most_common(10)]
    return {
        "metody": [{"nazev": m[0], "popis": m[1], "top": m[2][:10]} for m in metody],
        "top10": top10,
        "sloupec10": [x["cislo"] for x in top10[:10]],
        "okno": f"posledních {len(w50)} losování + celá historie ({n} tahů)",
    }


def rozbor_posledniho(tahy):
    if not tahy:
        return None
    n = len(tahy)
    posl = tahy[-1]

    freq = Counter(x for t in tahy for x in t["cisla"])
    serazene = sorted(range(1, ROZSAH + 1), key=lambda c: (-freq[c], c))
    rank = {c: i + 1 for i, c in enumerate(serazene)}

    trans = defaultdict(Counter)
    for i in range(n - 1):
        for a in tahy[i]["cisla"]:
            for b in tahy[i + 1]["cisla"]:
                trans[a][b] += 1

    lam = n * K / ROZSAH

    def poisson_p(obs, lam):
        if lam <= 0 or obs <= 0:
            return 1.0
        term = math.exp(-lam)
        cdf = term
        for kk in range(1, obs):
            term *= lam / kk
            cdf += term
        return max(0.0, min(1.0, 1.0 - cdf))

    detail = []
    for c in posl["cisla"]:
        predchozi_idx = None
        for i in range(n - 1):
            if c in tahy[i]["cisla"]:
                predchozi_idx = i
        gap = (n - 2 - predchozi_idx) if predchozi_idx is not None else None

        top = trans[c].most_common(1)
        prechod = None
        if top:
            m, cnt = top[0]
            prechod = {"na": m, "pocet": cnt, "p": round(poisson_p(cnt, lam), 4)}

        detail.append({
            "cislo": c,
            "poradi_freq": rank.get(c, "-"),
            "celkem_padlo": freq[c],
            "gap_pred_tahem": gap,
            "nejsilnejsi_prechod": prechod,
        })

    # Markovovi následníci: čísla, která historicky nejčastěji následovala
    # čísla posledního tahu (agregace přechodů ze všech 20 tažených čísel)
    soucet_trans = Counter()
    for a in posl["cisla"]:
        for b, cnt in trans[a].items():
            soucet_trans[b] += cnt
    ocekavano = round((n - 1) * K * (K / ROZSAH) ** 2, 0)
    posl_set = set(posl["cisla"])
    nasl_top = sorted(range(1, ROZSAH + 1), key=lambda c: (-soucet_trans[c], c))[:10]
    markov_nastupnici = [
        {"cislo": c, "pocet": soucet_trans[c],
         "index": round(soucet_trans[c] / ocekavano, 2) if ocekavano else None,
         "v_poslednim": c in posl_set}
        for c in nasl_top
    ]

    return {
        "datum": posl["datum"],
        "cisla": posl["cisla"],
        "soucet": posl["soucet"],
        "detail": detail,
        "markov_nastupnici": markov_nastupnici,
        "markov_ocekavano": ocekavano,
    }


def main():
    print("=" * 60)
    print("  20 MEGA — VÝPOČET (20 čísel z 80, Allwyn)")
    print("=" * 60)
    tahy = nacti_tahy()
    print(f"Načteno {len(tahy)} tahů ({tahy[0]['datum']} – {tahy[-1]['datum']}).")

    cas_ted = datetime.now().strftime("%d.%m.%Y %H:%M")
    cisla_pro_vlnu = [t["cisla"] for t in tahy]

    # Frekvence, gapy (potřebné pro payload)
    counts = Counter(x for t in tahy for x in t["cisla"])
    serazene = sorted(range(1, ROZSAH + 1), key=lambda c: (-counts[c], c))

    last_idx = {}
    for i, t in enumerate(tahy):
        for x in t["cisla"]:
            last_idx[x] = i
    gaps = {c: (len(tahy) - 1 - last_idx[c]) if c in last_idx else len(tahy)
            for c in range(1, ROZSAH + 1)}

    # Vlna & Momentum
    vlna = vlna_momentum_riad(cisla_pro_vlnu, k=K, rozsah=ROZSAH)

    # K10
    k10 = konzensus_10_metod_20mega(tahy)

    # Turnaj strategií T1–T5 (sloupce 10 čísel, max 2 pro tah; losuje se 20 z 80)
    turnaj = turnaj_strategii_t1_t5(cisla_pro_vlnu, k=10, rozsah=80,
                                    vylosovano=20, min_historie=120, krok=15)

    # Rozbor
    rozbor = rozbor_posledniho(tahy)

    # Součty
    soucty = [t["soucet"] for t in tahy]
    avg_soucet = round(sum(soucty) / len(soucty), 1)
    min_soucet = min(soucty)
    max_soucet = max(soucty)

    # Chi²
    expected = len(tahy) * K / ROZSAH
    chi2 = sum(((counts.get(c, 0) - expected) ** 2) / expected for c in range(1, ROZSAH + 1))
    df = ROZSAH - 1
    z = ((chi2 / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
    chi2_p = 0.5 * math.erfc(z / math.sqrt(2))
    chi2_p = round(max(0.0, min(1.0, chi2_p)), 4)

    def tvar(t):
        return {"datum": t["datum"], "cas": "tah", "cisla": t["cisla"], "extra": []}

    payload_pro = {
        "loteria": NAZEV,
        "cas_vypoctu": cas_ted,
        "celkem_tahu": len(tahy),
        "historie_10": [tvar(t) for t in reversed(tahy[-10:])],
        "konzensus_10": {"vše": k10},
        "turnaj_strategii": {"vše": turnaj},
        "rozbor_posledniho_tahu": rozbor,
        "vlna_momentum": {"vše": vlna},
        "soucty": {
            "prumer": avg_soucet,
            "min": min_soucet,
            "max": max_soucet,
            "posledni": tahy[-1]["soucet"],
        },
        "statistiky": {
            "chi2": {"statistika": round(chi2, 2), "p": chi2_p,
                     "zaver": "Fér losování" if chi2_p >= 0.05 else "Na hranici významnosti"},
            "nejcastejsi": [{"cislo": c, "pocet": counts[c]} for c in serazene[:10]],
            "nejmene": [{"cislo": c, "pocet": counts[c]} for c in serazene[-10:][::-1]],
        },
        "gapy": {
            "aktualni_top": [{"cislo": c, "mezera": gaps[c]}
                             for c in sorted(range(1, ROZSAH + 1), key=lambda x: (-gaps[x], x))[:10]],
        },
    }

    # Gapy a serazene uz definovane vyse
    payload_pro["statistiky"]["nejcastejsi"] = [{"cislo": c, "pocet": counts[c]} for c in serazene[:10]]
    payload_pro["statistiky"]["nejmene"] = [{"cislo": c, "pocet": counts[c]} for c in serazene[-10:][::-1]]
    payload_pro["gapy"]["aktualni_top"] = [
        {"cislo": c, "mezera": gaps[c]}
        for c in sorted(range(1, ROZSAH + 1), key=lambda x: (-gaps[x], x))[:10]
    ]

    payload_free = {
        "loteria": NAZEV,
        "cas_vypoctu": cas_ted,
        "celkem_tahu": len(tahy),
        "historie_2": [tvar(t) for t in reversed(tahy[-2:])],
        "top_nejcastejsi": [{"cislo": c, "pocet": counts[c]} for c in serazene[:5]],
        "nejmene_tazene": [{"cislo": c, "pocet": counts[c]} for c in serazene[-5:][::-1]],
        "nejdelsi_gapy": payload_pro["gapy"]["aktualni_top"][:5],
    }

    print(f"chi² = {round(chi2, 2)} (p = {chi2_p})")
    print(f"Součet: průměr {avg_soucet}, min {min_soucet}, max {max_soucet}")
    print(f"K10 sloupec10: {k10['sloupec10']}")
    print(f"Turnaj: konsenzus={turnaj['sloupce'][0]['cisla']} | vitez {turnaj['sloupce'][1]['zdroj']}")
    print(f"Vlna top: {vlna['top_vlna'][:8]}")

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
        print("[CLOUD] 20 Mega: data odeslána do Supabase (PRO i FREE).")
    else:
        print("[CLOUD] 20 Mega: FREE data odeslána; PRO upload selhal.")


if __name__ == "__main__":
    main()
