#!/usr/bin/env python3
"""
Sjednocený výpočetní skript pro "klasické" loterie (Eurojackpot, Extra renta,
Mini renta, Mega Maxa). Pro každou loterii:
  1. načte archiv JSON ze složky scraperu,
  2. spočítá statistiky (frekvence, gapy, chi², dvojice, Markov, konsenzus),
  3. sestaví PRO payload (tabulka `predikce`) a FREE payload (`public_stats`),
  4. nahraje oba do Supabase se sloupcem lottery_id.

Spouští se v GitHub Actions i lokálně. Upload se provede jen tehdy, když jsou
nastavené proměnné prostředí SUPABASE_URL a SUPABASE_KEY.
"""
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))
SDILENE_DIR = os.path.join(ROOT_DIR, "sdilene_moduly")
if SDILENE_DIR not in sys.path:
    sys.path.insert(0, SDILENE_DIR)
from vlna_momentum_modul import vlna_momentum_loterie, vlna_momentum_riad
from turnaj_strategii_modul import turnaj_strategii_t1_t5

# ============================================================================
#  KONFIGURACE LOTERIÍ
#  (Mega Maxa se počítá samostatně dle filozofie Maxy:
#   loterie/maxa/megamaxa/vypocet_megamaxa.py)
# ============================================================================
KONFIG_LOTERII = {
    "eurojackpot": {
        "soubor": os.path.join(ROOT_DIR, "loterie", "allwyn", "eurojackpot", "eurojackpot_archiv.json"),
        "nazev": "Eurojackpot",
        "zkratka": "EJ",
        "klic_cisla": "hlavni_poradi",
        "klic_extra": "euro_poradi",
        "extra_nazev": "Euro čísla",
        "tah_popis": "tah",
    },
    "extrarenta": {
        "soubor": os.path.join(ROOT_DIR, "loterie", "allwyn", "extrarenta", "extrarenta_archiv.json"),
        "nazev": "Extra renta",
        "zkratka": "ER",
        "klic_cisla": "cisla_poradi",
        "klic_extra": "dodatkove",
        "extra_nazev": "Doplňkové číslo",
        "tah_popis": "tah",
    },
    "minirenta": {
        "soubor": os.path.join(ROOT_DIR, "loterie", "allwyn", "minirenta", "minirenta_archiv.json"),
        "nazev": "Mini renta",
        "zkratka": "MR",
        "klic_cisla": "cisla_poradi",
        "klic_extra": None,
        "extra_nazev": None,
        "tah_popis": "tah",
    },
}


# ============================================================================
#  STATISTICKÉ POMOCNÉ FUNKCE
# ============================================================================
def chi2_uniformity(counts_list, expected):
    """Chí-kvadrát test rovnoměrnosti (Wilson-Hilferty aproximace p-hodnoty)."""
    if expected <= 0 or len(counts_list) < 2:
        return 0.0, 1.0
    chi2 = sum(((c - expected) ** 2) / expected for c in counts_list)
    df = len(counts_list) - 1
    z = ((chi2 / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
    p_val = 0.5 * math.erfc(z / math.sqrt(2))
    return round(chi2, 2), round(max(0.0, min(1.0, p_val)), 4)


def nacti_tahy(konfig):
    """Načte archiv a vrátí chronologický seznam tahů (nejstarší první)."""
    with open(konfig["soubor"], "r", encoding="utf-8") as f:
        raw = json.load(f)
    tahy = []
    for item in raw:
        cisla = [int(x) for x in (item.get(konfig["klic_cisla"]) or [])]
        if not cisla:
            continue
        extra_raw = item.get(konfig["klic_extra"]) if konfig["klic_extra"] else None
        if isinstance(extra_raw, list):
            extra = [int(x) for x in extra_raw]
        elif extra_raw is not None:
            extra = [int(extra_raw)]
        else:
            extra = []
        tahy.append({
            "datum": item.get("datum"),
            "iso": item.get("iso_datum") or item.get("datum"),
            "cisla": sorted(cisla),
            "poradi": cisla,
            "extra": sorted(extra),
        })
    tahy.sort(key=lambda t: t["iso"] or "")
    return tahy


def spocti_statistiky(tahy, konfig):
    """Všechny statistiky jedné loterie -> slovník pro PRO payload."""
    n = len(tahy)
    rozsah = max(max(t["cisla"]) for t in tahy)
    k = len(tahy[0]["cisla"])

    # --- frekvence ----------------------------------------------------------
    cetnost = Counter()
    for t in tahy:
        cetnost.update(t["cisla"])
    serazene = sorted(range(1, rozsah + 1), key=lambda c: (-cetnost[c], c))
    expected = (n * k) / rozsah
    chi2_stat, chi2_p = chi2_uniformity([cetnost[c] for c in range(1, rozsah + 1)], expected)

    # --- gapy ---------------------------------------------------------------
    posledni_vyskyt = {}
    rekord_gapu = {}
    for i, t in enumerate(tahy):
        for c in t["cisla"]:
            if c in posledni_vyskyt:
                gap = i - posledni_vyskyt[c] - 1
                rekord_gapu[c] = max(rekord_gapu.get(c, 0), gap)
            posledni_vyskyt[c] = i
    aktualni_gap = {c: (n - 1 - posledni_vyskyt[c]) if c in posledni_vyskyt else n
                    for c in range(1, rozsah + 1)}

    # --- dvojice ------------------------------------------------------------
    dvojice = Counter()
    for t in tahy:
        dvojice.update(combinations(t["cisla"], 2))

    # --- Markov 1. řádu (přechody mezi sousedními tahy) ---------------------
    prechody = defaultdict(Counter)
    for i in range(n - 1):
        for a in tahy[i]["cisla"]:
            for b in tahy[i + 1]["cisla"]:
                prechody[a][b] += 1
    posledni = tahy[-1]["cisla"] if tahy else []
    markov_posledni = []
    for z in sorted(posledni):
        naslednici = [{"cislo": m, "pocet": cnt} for m, cnt in prechody[z].most_common(3)]
        markov_posledni.append({"z": z, "naslednici": naslednici})
    markov_tip = sorted({m for item in markov_posledni for m in
                         [x["cislo"] for x in item["naslednici"]]})[:6]

    # --- konsenzus (vážené hlasování hot + gap + markov) --------------------
    body = Counter()
    for i_c, c in enumerate(serazene[:12]):
        body[c] += (12 - i_c) * 1.0          # frekvence
    for i_c, c in enumerate(sorted(range(1, rozsah + 1), key=lambda x: -aktualni_gap[x])[:12]):
        body[c] += (12 - i_c) * 0.9          # tlak mezer
    for z in posledni:
        for m, cnt in prechody[z].most_common(6):
            body[m] += min(cnt, 50) / 10.0   # markovovský následník
    konsenzus_detail = [{"cislo": c, "body": round(b, 1)} for c, b in body.most_common(8)]
    konsenzus_cisla = [d["cislo"] for d in konsenzus_detail]

    # --- extra čísla (Euro čísla / Mega číslo / doplňkové) -------------------
    extra_stat = {}
    if konfig["klic_extra"] and any(t["extra"] for t in tahy):
        vse_extra = [x for t in tahy for x in t["extra"]]
        if vse_extra:
            rozsah_extra = max(vse_extra)
            cetn_extra = Counter(vse_extra)
            serazene_extra = sorted(range(1, rozsah_extra + 1), key=lambda c: (-cetn_extra[c], c))
            posledni_extra = tahy[-1]["extra"]
            extra_posledni_vyskyt = {}
            for i, t in enumerate(tahy):
                for x in t["extra"]:
                    extra_posledni_vyskyt[x] = i
            extra_stat = {
                "rozsah": f"1–{rozsah_extra}",
                "nejcastejsi": [{"cislo": c, "pocet": cetn_extra[c]} for c in serazene_extra[:6]],
                "posledni": posledni_extra,
                "aktualni_gapy_top": [
                    {"cislo": c, "mezera": n - 1 - extra_posledni_vyskyt.get(c, -1) - 1}
                    for c in sorted(range(1, rozsah_extra + 1),
                                    key=lambda x: -(n - 1 - extra_posledni_vyskyt.get(x, -1) - 1))[:6]
                ],
            }

    return {
        "pravidla": {
            "pocet_cisel": k,
            "rozsah": f"1–{rozsah}",
            "extra_nazev": konfig["extra_nazev"],
        },
        "obdobi": {"od": tahy[0]["datum"], "do": tahy[-1]["datum"]},
        "statistiky": {
            "chi2": {
                "statistika": chi2_stat,
                "p": chi2_p,
                "zaver": ("Rozdělení odpovídá fér loterii (p ≥ 0,05)."
                          if chi2_p >= 0.05 else
                          "Pozorovaná nerovnoměrnost je na hranici významnosti (p < 0,05) — "
                          "u dostatečně dlouhé historie jde většinou o náhodnou fluktuaci."),
            },
            "nejcastejsi": [{"cislo": c, "pocet": cetnost[c]} for c in serazene[:10]],
            "nejmene": [{"cislo": c, "pocet": cetnost[c]} for c in serazene[-10:][::-1]],
        },
        "gapy": {
            "aktualni_top": [{"cislo": c, "mezera": aktualni_gap[c]}
                             for c in sorted(range(1, rozsah + 1), key=lambda x: (-aktualni_gap[x], x))[:10]],
            "rekordy": [{"cislo": c, "rekord": rekord_gapu.get(c, aktualni_gap[c])}
                        for c in sorted(range(1, rozsah + 1), key=lambda x: (-rekord_gapu.get(x, 0), x))[:10]],
        },
        "dvojice": [{"cisla": list(p), "pocet": cnt} for p, cnt in dvojice.most_common(10)],
        "markov_posledni": markov_posledni,
        "predikce": {
            "hot": {"cisla": serazene[:6], "popis": f"{k} nejčastějších čísel historie"},
            "cold": {"cisla": sorted(range(1, rozsah + 1), key=lambda c: (-aktualni_gap[c], c))[:6],
                     "popis": f"{k} nejdéle nepadlých čísel"},
            "konsenzus": {"cisla": konsenzus_cisla, "detail": konsenzus_detail,
                          "popis": "vážený souhlas frekvence + mezer + přechodů"},
            "markov_tip": {"cisla": markov_tip,
                           "popis": "nejčastější následníci čísel posledního tahu"},
        },
        "extra_statistiky": extra_stat,
    }


# ============================================================================
#  KŘÍŽOVÝ KONSENZUS 10 METOD (generalizovaný pro libovolnou loterii)
# ============================================================================
def konzensus_10_metod(tahy, k, rozsah):
    """10 analytických metod, rank-vážené hlasování. Analýza: celá historie + 100 losování."""
    n = len(tahy)
    if n < 50:
        return None

    w100 = tahy[-100:]
    posledni = tahy[-1]

    freq_all = Counter(x for t in tahy for x in t)
    freq100 = Counter(x for t in w100 for x in t)

    last_idx = {}
    gap_hist = defaultdict(list)
    for i, t in enumerate(tahy):
        for x in t:
            if x in last_idx:
                gap_hist[x].append(i - last_idx[x] - 1)
            last_idx[x] = i
    gaps = {c: (n - 1 - last_idx[c]) if c in last_idx else n for c in range(1, rozsah + 1)}
    exp_gap = (rozsah - k) / k

    ema150 = [k / rozsah] * (rozsah + 1)
    a150 = 2.0 / 151.0
    trans = defaultdict(Counter)
    cooc = defaultdict(Counter)
    for i, t in enumerate(tahy):
        s_t = set(t)
        for c in range(1, rozsah + 1):
            ema150[c] = a150 * (1.0 if c in s_t else 0.0) + (1 - a150) * ema150[c]
        if i > 0:
            for a in tahy[i - 1]:
                for b in t:
                    trans[a][b] += 1
        for a in t:
            for b in t:
                if a != b:
                    cooc[a][b] += 1

    def hazard(c):
        gh = gap_hist.get(c, [])
        if not gh or gaps[c] <= 0:
            return 0.0
        dosazeno = sum(1 for g in gh if g >= gaps[c])
        padlo = sum(1 for g in gh if g == gaps[c])
        return round(((padlo + 1.0) / (dosazeno + exp_gap + 1.0)) * 100.0, 2)

    sedm = lambda c: (c - 1) // 7 if rozsah >= 42 else (c - 1) // 5
    sedm100 = Counter(sedm(x) for t in w100 for x in t)
    hoke_bloky = {b for b, _ in sedm100.most_common(3)}
    pozice100 = [Counter() for _ in range(k)]
    for t in w100:
        for p, x in enumerate(sorted(t)):
            pozice100[p][x] += 1
    mod100 = Counter(x % 10 for t in w100 for x in t)

    metody = [
        ("Frekvence – celá historie", "nejčastější čísla za celou historii",
         sorted(range(1, rozsah + 1), key=lambda c: (-freq_all[c], c))),
        ("Frekvence – 100 losování", "nejčastější čísla v posledních 100 losováních",
         sorted(range(1, rozsah + 1), key=lambda c: (-freq100[c], -freq_all[c], c))),
        ("Gap tlak (COLD)", "čísla nejdéle nepadlá – tlak návratu",
         sorted(range(1, rozsah + 1), key=lambda c: (-gaps[c], c))),
        ("EMA 150 (vlna)", "krátkodobý trend výskytu",
         sorted(range(1, rozsah + 1), key=lambda c: (-ema150[c], c))),
        ("Markovovi následníci", "nejčastější pokračování po číslech posledního tahu",
         sorted(range(1, rozsah + 1),
                key=lambda c: (-sum(trans[a][c] for a in posledni), -freq100[c], c))),
        ("Spoluvýskyt", "čísla padající společně s čísly posledního tahu",
         sorted(range(1, rozsah + 1),
                key=lambda c: (-sum(cooc[a][c] for a in posledni), -freq100[c], c))),
        ("Bloky – horké skupiny", "čísla z 3 nejhorkějších bloků (okno 100)",
         sorted((c for c in range(1, rozsah + 1) if sedm(c) in hoke_bloky),
                key=lambda c: (-freq100[c], c))),
        ("Poziční četnost", f"nejčastější čísla na seřazených pozicích 1–{k} (okno 100)",
         sorted((c for p in range(k) for c, _ in pozice100[p].most_common(3)),
                key=lambda c: (-freq100[c], c))),
        ("Koncové číslice", "čísla s horkými koncovkami mod 10 (okno 100)",
         sorted(range(1, rozsah + 1), key=lambda c: (-mod100[c % 10], -freq100[c], c))),
        ("Hazard zlomu mezery", "pravděpodobnost, že číslo právě ukončí gap",
         sorted(range(1, rozsah + 1), key=lambda c: (-hazard(c), -freq100[c], c))),
    ]

    body = Counter()
    podpora = defaultdict(list)
    for nazev, popis, serazene in metody:
        for i, c in enumerate(serazene[:8]):
            body[c] += 8 - i
            podpora[c].append(nazev)

    top10 = [{"cislo": c, "body": b, "podpora": podpora[c]}
             for c, b in body.most_common(10)]
    return {
        "metody": [{"nazev": m[0], "popis": m[1], "top": m[2][:8]} for m in metody],
        "top10": top10,
        "sloupec5": [x["cislo"] for x in top10[:5]],
        "okno": f"posledních {len(w100)} losování + celá historie ({n} tahů)",
    }


def rozbor_posledniho_tahu(tahy_cisla, k, rozsah):
    """Rozbor POSLEDNÍHO tahu: každé číslo -> pořadí frekvence, gap, přechod."""
    if not tahy_cisla:
        return None
    n = len(tahy_cisla)
    posledni = tahy_cisla[-1]

    freq = Counter(x for t in tahy_cisla for x in t)
    serazene = sorted(range(1, rozsah + 1), key=lambda c: (-freq[c], c))
    rank = {c: i + 1 for i, c in enumerate(serazene)}

    trans = defaultdict(Counter)
    for i in range(n - 1):
        for a in tahy_cisla[i]:
            for b in tahy_cisla[i + 1]:
                trans[a][b] += 1

    import math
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
    for c in posledni:
        predchozi_idx = None
        for i in range(n - 1):
            if c in tahy_cisla[i]:
                predchozi_idx = i
        gap_pred = (n - 2 - predchozi_idx) if predchozi_idx is not None else None

        top_prechod = trans[c].most_common(1)
        prechod = None
        if top_prechod:
            m, cnt = top_prechod[0]
            p = poisson_p(cnt, lam)
            prechod = {"na": m, "pocet": cnt, "p": round(p, 4)}

        detail.append({
            "cislo": c,
            "poradi_freq": rank.get(c, "-"),
            "celkem_padlo": freq[c],
            "gap_pred_tahem": gap_pred,
            "nejsilnejsi_prechod": prechod,
        })

    return {
        "cisla": sorted(posledni),
        "detail": detail,
    }


def prechody_odchylky_rovnomernosti(tahy, k, rozsah, top=12):
    """Odchylky Markovových přechodů od rovnoměrnosti (ER/MR profil).
    Porovná pozorované počty přechodů a→b mezi sousedními tahy
    s očekávanou hodnotou při uniformním losování
    E = (n−1)·(k/rozsah)² a vrátí největší kladné (horké) i záporné
    (studené) odchylky s indexem a z-skóre."""
    n = len(tahy)
    if n < 30:
        return None
    trans = defaultdict(Counter)
    for i in range(n - 1):
        for a in tahy[i]["cisla"]:
            for b in tahy[i + 1]["cisla"]:
                trans[a][b] += 1
    e_par = (n - 1) * (k / rozsah) ** 2
    if e_par <= 0:
        return None

    zaznamy = []
    for a in range(1, rozsah + 1):
        for b in range(1, rozsah + 1):
            obs = trans[a][b]
            zaznamy.append({
                "a": a, "b": b, "pocet": obs, "ocekavano": round(e_par, 1),
                "index": round(obs / e_par, 2),
                "z": round((obs - e_par) / math.sqrt(e_par), 1),
            })

    hot = sorted(zaznamy, key=lambda x: (-x["pocet"], x["a"], x["b"]))[:top]
    cold = sorted(zaznamy, key=lambda x: (x["pocet"], x["a"], x["b"]))[:top]

    # agregace: nejvíc "atypické" prameny i cíle (suma |z| přes všechny přechody)
    z_pramen = {c: 0.0 for c in range(1, rozsah + 1)}
    z_cil = {c: 0.0 for c in range(1, rozsah + 1)}
    for z in zaznamy:
        z_pramen[z["a"]] += z["z"]
        z_cil[z["b"]] += z["z"]
    # pramen: suma z = (odchod − očekávané odchody); kladné = "přesypává víc"
    top_prameny = sorted(z_pramen, key=lambda c: (-z_pramen[c], c))[:6]
    top_cile = sorted(z_cil, key=lambda c: (-z_cil[c], c))[:6]

    return {
        "ocekavano_par": round(e_par, 1),
        "pocet_prechodu": (n - 1) * k * k,
        "hot": hot,
        "cold": cold,
        "atypicke_prameny": [{"cislo": c, "suma_z": round(z_pramen[c], 1)} for c in top_prameny],
        "atypicke_cile": [{"cislo": c, "suma_z": round(z_cil[c], 1)} for c in top_cile],
    }


def pozicni_analyza(tahy, k, rozsah, top=3):
    """Poziční analýza (ER/MR profil): nejčastější čísla na seřazených
    pozicích 1–k i v pořadí tažení z osudu (1.–k. míček)."""
    n = len(tahy)
    if n < 30:
        return None
    poz_serazene = [Counter() for _ in range(k)]
    poz_poradi = [Counter() for _ in range(k)]
    ma_poradi = False
    for t in tahy:
        for p, c in enumerate(t["cisla"]):
            poz_serazene[p][c] += 1
        poradi = t.get("poradi") or []
        if poradi:
            ma_poradi = True
            for p, c in enumerate(poradi):
                if p < k:
                    poz_poradi[p][c] += 1

    def blok(counters):
        out = []
        for p, cnt in enumerate(counters):
            nej = [{"cislo": c, "pocet": c_n, "podil_pct": round(100.0 * c_n / n, 1)}
                   for c, c_n in cnt.most_common(top)]
            out.append({"pozice": p + 1, "top": nej})
        return out

    return {
        "serazene": blok(poz_serazene),
        "poradi_tazeni": blok(poz_poradi) if ma_poradi else None,
        "n": n,
    }


def kontrola_dat(tahy, rozsah):
    """Data pro kartu 'Kontrola vlastních čísel z posledního tahu' (ER/MR).
    Poslední tah + pro každé číslo: poslední výskyt, gap, četnost, zda padlo."""
    n = len(tahy)
    if not tahy:
        return None
    posledni_vyskyt = {}
    for i, t in enumerate(tahy):
        for c in t["cisla"]:
            posledni_vyskyt[c] = i
    cetnost = Counter(x for t in tahy for x in t["cisla"])
    posl = tahy[-1]
    posl_set = set(posl["cisla"])

    info = []
    for c in range(1, rozsah + 1):
        i = posledni_vyskyt.get(c)
        info.append({
            "cislo": c,
            "posledni_vyskyt": tahy[i]["datum"] if i is not None else None,
            "gap": (n - 1 - i) if i is not None else n,
            "pocet": cetnost.get(c, 0),
            "v_poslednim": c in posl_set,
        })

    return {
        "posledni_tah": {"datum": posl["datum"], "cisla": posl["cisla"],
                          "extra": posl["extra"]},
        "cisla_info": info,
        "n": n,
    }


def sestav_payloady(konfig):
    """PRO i FREE payload pro jednu loterii."""
    tahy = nacti_tahy(konfig)
    if not tahy:
        raise RuntimeError(f"Prázdný archiv: {konfig['soubor']}")
    statistiky = spocti_statistiky(tahy, konfig)
    cas_ted = datetime.now().strftime("%d.%m.%Y %H:%M")

    def tvar_historie(t):
        return {"datum": t["datum"], "cas": konfig["tah_popis"], "cisla": t["cisla"], "extra": t["extra"]}

    payload_pro = {
        "loteria": konfig["nazev"],
        "cas_vypoctu": cas_ted,
        "celkem_tahu": len(tahy),
        "historie_10": [tvar_historie(t) for t in reversed(tahy[-10:])],
        "posledni_tah": tvar_historie(tahy[-1]),
    }
    payload_pro.update(statistiky)

    # Vlna & Momentum (sdílený modul, dle losovací politiky loterie)
    rozsah = statistiky["pravidla"]["rozsah"]
    rozsah_cislo = int(rozsah.split("–")[-1])
    pocet = statistiky["pravidla"]["pocet_cisel"]
    cisla_pro_vlnu = [t["cisla"] for t in tahy]

    # --- Eurojackpot: K10 + rozbor + varianty dnů (úterý/pátek) ---
    if konfig.get("klic_cisla") == "hlavni_poradi" and pocet == 5:
        from datetime import datetime as _dt

        def _den(datum_txt):
            try:
                return _dt.strptime(datum_txt, "%d.%m.%Y").weekday()
            except (ValueError, TypeError):
                return None

        DNY_EJ = [("vše", None), ("úterý", 1), ("pátek", 4)]

        def varianty_ej(tahy_list):
            out = {}
            for nazev, weekday in DNY_EJ:
                if weekday is None:
                    out[nazev] = [t["cisla"] for t in tahy_list]
                else:
                    out[nazev] = [t["cisla"] for t in tahy_list if _den(t["datum"]) == weekday]
            return out

        var_ej = varianty_ej(tahy)

        payload_pro["vlna_momentum"] = {
            nazev: vlna_momentum_riad(var_ej[nazev], k=5, rozsah=50)
            for nazev in var_ej
        }
        payload_pro["konzensus_10"] = {
            nazev: konzensus_10_metod(var_ej[nazev], k=5, rozsah=50)
            for nazev in var_ej
        }
        # Turnaj strategií T1–T5 (sloupce 5 čísel, max 2 pro tah) – dle dne
        payload_pro["turnaj_strategii"] = {
            nazev: turnaj_strategii_t1_t5(var_ej[nazev], k=5, rozsah=50,
                                          min_historie=120, krok=15)
            for nazev in var_ej
        }
        payload_pro["rozbor_posledniho_tahu"] = rozbor_posledniho_tahu(
            cisla_pro_vlnu, k=5, rozsah=50
        )
        # Euro čísla rozbor
        euro_posledni = tahy[-1]["extra"]
        if euro_posledni:
            euro_hist = [t["extra"] for t in tahy if t["extra"]]
            euro_freq = Counter(x for e in euro_hist for x in e)
            euro_serazene = sorted(range(1, 13), key=lambda c: (-euro_freq.get(c, 0), c))
            euro_rank = {c: i + 1 for i, c in enumerate(euro_serazene)}
            payload_pro["rozbor_posledniho_tahu"]["euro_cisla"] = {
                "cisla": euro_posledni,
                "detail": [
                    {"cislo": c, "poradi_freq": euro_rank.get(c, "-"),
                     "celkem_padlo": euro_freq.get(c, 0)}
                    for c in euro_posledni
                ],
            }
    else:
        # Extra renta / Mini renta: kontrola + rozbor tahu + markov +
        # vlna/momentum + sniper + vítěz turnaje + odchylky přechodů +
        # poziční analýza. Odebírá se JEN karta "Posledních 10 tahů".
        from datetime import datetime as _dt

        def _den(datum_txt):
            try:
                return _dt.strptime(datum_txt, "%d.%m.%Y").weekday()
            except (ValueError, TypeError):
                return None

        payload_pro["kontrola"] = kontrola_dat(tahy, rozsah_cislo)

        # Rozbor posledního tahu (per číslo: frekvence, gap, přechod)
        rozbor = rozbor_posledniho_tahu(cisla_pro_vlnu, k=pocet, rozsah=rozsah_cislo)
        if rozbor:
            rozbor["datum"] = tahy[-1]["datum"]
            rozbor["extra"] = tahy[-1]["extra"]
        payload_pro["rozbor_posledniho_tahu"] = rozbor

        # --- Extra renta: řetězce dle dne v týdnu (pondělí/čtvrtek/sobota) ---
        # ER i MR sdílí klic_cisla=cisla_poradi; denní řetězce dává smysl jen ER (Po/Čt/So + doplňkové číslo).
        if konfig.get("zkratka") == "ER":
            DNY_ER = [("vše", None), ("pondělí", 0), ("čtvrtek", 3), ("sobota", 5)]
            DNY_NAZEV_ER = {0: "pondělí", 3: "čtvrtek", 5: "sobota"}

            def varianty_er(tahy_list):
                out = {}
                for nazev, weekday in DNY_ER:
                    if weekday is None:
                        out[nazev] = tahy_list
                    else:
                        out[nazev] = [t for t in tahy_list if _den(t["datum"]) == weekday]
                return out

            var_er = varianty_er(tahy)

            # Vlna & Momentum jen pro řetězce s dostatkem dat (>=30 tahů)
            payload_pro["vlna_momentum"] = {}
            for nazev, vt in var_er.items():
                cis = [t["cisla"] for t in vt]
                if len(cis) >= 30:
                    payload_pro["vlna_momentum"][nazev] = vlna_momentum_riad(cis, k=pocet, rozsah=rozsah_cislo)
                else:
                    payload_pro["vlna_momentum"][nazev] = None

            # Sniper (TOP 7 dle skóre vlny) per řetězec
            payload_pro["sniper"] = {}
            for nazev, vm in payload_pro["vlna_momentum"].items():
                tab_vlny = (vm or {}).get("tabulka") or []
                if tab_vlny:
                    payload_pro["sniper"][nazev] = {
                        "cisla": [x["cislo"] for x in tab_vlny[:pocet]],
                        "detail": tab_vlny[:pocet],
                        "popis": (f"{pocet} čísel s nejvyšším skóre vlny "
                                  "(EMA + momentum + Markov + hazard − penalizace)"),
                    }
                else:
                    payload_pro["sniper"][nazev] = None

            # Turnaj strategií T1–T5 per řetězec (min_historie 120 uvnitř funkce)
            payload_pro["turnaj_strategii"] = {}
            for nazev, vt in var_er.items():
                cis = [t["cisla"] for t in vt]
                if len(cis) >= 120:
                    payload_pro["turnaj_strategii"][nazev] = turnaj_strategii_t1_t5(
                        cis, k=pocet, rozsah=rozsah_cislo, min_historie=120, krok=15)
                else:
                    payload_pro["turnaj_strategii"][nazev] = None

            # Zpětná kompatibilita: kořenové klíče odkazují na "vše"
            payload_pro["sniper_retezce"] = payload_pro["sniper"]
            payload_pro["sniper"] = payload_pro["sniper"].get("vše")  # starý tvar (objekt s .cisla)

            # Vlastní profil (celá historie) + odchylky/poloha — celá historie
            payload_pro["prechody_odchylky"] = prechody_odchylky_rovnomernosti(
                tahy, k=pocet, rozsah=rozsah_cislo)
            payload_pro["pozicni_analyza"] = pozicni_analyza(
                tahy, k=pocet, rozsah=rozsah_cislo)
            payload_pro.pop("historie_10", None)

            # FREE balíčky per řetězec (pro přepínač i ve FREE)
            def free_balicek_er(tahy_r):
                n_r = len(tahy_r)
                cet = Counter(c for t in tahy_r for c in t["cisla"])
                ser = sorted(range(1, rozsah_cislo + 1), key=lambda c: (-cet[c], c))
                posl_v = {}
                for i, t in enumerate(tahy_r):
                    for c in t["cisla"]:
                        posl_v[c] = i
                agap = {c: (n_r - 1 - posl_v[c]) if c in posl_v else n_r
                        for c in range(1, rozsah_cislo + 1)}

                def tvar_free(t):
                    return {"datum": t["datum"], "cas": DNY_NAZEV_ER.get(_den(t["datum"]), "tah"),
                            "cisla": t["cisla"], "extra": t["extra"]}

                # Doplňkové číslo (jen kde existuje)
                ex_vals = [x for t in tahy_r for x in t["extra"]]
                extra_top = []
                if ex_vals:
                    ex_cnt = Counter(ex_vals)
                    ex_ser = sorted(ex_cnt.keys(), key=lambda c: (-ex_cnt[c], c))
                    extra_top = [{"cislo": c, "pocet": ex_cnt[c]} for c in ex_ser[:5]]

                return {
                    "cas_vypoctu": cas_ted,
                    "celkem_tahu": n_r,
                    "historie_2": [tvar_free(t) for t in reversed(tahy_r[-2:])] if tahy_r else [],
                    "top_nejcastejsi": [{"cislo": c, "pocet": cet[c]} for c in ser[:5]],
                    "nejmene_tazene": [{"cislo": c, "pocet": cet[c]} for c in ser[-5:][::-1]],
                    "nejdelsi_gapy": [{"cislo": c, "mezera": agap[c]}
                                      for c in sorted(range(1, rozsah_cislo + 1), key=lambda x: (-agap[x], x))[:5]],
                    "extra_top": extra_top,
                    "rozsah_cisla": rozsah_cislo,
                }

            retezce_meta = {nazev: len(vt) for nazev, vt in var_er.items()}
            payload_pro["retezce_meta"] = retezce_meta
            # Per-řetězec data (kompatibilní se vzorem Mega Maxa: view = merge(d, retezce[den]))
            payload_pro["retezce"] = {}
            for nazev, vt in var_er.items():
                cis = [t["cisla"] for t in vt]
                rozbor_r = rozbor_posledniho_tahu(cis, k=pocet, rozsah=rozsah_cislo) if cis else None
                if rozbor_r and vt:
                    rozbor_r["datum"] = vt[-1]["datum"]
                    rozbor_r["extra"] = vt[-1]["extra"]
                payload_pro["retezce"][nazev] = {
                    "celkem_tahu": len(vt),
                    "posledni_tah": tvar_historie(vt[-1]) if vt else None,
                    "rozbor_posledniho_tahu": rozbor_r,
                    "vlna_momentum": {"vše": payload_pro["vlna_momentum"].get(nazev)},
                    "sniper": (payload_pro["sniper_retezce"] or {}).get(nazev),
                    "turnaj_strategii": {"vše": payload_pro["turnaj_strategii"].get(nazev)},
                }
            _er_free_retezce = {k: free_balicek_er(v) for k, v in var_er.items()}
            _er_retezce_meta = retezce_meta
        else:
            _er_free_retezce = None
            _er_retezce_meta = None
            # Mini renta (a další): bez denních řetězců, jen "vše"
            payload_pro["vlna_momentum"] = vlna_momentum_loterie(
                {"vše": cisla_pro_vlnu}, k=pocet, rozsah=rozsah_cislo
            )

            # Sniper: k čísel s nejvyšším skóre vlny (EMA+mom+markov+hazard)
            tab_vlny = (payload_pro["vlna_momentum"].get("vše") or {}).get("tabulka") or []
            payload_pro["sniper"] = {
                "cisla": [x["cislo"] for x in tab_vlny[:pocet]],
                "detail": tab_vlny[:pocet],
                "popis": (f"{pocet} čísel s nejvyšším skóre vlny "
                          "(EMA + momentum + Markov + hazard − penalizace)"),
            }

            # Turnaj strategií T1–T5: vítěz + max 2 sloupce pro tah
            payload_pro["turnaj_strategii"] = {
                "vše": turnaj_strategii_t1_t5(
                    cisla_pro_vlnu, k=pocet, rozsah=rozsah_cislo,
                    min_historie=120, krok=15)
            }

            # Vlastní profil: odchylky přechodů + poziční analýza
            payload_pro["prechody_odchylky"] = prechody_odchylky_rovnomernosti(
                tahy, k=pocet, rozsah=rozsah_cislo)
            payload_pro["pozicni_analyza"] = pozicni_analyza(
                tahy, k=pocet, rozsah=rozsah_cislo)
            payload_pro.pop("historie_10", None)

    cetnost_top = statistiky["statistiky"]["nejcastejsi"]
    cetnost_bottom = statistiky["statistiky"]["nejmene"]
    payload_free = {
        "loteria": konfig["nazev"],
        "cas_vypoctu": cas_ted,
        "celkem_tahu": len(tahy),
        "historie_2": [tvar_historie(t) for t in reversed(tahy[-2:])],
        "top_nejcastejsi": [{"cislo": x["cislo"], "pocet": x["pocet"]} for x in cetnost_top[:5]],
        "nejmene_tazene": [{"cislo": x["cislo"], "pocet": x["pocet"]} for x in cetnost_bottom[:5]],
        "nejdelsi_gapy": [{"cislo": g["cislo"], "mezera": g["mezera"]}
                          for g in statistiky["gapy"]["aktualni_top"][:5]],
    }
    # Kontrola vlastních čísel — veřejná data (poslední tah je veřejný)
    if "kontrola" in payload_pro:
        payload_free["kontrola"] = payload_pro["kontrola"]

    # Extra renta: řetězce pro přepínač i ve FREE (pondělí/čtvrtek/sobota)
    if "_er_free_retezce" in locals() and _er_free_retezce:
        payload_free["retezce_meta"] = _er_retezce_meta
        payload_free["retezce"] = _er_free_retezce

    # Eurojackpot: řetězce pro přepínač (celá historie / úterý / pátek) i ve FREE
    # (ER a MR zůstávají beze změny — jejich payload se nesahá)
    if konfig.get("klic_cisla") == "hlavni_poradi" and pocet == 5:
        DNY_NAZEV = {1: "úterý", 4: "pátek"}
        tahy_dny = {
            "vše": tahy,
            "úterý": [t for t in tahy if _den(t["datum"]) == 1],
            "pátek": [t for t in tahy if _den(t["datum"]) == 4],
        }

        def free_balicek_ej(tahy_r):
            n_r = len(tahy_r)
            cet = Counter(c for t in tahy_r for c in t["cisla"])
            ser = sorted(range(1, 51), key=lambda c: (-cet[c], c))
            posl_v = {}
            for i, t in enumerate(tahy_r):
                for c in t["cisla"]:
                    posl_v[c] = i
            agap = {c: (n_r - 1 - posl_v[c]) if c in posl_v else n_r
                    for c in range(1, 51)}

            # Euro čísla (2 z 12): četnost a aktuální mezera v rámci řetězce
            euro_cet = Counter(e for t in tahy_r for e in (t.get("extra") or []))
            euro_pos = {}
            for i, t in enumerate(tahy_r):
                for e in (t.get("extra") or []):
                    euro_pos[e] = i
            euro_gap = {c: (n_r - 1 - euro_pos[c]) if c in euro_pos else n_r
                        for c in range(1, 13)}
            euro_ser = sorted(range(1, 13), key=lambda c: (-euro_cet[c], c))
            extra_top = [{"cislo": c, "pocet": euro_cet[c], "gap": euro_gap[c]}
                         for c in euro_ser[:2]] if euro_cet else []

            def tvar_free(t):
                return {"datum": t["datum"], "cas": DNY_NAZEV.get(_den(t["datum"]), "tah"),
                        "cisla": t["cisla"], "extra": t["extra"]}

            return {
                "cas_vypoctu": cas_ted,
                "celkem_tahu": n_r,
                "historie_2": [tvar_free(t) for t in reversed(tahy_r[-2:])],
                "top_nejcastejsi": [{"cislo": c, "pocet": cet[c], "gap": agap[c]} for c in ser[:5]],
                "nejmene_tazene": [{"cislo": c, "pocet": cet[c]} for c in ser[-5:][::-1]],
                "nejdelsi_gapy": [{"cislo": c, "mezera": agap[c]}
                                  for c in sorted(range(1, 51), key=lambda x: (-agap[x], x))[:5]],
                "extra_top": extra_top,
            }

        retezce_meta = {
            "vse": len(tahy_dny["vše"]),
            "utery": len(tahy_dny["úterý"]),
            "patek": len(tahy_dny["pátek"]),
        }
        payload_pro["retezce_meta"] = retezce_meta
        payload_free["retezce_meta"] = retezce_meta
        payload_free["retezce"] = {k: free_balicek_ej(v) for k, v in tahy_dny.items()}

    return payload_pro, payload_free


def upload_do_supabase(loterie_id, payload_pro, payload_free):
    """Nahrání PRO + FREE payloadu (selhání PRO neblokuje FREE)."""
    supa_url = os.environ.get("SUPABASE_URL")
    supa_key = os.environ.get("SUPABASE_KEY")
    if not (supa_url and supa_key):
        print(f"  [SKIP] {loterie_id}: SUPABASE_URL/KEY nejsou nastavené — upload přeskočen.")
        return
    from supabase import create_client
    sb = create_client(supa_url, supa_key)

    chyba_pro = None
    try:
        sb.table("predikce").insert({"lottery_id": loterie_id, "data": payload_pro}).execute()
    except Exception as e_pro:
        chyba_pro = e_pro
        print(f"  !! {loterie_id}: chyba PRO uploadu: {e_pro}")
    try:
        sb.table("public_stats").insert({"lottery_id": loterie_id, "data": payload_free}).execute()
    except Exception as e_free:
        print(f"  !! {loterie_id}: chyba FREE uploadu: {e_free}")
    if chyba_pro is None:
        print(f"  [CLOUD] {loterie_id}: data odeslána do Supabase (PRO i FREE).")
    else:
        print(f"  [CLOUD] {loterie_id}: FREE data odeslána; PRO upload selhal (viz výše).")


def main():
    print("=" * 60)
    print("  VÝPOČET KLASICKÝCH LOTERIÍ (EJ / ER / MR)")
    print("=" * 60)
    jen_tyto = sys.argv[1:] if len(sys.argv) > 1 else list(KONFIG_LOTERII)
    for loterie_id in jen_tyto:
        konfig = KONFIG_LOTERII.get(loterie_id)
        if not konfig:
            print(f"Neznámá loterie: {loterie_id} (dostupné: {', '.join(KONFIG_LOTERII)})")
            continue
        print(f"\n[{konfig['zkratka']}] {konfig['nazev']} — {os.path.basename(konfig['soubor'])}")
        try:
            payload_pro, payload_free = sestav_payloady(konfig)
            print(f"  Načteno {payload_pro['celkem_tahu']} tahů "
                  f"({payload_pro['obdobi']['od']} – {payload_pro['obdobi']['do']}).")
            print(f"  chi² = {payload_pro['statistiky']['chi2']['statistika']} "
                  f"(p = {payload_pro['statistiky']['chi2']['p']})")
            print(f"  Konsenzus: {payload_pro['predikce']['konsenzus']['cisla']}")
            upload_do_supabase(loterie_id, payload_pro, payload_free)
        except Exception as e:
            print(f"  !! {konfig['nazev']}: VÝPOČET SELHAL: {e}")
    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
