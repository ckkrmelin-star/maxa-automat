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
from vlna_momentum_modul import vlna_momentum_loterie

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
    payload_pro["vlna_momentum"] = vlna_momentum_loterie(
        {"vše": [t["cisla"] for t in tahy]}, k=pocet, rozsah=rozsah_cislo
    )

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
