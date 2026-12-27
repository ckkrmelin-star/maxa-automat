#!/usr/bin/env python3
"""
Sdílený modul: Turnaj strategií T1–T5 (sloupce čísel + zpětný walk-forward test).

Každá strategie vybírá SLUPEC k ČÍSEL (sázka loterie — Sportka 6, Eurojackpot 5).
Zpětný walk-forward test určí vítěze turnaje. Výstup: max 2 sloupce pro tah —
konsenzus (hlasování strategií) + vítěz turnaje (nejlepší průměr zásahů).

Strategie:
  T1 Strukturovaná   — nejsilnější vazby na čísla posledního tahu (spoluvýskyt + přechody)
  T2 Čistě HOT       — nejčastěji tažená čísla celé historie
  T3 Čistě COLD      — nejdéle nepadlá čísla (nejdelší mezery)
  T4 Hybrid HOT+COLD — polovina HOT + polovina COLD
  T5 Kitchen Sink    — součet pořadí: frekvence + mezera + přechod po posledním tahu

Použití:
    from turnaj_strategii_modul import turnaj_strategii_t1_t5
    turnaj = turnaj_strategii_t1_t5(tahy, k=6, rozsah=49)            # Sportka
    turnaj = turnaj_strategii_t1_t5(tahy, k=5, rozsah=50,            # Eurojackpot
                                    min_historie=120, krok=15)
    turnaj = turnaj_strategii_t1_t5(tahy, k=10, rozsah=80,           # 20 Mega
                                    vylosovano=20, min_historie=120, krok=15)

`tahy` = seznam tahů; každý tah je seznam k čísel (uspořádání libovolné).
"""
from collections import Counter, defaultdict


def turnaj_strategii_t1_t5(tahy, k=6, rozsah=49, min_historie=200, krok=20,
                            vylosovano=None):
    """Turnaj strategií T1–T5 pro JEDNU řadu tahů (chain).
    Vrací dict pro payload: strategie, 2 sloupce, backtest. Při n < 50 vrací None.

    k          = kolik čísel vybírá strategie (velikost sloupce/sázky)
    vylosovano = kolik čísel loterie losuje (default = k; 20 Mega: 20 losuje,
                 10 se sází -> náhodný průměr zásahů = k*vylosovano/rozsah)"""
    n = len(tahy)
    if n < 50:
        return None

    vylosovano = vylosovano or k
    NAHODA = round(k * vylosovano / rozsah, 2)   # teoretický průměr zásahů náhodného sloupce
    pul = k // 2
    NAZVY = {
        "T1": ("Strukturovaná", "Nejsilnější vazby na čísla posledního tahu (spoluvýskyt + přechody)."),
        "T2": ("Čistě HOT", f"{k} nejčastěji tažených čísel celé historie."),
        "T3": ("Čistě COLD", f"{k} nejdéle nepadlých čísel (nejdelší mezery)."),
        "T4": ("Hybrid HOT + COLD", f"{pul} nejčastější + {k - pul} nejdéle nepadlá čísla."),
        "T5": ("Kitchen Sink", "Součet pořadí: frekvence + mezera + přechod po posledním tahu."),
    }

    # --- inkrementální statistiky (walk-forward: predikce tahu i jen z tahů 0..i-1) ---
    freq = Counter()
    last_idx = {}
    cooc = defaultdict(Counter)    # spoluvýskyt (nevázané vazby)
    trans = defaultdict(Counter)   # markov: a (předchozí tah) -> b (aktuální tah)
    posledni = None

    def strategie_volby(videno, posl):
        """Aktuální volby 5 strategií (sestavy uspořádané dle vlastního ranku)."""
        gaps = {c: ((videno - 1 - last_idx[c]) if c in last_idx else videno)
                for c in range(1, rozsah + 1)}
        zdroj = posl or []
        vazba = {c: sum(cooc[a][c] + trans[a][c] for a in zdroj)
                 for c in range(1, rozsah + 1)}
        ser_hot = sorted(range(1, rozsah + 1), key=lambda c: (-freq[c], c))
        ser_cold = sorted(range(1, rozsah + 1), key=lambda c: (-gaps[c], c))
        ser_trans = sorted(range(1, rozsah + 1),
                           key=lambda c: (-sum(trans[a][c] for a in zdroj), c))
        hot_k = ser_hot[:k]
        cold_k = ser_cold[:k]
        hyb = list(dict.fromkeys(hot_k[:pul] + cold_k[:k - pul]))
        for c in hot_k + cold_k:
            if len(hyb) < k and c not in hyb:
                hyb.append(c)
        strukt_k = sorted(range(1, rozsah + 1), key=lambda c: (-vazba[c], c))[:k]
        por_hot = {c: r for r, c in enumerate(ser_hot)}
        por_cold = {c: r for r, c in enumerate(ser_cold)}
        por_trans = {c: r for r, c in enumerate(ser_trans)}
        ks_k = sorted(range(1, rozsah + 1),
                      key=lambda c: (por_hot[c] + por_cold[c] + por_trans[c], c))[:k]
        return {"T1": strukt_k, "T2": hot_k, "T3": cold_k, "T4": hyb, "T5": ks_k}

    # --- zpětný test: v každém checkpointu strategie tipují tah i, poté se tah přičte ---
    zaserahy = {kod: [] for kod in NAZVY}
    for i, draw in enumerate(tahy):
        if i >= min_historie and (i - min_historie) % krok == 0 and posledni is not None:
            volby = strategie_volby(i, posledni)
            aktualni = set(draw)
            for kod, sel in volby.items():
                zaserahy[kod].append(len(aktualni & set(sel)))
        for a in draw:
            freq[a] += 1
            for b in draw:
                if a != b:
                    cooc[a][b] += 1
            if posledni is not None:
                for b in posledni:
                    trans[b][a] += 1
            last_idx[a] = i
        posledni = draw

    # --- aktuální volby (predikce NEJBLIŽŠÍHO tahu řady) ---
    volby_final = strategie_volby(n, posledni)
    prumer = {kod: (round(sum(v) / len(v), 3) if v else None) for kod, v in zaserahy.items()}

    # --- SLUPEC 1: konsenzus (rank-hlasování, váha dle zpětného testu) ---
    vahy = {kod: (prumer[kod] if prumer[kod] is not None else NAHODA) for kod in NAZVY}
    body = Counter()
    for kod, sel in volby_final.items():
        for r, c in enumerate(sel):
            body[c] += vahy[kod] * (k - r)
    konsenzus = sorted(body, key=lambda c: (-body[c], c))[:k]

    # --- SLUPEC 2: vítěz turnaje (odlišný od konsenzu) ---
    vite_kod = max(NAZVY, key=lambda kod: (prumer[kod] if prumer[kod] is not None else -1.0))
    zmena = False
    if sorted(volby_final[vite_kod]) == sorted(konsenzus):
        for kod in sorted(NAZVY, key=lambda kod: -(prumer[kod] if prumer[kod] is not None else -1.0)):
            if sorted(volby_final[kod]) != sorted(konsenzus):
                vite_kod, zmena = kod, True
                break

    zdroj2 = f"{vite_kod} {NAZVY[vite_kod][0]}"
    if prumer[vite_kod] is not None:
        zdroj2 += f" (Ø {prumer[vite_kod]:.2f} zásahu)"
    if zmena:
        zdroj2 += " — odlišný výběr od konsenzu"

    return {
        "strategie": [
            {"kod": kod, "nazev": NAZVY[kod][0], "popis": NAZVY[kod][1],
             "cisla": sorted(volby_final[kod]),
             "prumer": prumer[kod], "checkpointy": len(zaserahy[kod])}
            for kod in NAZVY
        ],
        "sloupce": [
            {"nazev": "Sloupec 1 — Konsenzus turnaje",
             "zdroj": "hlasování 5 strategií (rank × Ø zásahů)",
             "cisla": sorted(konsenzus)},
            {"nazev": "Sloupec 2 — Vítěz turnaje" if not zmena
                      else "Sloupec 2 — Alternativa vítěze",
             "zdroj": zdroj2,
             "cisla": sorted(volby_final[vite_kod])},
        ],
        "backtest": {"checkpointy": len(zaserahy["T1"]), "min_historie": min_historie,
                     "krok": krok, "nahoda": NAHODA},
        "okno": f"{n} tahů",
    }
