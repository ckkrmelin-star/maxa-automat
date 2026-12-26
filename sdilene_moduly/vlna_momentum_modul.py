#!/usr/bin/env python3
"""
SDÍLENÝ MODUL: Vlna & Momentum
==============================
Model přenesený z klientské analytiky Maxy (web), generalizovaný pro
libovolnou loterii s ohledem na její losovací politiku.

Principy:
  * Režimy čísel: ROZJETA VLNA / ZDRAVY NAVRAT / ZMRZLE / UTLUM / NEUTRALNI
  * EMA 150 (vlna), momentum (krátkodobá vs dlouhodobá četnost),
    hazard % (Laplaceova pravděpodobnost zlomu mezery), gapy
  * Práhy režimů jsou NORMALIZOVÁNY na očekávanou četnost (k/rozsah na tah),
    takže model funguje pro loterie od 2× denně (Maxa) po 2× týdně (Eurojackpot)
  * Řady (chains): loterie s více losováními denně/týdně se počítají
    po řadách zvlášť (Maxa: odpoledne/večer, Sportka: 1. tah / 2. tah)

Vstup:  chronologický seznam tahů (list seznamů čísel, nejstarší první)
Výstup: dict pro PRO payload (tabulka režimů, top výběry, sestavy)
"""

# =========================================================================
#  Jádro modelu (jedna řada tahů)
# =========================================================================
def _rezimy_a_skore(draws, k, rozsah):
    """Vlna & Momentum pro jednu řadu tahů. Vrací seznam záznamů pro všechna čísla."""
    n = len(draws)
    if n < 30:
        return []

    # očekávaná četnost na tah a číslo
    p = k / rozsah
    exp_gap = (rozsah - k) / k          # očekávaná mezera mezi zásahy
    vyhlazeni = exp_gap + 1.0           # Laplaceova konstanta (maxa: 8.17)

    alpha = 2.0 / 151.0
    ema150 = [p] * (rozsah + 1)
    posl_idx = [None] * (rozsah + 1)
    gapy_hist = [[] for _ in range(rozsah + 1)]
    prechody = [[0] * (rozsah + 1) for _ in range(rozsah + 1)]

    for idx, tah in enumerate(draws):
        s_tah = set(tah)
        for c in range(1, rozsah + 1):
            hit = c in s_tah
            ema150[c] = alpha * (1.0 if hit else 0.0) + (1.0 - alpha) * ema150[c]
            if hit:
                if posl_idx[c] is not None:
                    gapy_hist[c].append(idx - posl_idx[c] - 1)
                posl_idx[c] = idx
        if idx > 0:
            for a in draws[idx - 1]:
                for b in tah:
                    prechody[a][b] += 1

    w20 = draws[-20:]
    w50 = draws[-50:]
    w100 = draws[-100:]
    w500 = draws[-500:]
    posledni = draws[-1]

    # normalizované prahy (násobky očekávané četnosti – kalibrováno na Maxu)
    exp100 = 100 * p
    exp500 = 500 * p
    exp20 = 20 * p

    vysledky = []
    for c in range(1, rozsah + 1):
        c20 = sum(1 for t in w20 if c in t)
        c50 = sum(1 for t in w50 if c in t)
        c100 = sum(1 for t in w100 if c in t)
        c500 = sum(1 for t in w500 if c in t)
        c_all = sum(1 for t in draws if c in t)

        gap = (n - 1 - posl_idx[c]) if posl_idx[c] is not None else n
        gh = gapy_hist[c]
        avg_gap = round(sum(gh) / len(gh), 2) if gh else round(exp_gap, 2)
        max_gap = max(gh) if gh else gap
        dosazeno = sum(1 for g in gh if g >= gap)
        padlo_hned = sum(1 for g in gh if g == gap)
        hazard = round(((padlo_hned + 1.0) / (dosazeno + vyhlazeni)) * 100.0, 2)
        gap_ratio = round(gap / max(0.1, avg_gap), 2)

        mom = round(((c20 / max(1, len(w20))) - (c500 / max(1, len(w500)))) * 100.0, 2)
        ema_pct = round(ema150[c] * 100.0, 2)

        mkv = sum(prechody[a][c] for a in posledni)

        # --- režimy (prahy násobeny očekávanou četností) ---
        rezim = "NEUTRALNI"
        if c100 >= 1.23 * exp100 and c20 >= max(3, 1.2 * exp20) and gap <= 4:
            rezim = "ROZJETA VLNA"
        elif (c100 >= 1.06 * exp100 or ema_pct >= 1.06 * p * 100 or c500 >= 1.11 * exp500) \
                and c20 >= max(2, 0.8 * exp20) and 3 <= gap <= 9:
            rezim = "ZDRAVY NAVRAT"
        elif c20 == 0 and gap >= 2.5 * exp_gap:
            rezim = "ZMRZLE"
        elif mom < -3.0 or gap >= 1.67 * exp_gap:
            rezim = "UTLUM"

        gap_bonus = 2.0 if 0.5 <= gap_ratio <= 1.4 else (-1.5 if gap_ratio > 2.5 else 0.0)
        skore = (ema_pct * 2.1 + mom * 0.40 + (mkv / max(1, n)) * 170.0
                 + hazard * 0.25 + gap_bonus)
        if "ZMRZLE" in rezim:
            skore -= 7.5
        elif "UTLUM" in rezim:
            skore -= 2.5

        vysledky.append({
            "cislo": c, "rezim": rezim,
            "ema": ema_pct, "mom": mom, "hazard": hazard,
            "gap": gap, "avg_gap": avg_gap, "max_gap": max_gap,
            "c20": c20, "c50": c50, "c100": c100, "c500": c500,
            "mkv": mkv, "skore": round(skore, 2),
        })
    return vysledky


def vlna_momentum_riad(draws, k, rozsah):
    """Kompletní analýza jedné řady -> dict pro payload."""
    data = _rezimy_a_skore(draws, k, rozsah)
    if not data:
        return None

    serazene = sorted(data, key=lambda x: -x["skore"])
    aktivni = [x for x in serazene if x["rezim"] != "ZMRZLE"]

    return {
        # tabulka všech čísel (seřazeno podle skóre vlny)
        "tabulka": serazene,
        # top výběry
        "top_vlna": [x["cislo"] for x in aktivni[:8]],
        "rozjeta_vlna": [x["cislo"] for x in data if x["rezim"] == "ROZJETA VLNA"],
        "zdravy_navrat": [x["cislo"] for x in data if x["rezim"] == "ZDRAVY NAVRAT"],
        "zmrzla": [x["cislo"] for x in data if x["rezim"] == "ZMRZLE"],
        "hazard_top": [x["cislo"] for x in sorted(data, key=lambda x: -x["hazard"])[:6]],
        "momentum_top": [x["cislo"] for x in sorted(data, key=lambda x: -x["mom"])[:6]],
        # sestavy dle vlny (A-F styl jako na Maxa webu)
        "sestavy": {
            "troj_1": sorted(x["cislo"] for x in aktivni[:3]),
            "troj_2": sorted(x["cislo"] for x in aktivni[3:6]),
            "dvoj_1": sorted(x["cislo"] for x in aktivni[:2]),
            "dvoj_2": sorted(x["cislo"] for x in aktivni[2:4]),
            "sola": [x["cislo"] for x in aktivni[:4]],
        },
    }


# =========================================================================
#  Rozhraní pro loterie (řady dle losovací politiky)
# =========================================================================
def vlna_momentum_loterie(chains, k, rozsah):
    """
    chains: OrderedDict/dict {název řady: seznam tahů}
            (Maxa: odpoledne/večer, Sportka: 1. tah/2. tah, ostatní: {"vše": tahy})
    Vrací dict {název řady: analýza} pro PRO payload.
    """
    vystup = {}
    for nazev, tahy in chains.items():
        analyza = vlna_momentum_riad(tahy, k, rozsah)
        if analyza:
            vystup[nazev] = analyza
    return vystup
