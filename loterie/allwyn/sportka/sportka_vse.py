import json, math, os, sys, webbrowser
# VERZE: 4 — Turnaj strategií T1–T5: sloupce 6 čísel + walk-forward test + max 2 sloupce/tah
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SDILENE_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "..", "..", "sdilene_moduly"))
if SDILENE_DIR not in sys.path:
    sys.path.insert(0, SDILENE_DIR)
from vlna_momentum_modul import vlna_momentum_riad

ARCHIV_FILE = os.path.join(BASE_DIR, "sportka_archiv.json")
OUT_JSON = os.path.join(BASE_DIR, "sportka_vysledky.json")
OUT_HTML = os.path.join(BASE_DIR, "sportka_report.html")

def rozbor_posledniho_tahu(tahy_cisla, tahy_datum, k=6, rozsah=49):
    """Rozbor POSLEDNÍHO tahu jedné řady: každé vylosované číslo ->
    pořadí frekvence, gap před tahem, nejsilnější přechod (obecný i do příštího
    tahu stejné řady). Vrací dict pro payload."""
    if not tahy_cisla:
        return None
    n = len(tahy_cisla)
    posledni = tahy_cisla[-1]

    freq = Counter(x for t in tahy_cisla for x in t)
    serazene = sorted(range(1, rozsah + 1), key=lambda c: (-freq[c], c))
    rank = {c: i + 1 for i, c in enumerate(serazene)}

    # gap před tahem pro čísla posledního tahu
    last_idx = {}
    for i, t in enumerate(tahy_cisla):
        for x in t:
            last_idx[x] = i

    # přechody: obecné (další tah řady) a "pristi stejny tah" = v řadě je to
    # přímo následující tah -> počítáme a->b pro sousední tahy
    trans = defaultdict(Counter)
    for i in range(n - 1):
        for a in tahy_cisla[i]:
            for b in tahy_cisla[i + 1]:
                trans[a][b] += 1

    # Poissonův test: číslo a -> b, kolikrát vs očekávání
    n_opp = Counter()
    for t in tahy_cisla:
        for x in t:
            n_opp[x] += 1
    lam = n / (rozsah / k)  # očekávaný počet přechodů na pár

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

    detail = []
    for c in posledni:
        gap_pred = (n - 2 - last_idx[c]) if c in last_idx and last_idx[c] < n - 1 else None
        # gap před posledním tahem = pozice předtím
        predchozi_idx = None
        for i in range(n - 1):
            if c in tahy_cisla[i]:
                predchozi_idx = i
        gap_pred = (n - 2 - predchozi_idx) if predchozi_idx is not None else None

        top_prechod = trans[c].most_common(1)
        prechod = None
        if top_prechod:
            m, cnt = top_prechod[0]
            p = poisson_p(cnt, lam * (freq[c] / max(1, n)) * rozsah / 6.0)
            prechod = {"na": m, "pocet": cnt, "p": round(p, 4)}

        detail.append({
            "cislo": c,
            "poradi_freq": rank.get(c, "-"),
            "celkem_padlo": freq[c],
            "gap_pred_tahem": gap_pred,
            "nejsilnejsi_prechod": prechod,
        })

    return {
        "datum": tahy_datum[-1] if tahy_datum else None,
        "cisla": sorted(posledni),
        "detail": detail,
    }


def konzensus_10_metod(tahy, k=6, rozsah=49):
    """Křížový konsenzus 10 analytických metod pro JEDNU řadu tahů (chain).
    Analýza: celá historie + okno posledních 100 losování.
    Vrací dict pro payload (metody, top10 s podporou, sloupec 6)."""
    n = len(tahy)
    if n < 50:
        return None

    w100 = tahy[-100:]
    posledni = tahy[-1]

    # --- příprava statistik ---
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
    trans = defaultdict(Counter)   # markov: a -> b
    cooc = defaultdict(Counter)     # spoluvýskyt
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

    # --- 10 analytických metod (každá volí top 8 čísel) ---
    sedm = lambda c: (c - 1) // 7
    sedm100 = Counter(sedm(x) for t in w100 for x in t)
    hoke_bloky = {b for b, _ in sedm100.most_common(3)}
    pozice100 = [Counter() for _ in range(k)]
    for t in w100:
        for p, x in enumerate(sorted(t)):
            pozice100[p][x] += 1
    mod100 = Counter(x % 10 for t in w100 for x in t)

    metody = [
        ("Frekvence – celá historie", "nejčastější čísla za celou historii řady",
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
        ("Sedminy – horké bloky", "čísla z 3 nejhorkějších bloků 7×7 (okno 100)",
         sorted((c for c in range(1, rozsah + 1) if sedm(c) in hoke_bloky),
                key=lambda c: (-freq100[c], c))),
        ("Poziční četnost", "nejčastější čísla na seřazených pozicích 1–6 (okno 100)",
         sorted((c for p in range(k) for c, _ in pozice100[p].most_common(3)),
                key=lambda c: (-freq100[c], c))),
        ("Koncové číslice", "čísla s horkými koncovkami mod 10 (okno 100)",
         sorted(range(1, rozsah + 1), key=lambda c: (-mod100[c % 10], -freq100[c], c))),
        ("Hazard zlomu mezery", "pravděpodobnost, že číslo právě ukončí gap",
         sorted(range(1, rozsah + 1), key=lambda c: (-hazard(c), -freq100[c], c))),
    ]

    # --- křížové hlasování (rank-vážené) ---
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
        "sloupec6": [x["cislo"] for x in top10[:6]],
        "okno": f"posledních {len(w100)} losování + celá historie ({n} tahů)",
    }


def turnaj_strategii_t1_t5(tahy, k=6, rozsah=49, min_historie=200, krok=20):
    """Turnaj strategií T1–T5 pro JEDNU řadu tahů (chain).
    Každá strategie vybírá SLUPEC 6 ČÍSEL (sázka Sportky, bez rozkladu
    do skupin). Zpětný walk-forward test určí vítěze turnaje.
    Výstup: max 2 sloupce pro tah — konsenzus (hlasování strategií)
    + vítěz turnaje (nejlepší průměr zásahů)."""
    n = len(tahy)
    if n < 50:
        return None

    NAHODA = round(k * k / rozsah, 2)   # teoretický průměr zásahů náhodného sloupce
    NAZVY = {
        "T1": ("Strukturovaná", "Nejsilnější vazby na čísla posledního tahu (spoluvýskyt + přechody)."),
        "T2": ("Čistě HOT", "6 nejčastěji tažených čísel celé historie."),
        "T3": ("Čistě COLD", "6 nejdéle nepadlých čísel (nejdelší mezery)."),
        "T4": ("Hybrid HOT + COLD", "3 nejčastější + 3 nejdéle nepadlá čísla."),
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
        hot6 = ser_hot[:k]
        cold6 = ser_cold[:k]
        hyb = list(dict.fromkeys(hot6[:3] + cold6[:3]))
        for c in hot6 + cold6:
            if len(hyb) < k and c not in hyb:
                hyb.append(c)
        strukt6 = sorted(range(1, rozsah + 1), key=lambda c: (-vazba[c], c))[:k]
        por_hot = {c: r for r, c in enumerate(ser_hot)}
        por_cold = {c: r for r, c in enumerate(ser_cold)}
        por_trans = {c: r for r, c in enumerate(ser_trans)}
        ks6 = sorted(range(1, rozsah + 1),
                     key=lambda c: (por_hot[c] + por_cold[c] + por_trans[c], c))[:k]
        return {"T1": strukt6, "T2": hot6, "T3": cold6, "T4": hyb, "T5": ks6}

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
        "okno": f"{n} tahů řady",
    }


def chi2_test(counts, exp):
    chi2 = sum(((c - exp) ** 2) / exp for c in counts)
    df = len(counts) - 1
    z = ((chi2 / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
    p = 0.5 * math.erfc(z / math.sqrt(2))
    return round(chi2, 2), round(max(0.0, min(1.0, p)), 4)

def poisson_p(obs, lam):
    if lam <= 0 or obs <= 0:
        return 1.0
    term = math.exp(-lam)
    cdf = term
    for k in range(1, obs):
        term *= lam / k
        cdf += term
    return round(max(0.0, min(1.0, 1.0 - cdf)), 4)

def bh_corr(p_vals):
    m = len(p_vals)
    idx = sorted(enumerate(p_vals), key=lambda x: x[1])
    q = [1.0] * m
    prev = 1.0
    for r_i in range(m - 1, -1, -1):
        oi, pv = idx[r_i]
        val = min(prev, (pv * m) / (r_i + 1))
        q[oi] = round(min(1.0, val), 4)
        prev = val
    return q

def load_sportka():
    with open(ARCHIV_FILE, "r", encoding="utf-8") as f:
        raw = json.load(f)
    tahy, dod = [], []
    for item in raw:
        for key_p, key_d, label in [("tah_1_poradi", "tah_1_dodatkove", "1. tah"), ("tah_2_poradi", "tah_2_dodatkove", "2. tah")]:
            seq = item.get(key_p) or []
            d_val = item.get(key_d)
            if len(seq) == 6:
                tahy.append({
                    "datum": item.get("datum"),
                    "cas": label,
                    "cisla": sorted(int(x) for x in seq),
                    "poradi": [int(x) for x in seq],
                    "dod": int(d_val) if d_val is not None else None,
                })
                if d_val is not None:
                    dod.append(int(d_val))
    return tahy, dod

def run_advanced_sportka(tahy, warmup=1000):
    n = len(tahy)
    freq = [0] * 50
    last_s = [-1] * 50
    co_mat = [[0] * 50 for _ in range(50)]
    tr_all = [[0] * 50 for _ in range(50)]
    tr_cas = {"1. tah": [[0] * 50 for _ in range(50)], "2. tah": [[0] * 50 for _ in range(50)]}
    last_cas = {"1. tah": -1, "2. tah": -1}
    ema50 = [6 / 49.0] * 50
    ema150 = [6 / 49.0] * 50
    ema1000 = [6 / 49.0] * 50
    a50, a150, a1000 = 2 / 51.0, 2 / 151.0, 2 / 1001.0

    # ML vahy (7 priznaku)
    w = [-1.96, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    sigm = lambda z: 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, z))))

    metody = [
        ("M01", "Ciste HOT (cela historie)"), ("M02", "HOT okno 100"), ("M03", "Ciste COLD (gapy)"),
        ("M04", "Strukturovana (vazby)"), ("M05", "Markov 1. radu (primy)"), ("M06", "Spolecne vyskyty"),
        ("M07", "Vazeny konsenzus"), ("M08", "Strukturalni mix"), ("M09", "Prunik HOT a Spolecne"),
        ("M10", "Monte Carlo stabilita"), ("M11", "Delta system (~7)"), ("M12", "Sekcni rotace (Sedminy)"),
        ("M13", "Inverzni regrese"), ("M14", "Pozicni filtr"), ("M15", "EMA kratka (N=50)"),
        ("M16", "EMA stredni (N=150)"), ("M17", "EMA dlouha (N=1000)"), ("M18", "EMA celohistoricka"),
        ("M19", "Stejny tah (1. / 2. tah)"), ("M20", "Asociacni Lift"), ("M21", "Maticova podobnost"),
        ("M22", "Gradientni skore"), ("M23", "Bayes + EMA150"), ("M24", "EMA Momentum"),
        ("M25", "Vazeny EMA profil"), ("M26", "Sedminy primy prechod"), ("M27", "Sedminy stejny tah"),
        ("M28", "Sedminy regrese"), ("M29", "Teplotni segmenty"), ("M30", "Koncove cislice Mod 10"),
    ]
    wf = {m[0]: {"trefy": 0, "tahy": 0, "ge3": 0, "ge4": 0} for m in metody}
    ml_hits, ml_tests = 0, 0

    def get_picks(t, ref_t, ref_cas, cil_cas):
        r = {}
        r["M01"] = sorted(range(1, 50), key=lambda c: (-freq[c], c))[:6]
        f100 = Counter(x for d in tahy[max(0, t - 99):t + 1] for x in d["cisla"])
        r["M02"] = sorted(range(1, 50), key=lambda c: (-f100[c], -freq[c], c))[:6]
        r["M03"] = sorted(range(1, 50), key=lambda c: (last_s[c], c))[:6]
        r["M04"] = sorted(range(1, 50), key=lambda c: (-sum(co_mat[c]), c))[:6]
        r["M05"] = sorted(range(1, 50), key=lambda c: (-sum(tr_all[a][c] for a in ref_t), c))[:6]
        r["M06"] = sorted(range(1, 50), key=lambda c: (-sum(co_mat[a][c] for a in ref_t if a != c), c))[:6]
        r["M15"] = sorted(range(1, 50), key=lambda c: (-ema50[c], c))[:6]
        r["M16"] = sorted(range(1, 50), key=lambda c: (-ema150[c], c))[:6]
        r["M17"] = sorted(range(1, 50), key=lambda c: (-ema1000[c], c))[:6]
        r["M18"] = sorted(range(1, 50), key=lambda c: (-(0.5 * ema1000[c] + 0.5 * (freq[c] / max(1, t + 1))), c))[:6]
        mc = tr_cas.get(cil_cas, tr_all)
        r["M19"] = sorted(range(1, 50), key=lambda c: (-sum(mc[a][c] for a in ref_cas), c))[:6]
        f80 = Counter(x for d in tahy[max(0, t - 79):t + 1] for x in d["cisla"])
        r["M13"] = sorted(range(1, 50), key=lambda c: (-(freq[c] / max(1, t + 1)) + (f80[c] / 80.0) * 1.5, c))[:6]
        r["M20"] = sorted(range(1, 50), key=lambda c: (-(sum(co_mat[a][c] for a in ref_t if a != c) / max(1, freq[c])), c))[:6]
        r["M23"] = sorted(range(1, 50), key=lambda c: (-((freq[c] + 150 * ema150[c]) / (t + 151)), c))[:6]
        r["M24"] = sorted(range(1, 50), key=lambda c: (-(ema50[c] - ema1000[c]), c))[:6]
        r["M25"] = sorted(range(1, 50), key=lambda c: (-(0.4 * (freq[c] / max(1, t + 1)) + 0.35 * ema1000[c] + 0.25 * ema50[c]), c))[:6]
        r["M10"] = r["M17"]
        r["M11"] = sorted(range(1, 50), key=lambda c: (-sum(1 for a in ref_t if abs(a - c) in (6, 7, 8)), -ema150[c], c))[:6]
        r["M12"] = [sorted([s * 7 + i + 1 for i in range(7)], key=lambda c: -ema150[c])[0] for s in range(6)]
        r["M14"] = sorted(range(1, 50), key=lambda c: (min(abs(c - p) for p in [7, 14, 21, 29, 36, 43]), -freq[c], c))[:6]
        r["M21"] = sorted(range(1, 50), key=lambda c: (-sum(co_mat[a][c] for a in ref_t) / math.sqrt(max(1, freq[c])), c))[:6]
        r["M22"] = sorted(range(1, 50), key=lambda c: (-(ema50[c] * 10 + ema150[c] * 10 + (t - last_s[c]) * 0.02), c))[:6]
        r["M26"] = r["M12"]
        r["M27"] = r["M19"]
        r["M28"] = r["M13"]
        r["M29"] = list(dict.fromkeys(r["M15"][:2] + r["M01"][:2] + r["M03"][:2] + r["M16"][:2]))[:6]
        mod_f = Counter(x % 10 for d in tahy[max(0, t - 79):t + 1] for x in d["cisla"])
        r["M30"] = sorted(range(1, 50), key=lambda c: (-mod_f[c % 10], -ema150[c], c))[:6]
        r["M08"] = list(dict.fromkeys(r["M01"][:2] + r["M05"][:2] + r["M03"][:2]))[:6]
        r["M09"] = list(dict.fromkeys([c for c in r["M01"][:15] if c in r["M06"][:15]] + r["M01"]))[:6]
        body = Counter()
        for lst in r.values():
            for i_p, c in enumerate(lst):
                body[c] += 6 - i_p
        r["M07"] = [c for c, _ in body.most_common(6)]
        return r

    for t in range(n - 1):
        tah = tahy[t]["cisla"]
        cas = tahy[t]["cas"]
        s_t = set(tah)
        for c in tah:
            freq[c] += 1
            last_s[c] = t
        for c in range(1, 50):
            x = 1.0 if c in s_t else 0.0
            ema50[c] = a50 * x + (1 - a50) * ema50[c]
            ema150[c] = a150 * x + (1 - a150) * ema150[c]
            ema1000[c] = a1000 * x + (1 - a1000) * ema1000[c]
        for i in range(6):
            for j in range(i + 1, 6):
                co_mat[tah[i]][tah[j]] += 1
                co_mat[tah[j]][tah[i]] += 1
        if t >= 1:
            for a in tahy[t - 1]["cisla"]:
                for b in tah:
                    tr_all[a][b] += 1
        if last_cas[cas] >= 0:
            for a in tahy[last_cas[cas]]["cisla"]:
                for b in tah:
                    tr_cas[cas][a][b] += 1
        last_cas[cas] = t

        if t >= warmup:
            dalsi = set(tahy[t + 1]["cisla"])
            cil = tahy[t + 1]["cas"]
            ref_c = tahy[last_cas[cil]]["cisla"] if last_cas[cil] >= 0 else tah
            # ML online krok
            lr = 0.015 / (1.0 + t / 15000.0)
            probs = {}
            for c in range(1, 50):
                fx = [1.0, (ema50[c] - 6/49)*10, (ema1000[c] - 6/49)*20, min(40, t - last_s[c])/20 - 0.4,
                      sum(tr_all[a][c] for a in tah)/max(1, t)*5, sum(tr_cas[cil][a][c] for a in ref_c)/max(1, t)*10, 0.0, 0.2]
                ph = sigm(sum(wi * xi for wi, xi in zip(w, fx)))
                probs[c] = ph
                err = (1.0 if c in dalsi else 0.0) - ph
                w[0] += lr * err
                for j in range(1, 8):
                    w[j] += lr * (err * fx[j] - 0.0025 * w[j])
            top6_ml = sorted(range(1, 50), key=lambda c: (-probs[c], c))[:6]
            ml_hits += len(set(top6_ml) & dalsi)
            ml_tests += 1

            if t % 2 == 0:
                kand = get_picks(t, tah, ref_c, cil)
                for mk, lst in kand.items():
                    tr = len(set(lst) & dalsi)
                    wf[mk]["trefy"] += tr
                    wf[mk]["tahy"] += 1
                    if tr >= 3: wf[mk]["ge3"] += 1
                    if tr >= 4: wf[mk]["ge4"] += 1

    # Aktualizace o posledni tah + finalni tipy
    posl = tahy[-1]["cisla"]
    for c in posl:
        freq[c] += 1
        last_s[c] = n - 1
    posl_t1 = next((d["cisla"] for d in reversed(tahy) if d["cas"] == "1. tah"), posl)
    posl_t2 = next((d["cisla"] for d in reversed(tahy) if d["cas"] == "2. tah"), posl)

    akt_t1 = get_picks(n - 1, posl_t2, posl_t1, "1. tah")
    akt_t2 = get_picks(n - 1, posl_t1, posl_t2, "2. tah")

    # ML zebricek pro 1. a 2. tah
    def ml_rank(ref_p, ref_c, cil):
        out = []
        for c in range(1, 50):
            fx = [1.0, (ema50[c] - 6/49)*10, (ema1000[c] - 6/49)*20, min(40, (n-1) - last_s[c])/20 - 0.4,
                  sum(tr_all[a][c] for a in ref_p)/n*5, sum(tr_cas[cil][a][c] for a in ref_c)/n*10, 0.0, 0.2]
            out.append((round(sigm(sum(wi * xi for wi, xi in zip(w, fx))) * 100, 2), c))
        out.sort(reverse=True)
        return out

    ml_1 = ml_rank(posl_t2, posl_t1, "1. tah")
    ml_2 = ml_rank(posl_t1, posl_t2, "2. tah")

    # FFT spektralni cykly (poslednich 256 tahu)
    okno_f = tahy[-256:]
    fft_list = []
    for c in range(1, 50):
        sig = [1.0 if c in d["cisla"] else 0.0 for d in okno_f]
        ms = sum(sig) / len(sig)
        sc = [x - ms for x in sig]
        tp = sum(x * x for x in sc) or 1.0
        bp, bper = 0.0, 0.0
        for k in range(3, len(sc) // 4):
            ang = 2.0 * math.pi * k / len(sc)
            re = sum(sc[i] * math.cos(ang * i) for i in range(len(sc)))
            im = sum(sc[i] * math.sin(ang * i) for i in range(len(sc)))
            pw = (re * re + im * im) / (len(sc) * tp)
            if pw > bp:
                bp, bper = pw, round(len(sc) / k, 1)
        fft_list.append({"cislo": c, "perioda": bper, "sila_pct": round(bp * 100, 1), "gap": (n - 1) - last_s[c]})
    fft_list.sort(key=lambda x: (-x["sila_pct"], x["cislo"]))

    zebricek = []
    for kod, nazev in metody:
        st = wf[kod]
        prum = st["trefy"] / max(1, st["tahy"])
        zebricek.append({
            "kod": kod, "nazev": nazev, "prumer": round(prum, 4),
            "rozdil": round(prum - 0.7347, 4), "ge3": st["ge3"], "ge4": st["ge4"],
            "sloupec_t1": sorted(akt_t1[kod]), "sloupec_t2": sorted(akt_t2[kod]),
        })
    zebricek.sort(key=lambda x: (-x["prumer"], x["kod"]))

    # Krizovy konsenzus 10 metod pro 1. tah a 2. tah
    def konsenzus(akt_map, ml_list):
        body = Counter()
        zdroje = defaultdict(list)
        for p_i, (_, c) in enumerate(ml_list[:8]):
            body[c] += 3.0 - p_i * 0.2
            zdroje[c].append("ML Regrese")
        for f_i, item in enumerate(fft_list[:6]):
            body[item["cislo"]] += 2.0 - f_i * 0.15
            zdroje[item["cislo"]].append("FFT Cyklus")
        for mk, lbl in [("M05", "Markov"), ("M19", "Stejny tah"), ("M16", "EMA 150"), ("M03", "Gap tlak"), ("M13", "Regrese"), ("M01", "HOT")]:
            for idx_c, c in enumerate(akt_map[mk]):
                body[c] += 2.2 - idx_c * 0.15
                zdroje[c].append(lbl)
        top10 = [{"cislo": c, "body": round(sc, 1), "sekce": zdroje[c], "gap": (n - 1) - last_s[c]} for c, sc in body.most_common(10)]
        b8 = sorted(x["cislo"] for x in top10[:8])
        sys8 = [
            sorted([b8[0], b8[1], b8[2], b8[3], b8[4], b8[5]]),
            sorted([b8[0], b8[1], b8[2], b8[3], b8[6], b8[7]]),
            sorted([b8[0], b8[1], b8[4], b8[5], b8[6], b8[7]]),
            sorted([b8[2], b8[3], b8[4], b8[5], b8[6], b8[7]]),
        ]
        return {"top10": top10, "sloupec6": sorted(x["cislo"] for x in top10[:6]), "system8": sys8}

    return {
        "ml_prumer": round(ml_hits / max(1, ml_tests), 4),
        "ml_t1": ml_1[:10], "ml_t2": ml_2[:10],
        "fft_top": fft_list[:8],
        "zebricek_30": zebricek,
        "konsenzus_t1": konsenzus(akt_t1, ml_1),
        "konsenzus_t2": konsenzus(akt_t2, ml_2),
        "gapy": sorted([{"cislo": c, "gap": (n - 1) - last_s[c]} for c in range(1, 50)], key=lambda x: -x["gap"]),
        "freq": freq,
    }

def build_html_and_save(tahy, dod, adv):
    n = len(tahy)
    chi2_s, chi2_p = chi2_test([adv["freq"][c] for c in range(1, 50)], (n * 6) / 49.0)
    cas_ted = datetime.now().strftime("%d.%m.%Y %H:%M")

    balls = lambda lst: "".join(f"<span class='b'>{x}</span>" for x in lst)
    tag = lambda t, b, c="": f"<{t}{' class='+repr(c) if c else ''}>{b}</{t}>"

    k1, k2 = adv["konsenzus_t1"], adv["konsenzus_t2"]
    sys1_html = "".join(f"<div>Sl.{i+1}: {balls(s)} (soucet {sum(s)})</div>" for i, s in enumerate(k1["system8"]))
    sys2_html = "".join(f"<div>Sl.{i+1}: {balls(s)} (soucet {sum(s)})</div>" for i, s in enumerate(k2["system8"]))

    k1_rows = "".join(tag("tr", tag("td", f"{i+1}.") + tag("td", balls([x["cislo"]])) + tag("td", f"{x['body']} b.") + tag("td", f"{x['gap']} tahu") + tag("td", ", ".join(x["sekce"]))) for i, x in enumerate(k1["top10"]))
    k2_rows = "".join(tag("tr", tag("td", f"{i+1}.") + tag("td", balls([x["cislo"]])) + tag("td", f"{x['body']} b.") + tag("td", f"{x['gap']} tahu") + tag("td", ", ".join(x["sekce"]))) for i, x in enumerate(k2["top10"]))

    z_rows = "".join(
        tag("tr", tag("td", f"{i+1}.") + tag("td", f"<b>{m['kod']}</b>") + tag("td", m["nazev"]) +
            tag("td", f"<b>{m['prumer']:.4f}</b> ({m['rozdil']:+.4f})") + tag("td", f"{m['ge3']}x / {m['ge4']}x") +
            tag("td", balls(m["sloupec_t1"])) + tag("td", balls(m["sloupec_t2"])))
        for i, m in enumerate(adv["zebricek_30"])
    )

    ml_rows = "".join(
        tag("tr", tag("td", f"{i+1}.") + tag("td", balls([adv["ml_t1"][i][1]])) + tag("td", f"{adv['ml_t1'][i][0]} %") +
            tag("td", balls([adv["ml_t2"][i][1]])) + tag("td", f"{adv['ml_t2'][i][0]} %"))
        for i in range(10)
    )
    fft_rows = "".join(tag("tr", tag("td", balls([f["cislo"]])) + tag("td", f"~{f['perioda']} tahu") + tag("td", f"{f['sila_pct']} %") + tag("td", f"{f['gap']} tahu")) for f in adv["fft_top"])

    poz_rows = list()
    for pos in range(6):
        c_s = Counter(t["cisla"][pos] for t in tahy).most_common(3)
        c_r = Counter(t["poradi"][pos] for t in tahy).most_common(3)
        s_txt = " ".join(f"{balls([x])} <b>{c}x</b>" for x, c in c_s)
        r_txt = " ".join(f"{balls([x])} <b>{c}x</b>" for x, c in c_r)
        poz_rows.append(tag("tr", tag("td", f"<b>{pos+1}. pozice</b>") + tag("td", s_txt) + tag("td", r_txt)))

    dod_c = Counter(dod).most_common(8)
    dod_txt = " ".join(f"{balls([x])} <b>{c}x</b>" for x, c in dod_c)
    hist_rows = "".join(tag("tr", tag("td", h["datum"]) + tag("td", f"<b>{h['cas']}</b>") + tag("td", f"{balls(h['cisla'])} +{h['dod']}") + tag("td", " -> ".join(str(x) for x in h["poradi"]))) for h in reversed(tahy[-6:]))

    css = (
        "body{font-family:Segoe UI,sans-serif;background:#0f172a;color:#f8fafc;margin:0;padding:24px}"
        ".w{max-width:1300px;margin:0 auto}h1{color:#38bdf8;margin:0 0 6px}h2{color:#e2e8f0;border-bottom:1px solid #334155;padding-bottom:6px}"
        ".c{background:#1e293b;border:1px solid #334155;border-radius:12px;padding:18px;margin-bottom:18px}"
        ".g{display:grid;grid-template-columns:1fr 1fr;gap:18px}"
        ".b{display:inline-flex;align-items:center;justify-content:center;width:27px;height:27px;border-radius:50%;background:#0284c7;color:#fff;font-weight:700;margin-right:3px;font-size:.82rem}"
        "table{width:100%;border-collapse:collapse;font-size:.86rem}th,td{text-align:left;padding:7px 5px;border-bottom:1px solid #334155}th{color:#94a3b8}"
    )

    body_html = (
        tag("h1", "Sportka - Kompletni Analyticky a Tiketovy Report")
        + tag("p", f"Aktualizovano: {cas_ted} | Tahu: <b>{n}</b> | chi2 = {chi2_s} (p = {chi2_p}) | ML prumer: <b>{adv['ml_prumer']}</b> | Vitez M01-M30: <b>{adv['zebricek_30'][0]['kod']}</b>")
        + tag("div", tag("div", tag("h2", "1A. Krizovy konsenzus pro pristi 1. TAH") + tag("p", f"<b>Hlavni sloupec:</b> {balls(k1['sloupec6'])}") + tag("div", f"<b>Rozpis 8 cisel (4 sloupce):</b>{sys1_html}") + tag("table", tag("thead", tag("tr", "<th>#</th><th>Cislo</th><th>Body</th><th>Gap</th><th>Opora</th>")) + tag("tbody", k1_rows)), "c")
            + tag("div", tag("h2", "1B. Krizovy konsenzus pro pristi 2. TAH") + tag("p", f"<b>Hlavni sloupec:</b> {balls(k2['sloupec6'])}") + tag("div", f"<b>Rozpis 8 cisel (4 sloupce):</b>{sys2_html}") + tag("table", tag("thead", tag("tr", "<th>#</th><th>Cislo</th><th>Body</th><th>Gap</th><th>Opora</th>")) + tag("tbody", k2_rows)), "c"), "g")
        + tag("div", tag("h2", "2. Celkovy zebricek 30 teorii Sportky (M01-M30) s konkretnimi sloupci pro 1. i 2. tah") + tag("table", tag("thead", tag("tr", "<th>#</th><th>Kod</th><th>Teorie</th><th>Prumer tref</th><th>3+ / 4+</th><th>Sloupec 1. tah</th><th>Sloupec 2. tah</th>")) + tag("tbody", z_rows)), "c")
        + tag("div", tag("div", tag("h2", "3A. ML Logisticka regrese (Top 10 pro 1. tah a 2. tah)") + tag("table", tag("thead", tag("tr", "<th>#</th><th>1. tah</th><th>Odhad</th><th>2. tah</th><th>Odhad</th>")) + tag("tbody", ml_rows)), "c")
            + tag("div", tag("h2", "3B. FFT Spektralni cykly & Dodatkova cisla") + tag("table", tag("thead", tag("tr", "<th>Cislo</th><th>Perioda</th><th>Sila vlny</th><th>Gap</th>")) + tag("tbody", fft_rows)) + tag("p", f"<b>Nejcastejsi dodatkova:</b> {dod_txt}"), "c"), "g")
        + tag("div", tag("h2", "4. Pozicni analyza (serazene pozice 1-6 vs. poradi tazeni micku z osudi)") + tag("table", tag("thead", tag("tr", "<th>Pozice</th><th>Serazena pozice (1-49)</th><th>Poradi tazeni micku</th>")) + tag("tbody", "".join(poz_rows))), "c")
        + tag("div", tag("h2", "5. Poslednich 6 tahu Sportky") + tag("table", tag("thead", tag("tr", "<th>Datum</th><th>Tah</th><th>Vylosovana cisla</th><th>Poradi z osudi</th>")) + tag("tbody", hist_rows)), "c")
    )

    full_html = f"<!DOCTYPE html><html lang='cs'><head><meta charset='UTF-8'><title>Sportka Report</title><style>{css}</style></head><body><div class='w'>{body_html}</div></body></html>"
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(full_html)

    payload_pro = {"lottery_id": "sportka", "cas_vypoctu": cas_ted, "celkem_tahu": n, "advanced": adv, "historie_10": tahy[-10:][::-1]}

    # Vlna & Momentum dle losovací politiky Sportky – řady 1. tah / 2. tah,
    # varianty podle dne losování (středa / pátek / neděle)
    from datetime import datetime as _dt
    t1 = [(t["cisla"], t["datum"]) for t in tahy if t["cas"] == "1. tah"]
    t2 = [(t["cisla"], t["datum"]) for t in tahy if t["cas"] == "2. tah"]

    def _den(datum_txt):
        try:
            return _dt.strptime(datum_txt, "%d.%m.%Y").weekday()
        except (ValueError, TypeError):
            return None

    DNY = [("vše", None), ("středa", 2), ("pátek", 4), ("neděle", 6)]

    def varianty(pary):
        """pary: [(cisla, datum)] -> {"vše": [cisla], "středa": [...], ...}"""
        out = {}
        for nazev, weekday in DNY:
            if weekday is None:
                out[nazev] = [c for c, _ in pary]
            else:
                out[nazev] = [c for c, d in pary if _den(d) == weekday]
        return out

    var1 = varianty(t1)
    var2 = varianty(t2)

    payload_pro["vlna_momentum"] = {
        "1. tah": {nazev: vlna_momentum_riad(var1[nazev], 6, 49) for nazev in var1},
        "2. tah": {nazev: vlna_momentum_riad(var2[nazev], 6, 49) for nazev in var2},
    }
    # Křížový konsenzus 10 metod – řady × dny losování
    payload_pro["konzensus_10"] = {
        "1. tah": {nazev: konzensus_10_metod(var1[nazev]) for nazev in var1},
        "2. tah": {nazev: konzensus_10_metod(var2[nazev]) for nazev in var2},
    }
    # Rozbor posledního tahu (1. tah + 2. tah)
    payload_pro["rozbor_posledniho_tahu"] = {
        "1. tah": rozbor_posledniho_tahu([c for c, _ in t1], [d for _, d in t1]),
        "2. tah": rozbor_posledniho_tahu([c for c, _ in t2], [d for _, d in t2]),
    }
    # Turnaj strategií T1–T5 (predikce osmiček + rozklad do skupin) – řady × dny
    payload_pro["turnaj_strategii"] = {
        "1. tah": {nazev: turnaj_strategii_t1_t5(var1[nazev]) for nazev in var1},
        "2. tah": {nazev: turnaj_strategii_t1_t5(var2[nazev]) for nazev in var2},
    }
    payload_free = {"lottery_id": "sportka", "cas_vypoctu": cas_ted, "celkem_tahu": n, "historie_2": tahy[-2:][::-1], "top_nejcastejsi": [{"cislo": c, "pocet": adv["freq"][c]} for c in sorted(range(1, 50), key=lambda x: -adv["freq"][x])[:5]], "nejmene_tazene": [{"cislo": c, "pocet": adv["freq"][c]} for c in sorted(range(1, 50), key=lambda x: adv["freq"][x])[:5]], "nejdelsi_gapy": [{"cislo": g["cislo"], "mezera": g["gap"]} for g in adv["gapy"][:5]]}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"pro": payload_pro, "free": payload_free}, f, ensure_ascii=False, indent=2)

    print(f"[OK] Sportka kompletne vypoctena ({n} tahu). Report: {OUT_HTML}")
    if os.environ.get("CLOUD_AUTO") != "1":
        webbrowser.open(Path(OUT_HTML).as_uri())

    supa_url, supa_key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY")
    if supa_url and supa_key:
        from supabase import create_client
        sb = create_client(supa_url, supa_key)
        sb.table("predikce").insert({"lottery_id": "sportka", "data": payload_pro}).execute()
        sb.table("public_stats").insert({"lottery_id": "sportka", "data": payload_free}).execute()
        print("[CLOUD] Data Sportky odeslana do Supabase!")

if __name__ == "__main__":
    tahy_sp, dod_sp = load_sportka()
    adv_sp = run_advanced_sportka(tahy_sp, warmup=1000)
    build_html_and_save(tahy_sp, dod_sp, adv_sp)

