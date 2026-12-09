import os
import json
import math
import random
import statistics
import itertools
import traceback
from datetime import datetime

# =====================================================================
#  KONFIGURACE PRO VÝPOČET OČEKÁVANÉ HODNOTY (EV) SÁZKY
#  Maxa nabízí víc variant (Šestka, Kombi, HopTrop, na 3/4/5/6) s různou
#  cenou tiketu i výherní tabulkou podle zvolené sázky. Doplň si sem
#  SKUTEČNOU cenu tiketu a výhry podle varianty, kterou hraješ ty — bez
#  toho nejde EV spočítat správně. Necháš-li CENA_TIKETU = None, tahle
#  část se v reportu jen přeskočí (pravděpodobnostní tabulka jede dál).
# =====================================================================
CENA_TIKETU = None  # např. 35 (Kč) — uprav podle skutečné sázky
VYHRY_PODLE_POCTU_TREFENYCH = {
    # pocet_trefenych_cisel: vyhra_v_Kc — uprav podle skutečné výherní tabulky
    # 3: 100,
    # 4: 1000,
    # 5: 50000,
    # 6: 5000000,
}

# =====================================================================
#  KONFIGURACE PRO ANALÝZU VLASTNÍCH SKUPIN (Maxa Kombi / Kombi Plus)
#  Kombi/Kombi Plus sázky fungují po SKUPINÁCH — každá skupina (sólo,
#  dvojice, trojice, čtveřice nebo pětice) je samostatná dílčí sázka a
#  VYHRÁVÁ SAMA ZA SEBE, pokud VŠECHNA její čísla padnou mezi 6 taženými.
#  Sem vlož svoje skutečné skupiny (klidně jednu nebo desítky, libovolně
#  pojmenované) — report pro každou spočítá: kolikrát padla všechna její
#  čísla společně v CELÉ historii, kolikrát by se to čekalo při čistě
#  férové náhodě, a jestli je odchylka statisticky významná (Poissonův
#  test + BH korekce na mnohonásobné testování napříč všemi zadanými
#  skupinami). Necháš-li VLASTNI_SKUPINY = {}, sekce se v reportu
#  přeskočí.
# =====================================================================
VLASTNI_SKUPINY = {
    # "A": [14, 15, 21],
    # "B": [2, 39, 46],
    # "C": [12, 26, 29],
    # "D": [8, 21, 46],
    # "E": [45, 2],
    # "F": [23, 40],
    # "G": [13, 24],
    # "H": [8, 24],
}

# =====================================================================
#  KONFIGURACE PRO CITLIVOST TRENDOVÉHO TESTU NA VELIKOST ČASOVÉHO OKNA
#  Trend výskytu jednotlivých čísel (Mann-Kendall) se počítá napříč
#  časovými okny — a výsledek se může měnit podle toho, na kolik oken se
#  historie rozseká (méně oken = delší, stabilnější okna, ale míň bodů
#  pro test; víc oken = kratší okna, citlivější na nedávné výkyvy, ale
#  hlučnější). Sem patří seznam počtů oken, které se mají spočítat vedle
#  hlavního výsledku (výchozích 10 oken) — od hrubších (méně oken) po
#  jemnější (víc oken).
# =====================================================================
POCTY_OKEN_TREND_SWEEP = [10, 15, 20, 30, 40]  # Mann-Kendall vyžaduje >=10 bodů/oken

# =====================================================================
#  KONFIGURACE PRO MARKOVOVY PŘECHODY PODLE EPOCH
#  Historie se rozdělí na tolikhle chronologických epoch (stejná metoda
#  jako u "Trend výskytu jednotlivých čísel v čase") a Markovův řetězec
#  1. řádu se spočítá zvlášť pro každou epochu — pak se porovná, jestli
#  "nejsilnější přechod" daného čísla zůstává stejný napříč epochami a
#  vůči celé historii, nebo se v čase mění.
# =====================================================================
POCET_EPOCH_PRECHODY = 5

# =====================================================================
#  KONFIGURACE PRO KONKRÉTNÍ VÝSKYT ČÍSEL (konfigurovatelná tabulka)
#  Čistě popisná tabulka (bez statistického testu) — kolikrát se každé
#  číslo objevilo v posledních X tazích, a to pro VÍCE oken vedle sebe,
#  plus aktuální mezera (kolik tahů uplynulo od posledního výskytu).
#
#  VYSKYT_OKNA          seznam velikostí oken (počet posledních tahů);
#                       hodnota None = celá historie. Např. [20, 50, 100, 500, None]
#  VYSKYT_RAZENI        podle čeho řadit řádky:
#                         "cislo"  = podle čísla 1–49
#                         "mezera" = podle aktuální mezery (nejdéle nepadlé první)
#                         celé číslo z VYSKYT_OKNA (např. 100) = podle výskytu v tomto
#                         okně, od nejčastějšího
#                         None = celá historie (pokud je None v VYSKYT_OKNA)
#  VYSKYT_CISLA         None = všech 49 čísel, nebo seznam, např. [14, 15, 21, 46]
#  VYSKYT_ZVYRAZNENI_ABS_ROZDIL  řádky/buňky s odchylkou od očekávání větší než
#                       tolik "směrodatných odchylek" se jen vizuálně zvýrazní
#                       (popisně, NE jako test; 0 = zvýraznění vypnuto)
# =====================================================================
VYSKYT_OKNA = [20, 50, 100, 500]
VYSKYT_RAZENI = 100
VYSKYT_CISLA = None
VYSKYT_ZVYRAZNENI_ABS_ROZDIL = 2.0


# =====================================================================
#  KONFIGURACE PRO PŘECHODY MEZI ČÍSLY: ODPOLEDNE vs. VEČER
#  Matice přechodů "číslo a v předchozím tahu -> číslo b v následujícím
#  tahu" se spočítá zvlášť pro odpolední a večerní tahy a obě se formálně
#  porovnají (simulace férové loterie; omnibus test + p-hodnota každé
#  buňky korigovaná na mnohonásobné testování). Čistě popisné — žádné
#  predikce.
#
#  PRECHODY_CAS_ZAPNOUT      False = celou sekci přeskočit
#  PRECHODY_REZIMY           "cilovy": přechody podle času CÍLOVÉHO tahu
#                              (-> odpoledne = z předchozího večera,
#                               -> večer = z odpoledne téhož dne)
#                            "stejny": řetězec jen odpoledních a zvlášť jen
#                              večerních tahů (odp -> další odp, več -> další več)
#  PRECHODY_JEN_STRIDANI     v režimu "cilovy" brát jen dvojice, kde se čas mění
#  PRECHODY_OD_PRVNIHO_ODPOLEDNE  porovnávat jen od doby, kdy odpolední tahy
#                            existují (jinak by srovnání mísilo různé éry)
#  PRECHODY_SEKCE            LOGICKÉ SEKCE čísel pro agregované matice. Každé
#                            schéma = seznam sekcí; sekce je buď seznam čísel,
#                            nebo dvojice ("popisek", [čísla]).
#  PRECHODY_POCET_SIMULACI   počet simulací férové loterie (víc = přesnější
#                            p-hodnoty, ale delší běh; ~0,1 s na simulaci
#                            a režim). Nejmenší dosažitelná p ≈ 1/(počet+1).
#  PRECHODY_TOP_N            kolik nejvýraznějších konkrétních přechodů vypsat
# =====================================================================
# =====================================================================
#  DOPLNĚNÍ NOVÝCH TAHŮ Z maxa_recent.json
#  Pokud vedle skriptu leží soubor s posledními tahy (výstup scraperu, např. posledních 100
#  slosování), skript z něj automaticky doplní tahy NOVĚJŠÍ než poslední tah v
#  maxa_full_chronological.json. Slučuje se jen tehdy, když se překrývající tahy (datum +
#  čas + čísla) přesně shodují a mezi oběma soubory není mezera; jinak se nic nesloučí
#  a skript vypíše proč.
#  DOPLNIT_Z_RECENT   False = sloučení vypnout
#  RECENT_SOUBOR      název souboru s posledními tahy (ve stejné složce jako skript)
# =====================================================================
DOPLNIT_Z_RECENT = True

# =====================================================================
#  POROVNÁNÍ S HISTORIÍ (vychází z POSLEDNÍCH TAHŮ, historie = celý soubor)
#  (A) Podobné situace: v historii se najdou tahy, které se s posledním odpoledním / večerním
#      tahem shodují aspoň v k číslech, a vyhodnotí se, co po nich následovalo, proti celé historii.
#  (B) Nedávné okno: posledních N tahů vs. zbytek historie (četnosti čísel, pozice, součet,
#      překryv po sobě jdoucích tahů).
#  POROVNANI_ZAPNOUT         False = sekci přeskočit
#  POROVNANI_PODOBNOST_K     seznam minimálních shod čísel (k=2 ≈ 13 % tahů, k=3 ≈ 1,8 %, k=4 ≈ 0,1 %)
#  POROVNANI_PODOBNOST_REZIMY  "cisla" (aspoň k společných čísel) a/nebo "pozice" (aspoň k shodných seřazených pozic)
#  POROVNANI_OKNA            velikosti nedávných oken (počty posledních tahů)
#  POROVNANI_POCET_SIMULACI  simulací férové loterie pro korigovaná p (~0,01–0,1 s na simulaci)
# =====================================================================
POROVNANI_ZAPNOUT = True

# =====================================================================
#  NAVAZUJÍCÍ ANALÝZY ČÍSEL POSLEDNÍHO TAHU (mezery, návraty, dvojice/trojice, vývoj v čase, ověření)
#  NAV_ZAPNOUT        False = sekci přeskočit
#  NAV_MAX_LAG        nejvyšší lag v profilu návratů (1–20)
#  NAV_BLOK           velikost bloku (počet tahů) ve vývoji čísel v čase
#  NAV_OVERENI_H      kolik nejnovějších tahů se vyhradí k ověření nálezů (0 = vypnout)
#  NAV_POCET_SIMULACI simulací férové loterie (mezery, návraty)
# =====================================================================
NAV_ZAPNOUT = True

# =====================================================================
#  VÝBĚR ČÍSEL PRO SÁZENÍ: test pravidel na historii (walk-forward) + generátor kombinací
#  SAZENI_ZAPNOUT  False = sekci přeskočit
#  SAZENI_W        okno (počet tahů) pro pravidla nejčastějších / nejméně častých čísel
#  SAZENI_WARMUP   počet úvodních tahů vynechaných z testu
# =====================================================================
SAZENI_ZAPNOUT = True

# =====================================================================
#  STRUKTURA TAHU A SEKCE (přechody nezávislé na pořadí čísel v tahu)
#  STRUKTURA_ZAPNOUT         False = sekci přeskočit
#  STRUKTURA_POCET_SIMULACI  simulací férové loterie pro test závislosti tříd (~0,02 s na simulaci a vlastnost)
#  Sekce čísel se berou z PRECHODY_SEKCE.
# =====================================================================
STRUKTURA_ZAPNOUT = True

# =====================================================================
#  SOUSEDNÍ ČÍSLA V ČASE (čísla po sobě jdoucí: 11, 12, …)
#  SOUSEDNI_ZAPNOUT  False = sekci přeskočit
#  SOUSEDNI_OKNA     velikosti oken (posledních N tahů) pro srovnání s teorií
#  SOUSEDNI_BLOK     velikost bloku (tahů) pro vývoj v čase
# =====================================================================
SOUSEDNI_ZAPNOUT = True

# =====================================================================
#  SOUHRN KONKRÉTNÍCH ČÍSEL NAPŘÍČ ANALÝZAMI (hlasování)
#  Každá analýza vybere až HLASOVANI_K čísel pro příští tah; tabulka spočítá, kolik analýz vybralo totéž číslo.
#  HLASOVANI_ZAPNOUT          False = sekci přeskočit
#  HLASOVANI_POCET_VYSLEDNYCH kolik čísel s nejvíce hlasy se vypíše
#  HLASOVANI_K                kolik čísel hlasuje každá analýza
# =====================================================================
HLASOVANI_ZAPNOUT = True
HLASOVANI_POCET_VYSLEDNYCH = 8
HLASOVANI_K = 6
HLASOVANI_BT_KROK = 5              # u zbývajících čtyř analýz se předpověď v testu dělá jen v každém N-tém tahu

# =====================================================================
#  STATICKÁ TABULKA NEJEXTRÉMNĚJŠÍCH POZIČNÍCH PŘECHODŮ číslo@pozice → číslo@pozice (celá historie)
#  POZICE_TAB_ZAPNOUT   False = karta se nezobrazí (nezávisí na PRECHODY_POZICE_ZAPNOUT)
#  POZICE_TAB_TOP       kolik nejextrémnějších přechodů se vypíše
#  POZICE_TAB_SIM       simulací férové loterie pro korigované p (~0,13 s na simulaci)
# =====================================================================
POZICE_TAB_ZAPNOUT = True
POZICE_TAB_TOP = 30
POZICE_TAB_SIM = 100

HLASOVANI_OKNO_DAT = 1000        # navíc spočítat celé hlasování jen z posledních N tahů (0 = vypnout)
HLASOVANI_BT_POSLEDNICH = 1000   # kolik posledních předpovídaných tahů se v testu vyhodnotí zvlášť (nedávné období)
SOUSEDNI_OKNA = [50, 100, 200, 300, 500, 1000, 2000, 3000]
SOUSEDNI_BLOK = 100
STRUKTURA_POCET_SIMULACI = 200
SAZENI_W = 1000
SAZENI_WARMUP = 2000
NAV_MAX_LAG = 10
NAV_BLOK = 1000
NAV_OVERENI_H = 200
NAV_POCET_SIMULACI = 100
POROVNANI_PODOBNOST_K = [2, 3]
POROVNANI_PODOBNOST_REZIMY = ["cisla", "pozice"]   # "cisla" = shoda čísel, "pozice" = shoda čísel na stejných (seřazených) pozicích
POROVNANI_OKNA = [100, 300, 1000]
POROVNANI_POCET_SIMULACI = 200
RECENT_SOUBOR = "maxa_recent.json"

PRECHODY_CAS_ZAPNOUT = True
PRECHODY_REZIMY = ["cilovy", "stejny"]
PRECHODY_JEN_STRIDANI = True
PRECHODY_OD_PRVNIHO_ODPOLEDNE = True
PRECHODY_SEKCE = {
    "sedminy (7 × 7 čísel)": [list(range(1 + 7 * i, 8 + 7 * i)) for i in range(7)],
    "desítky": [list(range(1, 10)), list(range(10, 20)), list(range(20, 30)),
                list(range(30, 40)), list(range(40, 50))],
    "nízká / střední / vysoká": [("1–16", list(range(1, 17))), ("17–33", list(range(17, 34))),
                                 ("34–49", list(range(34, 50)))],
    "sudá / lichá": [("sudá", list(range(2, 50, 2))), ("lichá", list(range(1, 50, 2)))],
}
PRECHODY_POCET_SIMULACI = 300
PRECHODY_TOP_N = 15
#  PRECHODY_INTERAKTIVNI_VYCHOZI_N   výchozí počet posledních tahů v interaktivní
#                            tabulce nejvýraznějších odchylek (v reportu jde
#                            měnit; 0 = celá historie)
PRECHODY_INTERAKTIVNI_VYCHOZI_N = 1000

# =====================================================================
#  KONFIGURACE: POZICE ČÍSEL → PŘECHOD DO DALŠÍHO TAHU
#  Pro každé číslo a na pozici i (i-té nejmenší v seřazeném tahu) se vyhodnotí
#  následující tahy: průměry 6 pozic, Hotellingovo T² vůči teorii férové
#  loterie a shrinkage (empirický Bayes) průměrný součet. Čistě popisné.
#  PRECHODY_POZICE_ZAPNOUT        False = sekci přeskočit
#  PRECHODY_POZICE_POCET_SIMULACI simulací férové loterie pro korigované p
#                                 (~0,15 s na simulaci)
#  PRECHODY_POZICE_MIN_N          nejmenší počet pozorování buňky (pozice × číslo)
# =====================================================================
PRECHODY_POZICE_ZAPNOUT = False   # poziční přechody (pozice = i-té nejmenší číslo seřazeného tahu): ve výchozím nastavení vypnuto; zapnout hodnotou True
PRECHODY_POZICE_POCET_SIMULACI = 100
PRECHODY_POZICE_MIN_N = 50
#  PRECHODY_POZICE_POSLEDNI_SIMULACI  simulací férové loterie pro poziční rozbor čísel
#                                 posledního odpoledního a večerního tahu (~0,02 s na simulaci)
PRECHODY_POZICE_POSLEDNI_SIMULACI = 200

print("=" * 60)
print("SPUŠTĚNÍ: SKUTEČNÝ ŽIVÝ MULTI-VÝPOČET LOTERIE 2026")
print("=" * 60)


# ---------------------------------------------------------------------
# Chí-kvadrát test rovnoměrnosti (bez závislosti na scipy)
# Standardní Numerical-Recipes implementace regularizované neúplné gamma
# funkce, potřebné k výpočtu p-hodnoty chí-kvadrát rozdělení.
# ---------------------------------------------------------------------
def _gamma_ser(a, x, itmax=200, eps=3e-9):
    if x <= 0:
        return 0.0
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(itmax):
        ap += 1
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * eps:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a, x, itmax=200, eps=3e-9, fpmin=1e-300):
    b = x + 1 - a
    c = 1 / fpmin
    d = 1 / b
    h = d
    for i in range(1, itmax + 1):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < eps:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_p_hodnota(chi2_stat, stupne_volnosti):
    """Vrátí p-hodnotu (survival function) chí-kvadrát rozdělení."""
    a = stupne_volnosti / 2.0
    x = chi2_stat / 2.0
    if x <= 0:
        return 1.0
    if x < a + 1:
        return 1.0 - _gamma_ser(a, x)
    return _gamma_cf(a, x)


def chi2_p_hodnota_loterie(chi2_stat, celkem_cisel=49, velikost_tahu=6):
    """p-hodnota Pearsonova chí² testu rovnoměrnosti pro loterii typu k z N.
    Pozor: v jednom tahu se čísla nemohou opakovat (losování bez vracení),
    takže rozptyl četnosti každého čísla je n·p·(1-p), ne n·p. Pearsonova
    statistika má proto při férové loterii střední hodnotu N-k (=43), ne
    N-1 (=48), a platí chi2·(N-1)/(N-k) ~ chi2(N-1). Bez téhle korekce
    vychází p-hodnota zavádějící (příliš vysoká); ověřeno Monte Carlem."""
    faktor = (celkem_cisel - 1) / (celkem_cisel - velikost_tahu)
    return chi2_p_hodnota(chi2_stat * faktor, celkem_cisel - 1)


def test_nezavislosti_kategorie_cisla(draws, kategorie_seznam, nazvy_kategorii, celkem_cisel=49):
    """Kontingenční chí-kvadrát test nezávislosti mezi KATEGORIÍ tahu (např.
    den v týdnu, měsíc) a tím, jaké číslo v něm padlo. Na rozdíl od
    testování každé kategorie zvlášť (což by u víc kategorií trpělo stejným
    problémem mnohonásobného testování jako jinde v reportu) je tohle JEDEN
    globální test: "závisí frekvence čísel na kategorii, nebo ne?" — s
    df = (počet_kategorií - 1) × (celkem_cisel - 1). Vrací None, pokud
    kategorie chybí u všech tahů."""
    tabulka = {kat: {c: 0 for c in range(1, celkem_cisel + 1)} for kat in nazvy_kategorii}
    tahu_v_kategorii = {kat: 0 for kat in nazvy_kategorii}
    for draw, kat in zip(draws, kategorie_seznam):
        if kat not in tabulka:
            continue
        tahu_v_kategorii[kat] += 1
        for cislo in draw:
            tabulka[kat][cislo] += 1

    if sum(tahu_v_kategorii.values()) == 0:
        return None

    celkem_cislo = {c: sum(tabulka[kat][c] for kat in nazvy_kategorii) for c in range(1, celkem_cisel + 1)}
    celkem_vse = sum(celkem_cislo.values())
    if celkem_vse == 0:
        return None

    chi2 = 0.0
    for kat in nazvy_kategorii:
        for cislo in range(1, celkem_cisel + 1):
            pozorovano = tabulka[kat][cislo]
            ocekavano = tahu_v_kategorii[kat] * 6 * (celkem_cislo[cislo] / celkem_vse)
            if ocekavano > 0:
                chi2 += (pozorovano - ocekavano) ** 2 / ocekavano

    df = (len(nazvy_kategorii) - 1) * (celkem_cisel - 1)
    # Losování je BEZ VRACENÍ (6 různých čísel v tahu), takže Pearsonova statistika má při férové
    # loterii střední hodnotu df·(N-k)/(N-1) = df·43/48, ne df. Platí chi2·(N-1)/(N-k) ~ chi2(df)
    # (ověřeno Monte Carlem na reálné struktuře kategorií). Bez téhle korekce vycházelo p příliš vysoké.
    p = chi2_p_hodnota(chi2 * (celkem_cisel - 1) / (celkem_cisel - 6), df)
    return {
        "chi2": chi2, "df": df, "p": p,
        "tahu_v_kategorii": tahu_v_kategorii,
    }


def hypergeometricka_pravdepodobnost(K, k, N=49, n=6):
    """P(X=k) pro hypergeometrické rozdělení: v populaci N čísel je K
    'úspěchů' (např. nízkých), tažen vzorek velikosti n (6) — jaká je
    pravděpodobnost, že přesně k z tažených je 'úspěch'. Přesný vzorec:
    C(K,k) * C(N-K,n-k) / C(N,n)."""
    if k < 0 or k > n or k > K or (n - k) > (N - K):
        return 0.0
    return math.comb(K, k) * math.comb(N - K, n - k) / math.comb(N, n)


def _log_pmf_binom(k, n, p):
    """Logaritmus pravděpodobnostní funkce binomického rozdělení Bin(n,p)."""
    if p <= 0:
        return 0.0 if k == 0 else float("-inf")
    if p >= 1:
        return 0.0 if k == n else float("-inf")
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * math.log(p) + (n - k) * math.log(1 - p)


def binom_p_hodnota_dvoustranna(pozorovano, n_tahu, p_teor):
    """Přesná dvoustranná p-hodnota binomického testu (stejný princip jako
    poisson_p_hodnota_dvoustranna, jen pro binomické rozdělení Bin(n_tahu,
    p_teor) — vhodné, když teoretická pravděpodobnost NENÍ malá (na rozdíl
    od Poissonovy aproximace, která je dobrá jen pro řídké jevy)."""
    if n_tahu <= 0 or p_teor <= 0 or p_teor >= 1:
        return None
    log_p_poz = _log_pmf_binom(round(pozorovano), n_tahu, p_teor)
    p_celkem = 0.0
    for k in range(n_tahu + 1):
        lp = _log_pmf_binom(k, n_tahu, p_teor)
        if lp <= log_p_poz + 1e-9:
            p_celkem += math.exp(lp)
    return min(p_celkem, 1.0)


def rozdeleni_poradove_statistiky(i, N=49, k=6):
    """Přesné (kombinatorické) rozdělení i-té pořádkové statistiky (1=nej-
    menší, k=největší) náhodného k-prvkového výběru bez opakování z {1..N}.
    Vzorec: P(X_(i)=m) = C(m-1,i-1) * C(N-m,k-i) / C(N,k) — počet způsobů,
    jak vybrat i-1 čísel menších než m a k-i čísel větších než m, děleno
    celkovým počtem výběrů. Vrací dict {hodnota: pravděpodobnost}."""
    rozdeleni = {}
    C_N_k = math.comb(N, k)
    for m in range(i, N - k + i + 1):
        p = math.comb(m - 1, i - 1) * math.comb(N - m, k - i) / C_N_k
        rozdeleni[m] = p
    return rozdeleni


def test_poradove_statistiky(hodnoty_pozice, i, N=49, k=6, cilovy_pocet_binu=8):
    """Chí-kvadrát test rozdělení i-té pořádkové statistiky (viz
    rozdeleni_poradove_statistiky výše) proti pozorovaným hodnotám —
    binované do ~cilovy_pocet_binu skupin STEJNÉ teoretické pravděpodobnosti
    (aby žádný bin neměl podezřele nízké očekávané četnosti, což by chí-
    kvadrát test znevěrohodnilo). Vrací chí², df, p, pozorovaný a teoretický
    průměr/rozptyl (pro popisné srovnání)."""
    rozdeleni = rozdeleni_poradove_statistiky(i, N, k)
    hodnoty_serazene = sorted(rozdeleni.keys())

    kumulativni = []
    soucet = 0.0
    for m in hodnoty_serazene:
        soucet += rozdeleni[m]
        kumulativni.append((m, soucet))

    hranice = []
    for b in range(1, cilovy_pocet_binu):
        cil = b / cilovy_pocet_binu
        for m, kum in kumulativni:
            if kum >= cil:
                if not hranice or hranice[-1] != m:
                    hranice.append(m)
                break
    hranice = sorted(set(hranice))

    def bin_indexu(m):
        for idx, h in enumerate(hranice):
            if m <= h:
                return idx
        return len(hranice)

    pocet_binu = len(hranice) + 1
    pozorovano_bin = [0] * pocet_binu
    for m in hodnoty_pozice:
        pozorovano_bin[bin_indexu(m)] += 1

    n_pozorovani = len(hodnoty_pozice)
    ocekavano_bin = [0.0] * pocet_binu
    for m in hodnoty_serazene:
        ocekavano_bin[bin_indexu(m)] += rozdeleni[m] * n_pozorovani

    chi2 = sum((o - e) ** 2 / e for o, e in zip(pozorovano_bin, ocekavano_bin) if e > 0)
    df = pocet_binu - 1
    p = chi2_p_hodnota(chi2, df)

    prumer_teor = sum(m * rozdeleni[m] for m in hodnoty_serazene)
    rozptyl_teor = sum(rozdeleni[m] * (m - prumer_teor) ** 2 for m in hodnoty_serazene)
    prumer_poz = sum(hodnoty_pozice) / n_pozorovani
    rozptyl_poz = sum((h - prumer_poz) ** 2 for h in hodnoty_pozice) / n_pozorovani

    return {
        "chi2": chi2, "df": df, "p": p, "pocet_binu": pocet_binu,
        "prumer_teor": prumer_teor, "rozptyl_teor": rozptyl_teor,
        "prumer_poz": prumer_poz, "rozptyl_poz": rozptyl_poz,
    }


def _normalni_cdf(z):
    """Distribuční funkce standardního normálního rozdělení přes math.erf
    (přesná, žádná aproximace)."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def wald_wolfowitz_runs_test(binarni_sekvence):
    """Wald–Wolfowitzův runs test: testuje, jestli je POŘADÍ v binární
    sekvenci (True/False) náhodné, nebo jestli se stejné hodnoty shlukují
    do delších/kratších 'šňůr' (runs), než by dala čistá náhoda — jiná
    otázka než pouhý POČET True/False (ten může sedět přesně a pořadí
    přitom být silně neuspořádané, nebo naopak). n1/n2 = počty obou hodnot,
    R = pozorovaný počet run (souvislých úseků stejné hodnoty). Za platnosti
    nulové hypotézy (náhodné pořadí) má R přibližně normální rozdělení se
    známou střední hodnotou a rozptylem — platí dobře už pro n1,n2 > ~20."""
    n1 = sum(1 for x in binarni_sekvence if x)
    n2 = sum(1 for x in binarni_sekvence if not x)
    n = n1 + n2
    if n1 < 2 or n2 < 2:
        return None

    r_pozorovano = 1
    for i in range(1, len(binarni_sekvence)):
        if binarni_sekvence[i] != binarni_sekvence[i - 1]:
            r_pozorovano += 1

    stredni_hodnota = (2 * n1 * n2) / n + 1
    rozptyl = (2 * n1 * n2 * (2 * n1 * n2 - n)) / (n ** 2 * (n - 1))
    if rozptyl <= 0:
        return None
    z = (r_pozorovano - stredni_hodnota) / math.sqrt(rozptyl)
    p = 2 * (1 - _normalni_cdf(abs(z)))
    return {
        "n1": n1, "n2": n2, "r_pozorovano": r_pozorovano,
        "r_ocekavano": stredni_hodnota, "z": z, "p": min(1.0, max(0.0, p)),
    }


def _betacf(a, b, x):
    """Neúplná beta funkce (kontinuální zlomek, Numerical Recipes styl) —
    pomocná funkce pro _t_rozdeleni_p_hodnota."""
    MAXIT, EPS, FPMIN = 200, 3e-14, 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c = 1.0
    d = 1 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1 / d
    h = d
    for m in range(1, MAXIT):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < EPS:
            break
    return h


def _t_rozdeleni_p_hodnota(t_stat, df):
    """Dvoustranná p-hodnota Studentova t-rozdělení s df stupni volnosti —
    přes neúplnou beta funkci (stejný přístup jako klasické statistické
    knihovny, žádná závislost na scipy)."""
    if df <= 0:
        return None
    x = df / (df + t_stat * t_stat)
    a, b = df / 2.0, 0.5
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(math.log(x) * a + math.log(1 - x) * b - lbeta) / a
    bt = front * _betacf(a, b, x)
    return max(0.0, min(1.0, bt))


def pearsonova_korelace_a_p_hodnota(xs, ys):
    """Pearsonův korelační koeficient r mezi dvěma stejně dlouhými seznamy
    čísel + jeho dvoustranná p-hodnota (t-test na významnost korelace,
    df = n-2). Vrací None, pokud je vzorek příliš malý nebo je rozptyl
    nulový (konstantní data)."""
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / n
    sx = (sum((x - mx) ** 2 for x in xs) / n) ** 0.5
    sy = (sum((y - my) ** 2 for y in ys) / n) ** 0.5
    if sx == 0 or sy == 0:
        return None
    r = cov / (sx * sy)
    r_bezpecne = max(-0.999999999, min(0.999999999, r))
    t_stat = r_bezpecne * ((n - 2) ** 0.5) / ((1 - r_bezpecne ** 2) ** 0.5)
    p = _t_rozdeleni_p_hodnota(t_stat, n - 2)
    return {"r": r, "t": t_stat, "n": n, "p": p}


def build_counts(matrix_sample):
    """Spočítá výskyty všech dvojic a trojic čísel v zadaném vzorku tahů."""
    p_dict = {}
    t_dict = {}
    for draw in matrix_sample:
        for i in range(6):
            for j in range(i + 1, 6):
                pair = (draw[i], draw[j])
                p_dict[pair] = p_dict.get(pair, 0) + 1
        for i in range(6):
            for j in range(i + 1, 6):
                for k in range(j + 1, 6):
                    triplet = (draw[i], draw[j], draw[k])
                    t_dict[triplet] = t_dict.get(triplet, 0) + 1
    return p_dict, t_dict


def build_counts_4(matrix_sample):
    """Spočítá výskyty všech ČTVEŘIC čísel v zadaném vzorku tahů — doplněk
    k build_counts (páry/trojice). Z každého 6-číselného tahu vzniká C(6,4)=15
    čtveřic. Možných čtveřic z 49 čísel je celkem C(49,4)=211 876 — mnohem víc
    než 18 424 trojic nebo 1 176 párů, takže "nejčastější čtveřice" je nutné
    posuzovat s ohledem na tenhle obří počet kandidátů (viz Monte Carlo
    srovnání níže, stejný princip jako u "bodu zlomu")."""
    q_dict = {}
    for draw in matrix_sample:
        for i in range(6):
            for j in range(i + 1, 6):
                for k in range(j + 1, 6):
                    for l in range(k + 1, 6):
                        ctverice = (draw[i], draw[j], draw[k], draw[l])
                        q_dict[ctverice] = q_dict.get(ctverice, 0) + 1
    return q_dict


def vyber_z_vazeb(p_dict, t_dict, global_hot, delayed_numbers, cilova_velikost=8):
    """Ze zadaných vazeb (páry/trojice) sestaví finální skupinu čísel
    o velikosti `cilova_velikost` = 1 trojice + N párů + 1 sólo (+ doplnění hot čísly)."""
    sorted_t = sorted(t_dict.items(), key=lambda x: x[1], reverse=True)
    sorted_p = sorted(p_dict.items(), key=lambda x: x[1], reverse=True)

    pool = set()
    c_triplet = []
    if sorted_t:
        c_triplet = list(sorted_t[0][0])
        pool.update(c_triplet)

    union_cap = cilova_velikost - 1          # necháváme 1 místo na sólo číslo
    max_pairs = max((cilova_velikost - 4) // 2, 0)

    c_pairs = []
    cisla_pouzita_v_parech = set()
    for pair_key, _ in sorted_p:
        pair_list = list(pair_key)
        if len(pool.union(pair_list)) <= union_cap:
            # číslo smí sdílet trojici (zamýšlené, viz zobrazení "pár s X, v trojici"),
            # ale NE už vybranou dvojici - jinak by se stejné číslo objevilo ve dvou
            # různých dvojicích zároveň
            if not (cisla_pouzita_v_parech & set(pair_list)):
                c_pairs.append(pair_list)
                pool.update(pair_list)
                cisla_pouzita_v_parech.update(pair_list)
        if len(c_pairs) >= max_pairs:
            break

    c_solo = []
    for cold in delayed_numbers:
        if cold not in pool:
            c_solo.append(cold)
            pool.add(cold)
            break

    vysledek = sorted(pool)
    if len(vysledek) < cilova_velikost:
        for n in global_hot:
            if n not in vysledek:
                vysledek.append(n)
            if len(vysledek) >= cilova_velikost:
                break
        vysledek = sorted(vysledek[:cilova_velikost])

    return vysledek, c_triplet, c_pairs, c_solo


def sestav_strukturu_ze_stability(cilova_skupina, blok_vysledky, epoch_numbers_counter):
    """Ze 'osmičky stálosti' (čísla vybraná podle počtu hlasů napříč epochami)
    sestaví 1× trojice + 2× dvojice + 1× sólo. Kritérium je PRIMÁRNĚ souvýskyt:
    která z těchto čísel se objevila SPOLU v osmičce téže epochy (ne jen že
    každé zvlášť bylo často vybrané, ale že se vybírala jako skupina). Pokud
    pro nějakou pozici chybí dostatek dat o souvýskytu (málo epoch), doplní
    se podle individuální stálosti (v kolika epochách číslo vůbec bylo)."""
    mnozina = list(cilova_skupina)
    mnozina_set = set(mnozina)

    p_dict, t_dict = {}, {}
    for zaznam in blok_vysledky:
        e_blok = zaznam[3]
        prunik = sorted(set(e_blok) & mnozina_set)
        for i in range(len(prunik)):
            for j in range(i + 1, len(prunik)):
                p_dict[(prunik[i], prunik[j])] = p_dict.get((prunik[i], prunik[j]), 0) + 1
        for i in range(len(prunik)):
            for j in range(i + 1, len(prunik)):
                for k in range(j + 1, len(prunik)):
                    klic = (prunik[i], prunik[j], prunik[k])
                    t_dict[klic] = t_dict.get(klic, 0) + 1

    razeni_dle_stability = sorted(mnozina, key=lambda n: epoch_numbers_counter.get(n, 0), reverse=True)
    zbyva = set(mnozina)

    # 1. Trojice: nejčastější společný výskyt trojice napříč epochami,
    # jinak (nedostatek dat) 3 individuálně nejstálejší čísla.
    if t_dict:
        trojice = list(max(t_dict.items(), key=lambda x: x[1])[0])
    else:
        trojice = razeni_dle_stability[:3]
    zbyva -= set(trojice)

    # 2. Dvojice: až 2 nejčastější společné dvojice ze zbývajících čísel.
    dvojice = []
    for (a, b), _ in sorted(p_dict.items(), key=lambda x: x[1], reverse=True):
        if a in zbyva and b in zbyva:
            dvojice.append([a, b])
            zbyva -= {a, b}
        if len(dvojice) >= 2:
            break

    # Chybí-li pro některou dvojici data o souvýskytu, spáruj zbylá čísla
    # podle pořadí individuální stálosti (víc epoch spolu = výš).
    while len(dvojice) < 2 and len(zbyva) >= 2:
        zbyvajici_serazene = [n for n in razeni_dle_stability if n in zbyva]
        a, b = zbyvajici_serazene[0], zbyvajici_serazene[1]
        dvojice.append([a, b])
        zbyva -= {a, b}

    # 3. Sólo: co zbylo.
    solo = sorted(zbyva)

    return trojice, dvojice, solo


def spocti_frekvence_a_gapy(matrix_recent_first):
    """Z matice tahů (seřazené od NEJNOVĚJŠÍHO po nejstarší) spočítá frekvenci
    (`global_hot`) a prodlevy (`delayed_numbers`). Sdílená funkce používaná
    hlavní analýzou i backtestingem (ten ji volá jen na data DO daného bodu,
    aby se do výběru nedostala informace z budoucnosti)."""
    counts_dict = {}
    for draw in matrix_recent_first:
        for num in draw:
            counts_dict[num] = counts_dict.get(num, 0) + 1
    global_hot = [num for num, _ in sorted(counts_dict.items(), key=lambda x: x[1], reverse=True)]

    n = len(matrix_recent_first)
    gaps = {}
    for num in range(1, 50):
        gaps[num] = n
        for idx, draw in enumerate(matrix_recent_first):
            if num in draw:
                gaps[num] = idx
                break
    delayed_numbers = [num for num, _ in sorted(gaps.items(), key=lambda x: x[1], reverse=True)]

    return counts_dict, global_hot, delayed_numbers, gaps


def spocti_cistou_strategii(matrix_sample, global_hot, delayed_numbers, cilova_velikost=8):
    p_dict, t_dict = build_counts(matrix_sample)
    f_size, c_triplet, c_pairs, c_solo = vyber_z_vazeb(
        p_dict, t_dict, global_hot, delayed_numbers, cilova_velikost
    )
    return f_size, c_triplet, c_pairs, c_solo, p_dict, t_dict


# ---------------------------------------------------------------------
# TESTY NEZÁVISLOSTI (je losování skutečně nezávislé v čase?)
# ---------------------------------------------------------------------
def norm_cdf(x):
    """Distribuční funkce standardního normálního rozdělení."""
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def runs_test(binarni_sekvence):
    """Wald–Wolfowitzův test sérií nad binární sekvencí (0/1).
    H0: sekvence je nahodilá (žádné shlukování stejných hodnot).
    Vrací (R, E[R], var[R], z, p) nebo None, pokud test nelze provést."""
    n1 = sum(binarni_sekvence)
    n0 = len(binarni_sekvence) - n1
    n = n0 + n1
    if n0 == 0 or n1 == 0:
        return None

    R = 1
    for i in range(1, n):
        if binarni_sekvence[i] != binarni_sekvence[i - 1]:
            R += 1

    e_r = (2 * n1 * n0) / n + 1
    var_r = (2 * n1 * n0 * (2 * n1 * n0 - n)) / (n ** 2 * (n - 1))
    if var_r <= 0:
        return R, e_r, var_r, 0.0, 1.0

    z = (R - e_r) / math.sqrt(var_r)
    p = 2 * (1 - norm_cdf(abs(z)))
    return R, e_r, var_r, z, p


def test_zavislosti_sousednich_tahu(valid_draws_chrono, lag=1):
    """Chí-kvadrát test: odpovídá rozdělení počtu společných čísel mezi
    tahem t a tahem t-lag teoretickému hypergeometrickému rozdělení
    (49,6,6), které platí, pokud jsou tahy vzájemně nezávislé? Pro lag=1 jde
    o sousední tahy, pro vyšší lag o test "ovlivňuje tah před `lag` losováními
    ten dnešní?"."""
    n = len(valid_draws_chrono)
    if n <= lag:
        return None

    pocty_prekryvu = {k: 0 for k in range(7)}
    for i in range(lag, n):
        prekryv = len(set(valid_draws_chrono[i - lag]) & set(valid_draws_chrono[i]))
        pocty_prekryvu[prekryv] += 1
    pocet_paru = n - lag

    celkem_kombinaci = math.comb(49, 6)
    pravdepodobnosti = {
        k: (math.comb(6, k) * math.comb(43, 6 - k)) / celkem_kombinaci for k in range(7)
    }

    # sloučení "ocasu" (4,5,6 společných čísel) do jednoho binu — jsou vzácné
    # a samostatně by měly příliš nízkou očekávanou četnost pro chí-kvadrát test
    hranice = 4
    observed_bins, expected_bins = {}, {}
    for k in range(7):
        klic = str(k) if k < hranice else f"{hranice}+"
        observed_bins[klic] = observed_bins.get(klic, 0) + pocty_prekryvu[k]
        expected_bins[klic] = expected_bins.get(klic, 0) + pravdepodobnosti[k] * pocet_paru

    chi2 = sum((observed_bins[k] - expected_bins[k]) ** 2 / expected_bins[k] for k in observed_bins)
    df = len(observed_bins) - 1
    p = chi2_p_hodnota(chi2, df)

    prumerny_prekryv = sum(k * pocty_prekryvu[k] for k in range(7)) / pocet_paru
    ocekavany_prekryv = sum(k * pravdepodobnosti[k] for k in range(7))

    return {
        "lag": lag,
        "observed_bins": observed_bins,
        "expected_bins": expected_bins,
        "chi2": chi2,
        "df": df,
        "p": p,
        "prumerny_prekryv": prumerny_prekryv,
        "ocekavany_prekryv": ocekavany_prekryv,
        "pocet_paru": pocet_paru,
    }


def test_sousedicich_cisel(valid_draws_chrono, celkem_cisel=49, velikost_tahu=6):
    """Kolik tahů obsahuje aspoň jednu dvojici čísel lišící se přesně o 1
    (např. 23,24) a jak se to shoduje s přesným kombinatorickým očekáváním
    u fér loterie. Počet k-podmnožin z n čísel BEZ sousední dvojice je
    C(n-k+1, k) — klasický kombinatorický výsledek."""
    n = len(valid_draws_chrono)
    if n == 0:
        return None

    kombinaci_celkem = math.comb(celkem_cisel, velikost_tahu)
    kombinaci_bez_souseda = math.comb(celkem_cisel - velikost_tahu + 1, velikost_tahu)
    p_bez_souseda_teor = kombinaci_bez_souseda / kombinaci_celkem
    p_aspon_jeden_teor = 1 - p_bez_souseda_teor

    pocet_moznych_sousedskych_dvojic = celkem_cisel - 1  # (1,2),(2,3),...,(48,49)
    ocekavany_pocet_dvojic_na_tah = (
        pocet_moznych_sousedskych_dvojic * math.comb(celkem_cisel - 2, velikost_tahu - 2) / kombinaci_celkem
    )

    tahu_s_alespon_jednim = 0
    celkovy_pocet_dvojic = 0
    for draw in valid_draws_chrono:
        serazeny = sorted(draw)
        pocet_dvojic_v_tahu = sum(
            1 for i in range(len(serazeny) - 1) if serazeny[i + 1] - serazeny[i] == 1
        )
        celkovy_pocet_dvojic += pocet_dvojic_v_tahu
        if pocet_dvojic_v_tahu > 0:
            tahu_s_alespon_jednim += 1

    podil_pozorovany = tahu_s_alespon_jednim / n
    prumerny_pocet_dvojic_pozorovany = celkovy_pocet_dvojic / n

    # chí-kvadrát test dobré shody (2 kategorie: má/nemá sousední dvojici, df=1)
    ocek_ma = p_aspon_jeden_teor * n
    ocek_nema = p_bez_souseda_teor * n
    poz_nema = n - tahu_s_alespon_jednim
    chi2 = (tahu_s_alespon_jednim - ocek_ma) ** 2 / ocek_ma + (poz_nema - ocek_nema) ** 2 / ocek_nema
    p_hodnota = chi2_p_hodnota(chi2, 1)

    return {
        "n": n,
        "p_aspon_jeden_teor": p_aspon_jeden_teor,
        "podil_pozorovany": podil_pozorovany,
        "tahu_s_alespon_jednim": tahu_s_alespon_jednim,
        "ocekavany_pocet_dvojic_na_tah": ocekavany_pocet_dvojic_na_tah,
        "prumerny_pocet_dvojic_pozorovany": prumerny_pocet_dvojic_pozorovany,
        "chi2": chi2,
        "p": p_hodnota,
    }


def rozbor_odpoledne_vecer(valid_draws_chrono, valid_times_chrono, hranice=24):
    """Porovná odpolední a večerní tahy: kolik z vytažených čísel spadá do
    nízké (1 až `hranice`) vs vysoké (`hranice`+1 až 49) poloviny, a jestli
    je rozdíl mezi oběma časy losování statisticky významný (chí-kvadrát
    test nezávislosti na 2×2 kontingenční tabulce: čas × rozsah čísla)."""
    if not valid_times_chrono or len(valid_times_chrono) != len(valid_draws_chrono):
        return None

    pocty = {
        "odpoledne": {"nizka": 0, "vysoka": 0, "tahy": 0},
        "vecer": {"nizka": 0, "vysoka": 0, "tahy": 0},
    }
    for draw, cas in zip(valid_draws_chrono, valid_times_chrono):
        if cas not in pocty:
            continue
        pocty[cas]["tahy"] += 1
        for n in draw:
            if n <= hranice:
                pocty[cas]["nizka"] += 1
            else:
                pocty[cas]["vysoka"] += 1

    a, b = pocty["odpoledne"]["nizka"], pocty["odpoledne"]["vysoka"]
    c, d = pocty["vecer"]["nizka"], pocty["vecer"]["vysoka"]
    if (a + b) == 0 or (c + d) == 0:
        return None

    celkem = a + b + c + d
    r1, r2 = a + b, c + d
    s1, s2 = a + c, b + d
    e_a, e_b = r1 * s1 / celkem, r1 * s2 / celkem
    e_c, e_d = r2 * s1 / celkem, r2 * s2 / celkem
    chi2 = (a - e_a) ** 2 / e_a + (b - e_b) ** 2 / e_b + (c - e_c) ** 2 / e_c + (d - e_d) ** 2 / e_d
    p = chi2_p_hodnota(chi2, 1)

    return {
        "hranice": hranice,
        "odpoledne": pocty["odpoledne"],
        "vecer": pocty["vecer"],
        "odpoledne_podil_nizka": a / (a + b),
        "vecer_podil_nizka": c / (c + d),
        "chi2": chi2,
        "p": p,
    }


def test_markov_1_radu(valid_draws_chrono, celkem_cisel=49, velikost_tahu=6, min_prilezitosti=20):
    """Markovův řetězec 1. řádu. Pro každé 'spouštěcí' číslo n otestuje, jestli
    rozdělení čísel V TAHU HNED PO výskytu n odpovídá teoretickému očekávání
    (každé z 49 čísel má v příštím tahu pravděpodobnost velikost_tahu/celkem_cisel),
    nebo jestli po n padá nějaké číslo neobvykle často/zřídka. Čísla s málo
    příležitostmi (< min_prilezitosti) se přeskakují jako nedostatečná data.
    Vrací (vysledky_na_cislo, vsechny_prechody) — vsechny_prechody je čistě
    popisný žebříček VŠECH pozorovaných konkrétních přechodů n->m, seřazený
    od nejčastějšího (NENÍ samostatně testovaný, u 49×48 možných dvojic by
    to bylo příliš mnoho testů najednou)."""
    n_draws = len(valid_draws_chrono)
    vyskyt_indexy = {cislo: [] for cislo in range(1, celkem_cisel + 1)}
    for idx, draw in enumerate(valid_draws_chrono):
        for cislo in draw:
            vyskyt_indexy[cislo].append(idx)

    prechody_counts = {}
    vysledky = []

    for spoustec in range(1, celkem_cisel + 1):
        indexy = [i for i in vyskyt_indexy[spoustec] if i + 1 < n_draws]
        pocet_prilezitosti = len(indexy)
        if pocet_prilezitosti < min_prilezitosti:
            continue

        pocty_dalsi = {m: 0 for m in range(1, celkem_cisel + 1)}
        for i in indexy:
            for m in valid_draws_chrono[i + 1]:
                pocty_dalsi[m] += 1
                klic = (spoustec, m)
                prechody_counts[klic] = prechody_counts.get(klic, 0) + 1

        ocekavano = pocet_prilezitosti * velikost_tahu / celkem_cisel
        chi2 = sum((pocty_dalsi[m] - ocekavano) ** 2 / ocekavano for m in range(1, celkem_cisel + 1))
        df = celkem_cisel - 1
        p = chi2_p_hodnota(chi2, df)
        vysledky.append({
            "cislo": spoustec,
            "prilezitosti": pocet_prilezitosti,
            "chi2": chi2,
            "df": df,
            "p": p,
        })

    vsechny_prechody = sorted(prechody_counts.items(), key=lambda x: x[1], reverse=True)
    return vysledky, vsechny_prechody


def gapy_vsech_cisel(valid_draws_chrono, celkem_cisel=49):
    """Spočítá gapy (počet tahů mezi po sobě jdoucími výskyty, 0 = padlo ve
    dvou tazích za sebou) pro všechna čísla a vrátí je jako jeden sloučený
    seznam — pro souhrnný test rozdělení gapů napříč celou loterií."""
    vyskyt_indexy = {cislo: [] for cislo in range(1, celkem_cisel + 1)}
    for idx, draw in enumerate(valid_draws_chrono):
        for cislo in draw:
            vyskyt_indexy[cislo].append(idx)

    vsechny_gapy = []
    for cislo in range(1, celkem_cisel + 1):
        indexy = vyskyt_indexy[cislo]
        for i in range(1, len(indexy)):
            vsechny_gapy.append(indexy[i] - indexy[i - 1] - 1)
    return vsechny_gapy


def _nahodny_geometricky(rng, p):
    """Vzorek z geometrického rozdělení (počet neúspěchů před prvním úspěchem,
    podpora 0,1,2,...), bez závislosti na numpy — inverzní transformační
    metoda přes spojité rovnoměrné číslo."""
    u = rng.random()
    return int(math.log(1 - u) / math.log(1 - p))


def _ks_d_statistika(vzorek, p):
    """Pomocná funkce: spočítá KS D-statistiku vzorku proti geometrickému
    rozdělení s parametrem p (sdílená mezi pozorovanými i simulovanými daty)."""
    serazene = sorted(vzorek)
    m = len(serazene)
    d_max = 0.0
    for i, hodnota in enumerate(serazene):
        f_teor = 1 - (1 - p) ** (hodnota + 1)
        d_max = max(d_max, abs((i + 1) / m - f_teor), abs(i / m - f_teor))
    return d_max


def ks_test_geometricke_rozdeleni(gapy, p=6 / 49, max_n=3000, pocet_simulaci=800, seed=999):
    """Jednovýběrový Kolmogorov–Smirnovův test dobré shody: sedí pozorované
    gapy na teoretické geometrické rozdělení (parametr p = pravděpodobnost
    výskytu čísla v jednom tahu), které by mělo platit, pokud jsou výskyty
    čísel nezávislé v čase?

    DŮLEŽITÉ: klasický (asymptotický) vzorec pro KS p-hodnotu je odvozený
    pro SPOJITÁ rozdělení. Geometrické rozdělení je diskrétní, takže by
    klasický vzorec dával systematicky nesprávně nízké p-hodnoty (ověřeno:
    100 % falešných poplachů na datech, kde nulová hypotéza platí). Proto se
    p-hodnota kalibruje Monte Carlo simulací přímo z teoretického rozdělení —
    korektní přístup pro diskrétní data. Kvůli výkonu (i desítky tisíc gapů
    u velkých historií) se vzorek při výpočtu D nahodile omezí na `max_n`."""
    n = len(gapy)
    if n == 0:
        return None

    rng = random.Random(seed)
    vzorek_pro_test = gapy if n <= max_n else rng.sample(gapy, max_n)
    m = len(vzorek_pro_test)

    d_pozorovane = _ks_d_statistika(vzorek_pro_test, p)

    d_simulace = [
        _ks_d_statistika([_nahodny_geometricky(rng, p) for _ in range(m)], p)
        for _ in range(pocet_simulaci)
    ]
    p_hodnota = sum(1 for d in d_simulace if d >= d_pozorovane) / pocet_simulaci

    return {"D": d_pozorovane, "p": p_hodnota, "n": n, "n_pouzito": m}


def mann_kendall_test(sekvence):
    """Mann-Kendallův neparametrický test trendu, počítaný efektivně přes
    Fenwickův strom (O(n log n)) místo hrubé síly O(n²) — důležité pro
    reálné historie o tisících až desetitisících tazích. Testuje, jestli
    v sekvenci existuje monotónní trend v čase (S = počet konkordantních
    mínus diskordantních dvojic, se standardní korekcí na shody)."""
    n = len(sekvence)
    if n < 10:
        return None

    hodnoty_serazene = sorted(set(sekvence))
    index_hodnoty = {h: i + 1 for i, h in enumerate(hodnoty_serazene)}
    m = len(hodnoty_serazene)
    bit = [0] * (m + 1)

    def bit_pridej(i):
        while i <= m:
            bit[i] += 1
            i += i & (-i)

    def bit_soucet(i):
        s = 0
        while i > 0:
            s += bit[i]
            i -= i & (-i)
        return s

    S = 0
    for i in range(n - 1, -1, -1):
        r = index_hodnoty[sekvence[i]]
        pocet_mensich_napravo = bit_soucet(r - 1)
        pocet_celkem_napravo = bit_soucet(m)
        pocet_stejnych_napravo = bit_soucet(r) - bit_soucet(r - 1)
        pocet_vetsich_napravo = pocet_celkem_napravo - bit_soucet(r)
        S += pocet_vetsich_napravo - pocet_mensich_napravo
        bit_pridej(r)

    pocty_shod = {}
    for h in sekvence:
        pocty_shod[h] = pocty_shod.get(h, 0) + 1
    var_S = n * (n - 1) * (2 * n + 5)
    for pocet in pocty_shod.values():
        if pocet > 1:
            var_S -= pocet * (pocet - 1) * (2 * pocet + 5)
    var_S /= 18

    if var_S <= 0:
        return {"S": S, "z": 0.0, "p": 1.0, "tau": 0.0, "n": n}

    if S > 0:
        z = (S - 1) / math.sqrt(var_S)
    elif S < 0:
        z = (S + 1) / math.sqrt(var_S)
    else:
        z = 0.0
    p = 2 * (1 - norm_cdf(abs(z)))
    tau = S / (n * (n - 1) / 2)

    return {"S": S, "z": z, "p": p, "tau": tau, "n": n}


def trend_vyskytu_cisel(valid_draws_chrono, pocet_oken=10, celkem_cisel=49):
    """Pro každé číslo 1-49 rozdělí historii na `pocet_oken` stejně velkých
    (chronologických) časových oken, spočítá relativní četnost čísla v každém
    okně, a Mann-Kendallovým testem zjistí, jestli má tahle četnost v čase
    systematický trend (číslo je dlouhodobě 'na vzestupu' nebo 'na sestupu').
    Vrací (vysledky, pocet_pouzitych_oken)."""
    n = len(valid_draws_chrono)
    if n < pocet_oken * 5:
        return [], 0

    velikost_okna = n // pocet_oken
    okna = [valid_draws_chrono[i:i + velikost_okna] for i in range(0, velikost_okna * pocet_oken, velikost_okna)]
    zbytek = valid_draws_chrono[velikost_okna * pocet_oken:]
    if zbytek:
        okna[-1] = okna[-1] + zbytek  # zbylé tahy připojíme k poslednímu oknu

    frekvence_cisla = {cislo: [] for cislo in range(1, celkem_cisel + 1)}
    for okno in okna:
        pocty = {cislo: 0 for cislo in range(1, celkem_cisel + 1)}
        for draw in okno:
            for cislo in draw:
                pocty[cislo] += 1
        delka = len(okno) if okno else 1
        for cislo in range(1, celkem_cisel + 1):
            frekvence_cisla[cislo].append(pocty[cislo] / delka)

    vysledky = []
    for cislo in range(1, celkem_cisel + 1):
        vysledek_mk_c = mann_kendall_test(frekvence_cisla[cislo])
        if vysledek_mk_c is not None:
            vysledky.append({
                "cislo": cislo,
                "tau": vysledek_mk_c["tau"],
                "z": vysledek_mk_c["z"],
                "p": vysledek_mk_c["p"],
                "serie": frekvence_cisla[cislo],
            })
    return vysledky, len(okna)


# ---------------------------------------------------------------------
# WAVELETOVÁ ANALÝZA (Haarova DWT) — hledá periodické vzorce v čase,
# které monotónní Mann-Kendallův test nezachytí (ten umí jen "roste/klesá",
# ne "kmitá s určitou periodou").
# ---------------------------------------------------------------------
def haar_wavelet_energie_po_urovnich(sekvence):
    """Diskrétní Haarova waveletová transformace (bez závislosti na numpy
    či jiné knihovně). Sekvenci rozloží po úrovních na aproximační a
    detailní koeficienty; pro každou úroveň (škálu) spočítá podíl energie
    (součet čtverců detailních koeficientů) na celkové energii sekvence —
    transformace je ortonormální (dělení sqrt(2)), takže energie se
    zachovává (Parsevalova věta) a podíly lze smysluplně srovnávat.

    Vysoký podíl energie soustředěný na jedné škále znamená, že sekvence
    reálně kmitá s periodou zhruba 2^úroveň kroků — to je jiná otázka než
    "existuje monotónní trend" (Mann-Kendall) a jiná než "je rozdělení
    rovnoměrné" (chí-kvadrát). Vrací None, pokud je dat málo (< 8 bodů).
    Vstupní sekvence se pro výpočet doplní (napravo) průměrnou hodnotou na
    nejbližší mocninu dvou — standardní a neutrální padding, který
    nevkládá žádný umělý trend ani periodicitu."""
    data = list(sekvence)
    n = len(data)
    if n < 8:
        return None

    prumer = sum(data) / n
    dalsi_mocnina = 1
    while dalsi_mocnina < n:
        dalsi_mocnina *= 2
    data = data + [prumer] * (dalsi_mocnina - n)

    celkova_energie = sum(x * x for x in data)
    if celkova_energie == 0:
        return None

    urovne = []
    aktualni = data
    uroven = 1
    while len(aktualni) >= 2:
        priste = []
        detaily = []
        for i in range(0, len(aktualni), 2):
            a, b = aktualni[i], aktualni[i + 1]
            priste.append((a + b) / math.sqrt(2))
            detaily.append((a - b) / math.sqrt(2))
        energie_detailu = sum(d * d for d in detaily)
        urovne.append({
            "uroven": uroven,
            "delka_cyklu": 2 ** uroven,
            "energie_podil": energie_detailu / celkova_energie,
        })
        aktualni = priste
        uroven += 1

    dominantni = max(urovne, key=lambda u: u["energie_podil"]) if urovne else None
    return {"urovne": urovne, "dominantni": dominantni, "n_puvodni": n, "n_doplneno": dalsi_mocnina}


# ---------------------------------------------------------------------
# MONTE CARLO VALIDACE existujících nálezů — nezávislé, simulační ověření
# p-hodnot z asymptotických/aproximativních vzorců (chí-kvadrát, Mann-
# Kendall) a zdroj p-hodnoty pro waveletový nález (ten sám o sobě žádnou
# p-hodnotu nemá).
# ---------------------------------------------------------------------
def monte_carlo_permutace_test(sekvence, statistika_fn, pocet_simulaci=500, seed=777):
    """Obecný permutační Monte Carlo test. Spočítá `statistika_fn` na
    PŮVODNÍM pořadí sekvence (pozorovaná hodnota) a poté `pocet_simulaci`
    krát na náhodně přeházeném pořadí téže sekvence — permutace zachovává
    přesně stejné hodnoty, jen ruší jejich časové pořadí, takže testuje
    nulovou hypotézu "v datech není žádná časová struktura". p-hodnota =
    podíl permutací, kde |statistika| dosáhla nebo přesáhla pozorovanou
    hodnotu, s Laplaceho korekcí (+1/+1), aby p-hodnota nikdy nevyšla
    přesně nula. Používá lokální generátor náhody (neovlivňuje globální
    `random` stav použitý jinde ve skriptu)."""
    stat_pozorovana = statistika_fn(sekvence)
    if stat_pozorovana is None:
        return None
    rng = random.Random(seed)
    kopie = list(sekvence)
    prekroceni = 0
    for _ in range(pocet_simulaci):
        rng.shuffle(kopie)
        stat_sim = statistika_fn(kopie)
        if stat_sim is not None and abs(stat_sim) >= abs(stat_pozorovana):
            prekroceni += 1
    p_mc = (prekroceni + 1) / (pocet_simulaci + 1)
    return {"stat_pozorovana": stat_pozorovana, "p_mc": p_mc, "pocet_simulaci": pocet_simulaci}


def monte_carlo_validace_chi2(total_draws, pozorovany_chi2, celkem_cisel=49, pocet_v_tahu=6, seed=2024):
    """Generativní (ne permutační) Monte Carlo validace chí-kvadrát testu
    rovnoměrnosti: nasimuluje `total_draws` SKUTEČNĚ férových losování
    (`pocet_v_tahu` čísel z `celkem_cisel` bez opakování, čistě uniformní
    náhoda) a pro každou simulaci přepočítá tutéž chí-kvadrát statistiku
    jako na reálných datech. p-hodnota = podíl simulací, kde simulovaná
    statistika dosáhla nebo přesáhla tu pozorovanou — nezávislé, čistě
    simulační ověření, že asymptotický chí-kvadrát vzorec (df=48) dává pro
    tenhle konkrétní rozsah dat rozumnou p-hodnotu. Počet simulací se
    adaptivně snižuje s velikostí historie, aby výpočet zůstal v rozumném
    čase i u tisíců tahů (stejný princip jako u KS testu gapů výše)."""
    if total_draws <= 0:
        return None
    pocet_simulaci = max(100, min(500, int(2_000_000 / total_draws)))
    rng = random.Random(seed)
    ocekavana = total_draws * pocet_v_tahu / celkem_cisel
    populace = list(range(1, celkem_cisel + 1))
    prekroceni = 0
    for _ in range(pocet_simulaci):
        pocty_sim = [0] * (celkem_cisel + 1)
        for _ in range(total_draws):
            for cislo in rng.sample(populace, pocet_v_tahu):
                pocty_sim[cislo] += 1
        chi2_sim = sum(
            (pocty_sim[n] - ocekavana) ** 2 / ocekavana
            for n in range(1, celkem_cisel + 1)
        )
        if chi2_sim >= pozorovany_chi2:
            prekroceni += 1
    p_mc = (prekroceni + 1) / (pocet_simulaci + 1)
    return {"p_mc": p_mc, "pocet_simulaci": pocet_simulaci}


def monte_carlo_nejcastejsi_ctverice(total_draws, pozorovany_max_pocet, pocet_v_tahu=6, celkem_cisel=49, seed=4040):
    """Look-elsewhere Monte Carlo validace pro 'nejčastější čtveřici v historii'
    — stejný princip jako u bodu zlomu. Z C(49,4)=211 876 možných čtveřic
    prakticky JISTĚ nějaká vyjde jako 'nejčastější' i v naprosto férové
    loterii — otázka je, jak vysoký počet výskytů by tahle náhodná 'výherkyně
    závodu' typicky měla. Nasimuluje `total_draws` férových losování a pro
    každou simulaci najde NEJVYŠŠÍ počet výskytů libovolné jedné čtveřice —
    to samé, co se měří na reálných datech. p-hodnota = podíl simulací, kde
    tenhle maximální počet dosáhl nebo přesáhl pozorovanou hodnotu. Počet
    simulací je nutně malý (běh je výpočetně náročný), ale i pár desítek
    stačí na hrubý, ale poctivý odhad řádu velikosti."""
    if total_draws <= 0:
        return None
    pocet_simulaci = max(8, min(30, int(300_000 / total_draws)))
    rng = random.Random(seed)
    populace = list(range(1, celkem_cisel + 1))
    prekroceni = 0
    maxima_simulaci = []
    for _ in range(pocet_simulaci):
        sim_draws = [sorted(rng.sample(populace, pocet_v_tahu)) for _ in range(total_draws)]
        q_dict_sim = build_counts_4(sim_draws)
        max_sim = max(q_dict_sim.values()) if q_dict_sim else 0
        maxima_simulaci.append(max_sim)
        if max_sim >= pozorovany_max_pocet:
            prekroceni += 1
    p_mc = (prekroceni + 1) / (pocet_simulaci + 1)
    return {
        "p_mc": p_mc,
        "pocet_simulaci": pocet_simulaci,
        "prumer_simulaci": sum(maxima_simulaci) / len(maxima_simulaci),
        "min_simulaci": min(maxima_simulaci),
        "max_simulaci": max(maxima_simulaci),
    }


def build_counts_5(matrix_sample):
    """Spočítá výskyty všech PĚTIC čísel — doplněk k build_counts_4
    (čtveřice). Z každého 6-číselného tahu vzniká C(6,5)=6 pětic. Možných
    pětic z 49 čísel je celkem C(49,5)=1 906 884 — ještě víc než 211 876
    čtveřic, takže "nejčastější pětice" je nutné posuzovat s ještě větší
    opatrností (viz Monte Carlo srovnání níže)."""
    q_dict = {}
    for draw in matrix_sample:
        for i in range(6):
            for j in range(i + 1, 6):
                for k in range(j + 1, 6):
                    for l in range(k + 1, 6):
                        for m in range(l + 1, 6):
                            petice = (draw[i], draw[j], draw[k], draw[l], draw[m])
                            q_dict[petice] = q_dict.get(petice, 0) + 1
    return q_dict


def monte_carlo_nejcastejsi_petice(total_draws, pozorovany_max_pocet, pocet_v_tahu=6, celkem_cisel=49, seed=5050):
    """Look-elsewhere Monte Carlo validace pro 'nejčastější pětici v historii'
    — stejný princip jako u čtveřic a bodu zlomu, jen pro C(49,5)=1 906 884
    možných pětic (ještě větší prostor kandidátů)."""
    if total_draws <= 0:
        return None
    pocet_simulaci = max(6, min(20, int(200_000 / total_draws)))
    rng = random.Random(seed)
    populace = list(range(1, celkem_cisel + 1))
    prekroceni = 0
    maxima_simulaci = []
    for _ in range(pocet_simulaci):
        sim_draws = [sorted(rng.sample(populace, pocet_v_tahu)) for _ in range(total_draws)]
        q_dict_sim = build_counts_5(sim_draws)
        max_sim = max(q_dict_sim.values()) if q_dict_sim else 0
        maxima_simulaci.append(max_sim)
        if max_sim >= pozorovany_max_pocet:
            prekroceni += 1
    p_mc = (prekroceni + 1) / (pocet_simulaci + 1)
    return {
        "p_mc": p_mc,
        "pocet_simulaci": pocet_simulaci,
        "prumer_simulaci": sum(maxima_simulaci) / len(maxima_simulaci),
        "min_simulaci": min(maxima_simulaci),
        "max_simulaci": max(maxima_simulaci),
    }


def _lehka_prechodova_analyza(draws):
    """Odlehčená verze Markov přechodové analýzy — jen přechody (n,m)->počet
    a příležitosti na číslo, BEZ plného chí-kvadrát testu. Používá se
    výhradně pro Monte Carlo kalibraci níže, kde se to musí spočítat
    mnohokrát rychle."""
    prechody = {}
    prilezitosti = {c: 0 for c in range(1, 50)}
    for i in range(len(draws) - 1):
        for n in draws[i]:
            prilezitosti[n] += 1
            for m in draws[i + 1]:
                klic = (n, m)
                prechody[klic] = prechody.get(klic, 0) + 1
    return prechody, prilezitosti


def _pocet_vyznamnych_prechodu(cisla, prechody, prilezitosti, min_prilezitosti=20):
    """Pro danou sadu čísel spočítá (argmax přechod + Poissonův test + BH
    korekce napříč nimi) a vrátí, kolik z nich vyšlo významných — stejný
    postup, jaký report používá v tabulkách 'Nejsilnější přechod'."""
    p_hodnoty = []
    for cislo in cisla:
        kandidati = [(m, pocet) for (n_odkud, m), pocet in prechody.items() if n_odkud == cislo]
        if not kandidati or prilezitosti.get(cislo, 0) < min_prilezitosti:
            continue
        kandidati.sort(key=lambda x: -x[1])
        _, nejlepsi_pocet = kandidati[0]
        ocekavano = prilezitosti[cislo] * 6 / 49
        p = poisson_p_hodnota_dvoustranna(nejlepsi_pocet, ocekavano)
        p_hodnoty.append((f"{cislo}", p))
    if not p_hodnoty:
        return 0, 0
    bh = benjamini_hochberg(p_hodnoty)
    return sum(1 for r in bh if r["vyznamne"]), len(p_hodnoty)


def monte_carlo_pocet_vyznamnych_prechodu(delka_retezce, pocet_cisel, pozorovany_pocet_vyznamnych, seed=6060):
    """Look-elsewhere Monte Carlo kalibrace pro '(argmax přechod + Poissonův
    test + BH) pro N čísel najednou'. Tenhle postup pro KAŽDÉ číslo vybírá
    NEJSILNĚJŠÍ z 48 možných cílů, a teprve ten testuje — samotná BH korekce
    napříč N čísly tenhle vnitřní 48-cestný výběr nekoriguje, takže i u
    čistě férové loterie vychází "významných" čísel systematicky víc, než
    by se čekalo. Nasimuluje `delka_retezce` férových tahů, aplikuje STEJNÝ
    postup na `pocet_cisel` náhodně vybraných čísel, a opakuje — p-hodnota =
    podíl simulací, kde počet 'významných' dosáhl nebo přesáhl pozorovanou
    hodnotu. Simulace jsou rychlé (odlehčená verze bez chí-kvadrátu), takže
    jde použít slušný počet i pro delší řetězce."""
    if delka_retezce <= 0 or pocet_cisel <= 0:
        return None
    pocet_simulaci = max(60, min(300, int(3_000_000 / delka_retezce)))
    rng = random.Random(seed)
    populace = list(range(1, 50))
    prekroceni = 0
    vysledky_simulaci = []
    for _ in range(pocet_simulaci):
        sim_draws = [rng.sample(populace, 6) for _ in range(delka_retezce)]
        prechody, prilezitosti = _lehka_prechodova_analyza(sim_draws)
        cilova_cisla = rng.sample(populace, pocet_cisel)
        pocet_vyz, _ = _pocet_vyznamnych_prechodu(cilova_cisla, prechody, prilezitosti)
        vysledky_simulaci.append(pocet_vyz)
        if pocet_vyz >= pozorovany_pocet_vyznamnych:
            prekroceni += 1
    p_mc = (prekroceni + 1) / (pocet_simulaci + 1)
    return {
        "p_mc": p_mc,
        "pocet_simulaci": pocet_simulaci,
        "prumer_simulaci": sum(vysledky_simulaci) / len(vysledky_simulaci),
    }


# ---------------------------------------------------------------------
# BACKTESTING (walk-forward): funguje strategie líp než náhoda?
# ---------------------------------------------------------------------
def _prumer(sez):
    return sum(sez) / len(sez)


def _rozptyl(sez):
    if len(sez) <= 1:
        return 0.0
    m = _prumer(sez)
    return sum((x - m) ** 2 for x in sez) / (len(sez) - 1)


def z_test_dvou_vyberu(vzorek1, vzorek2):
    """Dvouvýběrový z-test (Welchova aproximace, platná pro slušně velké vzorky).
    Vrací (průměr1, průměr2, z, p)."""
    n1, n2 = len(vzorek1), len(vzorek2)
    m1, m2 = _prumer(vzorek1), _prumer(vzorek2)
    v1, v2 = _rozptyl(vzorek1), _rozptyl(vzorek2)
    se = math.sqrt(v1 / n1 + v2 / n2)
    if se == 0:
        return m1, m2, 0.0, 1.0
    z = (m1 - m2) / se
    p = 2 * (1 - norm_cdf(abs(z)))
    return m1, m2, z, p


def vyber_hybrid_hot_cold(hot_list, cold_list, cilova_velikost=8):
    """Kombinovaná strategie: polovina nejžhavějších (nejčastějších) čísel +
    polovina nejchladnějších (nejdéle nepadlých) čísel. Both listy jsou
    seřazené od 'nejvíc' po 'nejmíň', takže se berou první prvky z každého."""
    pulka = cilova_velikost // 2
    vybrane = []
    for n in hot_list:
        if len(vybrane) >= pulka:
            break
        if n not in vybrane:
            vybrane.append(n)
    for n in cold_list:
        if len(vybrane) >= cilova_velikost:
            break
        if n not in vybrane:
            vybrane.append(n)
    # záložní dorovnání, kdyby se hot/cold nečekaně překrývaly
    if len(vybrane) < cilova_velikost:
        for n in hot_list:
            if n not in vybrane:
                vybrane.append(n)
            if len(vybrane) >= cilova_velikost:
                break
    return vybrane[:cilova_velikost]


def turnaj_strategii(valid_draws_chrono, min_historie=200, krok=50, cilova_velikost=8, seed=12345):
    """Walk-forward turnaj. V každém kroku t se JEN z dat do t-1 (frekvence,
    gapy i vazby přírůstkově, žádný únik informací z budoucnosti) spočítá
    5 konkurenčních strategií a porovná se skutečným tahem t:
      - strukturovaná (trojice+dvojice+sólo, stávající přístup)
      - čistě hot (nejčastější čísla)
      - čistě cold (nejdéle nepadlá čísla)
      - hybrid hot+cold (polovina nejžhavějších + polovina nejchladnějších)
      - čistě náhodný výběr (kontrolní skupina)
    Vrací slovník nazev_strategie -> seznam počtu trefených čísel (stejné
    kontrolní body pro všech 5, takže srovnání je čestné/spárované)."""
    n = len(valid_draws_chrono)
    if n <= min_historie:
        return None

    rng = random.Random(seed)

    running_counts = {num: 0 for num in range(1, 50)}
    last_vyskyt = {num: -1 for num in range(1, 50)}
    for idx in range(min_historie):
        for num in valid_draws_chrono[idx]:
            running_counts[num] += 1
            last_vyskyt[num] = idx

    running_p, running_t = build_counts(valid_draws_chrono[:min_historie])

    # running_prechody: (n_odkud, m_kam) -> počet, pro Markov signál kitchen
    # sink modelu níže — přechody mezi KAŽDÝMI dvěma po sobě jdoucími tahy
    # až do min_historie (bez úniku informací z budoucnosti).
    running_prechody = {}
    for idx in range(1, min_historie):
        for n_odkud in valid_draws_chrono[idx - 1]:
            for m_kam in valid_draws_chrono[idx]:
                klic = (n_odkud, m_kam)
                running_prechody[klic] = running_prechody.get(klic, 0) + 1

    zpracovano_do = min_historie

    vysledky = {
        "strukturovana": [],
        "ciste_hot": [],
        "ciste_cold": [],
        "hybrid_hot_cold": [],
        "kitchen_sink": [],
        "nahoda": [],
    }

    for t in range(min_historie, n, krok):
        if t > zpracovano_do:
            nove = valid_draws_chrono[zpracovano_do:t]
            p_add, t_add = build_counts(nove)
            for k, v in p_add.items():
                running_p[k] = running_p.get(k, 0) + v
            for k, v in t_add.items():
                running_t[k] = running_t.get(k, 0) + v
            for idx in range(zpracovano_do, t):
                for num in valid_draws_chrono[idx]:
                    running_counts[num] += 1
                    last_vyskyt[num] = idx
                if idx >= 1:
                    for n_odkud in valid_draws_chrono[idx - 1]:
                        for m_kam in valid_draws_chrono[idx]:
                            klic = (n_odkud, m_kam)
                            running_prechody[klic] = running_prechody.get(klic, 0) + 1
            zpracovano_do = t

        hot_t = [num for num, _ in sorted(running_counts.items(), key=lambda x: x[1], reverse=True)]
        delayed_t = [
            num
            for num, _ in sorted(
                ((num, (t - 1 - last_vyskyt[num]) if last_vyskyt[num] >= 0 else t) for num in range(1, 50)),
                key=lambda x: x[1],
                reverse=True,
            )
        ]

        skutecny_tah = set(valid_draws_chrono[t])

        vyber_struktura, _, _, _ = vyber_z_vazeb(running_p, running_t, hot_t, delayed_t, cilova_velikost)
        vysledky["strukturovana"].append(len(set(vyber_struktura) & skutecny_tah))

        vyber_hot = hot_t[:cilova_velikost]
        vysledky["ciste_hot"].append(len(set(vyber_hot) & skutecny_tah))

        vyber_cold = delayed_t[:cilova_velikost]
        vysledky["ciste_cold"].append(len(set(vyber_cold) & skutecny_tah))

        vyber_hybrid = vyber_hybrid_hot_cold(hot_t, delayed_t, cilova_velikost)
        vysledky["hybrid_hot_cold"].append(len(set(vyber_hybrid) & skutecny_tah))

        # -- kitchen sink: kombinace frekvence + gapu + Markov přechodu ze
        # SOUČASNÉHO tahu (t-1) do kandidáta — pořadový součet tří signálů,
        # bez ladění vah (aby se předešlo přeučení na historii). Pouze data
        # do t-1 (žádný únik informací z budoucnosti).
        predchozi_tah = valid_draws_chrono[t - 1]
        prechod_skore = {
            m: sum(running_prechody.get((n_odkud, m), 0) for n_odkud in predchozi_tah)
            for m in range(1, 50)
        }
        poradi_hot = {num: i for i, num in enumerate(hot_t)}
        poradi_cold = {num: i for i, num in enumerate(delayed_t)}
        poradi_prechod = {
            num: i for i, (num, _) in enumerate(
                sorted(prechod_skore.items(), key=lambda x: x[1], reverse=True)
            )
        }
        kombinovane_poradi = sorted(
            range(1, 50),
            key=lambda num: poradi_hot[num] + poradi_cold[num] + poradi_prechod[num],
        )
        vyber_kitchen_sink = kombinovane_poradi[:cilova_velikost]
        vysledky["kitchen_sink"].append(len(set(vyber_kitchen_sink) & skutecny_tah))

        vyber_nahoda = rng.sample(range(1, 50), cilova_velikost)
        vysledky["nahoda"].append(len(set(vyber_nahoda) & skutecny_tah))

    return vysledky


def benjamini_hochberg(p_hodnoty):
    """Benjamini-Hochbergova korekce mnohonásobného testování (FDR, alfa=0,05).
    Vstup: seznam (název, p_hodnota). Výstup: seznam řádků seřazený od
    nejmenší p-hodnoty, každý s upravenou p-hodnotou a příznakem významnosti
    PO korekci — bez ní roste riziko, že se při desítkách testů něco
    'objeví' čistě náhodou (viz poznámka u chí-kvadrát testu)."""
    serazene = sorted(p_hodnoty, key=lambda x: x[1])
    m = len(serazene)
    upravene = [None] * m
    min_tak_daleko = 1.0
    for i in range(m - 1, -1, -1):
        _, p = serazene[i]
        rank = i + 1
        adjusted = min(min_tak_daleko, p * m / rank)
        upravene[i] = adjusted
        min_tak_daleko = adjusted

    vysledek = []
    for i, (nazev, p) in enumerate(serazene):
        vysledek.append({
            "nazev": nazev,
            "p": p,
            "p_upravena": upravene[i],
            "vyznamne": upravene[i] < 0.05,
        })
    return vysledek


# ---------------------------------------------------------------------
# ANALÝZA VLASTNÍCH SKUPIN (Maxa Kombi / Kombi Plus) — historická
# četnost + Poissonův test + BH korekce. Viz VLASTNI_SKUPINY nahoře.
# ---------------------------------------------------------------------
def over_pravdepodobnost_skupiny(pocet_cisel_ve_skupine):
    """Teoretická pravděpodobnost, že VŠECHNA čísla dané skupiny (velikost
    1 až 5 — sólo/dvojice/trojice/čtveřice/pětice) padnou společně mezi 6
    taženými čísly z 49 v jednom tahu. To je přesně mechanika, na které
    stojí výhra jednotlivé skupiny v Maxa Kombi/Kombi Plus. Vzorec:
    C(49-k, 6-k) / C(49, 6), kde k = velikost skupiny."""
    k = pocet_cisel_ve_skupine
    if k < 1 or k > 6:
        return None
    return math.comb(49 - k, 6 - k) / math.comb(49, 6)


def _log_pmf_poisson(k, lam):
    return -lam + k * math.log(lam) - math.lgamma(k + 1)


def poisson_p_hodnota_dvoustranna(pozorovano, ocekavano):
    """Dvoustranná p-hodnota pro řídký (Poissonův) jev: pravděpodobnost,
    že by Poissonova náhodná veličina se STEJNÝM průměrem (ocekavano)
    vyšla se stejnou nebo nižší pravděpodobností, jako je pozorovaná
    hodnota — sečteno přes všechna k s pravděpodobností <= pravděpodobnosti
    pozorované hodnoty (standardní definice dvoustranné p-hodnoty pro
    diskrétní rozdělení, žádná závislost na scipy)."""
    if ocekavano is None or ocekavano <= 0:
        return None
    log_p_pozorovano = _log_pmf_poisson(round(pozorovano), ocekavano)
    p_celkem = 0.0
    horni_hranice = int(ocekavano * 8) + 100
    for k in range(horni_hranice):
        lp = _log_pmf_poisson(k, ocekavano)
        if lp <= log_p_pozorovano + 1e-9:
            p_celkem += math.exp(lp)
    return min(p_celkem, 1.0)


def analyzuj_vlastni_skupiny(skupiny_dict, matrix_all_draws, total_draws):
    """Pro každou uživatelem zadanou skupinu (Kombi/Kombi Plus mechanika —
    skupina vyhrává SAMA ZA SEBE, pokud VŠECHNA její čísla padnou v jednom
    tahu) spočítá: kolikrát padla společně v CELÉ historii, kolikrát by se
    to čekalo při čistě férové náhodě, a Poissonovu p-hodnotu téhle
    odchylky. Nakonec aplikuje BH korekci NAPŘÍČ VŠEMI zadanými skupinami
    najednou (mnohonásobné testování — čím víc skupin zadáš, tím přísnější
    práh na to, aby některá vyšla jako "významná" právem, ne jen náhodou).
    Vrací seznam výsledků seřazený od nejvýznamnější odchylky."""
    if not skupiny_dict:
        return []

    mnoziny_tahu = [set(d) for d in matrix_all_draws]
    vysledky = []
    for jmeno, cisla in skupiny_dict.items():
        k = len(cisla)
        typ = {1: "sólo", 2: "dvojice", 3: "trojice", 4: "čtveřice", 5: "pětice"}.get(k, f"{k}-tice")
        mnozina = set(cisla)
        hit_count = sum(1 for d in mnoziny_tahu if mnozina <= d)
        p_teor = over_pravdepodobnost_skupiny(k)
        if p_teor is None:
            continue
        ocekavano = total_draws * p_teor
        p_hodnota = poisson_p_hodnota_dvoustranna(hit_count, ocekavano)
        vysledky.append({
            "jmeno": jmeno,
            "cisla": sorted(cisla),
            "typ": typ,
            "pozorovano": hit_count,
            "ocekavano": ocekavano,
            "p": p_hodnota,
        })

    p_hodnoty_pro_bh = [(v["jmeno"], v["p"]) for v in vysledky if v["p"] is not None]
    bh_vysledky = benjamini_hochberg(p_hodnoty_pro_bh) if p_hodnoty_pro_bh else []
    bh_lookup = {r["nazev"]: r for r in bh_vysledky}
    for v in vysledky:
        r_bh = bh_lookup.get(v["jmeno"])
        v["p_upravene"] = r_bh["p_upravena"] if r_bh else None
        v["vyznamne"] = r_bh["vyznamne"] if r_bh else False

    vysledky.sort(key=lambda v: (v["p_upravene"] if v["p_upravene"] is not None else 2.0))
    return vysledky


# ---------------------------------------------------------------------
# KOMBINATORICKÉ / REDUKČNÍ NÁSTROJE (organizace tiketů, ne predikce)
# ---------------------------------------------------------------------
def delta_reprezentace(cisla):
    """Delty (rozdíly mezi sousedními čísly v seřazené skupině).
    delta[0] = vzdálenost prvního čísla od 0."""
    serazena = sorted(cisla)
    delty = [serazena[0]]
    for i in range(1, len(serazena)):
        delty.append(serazena[i] - serazena[i - 1])
    return delty


def prumerne_delty_historie(valid_draws_chrono):
    """Průměrné delty na jednotlivých pozicích (1.-6. číslo) napříč celou historií."""
    soucty = [0] * 6
    for draw in valid_draws_chrono:
        for i, d in enumerate(delta_reprezentace(draw)):
            soucty[i] += d
    n = len(valid_draws_chrono)
    return [s / n for s in soucty] if n else [0] * 6


def konvergence_delt(recent_first_matrix, total_draws, teoreticka_hodnota=50 / 7):
    """Spočítá průměrné delty pro rostoucí velikosti vzorku (posledních N
    tahů) — ukazuje, jestli se s přibývajícími daty průměr 'usazuje' kolem
    teoretické hodnoty, nebo se chová jinak. Vrací seřazený seznam řádků
    (velikost, delty_na_pozici, prumerna_absolutni_odchylka_od_teorie)."""
    kandidati = [100, 200, 500, 1000, 2000, 5000, 10000, 20000]
    velikosti = sorted({v for v in kandidati if v <= total_draws} | {total_draws})

    vysledky = []
    for velikost in velikosti:
        if velikost < 10:
            continue
        podmnozina = recent_first_matrix[:velikost]
        delty = prumerne_delty_historie(podmnozina)
        prumerna_odchylka = sum(abs(d - teoreticka_hodnota) for d in delty) / len(delty)
        vysledky.append({
            "velikost": velikost,
            "je_cela_historie": velikost == total_draws,
            "delty": delty,
            "prumerna_odchylka": prumerna_odchylka,
        })
    return vysledky


def plne_kolo(cisla, velikost_tiketu=6):
    """Plné kolo: úplně všechny kombinace dané velikosti z `cisla`.
    Matematická garance: pokud je všech `velikost_tiketu` vylosovaných čísel
    mezi `cisla`, alespoň jeden tiket je plný zásah."""
    return [list(k) for k in itertools.combinations(sorted(cisla), velikost_tiketu)]


def zkracene_kolo(cisla, min_shoda=4, velikost_tiketu=6):
    """Zkrácené (abbreviated) kolo — greedy pokrývací algoritmus.
    Garance: pokud padne alespoň `min_shoda` čísel z `cisla`, je zaručeno, že
    alespoň jeden vygenerovaný tiket obsahuje minimálně `min_shoda` z nich.
    Greedy algoritmus negarantuje teoreticky nejmenší možný počet tiketů, ale
    korektně garantuje pokrytí (standardní přístup pro kolové systémy)."""
    cisla_sorted = sorted(cisla)
    vsechny_podmnoziny = set(itertools.combinations(cisla_sorted, min_shoda))
    nepokryte = set(vsechny_podmnoziny)
    mozne_tikety = list(itertools.combinations(cisla_sorted, velikost_tiketu))

    tikety = []
    while nepokryte:
        nejlepsi_tiket, nejvic_pokryti = None, -1
        for tiket in mozne_tikety:
            pokryte = sum(1 for sub in itertools.combinations(tiket, min_shoda) if sub in nepokryte)
            if pokryte > nejvic_pokryti:
                nejvic_pokryti, nejlepsi_tiket = pokryte, tiket
        if nejlepsi_tiket is None or nejvic_pokryti <= 0:
            break
        tikety.append(list(nejlepsi_tiket))
        for sub in itertools.combinations(nejlepsi_tiket, min_shoda):
            nepokryte.discard(sub)
    return tikety


def teoreticke_rozlozeni_souctu(n=6, celkem_cisel=49):
    """Teoretický průměr a směrodatná odchylka součtu `n` čísel tažených
    bez opakování z {1,...,celkem_cisel}, spočítáno přesně z kombinatoriky
    (ne simulací)."""
    prumer_cisla = (celkem_cisel + 1) / 2
    prumer_souctu = n * prumer_cisla
    rozptyl_populace = (celkem_cisel ** 2 - 1) / 12
    rozptyl_souctu = n * rozptyl_populace * (celkem_cisel - n) / (celkem_cisel - 1)
    return prumer_souctu, math.sqrt(rozptyl_souctu)


def rozlozeni_sudych(n=6, celkem_cisel=49, pocet_sudych_v_poolu=24):
    """Přesné hypergeometrické rozdělení počtu sudých čísel v tahu."""
    pocet_lichych_v_poolu = celkem_cisel - pocet_sudych_v_poolu
    celkem_kombinaci = math.comb(celkem_cisel, n)
    rozlozeni = {}
    for k in range(n + 1):
        if k <= pocet_sudych_v_poolu and (n - k) <= pocet_lichych_v_poolu:
            rozlozeni[k] = (
                math.comb(pocet_sudych_v_poolu, k) * math.comb(pocet_lichych_v_poolu, n - k)
            ) / celkem_kombinaci
    return rozlozeni


def pravdepodobnost_vyhry(celkem_cisel=49, velikost_tahu=6, velikost_tiketu=6):
    """Přesná hypergeometrická pravděpodobnost, že tiket o `velikost_tiketu`
    číslech trefí právě k z `velikost_tahu` vytažených čísel, pro k=0..min.
    Univerzálně platný matematický výsledek — nezávisí na žádných datech,
    jen na velikosti čísla a tiketu."""
    celkem_kombinaci = math.comb(celkem_cisel, velikost_tahu)
    max_k = min(velikost_tiketu, velikost_tahu)
    tabulka = {}
    for k in range(max_k + 1):
        pocet = math.comb(velikost_tahu, k) * math.comb(celkem_cisel - velikost_tahu, velikost_tiketu - k)
        tabulka[k] = pocet / celkem_kombinaci
    return tabulka


def ocekavana_hodnota_sazky(tabulka_pravdepodobnosti, cena_tiketu, vyhry_podle_poctu_trefenych):
    """Spočítá očekávanou hodnotu (EV) jednoho tiketu: součet (pravděpodobnost
    × výhra) přes všechny možné počty trefených čísel, mínus cena tiketu.
    `vyhry_podle_poctu_trefenych` je slovník {pocet_trefenych: vyhra_v_Kc}
    (chybějící klíče = výhra 0 Kč). Vrací None, pokud cena_tiketu není zadaná."""
    if not cena_tiketu:
        return None
    ocekavana_vyhra = sum(
        p * vyhry_podle_poctu_trefenych.get(k, 0) for k, p in tabulka_pravdepodobnosti.items()
    )
    return {
        "ocekavana_vyhra": ocekavana_vyhra,
        "cena_tiketu": cena_tiketu,
        "ev": ocekavana_vyhra - cena_tiketu,
        "navratnost_procenta": (ocekavana_vyhra / cena_tiketu * 100) if cena_tiketu else None,
    }


def zhodnot_tiket_vyvazenost(tiket, prumer_souctu, smerodatna_souctu, rozlozeni_sudych_dict, prah_pravdepodobnosti=0.08):
    """Popisné (ne prediktivní) vyhodnocení, zda tiket sedí do 'typického'
    rozsahu součtu (±1 směrodatná odchylka) a má běžný poměr sudá/lichá."""
    soucet = sum(tiket)
    pocet_sudych = sum(1 for n in tiket if n % 2 == 0)
    v_rozsahu_souctu = abs(soucet - prumer_souctu) <= smerodatna_souctu
    pravdepodobnost_sudych = rozlozeni_sudych_dict.get(pocet_sudych, 0.0)
    typicka_parita = pravdepodobnost_sudych >= prah_pravdepodobnosti
    return {
        "soucet": soucet,
        "pocet_sudych": pocet_sudych,
        "v_rozsahu_souctu": v_rozsahu_souctu,
        "pravdepodobnost_sudych": pravdepodobnost_sudych,
        "vyvazeny": v_rozsahu_souctu and typicka_parita,
    }


# ---------------------------------------------------------------------
# GRAFICKÝ HTML REPORT
# Barva "kuličky" čísla vždy znamená totéž napříč celým reportem:
# trojice / dvojice / sólo (dlouho nepadlé) / doplněk (nejčastější).
# ---------------------------------------------------------------------
# ---------------------------------------------------------------------
# PŘECHODY ODPOLEDNE vs. VEČER — srovnání přechodových matic
# Metoda: pro každý typ tahu se spočítá matice přechodů "číslo a v předchozím
# tahu -> číslo b v následujícím tahu" (49×49), případně agregovaná do
# LOGICKÝCH SEKCÍ (PRECHODY_SEKCE). Rozdíl mezi odpoledními a večerními
# přechody se testuje PERMUTAČNĚ: dvojice (předchozí tah, následující tah)
# zůstávají celé, jen se náhodně přehazují štítky odpoledne/večer. Tak vzniká
# přesné nulové rozdělení bez asymptotických předpokladů (dvojice čísel
# v jednom páru tahů jsou závislé, chí² by tu neplatilo). Omnibus p-hodnota
# (součet z²) odpovídá na otázku "liší se matice jako celek?", max-|z|
# (maxT) dává p-hodnotu KAŽDÉ konkrétní buňky už korigovanou na mnohonásobné
# testování napříč všemi buňkami (FWER).
# ---------------------------------------------------------------------
def _popcount(x):
    return x.bit_count()


def _masky_dvojic(dvojice):
    """Pro každé číslo a: bitová maska dvojic, kde a bylo v PŘEDCHOZÍM tahu;
    pro každé b: maska dvojic, kde b bylo v NÁSLEDUJÍCÍM tahu."""
    n = len(dvojice)
    pred = [bytearray((n >> 3) + 1) for _ in range(50)]
    nasl = [bytearray((n >> 3) + 1) for _ in range(50)]
    for k, (p, q) in enumerate(dvojice):
        bit = 1 << (k & 7)
        for c in p:
            pred[c][k >> 3] |= bit
        for c in q:
            nasl[c][k >> 3] |= bit
    return ([int.from_bytes(x, "little") for x in pred],
            [int.from_bytes(x, "little") for x in nasl])


def _maska_z_indexu(indexy, n):
    ba = bytearray((n >> 3) + 1)
    for k in indexy:
        ba[k >> 3] |= 1 << (k & 7)
    return int.from_bytes(ba, "little")


def _sestav_dvojice_prechodu(times, rezim, jen_stridani, od_prvniho_odpoledne):
    """Vrátí (odp, vec) jako seznamy dvojic INDEXŮ tahů (předchozí, následující).
    rezim 'cilovy': sousední tahy (i, i+1) zařazené podle času CÍLOVÉHO tahu
      (-> odpoledne = přechod z předchozího večera; -> večer = z odpoledne).
    rezim 'stejny': řetězec jen odpoledních (odp->další odp) a zvlášť jen
      večerních (več->další več) tahů."""
    start = 0
    if od_prvniho_odpoledne and "odpoledne" in times:
        start = times.index("odpoledne")
    odp, vec = [], []
    if rezim == "cilovy":
        for i in range(start, len(times) - 1):
            t0, t1 = times[i], times[i + 1]
            if t1 not in ("odpoledne", "vecer") or t0 not in ("odpoledne", "vecer"):
                continue
            if jen_stridani and t0 == t1:
                continue
            (odp if t1 == "odpoledne" else vec).append((i, i + 1))
    else:
        idx_o = [i for i in range(start, len(times)) if times[i] == "odpoledne"]
        idx_v = [i for i in range(start, len(times)) if times[i] == "vecer"]
        odp = list(zip(idx_o, idx_o[1:]))
        vec = list(zip(idx_v, idx_v[1:]))
    return odp, vec


def _mapa_sekci(sekce):
    mapa = [-1] * 50
    for si, cisla in enumerate(sekce):
        for c in cisla:
            if 1 <= c <= 49 and mapa[c] == -1:
                mapa[c] = si
    return mapa


def analyzuj_prechody_odpoledne_vecer(draws, times, rezim, sekce_schemata,
                                      jen_stridani=True, od_prvniho_odpoledne=True,
                                      pocet_simulaci=200, top_n=15, seed=8080):
    """Nulové rozdělení = SIMULACE FÉROVÉ LOTERIE: stejná struktura historie
    (stejné časy odpoledne/večer, stejné dvojice tahů), ale tahy nahrazené
    náhodnými 6 z 49. Každá simulace dá omnibus statistiku, max-|z| i
    odchylky od nezávislosti — přesně tytéž veličiny jako na reálných datech.
    (Prosté přehazování štítků odpoledne/večer by tu bylo zavádějící: sousední
    dvojice sdílejí tah, pravidelné střídání štítků má menší rozptyl než
    náhodné přehození, a p-hodnoty by vycházely uměle vysoké.)"""
    idx_odp, idx_vec = _sestav_dvojice_prechodu(times, rezim, jen_stridani, od_prvniho_odpoledne)
    nA, nB = len(idx_odp), len(idx_vec)
    if nA < 200 or nB < 200:
        return None
    idx_vse = idx_odp + idx_vec
    N = nA + nB
    maskaA = (1 << nA) - 1
    maskaB = ((1 << N) - 1) ^ maskaA
    cells = [(a, b) for a in range(1, 50) for b in range(1, 50)]

    def pocty(dvojice):
        pred, nasl = _masky_dvojic(dvojice)
        cA, cB = [], []
        for a, b in cells:
            m = pred[a] & nasl[b]
            cA.append(_popcount(m & maskaA))
            cB.append(_popcount(m & maskaB))
        return cA, cB

    sch = []
    for nazev, sekce in sekce_schemata.items():
        mapa = _mapa_sekci(sekce)
        k = len(sekce)
        cell_to_sec = [(mapa[a] * k + mapa[b]) if mapa[a] >= 0 and mapa[b] >= 0 else -1 for a, b in cells]
        vel = [sum(1 for c in range(1, 50) if mapa[c] == si) for si in range(k)]
        sch.append({"nazev": nazev, "sekce": sekce, "k": k, "map": cell_to_sec, "vel": vel})

    def z_rozdil(xa, xb):
        s = xa + xb
        if s == 0:
            return 0.0
        pool = s / N
        se = math.sqrt(pool * (1 / nA + 1 / nB))
        return (xa / nA - xb / nB) / se if se > 0 else 0.0

    EA, EB = nA * (6 / 49) ** 2, nB * (6 / 49) ** 2

    def statistiky(cA, cB):
        zs = [z_rozdil(x, y) for x, y in zip(cA, cB)]
        out = {"zs": zs, "S": sum(z * z for z in zs), "mz": max(abs(z) for z in zs),
               "mzA": max(abs(x - EA) for x in cA) / math.sqrt(EA),
               "mzB": max(abs(y - EB) for y in cB) / math.sqrt(EB), "sek": []}
        for s in sch:
            kk = s["k"] ** 2
            A, Bc = [0] * kk, [0] * kk
            for i, m in enumerate(s["map"]):
                if m >= 0:
                    A[m] += cA[i]
                    Bc[m] += cB[i]
            zz = [z_rozdil(x, y) for x, y in zip(A, Bc)]
            out["sek"].append({"zz": zz, "S": sum(z * z for z in zz),
                               "mz": max(abs(z) for z in zz), "A": A, "B": Bc})
        return out

    dv_real = [(draws[i], draws[j]) for i, j in idx_vse]
    obs = statistiky(*pocty(dv_real))

    rng = random.Random(seed)
    populace = list(range(1, 50))
    n_draws = len(draws)
    potreba = sorted({i for p in idx_vse for i in p})
    perm = {"S": [], "mz": [], "mzA": [], "mzB": [], "sek_S": [[] for _ in sch], "sek_mz": [[] for _ in sch]}
    for _ in range(pocet_simulaci):
        sim = {i: rng.sample(populace, 6) for i in potreba}
        st = statistiky(*pocty([(sim[i], sim[j]) for i, j in idx_vse]))
        perm["S"].append(st["S"]); perm["mz"].append(st["mz"])
        perm["mzA"].append(st["mzA"]); perm["mzB"].append(st["mzB"])
        for j, sj in enumerate(st["sek"]):
            perm["sek_S"][j].append(sj["S"]); perm["sek_mz"][j].append(sj["mz"])
    import bisect
    B = pocet_simulaci
    for k_ in ("S", "mz", "mzA", "mzB"):
        perm[k_].sort()
    for j in range(len(sch)):
        perm["sek_mz"][j].sort()

    def p_ge(hodnota, serazene):
        n_ge = len(serazene) - bisect.bisect_left(serazene, hodnota - 1e-12)
        return (n_ge + 1) / (len(serazene) + 1)

    cA_obs, cB_obs = pocty(dv_real)
    bunky = []
    for i, (a, b) in enumerate(cells):
        bunky.append({"od": a, "do": b, "xA": cA_obs[i], "xB": cB_obs[i],
                      "liftA": cA_obs[i] / EA, "liftB": cB_obs[i] / EB,
                      "z": obs["zs"][i], "p_adj": p_ge(abs(obs["zs"][i]), perm["mz"])})
    nejvetsi_rozdily = sorted(bunky, key=lambda x: -abs(x["z"]))[:top_n]

    vysledek_sekci = []
    for j, s in enumerate(sch):
        k = s["k"]
        so = obs["sek"][j]
        bs = []
        for si in range(k):
            for sj in range(k):
                m = si * k + sj
                f = (6 * s["vel"][si] / 49) * (6 * s["vel"][sj] / 49)
                bs.append({"od": si, "do": sj, "xA": so["A"][m], "xB": so["B"][m],
                           "liftA": so["A"][m] / (nA * f) if f else 0.0,
                           "liftB": so["B"][m] / (nB * f) if f else 0.0,
                           "z": so["zz"][m], "p_adj": p_ge(abs(so["zz"][m]), perm["sek_mz"][j])})
        vysledek_sekci.append({"nazev": s["nazev"], "sekce": s["sekce"], "k": k, "bunky": bs,
                               "p_omnibus": p_ge(so["S"], sorted(perm["sek_S"][j])), "S": so["S"]})

    def top_typu(cnt, E, perm_max):
        res = []
        for i, (a, b) in enumerate(cells):
            z = (cnt[i] - E) / math.sqrt(E)
            res.append({"od": a, "do": b, "x": cnt[i], "lift": cnt[i] / E, "z": z,
                        "p_adj": p_ge(abs(z), perm_max)})
        res.sort(key=lambda r: -abs(r["z"]))
        return res[:top_n]

    return {
        "rezim": rezim, "nA": nA, "nB": nB, "pocet_simulaci": B,
        "p_omnibus": p_ge(obs["S"], perm["S"]), "S": obs["S"], "max_z": obs["mz"],
        "p_max_z": p_ge(obs["mz"], perm["mz"]),
        "nejvetsi_rozdily": nejvetsi_rozdily, "sekce": vysledek_sekci,
        "top_odpoledne": top_typu(cA_obs, EA, perm["mzA"]),
        "top_vecer": top_typu(cB_obs, EB, perm["mzB"]),
    }


def _popisek_sekce(item):
    if isinstance(item, tuple):
        return str(item[0]), list(item[1])
    cisla = sorted(item)
    if cisla and cisla == list(range(cisla[0], cisla[-1] + 1)):
        return (f"{cisla[0]}–{cisla[-1]}" if len(cisla) > 1 else str(cisla[0])), cisla
    return ",".join(map(str, cisla[:4])) + ("…" if len(cisla) > 4 else ""), cisla


def _prechody_cas_html(vysledky, nazvy_rezimu, schemata_popisky, p_bh_omnibus, top_n):
    def pf(p):
        return f"{p:.3f}"

    casti = []
    for rezim, r in vysledky:
        radky = []
        for sch in r["sekce"]:
            p_bh = p_bh_omnibus.get((rezim, sch["nazev"]))
            _pop = schemata_popisky[sch["nazev"]]
            _nej = max(sch["bunky"], key=lambda b: abs(b["z"]))
            _nej_txt = (f"{_pop[_nej['od']]} → {_pop[_nej['do']]}: O {_nej['xA']}× (lift {_nej['liftA']:.2f}) · "
                        f"V {_nej['xB']}× (lift {_nej['liftB']:.2f}) · z={_nej['z']:+.2f}")
            radky.append(
                f"<tr><td>{sch['nazev']}</td><td class='mono-num'>{pf(sch['p_omnibus'])}</td>"
                f"<td class='mono-num'>{pf(p_bh) if p_bh is not None else '–'}</td>"
                f"<td class='mono-num'>{pf(min(b['p_adj'] for b in sch['bunky']))}</td>"
                f"<td class='mono-num'>{_nej_txt}</td></tr>"
            )
        tab_schemat = (
            "<table><thead><tr><th>Schéma sekcí</th><th>omnibus p</th><th>omnibus p (BH)</th>"
            "<th>nejmenší p buňky (korig.)</th><th>blok s největším rozdílem (O = odpoledne, V = večer)</th></tr></thead><tbody>" + "".join(radky) + "</tbody></table>"
        )
        matice = []
        for sch in r["sekce"]:
            popisky = schemata_popisky[sch["nazev"]]
            k = sch["k"]
            hlav = "<th>z → do</th>" + "".join(f"<th>{pp}</th>" for pp in popisky)
            rr = []
            for si in range(k):
                bunky = []
                for sj in range(k):
                    b = sch["bunky"][si * k + sj]
                    if b["p_adj"] < 0.05:
                        styl = " style='background:rgba(255,193,7,.30);font-weight:600'"
                    elif abs(b["z"]) >= 2:
                        styl = " style='background:rgba(255,193,7,.10)'"
                    else:
                        styl = ""
                    bunky.append(
                        f"<td class='mono-num'{styl}>O {b['liftA']:.2f} · V {b['liftB']:.2f}"
                        f"<br><span style='opacity:.6;font-size:.8em'>z={b['z']:+.1f} · p={pf(b['p_adj'])}</span></td>"
                    )
                rr.append(f"<tr><th>{popisky[si]}</th>" + "".join(bunky) + "</tr>")
            matice.append(
                f"<div class='vysledek-nadpis' style='margin-top:1rem'>{sch['nazev']} — "
                f"lift = pozorováno / očekáváno při nezávislosti (O = odpoledne, V = večer)</div>"
                f"<div style='overflow-x:auto'><table><thead><tr>{hlav}</tr></thead><tbody>"
                + "".join(rr) + "</tbody></table></div>"
            )
        top_rozdily = "".join(
            f"<tr><td class='mono-num'>{b['od']:02d} → {b['do']:02d}</td>"
            f"<td class='mono-num'>{b['xA']}× ({b['liftA']:.2f})</td>"
            f"<td class='mono-num'>{b['xB']}× ({b['liftB']:.2f})</td>"
            f"<td class='mono-num'>{b['z']:+.2f}</td><td class='mono-num'>{pf(b['p_adj'])}</td></tr>"
            for b in r["nejvetsi_rozdily"]
        )

        def tab_typ(radky_typ):
            return ("<table><thead><tr><th>Přechod</th><th>Počet</th><th>Lift</th><th>z</th>"
                    "<th>p (korig.)</th></tr></thead><tbody>" + "".join(
                        f"<tr><td class='mono-num'>{b['od']:02d} → {b['do']:02d}</td>"
                        f"<td class='mono-num'>{b['x']}×</td><td class='mono-num'>{b['lift']:.2f}</td>"
                        f"<td class='mono-num'>{b['z']:+.2f}</td><td class='mono-num'>{pf(b['p_adj'])}</td></tr>"
                        for b in radky_typ) + "</tbody></table>")

        nejmensi = min([r["p_max_z"], r["p_omnibus"]] + [b["p_adj"] for sch in r["sekce"] for b in sch["bunky"]])
        zaver = ("Žádný rozdíl mezi odpoledními a večerními přechody nevybočuje z náhodného kolísání férové "
                 "loterie (po korekci na mnohonásobné testování)."
                 if nejmensi >= 0.05 else
                 "Aspoň jeden ukazatel vyšel i po korekci pod 0,05 — vzhledem k množství testovaných "
                 "buněk a schémat ho bere jako podnět k ověření na nových datech, ne jako důkaz struktury.")
        _n0 = r["nejvetsi_rozdily"][0]
        casti.append(f"""
    <h3 style="margin:1.4rem 0 .4rem">{nazvy_rezimu[rezim]}</h3>
    <p class="mono" style="font-size:.85rem; margin:0 0 .6rem;">
      Dvojic tahů: odpoledne {r['nA']}, večer {r['nB']} · simulací férové loterie: {r['pocet_simulaci']}<br>
      Všech 49×49 buněk najednou: omnibus p = {pf(r['p_omnibus'])} · největší |z| = {abs(r['max_z']):.2f}
      (p korigované na všechny buňky = {pf(r['p_max_z'])})<br>
      Největší rozdíl je u přechodu <b>{_n0['od']:02d} → {_n0['do']:02d}</b>:
      odpoledne {_n0['xA']}× (lift {_n0['liftA']:.2f}), večer {_n0['xB']}× (lift {_n0['liftB']:.2f}),
      očekáváno při nezávislosti ≈ {r['nA'] * 36 / 2401:.0f}× (odpoledne) / {r['nB'] * 36 / 2401:.0f}× (večer); další v pořadí:
      {', '.join(f"{b['od']:02d} → {b['do']:02d} (O {b['xA']}× / V {b['xB']}×)" for b in r['nejvetsi_rozdily'][1:4])}.
    </p>
    {tab_schemat}
    {''.join(matice)}
    <div class="vysledek-nadpis" style="margin-top:1.2rem">Konkrétní přechody s největším rozdílem odpoledne vs. večer
      (počet, v závorce lift)</div>
    <table><thead><tr><th>Přechod</th><th>Odpoledne</th><th>Večer</th><th>z</th><th>p (korig.)</th></tr></thead>
      <tbody>{top_rozdily}</tbody></table>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem; margin-top:1.2rem;">
      <div><div class="vysledek-nadpis">Odpoledne — nejvýraznější odchylky od nezávislosti</div>{tab_typ(r['top_odpoledne'])}</div>
      <div><div class="vysledek-nadpis">Večer — nejvýraznější odchylky od nezávislosti</div>{tab_typ(r['top_vecer'])}</div>
    </div>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{zaver}</p>""")
    return "".join(casti)



_PRECHODY_INTERAKTIVNI_SABLONA = r"""<section class="card" id="prech-int">
  <h2>Přechody — nejvýraznější odchylky od nezávislosti: interaktivně
    <span class="badge badge--good">počet tahů si volíte sami</span>
  </h2>
  <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
    Spočítá se z POSLEDNÍCH <b>N</b> tahů historie (odpoledne a večer zvlášť): kolikrát po čísle
    <b>a</b> v předchozím tahu padlo číslo <b>b</b> v následujícím, proti očekávání při nezávislosti
    (lift 1,00; očekáváno = počet dvojic × (6/49)²). Seřazeno podle |z|. Tlačítkem „Dopočítat p“ se spustí
    simulace férové loterie přímo v prohlížeči a p-hodnota se opraví na to, že se vybírá nejextrémnější
    z 2 401 buněk (jinak by „výrazné“ odchylky vycházely vždy). Čistě popisné — nic z toho nepředpovídá další tah.
  </p>
  <div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin-bottom:.8rem;">
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Počet posledních tahů</label>
      <input id="pi-n" type="number" min="200" step="100" value="__DEFN__" class="prechod-select" style="width:110px">
      <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
        <button type="button" class="prechod-select pi-rychle" data-n="500">500</button>
        <button type="button" class="prechod-select pi-rychle" data-n="1000">1000</button>
        <button type="button" class="prechod-select pi-rychle" data-n="2000">2000</button>
        <button type="button" class="prechod-select pi-rychle" data-n="5000">5000</button>
        <button type="button" class="prechod-select pi-rychle" data-n="0">vše</button>
      </div></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Režim</label>
      <select id="pi-rezim" class="prechod-select">
        <option value="cilovy">cílový (do odpoledne / do večera)</option>
        <option value="stejny">stejný čas (odp→odp, več→več)</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Odchylky</label>
      <select id="pi-smer" class="prechod-select">
        <option value="obe">nadprůměrné i podprůměrné</option>
        <option value="nad">jen nadprůměrné (lift &gt; 1)</option>
        <option value="pod">jen podprůměrné (lift &lt; 1)</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Kolik řádků</label>
      <input id="pi-top" type="number" min="3" max="100" value="15" class="prechod-select" style="width:80px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Jen po čísle (volitelné)</label>
      <input id="pi-od" type="number" min="1" max="49" placeholder="1–49" class="prechod-select" style="width:90px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Schéma sekcí</label>
      <select id="pi-sch" class="prechod-select"><option value="-1">— bez omezení —</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Z sekce (předchozí tah)</label>
      <select id="pi-z" class="prechod-select" disabled><option value="-1">všechny</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Do sekce (následující tah)</label>
      <select id="pi-do" class="prechod-select" disabled><option value="-1">všechny</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Korekce p</label>
      <select id="pi-blok" class="prechod-select">
        <option value="0">přes všech 2 401 buněk</option>
        <option value="1">jen v rámci vybraného bloku</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Simulací</label>
      <input id="pi-sim" type="number" min="50" max="2000" step="50" value="200" class="prechod-select" style="width:90px"></div>
    <div><button type="button" id="pi-p" class="prechod-select">Dopočítat p (simulace)</button></div>
  </div>
  <p id="pi-info" class="mono" style="font-size:.85rem; margin:0 0 .4rem;"></p>
  <p id="pi-blokinfo" class="mono" style="font-size:.85rem; margin:0 0 .8rem;"></p>
  <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem;">
    <div><div class="vysledek-nadpis" id="pi-nad-o">Odpoledne</div><div id="pi-tab-o"></div></div>
    <div><div class="vysledek-nadpis" id="pi-nad-v">Večer</div><div id="pi-tab-v"></div></div>
  </div>
  <p id="pi-pozn" style="color:var(--text-dim); font-size:.8rem; margin-top:.8rem;"></p>
</section>
<script>
(function () {
  const D = window.MAXA_DRAWS || [];
  const T = window.MAXA_TIMES || "";            // O = odpoledne, V = večer, ? = neznámé
  const P_ODP = (function () { const i = T.indexOf('O'); return i < 0 ? 0 : i; })();
  const SEK = __SEKCE__;            // [{n: název schématu, s: [{l: popisek, c: [čísla]}]}]
  const $ = id => document.getElementById(id);
  let simMax = null, simKey = '';

  function blok() {
    const si = parseInt($('pi-sch').value, 10);
    if (si < 0) return { aktivni: false, z: null, d: null, popis: '' };
    const zi = parseInt($('pi-z').value, 10), di = parseInt($('pi-do').value, 10);
    const mk = idx => { if (idx < 0) return null; const m = new Uint8Array(50); SEK[si].s[idx].c.forEach(c => m[c] = 1); return m; };
    const z = mk(zi), d = mk(di);
    const nz = zi < 0 ? 49 : SEK[si].s[zi].c.length, nd = di < 0 ? 49 : SEK[si].s[di].c.length;
    return { aktivni: zi >= 0 || di >= 0, z: z, d: d, nz: nz, nd: nd,
             popis: SEK[si].n + ': z ' + (zi < 0 ? 'všech' : SEK[si].s[zi].l) + ' → do ' + (di < 0 ? 'všech' : SEK[si].s[di].l) };
  }
  const vBloku = (B, a, b) => (!B.z || B.z[a]) && (!B.d || B.d[b]);

  function naplnSekce() {
    const si = parseInt($('pi-sch').value, 10);
    ['pi-z', 'pi-do'].forEach(id => {
      const sel = $(id); sel.innerHTML = '<option value="-1">všechny</option>';
      if (si >= 0) SEK[si].s.forEach((s, k) => { const o = document.createElement('option'); o.value = k; o.textContent = s.l; sel.appendChild(o); });
      sel.disabled = si < 0;
    });
  }
  SEK.forEach((s, k) => { const o = document.createElement('option'); o.value = k; o.textContent = s.n; $('pi-sch').appendChild(o); });

  function pary(draws, times, start, rezim, jenStridani) {
    const o = [], v = [];
    const n = draws.length;
    if (rezim === 'cilovy') {
      for (let i = start; i < n - 1; i++) {
        const t0 = times.charAt(i), t1 = times.charAt(i + 1);
        if (t0 === '?' || t1 === '?') continue;
        if (jenStridani && t0 === t1) continue;
        (t1 === 'O' ? o : v).push(i);
      }
      return { o: o.map(i => [i, i + 1]), v: v.map(i => [i, i + 1]) };
    }
    let po = -1, pv = -1; const po_ = [], pv_ = [];
    for (let i = start; i < n; i++) {
      const t = times.charAt(i);
      if (t === 'O') { if (po >= 0) po_.push([po, i]); po = i; }
      else if (t === 'V') { if (pv >= 0) pv_.push([pv, i]); pv = i; }
    }
    return { o: po_, v: pv_ };
  }

  function pocty(draws, dv) {
    const c = new Int32Array(49 * 49);
    for (let k = 0; k < dv.length; k++) {
      const p = draws[dv[k][0]], q = draws[dv[k][1]];
      for (let a = 0; a < 6; a++) { const base = (p[a] - 1) * 49;
        for (let b = 0; b < 6; b++) c[base + q[b] - 1]++; }
    }
    return c;
  }

  function maxZ(c, E, B) {
    const s = Math.sqrt(E); let m = 0, mb = 0;
    for (let a = 1; a <= 49; a++) for (let b = 1; b <= 49; b++) {
      const z = Math.abs(c[(a - 1) * 49 + b - 1] - E) / s;
      if (z > m) m = z;
      if (B && B.aktivni && vBloku(B, a, b) && z > mb) mb = z;
    }
    return [m, mb];
  }

  function nastaveni() {
    let n = parseInt($('pi-n').value, 10);
    const N = D.length;
    if (!n || n < 0 || n > N) n = N;
    if (n < 200) n = 200;
    return { n: n, rezim: $('pi-rezim').value };
  }

  function sestavOkno(cfg) {
    const N = D.length;
    const od = Math.max(N - cfg.n, P_ODP);
    const draws = D.slice(od), times = T.substring(od);
    return { draws: draws, times: times, pozice: od };
  }

  function render(cfg, okno, p, cnt, pExt) {
    const B = blok(), pouzitBlok = B.aktivni && $('pi-blok').value === '1';
    const smer = $('pi-smer').value, top = Math.max(3, Math.min(100, parseInt($('pi-top').value, 10) || 15));
    const odC = parseInt($('pi-od').value, 10);
    function tab(c, nPairs, nazev, mx) {
      const E = nPairs * 36 / 2401, s = Math.sqrt(E);
      const rows = [];
      for (let a = 1; a <= 49; a++) {
        if (odC && a !== odC) continue;
        for (let b = 1; b <= 49; b++) {
          if (B.aktivni && !vBloku(B, a, b)) continue;
          const x = c[(a - 1) * 49 + b - 1], z = (x - E) / s;
          if (smer === 'nad' && z <= 0) continue;
          if (smer === 'pod' && z >= 0) continue;
          rows.push({ a: a, b: b, x: x, lift: x / E, z: z });
        }
      }
      rows.sort((u, w) => Math.abs(w.z) - Math.abs(u.z));
      const prvni = rows.slice(0, top);
      let h = '<table><thead><tr><th>Přechod</th><th>Počet</th><th>Lift</th><th>z</th><th>p (korig.)</th></tr></thead><tbody>';
      for (const r of prvni) {
        let pk = '–';
        if (mx && mx.length) { let ge = 0; for (let i = 0; i < mx.length; i++) if (mx[i] >= Math.abs(r.z) - 1e-9) ge++;
          pk = ((ge + 1) / (mx.length + 1)).toFixed(3); }
        const styl = (mx && pk !== '–' && parseFloat(pk) < 0.05) ? " style='background:rgba(255,193,7,.30);font-weight:600'" : '';
        h += '<tr' + styl + '><td class="mono-num">' + String(r.a).padStart(2, '0') + ' → ' + String(r.b).padStart(2, '0') +
          '</td><td class="mono-num">' + r.x + '×</td><td class="mono-num">' + r.lift.toFixed(2) +
          '</td><td class="mono-num">' + (r.z >= 0 ? '+' : '') + r.z.toFixed(2) + '</td><td class="mono-num">' + pk + '</td></tr>';
      }
      if (!prvni.length) h += '<tr><td colspan="5">Žádné přechody podle zvoleného filtru.</td></tr>';
      return h + '</tbody></table>';
    }
    const mxO = pExt ? (pouzitBlok ? pExt.bo : pExt.o) : null, mxV = pExt ? (pouzitBlok ? pExt.bv : pExt.v) : null;
    $('pi-tab-o').innerHTML = tab(cnt.o, p.o.length, 'odp', mxO);
    $('pi-tab-v').innerHTML = tab(cnt.v, p.v.length, 'več', mxV);
    // souhrn bloku (součet všech přechodů mezi vybranými sekcemi)
    if (B.aktivni) {
      const sum = (c) => { let t = 0; for (let a = 1; a <= 49; a++) for (let b = 1; b <= 49; b++) if (vBloku(B, a, b)) t += c[(a - 1) * 49 + b - 1]; return t; };
      const f = (6 * B.nz / 49) * (6 * B.nd / 49);
      const xo = sum(cnt.o), xv = sum(cnt.v), eo = p.o.length * f, ev = p.v.length * f;
      $('pi-blokinfo').textContent = 'Blok ' + B.popis + ' (' + B.nz + '×' + B.nd + ' buněk): odpoledne ' + xo + '× (očekáváno ' + eo.toFixed(0) +
        ', lift ' + (xo / eo).toFixed(3) + ') · večer ' + xv + '× (očekáváno ' + ev.toFixed(0) + ', lift ' + (xv / ev).toFixed(3) + ')' +
        (pouzitBlok ? ' · p korigováno jen v rámci bloku' : ' · p korigováno přes všech 2 401 buněk');
    } else { $('pi-blokinfo').textContent = ''; }
    $('pi-nad-o').textContent = 'Odpoledne — ' + p.o.length + ' dvojic (očekáváno ' + (p.o.length * 36 / 2401).toFixed(1) + '× na buňku)';
    $('pi-nad-v').textContent = 'Večer — ' + p.v.length + ' dvojic (očekáváno ' + (p.v.length * 36 / 2401).toFixed(1) + '× na buňku)';
  }

  function prepocitat(vcetnePSim) {
    const cfg = nastaveni(), okno = sestavOkno(cfg);
    const p = pary(okno.draws, okno.times, 0, cfg.rezim, true);
    const cnt = { o: pocty(okno.draws, p.o), v: pocty(okno.draws, p.v) };
    const Bk = blok();
    const klic = cfg.n + '|' + cfg.rezim + '|' + $('pi-sch').value + '|' + $('pi-z').value + '|' + $('pi-do').value;
    if (klic !== simKey) { simMax = null; simKey = klic; }
    $('pi-info').textContent = 'Okno: posledních ' + okno.draws.length + ' tahů' +
      (okno.draws.length < cfg.n ? ' (od vzniku odpoledních tahů)' : '') +
      ' · režim: ' + (cfg.rezim === 'cilovy' ? 'cílový' : 'stejný čas') +
      (simMax ? ' · p-hodnoty ze ' + simMax.o.length + ' simulací férové loterie' : ' · p-hodnoty zatím nespočítány (tlačítko „Dopočítat p“)');
    render(cfg, okno, p, cnt, simMax);
    $('pi-pozn').textContent = 'Krátká okna mají velký rozptyl: při ' + okno.draws.length +
      ' tazích se i u férové loterie běžně objeví buňky s |z| kolem ' + (cfg.n < 1500 ? '3,5–4' : '3,5') +
      '. Rozhoduje korigované p, ne samotný lift.';
    if (vcetnePSim) simulovat(cfg, okno, p, cnt);
  }

  function simulovat(cfg, okno, p, cnt) {
    const S = Math.max(50, Math.min(2000, parseInt($('pi-sim').value, 10) || 200));
    const W = okno.draws.length, tim = okno.times;
    const mo = [], mv = [], bo = [], bv = [], Bsim = blok();
    const btn = $('pi-p'); btn.disabled = true;
    const Eo = p.o.length * 36 / 2401, Ev = p.v.length * 36 / 2401;
    let i = 0;
    function nahodny() {
      const pool = new Array(49); for (let k = 0; k < 49; k++) pool[k] = k + 1;
      const r = new Array(6);
      for (let k = 0; k < 6; k++) { const j = k + Math.floor(Math.random() * (49 - k));
        const t = pool[k]; pool[k] = pool[j]; pool[j] = t; r[k] = pool[k]; }
      return r;
    }
    function davka() {
      const konec = Math.min(S, i + 5);
      for (; i < konec; i++) {
        const fake = new Array(W); for (let k = 0; k < W; k++) fake[k] = nahodny();
        const ps = pary(fake, tim, 0, cfg.rezim, true);
        const zo = maxZ(pocty(fake, ps.o), Eo, Bsim), zv = maxZ(pocty(fake, ps.v), Ev, Bsim);
        mo.push(zo[0]); mv.push(zv[0]); bo.push(zo[1]); bv.push(zv[1]);
      }
      btn.textContent = 'Simuluji… ' + i + '/' + S;
      if (i < S) setTimeout(davka, 0);
      else { simMax = { o: mo, v: mv, bo: bo, bv: bv }; btn.disabled = false; btn.textContent = 'Dopočítat p (simulace)'; prepocitat(false); }
    }
    davka();
  }

  document.querySelectorAll('.pi-rychle').forEach(b => b.addEventListener('click', () => {
    const n = parseInt(b.getAttribute('data-n'), 10); $('pi-n').value = n === 0 ? D.length : n; prepocitat(false); }));
  $('pi-sch').addEventListener('change', () => { naplnSekce(); prepocitat(false); });
  ['pi-n', 'pi-rezim', 'pi-smer', 'pi-top', 'pi-od', 'pi-z', 'pi-do', 'pi-blok'].forEach(id => $(id).addEventListener('change', () => prepocitat(false)));
  $('pi-p').addEventListener('click', () => prepocitat(true));
  prepocitat(false);
})();
</script>
"""



_POZICE_INTERAKTIVNI_SABLONA = r"""<section class="card" id="poz-int">
  <h2>Poziční (pořádková) analýza — konkrétní čísla z posledních tahů: interaktivně
    <span class="badge badge--good">počet tahů si volíte sami</span>
  </h2>
  <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
    Z POSLEDNÍCH <b>N</b> tahů (každý seřazený od nejmenšího po největší) se pro každou z 6 pozic spočítá
    test stejně jako nahoře (chí², ~8 binů stejné teoretické pravděpodobnosti, BH korekce napříč 6 pozicemi)
    a navíc <b>konkrétní hodnoty</b>: kolikrát se na dané pozici objevilo které číslo proti teoretickému
    počtu (z = (pozorováno − očekáváno) / směrodatná odchylka). Tlačítko „Dopočítat p“ spustí simulaci férové
    loterie a p-hodnoty hodnot opraví na to, že se vybírají nejextrémnější z asi 260 možných kombinací
    pozice × číslo. Čistě popisné — nic z toho nepředpovídá další tah.
  </p>
  <div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin-bottom:.8rem;">
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Počet posledních tahů</label>
      <input id="pz-n" type="number" min="50" step="100" value="1000" class="prechod-select" style="width:110px">
      <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
        <button type="button" class="prechod-select pz-rychle" data-n="200">200</button>
        <button type="button" class="prechod-select pz-rychle" data-n="500">500</button>
        <button type="button" class="prechod-select pz-rychle" data-n="1000">1000</button>
        <button type="button" class="prechod-select pz-rychle" data-n="2000">2000</button>
        <button type="button" class="prechod-select pz-rychle" data-n="5000">5000</button>
        <button type="button" class="prechod-select pz-rychle" data-n="0">vše</button>
      </div></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Zobrazit pozici</label>
      <select id="pz-poz" class="prechod-select">
        <option value="0">všech 6 (nejvýraznější hodnoty)</option>
        <option value="1">1. (nejmenší číslo)</option><option value="2">2.</option><option value="3">3.</option>
        <option value="4">4.</option><option value="5">5.</option><option value="6">6. (největší číslo)</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Hodnot na pozici</label>
      <input id="pz-top" type="number" min="1" max="20" value="5" class="prechod-select" style="width:80px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Simulací</label>
      <input id="pz-sim" type="number" min="50" max="2000" step="50" value="300" class="prechod-select" style="width:90px"></div>
    <div><button type="button" id="pz-p" class="prechod-select">Dopočítat p (simulace)</button></div>
  </div>
  <p id="pz-info" class="mono" style="font-size:.85rem; margin:0 0 .8rem;"></p>
  <div style="overflow-x:auto"><table><thead><tr><th>Pozice</th><th>Průměr (pozorov.)</th><th>Průměr (teor.)</th>
    <th>Směr. odch. (pozorov.)</th><th>Směr. odch. (teor.)</th><th>χ²</th><th>df</th><th>p</th><th>p (BH)</th></tr></thead>
    <tbody id="pz-sum"></tbody></table></div>
  <div id="pz-det" style="margin-top:1.2rem;"></div>
  <p id="pz-pozn" style="color:var(--text-dim); font-size:.8rem; margin-top:.8rem;"></p>
</section>
<script>
(function () {
  const D = window.MAXA_DRAWS || [];
  const $ = id => document.getElementById(id);
  const N_ = 49, K_ = 6, BINY = 8;
  let simMax = null, simKey = '';

  function comb(n, k) { if (k < 0 || k > n) return 0; let r = 1; for (let j = 1; j <= k; j++) r = r * (n - k + j) / j; return r; }
  const CNK = comb(N_, K_);
  // teoretické rozdělení i-té pořádkové statistiky
  const PMF = [null];
  for (let i = 1; i <= K_; i++) {
    const o = {}; for (let m = i; m <= N_ - K_ + i; m++) o[m] = comb(m - 1, i - 1) * comb(N_ - m, K_ - i) / CNK;
    PMF.push(o);
  }
  const HODN = i => Object.keys(PMF[i]).map(Number).sort((a, b) => a - b);
  const MEAN = [0], SD = [0];
  for (let i = 1; i <= K_; i++) { let mu = 0; for (const m of HODN(i)) mu += m * PMF[i][m];
    let v = 0; for (const m of HODN(i)) v += PMF[i][m] * (m - mu) * (m - mu); MEAN.push(mu); SD.push(Math.sqrt(v)); }
  // binování stejné teoretické pravděpodobnosti (shodně s Pythonem)
  function hranice(i) {
    const hs = HODN(i), kum = []; let s = 0; for (const m of hs) { s += PMF[i][m]; kum.push([m, s]); }
    const h = [];
    for (let b = 1; b < BINY; b++) { const cil = b / BINY;
      for (const [m, k] of kum) if (k >= cil) { if (!h.length || h[h.length - 1] !== m) h.push(m); break; } }
    return Array.from(new Set(h)).sort((a, b) => a - b);
  }
  const HR = [null]; for (let i = 1; i <= K_; i++) HR.push(hranice(i));
  const binIdx = (i, m) => { const h = HR[i]; for (let j = 0; j < h.length; j++) if (m <= h[j]) return j; return h.length; };

  // chí² p-hodnota: horní regularizovaná neúplná gamma Q(df/2, chi2/2)
  function lgam(x) { const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, t = x + 5.5; t -= (x + 0.5) * Math.log(t); let s = 1.000000000190015; for (let j = 0; j < 6; j++) s += c[j] / ++y;
    return -t + Math.log(2.5066282746310005 * s / x); }
  function gammq(a, x) {
    if (x <= 0) return 1;
    if (x < a + 1) { let ap = a, sum = 1 / a, del = sum; for (let n = 0; n < 500; n++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-14) break; }
      return 1 - sum * Math.exp(-x + a * Math.log(x) - lgam(a)); }
    let b = x + 1 - a, c = 1 / 1e-300, d = 1 / b, h = d;
    for (let i = 1; i < 500; i++) { const an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
      c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300; d = 1 / d; const del = d * c; h *= del; if (Math.abs(del - 1) < 1e-14) break; }
    return Math.exp(-x + a * Math.log(x) - lgam(a)) * h;
  }
  const chi2p = (chi2, df) => gammq(df / 2, chi2 / 2);

  function zpocty(draws) {            // cnt[i][m] = kolikrát bylo m i-tým nejmenším číslem
    const cnt = []; for (let i = 0; i <= K_; i++) cnt.push(new Int32Array(N_ + 2));
    for (const d of draws) { const s = d.slice().sort((a, b) => a - b); for (let i = 1; i <= K_; i++) cnt[i][s[i - 1]]++; }
    return cnt;
  }
  function maxZ(cnt, n) {
    let mx = 0;
    for (let i = 1; i <= K_; i++) for (const m of HODN(i)) { const p = PMF[i][m], sd = Math.sqrt(n * p * (1 - p));
      const z = Math.abs(cnt[i][m] - n * p) / sd; if (z > mx) mx = z; }
    return mx;
  }
  function bh(ps) {
    const idx = ps.map((p, i) => [p, i]).sort((a, b) => a[0] - b[0]), m = ps.length, out = new Array(m);
    let prev = 1; for (let r = m - 1; r >= 0; r--) { const v = Math.min(prev, idx[r][0] * m / (r + 1)); prev = v; out[idx[r][1]] = Math.min(1, v); }
    return out;
  }
  const f2 = x => x.toFixed(2), pad = m => String(m).padStart(2, '0');

  function prepocitat(simulovat) {
    let n = parseInt($('pz-n').value, 10); if (!n || n < 0 || n > D.length) n = D.length; if (n < 50) n = Math.min(50, D.length);
    const okno = D.slice(D.length - n), cnt = zpocty(okno);
    const klic = String(n); if (klic !== simKey) { simMax = null; simKey = klic; }
    // souhrn + chí²
    const sumR = [], ps = [];
    for (let i = 1; i <= K_; i++) {
      const hs = HODN(i), obsBin = new Array(HR[i].length + 1).fill(0), ocBin = new Array(HR[i].length + 1).fill(0);
      let s1 = 0, s2 = 0;
      for (const m of hs) { const c = cnt[i][m]; obsBin[binIdx(i, m)] += c; ocBin[binIdx(i, m)] += PMF[i][m] * n; s1 += m * c; s2 += m * m * c; }
      let chi2 = 0; for (let j = 0; j < obsBin.length; j++) if (ocBin[j] > 0) chi2 += (obsBin[j] - ocBin[j]) ** 2 / ocBin[j];
      const df = obsBin.length - 1, p = chi2p(chi2, df), mu = s1 / n, sd = Math.sqrt(Math.max(0, s2 / n - mu * mu));
      sumR.push({ i: i, mu: mu, sd: sd, chi2: chi2, df: df, p: p }); ps.push(p);
    }
    const pb = bh(ps);
    $('pz-sum').innerHTML = sumR.map((r, k) => '<tr' + (pb[k] < 0.05 ? " style='background:rgba(255,193,7,.30);font-weight:600'" : '') +
      '><td class="mono-num">' + r.i + '</td><td class="mono-num">' + f2(r.mu) + '</td><td class="mono-num">' + f2(MEAN[r.i]) +
      '</td><td class="mono-num">' + f2(r.sd) + '</td><td class="mono-num">' + f2(SD[r.i]) + '</td><td class="mono-num">' + f2(r.chi2) +
      '</td><td class="mono-num">' + r.df + '</td><td class="mono-num">' + r.p.toFixed(4) + '</td><td class="mono-num">' + pb[k].toFixed(4) + '</td></tr>').join('');
    // konkrétní hodnoty
    const top = Math.max(1, Math.min(20, parseInt($('pz-top').value, 10) || 5)), vyber = parseInt($('pz-poz').value, 10);
    const mx = simMax;
    const pk = z => { if (!mx) return '–'; let ge = 0; for (let j = 0; j < mx.length; j++) if (mx[j] >= Math.abs(z) - 1e-9) ge++; return ((ge + 1) / (mx.length + 1)).toFixed(3); };
    function radky(i) { return HODN(i).map(m => { const p = PMF[i][m], E = n * p, sd = Math.sqrt(n * p * (1 - p)), o = cnt[i][m];
      return { m: m, o: o, e: E, z: (o - E) / sd }; }); }
    function tabulka(rows) {
      return '<table><thead><tr><th>Číslo</th><th>Pozorováno</th><th>Očekáváno</th><th>z</th><th>p (korig.)</th></tr></thead><tbody>' +
        rows.map(r => { const p = pk(r.z), st = (p !== '–' && parseFloat(p) < 0.05) ? " style='background:rgba(255,193,7,.30);font-weight:600'" : '';
          return '<tr' + st + '><td class="mono-num">' + pad(r.m) + '</td><td class="mono-num">' + r.o + '×</td><td class="mono-num">' + r.e.toFixed(1) +
            '×</td><td class="mono-num">' + (r.z >= 0 ? '+' : '') + r.z.toFixed(2) + '</td><td class="mono-num">' + p + '</td></tr>'; }).join('') + '</tbody></table>';
    }
    let h = '';
    if (vyber === 0) {
      h = '<div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:1.2rem;">';
      for (let i = 1; i <= K_; i++) { const rs = radky(i).sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).slice(0, top);
        h += '<div><div class="vysledek-nadpis">Pozice ' + i + (i === 1 ? ' (nejmenší)' : i === 6 ? ' (největší)' : '') + ' — nejvýraznější hodnoty</div>' + tabulka(rs) + '</div>'; }
      h += '</div>';
    } else {
      const rs = radky(vyber);
      h = '<div class="vysledek-nadpis">Pozice ' + vyber + ' — všechna možná čísla (' + rs.length + '), podle hodnoty</div><div style="max-height:420px; overflow:auto">' + tabulka(rs) + '</div>';
    }
    $('pz-det').innerHTML = h;
    $('pz-info').textContent = 'Okno: posledních ' + n + ' tahů' + (mx ? ' · p-hodnoty hodnot ze ' + mx.length + ' simulací férové loterie' : ' · p-hodnoty hodnot zatím nespočítány (tlačítko „Dopočítat p“)');
    $('pz-pozn').textContent = 'Při ' + n + ' tazích se u férové loterie běžně objeví hodnoty s |z| kolem ' + (n < 1500 ? '3,5' : '3,5–4') +
      ' (vybíráme nejextrémnější z asi 260 kombinací). Rozhoduje korigované p, ne samotné z. Krátká okna mají velký rozptyl.';
    if (simulovat) sim(n);
  }
  function sim(n) {
    const S = Math.max(50, Math.min(2000, parseInt($('pz-sim').value, 10) || 300)), btn = $('pz-p'), out = []; btn.disabled = true; let i = 0;
    function nahodny() { const pool = []; for (let k = 1; k <= N_; k++) pool.push(k); const r = [];
      for (let k = 0; k < K_; k++) { const j = k + Math.floor(Math.random() * (N_ - k)); const t = pool[k]; pool[k] = pool[j]; pool[j] = t; r.push(pool[k]); } return r; }
    function davka() {
      const konec = Math.min(S, i + 10);
      for (; i < konec; i++) { const fake = []; for (let k = 0; k < n; k++) fake.push(nahodny()); out.push(maxZ(zpocty(fake), n)); }
      btn.textContent = 'Simuluji… ' + i + '/' + S;
      if (i < S) setTimeout(davka, 0); else { simMax = out; btn.disabled = false; btn.textContent = 'Dopočítat p (simulace)'; prepocitat(false); }
    }
    davka();
  }
  document.querySelectorAll('.pz-rychle').forEach(b => b.addEventListener('click', () => { const v = parseInt(b.getAttribute('data-n'), 10); $('pz-n').value = v === 0 ? D.length : v; prepocitat(false); }));
  ['pz-n', 'pz-poz', 'pz-top'].forEach(id => $(id).addEventListener('change', () => prepocitat(false)));
  $('pz-p').addEventListener('click', () => prepocitat(true));
  prepocitat(false);
})();
</script>
"""



# ---------------------------------------------------------------------
# POZICE ČÍSEL A PŘECHOD DO DALŠÍHO TAHU
# Pro každou dvojici (pozice i, číslo a) — tj. "číslo a bylo v seřazeném tahu
# i-té nejmenší" — se vezmou všechny NÁSLEDUJÍCÍ tahy a spočítá se:
#   * vektor průměrných hodnot 6 pozic následujícího tahu (1.–6. nejmenší),
#   * Hotellingovo T² tohoto vektoru proti teorii férové loterie (teoretické
#     střední hodnoty a KOVARIANČNÍ matice pořádkových statistik) -> p,
#   * průměrný součet následujícího tahu a jeho SHRINKAGE (empirický Bayes)
#     odhad: buňky s málo pozorováními se stáhnou k teoretickému průměru 150,
#     míra stažení vychází z odhadnutého rozptylu mezi buňkami (tau²).
# Nulové rozdělení (max-T přes všechny buňky, počet buněk pod 0,05) se
# kalibruje SIMULACÍ férové loterie se stejnou historií.
# ---------------------------------------------------------------------
def _kovariance_poradovych(N=49, k=6):
    c = (N + 1) * (N - k) / ((k + 1) ** 2 * (k + 2))
    return [[(min(i, j)) * (k + 1 - max(i, j)) * c for j in range(1, k + 1)] for i in range(1, k + 1)]


def _inverze_matice(A):
    n = len(A)
    M = [list(map(float, r)) + [1.0 if i == j else 0.0 for j in range(n)] for i, r in enumerate(A)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        d = M[c][c]
        M[c] = [x / d for x in M[c]]
        for r in range(n):
            if r != c:
                f = M[r][c]
                if f:
                    M[r] = [x - f * y for x, y in zip(M[r], M[c])]
    return [r[n:] for r in M]


def _soucty_pozice_cisla(serazene, indexy_dvojic):
    """cnt[i][a] a sums[i][a][j] pro dvojice (t, t+1) zadané indexy t."""
    cnt = [[0] * 50 for _ in range(6)]
    sums = [[[0.0] * 6 for _ in range(50)] for _ in range(6)]
    for t in indexy_dvojic:
        prev, nxt = serazene[t], serazene[t + 1]
        n0, n1, n2, n3, n4, n5 = nxt
        for i in range(6):
            a = prev[i]
            cnt[i][a] += 1
            s = sums[i][a]
            s[0] += n0; s[1] += n1; s[2] += n2; s[3] += n3; s[4] += n4; s[5] += n5
    return cnt, sums


def _vyhodnot_bunky(cnt, sums, mu, sinv, n_min):
    """Vrátí seznam buněk (i, a, n, průměrný vektor, T², p, sum_mean, z_sum)."""
    out = []
    for i in range(6):
        for a in range(1, 50):
            n = cnt[i][a]
            if n < n_min:
                continue
            m = [x / n for x in sums[i][a]]
            d = [m[j] - mu[j] for j in range(6)]
            t2 = n * sum(d[p] * sinv[p][q] * d[q] for p in range(6) for q in range(6))
            out.append({"i": i + 1, "a": a, "n": n, "m": m, "t2": t2,
                        "p": chi2_p_hodnota(t2, 6), "suma": sum(m)})
    return out


def analyzuj_pozice_cisel_prechody(draws, indexy_dvojic=None, pocet_simulaci=100, n_min=50,
                                   top_n=15, seed=4242):
    serazene = [sorted(d) for d in draws]
    if indexy_dvojic is None:
        indexy_dvojic = list(range(len(serazene) - 1))
    mu = [sum(m * pm for m, pm in rozdeleni_poradove_statistiky(i, 49, 6).items()) for i in range(1, 7)]
    sig = _kovariance_poradovych()
    sinv = _inverze_matice(sig)
    var_suma = sum(sum(r) for r in sig)            # = 6·50·43/12 = 1075
    mu_suma = sum(mu)                              # = 150
    cnt, sums = _soucty_pozice_cisla(serazene, indexy_dvojic)
    bunky = _vyhodnot_bunky(cnt, sums, mu, sinv, n_min)
    if not bunky:
        return None
    # --- shrinkage průměrného součtu následujícího tahu (empirický Bayes) ---
    for b in bunky:
        b["v"] = var_suma / b["n"]
        b["z_suma"] = (b["suma"] - mu_suma) / math.sqrt(b["v"])
    w2 = [1.0 / (b["v"] ** 2) for b in bunky]
    tau2 = max(0.0, sum(w * ((b["suma"] - mu_suma) ** 2 - b["v"]) for w, b in zip(w2, bunky)) / sum(w2))
    for b in bunky:
        B = tau2 / (tau2 + b["v"])
        b["shrink_faktor"] = B
        b["suma_shrunk"] = mu_suma + B * (b["suma"] - mu_suma)
    # --- simulace férové loterie ---
    rng = random.Random(seed)
    populace = list(range(1, 50))
    pot = sorted({t for t in indexy_dvojic} | {t + 1 for t in indexy_dvojic})
    sim_max, sim_pocet_p05, sim_tau2 = [], [], []
    for _ in range(pocet_simulaci):
        fake = {}
        for t in pot:
            fake[t] = sorted(rng.sample(populace, 6))
        sr = [fake.get(t) for t in range(len(serazene))]
        c2, s2 = _soucty_pozice_cisla(sr, indexy_dvojic)
        bs = _vyhodnot_bunky(c2, s2, mu, sinv, n_min)
        sim_max.append(max(b["t2"] for b in bs))
        sim_pocet_p05.append(sum(1 for b in bs if b["p"] < 0.05))
    sim_max.sort()
    import bisect

    def p_ge(h, serazeno):
        n_ge = len(serazeno) - bisect.bisect_left(serazeno, h - 1e-12)
        return (n_ge + 1) / (len(serazeno) + 1)

    for b in bunky:
        b["p_adj"] = p_ge(b["t2"], sim_max)
    pocet_p05 = sum(1 for b in bunky if b["p"] < 0.05)
    bh = benjamini_hochberg([(f"{b['i']}-{b['a']}", b["p"]) for b in bunky])
    bhl = {r["nazev"]: r for r in bh}
    for b in bunky:
        b["p_bh"] = bhl[f"{b['i']}-{b['a']}"]["p_upravena"]
    top = sorted(bunky, key=lambda b: b["p"])[:top_n]
    return {
        "bunky": bunky, "top": top, "pocet_bunek": len(bunky), "pocet_p05": pocet_p05,
        "ocekavano_p05": 0.05 * len(bunky), "p_omnibus_p05": p_ge(pocet_p05, sorted(sim_pocet_p05)),
        "max_t2": max(b["t2"] for b in bunky), "p_max_t2": p_ge(max(b["t2"] for b in bunky), sim_max),
        "tau2": tau2, "mu": mu, "mu_suma": mu_suma, "sd_suma": math.sqrt(var_suma),
        "pocet_simulaci": pocet_simulaci, "pocet_dvojic": len(indexy_dvojic),
    }


_POZICE_PRECHODY_SABLONA = r"""<section class="card" id="pp-int">
  <h2>Pozice čísel → přechod do dalšího tahu: interaktivně
    <span class="badge badge--good">počet tahů si volíte sami</span>
  </h2>
  <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
    Pro každé číslo <b>a</b> na pozici <b>i</b> (i-té nejmenší v seřazeném tahu) se vezmou NÁSLEDUJÍCÍ tahy.
    Spočítá se vektor průměrů jejich 6 pozic a <b>Hotellingovo T²</b> proti teorii férové loterie (včetně
    kovariance pořádkových statistik), dále průměrný součet následujícího tahu a jeho <b>shrinkage</b> odhad
    (empirický Bayes: buňky s málo pozorováními se stáhnou k teoretickému průměru 150; míra stažení se odhaduje
    z rozptylu mezi buňkami, takže když v datech nic není, shrnutí se téměř rovná 150). Tlačítko „Dopočítat p“
    spustí simulaci férové loterie (p opravené na to, že se vybírá nejextrémnější z mnoha buněk). Čistě popisné —
    nic z toho nepředpovídá další tah.
  </p>
  <div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin-bottom:.8rem;">
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Počet posledních tahů</label>
      <input id="pp-n" type="number" min="200" step="100" value="2000" class="prechod-select" style="width:110px">
      <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
        <button type="button" class="prechod-select pp-rychle" data-n="1000">1000</button>
        <button type="button" class="prechod-select pp-rychle" data-n="2000">2000</button>
        <button type="button" class="prechod-select pp-rychle" data-n="5000">5000</button>
        <button type="button" class="prechod-select pp-rychle" data-n="10000">10000</button>
        <button type="button" class="prechod-select pp-rychle" data-n="0">vše</button>
      </div></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Přechod</label>
      <select id="pp-rezim" class="prechod-select">
        <option value="vse">každý tah → další tah</option>
        <option value="odp">do odpoledního tahu</option>
        <option value="vec">do večerního tahu</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Pozice čísla</label>
      <select id="pp-poz" class="prechod-select"><option value="0">všechny</option>
        <option value="1">1. (nejmenší)</option><option value="2">2.</option><option value="3">3.</option>
        <option value="4">4.</option><option value="5">5.</option><option value="6">6. (největší)</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Číslo (volitelné)</label>
      <input id="pp-cislo" type="number" min="1" max="49" placeholder="1–49" class="prechod-select" style="width:90px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Pozice následujícího čísla</label>
      <select id="pp-j" class="prechod-select"><option value="0">všechny</option>
        <option value="1">1. (nejmenší)</option><option value="2">2.</option><option value="3">3.</option>
        <option value="4">4.</option><option value="5">5.</option><option value="6">6. (největší)</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Min. očekáváno (přechod)</label>
      <input id="pp-emin" type="number" min="1" step="1" value="5" class="prechod-select" style="width:90px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Min. pozorování</label>
      <input id="pp-min" type="number" min="20" step="10" value="50" class="prechod-select" style="width:90px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Řádků</label>
      <input id="pp-top" type="number" min="3" max="100" value="15" class="prechod-select" style="width:80px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Simulací</label>
      <input id="pp-sim" type="number" min="50" max="1000" step="50" value="100" class="prechod-select" style="width:90px"></div>
    <div><button type="button" id="pp-p" class="prechod-select">Dopočítat p (simulace)</button></div>
  </div>
  <p id="pp-info" class="mono" style="font-size:.85rem; margin:0 0 .5rem;"></p>
  <p id="pp-souhrn" class="mono" style="font-size:.85rem; margin:0 0 .8rem;"></p>
  <div style="overflow-x:auto" id="pp-tab"></div>
  <div id="pp-kombi" style="margin-top:1.4rem;"></div>
  <div id="pp-detail" style="margin-top:1.2rem;"></div>
  <p id="pp-pozn" style="color:var(--text-dim); font-size:.8rem; margin-top:.8rem;"></p>
</section>
<script>
(function () {
  const D = window.MAXA_DRAWS || [], T = window.MAXA_TIMES || "";
  const $ = id => document.getElementById(id);
  const MU = [0, 1, 2, 3, 4, 5, 6].map(i => i * 50 / 7).slice(1);   // střední hodnoty pořádkových statistik
  const cc = 50 * 43 / (49 * 8);
  const SIG = []; for (let i = 1; i <= 6; i++) { SIG.push([]); for (let j = 1; j <= 6; j++) SIG[i - 1].push(Math.min(i, j) * (7 - Math.max(i, j)) * cc); }
  function inv(A) { const n = A.length, M = A.map((r, i) => r.concat(Array.from({ length: n }, (_, j) => i === j ? 1 : 0)));
    for (let c = 0; c < n; c++) { let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      [M[c], M[p]] = [M[p], M[c]]; const d = M[c][c]; M[c] = M[c].map(x => x / d);
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c]; if (f) M[r] = M[r].map((x, k) => x - f * M[c][k]); } }
    return M.map(r => r.slice(n)); }
  const SINV = inv(SIG);
  let VARS = 0; for (const r of SIG) for (const x of r) VARS += x;       // 1075
  const MUS = MU.reduce((a, b) => a + b, 0);                              // 150
  function lgam(x) { const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, t = x + 5.5; t -= (x + 0.5) * Math.log(t); let s = 1.000000000190015; for (let j = 0; j < 6; j++) s += c[j] / ++y; return -t + Math.log(2.5066282746310005 * s / x); }
  function gammq(a, x) { if (x <= 0) return 1;
    if (x < a + 1) { let ap = a, sum = 1 / a, del = sum; for (let n = 0; n < 500; n++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-14) break; }
      return 1 - sum * Math.exp(-x + a * Math.log(x) - lgam(a)); }
    let b = x + 1 - a, c = 1 / 1e-300, d = 1 / b, h = d;
    for (let i = 1; i < 500; i++) { const an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300; c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300;
      d = 1 / d; const del = d * c; h *= del; if (Math.abs(del - 1) < 1e-14) break; }
    return Math.exp(-x + a * Math.log(x) - lgam(a)) * h; }
  const chi2p = (x, df) => gammq(df / 2, x / 2);
  function bh(ps) { const idx = ps.map((p, i) => [p, i]).sort((a, b) => a[0] - b[0]), m = ps.length, out = new Array(m); let prev = 1;
    for (let r = m - 1; r >= 0; r--) { const v = Math.min(prev, idx[r][0] * m / (r + 1)); prev = v; out[idx[r][1]] = Math.min(1, v); } return out; }

  function comb(n, k) { if (k < 0 || k > n) return 0; let r = 1; for (let j = 1; j <= k; j++) r = r * (n - k + j) / j; return r; }
  const CNK = comb(49, 6), PM = [null];
  for (let j = 1; j <= 6; j++) { const o = new Float64Array(50); for (let b = j; b <= 43 + j; b++) o[b] = comb(b - 1, j - 1) * comb(49 - b, 6 - j) / CNK; PM.push(o); }
  let simData = null, simKey = '';

  // počty přechodů "číslo a na pozici i -> číslo b na pozici j" (index ((i*50+a)*6+j)*50+b)
  function kombiPocty(draws, ix) {
    const c = new Int32Array(6 * 50 * 6 * 50);
    for (const t of ix) { const p = draws[t], q = draws[t + 1];
      for (let i = 0; i < 6; i++) { const base = (i * 50 + p[i]) * 6;
        for (let j = 0; j < 6; j++) c[(base + j) * 50 + q[j]]++; } }
    return c;
  }
  function kombiRadky(c, cnt, nmin, emin, filtr) {          // vrací řádky s očekáváním >= emin
    const out = [];
    for (let i = 0; i < 6; i++) for (let a = 1; a <= 49; a++) { const n = cnt[i * 50 + a]; if (n < nmin) continue;
      for (let j = 0; j < 6; j++) for (let b = j + 1; b <= 43 + j + 1; b++) { const pm = PM[j + 1][b]; if (!pm) continue; const E = n * pm; if (E < emin) continue;
        const o = c[((i * 50 + a) * 6 + j) * 50 + b], z = (o - E) / Math.sqrt(E * (1 - pm));
        if (filtr && !filtr(i + 1, a, j + 1, b)) continue;
        out.push({ i: i + 1, a: a, j: j + 1, b: b, o: o, e: E, z: z }); } }
    return out;
  }
  function kombiMax(c, cnt, nmin, emin) {
    let m = 0;
    for (let i = 0; i < 6; i++) for (let a = 1; a <= 49; a++) { const n = cnt[i * 50 + a]; if (n < nmin) continue;
      for (let j = 0; j < 6; j++) for (let b = j + 1; b <= 44 + j; b++) { const pm = PM[j + 1][b]; if (!pm) continue; const E = n * pm; if (E < emin) continue;
        const z = Math.abs(c[((i * 50 + a) * 6 + j) * 50 + b] - E) / Math.sqrt(E * (1 - pm)); if (z > m) m = z; } }
    return m;
  }

  function indexyDvojic(W, rezim, offset) {          // indexy t (relativně v okně) pro dvojice (t, t+1)
    const ix = [];
    for (let t = 0; t < W - 1; t++) {
      if (rezim !== 'vse') { const c = T.charAt(offset + t + 1), c0 = T.charAt(offset + t); if (c0 === '?' || c === '?') continue; if (rezim === 'odp' && c !== 'O') continue; if (rezim === 'vec' && c !== 'V') continue; }
      ix.push(t);
    }
    return ix;
  }
  function soucty(draws, ix) {
    const cnt = new Int32Array(6 * 50), sums = new Float64Array(6 * 50 * 6);
    for (const t of ix) { const p = draws[t], q = draws[t + 1];
      for (let i = 0; i < 6; i++) { const cell = i * 50 + p[i]; cnt[cell]++; const o = cell * 6;
        sums[o] += q[0]; sums[o + 1] += q[1]; sums[o + 2] += q[2]; sums[o + 3] += q[3]; sums[o + 4] += q[4]; sums[o + 5] += q[5]; } }
    return { cnt: cnt, sums: sums };
  }
  function bunky(s, nmin, pocitatP) {
    const out = [];
    for (let i = 0; i < 6; i++) for (let a = 1; a <= 49; a++) { const cell = i * 50 + a, n = s.cnt[cell]; if (n < nmin) continue;
      const m = [], d = []; let sm = 0; for (let j = 0; j < 6; j++) { const v = s.sums[cell * 6 + j] / n; m.push(v); d.push(v - MU[j]); sm += v; }
      let t2 = 0; for (let p = 0; p < 6; p++) for (let q = 0; q < 6; q++) t2 += d[p] * SINV[p][q] * d[q]; t2 *= n;
      out.push({ i: i + 1, a: a, n: n, m: m, t2: t2, p: pocitatP ? chi2p(t2, 6) : null, suma: sm }); }
    return out;
  }
  function shrink(bs) {
    let num = 0, den = 0; for (const b of bs) { b.v = VARS / b.n; const w = 1 / (b.v * b.v); num += w * ((b.suma - MUS) ** 2 - b.v); den += w; }
    const tau2 = Math.max(0, num / den);
    for (const b of bs) { const B = tau2 / (tau2 + b.v); b.B = B; b.sh = MUS + B * (b.suma - MUS); b.zs = (b.suma - MUS) / Math.sqrt(b.v); }
    return tau2;
  }
  const f1 = x => x.toFixed(1), pad = m => String(m).padStart(2, '0');

  function prepocitat(simulovat) {
    let n = parseInt($('pp-n').value, 10); if (!n || n < 0 || n > D.length) n = D.length; if (n < 200) n = Math.min(200, D.length);
    const rezim = $('pp-rezim').value, nmin = Math.max(20, parseInt($('pp-min').value, 10) || 50);
    const off = D.length - n, okno = D.slice(off), ix = indexyDvojic(n, rezim, off);
    const klic = n + '|' + rezim + '|' + nmin + '|' + $('pp-emin').value; if (klic !== simKey) { simData = null; simKey = klic; }
    const s = soucty(okno, ix), bs = bunky(s, nmin, true);
    if (!bs.length) { $('pp-tab').innerHTML = '<p>Žádná buňka nemá dost pozorování — zvyšte počet tahů nebo snižte minimum.</p>'; $('pp-detail').innerHTML = ''; $('pp-souhrn').textContent = ''; return; }
    const tau2 = shrink(bs), pb = bh(bs.map(b => b.p)); bs.forEach((b, k) => b.pbh = pb[k]);
    const sim = simData;
    if (sim) { for (const b of bs) { let ge = 0; for (let k = 0; k < sim.max.length; k++) if (sim.max[k] >= b.t2 - 1e-9) ge++; b.padj = (ge + 1) / (sim.max.length + 1); } }
    const p05 = bs.filter(b => b.p < 0.05).length;
    let omni = '';
    if (sim) { let ge = 0; for (const c of sim.p05) if (c >= p05) ge++; omni = ' · omnibus p (počet buněk s p<0,05) = ' + ((ge + 1) / (sim.p05.length + 1)).toFixed(3); }
    $('pp-info').textContent = 'Okno: posledních ' + n + ' tahů · dvojic (tah → další tah): ' + ix.length + ' · buněk (pozice × číslo) s ≥ ' + nmin + ' pozorováními: ' + bs.length +
      (sim ? ' · p-hodnoty z ' + sim.max.length + ' simulací' : ' · korigované p zatím nespočítáno');
    $('pp-souhrn').textContent = 'Buněk s p < 0,05 před korekcí: ' + p05 + ' (při férové loterii se čeká ≈ ' + (0.05 * bs.length).toFixed(1) + ')' + omni +
      ' · rozptyl mezi buňkami τ² = ' + tau2.toFixed(2) + (tau2 === 0 ? ' (shrinkage stáhne všechny buňky na teoretický průměr 150)' : '');
    // tabulka
    const poz = parseInt($('pp-poz').value, 10), cis = parseInt($('pp-cislo').value, 10), top = Math.max(3, Math.min(100, parseInt($('pp-top').value, 10) || 15));
    let rows = bs.filter(b => (!poz || b.i === poz) && (!cis || b.a === cis)).sort((u, w) => u.p - w.p).slice(0, top);
    let h = '<table><thead><tr><th>Pozice</th><th>Číslo</th><th>Počet</th><th>Průměr 1.–6. čísla dalšího tahu</th><th>Průměrný součet</th><th>Součet (shrinkage)</th><th>T²</th><th>p</th><th>p (BH)</th><th>p (korig., simulace)</th></tr></thead><tbody>';
    for (const b of rows) { const st = (b.padj !== undefined && b.padj < 0.05) ? " style='background:rgba(255,193,7,.30);font-weight:600'" : '';
      h += '<tr' + st + '><td class="mono-num">' + b.i + '</td><td class="mono-num">' + pad(b.a) + '</td><td class="mono-num">' + b.n + '</td><td class="mono-num">' + b.m.map(f1).join(' · ') +
        '</td><td class="mono-num">' + f1(b.suma) + '</td><td class="mono-num">' + f1(b.sh) + '</td><td class="mono-num">' + b.t2.toFixed(1) + '</td><td class="mono-num">' + b.p.toFixed(4) +
        '</td><td class="mono-num">' + b.pbh.toFixed(3) + '</td><td class="mono-num">' + (b.padj !== undefined ? b.padj.toFixed(3) : '–') + '</td></tr>'; }
    $('pp-tab').innerHTML = h + '</tbody></table><div style="color:var(--text-dim); font-size:.8rem; margin-top:.4rem;">Teoretický průměr 1.–6. čísla: ' + MU.map(f1).join(' · ') + ' (součet 150).</div>';
    // přechod "číslo@pozice -> číslo@pozice"
    {
      const jj = parseInt($('pp-j').value, 10), emin = Math.max(1, parseFloat($('pp-emin').value) || 5);
      const kc = kombiPocty(okno, ix);
      const kr = kombiRadky(kc, s.cnt, nmin, emin, (i, a, j, b) => (!poz || i === poz) && (!cis || a === cis) && (!jj || j === jj));
      kr.sort((u, w) => Math.abs(w.z) - Math.abs(u.z));
      const ktop = kr.slice(0, top), km = sim && sim.kmax ? sim.kmax : null;
      const pk = z => { if (!km) return '–'; let ge = 0; for (let k = 0; k < km.length; k++) if (km[k] >= Math.abs(z) - 1e-9) ge++; return ((ge + 1) / (km.length + 1)).toFixed(3); };
      let hk = '<div class="vysledek-nadpis">Přechod: číslo na pozici i → číslo na pozici j v dalším tahu (' + kr.length + ' kombinací splňuje filtr a očekávání ≥ ' + emin + '×)</div>' +
        '<div style="overflow-x:auto"><table><thead><tr><th>Z (pozice · číslo)</th><th>Do (pozice · číslo)</th><th>Pozorováno</th><th>Očekáváno</th><th>Lift</th><th>z</th><th>p (korig., simulace)</th></tr></thead><tbody>';
      for (const r of ktop) { const p = pk(r.z), st = (p !== '–' && parseFloat(p) < 0.05) ? " style='background:rgba(255,193,7,.30);font-weight:600'" : '';
        hk += '<tr' + st + '><td class="mono-num">' + r.i + '. · ' + pad(r.a) + '</td><td class="mono-num">' + r.j + '. · ' + pad(r.b) + '</td><td class="mono-num">' + r.o + '×</td><td class="mono-num">' + r.e.toFixed(1) +
          '×</td><td class="mono-num">' + (r.o / r.e).toFixed(2) + '</td><td class="mono-num">' + (r.z >= 0 ? '+' : '') + r.z.toFixed(2) + '</td><td class="mono-num">' + pk(r.z) + '</td></tr>'; }
      if (!ktop.length) hk += '<tr><td colspan="7">Žádná kombinace nesplňuje filtr (snižte minimální očekávání nebo zvyšte počet tahů).</td></tr>';
      $('pp-kombi').innerHTML = hk + '</tbody></table></div><div style="color:var(--text-dim); font-size:.8rem; margin-top:.4rem;">„Očekáváno“ = počet výskytů čísla a na pozici i × teoretická pravděpodobnost, že číslo b bude j-tým nejmenším v tahu (férová loterie). Popisné srovnání s historií, ne tip na příští tah. Korigované p bere v úvahu všechny kombinace pozic a čísel splňující minimální očekávání, ne jen zobrazený filtr.</div>';
    }
    // detail jedné buňky
    let det = '';
    if (poz && cis) {
      const b = bs.find(x => x.i === poz && x.a === cis);
      if (!b) det = '<p>Buňka (pozice ' + poz + ', číslo ' + cis + ') má méně než ' + nmin + ' pozorování.</p>';
      else {
        const nb = new Int32Array(50); for (const t of ix) if (okno[t][poz - 1] === cis) for (const x of okno[t + 1]) nb[x]++;
        const E = b.n * 6 / 49, sd = Math.sqrt(b.n * (6 / 49) * (43 / 49));
        const succ = []; for (let x = 1; x <= 49; x++) succ.push({ x: x, o: nb[x], lift: nb[x] / E, z: (nb[x] - E) / sd });
        succ.sort((u, w) => Math.abs(w.z) - Math.abs(u.z));
        det = '<div class="vysledek-nadpis">Detail: číslo ' + pad(cis) + ' na pozici ' + poz + ' (' + b.n + '×) — následující tah</div>' +
          '<div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem;"><div><table><thead><tr><th>Pozice dalšího tahu</th><th>Průměr</th><th>Teorie</th><th>z</th></tr></thead><tbody>' +
          b.m.map((v, j) => '<tr><td class="mono-num">' + (j + 1) + '</td><td class="mono-num">' + v.toFixed(2) + '</td><td class="mono-num">' + MU[j].toFixed(2) + '</td><td class="mono-num">' +
            (((v - MU[j]) / Math.sqrt(SIG[j][j] / b.n)) >= 0 ? '+' : '') + ((v - MU[j]) / Math.sqrt(SIG[j][j] / b.n)).toFixed(2) + '</td></tr>').join('') + '</tbody></table></div>' +
          '<div><table><thead><tr><th>Následující číslo</th><th>Počet</th><th>Očekáváno</th><th>Lift</th><th>z</th></tr></thead><tbody>' +
          succ.slice(0, 10).map(r => '<tr><td class="mono-num">' + pad(r.x) + '</td><td class="mono-num">' + r.o + '×</td><td class="mono-num">' + E.toFixed(1) + '×</td><td class="mono-num">' + r.lift.toFixed(2) +
            '</td><td class="mono-num">' + (r.z >= 0 ? '+' : '') + r.z.toFixed(2) + '</td></tr>').join('') + '</tbody></table></div></div>';
      }
    }
    $('pp-detail').innerHTML = det;
    $('pp-pozn').textContent = 'Každý z ' + bs.length + ' řádků je samostatný test; i u zcela férové loterie vyjde zhruba každý dvacátý na hladině 0,05. Rozhoduje korigované p. Shrinkage součet je opatrný odhad: čím méně pozorování, tím blíž teoretickým 150.';
    if (simulovat) simulovatFce(n, rezim, nmin, ix);
  }
  function simulovatFce(n, rezim, nmin, ix) {
    const S = Math.max(50, Math.min(1000, parseInt($('pp-sim').value, 10) || 100)), btn = $('pp-p'), mx = [], c05 = [], km = []; btn.disabled = true; let i = 0;
    function nahodny() { const pool = []; for (let k = 1; k <= 49; k++) pool.push(k); const r = [];
      for (let k = 0; k < 6; k++) { const j = k + Math.floor(Math.random() * (49 - k)); const t = pool[k]; pool[k] = pool[j]; pool[j] = t; r.push(pool[k]); } return r.sort((a, b) => a - b); }
    function davka() {
      const konec = Math.min(S, i + 3);
      for (; i < konec; i++) { const fake = []; for (let k = 0; k < n; k++) fake.push(nahodny());
        const sc = soucty(fake, ix), bs = bunky(sc, nmin, true); let m = 0, c = 0; for (const b of bs) { if (b.t2 > m) m = b.t2; if (b.p < 0.05) c++; } mx.push(m); c05.push(c);
        km.push(kombiMax(kombiPocty(fake, ix), sc.cnt, nmin, Math.max(1, parseFloat($('pp-emin').value) || 5))); }
      btn.textContent = 'Simuluji… ' + i + '/' + S;
      if (i < S) setTimeout(davka, 0); else { simData = { max: mx, p05: c05, kmax: km }; btn.disabled = false; btn.textContent = 'Dopočítat p (simulace)'; prepocitat(false); }
    }
    davka();
  }
  document.querySelectorAll('.pp-rychle').forEach(b => b.addEventListener('click', () => { const v = parseInt(b.getAttribute('data-n'), 10); $('pp-n').value = v === 0 ? D.length : v; prepocitat(false); }));
  ['pp-n', 'pp-rezim', 'pp-poz', 'pp-cislo', 'pp-min', 'pp-top', 'pp-j', 'pp-emin'].forEach(id => $(id).addEventListener('change', () => prepocitat(false)));
  $('pp-p').addEventListener('click', () => prepocitat(true));
  prepocitat(false);
})();
</script>
"""


# ---------------------------------------------------------------------
# POZIČNÍ PŘECHODY ČÍSEL POSLEDNÍHO TAHU
# Pro každé z 6 čísel posledního tahu (číslo a na pozici i) se v zadaném
# řetězci tahů vezmou všechny NÁSLEDUJÍCÍ tahy a spočítá se: průměr 6 pozic
# dalšího tahu + Hotellingovo T² (teorie férové loterie), shrinkage součet,
# a rozklad přechodu a@i -> b@j (číslo b na pozici j dalšího tahu).
# Korekce: BH přes těchto 6 buněk + simulace férové loterie, která podmíněně
# na skutečné počty n buňky vygeneruje n náhodných "dalších tahů" a bere
# maximum přes těchto 6 buněk (a-priori výběr: čísla posledního tahu).
# ---------------------------------------------------------------------
def poz_rozbor_tahu(retezec, cil_serazeny, pocet_simulaci=150, seed=777, n_min=20, e_min=5.0, ix_dvojic=None):
    import bisect
    serazene = [sorted(d) for d in retezec]
    ix = list(range(len(serazene) - 1)) if ix_dvojic is None else list(ix_dvojic)
    mu = [sum(m * pm for m, pm in rozdeleni_poradove_statistiky(i, 49, 6).items()) for i in range(1, 7)]
    sig = _kovariance_poradovych()
    sinv = _inverze_matice(sig)
    var_suma = sum(sum(r) for r in sig)
    mu_suma = sum(mu)
    pmf = [None] + [rozdeleni_poradove_statistiky(j, 49, 6) for j in range(1, 7)]
    cnt, sums = _soucty_pozice_cisla(serazene, ix)

    # tau² z buněk s n >= 50 (jako v celohistorické analýze)
    bunky50 = _vyhodnot_bunky(cnt, sums, mu, sinv, 50)
    for b in bunky50:
        b["v"] = var_suma / b["n"]
    if bunky50:
        w2 = [1.0 / (b["v"] ** 2) for b in bunky50]
        tau2 = max(0.0, sum(w * ((b["suma"] - mu_suma) ** 2 - b["v"]) for w, b in zip(w2, bunky50)) / sum(w2))
    else:
        tau2 = 0.0

    def vazeny_prumery(n, pocty_jb):
        """Pro každou pozici j vážený průměr VŠECH cílových čísel b, váha = přebytek
        přechodu nad očekáváním max(0, pozorováno - očekáváno). Není to max ani min:
        zahrnuje všechna nadprůměrně častá čísla podle síly jejich přebytku."""
        out = []
        for j in range(6):
            sw = sb = 0.0
            for b, pm in pmf[j + 1].items():
                w = pocty_jb[j].get(b, 0) - n * pm
                if w > 0:
                    sw += w
                    sb += w * b
            out.append(sb / sw if sw > 0 else None)
        return out

    def prispevatele(n, pocty_jb, k=3):
        """Pro každou pozici j konkrétní čísla s největším přebytkem nad očekáváním
        (z nich se skládá vážený průměr): [(b, pozorováno, očekáváno), ...]."""
        out = []
        for j in range(6):
            kand = [(b, pocty_jb[j].get(b, 0), n * pm) for b, pm in pmf[j + 1].items()
                    if pocty_jb[j].get(b, 0) - n * pm > 0]
            kand.sort(key=lambda x: -(x[1] - x[2]))
            out.append(kand[:k])
        return out

    def t2_a_komba(n, soucty_j, pocty_jb):
        m = [x / n for x in soucty_j]
        d = [m[j] - mu[j] for j in range(6)]
        t2 = n * sum(d[p] * sinv[p][q] * d[q] for p in range(6) for q in range(6))
        komba = []
        for j in range(6):
            for b, pm in pmf[j + 1].items():
                E = n * pm
                if E < e_min:
                    continue
                o = pocty_jb[j].get(b, 0)
                komba.append((j + 1, b, o, E, (o - E) / math.sqrt(E * (1 - pm))))
        return m, t2, komba

    radky = []
    for i, a in enumerate(cil_serazeny):
        n = cnt[i][a]
        radek = {"i": i + 1, "a": a, "n": n}
        if n < n_min:
            radek["nedostatek"] = True
            radky.append(radek)
            continue
        pocty_jb = [dict() for _ in range(6)]
        for t in ix:
            if serazene[t][i] == a:
                nxt = serazene[t + 1]
                for j in range(6):
                    pocty_jb[j][nxt[j]] = pocty_jb[j].get(nxt[j], 0) + 1
        m, t2, komba = t2_a_komba(n, sums[i][a], pocty_jb)
        v = var_suma / n
        B = tau2 / (tau2 + v)
        radek.update({"m": m, "t2": t2, "p": chi2_p_hodnota(t2, 6), "suma": sum(m),
                      "vazeny": vazeny_prumery(n, pocty_jb),
                      "prispevatele": prispevatele(n, pocty_jb),
                      "suma_shrunk": mu_suma + B * (sum(m) - mu_suma),
                      "pocty_jb": pocty_jb, "komba": komba,
                      "nejlepsi": max(komba, key=lambda x: abs(x[4])) if komba else None})
        radky.append(radek)

    ok = [r for r in radky if not r.get("nedostatek")]
    if ok:
        bh = benjamini_hochberg([(f"{r['i']}-{r['a']}", r["p"]) for r in ok])
        bhl = {x["nazev"]: x for x in bh}
        for r in ok:
            r["p_bh"] = bhl[f"{r['i']}-{r['a']}"]["p_upravena"]
        # simulace férové loterie podmíněná skutečnými n buněk
        rng = random.Random(seed)
        pop = list(range(1, 50))
        sim_t2, sim_z = [], []
        sim_vaz = [[[] for _ in range(6)] for _ in ok]      # [buňka][j] -> hodnoty z simulací
        sim_agg = []
        n_tot = sum(r["n"] for r in ok)
        for _ in range(pocet_simulaci):
            mt, mz = 0.0, 0.0
            agg_soucty = [0.0] * 6
            for ri, r in enumerate(ok):
                n = r["n"]
                soucty_j = [0.0] * 6
                pj = [dict() for _ in range(6)]
                for _k in range(n):
                    q = sorted(rng.sample(pop, 6))
                    for j in range(6):
                        soucty_j[j] += q[j]
                        pj[j][q[j]] = pj[j].get(q[j], 0) + 1
                _, t2s, ks = t2_a_komba(n, soucty_j, pj)
                for j in range(6):
                    agg_soucty[j] += soucty_j[j]
                for j, vj in enumerate(vazeny_prumery(n, pj)):
                    if vj is not None:
                        sim_vaz[ri][j].append(vj)
                if t2s > mt:
                    mt = t2s
                for (_, _, _, _, z) in ks:
                    if abs(z) > mz:
                        mz = abs(z)
            sim_t2.append(mt)
            sim_z.append(mz)
            dA = [agg_soucty[j] / n_tot - mu[j] for j in range(6)]
            sim_agg.append(n_tot * sum(dA[p_] * sinv[p_][q_] * dA[q_] for p_ in range(6) for q_ in range(6)))
        sim_t2.sort(); sim_z.sort()

        def p_ge(h, s):
            n_ge = len(s) - bisect.bisect_left(s, h - 1e-12)
            return (n_ge + 1) / (len(s) + 1)

        for ri, r in enumerate(ok):
            zw = []
            for j in range(6):
                v = sim_vaz[ri][j]
                if r["vazeny"][j] is None or len(v) < 10:
                    zw.append(None)
                    continue
                mm = sum(v) / len(v)
                sd = math.sqrt(sum((x - mm) ** 2 for x in v) / (len(v) - 1))
                zw.append((r["vazeny"][j] - mm) / sd if sd > 0 else None)
            r["vazeny_z"] = zw
        # souhrnný vážený průměr přes čísla tahu (váhy = počty pozorování buněk)
        M = [sum(r["n"] * r["m"][j] for r in ok) / n_tot for j in range(6)]
        dM = [M[j] - mu[j] for j in range(6)]
        t2_agg = n_tot * sum(dM[p_] * sinv[p_][q_] * dM[q_] for p_ in range(6) for q_ in range(6))
        sim_agg.sort()
        # sdružená konkrétní čísla: pozorované a očekávané počty sečtené přes buňky
        sdruzena, sdruzeny_vazeny = [], []
        for j in range(6):
            kand, sw, sb = [], 0.0, 0.0
            for b, pm in pmf[j + 1].items():
                o = sum(r["pocty_jb"][j].get(b, 0) for r in ok)
                E = sum(r["n"] for r in ok) * pm
                if E >= e_min:
                    kand.append((b, o, E, (o - E) / math.sqrt(E * (1 - pm))))
                if o - E > 0:
                    sw += o - E
                    sb += (o - E) * b
            kand.sort(key=lambda x: -x[3])
            sdruzena.append(kand[:3])
            sdruzeny_vazeny.append(sb / sw if sw > 0 else None)
        agregat = {"cisla": sdruzena, "vazeny": sdruzeny_vazeny,
                   "m": M, "n": n_tot, "t2": t2_agg, "p": chi2_p_hodnota(t2_agg, 6),
                   "p_sim": p_ge(t2_agg, sim_agg), "suma": sum(M)}
        for r in ok:
            r["p_sim_t2"] = p_ge(r["t2"], sim_t2)
            if r["nejlepsi"]:
                r["p_sim_komba"] = p_ge(abs(r["nejlepsi"][4]), sim_z)
    return {"radky": radky, "tau2": tau2, "mu": mu, "pocet_simulaci": pocet_simulaci,
            "agregat": agregat if ok else None,
            "pocet_komb_ocekavano": sum(len(r.get("komba", [])) for r in radky)}


def _poz_matice_html(vysl, nadpisy=("2) ", "3) ")):
    """Matice konkrétních čísel dalšího tahu (vážený průměr; nejnadprůměrnější číslo) pro čísla jednoho tahu."""
    if not vysl:
        return ""
    dim = "font-size:.78em; opacity:.7"
    ok = [r for r in vysl["radky"] if not r.get("nedostatek")]
    ag = vysl.get("agregat")
    # (2) a (3) matice konkrétních čísel
    hlavicka = "<th>Pozice dalšího tahu</th>" + "".join(
        f"<th style='text-align:center'>{r['i']}. · <b>{r['a']:02d}</b><br><span style='{dim}'>n = {r['n']}</span></th>"
        for r in ok) + (f"<th style='text-align:center; border-left:2px solid var(--border,#888)'>Σ všech {len(ok)}</th>" if ag else "")
    sigma_td = "text-align:center; border-left:2px solid var(--border,#888); background:rgba(127,127,127,.08)"

    def bunka_vazeny(r, j):
        v, z = r["vazeny"][j], (r["vazeny_z"][j] if r.get("vazeny_z") else None)
        if v is None:
            return "<td style='text-align:center'>–</td>"
        pr = " · ".join(f"{b:02d}" for b, _o, _E in r["prispevatele"][j])
        zvyr = " style='text-align:center; background:rgba(255,193,7,.25)'" if (z is not None and abs(z) >= 2) else " style='text-align:center'"
        return (f"<td{zvyr}><b style='font-size:1.15em'>{int(round(v)):02d}</b><br>"
                f"<span style='{dim}'>Ø {v:.1f}" + (f" · z {z:+.1f}" if z is not None else "") + f"</span><br>"
                f"<span style='{dim}'>z čísel: {pr}</span></td>")

    def bunka_nej(r, j):
        kand = [k for k in r.get("komba", []) if k[0] == j + 1]
        if not kand:
            return "<td style='text-align:center'>–</td>"
        _j, b, o, E, z = max(kand, key=lambda k: k[4])
        return (f"<td style='text-align:center'><b style='font-size:1.15em'>{b:02d}</b><br>"
                f"<span style='{dim}'>{o}× / {E:.1f}×</span></td>")

    def matice(nadpis, popis, fce_bunky, sigma_fce):
        radky = []
        for j in range(6):
            tds = "".join(fce_bunky(r, j) for r in ok)
            if ag:
                tds += f"<td style='{sigma_td}'>{sigma_fce(j)}</td>"
            radky.append(f"<tr><th style='text-align:center'>{j + 1}.</th>{tds}</tr>")
        return (f"<div class='vysledek-nadpis' style='margin-top:1.1rem'>{nadpis}</div>"
                f"<div style='overflow-x:auto'><table><thead><tr>{hlavicka}</tr></thead><tbody>{''.join(radky)}</tbody></table></div>"
                f"<div style='{dim}; margin:.3rem 0 0'>{popis}</div>")

    def sigma_vazeny(j):
        v = ag["vazeny"][j]
        if v is None:
            return "–"
        pr = " · ".join(f"{b:02d}" for b, _o, _E, _z in ag["cisla"][j])
        return (f"<b style='font-size:1.15em'>{int(round(v)):02d}</b><br><span style='{dim}'>Ø {v:.1f}</span><br>"
                f"<span style='{dim}'>z čísel: {pr}</span>")

    def sigma_nej(j):
        if not ag["cisla"][j]:
            return "–"
        b, o, E, _z = ag["cisla"][j][0]
        return f"<b style='font-size:1.15em'>{b:02d}</b><br><span style='{dim}'>{o}× / {E:.1f}×</span>"

    m1 = matice(nadpisy[0] + "Vážený průměr cílových čísel (konkrétní číslo na každé pozici dalšího tahu)",
                "Velké číslo = vážený průměr zaokrouhlený na konkrétní číslo; váha čísla = jeho přebytek nad očekáváním. "
                "Ø = nezaokrouhlený průměr, z = odchylka od simulace férové loterie (žlutě |z| ≥ 2), „z čísel“ = tři čísla "
                "s největším přebytkem, z nichž se průměr nejvíc skládá.",
                bunka_vazeny, sigma_vazeny) if ok else ""
    m2 = matice(nadpisy[1] + "Nejnadprůměrnější číslo na každé pozici dalšího tahu",
                "Číslo, které se po daném čísle na dané pozici objevilo nejvíc nad očekávání (pozorováno× / očekáváno×).",
                bunka_nej, sigma_nej) if ok else ""
    return m1 + m2


def _poz_posledni_html(nazev_casu, cisla, vysl, rozbor_rows, nazev_rezimu, klic_m, klic_pocet, klic_oc, klic_bh):
    """Přehledné rozložení pro jeden režim:
    (1) souhrn testů (jeden řádek na číslo tahu + součtový řádek),
    (2) matice „vážený průměr cílových čísel“ (řádky = pozice dalšího tahu, sloupce = čísla tahu + Σ),
    (3) matice „nejnadprůměrnější číslo“ ve stejném uspořádání,
    (4) srovnání s dosavadním rozborem (a → m) a pozičním rozkladem."""
    if not vysl:
        return ""
    pmf = [None] + [rozdeleni_poradove_statistiky(j, 49, 6) for j in range(1, 7)]
    dim = "font-size:.78em; opacity:.7"
    ok = [r for r in vysl["radky"] if not r.get("nedostatek")]
    ag = vysl.get("agregat")

    # (1) souhrn testů
    radkyA = []
    for r in vysl["radky"]:
        if r.get("nedostatek"):
            radkyA.append(f"<tr><td class='mono-num'>{r['i']}. · {r['a']:02d}</td><td class='mono-num'>{r['n']}</td>"
                          f"<td colspan='6'>málo pozorování</td></tr>")
            continue
        sig = " style='background:rgba(255,193,7,.30);font-weight:600'" if r["p_sim_t2"] < 0.05 else ""
        radkyA.append(
            f"<tr{sig}><td class='mono-num'>{r['i']}. · {r['a']:02d}</td><td class='mono-num'>{r['n']}</td>"
            f"<td class='mono-num'>{r['suma']:.1f}</td><td class='mono-num'>{r['suma_shrunk']:.1f}</td>"
            f"<td class='mono-num'>{r['t2']:.1f}</td><td class='mono-num'>{r['p']:.3f}</td>"
            f"<td class='mono-num'>{r['p_bh']:.3f}</td><td class='mono-num'>{r['p_sim_t2']:.3f}</td></tr>")
    if ag:
        radkyA.append(
            f"<tr style='border-top:2px solid var(--border,#888); font-weight:600'><td class='mono-num'>Σ všech {len(ok)}</td>"
            f"<td class='mono-num'>{ag['n']}</td><td class='mono-num'>{ag['suma']:.1f}</td><td class='mono-num'>–</td>"
            f"<td class='mono-num'>{ag['t2']:.1f}</td><td class='mono-num'>{ag['p']:.3f}</td>"
            f"<td class='mono-num'>–</td><td class='mono-num'>{ag['p_sim']:.3f}</td></tr>")
    souhrn = (
        "<div class='vysledek-nadpis'>1) Souhrn: liší se celý další tah od férové loterie?</div>"
        "<div style='overflow-x:auto'><table><thead><tr><th>Pozice · číslo</th><th>Počet</th><th>Průměrný součet dalšího tahu</th>"
        "<th>Součet (shrinkage)</th><th>T²</th><th>p</th><th>p (BH, 6 čísel)</th><th>p (simulace)</th></tr></thead>"
        f"<tbody>{''.join(radkyA)}</tbody></table></div>"
        + (f"<div style='{dim}; margin:.3rem 0 0'>Σ: vážený průměr 1.–6. čísla dalšího tahu (váhy = počty n) "
           f"{' · '.join(f'{x:.1f}' for x in ag['m'])}, teorie {' · '.join(f'{x:.1f}' for x in vysl['mu'])}. "
           f"Teoretický součet 150.</div>" if ag else ""))

    m1m2 = _poz_matice_html(vysl)

    # (4) srovnání s dosavadním rozborem
    radkyB = []
    for r, ex in zip(vysl["radky"], rozbor_rows):
        if r.get("nedostatek"):
            continue
        m = ex.get(klic_m)
        if m is not None:
            dosavadni = (f"<b>{r['a']:02d} → {m:02d}</b><br><span style='{dim}'>{ex[klic_pocet]}× (oček. {ex[klic_oc]:.1f})"
                         f"<br>p(BH) = {ex[klic_bh]:.3f}</span>")
            celkem_m = sum(r["pocty_jb"][j].get(m, 0) for j in range(6))
            nj = max(range(6), key=lambda j: r["pocty_jb"][j].get(m, 0))
            kj = r["pocty_jb"][nj].get(m, 0)
            ej = r["n"] * pmf[nj + 1].get(m, 0.0)
            rozklad = (f"<b>{r['a']:02d} → {m:02d}</b> při pozici {r['i']}<br><span style='{dim}'>{celkem_m}× z {r['n']} "
                       f"(oček. {r['n'] * 6 / 49:.1f})<br>nejčastěji jako {nj + 1}. číslo: {kj}× (oček. {ej:.1f})</span>")
        else:
            dosavadni, rozklad, m = "–", "–", None
        nej = r["nejlepsi"]
        if nej:
            j, b, o, E, z = nej
            poz_txt = (f"<b>{r['i']}. {r['a']:02d} → {j}. {b:02d}</b><br><span style='{dim}'>{o}× (oček. {E:.1f})"
                       f"<br>z = {z:+.2f} · p(sim.) = {r['p_sim_komba']:.3f}</span>")
            shoda = "ano" if (m is not None and b == m) else "ne"
        else:
            poz_txt, shoda = "–", "–"
        radkyB.append(f"<tr><td class='mono-num'>{r['i']}. · {r['a']:02d}</td><td>{dosavadni}</td>"
                      f"<td>{rozklad}</td><td>{poz_txt}</td><td class='mono-num' style='text-align:center'>{shoda}</td></tr>")
    srovnani = (
        "<div class='vysledek-nadpis' style='margin-top:1.1rem'>4) Srovnání s dosavadním rozborem — rozklad přechodu podle pozice</div>"
        "<div style='overflow-x:auto'><table><thead><tr><th>Pozice · číslo</th><th>Dosavadní „nejsilnější přechod“ (bez pozic)</th>"
        "<th>Tentýž přechod, když je číslo na této pozici</th><th>Nejsilnější poziční přechod (číslo@pozice → číslo@pozice)</th>"
        f"<th>Stejný cíl</th></tr></thead><tbody>{''.join(radkyB)}</tbody></table></div>")

    n_sig_t2 = sum(1 for r in ok if r["p_sim_t2"] < 0.05)
    n_sig_k = sum(1 for r in ok if r.get("p_sim_komba", 1) < 0.05)
    n_shoda = sum(1 for r, ex in zip(vysl["radky"], rozbor_rows)
                  if not r.get("nedostatek") and r.get("nejlepsi") and ex.get(klic_m) == r["nejlepsi"][1])
    zaver = (f"Shrnutí: celý další tah (T²) se po korekci liší od férové loterie u {n_sig_t2} z {len(ok)} čísel; "
             f"nejsilnější poziční přechod je po korekci významný u {n_sig_k} z {len(ok)}; cíl nejsilnějšího "
             f"pozičního přechodu se shoduje s dosavadním „nejsilnějším přechodem“ u {n_shoda} z {len(ok)} čísel. "
             f"τ² = {vysl['tau2']:.2f}"
             + (" (shrinkage součet = teoretických 150)." if vysl["tau2"] == 0 else "."))
    return f"""
    <h3 style="margin:1.4rem 0 .6rem">{nazev_rezimu}</h3>
    {souhrn}
    {m1m2}
    {srovnani}
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.6rem;">{zaver}</p>"""



_ROZDELENI_JS_BLOK = r"""      // -- automatické rozdělení 6–14 čísel do trojic a dvojic podle historie --
      // Výběr skupin se dělá na „výběrové“ části historie; posledních N tahů (výchozí 3000) se při
      // výběru nepoužije a slouží k ČESTNÉMU OVĚŘENÍ. Navíc se simulací férové loterie spočítá p
      // korigované na to, že se vybíralo z desítek až stovek dvojic a trojic (viz minimum p přes
      // všechny kandidáty).
      const ROZDELENI_MIN = 6, ROZDELENI_MAX = 14, ROZDELENI_SIMULACI = 300;

      function vsechnyKombinaceZeSady(cisla, velikost) {
        const vysledek = [];
        function pomoc(start, aktualni) {
          if (aktualni.length === velikost) { vysledek.push(aktualni.slice()); return; }
          for (let i = start; i < cisla.length; i++) {
            aktualni.push(cisla[i]);
            pomoc(i + 1, aktualni);
            aktualni.pop();
          }
        }
        pomoc(0, []);
        return vysledek;
      }

      function frekvenceMasek(drawsData, bitCisla) {
        // maska = které z ZADANÝCH čísel padly v tahu; uchováváme jen masky s >= 2 čísly
        const f = new Map();
        for (const tah of drawsData) {
          let m = 0;
          for (const c of tah) m |= bitCisla[c];
          if (m & (m - 1)) f.set(m, (f.get(m) || 0) + 1);
        }
        return f;
      }

      function poctyKandidatu(kandidati, freq) {
        const vysl = new Array(kandidati.length).fill(0);
        for (const [m, n] of freq) {
          for (let i = 0; i < kandidati.length; i++) {
            if ((m & kandidati[i].maska) === kandidati[i].maska) vysl[i] += n;
          }
        }
        return vysl;
      }

      function tabulkaPoisson(lambda) {
        // p[k] = dvoustranná Poissonova p-hodnota pro pozorování k (předpočítáno pro celé rozumné k)
        const horni = Math.floor(lambda * 8) + 100;
        const lp = new Array(horni + 1);
        for (let k = 0; k <= horni; k++) lp[k] = logPmfPoisson(k, lambda);
        const maxK = Math.min(horni, Math.ceil(lambda + 12 * Math.sqrt(lambda) + 30));
        const p = new Array(maxK + 1);
        for (let k = 0; k <= maxK; k++) {
          let s = 0;
          for (let j = 0; j <= horni; j++) if (lp[j] <= lp[k] + 1e-9) s += Math.exp(lp[j]);
          p[k] = Math.min(1, s);
        }
        return p;
      }
      const pZTabulky = (tab, k) => (k < tab.length ? tab[k] : 0);

      function parsujCiselnySeznam(text) {
        const tokeny = text.split(/[,;\s]+/).filter(Boolean);
        const cisla = [];
        for (const t of tokeny) {
          const n = parseInt(t, 10);
          if (Number.isInteger(n) && n >= 1 && n <= 49 && !cisla.includes(n)) cisla.push(n);
        }
        return cisla;
      }

      function vyberSkupin(cisla, trainData) {
        const bitCisla = new Int32Array(50);
        cisla.forEach((c, i) => { bitCisla[c] = 1 << i; });
        const Ntr = trainData.length;
        const kandidati = [];
        for (const k of [2, 3]) {
          for (const skupina of vsechnyKombinaceZeSady(cisla, k)) {
            let maska = 0;
            skupina.forEach(c => { maska |= bitCisla[c]; });
            kandidati.push({ cisla: skupina, k: k, maska: maska });
          }
        }
        const pocty = poctyKandidatu(kandidati, frekvenceMasek(trainData, bitCisla));
        const tab = { 2: tabulkaPoisson(Ntr * teoretickaPravdepodobnost(2)), 3: tabulkaPoisson(Ntr * teoretickaPravdepodobnost(3)) };
        kandidati.forEach((kd, i) => {
          kd.pocet = pocty[i];
          kd.ocekavano = Ntr * teoretickaPravdepodobnost(kd.k);
          kd.p = pZTabulky(tab[kd.k], pocty[i]);
          kd.typ = TYP_PODLE_VELIKOSTI[kd.k];
        });
        // Řadit podle p vzestupně (nejnápadnější napřed) — dvojice a trojice na stejné škále.
        const serazene = kandidati.slice().sort((a, b) => a.p - b.p);
        const pouzita = new Set();
        const vybrane = [];
        for (const kd of serazene) {
          if (kd.cisla.some(c => pouzita.has(c))) continue;
          vybrane.push(kd);
          kd.cisla.forEach(c => pouzita.add(c));
          if (pouzita.size === cisla.length) break;
        }
        return { vybrane, zbyla: cisla.filter(c => !pouzita.has(c)), kandidati, tab, bitCisla };
      }

      function simulujMinimalniP(cisla, kandidati, Ntr, tab, S, krok, hotovo) {
        // Simulace férové loterie: Ntr náhodných tahů, spočítat p všech dvojic a trojic zadaných čísel
        // a zapamatovat si NEJMENŠÍ p. Skupina s p menším než typické minimum se při výběru z X
        // kandidátů objeví málokdy jen náhodou.
        const m = cisla.length;
        const bit = new Int32Array(50).fill(-1);
        cisla.forEach((c, i) => { bit[c] = i; });
        const pool = []; for (let k = 1; k <= 49; k++) pool.push(k);
        const minima = [];
        let s = 0;
        function davka() {
          const konec = Math.min(S, s + krok);
          for (; s < konec; s++) {
            const pary = new Int32Array(m * m), tri = new Int32Array(m * m * m);
            for (let t = 0; t < Ntr; t++) {
              const hity = [];
              for (let k = 0; k < 6; k++) {
                const j = k + Math.floor(Math.random() * (49 - k));
                const tmp = pool[k]; pool[k] = pool[j]; pool[j] = tmp;
                if (bit[tmp] >= 0) hity.push(bit[tmp]);
              }
              const h = hity.length;
              if (h < 2) continue;
              hity.sort((a, b) => a - b);
              for (let a = 0; a < h; a++) for (let b = a + 1; b < h; b++) {
                pary[hity[a] * m + hity[b]]++;
                for (let c = b + 1; c < h; c++) tri[(hity[a] * m + hity[b]) * m + hity[c]]++;
              }
            }
            let mp = 1;
            for (let a = 0; a < m; a++) for (let b = a + 1; b < m; b++) {
              const p2 = pZTabulky(tab[2], pary[a * m + b]); if (p2 < mp) mp = p2;
              for (let c = b + 1; c < m; c++) { const p3 = pZTabulky(tab[3], tri[(a * m + b) * m + c]); if (p3 < mp) mp = p3; }
            }
            minima.push(mp);
          }
          if (s < S) setTimeout(davka, 0); else hotovo(minima, s);
        }
        davka();
      }

      document.getElementById('rozdeleni-spocitat').addEventListener('click', function() {
        const chybaEl = document.getElementById('rozdeleni-chyba');
        chybaEl.style.display = 'none';
        const cisla = parsujCiselnySeznam(document.getElementById('rozdeleni-vstup').value);

        if (cisla.length < ROZDELENI_MIN || cisla.length > ROZDELENI_MAX) {
          chybaEl.textContent = `Zadej ${ROZDELENI_MIN} až ${ROZDELENI_MAX} různých čísel (1–49) — teď jich je rozpoznáno ${cisla.length}.`;
          chybaEl.style.display = 'block';
          document.getElementById('rozdeleni-tabulka').style.display = 'none';
          document.getElementById('rozdeleni-zbytek').textContent = '';
          return;
        }

        const chrono = aktivniDrawsDataChronologicky;       // vždy nejstarší → nejnovější
        const N = chrono.length;
        let H = parseInt(document.getElementById('rozdeleni-overeni').value, 10) || 0;
        H = Math.max(0, Math.min(H, Math.floor(N * 0.4)));
        if (N - H < 500) { H = 0; }
        const trainData = chrono.slice(0, N - H), holdData = chrono.slice(N - H);
        const vyber = vyberSkupin(cisla, trainData);
        const vybrane = vyber.vybrane, zbyla = vyber.zbyla;

        // ověření na tazích, které se při výběru nepoužily
        let bhHold = {};
        if (H > 0) {
          const fH = frekvenceMasek(holdData, vyber.bitCisla);
          const pocH = poctyKandidatu(vybrane, fH);
          const polozky = vybrane.map((v, i) => {
            v.pocetH = pocH[i];
            v.ocekH = H * teoretickaPravdepodobnost(v.k);
            v.pH = poissonPHodnotaDvoustranna(v.pocetH, v.ocekH);
            return { jmeno: 'S' + i, p: v.pH };
          });
          bhHold = benjaminiHochberg(polozky);
        }

        const tbody = document.getElementById('rozdeleni-tbody');
        const pismena = 'ABCDEFGHIJKL';
        const noveSkupiny = {};
        tbody.innerHTML = vybrane.map(function(v, i) {
          const jmeno = pismena[i] || ('skupina' + (i + 1));
          noveSkupiny[jmeno] = v.cisla.slice().sort((a, b) => a - b);
          const cislaTxt = v.cisla.slice().sort((a, b) => a - b).map(c => String(c).padStart(2, '0')).join(', ');
          const overeni = H > 0
            ? '<td class="mono-num">' + v.pocetH + '× / ' + v.ocekH.toFixed(2) + '×</td><td class="mono-num">' + v.pH.toFixed(4) +
              '</td><td class="mono-num">' + bhHold['S' + i].pUpravena.toFixed(4) + '</td>'
            : '<td class="mono-num">–</td><td class="mono-num">–</td><td class="mono-num">–</td>';
          return '<tr><td class="mono-num">' + jmeno + '</td><td class="mono-num">' + cislaTxt +
                 '</td><td>' + v.typ + '</td><td class="mono-num">' + v.pocet + '× / ' + v.ocekavano.toFixed(2) + '×</td><td class="mono-num">' +
                 v.p.toFixed(4) + '</td><td class="mono-num" id="rozdeleni-pkor-' + i + '">…</td>' + overeni + '</tr>';
        }).join('');
        document.getElementById('rozdeleni-tabulka').style.display = '';
        document.getElementById('rozdeleni-zbytek').textContent =
          (zbyla.length > 0
            ? `Nepoužitá čísla (nešla umístit beze zbytku do dvojice/trojice): ${zbyla.map(c => String(c).padStart(2,'0')).join(', ')}. `
            : '') +
          `Výběr z ${vyber.kandidati.length} kandidátů (dvojic a trojic) na ${trainData.length} tazích` +
          (H > 0 ? `; ověřeno na posledních ${H} tazích, které se při výběru nepoužily.` : '; bez ověřovací části (ověřovací tahy = 0).') +
          ' Tabulka „Vlastní skupiny“ níže se počítá na CELÉ historii, tedy i na tazích použitých při výběru — rozhodující je sloupec „Ověření“.';

        // p korigované na výběr (simulace) — doplní se asynchronně
        simulujMinimalniP(cisla, vyber.kandidati, trainData.length, vyber.tab, ROZDELENI_SIMULACI, 15, function(minima, S) {
          vybrane.forEach(function(v, i) {
            let ge = 0;
            for (const mp of minima) if (mp <= v.p + 1e-12) ge++;
            const el = document.getElementById('rozdeleni-pkor-' + i);
            if (el) el.textContent = ((ge + 1) / (S + 1)).toFixed(3);
          });
        });

        // propsat rovnou do pole "Vlastní skupiny" a spustit plnou analýzu
        const radky = [];
        for (const jmeno of Object.keys(noveSkupiny)) {
          radky.push(jmeno);
          for (const c of noveSkupiny[jmeno]) radky.push(String(c));
        }
        document.getElementById('vlastni-skupiny-vstup').value = radky.join('\n');
        document.getElementById('vlastni-skupiny-spocitat').click();
      });

"""


# ---------------------------------------------------------------------
# POROVNÁNÍ S HISTORIÍ: (A) PODOBNÉ SITUACE PO POSLEDNÍM TAHU, (B) NEDÁVNÉ OKNO vs. ZBYTEK HISTORIE
# (A) Pro poslední tah (zvlášť odpolední a večerní) se v celé historii najdou tahy, které
#     se s ním shodují aspoň v k číslech, a vyhodnotí se, co po nich následovalo
#     (průměr 1.–6. čísla, Hotellingovo T² vůči teorii, konkrétní čísla), porovnané
#     s celou historií. Nulové rozdělení = simulace férové loterie se stejným počtem analogů.
# (B) Posledních N tahů se porovná se zbytkem historie: četnosti čísel (z, omnibus a
#     max-|z| ze simulace), průměry pozic (T²), součet a překryv po sobě jdoucích tahů.
# Čistě popisné; losování nemá paměť.
# ---------------------------------------------------------------------
def _hyper_p_shoda(k, N=49, n=6):
    import math as _m
    return sum(_m.comb(n, x) * _m.comb(N - n, n - x) for x in range(k, n + 1)) / _m.comb(N, n)


def _vaz_a_nej(pocty_jb, n, pmf, e_min=5.0):
    """Pro každou pozici j: (vážený průměr cílových čísel s váhou = přebytek, nejnadprůměrnější číslo)."""
    out = []
    for j in range(6):
        sw = sb = 0.0
        best = None
        for b, pm in pmf[j + 1].items():
            E = n * pm
            o = pocty_jb[j].get(b, 0)
            if o - E > 0:
                sw += o - E
                sb += (o - E) * b
            if E >= e_min:
                z = (o - E) / math.sqrt(E * (1 - pm))
                if best is None or z > best[3]:
                    best = (b, o, E, z)
        out.append((sb / sw if sw > 0 else None, best))
    return out


def analogie_posledniho_tahu(serazene, idx_posledni, k_min, pocet_simulaci=200, seed=9100, n_min=30, rezim="cisla"):
    import bisect
    N = len(serazene)
    masky = [sum(1 << c for c in d) for d in serazene]
    L = masky[idx_posledni]
    Lc = serazene[idx_posledni]
    if rezim == "pozice":
        # podobnost = aspoň k seřazených pozic má stejné číslo jako poslední tah
        analogy = [t for t in range(N - 1) if t != idx_posledni
                   and sum(1 for i in range(6) if serazene[t][i] == Lc[i]) >= k_min]
        _rg = random.Random(seed + 77)
        _pop = list(range(1, 50))
        _hit = 0
        _M = 100000
        for _ in range(_M):
            _q = sorted(_rg.sample(_pop, 6))
            if sum(1 for i in range(6) if _q[i] == Lc[i]) >= k_min:
                _hit += 1
        ocek_n = (N - 2) * _hit / _M
    else:
        analogy = [t for t in range(N - 1) if t != idx_posledni and bin(masky[t] & L).count("1") >= k_min]
        ocek_n = (N - 1) * _hyper_p_shoda(k_min)
    n = len(analogy)
    res = {"k": k_min, "n": n, "ocekavano_n": ocek_n, "cisla": serazene[idx_posledni], "rezim": rezim}
    if n < n_min:
        res["malo"] = True
        return res
    mu = [sum(m * pm for m, pm in rozdeleni_poradove_statistiky(i, 49, 6).items()) for i in range(1, 7)]
    sig = _kovariance_poradovych()
    sinv = _inverze_matice(sig)
    pmf = [None] + [rozdeleni_poradove_statistiky(j, 49, 6) for j in range(1, 7)]
    var_suma = sum(sum(r) for r in sig)
    nasl = [serazene[t + 1] for t in analogy]
    # celá historie: průměr následujících tahů
    vse = serazene[1:]
    m_hist = [sum(d[j] for d in vse) / len(vse) for j in range(6)]
    m = [sum(d[j] for d in nasl) / n for j in range(6)]
    dlt = [m[j] - mu[j] for j in range(6)]
    t2 = n * sum(dlt[a] * sinv[a][b] * dlt[b] for a in range(6) for b in range(6))
    pocty_jb = [dict() for _ in range(6)]
    pocty_c = [0] * 50
    for d in nasl:
        for j in range(6):
            pocty_jb[j][d[j]] = pocty_jb[j].get(d[j], 0) + 1
            pocty_c[d[j]] += 1
    E_c = n * 6 / 49
    sd_c = math.sqrt(n * (6 / 49) * (43 / 49))
    z_c = {b: (pocty_c[b] - E_c) / sd_c for b in range(1, 50)}
    vb = _vaz_a_nej(pocty_jb, n, pmf)
    # simulace férové loterie se stejným počtem analogů
    rng = random.Random(seed)
    pop = list(range(1, 50))
    max_zc, max_zjb = [], []
    vaz_null = [[] for _ in range(6)]
    for _ in range(pocet_simulaci):
        pj = [dict() for _ in range(6)]
        pc = [0] * 50
        for _k in range(n):
            q = sorted(rng.sample(pop, 6))
            for j in range(6):
                pj[j][q[j]] = pj[j].get(q[j], 0) + 1
                pc[q[j]] += 1
        max_zc.append(max(abs(pc[b] - E_c) / sd_c for b in range(1, 50)))
        sim_vb = _vaz_a_nej(pj, n, pmf)
        mz = 0.0
        for j in range(6):
            if sim_vb[j][1] and sim_vb[j][1][3] > mz:
                mz = sim_vb[j][1][3]
            if sim_vb[j][0] is not None:
                vaz_null[j].append(sim_vb[j][0])
        max_zjb.append(mz)
    max_zc.sort(); max_zjb.sort()

    def p_ge(h, s):
        return (len(s) - bisect.bisect_left(s, h - 1e-12) + 1) / (len(s) + 1)

    pozice = []
    for j in range(6):
        vz, best = vb[j]
        vnull = vaz_null[j]
        zv = None
        if vz is not None and len(vnull) > 10:
            mm = sum(vnull) / len(vnull)
            sd = math.sqrt(sum((x - mm) ** 2 for x in vnull) / (len(vnull) - 1))
            zv = (vz - mm) / sd if sd > 0 else None
        pozice.append({
            "j": j + 1, "m": m[j], "m_hist": m_hist[j], "mu": mu[j],
            "z_m": (m[j] - mu[j]) / math.sqrt(sig[j][j] / n),
            "vazeny": vz, "vazeny_z": zv,
            "nej": best, "nej_p_adj": p_ge(best[3], max_zjb) if best else None,
        })
    cisla = sorted(range(1, 50), key=lambda b: -abs(z_c[b]))[:10]
    _po_z = sorted(range(1, 50), key=lambda b: -z_c[b])
    _nad = [(b, pocty_c[b], E_c, z_c[b], p_ge(abs(z_c[b]), max_zc)) for b in _po_z[:5]]
    _pod = [(b, pocty_c[b], E_c, z_c[b], p_ge(abs(z_c[b]), max_zc)) for b in _po_z[::-1][:5]]
    res.update({
        "top_nad": _nad, "top_pod": _pod,
        "t2": t2, "p": chi2_p_hodnota(t2, 6), "suma": sum(m), "suma_hist": sum(m_hist),
        "z_suma": (sum(m) - sum(mu)) / math.sqrt(var_suma / n),
        "pozice": pozice,
        "top_cisla": [(b, pocty_c[b], E_c, z_c[b], p_ge(abs(z_c[b]), max_zc)) for b in cisla],
        "pocet_simulaci": pocet_simulaci,
    })
    return res


def porovnej_okno_s_historii(serazene, W, pocet_simulaci=200, seed=9200):
    import bisect
    N = len(serazene)
    if W < 30 or W > N - 500:
        return None
    okno, hist = serazene[N - W:], serazene[:N - W]
    Nh = len(hist)
    kor = 1 + W / Nh
    mu = [sum(m * pm for m, pm in rozdeleni_poradove_statistiky(i, 49, 6).items()) for i in range(1, 7)]
    sig = _kovariance_poradovych()
    sinv = _inverze_matice(sig)
    var_suma = sum(sum(r) for r in sig)
    # četnosti čísel
    ch = [0] * 50
    cw = [0] * 50
    for d in hist:
        for c in d:
            ch[c] += 1
    for d in okno:
        for c in d:
            cw[c] += 1
    ph = [x / Nh for x in ch]
    E = [W * ph[b] for b in range(50)]
    sd_base = [math.sqrt(W * ph[b] * (1 - ph[b])) if 0 < ph[b] < 1 else 1e-9 for b in range(50)]
    sd = [x * math.sqrt(kor) for x in sd_base]      # + nejistota odhadu historických četností
    z = {b: (cw[b] - E[b]) / sd[b] for b in range(1, 50)}
    chi = sum((cw[b] - E[b]) ** 2 / E[b] for b in range(1, 50))
    maxz = max(abs(v) for v in z.values())
    # simulace: férové okno s týmiž historickými četnostmi jako základem
    rng = random.Random(seed)
    pop = list(range(1, 50))
    sim_chi, sim_max = [], []
    for _ in range(pocet_simulaci):
        pc = [0] * 50
        for _k in range(W):
            for c in rng.sample(pop, 6):
                pc[c] += 1
        sim_chi.append(sum((pc[b] - E[b]) ** 2 / E[b] for b in range(1, 50)))
        sim_max.append(max(abs(pc[b] - E[b]) / sd_base[b] for b in range(1, 50)))
    sim_chi.sort(); sim_max.sort()

    def p_ge(h, s):
        return (len(s) - bisect.bisect_left(s, h - 1e-12) + 1) / (len(s) + 1)

    # pozice
    mw = [sum(d[j] for d in okno) / W for j in range(6)]
    mh = [sum(d[j] for d in hist) / Nh for j in range(6)]
    dm = [mw[j] - mh[j] for j in range(6)]
    t2 = W * sum(dm[a] * sinv[a][b] * dm[b] for a in range(6) for b in range(6)) / kor
    pozice = [{"j": j + 1, "okno": mw[j], "hist": mh[j], "z": dm[j] / math.sqrt(sig[j][j] * kor / W)} for j in range(6)]
    suma_w, suma_h = sum(mw), sum(mh)
    z_suma = (suma_w - suma_h) / math.sqrt(var_suma * kor / W)
    # překryv po sobě jdoucích tahů (přechodová statistika)
    def prekryvy(d):
        return [len(set(d[i]) & set(d[i + 1])) for i in range(len(d) - 1)]
    pw, ph_ = prekryvy(okno), prekryvy(hist)
    mpw, mph = sum(pw) / len(pw), sum(ph_) / len(ph_)
    vph = sum((x - mph) ** 2 for x in ph_) / (len(ph_) - 1)
    z_prek = (mpw - mph) / math.sqrt(vph * (1 / len(pw) + 1 / len(ph_)))
    top = sorted(range(1, 50), key=lambda b: -abs(z[b]))[:8]
    _po_z = sorted(range(1, 50), key=lambda b: -z[b])
    _nad = [(b, cw[b], E[b], z[b], p_ge(abs(z[b]), sim_max)) for b in _po_z[:5]]
    _pod = [(b, cw[b], E[b], z[b], p_ge(abs(z[b]), sim_max)) for b in _po_z[::-1][:5]]
    return {
        "top_nad": _nad, "top_pod": _pod,
        "W": W, "Nh": Nh, "chi": chi, "p_chi": p_ge(chi / kor, sim_chi), "maxz": maxz, "p_maxz": p_ge(maxz, sim_max),
        "top": [(b, cw[b], E[b], z[b], p_ge(abs(z[b]), sim_max)) for b in top],
        "t2": t2, "p_t2": chi2_p_hodnota(t2, 6), "pozice": pozice,
        "suma_w": suma_w, "suma_h": suma_h, "z_suma": z_suma,
        "prek_w": mpw, "prek_h": mph, "z_prek": z_prek,
        "pocet_simulaci": pocet_simulaci,
    }


def _tab_cisel_html(nadpis, nad, pod, lbl_nad, lbl_pod):
    """Jedna přehledná tabulka: nahoře čísla nad očekáváním, pod nimi čísla pod očekáváním."""
    def blok(lbl, radky, sipka):
        tr = []
        for i, (b, o, E, z, pa) in enumerate(radky):
            sig = " style='background:rgba(255,193,7,.30);font-weight:600'" if pa < 0.05 else ""
            smer = (f"<td rowspan='{len(radky)}' style='vertical-align:middle;white-space:nowrap;"
                    f"border-right:2px solid rgba(127,127,127,.35)'><b>{sipka} {lbl}</b></td>") if i == 0 else ""
            tr.append(f"<tr{sig}>{smer}<td class='mono-num'><b>{b:02d}</b></td><td class='mono-num'>{o}×</td>"
                      f"<td class='mono-num'>{E:.1f}×</td><td class='mono-num'>{o - E:+.1f}</td>"
                      f"<td class='mono-num'>{z:+.2f}</td><td class='mono-num'>{pa:.3f}</td></tr>")
        return "".join(tr)
    return (f"<div style='margin-top:.8rem'><div class='vysledek-nadpis' style='font-size:.9rem; margin:0 0 .3rem'>{nadpis}</div>"
            "<div style='overflow-x:auto'><table><thead><tr><th>Směr</th><th>Číslo</th><th>Pozorováno</th><th>Očekáváno</th>"
            "<th>Rozdíl</th><th>z</th><th>p (korig.)</th></tr></thead>"
            f"<tbody>{blok(lbl_nad, nad, '▲')}{blok(lbl_pod, pod, '▼')}</tbody></table></div></div>")


def _porovnani_html(slot_sekce, okna_vysl, n_sim):
    dim = "font-size:.78em; opacity:.7"
    f2 = lambda x: f"{x:.2f}"
    casti = []
    # ---- (A) podobné situace ----
    for nazev, cisla, vysl_k in slot_sekce:
        bloky = []
        for r in vysl_k:
            _ins = {"odpolední": "odpoledním", "večerní": "večerním"}.get(nazev, nazev)
            hlav = (f"<div class='vysledek-nadpis' style='margin-top:1rem'>Tahy {'shodné s posledním ' + _ins + ' tahem aspoň v ' + str(r['k']) + ' číslech' if r.get('rezim', 'cisla') == 'cisla' else 'shodné s posledním ' + _ins + ' tahem na aspoň ' + str(r['k']) + ' stejných pozicích'}: "
                    f"n = {r['n']} <span style='{dim}'>(při férové loterii ≈ {r['ocekavano_n']:.0f})</span></div>")
            if r.get("malo"):
                bloky.append(hlav + "<p>Málo podobných tahů pro vyhodnocení (n &lt; 30).</p>")
                continue
            radky = []
            for p in r["pozice"]:
                nej = p["nej"]
                nej_txt = (f"<b>{nej[0]:02d}</b> ({nej[1]}× / {nej[2]:.1f}×; p korig. {p['nej_p_adj']:.3f})" if nej else "–")
                vaz = (f"{p['vazeny']:.1f} ≈ <b>{int(round(p['vazeny'])):02d}</b>"
                       + (f" (z {p['vazeny_z']:+.1f})" if p['vazeny_z'] is not None else "")) if p["vazeny"] is not None else "–"
                zv = " style='background:rgba(255,193,7,.25)'" if abs(p["z_m"]) >= 2 else ""
                radky.append(f"<tr><td class='mono-num'>{p['j']}.</td><td class='mono-num'{zv}>{f2(p['m'])}</td>"
                             f"<td class='mono-num'>{f2(p['m_hist'])}</td><td class='mono-num'>{f2(p['mu'])}</td>"
                             f"<td class='mono-num'>{p['z_m']:+.2f}</td><td>{nej_txt}</td><td class='mono-num'>{vaz}</td></tr>")
            top_tab = _tab_cisel_html("Čísla v dalším tahu (kterákoli pozice)", r["top_nad"], r["top_pod"], "nad očekáváním", "pod očekáváním")
            bloky.append(
                hlav
                + f"<p class='mono' style='font-size:.85rem; margin:.2rem 0 .5rem;'>Po těchto tazích: průměrný součet dalšího tahu {r['suma']:.1f} "
                  f"(celá historie {r['suma_hist']:.1f}, teorie 150; z = {r['z_suma']:+.2f}) · T² = {r['t2']:.1f}, p = {r['p']:.3f}</p>"
                + "<div style='overflow-x:auto'><table><thead><tr><th>Pozice dalšího tahu</th><th>Průměr po podobných tazích</th><th>Průměr celé historie</th>"
                  "<th>Teorie</th><th>z</th><th>Nejnadprůměrnější číslo (pozorováno× / očekáváno×)</th><th>Vážený průměr cílových čísel</th></tr></thead>"
                  f"<tbody>{''.join(radky)}</tbody></table></div>"
                + top_tab
                + f"<div style='{dim}; margin:.3rem 0 0'>Čísla v dalším tahu na kterékoli pozici; očekáváno = počet podobných tahů × 6/49; p korigované simulací férové loterie.</div>")
        casti.append(
            f"<h3 style='margin:1.4rem 0 .3rem'>Poslední {nazev} tah: {' · '.join(f'{c:02d}' for c in cisla)}</h3>" + "".join(bloky))
    A = "".join(casti)
    # ---- (B) nedávné okno ----
    B = []
    for r in okna_vysl:
        _tabs_b = _tab_cisel_html("Čísla s největší odchylkou četnosti v okně (očekáváno podle historie)", r["top_nad"], r["top_pod"],
                                  "častější než v historii", "méně častá než v historii")
        _pn = lambda z: math.erfc(abs(z) / math.sqrt(2))
        _rb = [f"<tr><td>Průměr {p['j']}. čísla</td><td class='mono-num'>{p['okno']:.2f}</td><td class='mono-num'>{p['hist']:.2f}</td>"
               f"<td class='mono-num'>{p['z']:+.2f}</td><td class='mono-num'>{_pn(p['z']):.3f}</td></tr>" for p in r["pozice"]]
        _rb.append(f"<tr><td>Všech 6 pozic najednou (T²)</td><td class='mono-num'>T² = {r['t2']:.1f}</td><td class='mono-num'>–</td><td class='mono-num'>–</td><td class='mono-num'>{r['p_t2']:.3f}</td></tr>")
        _rb.append(f"<tr><td>Součet tahu (průměr)</td><td class='mono-num'>{r['suma_w']:.1f}</td><td class='mono-num'>{r['suma_h']:.1f}</td>"
                   f"<td class='mono-num'>{r['z_suma']:+.2f}</td><td class='mono-num'>{_pn(r['z_suma']):.3f}</td></tr>")
        _rb.append(f"<tr><td>Překryv sousedních tahů (teorie 0,735)</td><td class='mono-num'>{r['prek_w']:.3f}</td><td class='mono-num'>{r['prek_h']:.3f}</td>"
                   f"<td class='mono-num'>{r['z_prek']:+.2f}</td><td class='mono-num'>{_pn(r['z_prek']):.3f}</td></tr>")
        _rb.append(f"<tr><td>Četnosti 49 čísel — omnibus χ²</td><td class='mono-num'>χ² = {r['chi'] / (1 + r['W'] / r['Nh']):.1f}</td><td class='mono-num'>–</td><td class='mono-num'>–</td><td class='mono-num'>{r['p_chi']:.3f} (sim.)</td></tr>")
        _rb.append(f"<tr><td>Největší odchylka četnosti jednoho čísla</td><td class='mono-num'>|z| = {r['maxz']:.2f}</td><td class='mono-num'>–</td><td class='mono-num'>–</td><td class='mono-num'>{r['p_maxz']:.3f} (korig.)</td></tr>")
        B.append(
            f"<div class='vysledek-nadpis' style='margin-top:1.4rem'>Posledních {r['W']} tahů vs. předchozích {r['Nh']} tahů</div>"
            "<div style='overflow-x:auto; margin-top:.4rem'><table><thead><tr><th>Ukazatel</th><th>Okno</th><th>Historie</th><th>z</th><th>p</th></tr></thead>"
            f"<tbody>{''.join(_rb)}</tbody></table></div>"
            f"{_tabs_b}"
            f"<div style='{dim}; margin:.3rem 0 0'>Očekáváno = počet výskytů čísla v okně při historické četnosti; "
            "p korigované simulací férové loterie (žlutě p &lt; 0,05).</div>")
    return f"""
  <section class="card">
    <h2>Porovnání s historií — vychází z posledních tahů
      <span class="badge badge--good">celý soubor jako historie · {n_sim} simulací férové loterie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      <b>A) Podobné situace.</b> Pro poslední odpolední a večerní tah se v celé historii najdou tahy, které se s ním shodují aspoň
      v k číslech, a vyhodnotí se, co po nich následovalo (průměr 1.–6. čísla, Hotellingovo T² proti teorii férové loterie,
      konkrétní čísla), ve srovnání s celou historií. <b>B) Nedávné okno.</b> Posledních N tahů se srovná se zbytkem historie
      (četnosti čísel, průměry pozic, součet, překryv sousedních tahů). Korigovaná p pocházejí ze simulace férové loterie a berou
      v úvahu, že se vybírá nejextrémnější z mnoha čísel. Čistě popisné — losování nemá paměť a podobnost tahů nic neříká o dalším tahu.
    </p>
    <div class="vysledek-nadpis" style="font-size:1.05rem">A) Co následovalo po tazích podobných poslednímu</div>
    {A}
    <div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.8rem">B) Nedávné okno vs. zbytek historie</div>
    {''.join(B)}
  </section>
"""


_POROVNANI_INTERAKTIVNI_SABLONA = r"""<section class="card" id="pv-int">
  <h2>Porovnání s historií — interaktivně
    <span class="badge badge--good">N, k i způsob podobnosti volíte sami</span>
  </h2>
  <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
    <b>A) Podobné situace:</b> vyberte poslední tah (odpolední / večerní / poslední v datech), minimální shodu <b>k</b> a způsob podobnosti:
    <i>shoda čísel</i> (tah obsahuje aspoň k čísel posledního tahu) nebo <i>shoda na stejných pozicích</i> (aspoň k seřazených pozic má stejné číslo).
    Hloubka historie určuje, kolik posledních tahů se prohledává. Vyhodnotí se, co po podobných tazích následovalo
    (T² proti teorii férové loterie, konkrétní čísla). <b>B) Nedávné okno:</b> posledních N tahů vs. zbytek historie.
    Tlačítka „Dopočítat p“ spustí simulaci férové loterie a opraví p na výběr nejextrémnějšího čísla. Čistě popisné.
  </p>
  <div class="vysledek-nadpis">A) Co následovalo po tazích podobných poslednímu</div>
  <div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin:.5rem 0 .8rem;">
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Poslední tah</label>
      <select id="pv-slot" class="prechod-select"><option value="O">odpolední</option><option value="V">večerní</option><option value="any">poslední v datech</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Podobnost</label>
      <select id="pv-mode" class="prechod-select"><option value="cisla">shoda čísel</option><option value="pozice">shoda na stejných pozicích</option></select></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Min. shoda k (1–6)</label>
      <input id="pv-k" type="number" min="1" max="6" value="3" class="prechod-select" style="width:80px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Hloubka historie (posledních N tahů, 0 = vše)</label>
      <input id="pv-hl" type="number" min="0" step="500" value="0" class="prechod-select" style="width:110px">
      <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
        <button type="button" class="prechod-select pv-hl-q" data-n="2000">2000</button>
        <button type="button" class="prechod-select pv-hl-q" data-n="5000">5000</button>
        <button type="button" class="prechod-select pv-hl-q" data-n="10000">10000</button>
        <button type="button" class="prechod-select pv-hl-q" data-n="0">vše</button></div></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Čísel v tabulkách (3–15)</label>
      <input id="pv-top" type="number" min="3" max="15" value="5" class="prechod-select" style="width:80px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Simulací</label>
      <input id="pv-sim" type="number" min="50" max="1000" step="50" value="200" class="prechod-select" style="width:90px"></div>
    <div><button type="button" id="pv-pa" class="prechod-select">Dopočítat p (A)</button></div>
  </div>
  <p id="pv-a-info" class="mono" style="font-size:.85rem; margin:0 0 .5rem;"></p>
  <div id="pv-a-tab" style="overflow-x:auto"></div>
  <div id="pv-a-top" style="color:var(--text-dim); font-size:.8rem; margin:.4rem 0 0;"></div>

  <div class="vysledek-nadpis" style="margin-top:1.6rem">B) Nedávné okno vs. zbytek historie</div>
  <div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin:.5rem 0 .8rem;">
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Nedávné okno (posledních N tahů)</label>
      <input id="pv-w" type="number" min="30" step="50" value="300" class="prechod-select" style="width:110px">
      <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
        <button type="button" class="prechod-select pv-w-q" data-n="100">100</button>
        <button type="button" class="prechod-select pv-w-q" data-n="300">300</button>
        <button type="button" class="prechod-select pv-w-q" data-n="1000">1000</button>
        <button type="button" class="prechod-select pv-w-q" data-n="3000">3000</button></div></div>
    <div><button type="button" id="pv-pb" class="prechod-select">Dopočítat p (B)</button></div>
  </div>
  <p id="pv-b-info" class="mono" style="font-size:.85rem; margin:0 0 .5rem;"></p>
  <div id="pv-b-tab" style="overflow-x:auto"></div>
  <div id="pv-b-top" style="color:var(--text-dim); font-size:.8rem; margin:.4rem 0 0;"></div>
  <p id="pv-pozn" style="color:var(--text-dim); font-size:.8rem; margin-top:.8rem;"></p>
</section>
<script>
(function () {
  const D = window.MAXA_DRAWS || [], T = window.MAXA_TIMES || "";
  const NN = D.length;
  const $ = id => document.getElementById(id);
  const pad = x => String(x).padStart(2, '0');
  function comb(n, k) { if (k < 0 || k > n) return 0; let r = 1; for (let j = 1; j <= k; j++) r = r * (n - k + j) / j; return r; }
  const CNK = comb(49, 6);
  const PMF = [null]; for (let j = 1; j <= 6; j++) { const o = new Float64Array(50); for (let b = j; b <= 43 + j; b++) o[b] = comb(b - 1, j - 1) * comb(49 - b, 6 - j) / CNK; PMF.push(o); }
  const MU = []; for (let i = 1; i <= 6; i++) MU.push(i * 50 / 7);
  const cc = 50 * 43 / (49 * 8), SIG = [];
  for (let i = 1; i <= 6; i++) { SIG.push([]); for (let j = 1; j <= 6; j++) SIG[i - 1].push(Math.min(i, j) * (7 - Math.max(i, j)) * cc); }
  function inv(A) { const n = A.length, M = A.map((r, i) => r.concat(Array.from({ length: n }, (_, j) => i === j ? 1 : 0)));
    for (let c = 0; c < n; c++) { let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      [M[c], M[p]] = [M[p], M[c]]; const d = M[c][c]; M[c] = M[c].map(x => x / d);
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c]; if (f) M[r] = M[r].map((x, k) => x - f * M[c][k]); } }
    return M.map(r => r.slice(n)); }
  const SINV = inv(SIG); let VARS = 0; for (const r of SIG) for (const x of r) VARS += x;
  function lgam(x) { const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, t = x + 5.5; t -= (x + 0.5) * Math.log(t); let s = 1.000000000190015; for (let j = 0; j < 6; j++) s += c[j] / ++y; return -t + Math.log(2.5066282746310005 * s / x); }
  function gammq(a, x) { if (x <= 0) return 1;
    if (x < a + 1) { let ap = a, sum = 1 / a, del = sum; for (let n = 0; n < 500; n++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-14) break; } return 1 - sum * Math.exp(-x + a * Math.log(x) - lgam(a)); }
    let b = x + 1 - a, c = 1 / 1e-300, d = 1 / b, h = d;
    for (let i = 1; i < 500; i++) { const an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300; c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300; d = 1 / d; const del = d * c; h *= del; if (Math.abs(del - 1) < 1e-14) break; }
    return Math.exp(-x + a * Math.log(x) - lgam(a)) * h; }
  const chi2p = (x, df) => gammq(df / 2, x / 2);
  function nahodny() { const pool = []; for (let k = 1; k <= 49; k++) pool.push(k); const r = [];
    for (let k = 0; k < 6; k++) { const j = k + Math.floor(Math.random() * (49 - k)); const t = pool[k]; pool[k] = pool[j]; pool[j] = t; r.push(pool[k]); } return r.sort((a, b) => a - b); }
  function hyperP(k) { let s = 0; for (let x = k; x <= 6; x++) s += comb(6, x) * comb(43, 6 - x) / CNK; return s; }

  // ---------- A: podobné situace ----------
  function lastIdx(slot) { if (slot === 'any') return NN - 1; for (let i = NN - 1; i >= 0; i--) if (T.charAt(i) === slot) return i; return -1; }
  function jePodobny(d, L, isL, mode, k) {
    let s = 0;
    if (mode === 'cisla') { for (let i = 0; i < 6; i++) if (isL[d[i]]) s++; } else { for (let i = 0; i < 6; i++) if (d[i] === L[i]) s++; }
    return s >= k;
  }
  function vazNej(pj, n) {            // pj = 6 polí počtů (index = číslo)
    const out = [];
    for (let j = 1; j <= 6; j++) { let sw = 0, sb = 0, best = null;
      for (let b = j; b <= 43 + j; b++) { const pm = PMF[j][b], E = n * pm, o = pj[j - 1][b]; if (o - E > 0) { sw += o - E; sb += (o - E) * b; }
        if (E >= 5) { const z = (o - E) / Math.sqrt(E * (1 - pm)); if (!best || z > best.z) best = { b: b, o: o, E: E, z: z }; } }
      out.push({ v: sw > 0 ? sb / sw : null, best: best }); }
    return out;
  }
  let simA = null, keyA = '';
  function stavA() {
    const slot = $('pv-slot').value, mode = $('pv-mode').value;
    let k = parseInt($('pv-k').value, 10); if (!(k >= 1)) k = 3; if (k > 6) k = 6;
    let hl = parseInt($('pv-hl').value, 10) || 0; if (hl < 0 || hl > NN) hl = 0;
    return { slot: slot, mode: mode, k: k, hl: hl };
  }
  function analogy(cfg) {
    const li = lastIdx(cfg.slot); if (li < 0) return null;
    const L = D[li], isL = new Uint8Array(50); L.forEach(c => { isL[c] = 1; });
    const start = cfg.hl ? Math.max(0, NN - cfg.hl) : 0, ix = [];
    let kandidatu = 0;
    for (let t = start; t < NN - 1; t++) { if (t === li) continue; kandidatu++; if (jePodobny(D[t], L, isL, cfg.mode, cfg.k)) ix.push(t); }
    let pr;
    if (cfg.mode === 'cisla') pr = hyperP(cfg.k);
    else { let h = 0; const M = 60000; for (let s = 0; s < M; s++) { if (jePodobny(nahodny(), L, isL, 'pozice', cfg.k)) h++; } pr = h / M; }
    return { li: li, L: L, ix: ix, ocekavano: kandidatu * pr, kandidatu: kandidatu };
  }
  function vyhodnotA(an) {
    const n = an.ix.length; if (n < 30) return { n: n, malo: true };
    const pj = []; for (let j = 0; j < 6; j++) pj.push(new Int32Array(50)); const pc = new Int32Array(50), sums = [0, 0, 0, 0, 0, 0];
    for (const t of an.ix) { const q = D[t + 1]; for (let j = 0; j < 6; j++) { pj[j][q[j]]++; pc[q[j]]++; sums[j] += q[j]; } }
    const m = sums.map(x => x / n), dl = m.map((x, j) => x - MU[j]); let t2 = 0;
    for (let a = 0; a < 6; a++) for (let b = 0; b < 6; b++) t2 += dl[a] * SINV[a][b] * dl[b]; t2 *= n;
    const E = n * 6 / 49, sd = Math.sqrt(n * (6 / 49) * (43 / 49)), zc = {};
    for (let b = 1; b <= 49; b++) zc[b] = (pc[b] - E) / sd;
    // celá historie: průměr následujících tahů
    const mh = [0, 0, 0, 0, 0, 0]; for (let t = 0; t < NN - 1; t++) for (let j = 0; j < 6; j++) mh[j] += D[t + 1][j]; for (let j = 0; j < 6; j++) mh[j] /= (NN - 1);
    const sumM = m.reduce((a, b) => a + b, 0);
    return { n: n, m: m, mh: mh, t2: t2, p: chi2p(t2, 6), suma: sumM, zs: (sumM - 150) / Math.sqrt(VARS / n), pc: pc, zc: zc, vb: vazNej(pj, n), E: E };
  }
  function topN() { const n = parseInt($('pv-top').value, 10); return (n >= 3 && n <= 15) ? n : 5; }
  function tabCisla(nadLbl, nad, podLbl, pod) {
    // jedna tabulka: nahoře čísla nad očekáváním, pod nimi čísla pod očekáváním
    let h = '<table><thead><tr><th>Směr</th><th>Číslo</th><th>Pozorováno</th><th>Očekáváno</th><th>Rozdíl</th><th>z</th><th>p (korig.)</th></tr></thead><tbody>';
    const blok = (lbl, radky, sipka) => { let x = '';
      radky.forEach((r, i) => { const sig = (r.p !== null && r.p < 0.05) ? " style='background:rgba(255,193,7,.30);font-weight:600'" : '';
        x += '<tr' + sig + '>' + (i === 0 ? '<td rowspan="' + radky.length + '" style="vertical-align:middle;white-space:nowrap;border-right:2px solid rgba(127,127,127,.35)"><b>' + sipka + ' ' + lbl + '</b></td>' : '') +
          '<td class="mono-num"><b>' + pad(r.b) + '</b></td><td class="mono-num">' + r.o + '×</td><td class="mono-num">' + r.E.toFixed(1) + '×</td><td class="mono-num">' + ((r.o - r.E) >= 0 ? '+' : '') + (r.o - r.E).toFixed(1) +
          '</td><td class="mono-num">' + (r.z >= 0 ? '+' : '') + r.z.toFixed(2) + '</td><td class="mono-num">' + (r.p === null ? '–' : r.p.toFixed(3)) + '</td></tr>'; });
      return x; };
    return h + blok(nadLbl, nad, '▲') + blok(podLbl, pod, '▼') + '</tbody></table>';
  }
  function renderA(cfg, an, r) {
    const li = an.li;
    $('pv-a-info').textContent = 'Poslední ' + (cfg.slot === 'O' ? 'odpolední ' : cfg.slot === 'V' ? 'večerní ' : '') + 'tah v datech: ' + an.L.map(pad).join(' · ') +
      ' · prohledáno ' + an.kandidatu + ' tahů · podobných (' + (cfg.mode === 'cisla' ? 'aspoň ' + cfg.k + ' společných čísel' : 'aspoň ' + cfg.k + ' shodných pozic') + '): n = ' + r.n +
      ' (při férové loterii ≈ ' + an.ocekavano.toFixed(0) + ')' + (simA ? ' · p z ' + simA.mz.length + ' simulací' : ' · korigované p zatím nespočítáno');
    if (r.malo) { $('pv-a-tab').innerHTML = '<p>Málo podobných tahů (n &lt; 30) — snižte k, zvyšte hloubku historie nebo zvolte jiný způsob podobnosti.</p>'; $('pv-a-top').innerHTML = ''; return; }
    const pg = (arr, v) => { let ge = 0; for (let i = 0; i < arr.length; i++) if (arr[i] >= v - 1e-9) ge++; return ((ge + 1) / (arr.length + 1)); };
    let h = '<p class="mono" style="font-size:.85rem; margin:.2rem 0 .5rem;">Po těchto tazích: průměrný součet dalšího tahu ' + r.suma.toFixed(1) + ' (teorie 150; z = ' + (r.zs >= 0 ? '+' : '') + r.zs.toFixed(2) +
      ') · T² = ' + r.t2.toFixed(1) + ', p = ' + r.p.toFixed(3) + '</p><table><thead><tr><th>Pozice dalšího tahu</th><th>Průměr po podobných tazích</th><th>Celá historie</th><th>Teorie</th><th>z</th><th>Nejnadprůměrnější číslo (pozorováno× / očekáváno×)</th><th>Vážený průměr cílových čísel</th></tr></thead><tbody>';
    for (let j = 0; j < 6; j++) { const z = (r.m[j] - MU[j]) / Math.sqrt(SIG[j][j] / r.n), v = r.vb[j];
      let nej = '–'; if (v.best) nej = '<b>' + pad(v.best.b) + '</b> (' + v.best.o + '× / ' + v.best.E.toFixed(1) + '×' + (simA ? '; p korig. ' + pg(simA.mz, v.best.z).toFixed(3) : '') + ')';
      let vaz = '–'; if (v.v !== null) { vaz = v.v.toFixed(1) + ' ≈ <b>' + pad(Math.round(v.v)) + '</b>';
        if (simA && simA.vaz[j].length > 10) { const a = simA.vaz[j], mm = a.reduce((x, y) => x + y, 0) / a.length, s = Math.sqrt(a.reduce((x, y) => x + (y - mm) * (y - mm), 0) / (a.length - 1)); if (s > 0) { const zz = (v.v - mm) / s; vaz += ' (z ' + (zz >= 0 ? '+' : '') + zz.toFixed(1) + ')'; } } }
      h += '<tr><td class="mono-num">' + (j + 1) + '.</td><td class="mono-num"' + (Math.abs(z) >= 2 ? " style='background:rgba(255,193,7,.25)'" : '') + '>' + r.m[j].toFixed(2) + '</td><td class="mono-num">' + r.mh[j].toFixed(2) + '</td><td class="mono-num">' + MU[j].toFixed(2) +
        '</td><td class="mono-num">' + (z >= 0 ? '+' : '') + z.toFixed(2) + '</td><td>' + nej + '</td><td class="mono-num">' + vaz + '</td></tr>'; }
    $('pv-a-tab').innerHTML = h + '</tbody></table>';
    const poz = Object.keys(r.zc).map(Number).sort((a, b) => r.zc[b] - r.zc[a]);
    const radkyA = lst => lst.map(b => ({ b: b, o: r.pc[b], E: r.E, z: r.zc[b], p: simA ? pg(simA.mzc, Math.abs(r.zc[b])) : null }));
    $('pv-a-top').innerHTML = '<div style="margin-top:.8rem"><div class="vysledek-nadpis" style="font-size:.9rem; margin:0 0 .3rem">Čísla v dalším tahu (kterákoli pozice): očekáváno = počet podobných tahů × 6/49</div>' +
      tabCisla('nad očekáváním', radkyA(poz.slice(0, topN())), 'pod očekáváním', radkyA(poz.slice().reverse().slice(0, topN()))) + '</div>';
  }
  function prepocitatA(sim) {
    const cfg = stavA(), an = analogy(cfg); if (!an) { $('pv-a-info').textContent = 'V datech chybí tah zvoleného času.'; return; }
    const klic = JSON.stringify(cfg); if (klic !== keyA) { simA = null; keyA = klic; }
    const r = vyhodnotA(an); renderA(cfg, an, r);
    if (sim && !r.malo) {
      const S = Math.max(50, Math.min(1000, parseInt($('pv-sim').value, 10) || 200)), n = r.n, btn = $('pv-pa'); btn.disabled = true;
      const mz = [], mzc = [], vaz = [[], [], [], [], [], []]; let i = 0; const E = n * 6 / 49, sd = Math.sqrt(n * (6 / 49) * (43 / 49));
      (function dav() { const konec = Math.min(S, i + 10);
        for (; i < konec; i++) { const pj = []; for (let j = 0; j < 6; j++) pj.push(new Int32Array(50)); const pc = new Int32Array(50);
          for (let q = 0; q < n; q++) { const d = nahodny(); for (let j = 0; j < 6; j++) { pj[j][d[j]]++; pc[d[j]]++; } }
          let mx = 0; for (let b = 1; b <= 49; b++) { const z = Math.abs(pc[b] - E) / sd; if (z > mx) mx = z; } mzc.push(mx);
          const vb = vazNej(pj, n); let m2 = 0; for (let j = 0; j < 6; j++) { if (vb[j].best && vb[j].best.z > m2) m2 = vb[j].best.z; if (vb[j].v !== null) vaz[j].push(vb[j].v); } mz.push(m2); }
        btn.textContent = 'Simuluji… ' + i + '/' + S;
        if (i < S) setTimeout(dav, 0); else { simA = { mz: mz, mzc: mzc, vaz: vaz }; btn.disabled = false; btn.textContent = 'Dopočítat p (A)'; prepocitatA(false); } })();
    }
  }

  // ---------- B: nedávné okno vs. zbytek ----------
  let simB = null, keyB = '';
  function stavB() { let W = parseInt($('pv-w').value, 10) || 300; if (W < 30) W = 30; if (W > NN - 500) W = NN - 500; return W; }
  function vyhodnotB(W) {
    const Nh = NN - W, kor = 1 + W / Nh, ch = new Int32Array(50), cw = new Int32Array(50), sh = [0, 0, 0, 0, 0, 0], sw = [0, 0, 0, 0, 0, 0];
    for (let t = 0; t < Nh; t++) for (let j = 0; j < 6; j++) { ch[D[t][j]]++; sh[j] += D[t][j]; }
    for (let t = Nh; t < NN; t++) for (let j = 0; j < 6; j++) { cw[D[t][j]]++; sw[j] += D[t][j]; }
    const E = new Float64Array(50), sdB = new Float64Array(50), z = {};
    let chi = 0, maxz = 0;
    for (let b = 1; b <= 49; b++) { const p = ch[b] / Nh; E[b] = W * p; sdB[b] = Math.sqrt(W * p * (1 - p)); z[b] = (cw[b] - E[b]) / (sdB[b] * Math.sqrt(kor)); chi += (cw[b] - E[b]) ** 2 / E[b]; if (Math.abs(z[b]) > maxz) maxz = Math.abs(z[b]); }
    const mw = sw.map(x => x / W), mh = sh.map(x => x / Nh), dm = mw.map((x, j) => x - mh[j]); let t2 = 0;
    for (let a = 0; a < 6; a++) for (let b = 0; b < 6; b++) t2 += dm[a] * SINV[a][b] * dm[b]; t2 = t2 * W / kor;
    const zs = (mw.reduce((a, b) => a + b, 0) - mh.reduce((a, b) => a + b, 0)) / Math.sqrt(VARS * kor / W);
    const prek = (od, do_) => { const v = []; for (let t = od; t < do_ - 1; t++) { let s = 0; for (const c of D[t]) if (D[t + 1].indexOf(c) >= 0) s++; v.push(s); } return v; };
    const pw = prek(Nh, NN), ph = prek(0, Nh), mpw = pw.reduce((a, b) => a + b, 0) / pw.length, mph = ph.reduce((a, b) => a + b, 0) / ph.length;
    const vph = ph.reduce((a, b) => a + (b - mph) ** 2, 0) / (ph.length - 1), zp = (mpw - mph) / Math.sqrt(vph * (1 / pw.length + 1 / ph.length));
    return { W: W, Nh: Nh, kor: kor, chi: chi, maxz: maxz, z: z, E: E, cw: cw, sdB: sdB, t2: t2, p_t2: chi2p(t2, 6), mw: mw, mh: mh, zs: zs, mpw: mpw, mph: mph, zp: zp };
  }
  function renderB(r) {
    const pg = (arr, v) => { let ge = 0; for (let i = 0; i < arr.length; i++) if (arr[i] >= v - 1e-9) ge++; return ((ge + 1) / (arr.length + 1)); };
    const f = x => (x >= 0 ? '+' : '') + x.toFixed(2), pn = z => chi2p(z * z, 1);
    $('pv-b-info').textContent = 'Posledních ' + r.W + ' tahů vs. předchozích ' + r.Nh + ' tahů · ' + (simB ? 'korigovaná p z ' + simB.chi.length + ' simulací férové loterie' : 'korigovaná p zatím nespočítána (tlačítko „Dopočítat p (B)“)');
    const row = (nazev, okno, hist, z, p) => '<tr><td>' + nazev + '</td><td class="mono-num">' + okno + '</td><td class="mono-num">' + hist + '</td><td class="mono-num">' + z + '</td><td class="mono-num">' + p + '</td></tr>';
    let h = '<table><thead><tr><th>Ukazatel</th><th>Okno</th><th>Historie</th><th>z</th><th>p</th></tr></thead><tbody>';
    for (let j = 0; j < 6; j++) { const z = (r.mw[j] - r.mh[j]) / Math.sqrt(SIG[j][j] * r.kor / r.W); h += row('Průměr ' + (j + 1) + '. čísla', r.mw[j].toFixed(2), r.mh[j].toFixed(2), f(z), pn(z).toFixed(3)); }
    h += row('Všech 6 pozic najednou (T²)', 'T² = ' + r.t2.toFixed(1), '–', '–', r.p_t2.toFixed(3));
    h += row('Součet tahu (průměr)', (r.mw.reduce((a, b) => a + b, 0)).toFixed(1), (r.mh.reduce((a, b) => a + b, 0)).toFixed(1), f(r.zs), pn(r.zs).toFixed(3));
    h += row('Překryv sousedních tahů (teorie 0,735)', r.mpw.toFixed(3), r.mph.toFixed(3), f(r.zp), pn(r.zp).toFixed(3));
    h += row('Četnosti 49 čísel — omnibus χ²', 'χ² = ' + (r.chi / r.kor).toFixed(1), '–', '–', simB ? pg(simB.chi, r.chi / r.kor).toFixed(3) : '–');
    h += row('Největší odchylka četnosti jednoho čísla', '|z| = ' + r.maxz.toFixed(2), '–', '–', simB ? pg(simB.mx, r.maxz).toFixed(3) + ' (korig.)' : '–');
    $('pv-b-tab').innerHTML = h + '</tbody></table>';
    const pozB = Object.keys(r.z).map(Number).sort((a, b) => r.z[b] - r.z[a]);
    const radkyB = lst => lst.map(b => ({ b: b, o: r.cw[b], E: r.E[b], z: r.z[b], p: simB ? pg(simB.mx, Math.abs(r.z[b]) * Math.sqrt(r.kor)) : null }));
    $('pv-b-top').innerHTML = '<div style="margin-top:.8rem"><div class="vysledek-nadpis" style="font-size:.9rem; margin:0 0 .3rem">Čísla s největší odchylkou četnosti v okně (očekáváno podle historie)</div>' +
      tabCisla('častější než v historii', radkyB(pozB.slice(0, topN())), 'méně častá než v historii', radkyB(pozB.slice().reverse().slice(0, topN()))) + '</div>';
  }

  function prepocitatB(sim) {
    const W = stavB(); if (String(W) !== keyB) { simB = null; keyB = String(W); }
    const r = vyhodnotB(W); renderB(r);
    if (sim) {
      const S = Math.max(50, Math.min(1000, parseInt($('pv-sim').value, 10) || 200)), btn = $('pv-pb'); btn.disabled = true; const chi = [], mx = []; let i = 0;
      (function dav() { const konec = Math.min(S, i + 10);
        for (; i < konec; i++) { const pc = new Int32Array(50); for (let q = 0; q < W; q++) { const d = nahodny(); for (let j = 0; j < 6; j++) pc[d[j]]++; }
          let c = 0, m = 0; for (let b = 1; b <= 49; b++) { c += (pc[b] - r.E[b]) ** 2 / r.E[b]; const z = Math.abs(pc[b] - r.E[b]) / r.sdB[b]; if (z > m) m = z; } chi.push(c); mx.push(m); }
        btn.textContent = 'Simuluji… ' + i + '/' + S;
        if (i < S) setTimeout(dav, 0); else { simB = { chi: chi, mx: mx }; btn.disabled = false; btn.textContent = 'Dopočítat p (B)'; prepocitatB(false); } })();
    }
  }
  document.querySelectorAll('.pv-hl-q').forEach(b => b.addEventListener('click', () => { $('pv-hl').value = b.getAttribute('data-n'); prepocitatA(false); }));
  document.querySelectorAll('.pv-w-q').forEach(b => b.addEventListener('click', () => { $('pv-w').value = b.getAttribute('data-n'); prepocitatB(false); }));
  ['pv-slot', 'pv-mode', 'pv-k', 'pv-hl'].forEach(id => $(id).addEventListener('change', () => prepocitatA(false)));
  $('pv-top').addEventListener('change', () => { prepocitatA(false); prepocitatB(false); });
  $('pv-w').addEventListener('change', () => prepocitatB(false));
  $('pv-pa').addEventListener('click', () => prepocitatA(true));
  $('pv-pb').addEventListener('click', () => prepocitatB(true));
  $('pv-pozn').textContent = 'Při krátkém okně nebo malém počtu podobných tahů se i u férové loterie běžně objeví čísla s |z| kolem 3. Rozhoduje korigované p, ne samotné z. ' +
    'Podobnost na stejných pozicích má menší počet podobných tahů než shoda čísel (očekávaný počet se u ní odhaduje simulací 60 000 tahů).';
  prepocitatA(false); prepocitatB(false);
})();
</script>
"""


def _souhrn12_html(store, pocet_sim):
    """Jedna tabulka: čísla posledního odpoledního a večerního tahu (až 12 řádků) × tři typy přechodu
    (průměr dalšího tahu T², nejsilnější přechod a→m bez pozic, nejsilnější poziční přechod a@i→b@j)
    × dva způsoby (obecný přechod / přechod do příštího stejného tahu), s označením významnosti."""
    dim = "font-size:.78em; opacity:.7"
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    LIGHT = " style='background:rgba(255,193,7,.14)'"
    radky = []
    n_po = n_pred = n_testu = n_t2 = 0
    for nazev, cisla, rozbor, v_ob, v_st in store:
        for k, ex in enumerate(rozbor):
            cell_html, flags_corr, flags_raw = [], False, False
            for v, sufix in ((v_ob, ""), (v_st, "_cas")):
                r = v["radky"][k] if v else None
                if r is None or r.get("nedostatek"):
                    cell_html += ["<td>–</td>"] * 3
                    continue
                # (1) průměr dalšího tahu: T² (jediný test na číslo, proto má smysl i p před korekcí)
                n_testu += 1
                n_t2 += 1
                c1 = ""
                if r["p_sim_t2"] < 0.05:
                    c1, flags_corr = SIG, True
                    n_po += 1
                elif r["p"] < 0.05:
                    c1, flags_raw = LIGHT, True
                    n_pred += 1
                cell_html.append(f"<td{c1} class='mono-num'>p = {r['p']:.3f}<br><span style='{dim}'>korig. {r['p_sim_t2']:.3f}"
                                 f" · Σ {r['suma']:.1f}</span></td>")
                # (2) nejsilnější přechod a→m bez pozic (existující rozbor) + korekce na výběr z 48 cílů (Šidák)
                m = ex.get("prechod_m" + sufix)
                n_testu += 1
                if m is not None:
                    praw = ex["prechod_p" + sufix]
                    psel = 1 - (1 - min(0.5, praw / 2)) ** 48
                    pbh = ex.get("prechod_p_upravene" + sufix)
                    c2 = ""
                    if psel < 0.05:          # p před korekcí tu nemá smysl (vybírá se nejlepší z 48 cílů)
                        c2, flags_corr = SIG, True
                        n_po += 1
                    cell_html.append(f"<td{c2}><b>{r['a']:02d} → {m:02d}</b><br><span class='mono-num'>{ex['prechod_pocet' + sufix]}× "
                                     f"(oček. {ex['prechod_ocekavano' + sufix]:.1f})</span><br><span style='{dim}'>p {praw:.3f}"
                                     + (f" · BH {pbh:.3f}" if pbh is not None else "") + f" · korig. {psel:.3f}</span></td>")
                else:
                    cell_html.append("<td>–</td>")
                # (3) nejsilnější poziční přechod a@i → b@j
                n_testu += 1
                nej = r.get("nejlepsi")
                if nej:
                    j, b, o, E, z = nej
                    pk = r["p_sim_komba"]
                    c3 = ""
                    if pk < 0.05:            # z před korekcí tu nemá smysl (vybírá se nejlepší z ~265 kombinací)
                        c3, flags_corr = SIG, True
                        n_po += 1
                    cell_html.append(f"<td{c3}><b>{r['i']}. {r['a']:02d} → {j}. {b:02d}</b><br><span class='mono-num'>{o}× "
                                     f"(oček. {E:.1f})</span><br><span style='{dim}'>z {z:+.2f} · korig. {pk:.3f}</span></td>")
                else:
                    cell_html.append("<td>–</td>")
            if flags_corr:
                zn = "<td style='text-align:center;background:rgba(255,193,7,.40);font-weight:700'>po korekci</td>"
            elif flags_raw:
                zn = "<td style='text-align:center;background:rgba(255,193,7,.14)'>jen T² před korekcí</td>"
            else:
                zn = "<td style='text-align:center;opacity:.6'>–</td>"
            r0 = (v_ob or v_st)["radky"][k]
            radky.append(f"<tr><td>{nazev}</td><td class='mono-num'><b>{r0['i']}. · {r0['a']:02d}</b></td>"
                         + "".join(cell_html) + zn + "</tr>")
    if not radky:
        return ""
    ocek_pred = 0.05 * n_t2
    return f"""
  <section class="card">
    <h2>Přechody čísel posledního odpoledního a večerního tahu — souhrnná tabulka s významností
      <span class="badge badge--good">až 12 čísel · {pocet_sim} simulací férové loterie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .6rem;">
      <b>Z čeho se vychází.</b> Každé z 6 čísel posledního odpoledního a posledního večerního tahu se hledá v celé historii a
      sleduje se, co následovalo. <b>Obecný přechod</b> = tah, který následoval hned po tahu s tímto číslem (každý tah → další tah, bez ohledu
      na čas dne). <b>Přechod do příštího stejného tahu</b> = další odpolední (u odpoledního tahu), resp. další večerní tah (u večerního);
      mezilehlý tah druhého času se přeskakuje. Pro každé číslo tři ukazatele: (1) <b>průměr dalšího tahu</b> (Hotellingovo T² proti teorii
      férové loterie), (2) <b>nejsilnější přechod a → m</b> bez ohledu na pozici (nejčastější následující číslo), (3) <b>nejsilnější poziční přechod</b>
      číslo@pozice → číslo@pozice. Žlutě = významné po korekci (p &lt; 0,05), světle žlutě = jen před korekcí.
    </p>
    <div style="overflow-x:auto"><table>
      <thead>
        <tr><th rowspan="2">Tah</th><th rowspan="2">Pozice · číslo</th>
            <th colspan="3" style="text-align:center">Obecný přechod (každý tah → další tah)</th>
            <th colspan="3" style="text-align:center; border-left:2px solid var(--border,#888)">Přechod do příštího stejného tahu</th>
            <th rowspan="2">Významnost</th></tr>
        <tr><th>Průměr dalšího tahu (T²)</th><th>Nejsilnější přechod a → m</th><th>Nejsilnější poziční přechod</th>
            <th style="border-left:2px solid var(--border,#888)">Průměr dalšího tahu (T²)</th><th>Nejsilnější přechod a → m</th><th>Nejsilnější poziční přechod</th></tr>
      </thead>
      <tbody>{''.join(radky)}</tbody>
    </table></div>
    <p class="mono" style="font-size:.85rem; margin:.7rem 0 .3rem;">
      Po korekci významných ukazatelů: {n_po} z {n_testu} · průměr dalšího tahu (T²) má před korekcí p &lt; 0,05 u {n_pred} z {n_t2}
      (při férové loterii by se čekalo zhruba {ocek_pred:.1f}). U ukazatelů (2) a (3) se p před korekcí neuvádí jako významnost,
      protože vybírají nejlepší z desítek až stovek možností.
    </p>
    <p style="color:var(--text-dim); font-size:.8rem; margin:.2rem 0 0;">
      Korekce: (1) T² — maximum přes 6 čísel posledního tahu ze simulace férové loterie; (2) a → m — p-hodnota nejčastějšího následníka je
      opravená na to, že se vybírá nejlepší z 48 možných čísel (p<sub>korig</sub> = 1 − (1 − p/2)<sup>48</sup>; ověřeno simulací: bez této opravy by
      „významně“ vycházelo ~58 % čísel i u férové loterie); (3) poziční přechod — maximum přes všechny kombinace pozic a čísel těchto 6 čísel ze simulace.
      Čistě popisné: losování nemá paměť a historická četnost přechodu neříká nic o dalším tahu.
    </p>
  </section>
"""


# ---------------------------------------------------------------------
# NAVAZUJÍCÍ ANALÝZY ČÍSEL POSLEDNÍHO ODPOLEDNÍHO A VEČERNÍHO TAHU
# 1) mezery všech 49 čísel, 2) profil návratů, 3) dvojice a trojice z posledního tahu,
# 4) vývoj čísel v čase (bloky tahů, trend, roky), 5) ověření na nejnovějších tazích.
# Vše popisné; losování nemá paměť.
# ---------------------------------------------------------------------
def _norm_p2(z):
    return math.erfc(abs(z) / math.sqrt(2))


def nav_mezery(serazene, pocet_simulaci=100, seed=6100):
    N = len(serazene)
    p = 6 / 49
    poslední = [-1] * 50
    hist_mezery = {c: [] for c in range(1, 50)}
    vse = []
    for t, d in enumerate(serazene):
        for c in d:
            if poslední[c] >= 0:
                hist_mezery[c].append(t - poslední[c] - 1)
                vse.append(t - poslední[c] - 1)
            poslední[c] = t
    # aktuální mezera = počet posledních tahů bez čísla (0 = padlo v posledním tahu)
    radky = []
    for c in range(1, 50):
        g = N - 1 - poslední[c]
        p_dlouha = (1 - p) ** g
        hm = hist_mezery[c]
        perc = sum(1 for x in hm if x >= g) / len(hm) if hm else None
        radky.append({"c": c, "mezera": g, "p": p_dlouha, "max_hist": max(hm) if hm else 0,
                      "perc": perc, "posledni_idx": poslední[c]})
    bh = benjamini_hochberg([(str(r["c"]), r["p"]) for r in radky])
    bhl = {x["nazev"]: x["p_upravena"] for x in bh}
    for r in radky:
        r["p_bh"] = bhl[str(r["c"])]
    # globální rozdělení délek mezer vs. geometrické (kalibrace simulací)
    hranice = [0, 1, 2, 3, 5, 9, 17]        # biny: 0,1,2,3–4,5–8,9–16,17+

    def biny(g):
        b = 0
        for i, h in enumerate(hranice):
            if g >= h:
                b = i
        return b

    def hist(gs):
        h = [0] * len(hranice)
        for g in gs:
            h[biny(g)] += 1
        return h

    def ocek(n):
        hr = hranice + [10 ** 9]
        return [n * ((1 - p) ** hr[i] - (1 - p) ** hr[i + 1]) for i in range(len(hranice))]

    def chi(h, n):
        E = ocek(n)
        return sum((o - e) ** 2 / e for o, e in zip(h, E))

    obs_h = hist(vse)
    chi_obs = chi(obs_h, len(vse))
    rng = random.Random(seed)
    pop = list(range(1, 50))
    sim_chi = []
    for _ in range(pocet_simulaci):
        last = [-1] * 50
        gs = []
        for t in range(N):
            for c in rng.sample(pop, 6):
                if last[c] >= 0:
                    gs.append(t - last[c] - 1)
                last[c] = t
        sim_chi.append(chi(hist(gs), len(gs)))
    p_hi = (1 + sum(1 for x in sim_chi if x >= chi_obs)) / (len(sim_chi) + 1)
    p_lo = (1 + sum(1 for x in sim_chi if x <= chi_obs)) / (len(sim_chi) + 1)
    p_glob = min(1.0, 2 * min(p_hi, p_lo))                 # dvoustranně: příliš nepravidelné i příliš pravidelné
    return {"sim_chi_prumer": sum(sim_chi) / len(sim_chi), "p_hi": p_hi, "p_lo": p_lo, "radky": radky, "N": N, "obs_h": obs_h, "ocek_h": ocek(len(vse)), "chi": chi_obs, "p_glob": p_glob,
            "biny_text": ["0", "1", "2", "3–4", "5–8", "9–16", "17+"], "pocet_simulaci": pocet_simulaci}


def nav_navraty(serazene, cisla12, max_lag=10, pocet_simulaci=100, seed=6200):
    N = len(serazene)
    p = 6 / 49
    cs = sorted(set(cisla12))

    def pritomnost(drawy, cislo):
        m = 0
        for t, d in enumerate(drawy):
            if cislo in d:
                m |= 1 << t
        return m

    out = {}
    for c in cs:
        P = pritomnost(serazene, c)
        n_vyskytu = P.bit_count()
        lagy = []
        for L in range(1, max_lag + 1):
            n = (P & (P >> L)).bit_count()                       # počet t: c v t a c v t+L
            n_prilezitosti = (P & ((1 << (N - L)) - 1)).bit_count()  # výskyty c v t <= N-1-L
            E = n_prilezitosti * p
            sd = math.sqrt(n_prilezitosti * p * (1 - p))
            z = (n - E) / sd
            lagy.append({"L": L, "o": n, "E": E, "z": z, "p": _norm_p2(z), "n": n_prilezitosti})
        souhrn_o = sum(x["o"] for x in lagy)
        souhrn_E = sum(x["E"] for x in lagy)
        out[c] = {"lagy": lagy, "o": souhrn_o, "E": souhrn_E}
    # BH přes všechny (číslo × lag) testy
    polozky = [(f"{c}-{x['L']}", x["p"]) for c in cs for x in out[c]["lagy"]]
    bh = {r["nazev"]: r["p_upravena"] for r in benjamini_hochberg(polozky)}
    for c in cs:
        for x in out[c]["lagy"]:
            x["p_bh"] = bh[f"{c}-{x['L']}"]
    # souhrn 1–max_lag: kalibrace simulací férové loterie (dvoustranně přes rozdíl od simulovaného průměru)
    rng = random.Random(seed)
    pop = list(range(1, 50))
    sset = set(cs)
    sim = {c: [] for c in cs}
    for _ in range(pocet_simulaci):
        P = {c: 0 for c in cs}
        for t in range(N):
            for c in rng.sample(pop, 6):
                if c in sset:
                    P[c] |= 1 << t
        for c in cs:
            sim[c].append(sum((P[c] & (P[c] >> L)).bit_count() for L in range(1, max_lag + 1)))
    for c in cs:
        s = sim[c]
        mm = sum(s) / len(s)
        sd = math.sqrt(sum((x - mm) ** 2 for x in s) / (len(s) - 1))
        out[c]["z_souhrn"] = (out[c]["o"] - mm) / sd if sd > 0 else 0.0
        ge = sum(1 for x in s if abs(x - mm) >= abs(out[c]["o"] - mm) - 1e-9)
        out[c]["p_souhrn"] = (ge + 1) / (len(s) + 1)
        out[c]["E_sim"] = mm
    bh2 = {r["nazev"]: r["p_upravena"] for r in benjamini_hochberg([(str(c), out[c]["p_souhrn"]) for c in cs])}
    for c in cs:
        out[c]["p_souhrn_bh"] = bh2[str(c)]
    return {"out": out, "cisla": cs, "max_lag": max_lag, "pocet_simulaci": pocet_simulaci}


def nav_skupiny(serazene, cisla_tahu, top_p=None):
    """Dvojice a trojice z čísel jednoho tahu: historické počty vs. očekávání + co následovalo po dvojicích."""
    N = len(serazene)
    cs = sorted(cisla_tahu)
    p2 = 6 * 5 / (49 * 48)
    p3 = 6 * 5 * 4 / (49 * 48 * 47)
    mu = [sum(m * pm for m, pm in rozdeleni_poradove_statistiky(i, 49, 6).items()) for i in range(1, 7)]
    sig = _kovariance_poradovych()
    sinv = _inverze_matice(sig)
    sady = [set(d) for d in serazene]
    radky = []
    for k, pk in ((2, p2), (3, p3)):
        for sk in itertools.combinations(cs, k):
            ss = set(sk)
            idx = [t for t in range(N) if ss <= sady[t]]
            o = len(idx)
            E = N * pk
            r = {"cisla": sk, "k": k, "o": o, "E": E, "p": poisson_p_hodnota_dvoustranna(o, E),
                 "naposledy": (N - 1 - idx[-1]) if idx else None}
            if k == 2:
                nxt = [serazene[t + 1] for t in idx if t + 1 < N]
                if len(nxt) >= 30:
                    n = len(nxt)
                    m = [sum(d[j] for d in nxt) / n for j in range(6)]
                    dl = [m[j] - mu[j] for j in range(6)]
                    t2 = n * sum(dl[a] * sinv[a][b] * dl[b] for a in range(6) for b in range(6))
                    r.update({"n_nasl": n, "suma": sum(m), "t2": t2, "p_t2": chi2_p_hodnota(t2, 6)})
            radky.append(r)
    bh = {r["nazev"]: r["p_upravena"] for r in benjamini_hochberg([(str(i), r["p"]) for i, r in enumerate(radky)])}
    for i, r in enumerate(radky):
        r["p_bh"] = bh[str(i)]
    return radky


def nav_vyvoj(serazene, dates, cisla12, B=1000):
    N = len(serazene)
    p = 6 / 49
    cs = sorted(set(cisla12))
    nb = N // B
    start = N - nb * B                       # bloky se počítají od nejnovějšího tahu zpět
    E = B * p
    sd = math.sqrt(B * p * (1 - p))
    roky = sorted({int(d[:4]) for d in dates})
    out = {}
    for c in cs:
        bloky = []
        for b in range(nb):
            seg = serazene[start + b * B: start + (b + 1) * B]
            o = sum(1 for d in seg if c in d)
            bloky.append(o)
        zs = [(o - E) / sd for o in bloky]
        chi = sum(z * z for z in zs)
        mk = mann_kendall_test([o / B for o in bloky])
        # roky
        ry = []
        for y in roky:
            idx = [t for t, dd in enumerate(dates) if dd.startswith(str(y))]
            n = len(idx)
            if n < 100:
                continue
            o = sum(1 for t in idx if c in serazene[t])
            e = n * p
            z = (o - e) / math.sqrt(n * p * (1 - p))
            ry.append((y, o, e, z))
        yb = max(ry, key=lambda x: abs(x[3]))
        out[c] = {"bloky": bloky, "z": zs, "chi": chi, "p_chi": chi2_p_hodnota(chi, nb),
                  "tau": mk["tau"], "p_mk": mk["p"], "rok": yb, "p_rok": min(1.0, len(ry) * _norm_p2(yb[3]))}
    for klic, nm in (("p_chi", "chi"), ("p_mk", "mk")):
        bh = {r["nazev"]: r["p_upravena"] for r in benjamini_hochberg([(str(c), out[c][klic]) for c in cs])}
        for c in cs:
            out[c][klic + "_bh"] = bh[str(c)]
    return {"out": out, "cisla": cs, "B": B, "nb": nb, "E": E, "start": start}


def nav_overeni(serazene, H=200, seed=6300):
    N = len(serazene)
    if H < 30 or H > N - 3000:
        return None
    train, test = serazene[:N - H], serazene[N - H:]
    Nt = len(train)
    p = 6 / 49
    radky = []
    # (a) nejžhavější / nejchladnější čísla z posledních 2000 trénovacích tahů
    okno = train[-2000:]
    cnt = [0] * 50
    for d in okno:
        for c in d:
            cnt[c] += 1
    po = sorted(range(1, 50), key=lambda c: -cnt[c])
    ct = [0] * 50
    for d in test:
        for c in d:
            ct[c] += 1
    for nazev, vyb in (("10 nejčastějších čísel z posledních 2000 výběrových tahů", po[:10]),
                       ("10 nejméně častých čísel z posledních 2000 výběrových tahů", po[-10:])):
        S = sum(ct[c] for c in vyb)
        k = len(vyb)
        mean = 6 * k / 49
        var = 6 * (k / 49) * (1 - k / 49) * (43 / 48)
        E = H * mean
        z = (S - E) / math.sqrt(H * var)
        radky.append({"nazev": nazev, "vyber": " ".join(f"{c:02d}" for c in sorted(vyb)), "o": S, "E": E, "z": z, "p": _norm_p2(z)})
    # (b) dvojice s největším přebytkem v trénovacích datech
    sady_t = [set(d) for d in train]
    pc = {}
    for d in train:
        for pr in itertools.combinations(d, 2):
            pc[pr] = pc.get(pr, 0) + 1
    p2 = 6 * 5 / (49 * 48)
    E2 = Nt * p2
    top = sorted(pc, key=lambda x: -(pc[x] - E2) / math.sqrt(E2))[:20]
    So = sum(1 for d in test for pr in itertools.combinations(d, 2) if pr in set(top))
    topset = set(top)
    So = sum(1 for d in test for pr in itertools.combinations(d, 2) if pr in topset)
    Ee = H * 20 * p2
    radky.append({"nazev": "20 dvojic s největším přebytkem ve výběrových tazích", "vyber": f"{top[0][0]:02d}-{top[0][1]:02d}, {top[1][0]:02d}-{top[1][1]:02d}, …",
                  "o": So, "E": Ee, "z": (So - Ee) / math.sqrt(Ee), "p": poisson_p_hodnota_dvoustranna(So, Ee)})
    # (c) poziční přechody: buňky s p<0.05 ve výběru; shoda směru průměrného součtu v ověření
    mu = [sum(m * pm for m, pm in rozdeleni_poradove_statistiky(i, 49, 6).items()) for i in range(1, 7)]
    sig = _kovariance_poradovych()
    sinv = _inverze_matice(sig)
    var_suma = sum(sum(r) for r in sig)
    cnt_t, sum_t = _soucty_pozice_cisla(train, list(range(len(train) - 1)))
    bunky = _vyhodnot_bunky(cnt_t, sum_t, mu, sinv, 50)
    vyb = [b for b in bunky if b["p"] < 0.05]
    stejny = n_ok = 0
    for b in vyb:
        i, a = b["i"] - 1, b["a"]
        ns = [test[t + 1] for t in range(H - 1) if test[t][i] == a]
        if len(ns) >= 10:
            n_ok += 1
            zt = (sum(sum(d) for d in ns) / len(ns) - 150) / math.sqrt(var_suma / len(ns))
            if (zt > 0) == (b["suma"] > 150):
                stejny += 1
    if n_ok:
        E = n_ok / 2
        z = (stejny - E) / math.sqrt(n_ok / 4)
        radky.append({"nazev": f"{len(vyb)} poziční buněk s p < 0,05 ve výběru: shodný směr průměrného součtu dalšího tahu (hodnoceno {n_ok} buněk s ≥ 10 pozorováními)",
                      "vyber": f"{len(vyb)} buněk", "o": stejny, "E": E, "z": z, "p": _norm_p2(z)})
    return {"H": H, "Nt": Nt, "radky": radky}


def _nav_html(nav):
    dim = "font-size:.78em; opacity:.7"
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    LIGHT = " style='background:rgba(255,193,7,.18)'"
    stitek = nav["stitek"]                       # {číslo: "odpolední"/"večerní"/"obě"}
    cs = nav["cisla"]
    # ---------- 1) mezery ----------
    m = nav["mezery"]
    mz = {r["c"]: r for r in m["radky"]}
    def r_mezera(r, tah=None):
        sig = SIG if r["p_bh"] < 0.05 else (LIGHT if r["p"] < 0.05 else "")
        perc = f"{100 * r['perc']:.0f} %" if r["perc"] is not None else "–"
        return (f"<tr{sig}><td class='mono-num'><b>{r['c']:02d}</b></td><td>{tah if tah else ''}</td>"
                f"<td class='mono-num'>{r['mezera']}</td><td class='mono-num'>{r['p']:.4f}</td>"
                f"<td class='mono-num'>{r['p_bh']:.3f}</td><td class='mono-num'>{r['max_hist']}</td>"
                f"<td class='mono-num'>{perc}</td></tr>")
    hl = ("<thead><tr><th>Číslo</th><th>Z tahu</th><th>Mezera (posledních tahů bez čísla)</th><th>p (tak dlouhá mezera)</th>"
          "<th>p (BH přes 49)</th><th>Největší historická mezera</th><th>Podíl vlastních mezer ≥ aktuální</th></tr></thead>")
    t12 = "".join(r_mezera(mz[c], stitek[c]) for c in cs)
    top = sorted(m["radky"], key=lambda r: -r["mezera"])[:8]
    tt = "".join(r_mezera(r) for r in top)
    bt = "".join(
        f"<tr><td class='mono-num'>{b}</td><td class='mono-num'>{o}</td><td class='mono-num'>{e:.0f}</td><td class='mono-num'>{(o - e) / math.sqrt(e):+.2f}</td></tr>"
        for b, o, e in zip(m["biny_text"], m["obs_h"], m["ocek_h"]))
    s1 = f"""
    <div class="vysledek-nadpis" style="font-size:1.05rem">1) Mezery čísel — kolik tahů už číslo nepadlo</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">Mezera = počet posledních tahů bez daného čísla (0 = padlo v posledním tahu). Při férové loterii je pravděpodobnost,
      že číslo v g tazích po sobě nepadne, (43/49)<sup>g</sup>; p-hodnota je opravená BH přes všech 49 čísel. Čísla právě padlého tahu mají mezeru 0–1 už z principu, proto je tabulka pro ně spíš kontextová; zajímavější jsou nejdelší aktuální mezery ze všech 49 čísel níže. Dlouhá mezera nezvyšuje šanci na příští výskyt (tahy jsou nezávislé) — je to popis historie.</p>
    <div style="overflow-x:auto"><table>{hl}<tbody>{t12}</tbody></table></div>
    <div class="vysledek-nadpis" style="font-size:.9rem; margin:1rem 0 .3rem">Nejdelší aktuální mezery ze všech 49 čísel</div>
    <div style="overflow-x:auto"><table>{hl}<tbody>{tt}</tbody></table></div>
    <div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:1rem; margin-top:1rem; align-items:start">
      <div><div class="vysledek-nadpis" style="font-size:.9rem; margin:0 0 .3rem">Rozdělení všech historických mezer vs. teorie</div>
        <table><thead><tr><th>Délka mezery</th><th>Pozorováno</th><th>Očekáváno</th><th>z</th></tr></thead><tbody>{bt}</tbody></table></div>
      <p class="mono" style="font-size:.85rem; margin:0">χ² = {m['chi']:.2f} (simulace férové loterie dává v průměru {m['sim_chi_prumer']:.2f}); dvoustranné p = {m['p_glob']:.3f}
        ({m['pocet_simulaci']} simulací; menší p než 0,05 by znamenalo, že se mezery liší od geometrického rozdělení — nepravidelněji i pravidelněji).</p></div>"""
    # ---------- 2) návraty ----------
    nv = nav["navraty"]
    hl2 = "<thead><tr><th>Číslo</th><th>Z tahu</th>" + "".join(f"<th>Lag {L}</th>" for L in range(1, nv["max_lag"] + 1)) + \
          "<th>Σ lagů: pozorováno / očekáváno</th><th>p (sim.)</th><th>p (BH)</th></tr></thead>"
    rr = []
    for c in cs:
        o = nv["out"][c]
        tds = []
        for x in o["lagy"]:
            st = SIG if x["p_bh"] < 0.05 else (LIGHT if abs(x["z"]) >= 2 else "")
            tds.append(f"<td{st} class='mono-num' style='text-align:center'><b>{x['z']:+.1f}</b><br><span style='{dim}'>{x['o']}/{x['E']:.0f}</span></td>")
        st = SIG if o["p_souhrn_bh"] < 0.05 else ""
        rr.append(f"<tr><td class='mono-num'><b>{c:02d}</b></td><td>{stitek[c]}</td>" + "".join(tds) +
                  f"<td{st} class='mono-num'>{o['o']} / {o['E_sim']:.0f}<br><span style='{dim}'>z {o['z_souhrn']:+.2f}</span></td>"
                  f"<td class='mono-num'>{o['p_souhrn']:.3f}</td><td class='mono-num'>{o['p_souhrn_bh']:.3f}</td></tr>")
    s2 = f"""
    <div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.8rem">2) Profil návratů — jak často se číslo vrátilo po 1 až {nv['max_lag']} tazích</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">Pro každé z čísel posledního odpoledního a večerního tahu: z všech tahů, v nichž číslo padlo, se sleduje, jestli padlo i o L tahů později.
      V buňce je z (pod ním pozorováno / očekáváno při 6/49). Žlutě: p po BH korekci přes {len(cs)}×{nv['max_lag']} testů pod 0,05; světle: |z| ≥ 2 bez korekce.
      Součet přes lagy je kalibrován simulací férové loterie ({nv['pocet_simulaci']}×), protože se lagy překrývají.</p>
    <div style="overflow-x:auto"><table>{hl2}<tbody>{''.join(rr)}</tbody></table></div>"""
    # ---------- 3) dvojice a trojice ----------
    s3 = """
    <div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.8rem">3) Dvojice a trojice z posledního tahu — historické společné výskyty</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">Všech 15 dvojic a 20 trojic ze 6 čísel tahu: kolikrát se skupina v historii objevila společně v jednom tahu proti očekávání
      (dvojice 1,28 % tahů, trojice 0,11 %), Poissonovo p a BH přes všech 70 skupin z obou posledních tahů. U dvojic je navíc průměrný součet dalšího tahu a T² proti teorii (aspoň 30 následných tahů).</p>"""
    for nazev, radky in nav["skupiny"]:
        top = sorted(radky, key=lambda r: r["p"])[:10]
        tr = []
        for r in top:
            sig = SIG if r["p_bh"] < 0.05 else (LIGHT if r["p"] < 0.05 else "")
            nasl = (f"{r['suma']:.1f} · T² p {r['p_t2']:.3f}" if "suma" in r else "–")
            nap = f"před {r['naposledy']} tahy" if r["naposledy"] is not None else "–"
            tr.append(f"<tr{sig}><td class='mono-num'><b>{' · '.join(f'{c:02d}' for c in r['cisla'])}</b></td><td>{'dvojice' if r['k'] == 2 else 'trojice'}</td>"
                      f"<td class='mono-num'>{r['o']}× / {r['E']:.1f}×</td><td class='mono-num'>{r['p']:.4f}</td><td class='mono-num'>{r['p_bh']:.3f}</td>"
                      f"<td class='mono-num'>{nap}</td><td class='mono-num'>{nasl}</td></tr>")
        s3 += (f"<div class='vysledek-nadpis' style='font-size:.9rem; margin:.8rem 0 .3rem'>Poslední {nazev} tah — 10 skupin s nejmenším p</div>"
               "<div style='overflow-x:auto'><table><thead><tr><th>Skupina</th><th>Typ</th><th>Historicky / očekáváno</th><th>p</th><th>p (BH, 70)</th>"
               "<th>Naposledy společně</th><th>Další tah po dvojici: Ø součet · T²</th></tr></thead>"
               f"<tbody>{''.join(tr)}</tbody></table></div>")
    # ---------- 4) vývoj ----------
    vy = nav["vyvoj"]
    def strip(o):
        cells = []
        for b, (z, c) in enumerate(zip(o["z"], o["bloky"])):
            a = min(1.0, abs(z) / 3) * 0.85
            col = f"rgba(220,60,60,{a:.2f})" if z >= 0 else f"rgba(60,110,220,{a:.2f})"
            lo = vy["start"] + b * vy["B"] + 1
            cells.append(f"<span title='blok {b + 1}: tahy {lo}–{lo + vy['B'] - 1}, {c}× (oček. {vy['E']:.0f}×), z {z:+.2f}' "
                         f"style='display:inline-block;width:14px;height:18px;margin-right:1px;background:{col};border:1px solid rgba(127,127,127,.25)'></span>")
        return "".join(cells)
    tr4 = []
    for c in cs:
        o = vy["out"][c]
        y, yo, ye, yz = o["rok"]
        st1 = SIG if o["p_chi_bh"] < 0.05 else ""
        st2 = SIG if o["p_mk_bh"] < 0.05 else ""
        st3 = SIG if o["p_rok"] < 0.05 else ""
        tr4.append(f"<tr><td class='mono-num'><b>{c:02d}</b></td><td>{stitek[c]}</td><td style='white-space:nowrap'>{strip(o)}</td>"
                   f"<td{st1} class='mono-num'>{o['p_chi']:.3f}<br><span style='{dim}'>BH {o['p_chi_bh']:.3f}</span></td>"
                   f"<td{st2} class='mono-num'>τ {o['tau']:+.2f}<br><span style='{dim}'>p {o['p_mk']:.3f} · BH {o['p_mk_bh']:.3f}</span></td>"
                   f"<td{st3} class='mono-num'>{y}: {yo}× / {ye:.0f}×<br><span style='{dim}'>z {yz:+.2f} · p korig. {o['p_rok']:.3f}</span></td></tr>")
    s4 = f"""
    <div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.8rem">4) Vývoj čísel v čase — bloky po {vy['B']} tazích a kalendářní roky</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">Historie se rozdělí od nejnovějšího tahu zpět na {vy['nb']} bloků po {vy['B']} tazích (očekáváno {vy['E']:.0f}× na číslo a blok).
      Barevný pruh = z-skóre jednotlivých bloků od nejstaršího po nejnovější (červeně nad očekáváním, modře pod; sytost ~ |z| do 3). χ² testuje, jestli se bloky liší od férové loterie,
      Mann-Kendall trend v čase; poslední sloupec je kalendářní rok s největší odchylkou (p opravené Bonferroniho přes roky) — souvislost s nálezem rok × číslo (2002–2003). BH přes {len(cs)} čísel.</p>
    <div style="overflow-x:auto"><table><thead><tr><th>Číslo</th><th>Z tahu</th><th>Bloky (nejstarší → nejnovější)</th><th>χ² p</th><th>Trend (Mann-Kendall)</th>
      <th>Rok s největší odchylkou</th></tr></thead><tbody>{''.join(tr4)}</tbody></table></div>"""
    # ---------- 5) ověření ----------
    ov = nav.get("overeni")
    if ov:
        tr5 = []
        for r in ov["radky"]:
            ver = "neopakuje se" if r["p"] >= 0.05 else "odchylka i v ověření"
            st = SIG if r["p"] < 0.05 else ""
            tr5.append(f"<tr{st}><td>{r['nazev']}</td><td class='mono-num'>{r['vyber']}</td><td class='mono-num'>{r['o']:.0f}</td>"
                       f"<td class='mono-num'>{r['E']:.1f}</td><td class='mono-num'>{r['z']:+.2f}</td><td class='mono-num'>{r['p']:.3f}</td><td>{ver}</td></tr>")
        s5 = f"""
    <div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.8rem">5) Ověření na nejnovějších tazích (posledních {ov['H']} tahů se při výběru nepoužilo)</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">Výběr se udělá na starších {ov['Nt']} tazích a v ověřovacích {ov['H']} tazích se ukáže, jestli se odchylka opakuje. Síla testu je při tak malém počtu tahů nízká —
      „neopakuje se“ neznamená, že odchylka byla jen šum, ale že ji tak krátké období nepotvrdilo. Čistě popisné.</p>
    <div style="overflow-x:auto"><table><thead><tr><th>Co se vybralo</th><th>Výběr</th><th>Pozorováno v ověření</th><th>Očekáváno</th><th>z</th><th>p</th><th>Závěr</th></tr></thead>
      <tbody>{''.join(tr5)}</tbody></table></div>"""
    else:
        s5 = ""
    return f"""
  <section class="card">
    <h2>Navazující analýzy čísel posledního odpoledního a večerního tahu
      <span class="badge badge--good">{len(cs)} čísel · celý soubor jako historie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .6rem;">Čísla: {' · '.join(f"{c:02d}" for c in cs)}. Čistě popisné — losování nemá paměť a nic z toho nepředpovídá příští tah.</p>
    {s1}{s2}{s3}{s4}{s5}
  </section>
"""


_NAV_INTERAKTIVNI_SABLONA = r"""<section class="card" id="nv-int">
  <h2>Návraty a vývoj čísel posledního tahu — interaktivně
    <span class="badge badge--good">počet tahů, lag i velikost bloku volíte sami</span>
  </h2>
  <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
    Čísla posledního odpoledního a večerního tahu. <b>Profil návratů:</b> z posledních N tahů se pro každé číslo spočítá, jak často padlo znovu o 1 až L tahů později (z proti 6/49, BH přes všechny testy).
    <b>Vývoj v čase:</b> historie se od nejnovějšího tahu zpět rozdělí na bloky po B tazích (barevný pruh = z-skóre bloků, χ² a Mann-Kendall trend). Čistě popisné.
  </p>
  <div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin-bottom:.8rem;">
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Návraty: posledních N tahů (0 = vše)</label>
      <input id="nv-n" type="number" min="0" step="500" value="0" class="prechod-select" style="width:110px">
      <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
        <button type="button" class="prechod-select nv-n-q" data-n="2000">2000</button>
        <button type="button" class="prechod-select nv-n-q" data-n="5000">5000</button>
        <button type="button" class="prechod-select nv-n-q" data-n="10000">10000</button>
        <button type="button" class="prechod-select nv-n-q" data-n="0">vše</button></div></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Max. lag L (1–30)</label>
      <input id="nv-l" type="number" min="1" max="30" value="10" class="prechod-select" style="width:80px"></div>
    <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Velikost bloku B (100–5000)</label>
      <input id="nv-b" type="number" min="100" max="5000" step="100" value="1000" class="prechod-select" style="width:100px">
      <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
        <button type="button" class="prechod-select nv-b-q" data-n="300">300</button>
        <button type="button" class="prechod-select nv-b-q" data-n="500">500</button>
        <button type="button" class="prechod-select nv-b-q" data-n="1000">1000</button>
        <button type="button" class="prechod-select nv-b-q" data-n="2000">2000</button></div></div>
  </div>
  <p id="nv-info" class="mono" style="font-size:.85rem; margin:0 0 .5rem;"></p>
  <div class="vysledek-nadpis" style="font-size:.95rem">Profil návratů</div>
  <div id="nv-lag" style="overflow-x:auto"></div>
  <div class="vysledek-nadpis" style="font-size:.95rem; margin-top:1.2rem">Vývoj v čase (bloky)</div>
  <div id="nv-blok" style="overflow-x:auto"></div>
</section>
<script>
(function () {
  const D = window.MAXA_DRAWS || [], T = window.MAXA_TIMES || "", NN = D.length;
  const $ = id => document.getElementById(id), pad = x => String(x).padStart(2, '0');
  const P = 6 / 49;
  function lgam(x) { const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, t = x + 5.5; t -= (x + 0.5) * Math.log(t); let s = 1.000000000190015; for (let j = 0; j < 6; j++) s += c[j] / ++y; return -t + Math.log(2.5066282746310005 * s / x); }
  function gammq(a, x) { if (x <= 0) return 1;
    if (x < a + 1) { let ap = a, sum = 1 / a, del = sum; for (let n = 0; n < 500; n++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-14) break; } return 1 - sum * Math.exp(-x + a * Math.log(x) - lgam(a)); }
    let b = x + 1 - a, c = 1 / 1e-300, d = 1 / b, h = d;
    for (let i = 1; i < 500; i++) { const an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300; c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300; d = 1 / d; const del = d * c; h *= del; if (Math.abs(del - 1) < 1e-14) break; }
    return Math.exp(-x + a * Math.log(x) - lgam(a)) * h; }
  const chi2p = (x, df) => gammq(df / 2, x / 2), p2 = z => gammq(0.5, z * z / 2);
  function bh(ps) { const idx = ps.map((p, i) => [p, i]).sort((a, b) => a[0] - b[0]), m = ps.length, out = new Array(m); let prev = 1;
    for (let r = m - 1; r >= 0; r--) { const v = Math.min(prev, idx[r][0] * m / (r + 1)); prev = v; out[idx[r][1]] = Math.min(1, v); } return out; }
  function lastIdx(ch) { for (let i = NN - 1; i >= 0; i--) if (T.charAt(i) === ch) return i; return -1; }
  const iO = lastIdx('O'), iV = lastIdx('V');
  const CO = iO >= 0 ? D[iO] : [], CV = iV >= 0 ? D[iV] : [];
  const CS = Array.from(new Set(CO.concat(CV))).sort((a, b) => a - b);
  const stitek = c => (CO.indexOf(c) >= 0 && CV.indexOf(c) >= 0) ? 'obě' : (CO.indexOf(c) >= 0 ? 'odpolední' : 'večerní');
  const SIG = " style='background:rgba(255,193,7,.40);font-weight:600'", LIGHT = " style='background:rgba(255,193,7,.18)'";
  function mk(x) { const n = x.length; let S = 0; for (let i = 0; i < n - 1; i++) for (let j = i + 1; j < n; j++) S += Math.sign(x[j] - x[i]);
    const cnt = {}; x.forEach(v => { cnt[v] = (cnt[v] || 0) + 1; }); let tie = 0; Object.values(cnt).forEach(t => { tie += t * (t - 1) * (2 * t + 5); });
    const v = (n * (n - 1) * (2 * n + 5) - tie) / 18, z = S === 0 ? 0 : (S - Math.sign(S)) / Math.sqrt(v); return { tau: S / (n * (n - 1) / 2), p: p2(z) }; }
  function prepocitat() {
    if (!CS.length) { $('nv-info').textContent = 'V datech chybí odpolední nebo večerní tah.'; return; }
    let n = parseInt($('nv-n').value, 10) || 0; if (n < 0 || n > NN) n = 0; if (n && n < 300) n = 300;
    let L = parseInt($('nv-l').value, 10) || 10; L = Math.max(1, Math.min(30, L));
    let B = parseInt($('nv-b').value, 10) || 1000; B = Math.max(100, Math.min(5000, B)); if (B > NN / 3) B = Math.floor(NN / 3);
    const off = n ? NN - n : 0, M = NN - off;
    // návraty
    const res = [];
    for (const c of CS) { const pres = new Uint8Array(M); let k = 0; for (let t = 0; t < M; t++) { if (D[off + t].indexOf(c) >= 0) pres[t] = 1; }
      const lagy = [];
      for (let l = 1; l <= L; l++) { let o = 0, pr = 0; for (let t = 0; t < M - l; t++) if (pres[t]) { pr++; if (pres[t + l]) o++; }
        const E = pr * P, sd = Math.sqrt(pr * P * (1 - P)), z = (o - E) / sd; lagy.push({ o: o, E: E, z: z, p: p2(z) }); }
      res.push({ c: c, lagy: lagy }); }
    const allp = []; res.forEach(r => r.lagy.forEach(x => allp.push(x.p))); const pb = bh(allp); let q = 0; res.forEach(r => r.lagy.forEach(x => { x.pbh = pb[q++]; }));
    let h = '<table><thead><tr><th>Číslo</th><th>Z tahu</th>' + Array.from({ length: L }, (_, i) => '<th>Lag ' + (i + 1) + '</th>').join('') + '</tr></thead><tbody>';
    for (const r of res) { h += '<tr><td class="mono-num"><b>' + pad(r.c) + '</b></td><td>' + stitek(r.c) + '</td>' +
      r.lagy.map(x => '<td' + (x.pbh < 0.05 ? SIG : (Math.abs(x.z) >= 2 ? LIGHT : '')) + ' class="mono-num" style="text-align:center"><b>' + (x.z >= 0 ? '+' : '') + x.z.toFixed(1) + '</b><br><span style="font-size:.78em;opacity:.7">' + x.o + '/' + x.E.toFixed(0) + '</span></td>').join('') + '</tr>'; }
    $('nv-lag').innerHTML = h + '</tbody></table>';
    const minp = Math.min.apply(null, allp.map((p, i) => pb[i]));
    // bloky
    const nb = Math.floor(NN / B), start = NN - nb * B, E = B * P, sd = Math.sqrt(B * P * (1 - P)), vy = [];
    for (const c of CS) { const bl = []; for (let b = 0; b < nb; b++) { let o = 0; for (let t = start + b * B; t < start + (b + 1) * B; t++) if (D[t].indexOf(c) >= 0) o++; bl.push(o); }
      const z = bl.map(o => (o - E) / sd), chi = z.reduce((a, b) => a + b * b, 0), m = mk(bl.map(o => o / B)); vy.push({ c: c, bl: bl, z: z, pchi: chi2p(chi, nb), tau: m.tau, pmk: m.p }); }
    const b1 = bh(vy.map(x => x.pchi)), b2 = bh(vy.map(x => x.pmk)); vy.forEach((x, i) => { x.b1 = b1[i]; x.b2 = b2[i]; });
    let hb = '<table><thead><tr><th>Číslo</th><th>Z tahu</th><th>Bloky (nejstarší → nejnovější)</th><th>χ² p</th><th>Trend (Mann-Kendall)</th></tr></thead><tbody>';
    for (const x of vy) { const strip = x.z.map((z, b) => { const a = Math.min(1, Math.abs(z) / 3) * 0.85, col = z >= 0 ? 'rgba(220,60,60,' + a.toFixed(2) + ')' : 'rgba(60,110,220,' + a.toFixed(2) + ')';
        const lo = start + b * B + 1; return '<span title="blok ' + (b + 1) + ': tahy ' + lo + '–' + (lo + B - 1) + ', ' + x.bl[b] + '× (oček. ' + E.toFixed(0) + '×), z ' + (z >= 0 ? '+' : '') + z.toFixed(2) + '" style="display:inline-block;width:14px;height:18px;margin-right:1px;background:' + col + ';border:1px solid rgba(127,127,127,.25)"></span>'; }).join('');
      hb += '<tr><td class="mono-num"><b>' + pad(x.c) + '</b></td><td>' + stitek(x.c) + '</td><td style="white-space:nowrap">' + strip + '</td><td' + (x.b1 < 0.05 ? SIG : '') + ' class="mono-num">' + x.pchi.toFixed(3) + '<br><span style="font-size:.78em;opacity:.7">BH ' + x.b1.toFixed(3) + '</span></td><td' + (x.b2 < 0.05 ? SIG : '') + ' class="mono-num">τ ' + (x.tau >= 0 ? '+' : '') + x.tau.toFixed(2) + '<br><span style="font-size:.78em;opacity:.7">p ' + x.pmk.toFixed(3) + ' · BH ' + x.b2.toFixed(3) + '</span></td></tr>'; }
    $('nv-blok').innerHTML = hb + '</tbody></table>';
    $('nv-info').textContent = 'Čísla: ' + CS.map(pad).join(' · ') + ' · návraty z ' + M + ' tahů, lag 1–' + L + ' (' + allp.length + ' testů, nejmenší p po BH = ' + minp.toFixed(3) + ') · bloky: ' + nb + ' po ' + B + ' tazích (od nejnovějšího tahu zpět)';
  }
  document.querySelectorAll('.nv-n-q').forEach(b => b.addEventListener('click', () => { $('nv-n').value = b.getAttribute('data-n'); prepocitat(); }));
  document.querySelectorAll('.nv-b-q').forEach(b => b.addEventListener('click', () => { $('nv-b').value = b.getAttribute('data-n'); prepocitat(); }));
  ['nv-n', 'nv-l', 'nv-b'].forEach(id => $(id).addEventListener('change', prepocitat));
  prepocitat();
})();
</script>
"""


def _souhrn_nasl_html(store, popis_dalsi):
    """Tabulka přechodů 12 čísel podle SLOTU NÁSLEDUJÍCÍHO TAHU z historie:
    skupina „následuje odpolední tah“ (z předchozího večera) a „následuje večerní tah“ (z odpoledne)."""
    dim = "font-size:.78em; opacity:.7"
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    LIGHT = " style='background:rgba(255,193,7,.14)'"
    radky = []
    n_po = n_testu = n_t2 = n_pred = 0
    for nazev, cisla, v_pm, v_ev in store:
        for k in range(6):
            bunky, flags_corr, flags_raw = [], False, False
            r0 = (v_pm or v_ev)["radky"][k]
            for v in (v_pm, v_ev):
                r = v["radky"][k] if v else None
                if r is None or r.get("nedostatek"):
                    bunky += ["<td>–</td>", "<td>–</td>", "<td>–</td>"]
                    continue
                n_testu += 1
                n_t2 += 1
                c1 = ""
                if r["p_sim_t2"] < 0.05:
                    c1, flags_corr = SIG, True
                    n_po += 1
                elif r["p"] < 0.05:
                    c1, flags_raw = LIGHT, True
                    n_pred += 1
                bunky.append(f"<td{c1} class='mono-num'>p = {r['p']:.3f}<br><span style='{dim}'>korig. {r['p_sim_t2']:.3f}"
                             f" · Ø součet {r['suma']:.1f} · n = {r['n']}</span></td>")
                # nejčastější následník m (kterákoli pozice), p opravené na výběr z 49 čísel
                n = r["n"]
                E = n * 6 / 49
                tot = {m: sum(r["pocty_jb"][j].get(m, 0) for j in range(6)) for m in range(1, 50)}
                m = max(tot, key=lambda x: tot[x])
                praw = poisson_p_hodnota_dvoustranna(tot[m], E)
                psel = 1 - (1 - min(0.5, praw / 2)) ** 49
                n_testu += 1
                c2 = ""
                if psel < 0.05:
                    c2, flags_corr = SIG, True
                    n_po += 1
                bunky.append(f"<td{c2}><b>{r['a']:02d} → {m:02d}</b><br><span class='mono-num'>{tot[m]}× (oček. {E:.1f})</span><br>"
                             f"<span style='{dim}'>p {praw:.3f} · korig. {psel:.3f}</span></td>")
                nej = r.get("nejlepsi")
                n_testu += 1
                if nej:
                    j, b, o, Eb, z = nej
                    pk = r["p_sim_komba"]
                    c3 = ""
                    if pk < 0.05:
                        c3, flags_corr = SIG, True
                        n_po += 1
                    bunky.append(f"<td{c3}><b>{r['i']}. {r['a']:02d} → {j}. {b:02d}</b><br><span class='mono-num'>{o}× (oček. {Eb:.1f})</span><br>"
                                 f"<span style='{dim}'>z {z:+.2f} · korig. {pk:.3f}</span></td>")
                else:
                    bunky.append("<td>–</td>")
            if flags_corr:
                zn = "<td style='text-align:center;background:rgba(255,193,7,.40);font-weight:700'>po korekci</td>"
            elif flags_raw:
                zn = "<td style='text-align:center;background:rgba(255,193,7,.14)'>jen T² před korekcí</td>"
            else:
                zn = "<td style='text-align:center;opacity:.6'>–</td>"
            radky.append(f"<tr><td>{nazev}</td><td class='mono-num'><b>{r0['i']}. · {r0['a']:02d}</b></td>" + "".join(bunky) + zn + "</tr>")
    if not radky:
        return ""
    return f"""
  <section class="card">
    <h2>Přechody čísel posledního odpoledního a večerního tahu — podle následujícího tahu z historie
      <span class="badge badge--good">následuje odpolední × následuje večerní tah</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .6rem;">
      Tahy z historie se tu netřídí podle toho, odkud přechod vychází, ale podle <b>času následujícího tahu</b>:
      <b>následuje odpolední tah</b> (přechod z předchozího večerního tahu) nebo <b>následuje večerní tah</b> (přechod z odpoledního tahu téhož dne).
      Pro každé z 12 čísel posledních tahů se vezmou všechny historické výskyty čísla, po kterých následoval tah daného času
      (od vzniku odpoledních tahů, aby byly obě skupiny srovnatelné), a vyhodnotí se průměr dalšího tahu (T²), nejčastější následník a → m a nejsilnější poziční přechod.
      {popis_dalsi} Žlutě = významné po korekci (p &lt; 0,05); světle žlutě = jen T² před korekcí.
    </p>
    <div style="overflow-x:auto"><table>
      <thead>
        <tr><th rowspan="2">Z tahu</th><th rowspan="2">Pozice · číslo</th>
            <th colspan="3" style="text-align:center">Následuje ODPOLEDNÍ tah</th>
            <th colspan="3" style="text-align:center; border-left:2px solid var(--border,#888)">Následuje VEČERNÍ tah</th>
            <th rowspan="2">Významnost</th></tr>
        <tr><th>Průměr dalšího tahu (T²)</th><th>Nejčastější následník a → m</th><th>Nejsilnější poziční přechod</th>
            <th style="border-left:2px solid var(--border,#888)">Průměr dalšího tahu (T²)</th><th>Nejčastější následník a → m</th><th>Nejsilnější poziční přechod</th></tr>
      </thead>
      <tbody>{''.join(radky)}</tbody>
    </table></div>
    <p class="mono" style="font-size:.85rem; margin:.7rem 0 .3rem;">
      Po korekci významných ukazatelů: {n_po} z {n_testu} · T² před korekcí p &lt; 0,05: {n_pred} z {n_t2} (při férové loterii ≈ {0.05 * n_t2:.1f}).
    </p>
    <p style="color:var(--text-dim); font-size:.8rem; margin:.2rem 0 0;">
      Korekce: T² — maximum přes 6 čísel posledního tahu ze simulace férové loterie; a → m — p nejčastějšího následníka je opravené na výběr z 49 čísel
      (p<sub>korig</sub> = 1 − (1 − p/2)<sup>49</sup>); poziční přechod — maximum přes všechny kombinace pozic a čísel těchto 6 čísel ze simulace.
      Čistě popisné: losování nemá paměť.
    </p>
  </section>
"""


def _tab_cisla_pred_korekci_html(vysl, nazev):
    """Konkrétní čísla dalšího tahu po číslu a na pozici i — PŘED korekcí (surová p-hodnota):
    (A) pět nejodlišnějších čísel dalšího tahu (kterákoli pozice), (B) nejnadprůměrnější číslo na každé pozici dalšího tahu."""
    if not vysl:
        return ""
    dim = "font-size:.78em; opacity:.7"
    LIGHT = " style='background:rgba(255,193,7,.18)'"
    pmf = [None] + [rozdeleni_poradove_statistiky(j, 49, 6) for j in range(1, 7)]
    ok = [r for r in vysl["radky"] if not r.get("nedostatek")]
    if not ok:
        return ""
    pn = lambda z: math.erfc(abs(z) / math.sqrt(2))
    trA = []
    for r in ok:
        n = r["n"]
        E = n * 6 / 49
        sd = math.sqrt(n * (6 / 49) * (43 / 49))
        tot = {m: sum(r["pocty_jb"][j].get(m, 0) for j in range(6)) for m in range(1, 50)}
        top = sorted(tot, key=lambda m: -abs(tot[m] - E))[:5]
        for k, m in enumerate(top):
            o = tot[m]
            z = (o - E) / sd
            pr = pn(z)
            st = LIGHT if pr < 0.05 else ""
            first = (f"<td rowspan='{len(top)}' style='vertical-align:middle;white-space:nowrap;border-right:2px solid rgba(127,127,127,.35)'>"
                     f"<b>{r['i']}. · {r['a']:02d}</b><br><span style='{dim}'>n = {n}</span></td>") if k == 0 else ""
            trA.append(f"<tr{st}>{first}<td class='mono-num'><b>{m:02d}</b></td><td class='mono-num'>{o}×</td><td class='mono-num'>{E:.1f}×</td>"
                       f"<td class='mono-num'>{o - E:+.1f}</td><td class='mono-num'>{z:+.2f}</td><td class='mono-num'>{pr:.4f}</td>"
                       f"<td style='text-align:center'>{'▲' if o >= E else '▼'}</td></tr>")
    trB = []
    for r in ok:
        n = r["n"]
        cells = []
        for j in range(6):
            best = None
            for b, pm in pmf[j + 1].items():
                Eb = n * pm
                if Eb < 5:
                    continue
                o = r["pocty_jb"][j].get(b, 0)
                z = (o - Eb) / math.sqrt(Eb * (1 - pm))
                if best is None or z > best[3]:
                    best = (b, o, Eb, z)
            if best:
                b, o, Eb, z = best
                pr = pn(z)
                st = LIGHT if pr < 0.05 else ""
                cells.append(f"<td{st} style='text-align:center'><b style='font-size:1.1em'>{b:02d}</b><br>"
                             f"<span class='mono-num' style='{dim}'>{o}× / {Eb:.1f}×</span><br><span class='mono-num' style='{dim}'>p {pr:.3f}</span></td>")
            else:
                cells.append("<td style='text-align:center'>–</td>")
        trB.append(f"<tr><td class='mono-num'><b>{r['i']}. · {r['a']:02d}</b><br><span style='{dim}'>n = {n}</span></td>" + "".join(cells) + "</tr>")
    return f"""
    <div class="vysledek-nadpis" style="margin-top:1.3rem">Konkrétní čísla dalšího tahu před korekcí — čísla posledního {nazev} tahu</div>
    <p style="color:var(--text-dim); font-size:.8rem; margin:.2rem 0 .5rem;">Surové p-hodnoty <b>bez korekce</b> na mnohonásobné testování: pro každé číslo tahu se vybírají nejodlišnější čísla z 49 a pozic,
      takže „p &lt; 0,05“ (světle žlutě) vychází i u zcela férové loterie velmi často. Slouží jen jako orientační přehled konkrétních čísel; významnost po korekci je v tabulkách výše.</p>
    <div style="overflow-x:auto"><table><thead><tr><th>Pozice · číslo</th><th>Číslo v dalším tahu</th><th>Pozorováno</th><th>Očekáváno</th><th>Rozdíl</th><th>z</th>
      <th>p (před korekcí)</th><th>Směr</th></tr></thead><tbody>{''.join(trA)}</tbody></table></div>
    <div class="vysledek-nadpis" style="font-size:.9rem; margin:1rem 0 .3rem">Nejnadprůměrnější číslo na každé pozici dalšího tahu (před korekcí)</div>
    <div style="overflow-x:auto"><table><thead><tr><th>Pozice · číslo</th><th>1. číslo dalšího tahu</th><th>2.</th><th>3.</th><th>4.</th><th>5.</th><th>6.</th></tr></thead>
      <tbody>{''.join(trB)}</tbody></table></div>"""


# ---------------------------------------------------------------------
# PRAVIDLA PRO VÝBĚR ČÍSEL — walk-forward test na historii proti náhodě
# Pro každé pravidlo se v každém tahu t (jen z dat do tahu t) vybere 6 čísel a porovná se s tahem t+1.
# Pravděpodobnost každé šestice je při férové loterii stejná (1 : 13 983 816): očekávaná shoda 36/49.
# ---------------------------------------------------------------------
def sazeni_backtest(serazene, times=None, W=1000, warm=2000, seed=5150):
    N = len(serazene)
    sets = [set(d) for d in serazene]
    E = 36 / 49
    var = 6 * (6 / 49) * (43 / 49) * (43 / 48)
    P3 = sum(math.comb(6, x) * math.comb(43, 6 - x) for x in range(3, 7)) / math.comb(49, 6)
    pravidla = ["hot", "cold", "gap", "repeat", "trans", "random"]
    skupiny = ["vse", "odpoledne", "vecer"]
    st = {g: {r: {"n": 0, "sum": 0, "ge3": 0} for r in pravidla} for g in skupiny}
    cnt = [0] * 50
    last = [-1] * 50
    trans = [[0] * 50 for _ in range(50)]
    occ = [0] * 50
    rng = random.Random(seed)

    def skore_trans(zaklad):
        return {b: sum(trans[a][b] / occ[a] for a in zaklad if occ[a]) for b in range(1, 50)}

    def vyber(zaklad):
        poradi = sorted(range(1, 50), key=lambda c: (-cnt[c], c))
        sc = skore_trans(zaklad)
        return {
            "hot": sorted(poradi[:6]),
            "cold": sorted(poradi[-6:]),
            "gap": sorted(sorted(range(1, 50), key=lambda c: (last[c], c))[:6]),
            "repeat": sorted(zaklad),
            "trans": sorted(sorted(range(1, 50), key=lambda b: (-sc[b], b))[:6]),
            "random": sorted(rng.sample(range(1, 50), 6)),
        }

    for t in range(N):
        for c in serazene[t]:
            cnt[c] += 1
        if t >= W:
            for c in serazene[t - W]:
                cnt[c] -= 1
        if t > 0:
            for a in serazene[t - 1]:
                occ[a] += 1
                for b in serazene[t]:
                    trans[a][b] += 1
        for c in serazene[t]:
            last[c] = t
        if t >= max(warm, W) and t < N - 1:
            tp = vyber(serazene[t])
            nxt = sets[t + 1]
            slot = times[t] if times else None
            for r in pravidla:
                m = len(set(tp[r]) & nxt)
                for g in ("vse", slot):
                    if g in st:
                        st[g][r]["n"] += 1
                        st[g][r]["sum"] += m
                        if m >= 3:
                            st[g][r]["ge3"] += 1
    # tipy pro příští tah: pravidla závislá na tahu vycházejí z posledního tahu daného času
    tipy = {"vse": vyber(serazene[N - 1])}
    for g in ("odpoledne", "vecer"):
        idx = [i for i, t in enumerate(times) if t == g] if times else []
        if idx:
            tipy[g] = vyber(serazene[idx[-1]])
    radky_g = {}
    for g in skupiny:
        if g not in tipy:
            continue
        radky = []
        for r in pravidla:
            n = st[g][r]["n"]
            if n < 100:
                continue
            mean = st[g][r]["sum"] / n
            z = (mean - E) / math.sqrt(var / n)
            e3 = n * P3
            radky.append({"pravidlo": r, "n": n, "mean": mean, "z": z, "p": math.erfc(abs(z) / math.sqrt(2)),
                          "ge3": st[g][r]["ge3"], "e3": e3, "p3": poisson_p_hodnota_dvoustranna(st[g][r]["ge3"], e3),
                          "tipy": tipy[g][r]})
        bh = {x["nazev"]: x["p_upravena"] for x in benjamini_hochberg([(r["pravidlo"], r["p"]) for r in radky if r["pravidlo"] != "random"])}
        for r in radky:
            r["p_bh"] = bh.get(r["pravidlo"])
        radky_g[g] = radky
    return {"radky_g": radky_g, "E": E, "P3": P3, "W": W, "warm": warm, "tipy": tipy}


_SAZENI_GENERATOR_SABLONA = r"""<div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.6rem">Generátor kombinací s omezeními (vyhýbá se oblíbeným vzorům)</div>
<p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">
  Každá šestice má při férové loterii stejnou šanci (1 : 13 983 816) — omezení šanci na výhru <b>nezvyšují</b>. Mohou jen snížit pravděpodobnost, že se o případnou výhru podělíte s jinými, kteří sázejí
  „oblíbené“ vzory (data do 31, sekvence po sobě jdoucích čísel, čísla v jedné řadě). Je to předpoklad z literatury o loteriích, pro Maxu neověřený, a platí jen u her, kde se výhra dělí mezi vítěze.
  Volitelně můžete část čísel převzít z pravidel výše (to je jen vaše volba, šanci to nemění).
</p>
<div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin-bottom:.8rem;">
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Počet kombinací</label><input id="sz-k" type="number" min="1" max="30" value="5" class="prechod-select" style="width:80px"></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Max. čísel ≤ 31</label><input id="sz-31" type="number" min="0" max="6" value="3" class="prechod-select" style="width:80px"></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Max. po sobě jdoucích</label><input id="sz-run" type="number" min="1" max="6" value="2" class="prechod-select" style="width:80px"></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Max. z jedné desítky</label><input id="sz-dec" type="number" min="1" max="6" value="2" class="prechod-select" style="width:80px"></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Součet od – do</label>
    <input id="sz-smin" type="number" value="110" class="prechod-select" style="width:70px"> – <input id="sz-smax" type="number" value="190" class="prechod-select" style="width:70px"></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Převzít čísla z pravidla</label>
    <select id="sz-base" class="prechod-select"><option value="">— žádné —</option></select>
    <input id="sz-basen" type="number" min="0" max="6" value="2" class="prechod-select" style="width:60px" title="kolik čísel z pravidla převzít"></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Povinná čísla (navíc)</label><input id="sz-must" type="text" placeholder="např. 7, 23" class="prechod-select" style="width:110px"></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Vyloučená čísla</label><input id="sz-excl" type="text" placeholder="např. 13" class="prechod-select" style="width:110px"></div>
  <div><button type="button" id="sz-go" class="prechod-select">Vygenerovat</button></div>
</div>
<p id="sz-info" class="mono" style="font-size:.85rem; margin:0 0 .5rem;"></p>
<div id="sz-out" style="overflow-x:auto"></div>
<script>
(function () {
  const PICKS_BY = __PICKS__;
  let PICKS = PICKS_BY['__POCATEK__'] || {};
  const NAZVY = { hot: 'nejčastější čísla', cold: 'nejméně častá čísla', gap: 'nejdelší mezera', repeat: 'čísla posledního tahu', trans: 'následníci po číslech posledního tahu' };
  const $ = id => document.getElementById(id), pad = x => String(x).padStart(2, '0');
  function naplnPravidla() {
    const sel = $('sz-base'), hodn = sel.value; sel.innerHTML = '<option value="">— žádné —</option>';
    Object.keys(NAZVY).forEach(k => { if (PICKS[k]) { const o = document.createElement('option'); o.value = k; o.textContent = NAZVY[k] + ' (' + PICKS[k].map(pad).join(' ') + ')'; sel.appendChild(o); } });
    if (hodn) sel.value = hodn;
  }
  function zmenaZakladu() {
    const g = $('sz-zaklad').value; PICKS = PICKS_BY[g] || {};
    Object.keys(PICKS_BY).forEach(k => { const e = document.getElementById('sz-tab-' + k); if (e) e.style.display = (k === g) ? '' : 'none'; });
    naplnPravidla();
  }
  $('sz-zaklad').addEventListener('change', zmenaZakladu);
  naplnPravidla();
  const cisla = t => (t.match(/\d+/g) || []).map(Number).filter(x => x >= 1 && x <= 49);
  function ap4(c) { for (let i = 0; i < 6; i++) for (let j = i + 1; j < 6; j++) { const d = c[j] - c[i]; let n = 2, nx = c[j] + d; for (let k = j + 1; k < 6; k++) if (c[k] === nx) { n++; nx += d; } if (n >= 4) return true; } return false; }
  function ok(c, g) {
    if (c.filter(x => x <= 31).length > g.max31) return false;
    let run = 1, mr = 1; for (let i = 1; i < 6; i++) { if (c[i] === c[i - 1] + 1) { run++; if (run > mr) mr = run; } else run = 1; } if (mr > g.maxRun) return false;
    const dec = {}; let md = 0; c.forEach(x => { const d = Math.floor((x - 1) / 10); dec[d] = (dec[d] || 0) + 1; if (dec[d] > md) md = dec[d]; }); if (md > g.maxDec) return false;
    if (ap4(c)) return false;
    const s = c.reduce((a, b) => a + b, 0); return s >= g.smin && s <= g.smax;
  }
  function jedna(g, fix, pool) {
    for (let pokus = 0; pokus < 200000; pokus++) {
      const p = pool.slice(), c = fix.slice(); const potreba = 6 - c.length;
      for (let i = 0; i < potreba; i++) { const j = i + Math.floor(Math.random() * (p.length - i)); const t = p[i]; p[i] = p[j]; p[j] = t; c.push(p[i]); }
      c.sort((a, b) => a - b); if (ok(c, g)) return c;
    }
    return null;
  }
  $('sz-go').addEventListener('click', () => {
    const g = { max31: parseInt($('sz-31').value, 10), maxRun: parseInt($('sz-run').value, 10), maxDec: parseInt($('sz-dec').value, 10), smin: parseInt($('sz-smin').value, 10), smax: parseInt($('sz-smax').value, 10) };
    const K = Math.max(1, Math.min(30, parseInt($('sz-k').value, 10) || 5)), excl = new Set(cisla($('sz-excl').value));
    let fix = []; const base = $('sz-base').value, bn = Math.max(0, Math.min(6, parseInt($('sz-basen').value, 10) || 0));
    if (base && PICKS[base]) fix = fix.concat(PICKS[base].slice(0, bn));
    fix = Array.from(new Set(fix.concat(cisla($('sz-must').value)))).filter(c => !excl.has(c));
    if (fix.length > 6) fix = fix.slice(0, 6);
    const pool = []; for (let c = 1; c <= 49; c++) if (!excl.has(c) && fix.indexOf(c) < 0) pool.push(c);
    const out = [], videno = new Set(); let neslo = false;
    for (let k = 0; k < K; k++) { let c = null; for (let t = 0; t < 50 && !c; t++) { const x = jedna(g, fix, pool); if (x && !videno.has(x.join(','))) c = x; }
      if (!c) { neslo = true; break; } videno.add(c.join(',')); out.push(c); }
    $('sz-info').textContent = (fix.length ? 'Pevná čísla: ' + fix.map(pad).join(' · ') + ' · ' : '') + 'vygenerováno ' + out.length + ' z ' + K + (neslo ? ' (s těmito omezeními se víc nepodařilo najít — uvolněte je)' : '') + ' · šance každé šestice 1 : 13 983 816';
    let h = '<table><thead><tr><th>#</th><th>Kombinace</th><th>Součet</th><th>Čísel ≤ 31</th><th>Nejdelší řada po sobě</th></tr></thead><tbody>';
    out.forEach((c, i) => { let run = 1, mr = 1; for (let j = 1; j < 6; j++) { if (c[j] === c[j - 1] + 1) { run++; if (run > mr) mr = run; } else run = 1; }
      h += '<tr><td class="mono-num">' + (i + 1) + '</td><td class="mono-num"><b>' + c.map(x => fix.indexOf(x) >= 0 ? '<u>' + pad(x) + '</u>' : pad(x)).join(' · ') + '</b></td><td class="mono-num">' + c.reduce((a, b) => a + b, 0) + '</td><td class="mono-num">' + c.filter(x => x <= 31).length + '</td><td class="mono-num">' + mr + '</td></tr>'; });
    $('sz-out').innerHTML = h + '</tbody></table>' + (fix.length ? '<div style="font-size:.78em;opacity:.7;margin-top:.3rem">Podtržená čísla jsou pevně zadaná (z pravidla nebo povinná).</div>' : '');
  });
})();
</script>
"""


def _sazeni_html(bt, poslední_cisla):
    """Karta: walk-forward test pravidel pro výběr čísel proti náhodě (celkem / z posledního odpoledního / z posledního večerního tahu)
    + konkrétní čísla podle pravidel + generátor kombinací."""
    popis = {
        "hot": f"Nejčastější čísla v posledních {bt['W']} tazích",
        "cold": f"Nejméně častá čísla v posledních {bt['W']} tazích",
        "gap": "Čísla s nejdelší mezerou (nejdéle nepadlá)",
        "repeat": "Čísla vybraného posledního tahu (zopakování)",
        "trans": "Nejčastější následníci po číslech vybraného posledního tahu (historie přechodů)",
        "random": "Náhodný výběr",
    }
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    nazvy = {"vecer": "Poslední večerní tah", "odpoledne": "Poslední odpolední tah", "vse": "Vše dohromady"}
    vysvetleni = {
        "vecer": "Základem je poslední VEČERNÍ tah (poslední v datech); po něm následuje tah odpolední — v testu se hodnotí jen tahy, jejichž předchozí tah byl večerní.",
        "odpoledne": "Základem je poslední ODPOLEDNÍ tah; po něm následuje tah večerní — v testu se hodnotí jen tahy, jejichž předchozí tah byl odpolední.",
        "vse": "Bez rozdělení: v testu se hodnotí všechny tahy; pravidla „zopakování“ a „následníci“ vycházejí z posledního tahu v datech.",
    }
    poradi = [g for g in ("vecer", "odpoledne", "vse") if g in bt["radky_g"]]
    tabulky = []
    for g in poradi:
        tr = []
        for r in bt["radky_g"][g]:
            st = SIG if (r["p_bh"] is not None and r["p_bh"] < 0.05) else ""
            kontrola_txt = " <span style='font-size:.78em;opacity:.7'>(kontrola)</span>" if r["pravidlo"] == "random" else ""
            p_bh_txt = "–" if r["p_bh"] is None else f"{r['p_bh']:.3f}"
            tipy_txt = " · ".join("%02d" % c for c in r["tipy"])
            tr.append(
                f"<tr{st}><td>{popis[r['pravidlo']]}{kontrola_txt}</td>"
                f"<td class='mono-num'><b>{tipy_txt}</b></td>"
                f"<td class='mono-num'>{r['n']}</td><td class='mono-num'>{r['mean']:.4f}</td><td class='mono-num'>{r['z']:+.2f}</td>"
                f"<td class='mono-num'>{r['p']:.3f}</td><td class='mono-num'>{p_bh_txt}</td>"
                f"<td class='mono-num'>{r['ge3']} / {r['e3']:.1f} <span style='font-size:.78em;opacity:.7'>(p {r['p3']:.3f})</span></td></tr>")
        zaklad_cisla = ""
        if g in poslední_cisla:
            zaklad_cisla = " · čísla: <b>" + " · ".join("%02d" % c for c in poslední_cisla[g]) + "</b>"
        tabulky.append(
            f"<div id='sz-tab-{g}' style='{'' if g == poradi[0] else 'display:none'}'>"
            f"<p class='mono' style='font-size:.85rem; margin:.2rem 0 .5rem;'>{nazvy[g]}{zaklad_cisla}<br>"
            f"<span style='font-size:.85em;opacity:.75'>{vysvetleni[g]}</span></p>"
            "<div style='overflow-x:auto'><table><thead><tr><th>Pravidlo</th><th>Čísla podle pravidla (příští tah)</th><th>Testů</th><th>Průměrná shoda</th><th>z</th><th>p</th><th>p (BH)</th>"
            f"<th>Tahy se shodou ≥ 3: pozorováno / očekáváno</th></tr></thead><tbody>{''.join(tr)}</tbody></table></div></div>")
    moznosti = "".join(f"<option value='{g}'>{nazvy[g]}</option>" for g in poradi)
    picks = {g: {r["pravidlo"]: r["tipy"] for r in bt["radky_g"][g] if r["pravidlo"] != "random"} for g in poradi}
    gen = _SAZENI_GENERATOR_SABLONA.replace("__PICKS__", json.dumps(picks)).replace("__POCATEK__", poradi[0])
    return f"""
  <section class="card">
    <h2>Výběr čísel pro sázení — test pravidel na historii a generátor kombinací
      <span class="badge badge--warn">žádné pravidlo nezvyšuje šanci</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Každé pravidlo vybere 6 čísel jen z dat do daného tahu a porovná je s následujícím tahem (walk-forward, {bt['warm']} úvodních tahů vynecháno).
      Při férové loterii je očekávaná shoda 36/49 = {bt['E']:.4f} čísla na tah a každá šestice má stejnou pravděpodobnost 1 : 13 983 816, ať ji vybereme jakkoli.
      Pravidla „zopakování“ a „následníci“ vycházejí z <b>posledního tahu</b> — tady si můžete zvolit, jestli z posledního večerního, nebo posledního odpoledního
      (zvolená volba platí i pro generátor níže). P-hodnoty jsou BH přes 5 pravidel; náhodný výběr je kontrola správné kalibrace.
      „Čísla podle pravidla“ jsou konkrétní čísla, která by pravidlo vybralo pro příští tah — informativní, ne doporučení.
    </p>
    <div style="margin:0 0 .6rem;"><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Vycházet z</label>
      <select id="sz-zaklad" class="prechod-select">{moznosti}</select></div>
    {''.join(tabulky)}
    {gen}
  </section>
"""


# ---------------------------------------------------------------------
# STRUKTURA TAHU A SEKCE — přechody nezávislé na pořadí losování
# 2) Strukturální vlastnosti tahu (součet, rozpětí, počet lichých, počet nízkých, sousední čísla):
#    třídy s přesně spočítanými teoretickými pravděpodobnostmi, přechody tříd mezi po sobě jdoucími tahy,
#    test závislosti kalibrovaný simulací, a rozložení dalšího tahu po třídě posledního tahu vč. konkrétních čísel.
# 4) Sekce čísel (sedminy, desítky, …): rozložení čísel dalšího tahu po jednotlivých číslech posledního tahu.
# ---------------------------------------------------------------------
def _dp_pocty_souctu():
    maxs = sum(range(44, 50))
    dp = [[0] * (maxs + 1) for _ in range(7)]
    dp[0][0] = 1
    for v in range(1, 50):
        for k in range(5, -1, -1):
            for s in range(maxs - v, -1, -1):
                if dp[k][s]:
                    dp[k + 1][s + v] += dp[k][s]
    return dp[6]


def _kvantilove_tridy(pocty_hodnot, k=5):
    """pocty_hodnot: {hodnota: počet kombinací}. Vrátí (mapa hodnota→třída, pravděpodobnosti tříd, popisky)."""
    total = sum(pocty_hodnot.values())
    cum = 0.0
    mapa = {}
    for v in sorted(pocty_hodnot):
        pv = pocty_hodnot[v] / total
        mapa[v] = min(k - 1, int((cum + pv / 2) * k))
        cum += pv
    probs = [0.0] * k
    rozsah = [[None, None] for _ in range(k)]
    for v, c in mapa.items():
        probs[c] += pocty_hodnot[v] / total
        rozsah[c][0] = v if rozsah[c][0] is None else min(rozsah[c][0], v)
        rozsah[c][1] = v if rozsah[c][1] is None else max(rozsah[c][1], v)
    popisky = [f"{a}–{b}" for a, b in rozsah]
    return mapa, probs, popisky


def struktura_definice():
    C = math.comb
    tot = C(49, 6)
    dp = _dp_pocty_souctu()
    mapa_s, p_s, l_s = _kvantilove_tridy({s: c for s, c in enumerate(dp) if c})
    rozpeti = {r: (49 - r) * C(r - 1, 4) for r in range(5, 49)}
    mapa_r, p_r, l_r = _kvantilove_tridy(rozpeti)
    licha_p = [C(25, k) * C(24, 6 - k) / tot for k in range(7)]
    nizka_p = [C(24, k) * C(25, 6 - k) / tot for k in range(7)]
    mapa_pocet = {0: 0, 1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 4}

    def agreguj(pk):
        out = [0.0] * 5
        for k, pv in enumerate(pk):
            out[mapa_pocet[k]] += pv
        return out

    runs = {r: C(5, r - 1) * C(44, r) / tot for r in range(1, 7)}     # r = počet souvislých úseků; sousedních dvojic = 6 - r
    p_sous = [runs[6], runs[5], runs[4] + runs[3] + runs[2] + runs[1]]  # 0, 1, 2+ sousedních dvojic
    return {
        "soucet": {"nazev": "Součet tahu", "p": p_s, "popisky": l_s,
                   "trida": lambda d: mapa_s[sum(d)]},
        "rozpeti": {"nazev": "Rozpětí (největší − nejmenší)", "p": p_r, "popisky": l_r,
                    "trida": lambda d: mapa_r[d[-1] - d[0]]},
        "licha": {"nazev": "Počet lichých čísel", "p": agreguj(licha_p), "popisky": ["0–1", "2", "3", "4", "5–6"],
                  "trida": lambda d: mapa_pocet[sum(x % 2 for x in d)]},
        "nizka": {"nazev": "Počet nízkých čísel (1–24)", "p": agreguj(nizka_p), "popisky": ["0–1", "2", "3", "4", "5–6"],
                  "trida": lambda d: mapa_pocet[sum(1 for x in d if x <= 24)]},
        "sousedni": {"nazev": "Sousední čísla (dvojice po sobě)", "p": p_sous, "popisky": ["0", "1", "2+"],
                     "trida": lambda d: min(2, sum(1 for i in range(5) if d[i + 1] == d[i] + 1))},
    }


def struktura_analyza(serazene, cisla_tahu, pocet_simulaci=200, seed=7300):
    """cisla_tahu: {'odpolední': idx, 'večerní': idx} — indexy posledních tahů."""
    N = len(serazene)
    defs = struktura_definice()
    rng = random.Random(seed)
    out = {"vlastnosti": {}, "posledni": []}
    for fk, f in defs.items():
        k = len(f["p"])
        cl = [f["trida"](d) for d in serazene]
        T = [[0] * k for _ in range(k)]
        for t in range(N - 1):
            T[cl[t]][cl[t + 1]] += 1
        n = N - 1

        def chi(Tm, nn, f=f, k=k):
            return sum((Tm[a][b] - nn * f["p"][a] * f["p"][b]) ** 2 / (nn * f["p"][a] * f["p"][b]) for a in range(k) for b in range(k))

        chi_obs = chi(T, n)
        pop = list(range(k))
        sims = []
        for _ in range(pocet_simulaci):
            seq = rng.choices(pop, weights=f["p"], k=N)
            Ts = [[0] * k for _ in range(k)]
            for t in range(N - 1):
                Ts[seq[t]][seq[t + 1]] += 1
            sims.append(chi(Ts, n))
        p_hi = (1 + sum(1 for x in sims if x >= chi_obs)) / (len(sims) + 1)
        p_lo = (1 + sum(1 for x in sims if x <= chi_obs)) / (len(sims) + 1)
        p_glob = min(1.0, 2 * min(p_hi, p_lo))          # dvoustranně: příliš závislé i příliš „nezávislé“
        out["vlastnosti"][fk] = {"nazev": f["nazev"], "k": k, "p": f["p"], "popisky": f["popisky"], "T": T, "chi": chi_obs,
                                 "p_glob": p_glob, "sim_prumer": sum(sims) / len(sims)}
        for nazev, idx in cisla_tahu.items():
            a = cl[idx]
            nasl_idx = [t + 1 for t in range(N - 1) if cl[t] == a]
            na = len(nasl_idx)
            obs = [0] * k
            cnt = [0] * 50
            for t in nasl_idx:
                obs[cl[t]] += 1
                for c in serazene[t]:
                    cnt[c] += 1
            chi_r = sum((obs[b] - na * f["p"][b]) ** 2 / (na * f["p"][b]) for b in range(k))
            E = na * 6 / 49
            sd = math.sqrt(na * (6 / 49) * (43 / 49))
            zc = {c: (cnt[c] - E) / sd for c in range(1, 50)}
            poradi = sorted(range(1, 50), key=lambda c: -zc[c])

            def zaz(c, cnt=cnt, E=E, zc=zc):
                pr = math.erfc(abs(zc[c]) / math.sqrt(2))
                return (c, cnt[c], E, zc[c], pr, 1 - (1 - pr) ** 49)

            out["posledni"].append({
                "vlastnost": fk, "tah": nazev, "trida": a, "popisek": f["popisky"][a], "n": na,
                "obs": obs, "exp": [na * pv for pv in f["p"]], "chi": chi_r, "p": chi2_p_hodnota(chi_r, k - 1),
                "nad": [zaz(c) for c in poradi[:3]], "pod": [zaz(c) for c in poradi[::-1][:3]],
            })
    bh = {r["nazev"]: r["p_upravena"] for r in benjamini_hochberg([(f"{i}", r["p"]) for i, r in enumerate(out["posledni"])])}
    for i, r in enumerate(out["posledni"]):
        r["p_bh"] = bh[str(i)]
    return out


def sekce_analyza(serazene, cisla12, schemata):
    """schemata: {název: [(popisek, [čísla]), ...]}. Pro každé číslo posledního tahu rozložení čísel dalšího tahu po sekcích."""
    N = len(serazene)
    out = {}
    for sn, sekce in schemata.items():
        k = len(sekce)
        mapa = {}
        for si, (pop, cis) in enumerate(sekce):
            for c in cis:
                mapa[c] = si
        vel = [len(cis) for _, cis in sekce]
        ps = [v / 49 for v in vel]
        f = 43 / 48
        S = [[6 * ps[i] * ((1 if i == j else 0) - ps[j]) * f for j in range(k - 1)] for i in range(k - 1)]
        Sinv = _inverze_matice(S)
        radky = []
        for a in cisla12:
            nasl = [t + 1 for t in range(N - 1) if a in serazene[t]]
            n = len(nasl)
            o = [0] * k
            cnt = [0] * 50
            for t in nasl:
                for c in serazene[t]:
                    o[mapa[c]] += 1
                    cnt[c] += 1
            E = [n * 6 * ps[i] for i in range(k)]
            z = [(o[i] - E[i]) / math.sqrt(n * 6 * ps[i] * (1 - ps[i]) * f) for i in range(k)]
            d = [o[i] / n - 6 * ps[i] for i in range(k - 1)]
            t2 = n * sum(d[i] * Sinv[i][j] * d[j] for i in range(k - 1) for j in range(k - 1))
            smax = max(range(k), key=lambda i: abs(z[i]))
            Ec = n * 6 / 49
            sdc = math.sqrt(n * (6 / 49) * (43 / 49))
            cs = sorted(sekce[smax][1], key=lambda c: -abs(cnt[c] - Ec))[:3]
            radky.append({"a": a, "sekce_a": mapa[a], "n": n, "o": o, "E": E, "z": z, "chi": t2, "p": chi2_p_hodnota(t2, k - 1),
                          "smax": smax, "cisla": [(c, cnt[c], Ec, (cnt[c] - Ec) / sdc) for c in cs]})
        bh = {r["nazev"]: r["p_upravena"] for r in benjamini_hochberg([(str(r["a"]), r["p"]) for r in radky])}
        for r in radky:
            r["p_bh"] = bh[str(r["a"])]
        out[sn] = {"popisky": [p for p, _ in sekce], "radky": radky}
    return out


def _struktura_html(res, posledni, sekce_res, stitek, pocet_sim):
    dim = "font-size:.78em; opacity:.7"
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    LIGHT = " style='background:rgba(255,193,7,.18)'"
    defs = struktura_definice()
    # ---- globální test závislosti ----
    tr = []
    for fk, v in res["vlastnosti"].items():
        tridy = " · ".join(f"{pp} ({100 * pv:.0f} %)" for pp, pv in zip(v["popisky"], v["p"]))
        st = SIG if v["p_glob"] < 0.05 else ""
        tr.append(f"<tr{st}><td>{v['nazev']}</td><td style='font-size:.85em'>{tridy}</td><td class='mono-num'>{v['chi']:.1f}</td>"
                  f"<td class='mono-num'>{v['sim_prumer']:.1f}</td><td class='mono-num'>{v['p_glob']:.3f}</td></tr>")
    glob = ("<table><thead><tr><th>Vlastnost tahu</th><th>Třídy (teoretická pravděpodobnost)</th><th>χ² závislosti po sobě jdoucích tahů</th>"
            "<th>Průměr simulace férové loterie</th><th>p (dvoustranné, simulace)</th></tr></thead><tbody>" + "".join(tr) + "</tbody></table>")
    # ---- poslední tahy ----
    def hodnota(fk, d):
        return {"soucet": f"součet {sum(d)}", "rozpeti": f"rozpětí {d[-1] - d[0]}", "licha": f"{sum(x % 2 for x in d)} lichých",
                "nizka": f"{sum(1 for x in d if x <= 24)} nízkých", "sousedni": f"{sum(1 for i in range(5) if d[i + 1] == d[i] + 1)} sousedních dvojic"}[fk]
    bloky = []
    for nazev, d in posledni.items():
        tr = []
        for r in [x for x in res["posledni"] if x["tah"] == nazev]:
            f = defs[r["vlastnost"]]
            rozd = "<br>".join(f"<span style='{dim}'>{pp}:</span> {o}× <span style='{dim}'>(oček. {e:.0f}×)</span>"
                               for pp, o, e in zip(f["popisky"], r["obs"], r["exp"]))
            st = SIG if r["p_bh"] < 0.05 else (LIGHT if r["p"] < 0.05 else "")
            def radky_cisel(lst):
                return "<br>".join(f"<b>{c:02d}</b> {o}×/{E:.1f}× <span style='{dim}'>z {z:+.2f} · p {pr:.3f} · Šidák {ps:.2f}</span>"
                                   for c, o, E, z, pr, ps in lst)
            tr.append(f"<tr><td>{defs[r['vlastnost']]['nazev']}</td><td class='mono-num'><b>{hodnota(r['vlastnost'], d)}</b><br>"
                      f"<span style='{dim}'>třída {r['popisek']}</span></td><td class='mono-num'>{r['n']}</td><td style='font-size:.85em'>{rozd}</td>"
                      f"<td{st} class='mono-num'>χ² {r['chi']:.1f}<br>p {r['p']:.3f}<br><span style='{dim}'>BH {r['p_bh']:.3f}</span></td>"
                      f"<td style='font-size:.85em'>{radky_cisel(r['nad'])}</td><td style='font-size:.85em'>{radky_cisel(r['pod'])}</td></tr>")
        bloky.append(f"<div class='vysledek-nadpis' style='font-size:.95rem; margin:1rem 0 .3rem'>Poslední {nazev} tah: {' · '.join(f'{c:02d}' for c in d)}</div>"
                     "<div style='overflow-x:auto'><table><thead><tr><th>Vlastnost</th><th>Poslední tah</th><th>Historických případů (třída)</th>"
                     "<th>Třída dalšího tahu: pozorováno (očekáváno)</th><th>Rozložení dalšího tahu vs. teorie</th>"
                     "<th>Čísla dalšího tahu NAD očekáváním (před korekcí · Šidák přes 49)</th><th>Čísla dalšího tahu POD očekáváním</th></tr></thead>"
                     f"<tbody>{''.join(tr)}</tbody></table></div>")
    # ---- sekce ----
    sel = "".join(f"<option value='{i}'>{sn}</option>" for i, sn in enumerate(sekce_res))
    tabs = []
    for i, (sn, v) in enumerate(sekce_res.items()):
        hl = "".join(f"<th style='text-align:center'>{p}</th>" for p in v["popisky"])
        tr = []
        for r in v["radky"]:
            cells = []
            for z, o, E in zip(r["z"], r["o"], r["E"]):
                a = min(1.0, abs(z) / 3) * 0.7
                col = f"rgba(220,60,60,{a:.2f})" if z >= 0 else f"rgba(60,110,220,{a:.2f})"
                cells.append(f"<td style='text-align:center;background:{col}'><b>{z:+.1f}</b><br><span style='{dim}'>{o}/{E:.0f}</span></td>")
            st = SIG if r["p_bh"] < 0.05 else (LIGHT if r["p"] < 0.05 else "")
            nc = "<br>".join(f"<b>{c:02d}</b> {o}×/{E:.1f}× <span style='{dim}'>z {z:+.2f}</span>" for c, o, E, z in r["cisla"])
            tr.append(f"<tr><td class='mono-num'><b>{r['a']:02d}</b></td><td>{stitek[r['a']]}</td><td>{v['popisky'][r['sekce_a']]}</td><td class='mono-num'>{r['n']}</td>"
                      + "".join(cells) + f"<td{st} class='mono-num'>χ² {r['chi']:.1f}<br>p {r['p']:.3f}<br><span style='{dim}'>BH {r['p_bh']:.3f}</span></td>"
                      f"<td>{v['popisky'][r['smax']]}</td><td style='font-size:.85em'>{nc}</td></tr>")
        tabs.append(f"<div id='sk-tab-{i}' style='{'' if i == 0 else 'display:none'}'><div style='overflow-x:auto'><table><thead><tr><th>Číslo</th><th>Z tahu</th><th>Jeho sekce</th>"
                    f"<th>Případů</th>{hl}<th>Omnibus (χ²)</th><th>Nejodlišnější sekce</th><th>Čísla v ní (nejodlišnější)</th></tr></thead>"
                    f"<tbody>{''.join(tr)}</tbody></table></div></div>")
    return f"""
  <section class="card">
    <h2>Struktura tahu a sekce — přechody z posledních tahů nezávislé na pořadí čísel
      <span class="badge badge--good">{pocet_sim} simulací férové loterie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Tahy jsou v datech vždy seřazené vzestupně (pořadí losování se nedochovalo), proto se tu nepoužívají pozice čísel, ale veličiny, které na pořadí nezávisejí:
      <b>struktura tahu</b> (součet, rozpětí, počet lichých a nízkých čísel, sousední čísla) a <b>sekce čísel</b> (sedminy, desítky, …).
      Třídy mají přesně spočítané teoretické pravděpodobnosti. Čistě popisné — losování nemá paměť.
    </p>
    <div class="vysledek-nadpis" style="font-size:1.05rem">Struktura tahu</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">Globální test: jestli třída tahu souvisí s třídou následujícího tahu (χ² přes přechodovou tabulku, kalibrace simulací férové loterie).</p>
    <div style="overflow-x:auto">{glob}</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.8rem 0 .2rem;">Pro poslední odpolední a poslední večerní tah: třída jeho vlastností, rozložení tříd a konkrétních čísel v následujícím tahu
      v historických případech stejné třídy proti teorii (χ², BH přes 10 testů; p u čísel je před korekcí a po Šidákově korekci přes 49 čísel).</p>
    {''.join(bloky)}
    <div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.8rem">Sekce čísel</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">Pro každé z čísel posledního odpoledního a večerního tahu: z tahů, které po něm následovaly, kolik čísel padlo do které sekce proti očekávání
      (z a pozorováno/očekáváno v buňce; barevně), omnibus χ² (kovariance bez vracení, BH přes 12 čísel) a konkrétní čísla v nejodlišnější sekci.</p>
    <div style="margin:0 0 .6rem;"><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Schéma sekcí</label>
      <select id="sk-sel" class="prechod-select">{sel}</select></div>
    {''.join(tabs)}
    <script>
      document.getElementById('sk-sel').addEventListener('change', function() {{
        var v = this.value; document.querySelectorAll("[id^='sk-tab-']").forEach(function(e) {{ e.style.display = (e.id === 'sk-tab-' + v) ? '' : 'none'; }});
      }});
    </script>
  </section>
"""


# ---------------------------------------------------------------------
# SOUSEDNÍ ČÍSLA V ČASE — jestli čísla po sobě (11, 12, …) v poslední době přibývají
# ---------------------------------------------------------------------
def _teorie_sousedni():
    C = math.comb
    tot = C(49, 6)
    pk = {6 - r: C(5, r - 1) * C(44, r) / tot for r in range(1, 7)}        # počet sousedních dvojic v tahu
    mean = sum(k * p for k, p in pk.items())
    var = sum((k - mean) ** 2 * p for k, p in pk.items())
    # tah s trojicí po sobě: doplněk = podmnožiny bez tří po sobě jdoucích (DP přes 49 pozic)
    dp = [[0] * 3 for _ in range(7)]
    dp[0][0] = 1
    for _ in range(49):
        nd = [[0] * 3 for _ in range(7)]
        for k in range(7):
            for r in range(3):
                v = dp[k][r]
                if not v:
                    continue
                nd[k][0] += v
                if k < 6 and r < 2:
                    nd[k + 1][r + 1] += v
        dp = nd
    p_tri = 1 - sum(dp[6]) / tot
    return {"pk": pk, "mean": mean, "var": var, "p_any": 1 - pk[0], "p_tri": p_tri}


def sousedni_cas(serazene, dates, okna, B=100):
    N = len(serazene)
    T = _teorie_sousedni()
    adj = [sum(1 for i in range(5) if d[i + 1] == d[i] + 1) for d in serazene]
    anya = [1 if a > 0 else 0 for a in adj]
    tri = [1 if any(d[i + 2] == d[i] + 2 for i in range(4)) else 0 for d in serazene]
    p_any, p_tri = T["p_any"], T["p_tri"]
    pn = lambda z: math.erfc(abs(z) / math.sqrt(2))
    radky = []
    for W in okna:
        if W < 30 or W > N:
            continue
        a, ad, tr = sum(anya[-W:]), sum(adj[-W:]), sum(tri[-W:])
        z1 = (a / W - p_any) / math.sqrt(p_any * (1 - p_any) / W)
        z2 = (ad / W - T["mean"]) / math.sqrt(T["var"] / W)
        z3 = (tr / W - p_tri) / math.sqrt(p_tri * (1 - p_tri) / W)
        dist = [sum(1 for x in adj[-W:] if (x == k if k < 3 else x >= 3)) for k in range(4)]
        radky.append({"W": W, "share": a / W, "z_share": z1, "p_share": pn(z1), "mean": ad / W, "z_mean": z2, "p_mean": pn(z2),
                      "tri": tr / W, "z_tri": z3, "p_tri": pn(z3), "dist": dist})
    for kl, nm in (("p_share", "bh_share"), ("p_mean", "bh_mean")):
        bh = {r["nazev"]: r["p_upravena"] for r in benjamini_hochberg([(str(r["W"]), r[kl]) for r in radky])}
        for r in radky:
            r[nm] = bh[str(r["W"])]
    exp_dist = [T["pk"][0], T["pk"][1], T["pk"][2], sum(T["pk"][k] for k in range(3, 6))]
    # bloky po B tazích (od nejnovějšího zpět)
    nb = N // B
    start = N - nb * B
    bl = [sum(anya[start + b * B: start + (b + 1) * B]) / B for b in range(nb)]
    zb = [(x - p_any) / math.sqrt(p_any * (1 - p_any) / B) for x in bl]
    chi = sum(z * z for z in zb)
    mk_all = mann_kendall_test(bl)
    mk_20 = mann_kendall_test(bl[-20:]) if nb >= 20 else None
    # roky
    roky = sorted({d[:4] for d in dates})
    ry = []
    for y in roky[-12:]:
        idx = [t for t, d in enumerate(dates) if d.startswith(y)]
        n = len(idx)
        k = sum(anya[t] for t in idx)
        ry.append((y, n, k / n, (k / n - p_any) / math.sqrt(p_any * (1 - p_any) / n)))
    return {"T": T, "okna": radky, "exp_dist": exp_dist, "B": B, "nb": nb, "start": start, "bloky": bl, "zb": zb, "chi": chi,
            "p_chi": chi2_p_hodnota(chi, nb), "mk_all": mk_all, "mk_20": mk_20, "roky": ry, "celkem_share": sum(anya) / N, "celkem_mean": sum(adj) / N}


def _sousedni_html(r, widget_js):
    dim = "font-size:.78em; opacity:.7"
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    LIGHT = " style='background:rgba(255,193,7,.18)'"
    T = r["T"]
    tr = []
    for x in r["okna"]:
        s1 = SIG if x["bh_share"] < 0.05 else (LIGHT if x["p_share"] < 0.05 else "")
        s2 = SIG if x["bh_mean"] < 0.05 else (LIGHT if x["p_mean"] < 0.05 else "")
        tr.append(f"<tr><td class='mono-num'><b>{x['W']}</b></td>"
                  f"<td{s1} class='mono-num'>{100 * x['share']:.1f} %<br><span style='{dim}'>z {x['z_share']:+.2f} · p {x['p_share']:.3f} · BH {x['bh_share']:.3f}</span></td>"
                  f"<td{s2} class='mono-num'>{x['mean']:.3f}<br><span style='{dim}'>z {x['z_mean']:+.2f} · p {x['p_mean']:.3f} · BH {x['bh_mean']:.3f}</span></td>"
                  f"<td class='mono-num'>{100 * x['tri']:.1f} %<br><span style='{dim}'>z {x['z_tri']:+.2f} · p {x['p_tri']:.3f}</span></td></tr>")
    okna_tab = ("<table><thead><tr><th>Posledních N tahů</th><th>Tahy s aspoň 1 sousední dvojicí (teorie " + f"{100 * T['p_any']:.1f} %)</th>"
                f"<th>Průměr sousedních dvojic na tah (teorie {T['mean']:.3f})</th><th>Tahy se 3 čísly po sobě (teorie {100 * T['p_tri']:.1f} %)</th></tr></thead>"
                f"<tbody>{''.join(tr)}</tbody></table>")
    # rozdělení 0 / 1 / 2 / 3+ dvojic
    sel = [x for x in r["okna"] if x["W"] in (100, 300, 1000)]
    hl = "".join(f"<th>{x['W']} tahů</th>" for x in sel)
    nazvy = ["0 dvojic", "1 dvojice", "2 dvojice", "3 a více"]
    rd = []
    for k in range(4):
        cells = "".join(f"<td class='mono-num'>{x['dist'][k]} <span style='{dim}'>(oček. {x['W'] * r['exp_dist'][k]:.1f})</span></td>" for x in sel)
        rd.append(f"<tr><td>{nazvy[k]}</td><td class='mono-num'>{100 * r['exp_dist'][k]:.1f} %</td>{cells}</tr>")
    dist_tab = f"<table><thead><tr><th>Počet sousedních dvojic v tahu</th><th>Teorie</th>{hl}</tr></thead><tbody>{''.join(rd)}</tbody></table>"
    # pruh bloků
    cells = []
    for b, (x, z) in enumerate(zip(r["bloky"], r["zb"])):
        a = min(1.0, abs(z) / 3) * 0.85
        col = f"rgba(220,60,60,{a:.2f})" if z >= 0 else f"rgba(60,110,220,{a:.2f})"
        lo = r["start"] + b * r["B"] + 1
        cells.append(f"<span title='blok {b + 1}: tahy {lo}–{lo + r['B'] - 1}, {100 * x:.0f} % tahů se sousední dvojicí, z {z:+.2f}' "
                     f"style='display:inline-block;width:12px;height:20px;margin-right:1px;background:{col};border:1px solid rgba(127,127,127,.25)'></span>")
    mk20 = f" · posledních 20 bloků: τ = {r['mk_20']['tau']:+.2f}, p = {r['mk_20']['p']:.3f}" if r["mk_20"] else ""
    roky_tab = ("<table><thead><tr><th>Rok</th>" + "".join(f"<th>{y}</th>" for y, _, _, _ in r["roky"]) + "</tr></thead><tbody><tr><td>Tahy se sousední dvojicí</td>"
                + "".join(f"<td class='mono-num'>{100 * s:.1f} %<br><span style='{dim}'>z {z:+.2f}</span></td>" for _, _, s, z in r["roky"]) + "</tr></tbody></table>")
    return f"""
  <section class="card">
    <h2>Sousední čísla v čase — přibývají čísla po sobě (11, 12, …)?
      <span class="badge badge--good">okna, bloky, trend, roky</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Při férové loterii je v {100 * T['p_any']:.1f} % tahů aspoň jedna dvojice čísel po sobě (průměrně {T['mean']:.3f} dvojice na tah; trojice po sobě v {100 * T['p_tri']:.1f} % tahů).
      Celá historie: {100 * r['celkem_share']:.1f} % tahů, průměr {r['celkem_mean']:.3f}. Tabulka srovnává poslední okna s teorií (z a p; BH přes {len(r['okna'])} oken),
      dále rozdělení počtu dvojic, vývoj po blocích po {r['B']} tazích (barevný pruh od nejstaršího po nejnovější) a kalendářní roky.
      Pravděpodobnost sousední dvojice v příštím tahu je pořád {100 * T['p_any']:.1f} % — nezávisle na posledních tazích. Čistě popisné.
    </p>
    <div style="overflow-x:auto">{okna_tab}</div>
    <div class="vysledek-nadpis" style="font-size:.95rem; margin:1rem 0 .3rem">Rozdělení počtu sousedních dvojic v tahu</div>
    <div style="overflow-x:auto">{dist_tab}</div>
    <div class="vysledek-nadpis" style="font-size:.95rem; margin:1rem 0 .3rem">Vývoj po blocích ({r['nb']} bloků po {r['B']} tazích)</div>
    <div style="white-space:nowrap; overflow-x:auto">{''.join(cells)}</div>
    <p class="mono" style="font-size:.85rem; margin:.4rem 0 0;">Mann-Kendall trend: celá historie τ = {r['mk_all']['tau']:+.3f}, p = {r['mk_all']['p']:.3f}{mk20} · χ² bloků vs. teorie p = {r['p_chi']:.3f}</p>
    <div class="vysledek-nadpis" style="font-size:.95rem; margin:1rem 0 .3rem">Podle kalendářních let (posledních 12)</div>
    <div style="overflow-x:auto">{roky_tab}</div>
    {widget_js}
  </section>
"""



_SOUSEDNI_WIDGET_SABLONA = r"""<div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.6rem">Interaktivně: vlastnost tahu, počet posledních tahů a velikost bloku</div>
<div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin:.5rem 0 .8rem;">
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Vlastnost tahu</label>
    <select id="so-f" class="prechod-select">
      <option value="adj">počet sousedních dvojic</option><option value="any">tah s aspoň 1 sousední dvojicí</option>
      <option value="tri">tah se 3 čísly po sobě</option><option value="odd">počet lichých čísel</option><option value="low">počet nízkých čísel (1–24)</option></select></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Posledních N tahů</label>
    <input id="so-n" type="number" min="30" step="50" value="100" class="prechod-select" style="width:100px">
    <div style="margin-top:.35rem; display:flex; gap:.3rem; flex-wrap:wrap;">
      <button type="button" class="prechod-select so-n-q" data-n="50">50</button><button type="button" class="prechod-select so-n-q" data-n="100">100</button>
      <button type="button" class="prechod-select so-n-q" data-n="300">300</button><button type="button" class="prechod-select so-n-q" data-n="1000">1000</button>
      <button type="button" class="prechod-select so-n-q" data-n="3000">3000</button></div></div>
  <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Velikost bloku</label>
    <input id="so-b" type="number" min="30" max="3000" step="50" value="100" class="prechod-select" style="width:100px"></div>
</div>
<p id="so-info" class="mono" style="font-size:.85rem; margin:0 0 .5rem;"></p>
<div id="so-win" style="overflow-x:auto"></div>
<div id="so-dist" style="overflow-x:auto; margin-top:.8rem"></div>
<div id="so-blok" style="margin-top:.8rem"></div>
<script>
(function () {
  const D = window.MAXA_DRAWS || [], NN = D.length, $ = id => document.getElementById(id);
  function comb(n, k) { if (k < 0 || k > n) return 0; let r = 1; for (let j = 1; j <= k; j++) r = r * (n - k + j) / j; return r; }
  const TOT = comb(49, 6);
  function lgam(x) { const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, t = x + 5.5; t -= (x + 0.5) * Math.log(t); let s = 1.000000000190015; for (let j = 0; j < 6; j++) s += c[j] / ++y; return -t + Math.log(2.5066282746310005 * s / x); }
  function gammq(a, x) { if (x <= 0) return 1;
    if (x < a + 1) { let ap = a, sum = 1 / a, del = sum; for (let n = 0; n < 500; n++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-14) break; } return 1 - sum * Math.exp(-x + a * Math.log(x) - lgam(a)); }
    let b = x + 1 - a, c = 1 / 1e-300, d = 1 / b, h = d;
    for (let i = 1; i < 500; i++) { const an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300; c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300; d = 1 / d; const del = d * c; h *= del; if (Math.abs(del - 1) < 1e-14) break; }
    return Math.exp(-x + a * Math.log(x) - lgam(a)) * h; }
  const chi2p = (x, df) => gammq(df / 2, x / 2), p2 = z => gammq(0.5, z * z / 2);
  // teorie
  const adjP = []; for (let k = 0; k <= 5; k++) adjP.push(comb(5, 6 - k - 1) * comb(44, 6 - k) / TOT);
  let dp = []; for (let k = 0; k <= 6; k++) dp.push([0, 0, 0]); dp[0][0] = 1;
  for (let i = 0; i < 49; i++) { const nd = []; for (let k = 0; k <= 6; k++) nd.push([0, 0, 0]);
    for (let k = 0; k <= 6; k++) for (let r = 0; r < 3; r++) { const v = dp[k][r]; if (!v) continue; nd[k][0] += v; if (k < 6 && r < 2) nd[k + 1][r + 1] += v; } dp = nd; }
  const pTri = 1 - (dp[6][0] + dp[6][1] + dp[6][2]) / TOT, pAny = 1 - adjP[0];
  const oddP = [], lowP = []; for (let k = 0; k <= 6; k++) { oddP.push(comb(25, k) * comb(24, 6 - k) / TOT); lowP.push(comb(24, k) * comb(25, 6 - k) / TOT); }
  const adj = d => { let s = 0; for (let i = 0; i < 5; i++) if (d[i + 1] === d[i] + 1) s++; return s; };
  const F = {
    adj: { nazev: 'počet sousedních dvojic', f: adj, dist: adjP, lbl: v => String(v) },
    any: { nazev: 'tah s aspoň 1 sousední dvojicí', f: d => adj(d) > 0 ? 1 : 0, dist: [1 - pAny, pAny], lbl: v => v ? 'ano' : 'ne' },
    tri: { nazev: 'tah se 3 čísly po sobě', f: d => { for (let i = 0; i < 4; i++) if (d[i + 2] === d[i] + 2) return 1; return 0; }, dist: [1 - pTri, pTri], lbl: v => v ? 'ano' : 'ne' },
    odd: { nazev: 'počet lichých čísel', f: d => d.filter(x => x % 2).length, dist: oddP, lbl: v => String(v) },
    low: { nazev: 'počet nízkých čísel (1–24)', f: d => d.filter(x => x <= 24).length, dist: lowP, lbl: v => String(v) },
  };
  Object.values(F).forEach(o => { o.mean = o.dist.reduce((a, p, k) => a + k * p, 0); o.var = o.dist.reduce((a, p, k) => a + p * (k - o.mean) * (k - o.mean), 0); o.vals = D.map(o.f); });
  function mk(x) { const n = x.length; let S = 0; for (let i = 0; i < n - 1; i++) for (let j = i + 1; j < n; j++) S += Math.sign(x[j] - x[i]);
    const cnt = {}; x.forEach(v => { cnt[v] = (cnt[v] || 0) + 1; }); let tie = 0; Object.values(cnt).forEach(t => { tie += t * (t - 1) * (2 * t + 5); });
    const v = (n * (n - 1) * (2 * n + 5) - tie) / 18, z = S === 0 ? 0 : (S - Math.sign(S)) / Math.sqrt(v); return { tau: S / (n * (n - 1) / 2), p: p2(z) }; }
  const f2 = x => (x >= 0 ? '+' : '') + x.toFixed(2), dim = 'font-size:.78em;opacity:.7';
  function render() {
    const o = F[$('so-f').value]; let W = parseInt($('so-n').value, 10) || 100; W = Math.max(30, Math.min(NN, W)); let B = parseInt($('so-b').value, 10) || 100; B = Math.max(30, Math.min(Math.floor(NN / 3), B));
    const win = o.vals.slice(NN - W), mw = win.reduce((a, b) => a + b, 0) / W, mAll = o.vals.reduce((a, b) => a + b, 0) / NN, z = (mw - o.mean) / Math.sqrt(o.var / W);
    $('so-info').textContent = 'Vlastnost: ' + o.nazev + ' · teorie: průměr ' + o.mean.toFixed(3) + ' · celá historie ' + mAll.toFixed(3) + ' · posledních ' + W + ' tahů ' + mw.toFixed(3) + ' (z ' + f2(z) + ', p ' + p2(z).toFixed(3) + ')' +
      (o.dist.length === 2 ? ' · pravděpodobnost v příštím tahu při férové loterii: ' + (100 * o.dist[1]).toFixed(1) + ' % (nezávisle na posledních tazích)' : ' · pravděpodobnosti v příštím tahu jsou při férové loterii stejné jako v teorii (nezávislé na posledních tazích)');
    $('so-win').innerHTML = '<table><thead><tr><th>Hodnota</th><th>Teorie</th><th>Pozorováno v posledních ' + W + ' tazích</th><th>Očekáváno</th><th>z</th></tr></thead><tbody>' +
      o.dist.map((p, v) => { if (p < 1e-5) return ''; const c = win.filter(x => x === v).length, E = W * p, zz = (c - E) / Math.sqrt(E * (1 - p)); return '<tr><td class="mono-num">' + o.lbl(v) + '</td><td class="mono-num">' + (100 * p).toFixed(1) + ' %</td><td class="mono-num">' + c + '</td><td class="mono-num">' + E.toFixed(1) + '</td><td class="mono-num">' + f2(zz) + '</td></tr>'; }).join('') + '</tbody></table>';
    $('so-dist').innerHTML = '';
    const nb = Math.floor(NN / B), start = NN - nb * B, bl = [], zb = []; for (let b = 0; b < nb; b++) { let s = 0; for (let t = start + b * B; t < start + (b + 1) * B; t++) s += o.vals[t]; bl.push(s / B); zb.push((s / B - o.mean) / Math.sqrt(o.var / B)); }
    const chi = zb.reduce((a, b) => a + b * b, 0), m = mk(bl), m20 = nb >= 20 ? mk(bl.slice(-20)) : null;
    const strip = zb.map((zz, b) => { const a = Math.min(1, Math.abs(zz) / 3) * 0.85, col = zz >= 0 ? 'rgba(220,60,60,' + a.toFixed(2) + ')' : 'rgba(60,110,220,' + a.toFixed(2) + ')', lo = start + b * B + 1;
      return '<span title="blok ' + (b + 1) + ': tahy ' + lo + '–' + (lo + B - 1) + ', průměr ' + bl[b].toFixed(3) + ', z ' + f2(zz) + '" style="display:inline-block;width:12px;height:20px;margin-right:1px;background:' + col + ';border:1px solid rgba(127,127,127,.25)"></span>'; }).join('');
    $('so-blok').innerHTML = '<div class="vysledek-nadpis" style="font-size:.9rem; margin:0 0 .3rem">Vývoj po blocích (' + nb + ' bloků po ' + B + ' tazích, od nejstaršího po nejnovější)</div><div style="white-space:nowrap;overflow-x:auto">' + strip + '</div>' +
      '<p class="mono" style="font-size:.85rem;margin:.4rem 0 0">Mann-Kendall: celá historie τ = ' + f2(m.tau) + ', p = ' + m.p.toFixed(3) + (m20 ? ' · posledních 20 bloků τ = ' + f2(m20.tau) + ', p = ' + m20.p.toFixed(3) : '') + ' · χ² bloků vs. teorie p = ' + chi2p(chi, nb).toFixed(3) + '</p>';
  }
  document.querySelectorAll('.so-n-q').forEach(b => b.addEventListener('click', () => { $('so-n').value = b.getAttribute('data-n'); render(); }));
  ['so-f', 'so-n', 'so-b'].forEach(id => $(id).addEventListener('change', render));
  render();
})();
</script>
"""


def _pridej_navigaci(html):
    """Do hotového HTML reportu doplní obsah (viditelný nahoře i plovoucí tlačítko ☰ s vyhledáváním) s odkazy na všechny karty.
    Funkce je idempotentní: předchozí navigaci odstraní a vytvoří znovu (volá se po 1. i 2. fázi zápisu reportu)."""
    import re as _re
    import html as _html
    html = _re.sub(r"<!--NAV-TOC-START-->.*?<!--NAV-TOC-END-->", "", html, flags=_re.S)
    html = _re.sub(r"<!--NAV-START-->.*?<!--NAV-END-->", "", html, flags=_re.S)
    polozky = []            # (id, titulek)
    vystup, pos = [], 0
    n = max([int(x) for x in _re.findall(r'id="kar-(\d+)"', html)] + [0])      # nová id navazují na už přidělená
    for m in _re.finditer(r'<section class="card"([^>]*)>', html):
        if m.start() < pos:
            continue
        konec = html.find("</section>", m.end())
        if konec < 0:
            continue
        seg = html[m.end():konec]
        mh = _re.search(r"<h2[^>]*>(.*?)</h2>", seg, flags=_re.S)
        if not mh:
            continue
        titulek = _re.sub(r'<span class="badge[^"]*">.*?</span>', "", mh.group(1), flags=_re.S)
        titulek = _html.unescape(_re.sub(r"<[^>]+>", " ", titulek))
        titulek = _re.sub(r"\s+", " ", titulek).strip()
        if not titulek:
            continue
        attrs = m.group(1)
        mid = _re.search(r'\sid="([^"]+)"', attrs)
        if mid:
            kid = mid.group(1)
            vystup.append(html[pos:m.end()])
        else:
            n += 1
            kid = f"kar-{n}"
            vystup.append(html[pos:m.start()] + f'<section class="card" id="{kid}"{attrs}>')
        pos = m.end()
        polozky.append((kid, titulek))
    vystup.append(html[pos:])
    html = "".join(vystup)
    if not polozky:
        return html
    seznam = "".join(f'<a href="#{kid}" data-t="{_html.escape(t, quote=True)}"><span class="nav-c">{i + 1}.</span> {_html.escape(t)}</a>'
                     for i, (kid, t) in enumerate(polozky))
    toc = ('<!--NAV-TOC-START--><section class="card" id="obsah-reportu"><h2>Obsah reportu <span class="badge badge--good">'
           f'{len(polozky)} sekcí</span></h2><div class="nav-toc-seznam">{seznam}</div></section><!--NAV-TOC-END-->')
    plovouci = """<!--NAV-START-->
<style>
.card { scroll-margin-top: 3.6rem; }
#nav-btn { position: fixed; top: .7rem; right: .7rem; z-index: 1001; cursor: pointer; padding: .45rem .8rem; border-radius: 8px;
  border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font-size: .85rem; box-shadow: 0 2px 10px rgba(0,0,0,.4); }
#nav-panel { position: fixed; top: 3.3rem; right: .7rem; width: min(480px, 92vw); max-height: 78vh; overflow: auto; z-index: 1000; display: none;
  background: var(--panel); border: 1px solid var(--panel-border); border-radius: 10px; padding: .8rem; box-shadow: 0 10px 34px rgba(0,0,0,.55); }
#nav-hledat { width: 100%; padding: .45rem .6rem; margin-bottom: .5rem; border-radius: 6px; border: 1px solid var(--panel-border);
  background: var(--bg); color: var(--text); font-size: .85rem; }
.nav-toc-seznam a, #nav-seznam a { display: block; padding: .28rem .45rem; color: var(--text); text-decoration: none; border-radius: 6px; font-size: .85rem; line-height: 1.35; }
.nav-toc-seznam a:hover, #nav-seznam a:hover, #nav-seznam a.aktivni { background: rgba(255,193,7,.16); }
.nav-toc-seznam { columns: 2 380px; column-gap: 1.5rem; }
.nav-toc-seznam a { break-inside: avoid; }
.nav-c { color: var(--text-dim); font-family: 'IBM Plex Mono', monospace; font-size: .78em; }
#nav-nahoru { position: fixed; bottom: 1rem; right: 1rem; z-index: 1000; cursor: pointer; width: 2.6rem; height: 2.6rem; border-radius: 50%;
  border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font-size: 1.1rem; box-shadow: 0 2px 10px rgba(0,0,0,.4); display: none; }
</style>
<button id="nav-btn" type="button" title="Obsah reportu (klávesa M)">☰ Obsah (__POCET__)</button>
<div id="nav-panel"><input id="nav-hledat" type="search" placeholder="Hledat v obsahu… (např. přechody, mezery, sázení)"><div id="nav-seznam">__SEZNAM__</div></div>
<button id="nav-nahoru" type="button" title="Nahoru">↑</button>
<script>
(function () {
  var btn = document.getElementById('nav-btn'), panel = document.getElementById('nav-panel'), hled = document.getElementById('nav-hledat'), nahoru = document.getElementById('nav-nahoru');
  var odkazy = Array.prototype.slice.call(document.querySelectorAll('#nav-seznam a'));
  function norm(s) { return s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase(); }
  function otevri(v) { panel.style.display = v ? 'block' : 'none'; if (v) { hled.focus(); } }
  btn.addEventListener('click', function () { otevri(panel.style.display !== 'block'); });
  nahoru.addEventListener('click', function () { window.scrollTo({ top: 0, behavior: 'smooth' }); });
  hled.addEventListener('input', function () { var q = norm(hled.value.trim()); odkazy.forEach(function (a) { a.style.display = (!q || norm(a.getAttribute('data-t')).indexOf(q) >= 0) ? '' : 'none'; }); });
  odkazy.forEach(function (a) { a.addEventListener('click', function () { otevri(false); }); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') otevri(false);
    if ((e.key === 'm' || e.key === 'M') && !/input|textarea|select/i.test((document.activeElement || {}).tagName || '')) otevri(panel.style.display !== 'block');
  });
  window.addEventListener('scroll', function () { nahoru.style.display = window.scrollY > 600 ? 'block' : 'none'; });
  if ('IntersectionObserver' in window) {
    var mapa = {}; odkazy.forEach(function (a) { mapa[a.getAttribute('href').slice(1)] = a; });
    var io = new IntersectionObserver(function (zaznamy) { zaznamy.forEach(function (z) { if (z.isIntersecting && mapa[z.target.id]) {
      odkazy.forEach(function (a) { a.classList.remove('aktivni'); }); mapa[z.target.id].classList.add('aktivni'); } }); }, { rootMargin: '-10% 0px -80% 0px' });
    Object.keys(mapa).forEach(function (id) { var e = document.getElementById(id); if (e) io.observe(e); });
  }
})();
</script>
<!--NAV-END-->""".replace("__POCET__", str(len(polozky))).replace("__SEZNAM__", seznam)
    if "</header>" in html:
        html = html.replace("</header>", "</header>" + toc, 1)
    else:
        html = html.replace('<div class="wrap">', '<div class="wrap">' + toc, 1)
    return html.replace("</body>", plovouci + "</body>", 1)


# ---------------------------------------------------------------------
# SOUHRN KONKRÉTNÍCH ČÍSEL NAPŘÍČ ANALÝZAMI (hlasování)
# Každá analýza „hlasuje“ nejvýše 6 konkrétními čísly podle vlastního pravidla; sečtou se hlasy.
# Čistě popisné: analýzy sdílejí stejnou historii, takže nejde o nezávislé důkazy a šanci na výhru to nemění.
# ---------------------------------------------------------------------
def _prechodove_skore(draws_chain, pary, zdroj):
    """Součet z-skóre přechodů a -> b přes čísla a ze 'zdroj' (a v tahu u, b v tahu v; pary = [(u, v), ...])."""
    occ = [0] * 50
    cnt = [[0] * 50 for _ in range(50)]
    for u, v in pary:
        du, dv = draws_chain[u], draws_chain[v]
        for a in du:
            occ[a] += 1
            ca = cnt[a]
            for b in dv:
                ca[b] += 1
    skore = {}
    for b in range(1, 50):
        s = 0.0
        for a in zdroj:
            if occ[a] > 20:
                E = occ[a] * 6 / 49
                s += (cnt[a][b] - E) / math.sqrt(E * (43 / 49))
        skore[b] = s
    return skore


def _top_podle_skore(skore, k=6):
    return [c for c, _ in sorted(skore.items(), key=lambda x: (-x[1], x[0]))[:k]]


def hlasovani_agreguj(hlasy, pocet_vysledku=8):
    """hlasy: {nazev_analyzy: [čísla seřazená od nejlepšího]}. Vrací seřazený seznam (číslo, hlasů, body, [analýzy])."""
    zaznam = {}
    for nazev, cisla in hlasy.items():
        if not cisla:
            continue
        for poradi, c in enumerate(cisla, start=1):
            z = zaznam.setdefault(c, {"hlasu": 0, "body": 0, "analyzy": []})
            z["hlasu"] += 1
            z["body"] += 7 - poradi
            z["analyzy"].append((nazev, poradi))
    serazene = sorted(zaznam.items(), key=lambda x: (-x[1]["hlasu"], -x[1]["body"], x[0]))
    return [(c, z["hlasu"], z["body"], z["analyzy"]) for c, z in serazene]


def hlasovani_mc(pocet_hlasujicich, k=6, pocet_simulaci=20000, seed=8800):
    """Kdyby každá analýza hlasovala náhodně 6 čísly: rozdělení nejvyššího počtu hlasů u jednoho čísla."""
    rng = random.Random(seed)
    maxima = []
    pocty3 = []
    for _ in range(pocet_simulaci):
        h = [0] * 50
        for _v in range(pocet_hlasujicich):
            for c in rng.sample(range(1, 50), k):
                h[c] += 1
        maxima.append(max(h))
        pocty3.append(sum(1 for x in h if x >= 3))
    return {"maxima": maxima, "pocty3": pocty3, "n": pocet_simulaci}


def _hlasovani_blok_html(hlasy, popisy, agreg, pocet_vysledku, mc, kontext, cil_id, viditelny):
    dim = "font-size:.78em; opacity:.7"
    n_hl = len([k for k, v in hlasy.items() if v])
    vysledna = agreg[:pocet_vysledku]
    max_obs = agreg[0][1] if agreg else 0
    p_max = sum(1 for x in mc["maxima"] if x >= max_obs) / mc["n"]
    # rodiny analýz: analýzy téhož typu nesou stejnou informaci, proto se počítá i počet RŮZNÝCH rodin
    rodiny = {"Gp": "mezery", "Mz": "mezery", "Vý": "četnost", "Po": "četnost",
              "M": "přechody", "Př": "přechody", "Od": "přechody", "Ro": "přechody", "Hi": "přechody", "St": "přechody",
              "Ka": "kalendář", "Nl": "obnova", "Hz": "obnova", "Sp": "dvojice"}
    n_rodin = len({rodiny.get(popisy[n][0], popisy[n][0]) for n in hlasy if hlasy[n]})
    tr = []
    for i, (c, h, b, an) in enumerate(vysledna, start=1):
        jmena = "<br>".join(f"{n} <span style='{dim}'>(#{r})</span>" for n, r in an)
        rod = len({rodiny.get(popisy[n][0], popisy[n][0]) for n, r in an})
        tr.append(f"<tr><td class='mono-num'>{i}.</td><td class='mono-num'><b style='font-size:1.15em'>{c:02d}</b></td>"
                  f"<td class='mono-num'><b>{h}</b> z {n_hl}</td><td class='mono-num'>{rod} z {n_rodin}</td><td class='mono-num'>{b}</td><td style='font-size:.85em'>{jmena}</td>"
                  f"<td class='mono-num'>{kontext['mezera'][c]}</td><td class='mono-num'>{kontext['okno100'][c]}×</td></tr>")
    t1 = ("<table><thead><tr><th>Pořadí</th><th>Číslo</th><th>Hlasů</th><th>Různých rodin analýz</th><th>Body (7 − pořadí v analýze)</th><th>Které analýzy číslo vybraly (pořadí v nich)</th>"
          f"<th>Mezera (tahů bez čísla)</th><th>Výskyt v posledních 100 tazích</th></tr></thead><tbody>{''.join(tr)}</tbody></table>")
    # matice hlasů pro čísla s >= 2 hlasy
    nazvy = [n for n in hlasy if hlasy[n]]
    kand = [x for x in agreg if x[1] >= 2][:18]
    hl = "".join(f"<th style='text-align:center; font-size:.78em'>{popisy[n][0]}</th>" for n in nazvy)
    rm = []
    for c, h, b, an in kand:
        poradi = dict(an)
        cells = "".join((f"<td style='text-align:center;background:rgba(255,193,7,{0.45 - 0.05 * poradi[n]:.2f})'><b>{poradi[n]}</b></td>" if n in poradi else "<td style='text-align:center;opacity:.25'>·</td>") for n in nazvy)
        sel = " style='font-weight:700'" if (c, h, b, an) in vysledna else ""
        rm.append(f"<tr{sel}><td class='mono-num'><b>{c:02d}</b></td>{cells}<td class='mono-num'>{h}</td></tr>")
    t2 = f"<table><thead><tr><th>Číslo</th>{hl}<th>Hlasů</th></tr></thead><tbody>{''.join(rm)}</tbody></table>"
    # z čeho hlasuje každá analýza
    ra = []
    for n in hlasy:
        cisla = " · ".join(f"{c:02d}" for c in hlasy[n]) if hlasy[n] else "<i>nedostupné</i>"
        ra.append(f"<tr><td class='mono-num'><b>{popisy[n][0]}</b></td><td>{n}</td><td style='font-size:.85em'>{popisy[n][1]}</td><td class='mono-num'>{cisla}</td></tr>")
    t3 = "<table><thead><tr><th>Zkr.</th><th>Analýza</th><th>Pravidlo, podle kterého hlasuje (až 6 čísel)</th><th>Hlasovaná čísla</th></tr></thead><tbody>" + "".join(ra) + "</tbody></table>"
    e3 = sum(mc["pocty3"]) / mc["n"]
    n3 = sum(1 for x in agreg if x[1] >= 3)
    return f"""
  <div id="hl-{cil_id}" style="{'' if viditelny else 'display:none'}">
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Každá z {n_hl} analýz vybrala podle svého pravidla až 6 konkrétních čísel pro <b>{kontext['pristi']}</b>{kontext.get('poznamka', '')}.
      Tabulka počítá, kolik analýz vybralo totéž číslo, a ukazuje {pocet_vysledku} čísel s nejvíce hlasy (při shodě rozhoduje součet bodů 7 − pořadí).
    </p>
    <div class="vysledek-nadpis" style="font-size:1.0rem">Výsledná čísla (nejvíc hlasů)</div>
    <div style="overflow-x:auto">{t1}</div>
    <p class="mono" style="font-size:.85rem; margin:.6rem 0 0;">Nejvyšší počet hlasů u jednoho čísla: {max_obs}. Kdyby každá analýza vybírala náhodně, bylo by nejvyšší číslo s ≥ {max_obs} hlasy
      v {100 * p_max:.1f} % případů (simulace {mc['n']}×); čísel se ≥ 3 hlasy by se čekalo průměrně {e3:.1f}, nyní jich je {n3}.</p>
    <div class="vysledek-nadpis" style="font-size:1.0rem; margin-top:1.2rem">Matice hlasů (pořadí čísla v dané analýze, čísla s ≥ 2 hlasy)</div>
    <div style="overflow-x:auto">{t2}</div>
    <div class="vysledek-nadpis" style="font-size:1.0rem; margin-top:1.2rem">Z čeho analýzy hlasují</div>
    <div style="overflow-x:auto">{t3}</div>
  </div>
"""



# ---------------------------------------------------------------------
# WALK-FORWARD TEST ANALÝZ ZE SOUHRNU: kolik čísel příštího tahu by jednotlivé analýzy v minulosti trefily oproti náhodě
# V každém tahu t se z dat do tahu t vybere 6 čísel podle pravidla dané analýzy a porovná se s tahem t+1.
# Počítají se jen analýzy, které lze rozumně spočítat dopředu v každém historickém tahu.
# ---------------------------------------------------------------------
def hlasovani_backtest(serazene, times, dates, warm=2000, seed=8801, posledni=1000):
    import datetime as _dtm
    N = len(serazene)
    p0 = times.index("odpoledne")
    wd = [_dtm.date.fromisoformat(str(d)).weekday() for d in dates]
    sady = [set(d) for d in serazene]
    GMAX = 300
    LAGY = 10
    pmf = [None] + [rozdeleni_poradove_statistiky(j, 49, 6) for j in range(1, 7)]
    last = [-1] * 50
    maxgap = [0] * 50
    win100 = [0] * 50
    pos_cnt = [[0] * 50 for _ in range(6)]
    slots = ("odpoledne", "vecer")
    lastS = {s: -1 for s in slots}
    cntS = {s: [[0] * 50 for _ in range(50)] for s in slots}
    occS = {s: [0] * 50 for s in slots}
    cntP = {s: [[0] * 50 for _ in range(50)] for s in slots}
    occP = {s: [0] * 50 for s in slots}
    eq = [[0] * (GMAX + 1) for _ in range(50)]
    ge = [[0] * (GMAX + 1) for _ in range(50)]
    eqP = [0] * (GMAX + 1)
    geP = [0] * (GMAX + 1)
    hits = [[0] * (LAGY + 1) for _ in range(50)]
    pr = [[0] * (LAGY + 1) for _ in range(50)]
    co = [[0] * 50 for _ in range(50)]
    cal = {}
    ncal = {}
    rng = random.Random(seed)
    pravidla = ["hot", "mez", "gap", "markov", "prech", "hazard", "navraty", "spol", "kal", "pozice"]
    stat = {}
    stat_r = {}                      # totéž jen pro posledních `posledni` předpovídaných tahů
    def pridej(r, k):
        stat[r] = {"k": k, "n": 0, "sum": 0, "ge3": 0}
        stat_r[r] = {"k": k, "n": 0, "sum": 0, "ge3": 0}
    for r in pravidla:
        pridej(r, 6)
    for r in ("konsenzus6", "random6"):
        pridej(r, 6)
    for r in ("konsenzus8", "random8"):
        pridej(r, 8)

    def top(skore, k=6):
        return [c for c, _ in sorted(skore.items(), key=lambda x: (-x[1], x[0]))[:k]]

    def zskore(cnt, occ, zdroj):
        sk = {}
        for b in range(1, 50):
            s = 0.0
            for a in zdroj:
                o = occ[a]
                if o > 20:
                    E = o * 6 / 49
                    s += (cnt[a][b] - E) / math.sqrt(E * (43 / 49))
            sk[b] = s
        return sk

    for t in range(N - 1):
        d = serazene[t]
        sl = times[t]
        # ---- aktualizace stavu o tah t ----
        for c in d:
            if last[c] >= 0:
                g = t - last[c] - 1
                if g > maxgap[c]:
                    maxgap[c] = g
                gg = min(g, GMAX)
                eq[c][gg] += 1
                eqP[gg] += 1
                for x in range(gg + 1):
                    ge[c][x] += 1
                    geP[x] += 1
            last[c] = t
            win100[c] += 1
        if t >= 100:
            for c in serazene[t - 100]:
                win100[c] -= 1
        for j in range(6):
            pos_cnt[j][d[j]] += 1
        if t >= 1000:
            for j in range(6):
                pos_cnt[j][serazene[t - 1000][j]] -= 1
        if lastS[sl] >= 0:
            prev = serazene[lastS[sl]]
            for a in prev:
                occS[sl][a] += 1
                ca = cntS[sl][a]
                for b in d:
                    ca[b] += 1
        lastS[sl] = t
        if t - 1 >= p0:
            for a in serazene[t - 1]:
                occP[sl][a] += 1
                ca = cntP[sl][a]
                for b in d:
                    ca[b] += 1
        for L in range(1, LAGY + 1):
            if t - L >= 0:
                for c in serazene[t - L]:
                    pr[c][L] += 1
                sL = sady[t - L]
                for c in d:
                    if c in sL:
                        hits[c][L] += 1
        for a in d:
            ca = co[a]
            for b in d:
                if a != b:
                    ca[b] += 1
        kc = (wd[t], sl)
        arr = cal.setdefault(kc, [0] * 50)
        ncal[kc] = ncal.get(kc, 0) + 1
        for c in d:
            arr[c] += 1
        if t < warm:
            continue
        # ---- předpověď tahu t+1 ----
        S = times[t + 1]
        picks = {}
        picks["hot"] = top({c: float(win100[c]) for c in range(1, 50)})
        picks["mez"] = top({c: float(t - last[c]) for c in range(1, 50)})
        picks["gap"] = top({c: (t - last[c]) / max(maxgap[c], 1) for c in range(1, 50)})
        if lastS[S] >= 0:
            picks["markov"] = top(zskore(cntS[S], occS[S], serazene[lastS[S]]))
        else:
            picks["markov"] = []
        picks["prech"] = top(zskore(cntP[S], occP[S], d))
        hs = {}
        for c in range(1, 50):
            g = min(t - last[c], GMAX)
            hp = eqP[g] / geP[g] if geP[g] else 0.0
            nge = ge[c][g]
            h = eq[c][g] / nge if nge else 0.0
            hs[c] = (h * nge + 30.0 * hp) / (nge + 30.0)
        picks["hazard"] = top(hs)
        nl = {c: 0.0 for c in range(1, 50)}
        for L in range(1, LAGY + 1):
            src = t + 1 - L
            if src < 0:
                continue
            for c in serazene[src]:
                n_pr = pr[c][L]
                if n_pr > 20:
                    E = n_pr * 6 / 49
                    nl[c] += (hits[c][L] - E) / math.sqrt(E * (43 / 49))
        picks["navraty"] = top(nl)
        nd = t + 1
        Ep = nd * 30 / (49 * 48)
        sdp = math.sqrt(Ep * (1 - 30 / (49 * 48)))
        picks["spol"] = top({b: sum((co[a][b] - Ep) / sdp for a in d) for b in range(1, 50)})
        kc2 = (wd[t + 1], S)
        if ncal.get(kc2, 0) >= 30:
            E = ncal[kc2] * 6 / 49
            sdk = math.sqrt(E * (43 / 49))
            picks["kal"] = top({c: (cal[kc2][c] - E) / sdk for c in range(1, 50)})
        else:
            picks["kal"] = []
        nw = min(t + 1, 1000)
        cel = []
        for j in range(6):
            pc = pos_cnt[j]
            for v, pm in pmf[j + 1].items():
                E = nw * pm
                if E >= 5:
                    cel.append(((pc[v] - E) / math.sqrt(E * (1 - pm)), v))
        cel.sort(reverse=True)
        bb = []
        for _z, v in cel:
            if v not in bb:
                bb.append(v)
                if len(bb) == 6:
                    break
        picks["pozice"] = bb
        # konsenzus z hlasů (hlasů, body, číslo)
        hl = {}
        for r in pravidla:
            for poradi, c in enumerate(picks[r], start=1):
                z = hl.setdefault(c, [0, 0])
                z[0] += 1
                z[1] += 7 - poradi
        ser = sorted(hl.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))
        picks["konsenzus6"] = [c for c, _ in ser[:6]]
        picks["konsenzus8"] = [c for c, _ in ser[:8]]
        picks["random6"] = rng.sample(range(1, 50), 6)
        picks["random8"] = rng.sample(range(1, 50), 8)
        nxt = sady[t + 1]
        for r, pk in picks.items():
            if not pk:
                continue
            m = len(nxt.intersection(pk))
            for st in ((stat[r], stat_r[r]) if t + 1 >= N - posledni else (stat[r],)):
                st["n"] += 1
                st["sum"] += m
                if m >= 3:
                    st["ge3"] += 1
    C = math.comb

    def vyhodnot(stt):
        vysl = {}
        for r, st in stt.items():
            k, n = st["k"], st["n"]
            if n < 100:
                continue
            E = k * 6 / 49
            var = 6 * (k / 49) * (1 - k / 49) * (43 / 48)
            mean = st["sum"] / n
            z = (mean - E) / math.sqrt(var / n)
            P3 = sum(C(k, x) * C(49 - k, 6 - x) for x in range(3, 7)) / C(49, 6)
            e3 = n * P3
            vysl[r] = {"pravidlo": r, "k": k, "n": n, "mean": mean, "E": E, "z": z, "p": math.erfc(abs(z) / math.sqrt(2)),
                       "ge3": st["ge3"], "e3": e3, "p3": poisson_p_hodnota_dvoustranna(st["ge3"], e3)}
        testovane = [x for x in vysl.values() if not x["pravidlo"].startswith("random")]
        bh = {x["nazev"]: x["p_upravena"] for x in benjamini_hochberg([(x["pravidlo"], x["p"]) for x in testovane])}
        for x in vysl.values():
            x["p_bh"] = bh.get(x["pravidlo"])
        return vysl

    vs, vr = vyhodnot(stat), vyhodnot(stat_r)
    radky = []
    for r, x in vs.items():
        x = dict(x)
        x["r"] = vr.get(r)
        radky.append(x)
    return {"radky": radky, "warm": warm, "posledni": posledni}


def _hlasovani_bt_html(bt):
    nazvy = {
        "hot": ("Vý", "Konkrétní výskyt čísel (nejčastější v posledních 100 tazích)"),
        "mez": ("Mz", "Mezery čísel (nejdelší aktuální mezera)"),
        "gap": ("Gp", "Historicky nejdelší gap (aktuální gap / rekord čísla)"),
        "markov": ("M", "Markovův řetězec zvlášť: odpoledne vs. večer"),
        "prech": ("Př", "Přechody mezi čísly podle času následujícího tahu"),
        "hazard": ("Hz", "Hazard podle vlastní historie mezer"),
        "navraty": ("Nl", "Návraty podle lagů 1–10"),
        "spol": ("Sp", "Společné výskyty s čísly posledního tahu"),
        "kal": ("Ka", "Kalendář: den v týdnu × čas dne"),
        "pozice": ("Po", "Poziční (pořádková) analýza"),
        "konsenzus6": ("Σ6", "Konsenzus (hlasování): 6 čísel s nejvíce hlasy"),
        "konsenzus8": ("Σ8", "Konsenzus (hlasování): 8 čísel s nejvíce hlasy"),
        "random6": ("kon", "Náhodný výběr 6 čísel (kontrola)"),
        "random8": ("kon", "Náhodný výběr 8 čísel (kontrola)"),
    }
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    LIGHT = " style='background:rgba(255,193,7,.18)'"
    tr = []
    def bunky(x):
        if x is None:
            return "<td colspan='5' style='text-align:center;opacity:.6'>–</td>"
        st = SIG if (x["p_bh"] is not None and x["p_bh"] < 0.05) else (LIGHT if x["p"] < 0.05 else "")
        bh = "–" if x["p_bh"] is None else f"{x['p_bh']:.3f}"
        return (f"<td{st} class='mono-num'>{x['mean']:.4f}</td><td{st} class='mono-num'>{x['z']:+.2f}</td><td{st} class='mono-num'>{x['p']:.3f}</td>"
                f"<td{st} class='mono-num'>{bh}</td><td{st} class='mono-num'>{x['ge3']} / {x['e3']:.1f}</td>")
    for r in bt["radky"]:
        zk, nz = nazvy.get(r["pravidlo"], ("?", r["pravidlo"]))
        tr.append(f"<tr><td class='mono-num'><b>{zk}</b></td><td>{nz}</td><td class='mono-num'>{r['k']}</td><td class='mono-num'>{r['E']:.4f}</td>"
                  f"{bunky(r)}<td style='border-left:2px solid var(--panel-border,#888)'></td>{bunky(r['r'])}</tr>")
    n_all = bt["radky"][0]["n"] if bt["radky"] else 0
    n_rec = (bt["radky"][0]["r"] or {}).get("n", 0) if bt["radky"] else 0
    return f"""
    <div class="vysledek-nadpis" style="font-size:1.05rem; margin-top:1.8rem">Jak by analýzy trefovaly v minulosti (walk-forward test)</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">
      V každém historickém tahu (po {bt['warm']} úvodních tazích) se z dat do tohoto tahu vybere podle pravidla dané analýzy 6 čísel (u konsenzu 6 nebo 8) a porovná se s tahem následujícím.
      Očekávaná shoda při férové loterii je k·6/49 čísla na tah; z a p testují, jestli analýza trefuje víc než náhodný výběr (BH přes testované analýzy a konsenzy; náhodné výběry jsou kontrola kalibrace).
      Do testu se dostaly analýzy, které lze rozumně spočítat dopředu v každém tahu; chybí „Nejvýraznější odchylky od nezávislosti“, „Rozbor posledního tahu“, „Porovnání s historií“ a „Struktura tahu a sekce“,
      které se v každém historickém tahu počítají příliš pracně. Pravá část tabulky ukazuje totéž jen pro posledních {bt['posledni']} předpovídaných tahů (nedávné období). Čistě popisné: výsledek říká, jak by pravidlo dopadlo v minulosti, a nic nepředpovídá.
    </p>
    <div style="overflow-x:auto"><table><thead>
      <tr><th rowspan="2">Zkr.</th><th rowspan="2">Analýza</th><th rowspan="2">Čísel</th><th rowspan="2">Očekáváno</th>
          <th colspan="5" style="text-align:center">Celá historie ({n_all} předpovědí)</th><th></th>
          <th colspan="5" style="text-align:center">Posledních {bt['posledni']} tahů ({n_rec} předpovědí)</th></tr>
      <tr><th>Shoda</th><th>z</th><th>p</th><th>p (BH)</th><th>Tahy ≥ 3 shod: poz. / oček.</th><th></th>
          <th>Shoda</th><th>z</th><th>p</th><th>p (BH)</th><th>Tahy ≥ 3 shod: poz. / oček.</th></tr>
    </thead><tbody>{''.join(tr)}</tbody></table></div>"""


# ---------------------------------------------------------------------
# HLASOVÁNÍ POČÍTANÉ POUZE Z DAT POSLEDNÍCH N TAHŮ — všechny analýzy se přepočítají na zadané podmnožině
# ---------------------------------------------------------------------
def hlasovani_z_dat(sr, times, dates, pristi_slot, delta, datum_cil, K=6):
    import datetime as _dtm
    N = len(sr)
    p0 = times.index("odpoledne") if "odpoledne" in times else 0
    nazvy = {"odpoledne": "odpolední", "vecer": "večerní"}
    pristi_txt = nazvy[pristi_slot]
    jiny = "vecer" if pristi_slot == "odpoledne" else "odpoledne"
    hlasy, popisy = {}, {}

    def reg(nazev, zkr, pravidlo, cisla):
        hlasy[nazev] = [int(c) for c in cisla][:K]
        popisy[nazev] = (zkr, pravidlo)

    last = {}
    for t, d in enumerate(sr):
        for c in d:
            last[c] = t
    mezera = {c: N - 1 - last.get(c, -1) for c in range(1, 50)}
    # 1) Markov zvlášť
    try:
        chain = [d for d, t in zip(sr, times) if t == pristi_slot]
        sk = _prechodove_skore(chain, [(i, i + 1) for i in range(len(chain) - 1)], chain[-1])
        reg("Markovův řetězec zvlášť: odpoledne vs. večer", "M",
            f"řetězec jen {pristi_txt}ch tahů (poslední {pristi_txt} tah → příští): součet z-skóre přechodů z jeho čísel", _top_podle_skore(sk, K))
    except Exception:
        pass
    # 2) Přechody podle času cílového tahu
    try:
        krok = 1 + delta
        pary = [(t, t + krok) for t in range(p0, N - krok) if times[t + krok] == pristi_slot]
        sk = _prechodove_skore(sr, pary, sr[-1])
        reg("Přechody mezi čísly: odpoledne vs. večer", "Př",
            f"přechody do {pristi_txt}ho tahu{' (o 2 tahy dál)' if delta else ''} od vzniku odpoledních tahů: součet z-skóre přechodů z čísel posledního tahu", _top_podle_skore(sk, K))
    except Exception:
        pass
    # 3) nejvýraznější odchylky od nezávislosti (nejnadprůměrnější buňky a → b)
    try:
        pary = [(t, t + 1) for t in range(p0, N - 1) if times[t + 1] == pristi_slot]
        n = len(pary)
        cnt = {}
        for u, v in pary:
            for a in sr[u]:
                for b in sr[v]:
                    cnt[(a, b)] = cnt.get((a, b), 0) + 1
        E = n * (6 / 49) ** 2
        sd = math.sqrt(E * (1 - (6 / 49) ** 2))
        cel = sorted(((((cnt.get((a, b), 0) - E) / sd), b) for a in range(1, 50) for b in range(1, 50)), reverse=True)
        bb = []
        for z, b in cel:
            if z > 0 and b not in bb:
                bb.append(b)
        reg("Nejvýraznější odchylky od nezávislosti", "Od",
            f"nejvýraznější nadprůměrné přechody a → b do {pristi_txt}ho tahu (různá čísla b)", bb)
    except Exception:
        pass
    # 4) poziční analýza
    try:
        pmf = [None] + [rozdeleni_poradove_statistiky(j, 49, 6) for j in range(1, 7)]
        okno = sr[-1000:]
        cel = []
        for j in range(6):
            cc = {}
            for d in okno:
                cc[d[j]] = cc.get(d[j], 0) + 1
            for v, pm in pmf[j + 1].items():
                E = len(okno) * pm
                if E >= 5:
                    cel.append(((cc.get(v, 0) - E) / math.sqrt(E * (1 - pm)), v))
        bb = []
        for z, v in sorted(cel, reverse=True):
            if v not in bb:
                bb.append(v)
        reg("Poziční (pořádková) analýza — konkrétní čísla z posledních tahů", "Po",
            "nejnadprůměrnější čísla (z) na pozicích 1–6 v posledních 1 000 tazích (různá čísla)", bb)
    except Exception:
        pass
    # 5) výskyt v posledních 100 tazích
    try:
        n100 = min(100, N)
        cn = {c: sum(1 for d in sr[-n100:] if c in d) for c in range(1, 50)}
        E = n100 * 6 / 49
        sd = math.sqrt(n100 * (6 / 49) * (43 / 49))
        reg("Konkrétní výskyt čísel v posledních tazích", "Vý",
            f"čísla s největším přebytkem výskytu (z) v posledních {n100} tazích", _top_podle_skore({c: (cn[c] - E) / sd for c in cn}, K))
    except Exception:
        pass
    # 6) nejdelší gap (rekord v podmnožině)
    try:
        lp, mg = {}, {c: 0 for c in range(1, 50)}
        for t, d in enumerate(sr):
            for c in d:
                if c in lp:
                    mg[c] = max(mg[c], t - lp[c] - 1)
                lp[c] = t
        reg("Historicky nejdelší gap pro každé číslo", "Gp",
            "čísla s aktuálním gapem nejblíže jejich rekordu v těchto datech (aktuální / maximální gap)",
            _top_podle_skore({c: (mezera[c] + delta) / max(mg[c], 1) for c in range(1, 50)}, K))
    except Exception:
        pass
    # 7) rozbor posledního tahu: nejsilnější následník a → m
    try:
        fr = {}
        chain = [d for d, t in zip(sr, times) if t == pristi_slot]
        zdroje = []
        # stejný čas: poslední tah cílového času a řetězec téhož času
        cnt = {}
        for i in range(len(chain) - 1):
            for a in chain[i]:
                for b in chain[i + 1]:
                    cnt[(a, b)] = cnt.get((a, b), 0) + 1
        for a in chain[-1]:
            m, pc = max(((b, cnt.get((a, b), 0)) for b in range(1, 50)), key=lambda x: (x[1], -x[0]))
            z = fr.setdefault(m, [0, 0]); z[0] += 1; z[1] += pc
        # obecný přechod z posledního tahu druhého času
        idx_j = [i for i, t in enumerate(times) if t == jiny][-1]
        cnt2 = {}
        for u in range(N - 1):
            for a in sr[u]:
                for b in sr[u + 1]:
                    cnt2[(a, b)] = cnt2.get((a, b), 0) + 1
        for a in sr[idx_j]:
            m, pc = max(((b, cnt2.get((a, b), 0)) for b in range(1, 50)), key=lambda x: (x[1], -x[0]))
            z = fr.setdefault(m, [0, 0]); z[0] += 1; z[1] += pc
        reg("Rozbor posledního tahu (odpoledního a večerního)", "Ro",
            "nejsilnější následník a → m u čísel posledního odpoledního i večerního tahu (nejčastěji vybíraná m)",
            [c for c, _ in sorted(fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))])
    except Exception:
        pass
    # 8) porovnání s historií
    try:
        idx_j = [i for i, t in enumerate(times) if t == jiny][-1]
        fr = {}
        r1 = analogie_posledniho_tahu(sr, idx_j, 2, pocet_simulaci=50, seed=9300)
        r2 = porovnej_okno_s_historii(sr, 100, pocet_simulaci=50, seed=9301)
        for lst in ((r1.get("top_nad") or []), (r2["top_nad"] if r2 else [])):
            for poz, (b, o, E, z, p) in enumerate(lst):
                fr.setdefault(b, [0, 0]); fr[b][0] += 1; fr[b][1] += 7 - poz
        reg("Porovnání s historií — vychází z posledních tahů", "Hi",
            "čísla nad očekáváním po podobných tazích (shoda ≥ 2 čísel) a v nedávném okně vs. historie",
            [c for c, _ in sorted(fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))])
    except Exception:
        pass
    # 9) mezery
    reg("Mezery čísel — kolik tahů už číslo nepadlo", "Mz", "čísla s nejdelší aktuální mezerou (tahů bez výskytu)",
        _top_podle_skore({c: float(g) for c, g in mezera.items()}, K))
    # 10) struktura tahu a sekce
    try:
        iO = [i for i, t in enumerate(times) if t == "odpoledne"][-1]
        iV = [i for i, t in enumerate(times) if t == "vecer"][-1]
        rs = struktura_analyza(sr, {"odpolední": iO, "večerní": iV}, pocet_simulaci=50, seed=7400)
        fr = {}
        for r in rs["posledni"]:
            if r["tah"] == nazvy[jiny]:
                for c, o, E, z, pr, ps in r["nad"]:
                    fr.setdefault(c, [0, 0]); fr[c][0] += 1; fr[c][1] += z
        reg("Struktura tahu a sekce — přechody z posledních tahů", "St",
            "čísla nad očekáváním po třídě posledního tahu (součet, rozpětí, liché, nízké, sousední) — nejčastěji vybíraná",
            [c for c, _ in sorted(fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))])
    except Exception:
        pass
    # 11) kalendář
    try:
        wd = datum_cil.weekday()
        idx = [t for t in range(N) if times[t] == pristi_slot and t >= (p0 if pristi_slot == "odpoledne" else 0)
               and _dtm.date.fromisoformat(str(dates[t])).weekday() == wd]
        cn = {c: 0 for c in range(1, 50)}
        for t in idx:
            for c in sr[t]:
                cn[c] += 1
        E = len(idx) * 6 / 49
        dny = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]
        reg("Kalendář: den v týdnu × čas dne", "Ka",
            f"čísla s největším přebytkem (z) ve všech {pristi_txt}ch tazích padlých v {dny[wd]} ({len(idx)} tahů)",
            _top_podle_skore({c: (cn[c] - E) / math.sqrt(E * (43 / 49)) for c in cn}, K))
    except Exception:
        pass
    # 12) návraty podle lagů 1–10
    try:
        sk = {}
        for c in range(1, 50):
            P = 0
            for t, d in enumerate(sr):
                if c in d:
                    P |= 1 << t
            s = 0.0
            for L in range(1, 11):
                src = N + delta - L
                if src < 0 or src >= N or not (P >> src) & 1:
                    continue
                pr = (P & ((1 << (N - L)) - 1)).bit_count()
                hit = (P & (P >> L)).bit_count()
                E = pr * 6 / 49
                if pr > 20:
                    s += (hit - E) / math.sqrt(pr * (6 / 49) * (43 / 49))
            sk[c] = s
        reg("Návraty podle lagů 1–10", "Nl",
            "čísla, která padla před L tahy a po L tazích se historicky vracela nad očekávání (součet z přes lagy 1–10)", _top_podle_skore(sk, K))
    except Exception:
        pass
    # 13) hazard
    try:
        gaps = {c: [] for c in range(1, 50)}
        lp = {}
        for t, d in enumerate(sr):
            for c in d:
                if c in lp:
                    gaps[c].append(t - lp[c] - 1)
                lp[c] = t
        vse = [g for c in gaps for g in gaps[c]]

        def haz(lst, g):
            n_ge = sum(1 for x in lst if x >= g)
            return (sum(1 for x in lst if x == g) / n_ge) if n_ge else 0.0, n_ge

        sk = {}
        for c in range(1, 50):
            g = mezera[c] + delta
            hp, _ = haz(vse, g)
            h, nge = haz(gaps[c], g)
            sk[c] = (h * nge + 30.0 * hp) / (nge + 30.0)
        reg("Hazard podle vlastní historie mezer", "Hz",
            "zhlazená empirická pravděpodobnost návratu čísla po jeho aktuální mezeře (z vlastních historických mezer čísla)", _top_podle_skore(sk, K))
    except Exception:
        pass
    # 14) společné výskyty
    try:
        co = [[0] * 50 for _ in range(50)]
        for d in sr:
            for a in d:
                for b in d:
                    if a != b:
                        co[a][b] += 1
        Ep = N * 30 / (49 * 48)
        sd = math.sqrt(Ep * (1 - 30 / (49 * 48)))
        reg("Společné výskyty s čísly posledního tahu", "Sp",
            "čísla, která s čísly posledního tahu nejčastěji padala ve stejném tahu (součet z-skóre dvojic)",
            _top_podle_skore({b: sum((co[a][b] - Ep) / sd for a in sr[-1]) for b in range(1, 50)}, K))
    except Exception:
        pass
    return hlasy, popisy, mezera



# ---------------------------------------------------------------------
# ZJEDNODUŠENÝ WALK-FORWARD TEST PRO ČTYŘI ZBÝVAJÍCÍ ANALÝZY HLASOVÁNÍ
# (Odchylky od nezávislosti, Rozbor posledního tahu, Porovnání s historií, Struktura tahu a sekce)
# Zjednodušení: předpověď se počítá jen v každém `krok`-tém tahu (po úvodních `warm` tazích); pravidla jsou
# inkrementální verze pravidel použitých v hlasování. Náhodný výběr 6 čísel ve stejných tazích slouží jako kontrola.
# ---------------------------------------------------------------------
def hlasovani_backtest_zbyle(serazene, times, warm=2000, krok=10, posledni=1000, seed=8802):
    N = len(serazene)
    p0 = times.index("odpoledne")
    slots = ("odpoledne", "vecer")
    masky = [sum(1 << c for c in d) for d in serazene]
    defs = struktura_definice()
    fkeys = list(defs.keys())
    cl = {fk: [defs[fk]["trida"](d) for d in serazene] for fk in fkeys}
    cntT = {s: [[0] * 50 for _ in range(50)] for s in slots}
    nT = {s: 0 for s in slots}
    cntS = {s: [[0] * 50 for _ in range(50)] for s in slots}
    cntG = [[0] * 50 for _ in range(50)]
    lastS = {s: -1 for s in slots}
    cntN = {fk: [[0] * 50 for _ in range(len(defs[fk]["p"]))] for fk in fkeys}
    nCl = {fk: [0] * len(defs[fk]["p"]) for fk in fkeys}
    totc = [0] * 50
    c100 = [0] * 50
    rng = random.Random(seed)
    pravidla = ["od", "ro", "hi", "st", "random6"]
    stat = {r: {"n": 0, "sum": 0, "ge3": 0} for r in pravidla}
    stat_r = {r: {"n": 0, "sum": 0, "ge3": 0} for r in pravidla}
    sady = [set(d) for d in serazene]
    for t in range(N - 1):
        d = serazene[t]
        sl = times[t]
        # --- aktualizace o tah t ---
        for c in d:
            totc[c] += 1
            c100[c] += 1
        if t >= 100:
            for c in serazene[t - 100]:
                c100[c] -= 1
        if lastS[sl] >= 0:
            prev = serazene[lastS[sl]]
            for a in prev:
                ca = cntS[sl][a]
                for b in d:
                    ca[b] += 1
        lastS[sl] = t
        if t >= 1:
            pv = serazene[t - 1]
            for a in pv:
                ca = cntG[a]
                for b in d:
                    ca[b] += 1
            for fk in fkeys:
                k = cl[fk][t - 1]
                nCl[fk][k] += 1
                row = cntN[fk][k]
                for b in d:
                    row[b] += 1
            if t - 1 >= p0:
                nT[sl] += 1
                for a in pv:
                    ca = cntT[sl][a]
                    for b in d:
                        ca[b] += 1
        if t < warm or (t - warm) % krok != 0:
            continue
        S = times[t + 1]
        other = "vecer" if S == "odpoledne" else "odpoledne"
        picks = {}
        # --- Od: nejnadprůměrnější buňky a → b v typu přechodu cílového času ---
        n = nT[S]
        if n > 100:
            E = n * (6 / 49) ** 2
            sd = math.sqrt(E * (1 - (6 / 49) ** 2))
            cel = []
            cs = cntT[S]
            for a in range(1, 50):
                ra = cs[a]
                for b in range(1, 50):
                    cel.append(((ra[b] - E) / sd, b))
            cel.sort(reverse=True)
            bb = []
            for z, b in cel:
                if z <= 0 or len(bb) == 6:
                    break
                if b not in bb:
                    bb.append(b)
            picks["od"] = bb
        # --- Ro: nejsilnější následníci čísel posledního tahu (stejný čas + obecný z druhého času) ---
        if lastS[S] >= 0 and lastS[other] >= 0:
            fr = {}
            for a in serazene[lastS[S]]:
                m, pc = max(((b, cntS[S][a][b]) for b in range(1, 50)), key=lambda x: (x[1], -x[0]))
                z = fr.setdefault(m, [0, 0]); z[0] += 1; z[1] += pc
            for a in serazene[lastS[other]]:
                m, pc = max(((b, cntG[a][b]) for b in range(1, 50)), key=lambda x: (x[1], -x[0]))
                z = fr.setdefault(m, [0, 0]); z[0] += 1; z[1] += pc
            picks["ro"] = [c for c, _ in sorted(fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))][:6]
        # --- Hi: podobné tahy (shoda >= 2 čísel s posledním tahem druhého času) + nedávné okno ---
        if lastS[other] >= 0 and t > 300:
            J = lastS[other]
            mJ = masky[J]
            cnt = [0] * 50
            na = 0
            for u in range(t):
                if u != J and (masky[u] & mJ).bit_count() >= 2:
                    na += 1
                    for b in serazene[u + 1]:
                        cnt[b] += 1
            fr = {}
            if na >= 30:
                E = na * 6 / 49
                sd = math.sqrt(na * (6 / 49) * (43 / 49))
                top = sorted(range(1, 50), key=lambda b: -(cnt[b] - E) / sd)[:5]
                for poz, b in enumerate(top):
                    z = fr.setdefault(b, [0, 0]); z[0] += 1; z[1] += 7 - poz
            nh = t + 1 - 100
            zw = {}
            for b in range(1, 50):
                ph = (totc[b] - c100[b]) / nh
                Ew = 100 * ph
                sdw = math.sqrt(100 * ph * (1 - ph)) if 0 < ph < 1 else 1e9
                zw[b] = (c100[b] - Ew) / sdw
            for poz, b in enumerate(sorted(range(1, 50), key=lambda b: -zw[b])[:5]):
                z = fr.setdefault(b, [0, 0]); z[0] += 1; z[1] += 7 - poz
            picks["hi"] = [c for c, _ in sorted(fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))][:6]
        # --- St: čísla nad očekáváním po třídě posledního tahu (5 vlastností) ---
        if lastS[other] >= 0:
            J = lastS[other]
            fr = {}
            for fk in fkeys:
                k = cl[fk][J]
                n = nCl[fk][k]
                if n < 30:
                    continue
                E = n * 6 / 49
                sd = math.sqrt(n * (6 / 49) * (43 / 49))
                row = cntN[fk][k]
                for b in sorted(range(1, 50), key=lambda b: -(row[b] - E) / sd)[:3]:
                    z = fr.setdefault(b, [0, 0]); z[0] += 1; z[1] += (row[b] - E) / sd
            picks["st"] = [c for c, _ in sorted(fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))][:6]
        picks["random6"] = rng.sample(range(1, 50), 6)
        nxt = sady[t + 1]
        for r, pk in picks.items():
            if not pk:
                continue
            m = len(nxt.intersection(pk))
            for st in ((stat[r], stat_r[r]) if t + 1 >= N - posledni else (stat[r],)):
                st["n"] += 1
                st["sum"] += m
                if m >= 3:
                    st["ge3"] += 1
    C = math.comb
    k = 6
    E = k * 6 / 49
    var = 6 * (k / 49) * (1 - k / 49) * (43 / 48)
    P3 = sum(C(k, x) * C(49 - k, 6 - x) for x in range(3, 7)) / C(49, 6)

    def vyhodnot(stt):
        vysl = {}
        for r, st in stt.items():
            n = st["n"]
            if n < 50:
                continue
            mean = st["sum"] / n
            z = (mean - E) / math.sqrt(var / n)
            e3 = n * P3
            vysl[r] = {"pravidlo": r, "k": k, "n": n, "mean": mean, "E": E, "z": z, "p": math.erfc(abs(z) / math.sqrt(2)),
                       "ge3": st["ge3"], "e3": e3, "p3": poisson_p_hodnota_dvoustranna(st["ge3"], e3)}
        test = [x for x in vysl.values() if x["pravidlo"] != "random6"]
        bh = {x["nazev"]: x["p_upravena"] for x in benjamini_hochberg([(x["pravidlo"], x["p"]) for x in test])} if test else {}
        for x in vysl.values():
            x["p_bh"] = bh.get(x["pravidlo"])
        return vysl

    vs, vr = vyhodnot(stat), vyhodnot(stat_r)
    radky = []
    for r, x in vs.items():
        x = dict(x)
        x["r"] = vr.get(r)
        radky.append(x)
    return {"radky": radky, "warm": warm, "krok": krok, "posledni": posledni}


# ---------------------------------------------------------------------
# NEJEXTRÉMNĚJŠÍ POZIČNÍ PŘECHODY číslo@pozice → číslo@pozice (celá historie)
# Pozice = i-té nejmenší číslo seřazeného tahu. Očekávání: n(a@i) × P(b je j-té nejmenší), korigované p ze simulace
# férové loterie (maximum |z| přes všechny kombinace s očekáváním ≥ e_min).
# ---------------------------------------------------------------------
def pozice_prechody_tab(serazene, top=30, pocet_simulaci=60, seed=9500, e_min=5.0):
    pm = [[0.0] * 50 for _ in range(7)]
    for j in range(1, 7):
        for b, p in rozdeleni_poradove_statistiky(j, 49, 6).items():
            pm[j][b] = p

    def spocitej(drawy):
        nA = [[0] * 50 for _ in range(7)]
        c = [0] * (7 * 50 * 7 * 50)
        for t in range(len(drawy) - 1):
            p, q = drawy[t], drawy[t + 1]
            for i in range(6):
                a = p[i]
                nA[i + 1][a] += 1
                base = ((i + 1) * 50 + a) * 350
                for j in range(6):
                    c[base + (j + 1) * 50 + q[j]] += 1
        return nA, c

    def kombinace(nA, c, vse=False):
        out = []
        for i in range(1, 7):
            for a in range(1, 50):
                n = nA[i][a]
                if n == 0:
                    continue
                base = (i * 50 + a) * 350
                for j in range(1, 7):
                    pj = pm[j]
                    for b in range(j, 44 + j):
                        E = n * pj[b]
                        if E < e_min:
                            continue
                        o = c[base + j * 50 + b]
                        z = (o - E) / math.sqrt(E * (1 - pj[b]))
                        out.append((z, i, a, j, b, o, E, n) if vse else z)
        return out

    nA, c = spocitej(serazene)
    vse = kombinace(nA, c, vse=True)
    M = len(vse)
    vse.sort(key=lambda x: -abs(x[0]))
    rng = random.Random(seed)
    pop = list(range(1, 50))
    N = len(serazene)
    maxima = []
    for _ in range(pocet_simulaci):
        fake = [sorted(rng.sample(pop, 6)) for _ in range(N)]
        nAs, cs = spocitej(fake)
        maxima.append(max(abs(z) for z in kombinace(nAs, cs)))
    maxima.sort()
    import bisect

    def p_kor(zz):
        return (len(maxima) - bisect.bisect_left(maxima, abs(zz) - 1e-12) + 1) / (len(maxima) + 1)

    radky = []
    for z, i, a, j, b, o, E, n in vse[:top]:
        radky.append({"z": z, "i": i, "a": a, "j": j, "b": b, "o": o, "E": E, "n": n,
                      "p": math.erfc(abs(z) / math.sqrt(2)), "p_kor": p_kor(z)})
    pocet_p05 = sum(1 for x in vse if math.erfc(abs(x[0]) / math.sqrt(2)) < 0.05)
    return {"radky": radky, "M": M, "pocet_p05": pocet_p05, "ocek_p05": 0.05 * M, "pocet_simulaci": pocet_simulaci,
            "max_z_obs": abs(vse[0][0]), "sim_median": maxima[len(maxima) // 2]}


def _hlasovani_bt2_html(bt):
    nazvy = {"od": ("Od", "Nejvýraznější odchylky od nezávislosti"), "ro": ("Ro", "Rozbor posledního tahu"),
             "hi": ("Hi", "Porovnání s historií — vychází z posledních tahů"), "st": ("St", "Struktura tahu a sekce"),
             "random6": ("kon", "Náhodný výběr 6 čísel (kontrola)")}
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    LIGHT = " style='background:rgba(255,193,7,.18)'"

    def bunky(x):
        if x is None:
            return "<td colspan='5' style='text-align:center;opacity:.6'>–</td>"
        st = SIG if (x["p_bh"] is not None and x["p_bh"] < 0.05) else (LIGHT if x["p"] < 0.05 else "")
        bh = "–" if x["p_bh"] is None else f"{x['p_bh']:.3f}"
        return (f"<td{st} class='mono-num'>{x['mean']:.4f}</td><td{st} class='mono-num'>{x['z']:+.2f}</td><td{st} class='mono-num'>{x['p']:.3f}</td>"
                f"<td{st} class='mono-num'>{bh}</td><td{st} class='mono-num'>{x['ge3']} / {x['e3']:.1f}</td>")

    tr = []
    for r in bt["radky"]:
        zk, nz = nazvy.get(r["pravidlo"], ("?", r["pravidlo"]))
        tr.append(f"<tr><td class='mono-num'><b>{zk}</b></td><td>{nz}</td><td class='mono-num'>{r['E']:.4f}</td>"
                  f"{bunky(r)}<td style='border-left:2px solid var(--panel-border,#888)'></td>{bunky(r['r'])}</tr>")
    n_all = bt["radky"][0]["n"] if bt["radky"] else 0
    n_rec = (bt["radky"][0]["r"] or {}).get("n", 0) if bt["radky"] else 0
    return f"""
    <div class="vysledek-nadpis" style="font-size:1.0rem; margin-top:1.4rem">Zbývající čtyři analýzy — zjednodušený walk-forward test</div>
    <p style="color:var(--text-dim); font-size:.85rem; margin:.2rem 0 .6rem;">
      Analýzy „Nejvýraznější odchylky od nezávislosti“, „Rozbor posledního tahu“, „Porovnání s historií“ a „Struktura tahu a sekce“ se v každém historickém tahu počítají příliš pracně,
      proto se tu předpověď (6 čísel) dělá <b>jen v každém {bt['krok']}. tahu</b> a pravidla jsou jejich inkrementální zjednodušené verze (stejná logika jako v hlasování:
      nejnadprůměrnější buňky přechodů do cílového času; nejsilnější následníci čísel posledních tahů; čísla nad očekáváním po podobných tazích a v nedávném okně; čísla nad očekáváním po třídě posledního tahu).
      Náhodný výběr ve stejných tazích je kontrola; p (BH) je přes čtyři testované analýzy. Pravá část = posledních {bt['posledni']} tahů.
    </p>
    <div style="overflow-x:auto"><table><thead>
      <tr><th rowspan="2">Zkr.</th><th rowspan="2">Analýza</th><th rowspan="2">Očekáváno</th>
          <th colspan="5" style="text-align:center">Celá historie ({n_all} předpovědí)</th><th></th>
          <th colspan="5" style="text-align:center">Posledních {bt['posledni']} tahů ({n_rec} předpovědí)</th></tr>
      <tr><th>Shoda</th><th>z</th><th>p</th><th>p (BH)</th><th>Tahy ≥ 3 shod: poz. / oček.</th><th></th>
          <th>Shoda</th><th>z</th><th>p</th><th>p (BH)</th><th>Tahy ≥ 3 shod: poz. / oček.</th></tr>
    </thead><tbody>{''.join(tr)}</tbody></table></div>"""


def _poztab_html(r):
    SIG = " style='background:rgba(255,193,7,.40);font-weight:600'"
    tr = []
    for k, x in enumerate(r["radky"], start=1):
        st = SIG if x["p_kor"] < 0.05 else (" style='background:rgba(255,193,7,.14)'" if x["p"] < 0.05 else "")
        tr.append(f"<tr{st}><td class='mono-num'>{k}.</td><td class='mono-num'><b>{x['i']}. · {x['a']:02d}</b></td><td class='mono-num'><b>{x['j']}. · {x['b']:02d}</b></td>"
                  f"<td class='mono-num'>{x['n']}</td><td class='mono-num'>{x['o']}×</td><td class='mono-num'>{x['E']:.1f}×</td>"
                  f"<td class='mono-num'>{x['o'] / x['E']:.2f}</td><td class='mono-num'>{x['z']:+.2f}</td><td class='mono-num'>{x['p']:.4f}</td>"
                  f"<td class='mono-num'>{x['p_kor']:.3f}</td><td style='text-align:center'>{'▲' if x['z'] > 0 else '▼'}</td></tr>")
    return f"""
  <section class="card">
    <h2>Nejextrémnější poziční přechody číslo@pozice → číslo@pozice — celá historie
      <span class="badge badge--good">{r['pocet_simulaci']} simulací férové loterie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Pozice = pořadí čísla v seřazeném tahu (i-té nejmenší; pořadí losování se v datech nedochovalo). Pro každé číslo a na pozici i se vezmou všechny následující tahy
      a spočítá se, kolikrát bylo číslo b na pozici j (očekáváno = počet výskytů a@i × teoretická pravděpodobnost, že b je j-té nejmenší; jen kombinace s očekáváním ≥ 5).
      Testováno {r['M']} kombinací; před korekcí má p &lt; 0,05 {r['pocet_p05']} z nich (při férové loterii by to bylo ≈ {r['ocek_p05']:.0f}).
      Největší |z| = {r['max_z_obs']:.2f}, medián největšího |z| ve férových simulacích je {r['sim_median']:.2f} — korigované p (maximum přes všechny kombinace) ukazuje poslední sloupec.
      Pozice jsou v ostatních částech reportu (poziční přechody posledních tahů) ve výchozím nastavení vypnuté; tahle tabulka je jejich souhrnný přehled za celou historii. Čistě popisné.
    </p>
    <div style="overflow-x:auto"><table><thead><tr><th>#</th><th>Z (pozice · číslo)</th><th>Do (pozice · číslo)</th><th>Výskytů zdroje</th><th>Pozorováno</th><th>Očekáváno</th>
      <th>Lift</th><th>z</th><th>p (před korekcí)</th><th>p (korig., simulace)</th><th>Směr</th></tr></thead><tbody>{''.join(tr)}</tbody></table></div>
  </section>
"""


def _hlasovani_karta_html(bloky, mozn, pocet_rodin, pocet_analyz, backtest_html=""):
    sel = "".join(f"<option value='{k}'>{t}</option>" for k, t in mozn)
    return f"""
  <section class="card">
    <h2>Souhrn konkrétních čísel napříč analýzami — četnost hlasů
      <span class="badge badge--warn">popisný přehled, ne předpověď</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Každá analýza vybere podle svého pravidla až 6 konkrétních čísel pro zvolený tah a tabulka spočítá, kolik analýz vybralo totéž číslo.
      Analýz je {pocet_analyz} ve {pocet_rodin} „rodinách“ (mezery, četnost, přechody po posledním tahu, kalendář, obnova — návraty a hazard, společné výskyty dvojic).
      Analýzy téhož typu nesou stejnou informaci, proto se počítá i počet RŮZNÝCH rodin, které číslo vybraly. Analýzy vycházejí ze stejné historie, a shoda proto
      <b>není nezávislým potvrzením</b>; volby „data: posledních 1 000 tahů“ přepočítají všechny analýzy jen z nedávného období. Šanci na výhru nic z toho nemění — každá šestice má při férové loterii pravděpodobnost 1 : 13 983 816.
    </p>
    <div style="margin:0 0 .8rem;"><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Pro tah</label>
      <select id="hl-sel" class="prechod-select">{sel}</select></div>
    {''.join(bloky)}
    {backtest_html}
    <script>
      document.getElementById('hl-sel').addEventListener('change', function() {{
        var v = this.value; document.querySelectorAll("[id^='hl-']").forEach(function(e) {{ if (e.id !== 'hl-sel') e.style.display = (e.id === 'hl-' + v) ? '' : 'none'; }});
      }});
    </script>
  </section>
"""


_HTML_STYL = """
:root {
  --bg: #14171c;
  --panel: #1b2028;
  --panel-border: #2a3038;
  --text: #e7eaee;
  --text-dim: #8b93a1;
  --accent-trojice: #e8934a;
  --accent-dvojice: #4fa8d8;
  --accent-solo: #5fbf9f;
  --accent-doplnek: #454c57;
  --accent-good: #5fbf7a;
  --accent-warn: #e0674f;
}
* { box-sizing: border-box; }
body {
  background: var(--bg); color: var(--text); margin: 0;
  font-family: 'IBM Plex Sans', system-ui, sans-serif; line-height: 1.5;
}
.wrap { max-width: 940px; margin: 0 auto; padding: 2.5rem 1.5rem 4rem; }
h1, h2 {
  font-family: 'Oswald', 'IBM Plex Sans Condensed', sans-serif;
  text-transform: uppercase; letter-spacing: .04em; font-weight: 600;
  margin: 0;
}
h1 { font-size: 1.7rem; }
h2 { font-size: .95rem; color: var(--text-dim); margin-bottom: 1rem; }
.mono { font-family: 'IBM Plex Mono', monospace; font-variant-numeric: tabular-nums; }
.eyebrow {
  font-size: .74rem; letter-spacing: .12em; text-transform: uppercase;
  color: var(--text-dim); font-family: 'IBM Plex Mono', monospace;
}
header.report-header {
  border-bottom: 1px solid var(--panel-border);
  padding-bottom: 1.5rem; margin-bottom: 2rem;
}
header.report-header p { color: var(--text-dim); margin: .35rem 0 0; font-size: .92rem; }
.card {
  background: var(--panel); border: 1px solid var(--panel-border);
  border-radius: 10px; padding: 1.5rem; margin-bottom: 1.25rem;
}
.ball {
  display: inline-flex; align-items: center; justify-content: center;
  width: 2.3rem; height: 2.3rem; border-radius: 50%; margin: .15rem;
  font-family: 'IBM Plex Mono', monospace; font-weight: 600; font-size: .92rem;
  color: #10131a;
}
.ball--trojice { background: var(--accent-trojice); }
.ball--dvojice { background: var(--accent-dvojice); }
.ball--solo { background: var(--accent-solo); }
.ball--doplnek { background: var(--accent-doplnek); color: var(--text); }
.hero-stat { display: flex; align-items: baseline; gap: .7rem; flex-wrap: wrap; }
.hero-stat .num {
  font-family: 'IBM Plex Mono', monospace; font-weight: 700; font-size: 2.6rem;
}
.hero-stat .label { color: var(--text-dim); font-size: .9rem; }
table { width: 100%; border-collapse: collapse; font-size: .88rem; }
th, td { text-align: left; padding: .55rem .6rem; border-bottom: 1px solid var(--panel-border); }
th {
  color: var(--text-dim); font-weight: 500; text-transform: uppercase;
  font-size: .7rem; letter-spacing: .06em; font-family: 'IBM Plex Mono', monospace;
}
td.mono-num { font-family: 'IBM Plex Mono', monospace; }
.badge {
  display: inline-block; padding: .22rem .6rem; border-radius: 999px;
  font-size: .74rem; font-weight: 600; margin-left: .5rem; vertical-align: middle;
}
.badge--good { background: rgba(95,191,122,.15); color: var(--accent-good); }
.badge--warn { background: rgba(224,103,79,.15); color: var(--accent-warn); }
.stav-ano { color: var(--accent-good); font-weight: 600; }
.stav-ne { color: var(--text-dim); }
.legend { display: flex; gap: 1.1rem; flex-wrap: wrap; font-size: .8rem; color: var(--text-dim); margin-top: .9rem; }
.legend .dot {
  display: inline-block; width: .65rem; height: .65rem; border-radius: 50%;
  margin-right: .35rem; vertical-align: middle;
}
.split { display: flex; gap: 2rem; flex-wrap: wrap; }
.split > div { flex: 1 1 200px; }
.struktura { display: flex; gap: 1.6rem; flex-wrap: wrap; align-items: flex-start; margin: .3rem 0; }
.struktura-skupina { display: flex; flex-direction: column; gap: .4rem; }
.struktura-label {
  font-family: 'IBM Plex Mono', monospace; font-size: .68rem; text-transform: uppercase;
  letter-spacing: .08em; color: var(--text-dim);
}
.kulicky { display: flex; gap: .3rem; flex-wrap: wrap; align-items: center; }
.par-blok {
  display: inline-flex; gap: .2rem; padding: .2rem;
  border: 1px dashed var(--panel-border); border-radius: 999px; margin-right: .25rem;
}
.vysledek-polozka { padding: 1rem 0; border-top: 1px solid var(--panel-border); }
.vysledek-polozka:first-child { border-top: none; padding-top: 0; }
.vysledek-nadpis {
  font-family: 'IBM Plex Mono', monospace; font-size: .82rem; color: var(--text);
  margin-bottom: .5rem;
}
select.prechod-select {
  background: var(--panel); color: var(--text); border: 1px solid var(--panel-border);
  border-radius: 6px; padding: .5rem .7rem; font-family: 'IBM Plex Mono', monospace;
  font-size: .85rem; min-width: 100px; cursor: pointer;
}
select.prechod-select:focus { outline: 1px solid var(--accent-dvojice); }
footer.disclaimer {
  margin-top: 1.5rem; padding-top: 1.25rem; border-top: 1px solid var(--panel-border);
  font-size: .82rem; color: var(--text-dim);
}
"""

_BLOCK_MARKER = "<!--BLOCK_ANALYSIS_PLACEHOLDER-->"
_SUMMARY_MARKER = "<!--SUMMARY_EXTRA_PLACEHOLDER-->"


def _kulicka(cislo, role):
    """Vrátí HTML span jedné barevné kuličky s daným číslem."""
    return f'<span class="ball ball--{role}">{cislo:02d}</span>'


def _role_mapa(triplet, pary, solo):
    """Namapuje čísla na jejich roli (trojice/dvojice/sólo) pro barevné odlišení."""
    role = {}
    for n in triplet:
        role[n] = "trojice"
    for pair in pary:
        for n in pair:
            role.setdefault(n, "dvojice")
    for n in solo:
        role[n] = "solo"
    return role


def _vykresli_skupinu(cisla, role_mapa):
    """Vykreslí seřazenou skupinu čísel jako jednu řadu barevných kuliček (bez rozpadu)."""
    return "".join(_kulicka(n, role_mapa.get(n, "doplnek")) for n in sorted(cisla))


def _vykresli_prostou_skupinu(cisla):
    """Vykreslí skupinu čísel bez rolí (neutrální barva) — pro nestrukturované výsledky."""
    return "".join(_kulicka(n, "doplnek") for n in sorted(cisla))


def _doplnky(cela_skupina, triplet, pary, solo):
    """Čísla ve skupině, která nejsou součástí trojice/dvojic/sóla (dorovnání hot čísly)."""
    obsazene = set(triplet) | set(solo)
    for par in pary:
        obsazene |= set(par)
    return [n for n in cela_skupina if n not in obsazene]


def _vykresli_strukturu(cela_skupina, triplet, pary, solo):
    """Rozdělí výsledek na samostatné, popsané bloky: 1x trojice, Nx dvojice, 1x sólo
    (a doplněk, pokud byl potřeba dorovnat počet čísel hot čísly)."""
    doplnky = _doplnky(cela_skupina, triplet, pary, solo)

    casti = []
    if triplet:
        casti.append(("Trojice (1×)", "".join(_kulicka(n, "trojice") for n in sorted(triplet))))
    if pary:
        pary_html = "".join(
            '<span class="par-blok">' + "".join(_kulicka(n, "dvojice") for n in sorted(par)) + "</span>"
            for par in pary
        )
        casti.append((f"Dvojice ({len(pary)}×)", pary_html))
    if solo:
        casti.append(("Sólo (1×)", "".join(_kulicka(n, "solo") for n in sorted(solo))))
    if doplnky:
        casti.append(("Doplněk", "".join(_kulicka(n, "doplnek") for n in sorted(doplnky))))

    bloky_html = "".join(
        f'<div class="struktura-skupina"><span class="struktura-label">{nazev}</span>'
        f'<div class="kulicky">{obsah}</div></div>'
        for nazev, obsah in casti
    )
    return f'<div class="struktura">{bloky_html}</div>'


def _legenda_html():
    return """
    <div class="legend">
      <span><span class="dot" style="background:var(--accent-trojice)"></span>trojice</span>
      <span><span class="dot" style="background:var(--accent-dvojice)"></span>dvojice</span>
      <span><span class="dot" style="background:var(--accent-solo)"></span>sólo (dlouho nepadlé)</span>
      <span><span class="dot" style="background:var(--accent-doplnek)"></span>doplněk (nejčastější)</span>
    </div>
    """


def _radky_tiketu(tikety, vyhodnoceni):
    """Vykreslí tabulkové řádky pro seznam tiketů kolového systému
    (čísla, součet, poměr sudá/lichá, vyvážený ano/ne)."""
    radky = []
    for tiket, vyhod in zip(tikety, vyhodnoceni):
        cisla_txt = " ".join(f"{n:02d}" for n in sorted(tiket))
        stav = (
            '<span class="stav-ano">vyvážený</span>'
            if vyhod["vyvazeny"]
            else '<span class="stav-ne">–</span>'
        )
        radky.append(
            f"<tr><td class='mono-num'>{cisla_txt}</td>"
            f"<td class='mono-num'>{vyhod['soucet']}</td>"
            f"<td class='mono-num'>{vyhod['pocet_sudych']}/6</td>"
            f"<td>{stav}</td></tr>"
        )
    return "".join(radky)


_POPISKY_ROLI = {"trojice": "Trojice", "dvojice": "Dvojice", "solo": "Sólo", "doplnek": "Doplněk"}


def _radky_tiketu_rozepsane(tikety, vyhodnoceni, cela_skupina, triplet, pary, solo):
    """Jako _radky_tiketu, ale navíc u každého tiketu rozepíše, která čísla
    patří k trojici/dvojici/sólu z původní skupiny, a která čísla z celé
    skupiny se do tohoto tiketu nevešla. U osamocené 'dvojice' (kdy druhý
    člen páru je v ticketu schovaný pod jinou rolí, nebo v ticketu vůbec
    není) se navíc dopíše, s kým je číslo spárované."""
    role_mapa = _role_mapa(triplet, pary, solo)

    # partner_mapa: číslo (s rolí 'dvojice') -> jeho pár. Druhý člen páru,
    # pokud je "obsazený" trojicí, si roli 'dvojice' nedostane (viz _role_mapa),
    # takže se nikdy neobjeví jako duplicitní vlastní položka.
    partner_mapa = {}
    for pair in pary:
        a, b = pair[0], pair[1]
        if role_mapa.get(a) == "dvojice":
            partner_mapa[a] = b
        if role_mapa.get(b) == "dvojice":
            partner_mapa[b] = a

    cela_mnozina = set(cela_skupina)
    radky = []
    for tiket, vyhod in zip(tikety, vyhodnoceni):
        tiket_serazeny = sorted(tiket)
        tiket_mnozina = set(tiket)
        chybi = sorted(cela_mnozina - tiket_mnozina)

        podle_role = {}
        for n in tiket_serazeny:
            role = role_mapa.get(n, "doplnek")
            podle_role.setdefault(role, []).append(n)

        casti_struktury = []
        for role_klic in ("trojice", "dvojice", "solo", "doplnek"):
            if role_klic not in podle_role:
                continue
            cisla_v_roli = podle_role[role_klic]

            if role_klic == "dvojice":
                zobrazene = []
                for n in cisla_v_roli:
                    partner = partner_mapa.get(n)
                    partner_role = role_mapa.get(partner)
                    if partner_role == "dvojice":
                        # běžný úplný pár - i partner má roli 'dvojice'
                        if partner in tiket_mnozina:
                            if n < partner:
                                zobrazene.append(f"{n:02d}+{partner:02d}")
                            # else: párovo číslo (menší) uz pridalo spolecny zaznam
                        else:
                            zobrazene.append(f"{n:02d} (pár s {partner:02d}, chybí)")
                    else:
                        # partner má jinou roli (typicky trojici) - nikdy se
                        # neobjeví v cisla_v_roli, takže ho zpracujeme vždy
                        if partner in tiket_mnozina:
                            zobrazene.append(f"{n:02d} (pár s {partner:02d}, v trojici)")
                        else:
                            zobrazene.append(f"{n:02d} (pár s {partner:02d}, chybí)")
                cisla_role_txt = ", ".join(zobrazene)
            else:
                cisla_role_txt = ", ".join(f"{n:02d}" for n in cisla_v_roli)

            casti_struktury.append(f"{_POPISKY_ROLI[role_klic]}: {cisla_role_txt}")
        struktura_txt = " · ".join(casti_struktury)

        chybi_txt = ", ".join(f"{n:02d}" for n in chybi) if chybi else "–"
        cisla_txt = " ".join(f"{n:02d}" for n in tiket_serazeny)
        stav = (
            '<span class="stav-ano">vyvážený</span>'
            if vyhod["vyvazeny"]
            else '<span class="stav-ne">–</span>'
        )
        radky.append(
            f"<tr><td class='mono-num'>{cisla_txt}</td>"
            f"<td>{struktura_txt}</td>"
            f"<td class='mono-num'>{chybi_txt}</td>"
            f"<td class='mono-num'>{vyhod['soucet']}</td>"
            f"<td class='mono-num'>{vyhod['pocet_sudych']}/6</td>"
            f"<td>{stav}</td></tr>"
        )
    return "".join(radky)


analyza_ok = False
script_dir = os.path.dirname(os.path.abspath(__file__))

try:
    data_path = os.path.join(script_dir, "maxa_full_chronological.json")
    html_path = os.path.join(script_dir, "maxa_report.html")

    print(f"[STAV] 1. Načítám datový soubor z: {data_path}")
    with open(data_path, "r", encoding="utf-8-sig") as file:
        data = json.load(file)

    raw_draws = list(data.get("draws", []))
    raw_times = list(data.get("times", []))
    raw_dates = list(data.get("dates", []))

    # --- doplnění nových tahů z maxa_recent.json (viz DOPLNIT_Z_RECENT) ---
    doplneno_z_recent = 0
    doplneno_txt = ""
    recent_path = os.path.join(script_dir, RECENT_SOUBOR)
    if DOPLNIT_Z_RECENT and os.path.exists(recent_path):
        try:
            with open(recent_path, "r", encoding="utf-8-sig") as _f:
                _rec = json.load(_f)
            _rd, _rt, _rx = _rec.get("draws", []), _rec.get("times", []), _rec.get("dates", [])
            if not (len(_rd) == len(_rt) == len(_rx) > 0) or len(raw_draws) == 0 or not (
                    len(raw_draws) == len(raw_times) == len(raw_dates)):
                print(f"[VAROVÁNÍ] {RECENT_SOUBOR}: chybí data/časy/datumy nebo se nesedí délky — nesloučeno.")
            else:
                _klic = lambda d, t, x: (d, t, tuple(sorted(int(n) for n in x)))
                _rk = [_klic(d, t, x) for x, t, d in zip(_rd, _rt, _rx)]
                _fk_last = _klic(raw_dates[-1], raw_times[-1], raw_draws[-1])
                if _fk_last in _rk:
                    _pos = _rk.index(_fk_last)
                    _ov = _pos + 1
                    _tail = [_klic(raw_dates[-_ov + i], raw_times[-_ov + i], raw_draws[-_ov + i]) for i in range(_ov)] \
                        if len(raw_draws) >= _ov else None
                    if _tail is not None and _tail == _rk[:_ov]:
                        _nove = list(zip(_rd, _rt, _rx))[_ov:]
                        for _x, _t, _d in [(a, b, c) for (a, b, c) in _nove]:
                            raw_draws.append(sorted(int(n) for n in _x))
                            raw_times.append(_t)
                            raw_dates.append(_d)
                        doplneno_z_recent = len(_nove)
                        print(f"[STAV] 1b. Z {RECENT_SOUBOR} doplněno {doplneno_z_recent} nových tahů "
                              f"(překryv {_ov} tahů se shodoval"
                              + (f"; nově {_nove[0][2]} až {_nove[-1][2]}" if _nove else "") + ").")
                    else:
                        print(f"[VAROVÁNÍ] {RECENT_SOUBOR}: překrývající se tahy se neshodují s hlavním souborem — nesloučeno.")
                elif _rd and _rx[-1] <= raw_dates[-1]:
                    print(f"[STAV] 1b. {RECENT_SOUBOR} neobsahuje nic novějšího než {raw_dates[-1]} — nic k doplnění.")
                else:
                    print(f"[VAROVÁNÍ] {RECENT_SOUBOR}: poslední tah hlavního souboru ({raw_dates[-1]}) v něm není — "
                          f"mezi soubory může být mezera, nesloučeno. Spusť scraper pro celou historii.")
        except Exception as _e:
            print(f"[VAROVÁNÍ] {RECENT_SOUBOR}: nepodařilo se načíst/sloučit ({_e}) — pokračuji bez něj.")
    if doplneno_z_recent:
        doplneno_txt = f", z toho {doplneno_z_recent} doplněno ze souboru {RECENT_SOUBOR}"
    valid_draws = []
    valid_times = []
    valid_dates = []
    for idx, draw in enumerate(raw_draws):
        if isinstance(draw, list) and len(draw) == 6:
            valid_draws.append(sorted(int(n) for n in draw))
            valid_times.append(raw_times[idx] if idx < len(raw_times) else None)
            valid_dates.append(raw_dates[idx] if idx < len(raw_dates) else None)

    # den v týdnu pro každý tah (None, pokud datum chybí nebo je ve špatném formátu)
    DNY_V_TYDNU_CZ = {
        "Monday": "pondělí", "Tuesday": "úterý", "Wednesday": "středa",
        "Thursday": "čtvrtek", "Friday": "pátek", "Saturday": "sobota", "Sunday": "neděle",
    }
    valid_dny_v_tydnu = []
    for d in valid_dates:
        den_cz = None
        if d:
            try:
                den_cz = DNY_V_TYDNU_CZ[datetime.strptime(d, "%Y-%m-%d").strftime("%A")]
            except (ValueError, KeyError):
                den_cz = None
        valid_dny_v_tydnu.append(den_cz)

    recent_first_matrix = valid_draws[::-1]
    total_draws = len(recent_first_matrix)
    print(f"[STAV] 2. Úspěšně dekódováno {total_draws} kompletních tahů.")

    if total_draws == 0:
        raise ValueError("V datovém souboru nebyl nalezen žádný platný tah (6 čísel).")

    # 1. LIVE POSLEDNÍ TAH V SOUBORU
    posledni_cisla_txt = ", ".join(map(str, valid_draws[-1])) if valid_draws else "Nenalezena"

    # 2. LIVE FREKVENCE A PRODLEVY (GAPS) ČÍSEL
    counts_dict, global_hot, delayed_numbers, gaps_dict = spocti_frekvence_a_gapy(recent_first_matrix)

    # 2b. CHÍ-KVADRÁT TEST ROVNOMĚRNOSTI ROZDĚLENÍ ČÍSEL
    # H0: všech 49 čísel má stejnou pravděpodobnost výskytu (loterie je fér).
    print("[STAV] 2b. Počítám chí-kvadrát test rovnoměrnosti rozdělení čísel...")
    ocekavana_cetnost = total_draws * 6 / 49.0
    chi2_stat = sum(
        (counts_dict.get(n, 0) - ocekavana_cetnost) ** 2 / ocekavana_cetnost
        for n in range(1, 50)
    )
    stupne_volnosti = 49 - 1
    chi2_p = chi2_p_hodnota_loterie(chi2_stat)

    odchylky = sorted(
        ((n, counts_dict.get(n, 0) - ocekavana_cetnost) for n in range(1, 50)),
        key=lambda x: x[1],
        reverse=True,
    )
    nejvic_nadprumerna = odchylky[:3]
    nejvic_podprumerna = odchylky[-3:]

    print(f" -> Očekávaná četnost na číslo: {ocekavana_cetnost:.1f} (při {total_draws} tazích)")
    print(f" -> Chí-kvadrát statistika: {chi2_stat:.2f} (df={stupne_volnosti})")
    print(f" -> p-hodnota: {chi2_p:.4f}")
    if chi2_p < 0.05:
        chi2_zaver = (
            "Statisticky významná odchylka od rovnoměrnosti (p<0,05) — "
            "stojí za hlubší prověření, ale u velkého počtu testovaných čísel "
            "může jít i o náhodu (problém mnohonásobného testování)."
        )
    else:
        chi2_zaver = (
            "Žádný statisticky významný důkaz nerovnoměrnosti (p≥0,05) — "
            "rozdělení čísel odpovídá tomu, co bychom čekali od fér loterie."
        )
    print(f" -> Závěr: {chi2_zaver}")
    print(f" -> Nejvíce nadprůměrná čísla: {[(n, round(d,1)) for n, d in nejvic_nadprumerna]}")
    print(f" -> Nejvíce podprůměrná čísla: {[(n, round(d,1)) for n, d in nejvic_podprumerna]}")
    print("-" * 60)

    # 2c. TESTY NEZÁVISLOSTI MEZI PO SOBĚ JDOUCÍMI TAHY
    # H0: pořadí tahů v čase nenese žádnou informaci (každý tah nezávislý na předchozím).
    print("[STAV] 2c. Počítám testy nezávislosti mezi po sobě jdoucími tahy...")

    medianovy_soucet = statistics.median(sum(draw) for draw in valid_draws)
    binarni_sekvence = [1 if sum(draw) >= medianovy_soucet else 0 for draw in valid_draws]
    vysledek_runs = runs_test(binarni_sekvence)

    if vysledek_runs is not None:
        pocet_serii, ocekavane_serie, _, z_runs, p_runs = vysledek_runs
        if p_runs < 0.05:
            runs_zaver = (
                "Statisticky významné odchýlení od nahodilosti (p<0,05) — série nadprůměrných/"
                "podprůměrných součtů se shlukují jinak, než by u nezávislých tahů měly."
            )
        else:
            runs_zaver = (
                "Žádný statisticky významný důkaz shlukování (p≥0,05) — pořadí tahů podle "
                "součtu vypadá nahodile, jak by mělo u nezávislých losování."
            )
        print(f" -> Test sérií (runs test) na součtu tahu: R={pocet_serii}, E[R]={ocekavane_serie:.1f}, "
              f"z={z_runs:.2f}, p={p_runs:.4f}")
        print(f" -> Závěr: {runs_zaver}")
    else:
        pocet_serii = ocekavane_serie = z_runs = None
        p_runs = 1.0
        runs_zaver = "Test sérií nešlo provést (nedostatek dat)."
        print(f" -> {runs_zaver}")

    vysledek_lag1 = test_zavislosti_sousednich_tahu(valid_draws)
    if vysledek_lag1 is not None:
        if vysledek_lag1["p"] < 0.05:
            lag1_zaver = (
                "Statisticky významná odchylka (p<0,05) — počet společných čísel mezi po sobě "
                "jdoucími tahy neodpovídá tomu, co by dala čistá nezávislost."
            )
        else:
            lag1_zaver = (
                "Žádný statisticky významný důkaz závislosti (p≥0,05) — předchozí tah nenese "
                "žádnou zjistitelnou informaci o tom dalším, jak by mělo být u fér loterie."
            )
        print(f" -> Test závislosti sousedních tahů: průměrný překryv={vysledek_lag1['prumerny_prekryv']:.3f} "
              f"(očekáváno {vysledek_lag1['ocekavany_prekryv']:.3f}), chí²={vysledek_lag1['chi2']:.2f}, "
              f"df={vysledek_lag1['df']}, p={vysledek_lag1['p']:.4f}")
        print(f" -> Závěr: {lag1_zaver}")
    else:
        lag1_zaver = "Test závislosti sousedních tahů nešlo provést (nedostatek dat)."
        print(f" -> {lag1_zaver}")
    print("-" * 60)

    # 2d. STATISTIKA SOUSEDÍCÍCH (PO SOBĚ JDOUCÍCH) ČÍSEL V TAZÍCH
    # Kolik tahů obsahuje dvojici čísel lišící se přesně o 1 (např. 23,24) —
    # a jak se to shoduje s přesným kombinatorickým očekáváním u fér loterie.
    print("[STAV] 2d. Počítám statistiku sousedících (po sobě jdoucích) čísel...")
    vysledek_sousede = test_sousedicich_cisel(valid_draws)
    if vysledek_sousede["p"] < 0.05:
        sousede_zaver = (
            "Statisticky významná odchylka (p<0,05) — podíl tahů se sousedícími čísly "
            "neodpovídá tomu, co by dala čistá kombinatorika."
        )
    else:
        sousede_zaver = (
            "Žádný statisticky významný důkaz odchylky (p≥0,05) — podíl tahů se sousedícími "
            "čísly odpovídá přesnému kombinatorickému očekávání u fér loterie."
        )
    print(f" -> Teoretická pravděpodobnost aspoň jedné sousední dvojice v tahu: "
          f"{vysledek_sousede['p_aspon_jeden_teor']:.4f} ({vysledek_sousede['p_aspon_jeden_teor']*100:.1f} %)")
    print(f" -> Pozorováno v historii: {vysledek_sousede['tahu_s_alespon_jednim']}/{vysledek_sousede['n']} tahů "
          f"({vysledek_sousede['podil_pozorovany']*100:.1f} %)")
    print(f" -> Očekávaný počet sousedních dvojic na tah: {vysledek_sousede['ocekavany_pocet_dvojic_na_tah']:.3f} "
          f"| pozorováno: {vysledek_sousede['prumerny_pocet_dvojic_pozorovany']:.3f}")
    print(f" -> chí²={vysledek_sousede['chi2']:.2f}, df=1, p={vysledek_sousede['p']:.4f}")
    print(f" -> Závěr: {sousede_zaver}")
    print("-" * 60)

    # 2e. ROZBOR ODPOLEDNÍCH A VEČERNÍCH TAHŮ (nízká 1-24 vs. vysoká 25-49)
    print("[STAV] 2e. Rozbor odpoledních a večerních tahů (nízká 1-24 vs. vysoká 25-49)...")
    vysledek_cas = rozbor_odpoledne_vecer(valid_draws, valid_times)
    if vysledek_cas is not None:
        if vysledek_cas["p"] < 0.05:
            cas_zaver = (
                "Statisticky významný rozdíl (p<0,05) mezi odpoledními a večerními tahy v podílu "
                "nízkých/vysokých čísel — stojí za hlubší prověření (u fér loterie by čas losování "
                "neměl s rozsahem čísel souviset)."
            )
        else:
            cas_zaver = (
                "Žádný statisticky významný rozdíl (p≥0,05) mezi odpoledními a večerními tahy — "
                "podíl nízkých/vysokých čísel je v obou časech srovnatelný, jak by mělo být u "
                "fér loterie."
            )
        o = vysledek_cas["odpoledne"]
        v = vysledek_cas["vecer"]
        print(f" -> Odpoledne ({o['tahy']} tahů): nízká (1-24) {o['nizka']}× "
              f"({vysledek_cas['odpoledne_podil_nizka']*100:.1f} %), vysoká (25-49) {o['vysoka']}×")
        print(f" -> Večer ({v['tahy']} tahů): nízká (1-24) {v['nizka']}× "
              f"({vysledek_cas['vecer_podil_nizka']*100:.1f} %), vysoká (25-49) {v['vysoka']}×")
        print(f" -> chí²={vysledek_cas['chi2']:.2f}, df=1, p={vysledek_cas['p']:.4f}")
        print(f" -> Závěr: {cas_zaver}")
    else:
        cas_zaver = "Rozbor nešlo provést - data neobsahují (validní) informaci o čase losování (odpoledne/večer)."
        print(f" -> {cas_zaver}")
    print("-" * 60)

    # 2f. ROZŠÍŘENÁ AUTOKORELACE (LAG 1 AŽ N)
    # Ovlivňuje tah před `lag` losováními ten dnešní? Stejná hypergeometrická
    # logika jako lag-1 test výše, jen pro víc časových odstupů najednou.
    print("[STAV] 2f. Počítám rozšířenou autokorelaci (lag 1 až N)...")
    MAX_LAG = max(1, min(10, total_draws // 100))
    vysledky_lag = []
    for lag in range(1, MAX_LAG + 1):
        vysledek_l = test_zavislosti_sousednich_tahu(valid_draws, lag=lag)
        if vysledek_l is not None:
            vysledky_lag.append(vysledek_l)
            print(f" -> lag={lag}: průměrný překryv={vysledek_l['prumerny_prekryv']:.3f} "
                  f"(očekáváno {vysledek_l['ocekavany_prekryv']:.3f}), "
                  f"chí²={vysledek_l['chi2']:.2f}, p={vysledek_l['p']:.4f}")
    print("-" * 60)

    # 2g. MARKOVŮV ŘETĚZEC 1. ŘÁDU (tranziční matice mezi tahy)
    print("[STAV] 2g. Počítám Markovův řetězec 1. řádu (přechody mezi tahy)...")
    vysledky_markov, vsechny_prechody_markov = test_markov_1_radu(valid_draws)
    if vysledky_markov:
        p_hodnoty_markov = [(f"číslo {v['cislo']:02d}", v["p"]) for v in vysledky_markov]
        bh_markov = benjamini_hochberg(p_hodnoty_markov)
        pocet_vyznamnych_markov_pred = sum(1 for _, p in p_hodnoty_markov if p < 0.05)
        pocet_vyznamnych_markov_po = sum(1 for r in bh_markov if r["vyznamne"])
        print(f" -> Otestováno čísel (dost příležitostí): {len(vysledky_markov)}")
        print(f" -> Významných PŘED korekcí: {pocet_vyznamnych_markov_pred} "
              f"| PO korekci (BH): {pocet_vyznamnych_markov_po}")
        print(f" -> Pozorováno {len(vsechny_prechody_markov)} různých konkrétních přechodů n→m celkem.")
        print(" -> Nejčastější konkrétní přechody (popisně, netestováno samostatně):")
        for (n_odkud, m_kam), pocet in vsechny_prechody_markov[:5]:
            print(f"    {n_odkud:02d} -> {m_kam:02d}: {pocet}×")
    else:
        bh_markov = []
        pocet_vyznamnych_markov_pred = pocet_vyznamnych_markov_po = 0
        print(" -> Nedostatek dat pro spolehlivý Markovův test.")
    print("-" * 60)

    # 2g_cas. MARKOVŮV ŘETĚZEC ZVLÁŠŤ PRO ODPOLEDNE A VEČER
    # Stejný test jako výše (2g), ale namísto jednoho řetězce napříč VŠEMI
    # tahy chronologicky (který mísí přechody odpoledne->večer, večer->
    # ->odpoledne a občas i odpoledne->odpoledne o svátcích) se historie
    # rozdělí na dva SAMOSTATNÉ řetězce — jen odpolední tahy chronologicky
    # za sebou, a jen večerní tahy chronologicky za sebou. Otázka: liší se
    # "co typicky následuje po čísle X" mezi odpoledním a večerním řetězcem,
    # nebo je to jedno a to samé?
    print("[STAV] 2g_cas. Počítám Markovův řetězec zvlášť pro odpoledne/večer...")
    odpoledne_chrono = [d for d, t in zip(valid_draws, valid_times) if t == "odpoledne"]
    vecer_chrono = [d for d, t in zip(valid_draws, valid_times) if t == "vecer"]

    vysledky_markov_cas = {}
    for nazev_casu, chrono_data in [("odpoledne", odpoledne_chrono), ("vecer", vecer_chrono)]:
        vysledky_m, prechody_m = test_markov_1_radu(chrono_data)
        if vysledky_m:
            p_hodnoty_m = [(f"číslo {v['cislo']:02d}", v["p"]) for v in vysledky_m]
            bh_m = benjamini_hochberg(p_hodnoty_m)
            pred_m = sum(1 for _, p in p_hodnoty_m if p < 0.05)
            po_m = sum(1 for r in bh_m if r["vyznamne"])
            top5_m = prechody_m[:5]
            vysledky_markov_cas[nazev_casu] = {
                "pocet_tahu": len(chrono_data), "otestovano": len(vysledky_m),
                "pred": pred_m, "po": po_m, "top5": top5_m, "vsechny_prechody": prechody_m,
                "vysledky_m": vysledky_m,
            }
            print(f" -> {nazev_casu}: {len(chrono_data)} tahů, otestováno {len(vysledky_m)} čísel, "
                  f"významných před={pred_m}/po={po_m}")
            print(f"    nejčastější přechody: " + ", ".join(f"{n:02d}->{m:02d} ({p}x)" for (n, m), p in top5_m))
        else:
            vysledky_markov_cas[nazev_casu] = None
            print(f" -> {nazev_casu}: nedostatek dat pro Markovův test.")

    # Popisné srovnání: liší se TOP přechod mezi odpoledním a večerním řetězcem?
    if vysledky_markov_cas.get("odpoledne") and vysledky_markov_cas.get("vecer"):
        top_odpoledne = vysledky_markov_cas["odpoledne"]["top5"][0] if vysledky_markov_cas["odpoledne"]["top5"] else None
        top_vecer = vysledky_markov_cas["vecer"]["top5"][0] if vysledky_markov_cas["vecer"]["top5"] else None
        if top_odpoledne and top_vecer:
            stejny_top = top_odpoledne[0] == top_vecer[0]
            print(f" -> Nejčastější přechod se " + ("SHODUJE" if stejny_top else "LIŠÍ")
                  + f" mezi odpolednem ({top_odpoledne[0][0]:02d}->{top_odpoledne[0][1]:02d}) "
                  f"a večerem ({top_vecer[0][0]:02d}->{top_vecer[0][1]:02d}).")
    print("-" * 60)

    # 2g_epoch. MARKOVŮV ŘETĚZEC PODLE EPOCH — srovnání s celou historií
    # Historie se rozdělí na POCET_EPOCH_PRECHODY chronologických epoch
    # (stejná metoda jako u "Trend výskytu jednotlivých čísel v čase") a
    # Markovův řetězec se spočítá ZVLÁŠŤ pro každou epochu (čerstvě, žádné
    # sdílené globální seznamy mezi epochami — na rozdíl od dřívějšího
    # problému u "Porovnání epoch" tady žádná kontaminace nehrozí). Pak se
    # pro každé číslo porovná, jestli jeho NEJSILNĚJŠÍ přechod v jednotlivých
    # epochách odpovídá tomu, co vychází z CELÉ historie, nebo se v čase mění.
    print("[STAV] 2g_epoch. Počítám Markovův řetězec podle epoch (srovnání s historií)...")
    n_epoch = len(valid_draws)
    if n_epoch >= POCET_EPOCH_PRECHODY * 200:
        velikost_epochy = n_epoch // POCET_EPOCH_PRECHODY
        hranice_epoch = [
            (i, min(i + velikost_epochy, n_epoch))
            for i in range(0, velikost_epochy * POCET_EPOCH_PRECHODY, velikost_epochy)
        ]
        # zbylé tahy (pokud n_epoch není dělitelné beze zbytku) připojíme k poslední epoše
        if hranice_epoch[-1][1] < n_epoch:
            hranice_epoch[-1] = (hranice_epoch[-1][0], n_epoch)

        vysledky_epoch_prechody = []
        shoda_s_historii_pocitadlo = {}  # cislo -> pocet epoch, kde se TOP prechod shoduje se ZBYTKEM historie
        for idx_epochy, (start_e, konec_e) in enumerate(hranice_epoch, 1):
            epocha_draws = valid_draws[start_e:konec_e]
            # DŮLEŽITÉ: baseline je ZBYTEK historie BEZ téhle epochy (leave-one-epoch-out),
            # ne celá historie — ta by epochu obsahovala jako svou podmnožinu a "shoda"
            # by pak byla mechanicky nafouklá (epocha by se částečně srovnávala sama se sebou).
            zbytek_historie = valid_draws[:start_e] + valid_draws[konec_e:]

            vysledky_e, prechody_e = test_markov_1_radu(epocha_draws)
            _, prechody_zbytek = test_markov_1_radu(zbytek_historie)

            top_prechod_epochy = {}
            for (n_odkud, m_kam), pocet in prechody_e:
                if n_odkud not in top_prechod_epochy:
                    top_prechod_epochy[n_odkud] = (m_kam, pocet)
            top_prechod_zbytek = {}
            for (n_odkud, m_kam), pocet in prechody_zbytek:
                if n_odkud not in top_prechod_zbytek:
                    top_prechod_zbytek[n_odkud] = (m_kam, pocet)

            pocet_shod = 0
            pocet_srovnatelnych = 0
            for cislo_c, (m_zbytek, _) in top_prechod_zbytek.items():
                if cislo_c in top_prechod_epochy:
                    pocet_srovnatelnych += 1
                    if top_prechod_epochy[cislo_c][0] == m_zbytek:
                        pocet_shod += 1
                        shoda_s_historii_pocitadlo[cislo_c] = shoda_s_historii_pocitadlo.get(cislo_c, 0) + 1

            if vysledky_e:
                p_hodnoty_e = [(f"číslo {v['cislo']:02d}", v["p"]) for v in vysledky_e]
                bh_e = benjamini_hochberg(p_hodnoty_e)
                pred_e = sum(1 for _, p in p_hodnoty_e if p < 0.05)
                po_e = sum(1 for r in bh_e if r["vyznamne"])
            else:
                pred_e = po_e = 0

            vysledky_epoch_prechody.append({
                "epocha": idx_epochy, "pocet_tahu": len(epocha_draws),
                "otestovano": len(vysledky_e), "pred": pred_e, "po": po_e,
                "shoda_s_historii": pocet_shod, "srovnatelnych": pocet_srovnatelnych,
            })
            print(f" -> Epocha {idx_epochy}/{len(hranice_epoch)} ({len(epocha_draws)} tahů): "
                  f"otestováno {len(vysledky_e)}, významných před/po={pred_e}/{po_e}, "
                  f"TOP přechod shodný se zbytkem historie u {pocet_shod}/{pocet_srovnatelnych} čísel "
                  f"(nezávislé srovnání, epocha vyloučena ze zbytku)")

        # kolik by se shod čekalo čistě náhodou (48 možných cílů na číslo)
        ocekavana_nahodna_shoda = 49 / 48
        cisla_stabilni_prechod = sorted(
            [(c, n) for c, n in shoda_s_historii_pocitadlo.items() if n == len(hranice_epoch)],
            key=lambda x: x[0]
        )
        print(f" -> Čistě náhodou by se čekalo ~{ocekavana_nahodna_shoda:.1f} shod na epochu (z 49 čísel, 48 možných cílů).")
        print(f" -> Čísel se STEJNÝM top přechodem ve VŠECH {len(hranice_epoch)} epochách i jejich "
              f"nezávislém zbytku historie: {len(cisla_stabilni_prechod)}/49"
              + (f" — {[c for c, _ in cisla_stabilni_prechod]}" if cisla_stabilni_prechod else ""))
    else:
        hranice_epoch = []
        vysledky_epoch_prechody = []
        shoda_s_historii_pocitadlo = {}
        cisla_stabilni_prechod = []
        ocekavana_nahodna_shoda = None
        print(" -> Nedostatek dat pro epochové srovnání Markov přechodů.")
    print("-" * 60)

    # 2g_den. NEZÁVISLOST DNE V TÝDNU (A MĚSÍCE) NA VYTAŽENÝCH ČÍSLECH
    # Jeden globální kontingenční chí-kvadrát test na kategorii (7 dnů v týdnu,
    # 12 měsíců) — ne 7/12 samostatných testů, které by trpěly stejným
    # mnohonásobným testováním jako jinde v reportu.
    # 2g_cas_frekvence. NEZÁVISLOST ČASU DNE (ODPOLEDNE/VEČER) NA ČÍSLECH
    # Doplněk k Markov přechodům podle času (2g_cas) — tady se netestuje
    # "co následuje po čísle", ale rovnou "liší se FREKVENCE čísel mezi
    # odpolednem a večerem?" Jeden globální kontingenční chí-kvadrát test
    # (stejná metoda jako u dne v týdnu/měsíce), plus konkrétní top 5 čísel
    # pro každý čas.
    print("[STAV] 2g_cas_frekvence. Počítám nezávislost času dne (odpoledne/večer) na číslech...")
    CAS_RADKY_CZ = ["odpoledne", "vecer"]
    vysledek_cas_frekvence = test_nezavislosti_kategorie_cisla(valid_draws, valid_times, CAS_RADKY_CZ)
    if vysledek_cas_frekvence is not None:
        print(f" -> Odpoledne/večer × číslo: chí²={vysledek_cas_frekvence['chi2']:.2f}, "
              f"df={vysledek_cas_frekvence['df']}, p={vysledek_cas_frekvence['p']:.4f}")
        for cas in CAS_RADKY_CZ:
            print(f"    {cas}: {vysledek_cas_frekvence['tahu_v_kategorii'][cas]} tahů")

    pocty_podle_casu = {"odpoledne": {c: 0 for c in range(1, 50)}, "vecer": {c: 0 for c in range(1, 50)}}
    for draw, cas in zip(valid_draws, valid_times):
        if cas in pocty_podle_casu:
            for c in draw:
                pocty_podle_casu[cas][c] += 1
    top5_odpoledne_frekvence = sorted(pocty_podle_casu["odpoledne"].items(), key=lambda x: -x[1])[:5]
    top5_vecer_frekvence = sorted(pocty_podle_casu["vecer"].items(), key=lambda x: -x[1])[:5]
    print(" -> Top 5 nejčastějších čísel odpoledne: "
          + ", ".join(f"{c:02d} ({n}×)" for c, n in top5_odpoledne_frekvence))
    print(" -> Top 5 nejčastějších čísel večer: "
          + ", ".join(f"{c:02d} ({n}×)" for c, n in top5_vecer_frekvence))
    print("-" * 60)

    print("[STAV] 2g_den. Počítám nezávislost dne v týdnu / měsíce na vytažených číslech...")
    DNY_RADKY_CZ = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]
    if any(valid_dny_v_tydnu):
        vysledek_den_v_tydnu = test_nezavislosti_kategorie_cisla(valid_draws, valid_dny_v_tydnu, DNY_RADKY_CZ)
    else:
        vysledek_den_v_tydnu = None

    if vysledek_den_v_tydnu is not None:
        print(f" -> Den v týdnu × číslo: chí²={vysledek_den_v_tydnu['chi2']:.2f}, "
              f"df={vysledek_den_v_tydnu['df']}, p={vysledek_den_v_tydnu['p']:.4f}")
        for den in DNY_RADKY_CZ:
            print(f"    {den}: {vysledek_den_v_tydnu['tahu_v_kategorii'][den]} tahů")
    else:
        print(" -> Nedostatek dat o datech tahů pro test dne v týdnu (chybí pole 'dates' ve vstupu).")

    # Top 5 nejčastějších čísel PRO KAŽDÝ DEN — čistě popisné! Test výše
    # (p={vysledek_den_v_tydnu['p'] if dostupné}) ukázal, že mezi dnem a
    # čísly NENÍ statisticky významná souvislost, takže tyhle žebříčky jsou
    # v podstatě jen šum a mezi dny by se měly hodně překrývat — nejde o
    # "šťastná čísla", jen o to, co historicky náhodou nejčastěji padlo v
    # ten který den.
    top5_podle_dne = {}
    if vysledek_den_v_tydnu is not None:
        for den in DNY_RADKY_CZ:
            pocty_den = {c: 0 for c in range(1, 50)}
            for draw, d in zip(valid_draws, valid_dny_v_tydnu):
                if d == den:
                    for cislo in draw:
                        pocty_den[cislo] += 1
            top5 = sorted(pocty_den.items(), key=lambda x: -x[1])[:5]
            top5_podle_dne[den] = top5
        print(" -> Top 5 nejčastějších čísel podle dne (čistě popisné, bez statistické významnosti):")
        for den in DNY_RADKY_CZ:
            txt = ", ".join(f"{c:02d} ({n}×)" for c, n in top5_podle_dne[den])
            print(f"    {den}: {txt}")

    valid_mesice = []
    for d in valid_dates:
        mesic = None
        if d:
            try:
                mesic = datetime.strptime(d, "%Y-%m-%d").month
            except ValueError:
                mesic = None
        valid_mesice.append(mesic)
    MESICE_RADKY = list(range(1, 13))
    MESICE_NAZVY_CZ = ["leden", "únor", "březen", "duben", "květen", "červen",
                        "červenec", "srpen", "září", "říjen", "listopad", "prosinec"]
    if any(valid_mesice):
        vysledek_mesic = test_nezavislosti_kategorie_cisla(valid_draws, valid_mesice, MESICE_RADKY)
    else:
        vysledek_mesic = None

    if vysledek_mesic is not None:
        print(f" -> Měsíc × číslo: chí²={vysledek_mesic['chi2']:.2f}, "
              f"df={vysledek_mesic['df']}, p={vysledek_mesic['p']:.4f}")
    else:
        print(" -> Nedostatek dat o datech tahů pro test měsíce.")
    print("-" * 60)

    # 2g_rok. NEZÁVISLOST KALENDÁŘNÍHO ROKU NA VYTAŽENÝCH ČÍSLECH
    # Jiné dělení než "epochy" (ty jsou podle POČTU tahů, ne podle
    # skutečného kalendáře) — tady jde o to, jestli se čísla liší mezi
    # jednotlivými KALENDÁŘNÍMI ROKY. Jeden globální kontingenční test
    # (roky × číslo), plus samostatný chí-kvadrát test rovnoměrnosti PRO
    # KAŽDÝ ROK ZVLÁŠŤ (s BH korekcí napříč roky) — ukáže, jestli nějaký
    # konkrétní rok vybočuje, i když je celkový test v pořádku.
    print("[STAV] 2g_rok. Počítám nezávislost kalendářního roku na vytažených číslech...")
    valid_roky = []
    for d in valid_dates:
        rok = None
        if d:
            try:
                rok = datetime.strptime(d, "%Y-%m-%d").year
            except ValueError:
                rok = None
        valid_roky.append(rok)

    if any(valid_roky):
        roky_radky = sorted(set(r for r in valid_roky if r is not None))
        vysledek_rok = test_nezavislosti_kategorie_cisla(valid_draws, valid_roky, roky_radky)
    else:
        roky_radky = []
        vysledek_rok = None

    if vysledek_rok is not None:
        print(f" -> Rok × číslo: chí²={vysledek_rok['chi2']:.2f}, df={vysledek_rok['df']}, p={vysledek_rok['p']:.4f}")

        # -- samostatný chí-kvadrát test rovnoměrnosti PRO KAŽDÝ ROK ZVLÁŠŤ --
        vysledky_rok_jednotlive = []
        for rok in roky_radky:
            draws_roku = [d for d, r in zip(valid_draws, valid_roky) if r == rok]
            if len(draws_roku) < 30:
                continue
            pocty_roku = {c: 0 for c in range(1, 50)}
            for draw in draws_roku:
                for c in draw:
                    pocty_roku[c] += 1
            ocekavano_roku = len(draws_roku) * 6 / 49
            chi2_roku = sum((pocty_roku[c] - ocekavano_roku) ** 2 / ocekavano_roku for c in range(1, 50))
            p_roku = chi2_p_hodnota_loterie(chi2_roku)
            vysledky_rok_jednotlive.append({
                "rok": rok, "pocet_tahu": len(draws_roku), "chi2": chi2_roku, "p": p_roku,
            })

        if vysledky_rok_jednotlive:
            p_hodnoty_rok = [(str(v["rok"]), v["p"]) for v in vysledky_rok_jednotlive]
            bh_rok = benjamini_hochberg(p_hodnoty_rok)
            bh_rok_lookup = {r["nazev"]: r for r in bh_rok}
            for v in vysledky_rok_jednotlive:
                r_bh = bh_rok_lookup.get(str(v["rok"]))
                v["p_upravene"] = r_bh["p_upravena"] if r_bh else None
                v["vyznamne"] = r_bh["vyznamne"] if r_bh else False
            pocet_vyznamnych_roku_pred = sum(1 for v in vysledky_rok_jednotlive if v["p"] < 0.05)
            pocet_vyznamnych_roku_po = sum(1 for v in vysledky_rok_jednotlive if v["vyznamne"])
            print(f" -> Jednotlivé roky: otestováno {len(vysledky_rok_jednotlive)}, "
                  f"významných před korekcí={pocet_vyznamnych_roku_pred}, po korekci={pocet_vyznamnych_roku_po}")
            for v in sorted(vysledky_rok_jednotlive, key=lambda x: x["p"])[:5]:
                print(f"    rok {v['rok']}: {v['pocet_tahu']} tahů, chí²={v['chi2']:.2f}, "
                      f"p={v['p']:.4f}, p(BH)={v['p_upravene']:.4f}")
    else:
        vysledky_rok_jednotlive = []
        print(" -> Nedostatek dat o datech tahů pro test roku.")
    print("-" * 60)

    # 2g_svatek. NEZÁVISLOST SVÁTEK/BĚŽNÝ DEN NA VYTAŽENÝCH ČÍSLECH
    # Víme, že o svátcích (24.-26.12., 31.12., 1.1.) bývá jen JEDNO
    # losování místo dvou — ale netestovali jsme, jestli se v ty dny liší
    # i SAMOTNÁ ČÍSLA. Binární kontingenční test (svátek vs. běžný den).
    print("[STAV] 2g_svatek. Počítám nezávislost svátek/běžný den na vytažených číslech...")
    SVATEK_MESIC_DEN = {(12, 24), (12, 25), (12, 26), (12, 31), (1, 1)}
    valid_je_svatek = []
    for d in valid_dates:
        stav = None
        if d:
            try:
                dt = datetime.strptime(d, "%Y-%m-%d")
                stav = "svátek" if (dt.month, dt.day) in SVATEK_MESIC_DEN else "běžný den"
            except ValueError:
                stav = None
        valid_je_svatek.append(stav)

    if any(valid_je_svatek):
        vysledek_svatek = test_nezavislosti_kategorie_cisla(valid_draws, valid_je_svatek, ["svátek", "běžný den"])
    else:
        vysledek_svatek = None

    if vysledek_svatek is not None:
        print(f" -> Svátek/běžný den × číslo: chí²={vysledek_svatek['chi2']:.2f}, "
              f"df={vysledek_svatek['df']}, p={vysledek_svatek['p']:.4f}")
        print(f"    svátek: {vysledek_svatek['tahu_v_kategorii']['svátek']} tahů, "
              f"běžný den: {vysledek_svatek['tahu_v_kategorii']['běžný den']} tahů")
    else:
        print(" -> Nedostatek dat o datech tahů pro test svátků.")
    print("-" * 60)

    # 2g_pozice. POZIČNÍ (POŘÁDKOVÁ) ANALÝZA
    # Když se tah seřadí od nejmenšího po největší, má KAŽDÁ z 6 pozic svoje
    # vlastní teoretické rozdělení (pořádková statistika) — jiná otázka než
    # celková frekvence čísel. Test pro každou pozici zvlášť + BH korekce
    # napříč 6 pozicemi.
    print("[STAV] 2g_pozice. Počítám poziční (pořádkovou) analýzu...")
    hodnoty_podle_pozice = {i: [] for i in range(1, 7)}
    for draw in valid_draws:
        s = sorted(draw)
        for i in range(1, 7):
            hodnoty_podle_pozice[i].append(s[i - 1])

    vysledky_pozice = []
    for i in range(1, 7):
        vysl = test_poradove_statistiky(hodnoty_podle_pozice[i], i)
        vysl["pozice"] = i
        vysledky_pozice.append(vysl)

    p_hodnoty_pozice = [(f"pozice {v['pozice']}", v["p"]) for v in vysledky_pozice]
    bh_pozice = benjamini_hochberg(p_hodnoty_pozice)
    bh_pozice_lookup = {r["nazev"]: r for r in bh_pozice}
    for v in vysledky_pozice:
        r_bh = bh_pozice_lookup.get(f"pozice {v['pozice']}")
        v["p_upravene"] = r_bh["p_upravena"] if r_bh else None
        v["vyznamne"] = r_bh["vyznamne"] if r_bh else False

    pocet_vyznamnych_pozice_pred = sum(1 for v in vysledky_pozice if v["p"] < 0.05)
    pocet_vyznamnych_pozice_po = sum(1 for v in vysledky_pozice if v["vyznamne"])
    print(f" -> Otestováno 6 pozic · významných před korekcí={pocet_vyznamnych_pozice_pred}, "
          f"po korekci={pocet_vyznamnych_pozice_po}")
    for v in vysledky_pozice:
        print(f"    pozice {v['pozice']}: pozorovaný průměr={v['prumer_poz']:.2f} "
              f"(teoreticky {v['prumer_teor']:.2f}), chí²={v['chi2']:.2f}, df={v['df']}, "
              f"p={v['p']:.4f}, p(BH)={v['p_upravene']:.4f}")
    print("-" * 60)

    # 2g_posledni_x. KONKRÉTNÍ VÝSKYT ČÍSEL — konfigurovatelná tabulka
    # Čistě popisná (ne statisticky testovaná): pro každé z oken VYSKYT_OKNA
    # (poslední X tahů, None = celá historie) spočítá výskyt každého čísla,
    # očekávání při férové loterii a odchylku v jednotkách směrodatné
    # odchylky (binomické), plus aktuální mezeru od posledního výskytu.
    # Vše se nastavuje na začátku skriptu (VYSKYT_*).
    print("[STAV] 2g_posledni_x. Počítám konkrétní výskyt čísel (konfigurovatelná okna)...")
    vyskyt_okna_n = []          # skutečné velikosti oken (po ořezu na délku historie)
    vyskyt_okna_klic = []       # původní hodnota z konfigurace (kvůli řazení)
    for _o in (VYSKYT_OKNA if isinstance(VYSKYT_OKNA, (list, tuple)) else [VYSKYT_OKNA]):
        if _o is None:
            _n = total_draws
        elif isinstance(_o, int) and not isinstance(_o, bool) and _o > 0:
            _n = min(_o, total_draws)
        else:
            print(f" !! VYSKYT_OKNA: ignoruji neplatnou hodnotu {_o!r}")
            continue
        if _n not in vyskyt_okna_n:
            vyskyt_okna_n.append(_n)
            vyskyt_okna_klic.append(_o)
    if not vyskyt_okna_n:
        vyskyt_okna_n, vyskyt_okna_klic = [min(100, total_draws)], [100]
        print(" !! VYSKYT_OKNA je prázdné/neplatné — používám výchozí okno 100.")

    if VYSKYT_CISLA:
        vyskyt_cisla = sorted({c for c in VYSKYT_CISLA if isinstance(c, int) and 1 <= c <= 49})
        _neplatna = [c for c in VYSKYT_CISLA if c not in vyskyt_cisla]
        if _neplatna:
            print(f" !! VYSKYT_CISLA: ignoruji neplatná čísla {_neplatna}")
    else:
        vyskyt_cisla = []
    if not vyskyt_cisla:
        vyskyt_cisla = list(range(1, 50))

    _p_cisla = 6 / 49
    vyskyt_pocty = {}           # n_okna -> {cislo: pocet}
    for _n in vyskyt_okna_n:
        _pocty = {c: 0 for c in range(1, 50)}
        for draw in recent_first_matrix[:_n]:
            for c in draw:
                _pocty[c] += 1
        vyskyt_pocty[_n] = _pocty
    vyskyt_ocekavano = {_n: _n * _p_cisla for _n in vyskyt_okna_n}
    vyskyt_sd = {_n: math.sqrt(_n * _p_cisla * (1 - _p_cisla)) for _n in vyskyt_okna_n}

    # aktuální mezera = počet tahů od posledního výskytu (0 = padlo v posledním tahu)
    vyskyt_mezera = {}
    for c in range(1, 50):
        vyskyt_mezera[c] = next((i for i, d in enumerate(recent_first_matrix) if c in d), total_draws)

    # řazení řádků
    _raz = VYSKYT_RAZENI
    _raz_popis = "podle čísla"
    if _raz == "mezera":
        vyskyt_poradi = sorted(vyskyt_cisla, key=lambda c: (-vyskyt_mezera[c], c))
        _raz_popis = "podle aktuální mezery (nejdéle nepadlé první)"
    elif _raz == "cislo" or _raz is None and None not in vyskyt_okna_klic:
        vyskyt_poradi = list(vyskyt_cisla)
    else:
        _n_raz = total_draws if _raz is None else min(_raz, total_draws) if isinstance(_raz, int) else None
        if _n_raz in vyskyt_pocty:
            vyskyt_poradi = sorted(vyskyt_cisla, key=lambda c: (-vyskyt_pocty[_n_raz][c], c))
            _raz_popis = f"podle výskytu v posledních {_n_raz} tazích (od nejčastějšího)"
        else:
            print(f" !! VYSKYT_RAZENI={_raz!r} neodpovídá žádnému oknu — řadím podle čísla.")
            vyskyt_poradi = list(vyskyt_cisla)
    vyskyt_razeni_popis = _raz_popis

    print(f" -> Okna (tahů): {vyskyt_okna_n} · čísel v tabulce: {len(vyskyt_cisla)} · řazení: {vyskyt_razeni_popis}")
    for c in vyskyt_poradi[:10]:
        print(f"    číslo {c:02d}: " + " | ".join(f"{_n}t={vyskyt_pocty[_n][c]}×" for _n in vyskyt_okna_n)
              + f" | mezera {vyskyt_mezera[c]}")
    print("-" * 60)

    # 2g_petice. NEJČASTĚJŠÍ PĚTICE ČÍSEL — doplněk čtveřic, trojic a dvojic
    # Z C(49,5)=1 906 884 možných pětic prakticky JISTĚ nějaká vyjde jako
    # "nejčastější" i v naprosto férové loterii (ještě silnější look-elsewhere
    # efekt než u čtveřic) — validováno stejným Monte Carlo srovnáním.
    print("[STAV] 2g_petice. Počítám nejčastější pětice čísel (doplněk čtveřic)...")
    q5_dict_all = build_counts_5(recent_first_matrix)
    top_petice = sorted(q5_dict_all.items(), key=lambda x: -x[1])[:10]
    # teoretická pravděpodobnost pětice: přesně C(44,1)/C(49,5) (stejný
    # hypergeometrický princip jako u čtveřice jinde ve skriptu)
    ocekavano_petice = total_draws * (math.comb(44, 1) / math.comb(49, 5))
    if top_petice:
        nejcastejsi_petice, nejcastejsi_petice_pocet = top_petice[0]
        print(f" -> Nejčastější pětice: {nejcastejsi_petice} — padla {nejcastejsi_petice_pocet}x "
              f"(očekáváno ~{ocekavano_petice:.2f}x)")
        for petice, pocet in top_petice:
            print(f"    {petice}: {pocet}x")
        mc_petice = monte_carlo_nejcastejsi_petice(total_draws, nejcastejsi_petice_pocet)
        if mc_petice is not None:
            print(f" -> Monte Carlo ({mc_petice['pocet_simulaci']} simulací férové loterie): "
                  f"nejvyšší náhodný počet výskytů jedné pětice v průměru {mc_petice['prumer_simulaci']:.2f}x "
                  f"(rozsah {mc_petice['min_simulaci']}-{mc_petice['max_simulaci']}x), "
                  f"p={mc_petice['p_mc']:.4f}")
    else:
        nejcastejsi_petice = nejcastejsi_petice_pocet = None
        mc_petice = None
        print(" -> Nedostatek dat pro analýzu pětic.")
    print("-" * 60)

    # 2g_runs. RUNS TEST NA PARITĚ SOUČTU
    # Máme rozdělení "kolik sudých v tahu" (nízká/vysoká sekce jinde), ale
    # ne test, jestli se sudé/liché součty v ČASOVÉ POSLOUPNOSTI shlukují do
    # "šňůr" víc/míň, než by dala férová náhoda — Wald–Wolfowitzův runs test.
    print("[STAV] 2g_runs. Počítám runs test na paritě součtu tahů...")
    sekvence_parity = [(sum(draw) % 2 == 0) for draw in valid_draws]
    vysledek_runs = wald_wolfowitz_runs_test(sekvence_parity)
    if vysledek_runs is not None:
        print(f" -> Sudé součty: {vysledek_runs['n1']}, liché součty: {vysledek_runs['n2']}")
        print(f" -> Pozorováno run: {vysledek_runs['r_pozorovano']} (očekáváno {vysledek_runs['r_ocekavano']:.1f}), "
              f"z={vysledek_runs['z']:.3f}, p={vysledek_runs['p']:.4f}")
    else:
        print(" -> Nedostatek dat pro runs test.")
    print("-" * 60)

    # 2g_niz_vys. NÍZKÁ (1-24) / VYSOKÁ (25-49) VYVÁŽENOST
    # Kolik nízkých čísel padá v jednom tahu (0 až 6)? Porovnání s
    # teoretickým hypergeometrickým rozdělením (24 nízkých, 25 vysokých z 49).
    print("[STAV] 2g_niz_vys. Počítám nízkou/vysokou vyváženost tahů...")
    histogram_nizkych = {k: 0 for k in range(7)}
    for draw in valid_draws:
        pocet_nizkych = sum(1 for c in draw if c <= 24)
        histogram_nizkych[pocet_nizkych] += 1

    chi2_niz_vys = 0.0
    ocekavano_niz_vys = {}
    for k in range(7):
        p_teor_k = hypergeometricka_pravdepodobnost(24, k)
        ocek = total_draws * p_teor_k
        ocekavano_niz_vys[k] = ocek
        if ocek > 0:
            chi2_niz_vys += (histogram_nizkych[k] - ocek) ** 2 / ocek
    df_niz_vys = 6
    p_niz_vys = chi2_p_hodnota(chi2_niz_vys, df_niz_vys)
    print(f" -> Nízká(1-24)/vysoká(25-49) vyváženost: chí²={chi2_niz_vys:.2f}, df={df_niz_vys}, p={p_niz_vys:.4f}")
    for k in range(7):
        print(f"    {k} nízkých / {6 - k} vysokých: pozorováno {histogram_nizkych[k]}, "
              f"očekáváno {ocekavano_niz_vys[k]:.1f}")

    # Top 5 nejčastějších čísel v KAŽDÉ skupině (čistě popisné — doplněk
    # k testu výše, který zkoumá POČET nízkých/vysokých v tahu, ne to, KTERÁ
    # konkrétní čísla jsou uvnitř skupiny nejčastější).
    top5_nizka = sorted(((c, counts_dict.get(c, 0)) for c in range(1, 25)), key=lambda x: -x[1])[:5]
    top5_vysoka = sorted(((c, counts_dict.get(c, 0)) for c in range(25, 50)), key=lambda x: -x[1])[:5]
    print(" -> Top 5 nejčastějších čísel v nízké skupině (1-24): "
          + ", ".join(f"{c:02d} ({n}×)" for c, n in top5_nizka))
    print(" -> Top 5 nejčastějších čísel ve vysoké skupině (25-49): "
          + ", ".join(f"{c:02d} ({n}×)" for c, n in top5_vysoka))
    print("-" * 60)

    # 2g_seq. SEKVENCE (SOUSEDÍCÍ ČÍSLA) V TAHU
    # Jak často se v jednom tahu objeví aspoň jedna dvojice sousedících čísel
    # (např. 14,15)? Teoretická pravděpodobnost "žádná sousedící dvojice"
    # počítaná přesně kombinatoricky (počet k-prvkových podmnožin z n bez
    # dvou sousedících prvků = C(n-k+1, k)).
    print("[STAV] 2g_seq. Počítám výskyt sousedících čísel (sekvencí) v tazích...")
    histogram_sekvenci = {}
    pocet_s_sekvenci = 0
    for draw in valid_draws:
        s = sorted(draw)
        pocet_sousednich = sum(1 for i in range(5) if s[i + 1] - s[i] == 1)
        histogram_sekvenci[pocet_sousednich] = histogram_sekvenci.get(pocet_sousednich, 0) + 1
        if pocet_sousednich >= 1:
            pocet_s_sekvenci += 1

    p_teor_zadna_sekvence = math.comb(44, 6) / math.comb(49, 6)
    p_teor_aspon_jedna_sekvence = 1 - p_teor_zadna_sekvence
    ocekavano_s_sekvenci = total_draws * p_teor_aspon_jedna_sekvence
    p_sekvence = binom_p_hodnota_dvoustranna(pocet_s_sekvenci, total_draws, p_teor_aspon_jedna_sekvence)
    print(f" -> Alespoň jedna sousedící dvojice: pozorováno {pocet_s_sekvenci}/{total_draws} "
          f"({pocet_s_sekvenci / total_draws * 100:.2f} %), teoreticky "
          f"{p_teor_aspon_jedna_sekvence * 100:.2f} % (~{ocekavano_s_sekvenci:.0f} tahů), p={p_sekvence:.4f}")
    for k in sorted(histogram_sekvenci):
        print(f"    {k} sousedících dvojic v tahu: {histogram_sekvenci[k]}×")
    print("-" * 60)

    # 2g_gap. HISTORICKY NEJDELŠÍ GAP PRO KAŽDÉ ČÍSLO
    # Doplněk k "současnému gapu" (gaps_dict, nejdéle nepadlé PRÁVĚ TEĎ) —
    # jak dlouhá byla NEJDELŠÍ pauza v CELÉ historii pro každé číslo, a jestli
    # se současný gap blíží (nebo rovná) historickému rekordu.
    print("[STAV] 2g_gap. Počítám historicky nejdelší gap pro každé číslo...")
    posledni_index_gap = {}
    max_gap_historie = {c: 0 for c in range(1, 50)}
    for idx, draw in enumerate(valid_draws):
        for c in draw:
            gap = idx - posledni_index_gap[c] - 1 if c in posledni_index_gap else idx
            if gap > max_gap_historie[c]:
                max_gap_historie[c] = gap
            posledni_index_gap[c] = idx
    n_total_gap = len(valid_draws)
    for c in range(1, 50):
        gap_do_konce = (n_total_gap - 1) - posledni_index_gap.get(c, -1) if c in posledni_index_gap else n_total_gap
        if gap_do_konce > max_gap_historie[c]:
            max_gap_historie[c] = gap_do_konce

    tabulka_nejdelsi_gap = sorted(
        [
            {
                "cislo": c,
                "aktualni_gap": gaps_dict.get(c, 0),
                "max_gap": max_gap_historie[c],
                "je_rekord": gaps_dict.get(c, 0) > 0 and gaps_dict.get(c, 0) >= max_gap_historie[c],
            }
            for c in range(1, 50)
        ],
        key=lambda r: -r["max_gap"],
    )
    print(" -> Top 10 historicky nejdelších gapů:")
    for r in tabulka_nejdelsi_gap[:10]:
        znacka = "  <-- AKTUÁLNÍ GAP JE (NOVÝ) REKORD" if r["je_rekord"] else ""
        print(f"    číslo {r['cislo']:02d}: max gap v historii {r['max_gap']} tahů "
              f"(aktuální gap: {r['aktualni_gap']}){znacka}")

    # Monte Carlo: jak dlouhý by byl nejdelší gap (přes všech 49 čísel) v
    # čistě férové loterii stejné délky? (look-elsewhere efekt, stejný
    # princip jako u bodu zlomu / nejčastější čtveřice)
    nejdelsi_gap_historie = tabulka_nejdelsi_gap[0]["max_gap"]

    def _mc_nejdelsi_gap(n_tahu, seed=5050, pocet_simulaci=None):
        if pocet_simulaci is None:
            pocet_simulaci = max(10, min(40, int(400_000 / max(n_tahu, 1))))
        rng = random.Random(seed)
        populace = list(range(1, 50))
        maxima = []
        for _ in range(pocet_simulaci):
            posledni_idx_sim = {}
            max_gap_sim = 0
            for idx in range(n_tahu):
                tah_sim = rng.sample(populace, 6)
                for c in tah_sim:
                    gap = idx - posledni_idx_sim[c] - 1 if c in posledni_idx_sim else idx
                    if gap > max_gap_sim:
                        max_gap_sim = gap
                    posledni_idx_sim[c] = idx
            for c in populace:
                gap_do_konce = (n_tahu - 1) - posledni_idx_sim.get(c, -1) if c in posledni_idx_sim else n_tahu
                if gap_do_konce > max_gap_sim:
                    max_gap_sim = gap_do_konce
            maxima.append(max_gap_sim)
        return maxima, pocet_simulaci

    maxima_gap_sim, pocet_simulaci_gap = _mc_nejdelsi_gap(n_total_gap)
    prekroceni_gap = sum(1 for m in maxima_gap_sim if m >= nejdelsi_gap_historie)
    p_mc_gap = (prekroceni_gap + 1) / (pocet_simulaci_gap + 1)
    prumer_mc_gap = sum(maxima_gap_sim) / len(maxima_gap_sim)
    print(f" -> Monte Carlo ({pocet_simulaci_gap} simulací férové loterie): nejdelší gap napříč "
          f"49 čísly v průměru {prumer_mc_gap:.1f} tahů (rozsah {min(maxima_gap_sim)}-{max(maxima_gap_sim)}), "
          f"p={p_mc_gap:.4f}")
    print("-" * 60)

    # 2g_gap_korelace. KORELACE PO SOBĚ JDOUCÍCH GAPŮ (celkově i po číslech)
    # Predikuje délka jednoho gapu délku toho následujícího? Pokud jsou tahy
    # nezávislé (bezpaměťové), gapy stejného čísla by měly být navzájem
    # nekorelované — Pearsonovo r blízko 0. Nejdřív jeden POOLED test napříč
    # všemi čísly (maximální statistická síla), pak zvlášť pro KAŽDÉ číslo
    # (menší vzorek na číslo, ale ukáže, jestli se nějaké konkrétní číslo
    # chová jinak než průměr) — s BH korekcí napříč těmi 49 testy.
    print("[STAV] 2g_gap_korelace. Počítám korelaci po sobě jdoucích gapů...")
    gapy_podle_cisla = {}
    for cislo in range(1, 50):
        indexy_c = [i for i, draw in enumerate(valid_draws) if cislo in draw]
        gapy_c = [indexy_c[i + 1] - indexy_c[i] - 1 for i in range(len(indexy_c) - 1)]
        gapy_podle_cisla[cislo] = gapy_c

    # -- pooled test napříč všemi čísly --
    xs_pooled, ys_pooled = [], []
    for cislo in range(1, 50):
        g = gapy_podle_cisla[cislo]
        for i in range(len(g) - 1):
            xs_pooled.append(g[i])
            ys_pooled.append(g[i + 1])
    vysledek_gap_korelace_pooled = pearsonova_korelace_a_p_hodnota(xs_pooled, ys_pooled)
    if vysledek_gap_korelace_pooled is not None:
        v = vysledek_gap_korelace_pooled
        print(f" -> POOLED (napříč všemi čísly): r={v['r']:.4f}, n={v['n']}, p={v['p']:.4f}")
    else:
        print(" -> Nedostatek dat pro pooled test korelace gapů.")

    # -- zvlášť pro každé číslo --
    vysledky_gap_korelace_cisla = []
    for cislo in range(1, 50):
        g = gapy_podle_cisla[cislo]
        xs_c = g[:-1]
        ys_c = g[1:]
        vysledek_c = pearsonova_korelace_a_p_hodnota(xs_c, ys_c)
        if vysledek_c is not None:
            vysledky_gap_korelace_cisla.append({"cislo": cislo, **vysledek_c})

    if vysledky_gap_korelace_cisla:
        p_hodnoty_gap_korelace = [(f"číslo {v['cislo']:02d}", v["p"]) for v in vysledky_gap_korelace_cisla]
        bh_gap_korelace = benjamini_hochberg(p_hodnoty_gap_korelace)
        bh_gap_korelace_lookup = {r["nazev"]: r for r in bh_gap_korelace}
        for v in vysledky_gap_korelace_cisla:
            r_bh = bh_gap_korelace_lookup.get(f"číslo {v['cislo']:02d}")
            v["p_upravene"] = r_bh["p_upravena"] if r_bh else None
            v["vyznamne"] = r_bh["vyznamne"] if r_bh else False

        pocet_vyznamnych_gap_pred = sum(1 for v in vysledky_gap_korelace_cisla if v["p"] < 0.05)
        pocet_vyznamnych_gap_po = sum(1 for v in vysledky_gap_korelace_cisla if v["vyznamne"])
        print(f" -> Po číslech: otestováno {len(vysledky_gap_korelace_cisla)}, "
              f"významných před korekcí={pocet_vyznamnych_gap_pred}, po korekci={pocet_vyznamnych_gap_po}")
        vysledky_gap_korelace_cisla_serazene = sorted(vysledky_gap_korelace_cisla, key=lambda v: v["p"])
        for v in vysledky_gap_korelace_cisla_serazene[:5]:
            print(f"    číslo {v['cislo']:02d}: r={v['r']:+.4f}, n={v['n']}, p={v['p']:.4f}, "
                  f"p(BH)={v['p_upravene']:.4f}")
    else:
        pocet_vyznamnych_gap_pred = pocet_vyznamnych_gap_po = 0
    print("-" * 60)

    # 2g2. ROZBOR POSLEDNÍHO TAHU vůči historii a pravděpodobnosti — ZVLÁŠŤ
    # pro poslední ODPOLEDNÍ tah a poslední VEČERNÍ tah (to jsou dva různé
    # tahy s různými čísly). Pro každé číslo: pořadí v celkové frekvenci,
    # gap PŘED tímhle tahem (jak dlouho bylo "studené" předtím), a jeho
    # historicky nejsilnější konkrétní přechod n->m (Poissonův test + BH
    # korekce napříč těmi max. 6 testovanými přechody).
    print("[STAV] 2g2. Počítám rozbor posledního odpoledního a večerního tahu...")
    poradi_frekvence_lookup = {cislo: i + 1 for i, cislo in enumerate(global_hot)}
    prilezitosti_lookup = {v["cislo"]: v["prilezitosti"] for v in vysledky_markov}
    prechody_dict_lookup = dict(vsechny_prechody_markov) if vsechny_prechody_markov else {}

    def _najdi_posledni_index_rf(cas_typ):
        """Najde index v recent_first_matrix (0 = nejnovější) posledního
        tahu daného typu (odpoledne/vecer)."""
        n = len(valid_times)
        for pozice_od_konce in range(n):
            if valid_times[n - 1 - pozice_od_konce] == cas_typ:
                return pozice_od_konce
        return None

    def _analyzuj_konkretni_tah(idx_rf, cas_specificka_data=None):
        """Stejný rozbor jako dřív (pořadí frekvence, gap před tahem,
        nejsilnější přechod + BH korekce), ale pro LIBOVOLNÝ tah určený
        jeho indexem v recent_first_matrix (0 = nejnovější). Pokud je
        zadáno cas_specificka_data (vysledky_markov_cas[čas]), navíc
        spočítá DOPLŇKOVÝ přechod "do příštího tahu stejného času dne"
        (odpoledne->příští odpoledne, ne jen "příští tah vůbec") — jiná
        otázka než obecný přechod, s vlastní BH korekcí v rámci týhle
        druhé rodiny testů."""
        cisla_tahu = sorted(recent_first_matrix[idx_rf])
        historie_pred_tahem = recent_first_matrix[idx_rf + 1:]

        def _gap_pred_tahem(cislo):
            for idx, draw in enumerate(historie_pred_tahem):
                if cislo in draw:
                    return idx
            return len(historie_pred_tahem)

        prechody_dict_cas = dict(cas_specificka_data["vsechny_prechody"]) if cas_specificka_data else {}
        prilezitosti_lookup_cas = (
            {v["cislo"]: v["prilezitosti"] for v in cas_specificka_data["vysledky_m"]}
            if cas_specificka_data else {}
        )

        vysledek = []
        for cislo in cisla_tahu:
            poradi_frekv = poradi_frekvence_lookup.get(cislo)
            cetnost = counts_dict.get(cislo, 0)
            gap_pred = _gap_pred_tahem(cislo)

            kandidati = [(m, pocet) for (n_odkud, m), pocet in prechody_dict_lookup.items() if n_odkud == cislo]
            if kandidati and cislo in prilezitosti_lookup:
                kandidati.sort(key=lambda x: -x[1])
                nejlepsi_m, nejlepsi_pocet = kandidati[0]
                prilezitosti_cisla = prilezitosti_lookup[cislo]
                ocekavano_prechod = prilezitosti_cisla * 6 / 49
                p_prechod = poisson_p_hodnota_dvoustranna(nejlepsi_pocet, ocekavano_prechod)
            else:
                nejlepsi_m = nejlepsi_pocet = ocekavano_prechod = p_prechod = None

            # -- doplňkově: přechod do PŘÍŠTÍHO TAHU STEJNÉHO ČASU DNE --
            kandidati_cas = [(m, pocet) for (n_odkud, m), pocet in prechody_dict_cas.items() if n_odkud == cislo]
            if kandidati_cas and cislo in prilezitosti_lookup_cas:
                kandidati_cas.sort(key=lambda x: -x[1])
                nejlepsi_m_cas, nejlepsi_pocet_cas = kandidati_cas[0]
                prilezitosti_cisla_cas = prilezitosti_lookup_cas[cislo]
                ocekavano_prechod_cas = prilezitosti_cisla_cas * 6 / 49
                p_prechod_cas = poisson_p_hodnota_dvoustranna(nejlepsi_pocet_cas, ocekavano_prechod_cas)
            else:
                nejlepsi_m_cas = nejlepsi_pocet_cas = ocekavano_prechod_cas = p_prechod_cas = None

            vysledek.append({
                "cislo": cislo,
                "poradi_frekvence": poradi_frekv,
                "cetnost": cetnost,
                "gap_pred": gap_pred,
                "prechod_m": nejlepsi_m,
                "prechod_pocet": nejlepsi_pocet,
                "prechod_ocekavano": ocekavano_prechod,
                "prechod_p": p_prechod,
                "prechod_m_cas": nejlepsi_m_cas,
                "prechod_pocet_cas": nejlepsi_pocet_cas,
                "prechod_ocekavano_cas": ocekavano_prechod_cas,
                "prechod_p_cas": p_prechod_cas,
            })

        p_hodnoty = [(f"{r['cislo']:02d}", r["prechod_p"]) for r in vysledek if r["prechod_p"] is not None]
        bh = benjamini_hochberg(p_hodnoty) if p_hodnoty else []
        bh_lookup = {r["nazev"]: r for r in bh}

        p_hodnoty_cas = [(f"{r['cislo']:02d}", r["prechod_p_cas"]) for r in vysledek if r["prechod_p_cas"] is not None]
        bh_cas = benjamini_hochberg(p_hodnoty_cas) if p_hodnoty_cas else []
        bh_cas_lookup = {r["nazev"]: r for r in bh_cas}

        for r in vysledek:
            r_bh = bh_lookup.get(f"{r['cislo']:02d}")
            r["prechod_p_upravene"] = r_bh["p_upravena"] if r_bh else None
            r["prechod_vyznamne"] = r_bh["vyznamne"] if r_bh else False
            r_bh_cas = bh_cas_lookup.get(f"{r['cislo']:02d}")
            r["prechod_p_upravene_cas"] = r_bh_cas["p_upravena"] if r_bh_cas else None
            r["prechod_vyznamne_cas"] = r_bh_cas["vyznamne"] if r_bh_cas else False
        return cisla_tahu, vysledek

    def _vypis_rozbor(nazev_casu, cisla_tahu, vysledek):
        print(f" -> Poslední {nazev_casu} tah: {cisla_tahu}")
        for r in vysledek:
            prechod_txt = (
                f"nejsilnější přechod {r['cislo']:02d}->{r['prechod_m']:02d} "
                f"({r['prechod_pocet']}x, p={r['prechod_p']:.4f}, p(BH)={r['prechod_p_upravene']:.4f})"
                if r["prechod_m"] is not None else "nedostatek dat pro přechod"
            )
            prechod_cas_txt = (
                f" | do příštího {nazev_casu} tahu: {r['cislo']:02d}->{r['prechod_m_cas']:02d} "
                f"({r['prechod_pocet_cas']}x, p={r['prechod_p_cas']:.4f}, p(BH)={r['prechod_p_upravene_cas']:.4f})"
                if r.get("prechod_m_cas") is not None else ""
            )
            print(f"    {r['cislo']:02d}: pořadí frekvence {r['poradi_frekvence']}/49 "
                  f"({r['cetnost']}x), gap před tahem {r['gap_pred']} tahů | {prechod_txt}{prechod_cas_txt}")

    idx_rf_odpoledne = _najdi_posledni_index_rf("odpoledne")
    idx_rf_vecer = _najdi_posledni_index_rf("vecer")

    if idx_rf_odpoledne is not None:
        posledni_odpoledne_cisla, rozbor_posledniho_odpoledne = _analyzuj_konkretni_tah(
            idx_rf_odpoledne, vysledky_markov_cas.get("odpoledne")
        )
        _vypis_rozbor("odpolední", posledni_odpoledne_cisla, rozbor_posledniho_odpoledne)
    else:
        posledni_odpoledne_cisla, rozbor_posledniho_odpoledne = [], []
        print(" -> Žádný odpolední tah v historii nenalezen.")
    print()

    if idx_rf_vecer is not None:
        posledni_vecer_cisla, rozbor_posledniho_vecera = _analyzuj_konkretni_tah(
            idx_rf_vecer, vysledky_markov_cas.get("vecer")
        )
        _vypis_rozbor("večerní", posledni_vecer_cisla, rozbor_posledniho_vecera)
    else:
        posledni_vecer_cisla, rozbor_posledniho_vecera = [], []
        print(" -> Žádný večerní tah v historii nenalezen.")
    print("-" * 60)

    # 2g2_bt. BACKTEST ROZBORU MINULÉHO TAHU + 14 METOD + ROZPISY
    try:
        from rozbor_backtest_modul import vyhodnot_rozbor_minuleho_tahu
        bt_rozbor_html = vyhodnot_rozbor_minuleho_tahu(valid_draws, valid_times, warmup=1000)
    except Exception as _e_bt:
        import traceback
        print(f" !! Chyba při výpočtu úspěšnosti rozboru minulého tahu: {_e_bt}")
        traceback.print_exc()
        bt_rozbor_html = ""
    print("-" * 60)

    # 2g2_pokr. POKROČILÉ ANALÝZY (KROK 1-3)
    try:
        from pokrocile_analyzy_modul import spocitej_pokrocile_analyzy
        pokrocile_html = spocitej_pokrocile_analyzy(valid_draws, valid_times, valid_dates, warmup=1000)
    except Exception as _e_pk:
        import traceback
        print(f" !! Chyba v pokročilých analýzách: {_e_pk}")
        traceback.print_exc()
        pokrocile_html = ""
    print("-" * 60)

    # 2g2b. LOOK-ELSEWHERE KALIBRACE počtu "významných" přechodů výše —
    # argmax výběr z 48 kandidátů + BH napříč jen 6 čísly systematicky
    # nadhodnocuje počet "významných" i u naprosto férové loterie (ověřeno
    # Monte Carlo simulací), stejný princip jako u bodu zlomu/čtveřic.
    print("[STAV] 2g2b. Počítám look-elsewhere kalibraci pro rozbor posledních tahů...")

    def _pocitej_vyznamne(vysledek, klic_vyznamne):
        return sum(1 for r in vysledek if r.get(klic_vyznamne))

    mc_kalibrace_odpoledne_obecny = None
    mc_kalibrace_odpoledne_cas = None
    if rozbor_posledniho_odpoledne:
        pocet_vyz_obecny = _pocitej_vyznamne(rozbor_posledniho_odpoledne, "prechod_vyznamne")
        mc_kalibrace_odpoledne_obecny = monte_carlo_pocet_vyznamnych_prechodu(
            total_draws, len(rozbor_posledniho_odpoledne), pocet_vyz_obecny, seed=6061
        )
        pocet_vyz_cas = _pocitej_vyznamne(rozbor_posledniho_odpoledne, "prechod_vyznamne_cas")
        delka_odpoledne_chrono = len(odpoledne_chrono)
        mc_kalibrace_odpoledne_cas = monte_carlo_pocet_vyznamnych_prechodu(
            delka_odpoledne_chrono, len(rozbor_posledniho_odpoledne), pocet_vyz_cas, seed=6062
        )
        if mc_kalibrace_odpoledne_obecny:
            print(f" -> Odpolední tah, obecný přechod: {pocet_vyz_obecny}/{len(rozbor_posledniho_odpoledne)} "
                  f"významných | u férové loterie v průměru {mc_kalibrace_odpoledne_obecny['prumer_simulaci']:.2f}, "
                  f"p={mc_kalibrace_odpoledne_obecny['p_mc']:.4f} ({mc_kalibrace_odpoledne_obecny['pocet_simulaci']} simulací)")
        if mc_kalibrace_odpoledne_cas:
            print(f" -> Odpolední tah, přechod do příštího odpoledne: {pocet_vyz_cas}/{len(rozbor_posledniho_odpoledne)} "
                  f"významných | u férové loterie v průměru {mc_kalibrace_odpoledne_cas['prumer_simulaci']:.2f}, "
                  f"p={mc_kalibrace_odpoledne_cas['p_mc']:.4f} ({mc_kalibrace_odpoledne_cas['pocet_simulaci']} simulací)")

    mc_kalibrace_vecer_obecny = None
    mc_kalibrace_vecer_cas = None
    if rozbor_posledniho_vecera:
        pocet_vyz_obecny_v = _pocitej_vyznamne(rozbor_posledniho_vecera, "prechod_vyznamne")
        mc_kalibrace_vecer_obecny = monte_carlo_pocet_vyznamnych_prechodu(
            total_draws, len(rozbor_posledniho_vecera), pocet_vyz_obecny_v, seed=6063
        )
        pocet_vyz_cas_v = _pocitej_vyznamne(rozbor_posledniho_vecera, "prechod_vyznamne_cas")
        delka_vecer_chrono = len(vecer_chrono)
        mc_kalibrace_vecer_cas = monte_carlo_pocet_vyznamnych_prechodu(
            delka_vecer_chrono, len(rozbor_posledniho_vecera), pocet_vyz_cas_v, seed=6064
        )
        if mc_kalibrace_vecer_obecny:
            print(f" -> Večerní tah, obecný přechod: {pocet_vyz_obecny_v}/{len(rozbor_posledniho_vecera)} "
                  f"významných | u férové loterie v průměru {mc_kalibrace_vecer_obecny['prumer_simulaci']:.2f}, "
                  f"p={mc_kalibrace_vecer_obecny['p_mc']:.4f} ({mc_kalibrace_vecer_obecny['pocet_simulaci']} simulací)")
        if mc_kalibrace_vecer_cas:
            print(f" -> Večerní tah, přechod do příštího večera: {pocet_vyz_cas_v}/{len(rozbor_posledniho_vecera)} "
                  f"významných | u férové loterie v průměru {mc_kalibrace_vecer_cas['prumer_simulaci']:.2f}, "
                  f"p={mc_kalibrace_vecer_cas['p_mc']:.4f} ({mc_kalibrace_vecer_cas['pocet_simulaci']} simulací)")
    print("-" * 60)

    # 2g3. NEJČASTĚJŠÍ ČTVEŘICE ČÍSEL — doplněk trojic a dvojic
    # Z C(49,4)=211 876 možných čtveřic prakticky JISTĚ nějaká vyjde jako
    # "nejčastější" i v naprosto férové loterii (look-elsewhere efekt, stejný
    # princip jako u bodu zlomu) — proto se validuje přes Monte Carlo srovnání
    # s férovou loterií stejné velikosti, ne přes prostý Poissonův test.
    print("[STAV] 2g3. Počítám nejčastější čtveřice čísel (doplněk trojic/dvojic)...")
    q_dict_all = build_counts_4(recent_first_matrix)
    top_ctverice = sorted(q_dict_all.items(), key=lambda x: -x[1])[:10]
    ocekavano_ctverice = total_draws * over_pravdepodobnost_skupiny(4)
    if top_ctverice:
        nejcastejsi_ctverice, nejcastejsi_ctverice_pocet = top_ctverice[0]
        print(f" -> Nejčastější čtveřice: {nejcastejsi_ctverice} — padla {nejcastejsi_ctverice_pocet}x "
              f"(očekáváno ~{ocekavano_ctverice:.2f}x)")
        for ctverice, pocet in top_ctverice:
            print(f"    {ctverice}: {pocet}x")
        mc_ctverice = monte_carlo_nejcastejsi_ctverice(total_draws, nejcastejsi_ctverice_pocet)
        if mc_ctverice is not None:
            print(f" -> Monte Carlo ({mc_ctverice['pocet_simulaci']} simulací férové loterie): "
                  f"nejvyšší náhodný počet výskytů jedné čtveřice v průměru {mc_ctverice['prumer_simulaci']:.2f}x "
                  f"(rozsah {mc_ctverice['min_simulaci']}-{mc_ctverice['max_simulaci']}x), "
                  f"p={mc_ctverice['p_mc']:.4f}")
    else:
        nejcastejsi_ctverice = nejcastejsi_ctverice_pocet = None
        mc_ctverice = None
        print(" -> Nedostatek dat pro analýzu čtveřic.")
    print("-" * 60)

    # 2h. KOLMOGOROV-SMIRNOVŮV TEST ROZDĚLENÍ GAPŮ
    print("[STAV] 2h. Počítám Kolmogorov-Smirnovův test rozdělení gapů...")
    vsechny_gapy = gapy_vsech_cisel(valid_draws)
    vysledek_ks = ks_test_geometricke_rozdeleni(vsechny_gapy, p=6 / 49)
    if vysledek_ks is not None:
        if vysledek_ks["p"] < 0.05:
            ks_zaver = (
                "Statisticky významná odchylka (p<0,05) — rozdělení gapů (čekacích dob mezi "
                "výskyty čísel) neodpovídá teoretickému geometrickému rozdělení."
            )
        else:
            ks_zaver = (
                "Žádný statisticky významný důkaz odchylky (p≥0,05) — gapy odpovídají "
                "teoretickému geometrickému rozdělení, jak by mělo být u fér loterie."
            )
        print(f" -> D = {vysledek_ks['D']:.4f} (n={vysledek_ks['n_pouzito']}/{vysledek_ks['n']} gapů, "
              f"p-hodnota Monte Carlo kalibrovaná pro diskrétní rozdělení)")
        print(f" -> p = {vysledek_ks['p']:.4f}")
        print(f" -> Závěr: {ks_zaver}")
    else:
        ks_zaver = "Test nešlo provést (nedostatek dat)."
        print(f" -> {ks_zaver}")
    print("-" * 60)

    # 2i. MANN-KENDALLŮV TRENDOVÝ TEST (existuje dlouhodobý trend v součtech?)
    print("[STAV] 2i. Počítám Mann-Kendallův trendový test na součtech tahů...")
    soucty_v_case = [sum(draw) for draw in valid_draws]
    vysledek_mk = mann_kendall_test(soucty_v_case)
    if vysledek_mk is not None:
        if vysledek_mk["p"] < 0.05:
            mk_zaver = (
                "Statisticky významný trend (p<0,05) v součtech tahů napříč historií — "
                "stojí za prověření, u fér loterie se systematický trend v čase neočekává."
            )
        else:
            mk_zaver = (
                "Žádný statisticky významný trend (p≥0,05) — součty tahů se v čase nesystematicky "
                "nezvyšují ani nesnižují, jak by mělo být u fér loterie."
            )
        print(f" -> S={vysledek_mk['S']}, z={vysledek_mk['z']:.2f}, "
              f"τ (Kendallovo tau)={vysledek_mk['tau']:.4f}, p={vysledek_mk['p']:.4f}")
        print(f" -> Závěr: {mk_zaver}")
    else:
        mk_zaver = "Test nešlo provést (nedostatek dat)."
        print(f" -> {mk_zaver}")
    print("-" * 60)

    # 2j. TREND VÝSKYTU JEDNOTLIVÝCH ČÍSEL V ČASE
    # Pro každé číslo zvlášť: má jeho relativní četnost napříč časovými okny
    # systematický trend (roste/klesá), nebo jde jen o náhodné kolísání?
    print("[STAV] 2j. Počítám trend výskytu jednotlivých čísel v čase...")
    vysledky_trend, pocet_oken_trend = trend_vyskytu_cisel(valid_draws)
    if vysledky_trend:
        p_hodnoty_trend = [(f"číslo {v['cislo']:02d}", v["p"]) for v in vysledky_trend]
        bh_trend = benjamini_hochberg(p_hodnoty_trend)
        pocet_vyznamnych_trend_pred = sum(1 for _, p in p_hodnoty_trend if p < 0.05)
        pocet_vyznamnych_trend_po = sum(1 for r in bh_trend if r["vyznamne"])
        nejvic_rostouci = sorted(vysledky_trend, key=lambda v: v["tau"], reverse=True)[:5]
        nejvic_klesajici = sorted(vysledky_trend, key=lambda v: v["tau"])[:5]

        print(f" -> Otestováno čísel: {len(vysledky_trend)} (rozděleno do {pocet_oken_trend} časových oken)")
        print(f" -> Významných PŘED korekcí: {pocet_vyznamnych_trend_pred} "
              f"| PO korekci (BH): {pocet_vyznamnych_trend_po}")
        print(" -> Nejvíc rostoucí čísla (τ, p):")
        for v in nejvic_rostouci:
            print(f"    číslo {v['cislo']:02d}: τ={v['tau']:.3f}, p={v['p']:.4f}")
        print(" -> Nejvíc klesající čísla (τ, p):")
        for v in nejvic_klesajici:
            print(f"    číslo {v['cislo']:02d}: τ={v['tau']:.3f}, p={v['p']:.4f}")
    else:
        bh_trend = []
        pocet_vyznamnych_trend_pred = pocet_vyznamnych_trend_po = 0
        nejvic_rostouci = nejvic_klesajici = []
        print(" -> Nedostatek dat pro spolehlivý trendový test jednotlivých čísel.")
    print("-" * 60)

    # 2j2. CITLIVOST TRENDOVÉHO TESTU NA VELIKOST ČASOVÉHO OKNA
    # Stejný Mann-Kendallův test jako výše, ale zopakovaný pro víc různých
    # počtů oken (viz POCTY_OKEN_TREND_SWEEP) — od hrubších (méně, delších
    # oken) po jemnější (víc, kratších oken). Pokud se závěr "kolik čísel má
    # významný trend" mezi konfiguracemi hodně liší, znamená to, že hlavní
    # výsledek výše je citlivý na tuhle jednu konkrétní volbu (10 oken) a
    # neměl by se brát jako robustní zjištění.
    print("[STAV] 2j2. Počítám citlivost trendového testu na velikost časového okna...")
    sweep_vysledky_trend = []
    vyznamnost_podle_cisla_sweep = {}  # cislo -> pocet konfiguraci, kde vyslo vyznamne po BH
    for pocet_oken_sweep in POCTY_OKEN_TREND_SWEEP:
        vysledky_sweep, oken_pouzito = trend_vyskytu_cisel(valid_draws, pocet_oken=pocet_oken_sweep)
        if not vysledky_sweep:
            velikost_okna_prazdne = len(valid_draws) // oken_pouzito if oken_pouzito else None
            sweep_vysledky_trend.append({
                "pocet_oken": pocet_oken_sweep, "oken_pouzito": oken_pouzito, "velikost_okna": velikost_okna_prazdne,
                "pred": 0, "po": 0, "cisla_vyznamna": [],
            })
            duvod = (
                f"vzniklo {oken_pouzito} oken, ale Mann-Kendall vyžaduje aspoň 10 bodů"
                if oken_pouzito else "nedostatek dat na vytvoření oken"
            )
            print(f" -> {pocet_oken_sweep} oken: {duvod}.")
            continue
        p_hodnoty_sweep = [(f"číslo {v['cislo']:02d}", v["p"]) for v in vysledky_sweep]
        bh_sweep = benjamini_hochberg(p_hodnoty_sweep)
        pred_sweep = sum(1 for _, p in p_hodnoty_sweep if p < 0.05)
        po_sweep = sum(1 for r in bh_sweep if r["vyznamne"])
        cisla_vyznamna_sweep = [
            int(r["nazev"].split()[-1]) for r in bh_sweep if r["vyznamne"]
        ]
        for cislo_v in cisla_vyznamna_sweep:
            vyznamnost_podle_cisla_sweep[cislo_v] = vyznamnost_podle_cisla_sweep.get(cislo_v, 0) + 1
        velikost_okna_sweep = len(valid_draws) // oken_pouzito if oken_pouzito else None
        sweep_vysledky_trend.append({
            "pocet_oken": pocet_oken_sweep, "oken_pouzito": oken_pouzito, "velikost_okna": velikost_okna_sweep,
            "pred": pred_sweep, "po": po_sweep, "cisla_vyznamna": cisla_vyznamna_sweep,
        })
        print(f" -> {oken_pouzito} oken (~{velikost_okna_sweep} tahů/okno): "
              f"významných před korekcí={pred_sweep}, po korekci={po_sweep}"
              + (f", čísla: {cisla_vyznamna_sweep}" if cisla_vyznamna_sweep else ""))

    max_sweep_konfiguraci = len(POCTY_OKEN_TREND_SWEEP)
    cisla_robustne_vyznamna = sorted(
        [(c, n) for c, n in vyznamnost_podle_cisla_sweep.items() if n >= 2],
        key=lambda x: -x[1]
    )
    if cisla_robustne_vyznamna:
        print(f" -> Čísla významná ve 2+ konfiguracích oken (robustnější nález): {cisla_robustne_vyznamna}")
    else:
        print(" -> Žádné číslo nevyšlo významné ve víc než 1 konfiguraci — hlavní výsledek (10 oken) "
              "vypadá jako artefakt konkrétní volby, ne robustní nález.")
    print("-" * 60)

    # 2k. WAVELETOVÁ ANALÝZA TRENDŮ V ČASE (Haarova DWT)
    # Mann-Kendall (výše) umí zachytit jen MONOTÓNNÍ trend (roste/klesá jedním
    # směrem). Wavelet navíc umí odhalit KMITÁNÍ s určitou periodou, i když
    # žádný monotónní trend není — proto se počítá zvlášť, jako doplněk.
    print("[STAV] 2k. Počítám waveletovou analýzu trendů v čase...")
    wavelet_soucty = haar_wavelet_energie_po_urovnich(soucty_v_case)
    if wavelet_soucty is not None:
        dom_soucty = wavelet_soucty["dominantni"]
        print(f" -> Dominantní škála (součty tahů): cyklus ~{dom_soucty['delka_cyklu']} tahů "
              f"(podíl energie: {dom_soucty['energie_podil'] * 100:.1f} %)")
        for u in wavelet_soucty["urovne"]:
            print(f"    cyklus ~{u['delka_cyklu']:>5} tahů: {u['energie_podil'] * 100:5.1f} % energie")
    else:
        dom_soucty = None
        print(" -> Nedostatek dat pro waveletovou analýzu součtů tahů.")

    # Totéž, ale po jednotlivých číslech — na stejných časových oknech jako
    # trend výskytu výše (v['serie']), pouze orientační kvůli malému počtu
    # bodů (jen `pocet_oken_trend` oken na číslo).
    wavelet_cisla = []
    if vysledky_trend:
        for v in vysledky_trend:
            w_c = haar_wavelet_energie_po_urovnich(v["serie"])
            if w_c is not None and w_c["dominantni"] is not None:
                wavelet_cisla.append({
                    "cislo": v["cislo"],
                    "delka_cyklu_oken": w_c["dominantni"]["delka_cyklu"],
                    "energie_podil": w_c["dominantni"]["energie_podil"],
                })
    nejvic_periodicka = sorted(wavelet_cisla, key=lambda w: w["energie_podil"], reverse=True)[:5]
    if nejvic_periodicka:
        print(" -> Nejsilnější zdánlivá periodicita po číslech (orientační, málo bodů):")
        for w in nejvic_periodicka:
            print(f"    číslo {w['cislo']:02d}: cyklus ~{w['delka_cyklu_oken']} oken, "
                  f"podíl energie {w['energie_podil'] * 100:.1f} %")
    print("-" * 60)

    # 2l. MONTE CARLO VALIDACE EXISTUJÍCÍCH NÁLEZŮ
    # Nezávislé, čistě simulační přeověření tří výše uvedených nálezů —
    # chí-kvadrát (generativní MC: skutečně férová losování), Mann-Kendall
    # a wavelet na součtech tahů (permutační MC: stejná data, zamíchané
    # pořadí). Slouží k ověření, že asymptotické/aproximativní p-hodnoty
    # výše nejsou artefaktem použitého vzorce.
    print("[STAV] 2l. Počítám Monte Carlo validaci existujících nálezů...")
    mc_chi2 = monte_carlo_validace_chi2(total_draws, chi2_stat)
    if mc_chi2 is not None:
        print(f" -> Chí-kvadrát: p (korigovaný vzorec)={chi2_p:.4f} vs. p (Monte Carlo, "
              f"{mc_chi2['pocet_simulaci']} simulací skutečných losování)={mc_chi2['p_mc']:.4f}")

    def _mk_tau_stat(seq):
        vysl = mann_kendall_test(seq)
        return vysl["tau"] if vysl is not None else None

    pocet_simulaci_perm = max(100, min(500, int(1_000_000 / max(len(soucty_v_case), 1))))
    mc_mk = monte_carlo_permutace_test(soucty_v_case, _mk_tau_stat, pocet_simulaci=pocet_simulaci_perm)
    if mc_mk is not None and vysledek_mk is not None:
        print(f" -> Mann-Kendall (součty tahů): p (asymptotický)={vysledek_mk['p']:.4f} vs. "
              f"p (Monte Carlo, {mc_mk['pocet_simulaci']} permutací)={mc_mk['p_mc']:.4f}")

    def _wavelet_max_energie_stat(seq):
        w = haar_wavelet_energie_po_urovnich(seq)
        return w["dominantni"]["energie_podil"] if (w is not None and w["dominantni"] is not None) else None

    mc_wavelet = monte_carlo_permutace_test(soucty_v_case, _wavelet_max_energie_stat, pocet_simulaci=pocet_simulaci_perm)
    if mc_wavelet is not None:
        print(f" -> Wavelet (součty tahů): dominantní podíl energie={mc_wavelet['stat_pozorovana'] * 100:.1f} % · "
              f"p (Monte Carlo, {mc_wavelet['pocet_simulaci']} permutací)={mc_wavelet['p_mc']:.4f}")
    print("-" * 60)

    # 2l2. PŘECHODY MEZI ČÍSLY: ODPOLEDNE vs. VEČER (formální srovnání matic přechodů)
    # Viz PRECHODY_* nahoře. Nulové rozdělení = simulace férové loterie se stejnou
    # strukturou historie; p-hodnoty buněk jsou korigované na mnohonásobné testování.
    prechody_cas_html = ""
    vysledky_prechody_cas = []
    if PRECHODY_CAS_ZAPNOUT and any(t in ("odpoledne", "vecer") for t in valid_times):
        print("[STAV] 2l2. Porovnávám přechody mezi čísly: odpoledne vs. večer...")
        NAZVY_REZIMU_PRECHODY = {
            "cilovy": "Režim „cílový“: přechod do odpoledního tahu (z předchozího večera) vs. přechod do večerního tahu (z odpoledne)",
            "stejny": "Režim „stejný čas“: odpoledne → další odpoledne vs. večer → další večer",
        }
        sekce_cisla, schemata_popisky = {}, {}
        for nazev_sch, polozky in PRECHODY_SEKCE.items():
            popisky, cisla_sekci = [], []
            for polozka in polozky:
                pop, cis = _popisek_sekce(polozka)
                popisky.append(pop)
                cisla_sekci.append(cis)
            sekce_cisla[nazev_sch] = cisla_sekci
            schemata_popisky[nazev_sch] = popisky
        for rezim in PRECHODY_REZIMY:
            if rezim not in NAZVY_REZIMU_PRECHODY:
                print(f" !! PRECHODY_REZIMY: neznámý režim {rezim!r} — přeskakuji.")
                continue
            vysl = analyzuj_prechody_odpoledne_vecer(
                valid_draws, valid_times, rezim, sekce_cisla,
                jen_stridani=PRECHODY_JEN_STRIDANI,
                od_prvniho_odpoledne=PRECHODY_OD_PRVNIHO_ODPOLEDNE,
                pocet_simulaci=PRECHODY_POCET_SIMULACI, top_n=PRECHODY_TOP_N,
            )
            if vysl is None:
                print(f" -> Režim {rezim}: nedostatek dat (méně než 200 dvojic v některé skupině).")
                continue
            vysledky_prechody_cas.append((rezim, vysl))
        # BH korekce omnibus p-hodnot napříč schématy (zvlášť pro každý režim)
        p_bh_omnibus_prechody = {}
        for rezim, vysl in vysledky_prechody_cas:
            bh = benjamini_hochberg([(sch["nazev"], sch["p_omnibus"]) for sch in vysl["sekce"]])
            for rr in bh:
                p_bh_omnibus_prechody[(rezim, rr["nazev"])] = rr["p_upravena"]
            print(f" -> {NAZVY_REZIMU_PRECHODY[rezim]}")
            print(f"    dvojic: odpoledne {vysl['nA']}, večer {vysl['nB']} · simulací {vysl['pocet_simulaci']}")
            print(f"    všech 49×49 buněk: omnibus p={vysl['p_omnibus']:.3f}, max|z|={abs(vysl['max_z']):.2f}, "
                  f"p korigované={vysl['p_max_z']:.3f}")
            for sch in vysl["sekce"]:
                print(f"    {sch['nazev']}: omnibus p={sch['p_omnibus']:.3f} "
                      f"(BH {p_bh_omnibus_prechody[(rezim, sch['nazev'])]:.3f}), "
                      f"nejmenší p buňky={min(b['p_adj'] for b in sch['bunky']):.3f}")
                _nb = max(sch["bunky"], key=lambda b: abs(b["z"]))
                _pp = schemata_popisky[sch["nazev"]]
                print(f"      největší blok: {_pp[_nb['od']]} -> {_pp[_nb['do']]}: odp {_nb['xA']}× | več {_nb['xB']}× | z={_nb['z']:+.2f}")
            print("    největší rozdíly (odpoledne vs. večer):")
            for b in vysl["nejvetsi_rozdily"][:PRECHODY_TOP_N]:
                print(f"      {b['od']:02d}->{b['do']:02d}: odp {b['xA']}× (lift {b['liftA']:.2f}) | "
                      f"več {b['xB']}× (lift {b['liftB']:.2f}) | z={b['z']:+.2f}, p korig.={b['p_adj']:.3f}")
        if vysledky_prechody_cas:
            prechody_cas_html = _prechody_cas_html(
                vysledky_prechody_cas, NAZVY_REZIMU_PRECHODY, schemata_popisky,
                p_bh_omnibus_prechody, PRECHODY_TOP_N)
        print("-" * 60)

    # interaktivní tabulka nejvýraznějších odchylek od nezávislosti (počet tahů volí uživatel v reportu)
    prechody_interaktivni_html = ""
    if PRECHODY_CAS_ZAPNOUT and any(t in ("odpoledne", "vecer") for t in valid_times):
        _sekce_pro_widget = []
        for _nazev_sch, _polozky in PRECHODY_SEKCE.items():
            _sekce_pro_widget.append({"n": _nazev_sch, "s": [
                {"l": _pp, "c": _cc} for _pp, _cc in (_popisek_sekce(x) for x in _polozky)]})
        _casy_kod = "".join("O" if t == "odpoledne" else "V" if t == "vecer" else "?" for t in valid_times)
        _vychozi_n = PRECHODY_INTERAKTIVNI_VYCHOZI_N if PRECHODY_INTERAKTIVNI_VYCHOZI_N else len(valid_draws)
        prechody_interaktivni_html = (
            _PRECHODY_INTERAKTIVNI_SABLONA
            .replace("__SEKCE__", json.dumps(_sekce_pro_widget, ensure_ascii=False, separators=(",", ":")))
            .replace("__DEFN__", str(min(max(int(_vychozi_n), 200), len(valid_draws))))
        )

    # sdílená data pro interaktivní widgety (jednou na stránku)
    _casy_sdilene = "".join("O" if t == "odpoledne" else "V" if t == "vecer" else "?" for t in valid_times)
    maxa_data_script_html = (
        "<script>window.MAXA_DRAWS=" + json.dumps([sorted(d) for d in valid_draws], separators=(",", ":"))
        + ";window.MAXA_TIMES=" + json.dumps(_casy_sdilene) + ";</script>"
    )
    pozice_interaktivni_html = _POZICE_INTERAKTIVNI_SABLONA

    # 2l3. POZICE ČÍSEL → PŘECHOD DO DALŠÍHO TAHU (T², shrinkage, simulace férové loterie)
    pozice_prechody_html = ""
    _poz_obecny_cache = {}
    if PRECHODY_POZICE_ZAPNOUT and len(valid_draws) > 500:
        print("[STAV] 2l3. Počítám pozice čísel a přechod do dalšího tahu...")
        vysl_pp = analyzuj_pozice_cisel_prechody(
            valid_draws, pocet_simulaci=PRECHODY_POZICE_POCET_SIMULACI,
            n_min=PRECHODY_POZICE_MIN_N, top_n=PRECHODY_TOP_N)
        if vysl_pp:
            print(f" -> Buněk (pozice × číslo, n ≥ {PRECHODY_POZICE_MIN_N}): {vysl_pp['pocet_bunek']} · "
                  f"p<0,05 před korekcí: {vysl_pp['pocet_p05']} (očekáváno ≈ {vysl_pp['ocekavano_p05']:.1f}) · "
                  f"omnibus p={vysl_pp['p_omnibus_p05']:.3f} · max T²={vysl_pp['max_t2']:.1f}, "
                  f"p korigované={vysl_pp['p_max_t2']:.3f} · τ²={vysl_pp['tau2']:.2f}")
            for b in vysl_pp["top"][:PRECHODY_TOP_N]:
                print(f"    pozice {b['i']}, číslo {b['a']:02d} (n={b['n']}): průměr dalšího tahu "
                      f"{' · '.join(f'{x:.1f}' for x in b['m'])} | součet {b['suma']:.1f} "
                      f"(shrinkage {b['suma_shrunk']:.1f}) | T²={b['t2']:.1f}, p={b['p']:.4f}, p korig.={b['p_adj']:.3f}")
            _radky_pp = "".join(
                f"<tr><td class='mono-num'>{b['i']}</td><td class='mono-num'>{b['a']:02d}</td>"
                f"<td class='mono-num'>{b['n']}</td>"
                f"<td class='mono-num'>{' · '.join(f'{x:.1f}' for x in b['m'])}</td>"
                f"<td class='mono-num'>{b['suma']:.1f}</td><td class='mono-num'>{b['suma_shrunk']:.1f}</td>"
                f"<td class='mono-num'>{b['t2']:.1f}</td><td class='mono-num'>{b['p']:.4f}</td>"
                f"<td class='mono-num'>{b['p_bh']:.3f}</td><td class='mono-num'>{b['p_adj']:.3f}</td></tr>"
                for b in vysl_pp["top"])
            # obecný přechod pro čísla posledního odpoledního a večerního tahu (spočítá se jednou, použije i 2l4)
            for _nm, _cs, _rz in (("odpoledne", posledni_odpoledne_cisla, rozbor_posledniho_odpoledne),
                                  ("večer", posledni_vecer_cisla, rozbor_posledniho_vecera)):
                if _rz and _cs:
                    _poz_obecny_cache[_nm] = poz_rozbor_tahu(
                        valid_draws, sorted(_cs), pocet_simulaci=PRECHODY_POZICE_POSLEDNI_SIMULACI, seed=7001)
            # tabulky rozdělené na čísla posledního odpoledního a večerního tahu (řazeno podle pozice, ne podle p)
            _bunky_pp = {(b["i"], b["a"]): b for b in vysl_pp["bunky"]}
            _hlavicka_pp = ("<thead><tr><th>Pozice</th><th>Číslo</th><th>Počet</th>"
                            "<th>Průměr 1.–6. čísla dalšího tahu</th><th>Průměrný součet</th><th>Součet (shrinkage)</th>"
                            f"<th>T²</th><th>p</th><th>p (BH, {vysl_pp['pocet_bunek']} buněk)</th><th>p (korig., simulace)</th></tr></thead>")
            _tab_posledni_pp = ""
            for _nazev_pp, _cisla_pp, _rozbor_pp, _klic_pp in (
                    ("odpoledního", posledni_odpoledne_cisla, rozbor_posledniho_odpoledne, "odpoledne"),
                    ("večerního", posledni_vecer_cisla, rozbor_posledniho_vecera, "večer")):
                if not _rozbor_pp or not _cisla_pp:
                    continue
                _rr = []
                for _i, _a in enumerate(sorted(_cisla_pp), start=1):
                    _b = _bunky_pp.get((_i, _a))
                    if _b is None:
                        _rr.append(f"<tr><td class='mono-num'>{_i}</td><td class='mono-num'>{_a:02d}</td>"
                                   f"<td colspan='8'>méně než {PRECHODY_POZICE_MIN_N} pozorování — buňka není v analýze</td></tr>")
                        continue
                    _sig = " style='background:rgba(255,193,7,.30);font-weight:600'" if _b["p_adj"] < 0.05 else ""
                    _rr.append(
                        f"<tr{_sig}><td class='mono-num'>{_b['i']}</td><td class='mono-num'>{_b['a']:02d}</td>"
                        f"<td class='mono-num'>{_b['n']}</td>"
                        f"<td class='mono-num'>{' · '.join(f'{x:.1f}' for x in _b['m'])}</td>"
                        f"<td class='mono-num'>{_b['suma']:.1f}</td><td class='mono-num'>{_b['suma_shrunk']:.1f}</td>"
                        f"<td class='mono-num'>{_b['t2']:.1f}</td><td class='mono-num'>{_b['p']:.4f}</td>"
                        f"<td class='mono-num'>{_b['p_bh']:.3f}</td><td class='mono-num'>{_b['p_adj']:.3f}</td></tr>")
                _tab_posledni_pp += (
                    f"<div class='vysledek-nadpis' style='margin-top:1rem'>Čísla posledního {_nazev_pp} tahu: "
                    f"{' · '.join(f'{c:02d}' for c in sorted(_cisla_pp))} (řazeno podle pozice)</div>"
                    f"<div style='overflow-x:auto'><table>{_hlavicka_pp}<tbody>{''.join(_rr)}</tbody></table></div>"
                    + _poz_matice_html(_poz_obecny_cache.get(_klic_pp), nadpisy=("Konkrétní čísla dalšího tahu — ", "Konkrétní čísla dalšího tahu — "))
                    + _tab_cisla_pred_korekci_html(_poz_obecny_cache.get(_klic_pp), _nazev_pp))
            _zaver_pp = ("Žádná buňka nevybočuje po korekci z náhodného kolísání férové loterie; i shrinkage odhad "
                         "průměrného součtu je prakticky na teoretických 150."
                         if vysl_pp["p_max_t2"] >= 0.05 else
                         "Aspoň jedna buňka vyšla i po korekci pod 0,05 — vzhledem k počtu buněk to bere jako podnět "
                         "k ověření na nových datech, ne jako důkaz struktury.")
            pozice_prechody_html = f"""
  <section class="card">
    <h2>Pozice čísel → přechod do dalšího tahu
      <span class="badge badge--good">{vysl_pp['pocet_bunek']} buněk · simulace férové loterie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Pro každé číslo <b>a</b> na pozici <b>i</b> (i-té nejmenší v seřazeném tahu) se vezmou všechny NÁSLEDUJÍCÍ
      tahy a spočítá se vektor průměrů jejich 6 pozic, Hotellingovo T² proti teorii férové loterie (teoretické
      střední hodnoty i kovariance pořádkových statistik; teoretický průměr 1.–6. čísla:
      {' · '.join(f'{x:.1f}' for x in vysl_pp['mu'])}, součet {vysl_pp['mu_suma']:.0f}) a průměrný součet
      s <b>shrinkage</b> (empirický Bayes: buňky s málo pozorováními se stáhnou k teoretickému průměru; míra
      stažení vychází z rozptylu mezi buňkami τ² = {vysl_pp['tau2']:.2f}). Korigované p se kalibruje {vysl_pp['pocet_simulaci']}
      simulacemi férové loterie se stejnou historií. Čistě popisné — nic z toho nepředpovídá další tah.
    </p>
    <p class="mono" style="font-size:.85rem; margin:0 0 .8rem;">
      Dvojic tahů: {vysl_pp['pocet_dvojic']} · buněk s ≥ {PRECHODY_POZICE_MIN_N} pozorováními: {vysl_pp['pocet_bunek']} ·
      s p &lt; 0,05 před korekcí: {vysl_pp['pocet_p05']} (při férové loterii ≈ {vysl_pp['ocekavano_p05']:.1f}) ·
      omnibus p = {vysl_pp['p_omnibus_p05']:.3f} · největší T² = {vysl_pp['max_t2']:.1f} (p korigované na všechny buňky = {vysl_pp['p_max_t2']:.3f})
    </p>
    {_tab_posledni_pp}
    <p style="color:var(--text-dim); font-size:.8rem; margin:.4rem 0 0;">Tabulky jsou řazené podle pozice čísla v tahu, ne podle p-hodnoty.
      BH a korigované p se tu počítají přes všech {vysl_pp['pocet_bunek']} buněk celé historie (jiný soubor než
      6 čísel v kartách „Poziční přechody posledního … tahu“ níže).</p>
    <details style="margin-top:.8rem;"><summary style="cursor:pointer;">Nejvýraznější buňky celé historie podle p (seřazeno vzestupně)</summary>
      <div style="overflow-x:auto"><table>{_hlavicka_pp}<tbody>{_radky_pp}</tbody></table></div></details>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{_zaver_pp}</p>
  </section>

  {_POZICE_PRECHODY_SABLONA}
"""
        print("-" * 60)

    # 2l4. POZIČNÍ PŘECHODY ČÍSEL POSLEDNÍHO ODPOLEDNÍHO A VEČERNÍHO TAHU + srovnání s dosavadním rozborem
    pozice_posledni_html = ""
    if PRECHODY_POZICE_ZAPNOUT and (rozbor_posledniho_odpoledne or rozbor_posledniho_vecera):
        print("[STAV] 2l4. Poziční přechody čísel posledního odpoledního a večerního tahu...")
        casti_pp = []
        _souhrn_store = []
        _ADJ = {"odpoledne": "odpolední", "večer": "večerní"}
        _ADJ_GEN = {"odpoledne": "odpoledního", "večer": "večerního"}
        for nazev_c, cisla_c, rozbor_c, retezec_c in [
            ("odpoledne", posledni_odpoledne_cisla, rozbor_posledniho_odpoledne, odpoledne_chrono),
            ("večer", posledni_vecer_cisla, rozbor_posledniho_vecera, vecer_chrono),
        ]:
            if not rozbor_c:
                continue
            vysl_ob = _poz_obecny_cache.get(nazev_c) or poz_rozbor_tahu(
                valid_draws, sorted(cisla_c), pocet_simulaci=PRECHODY_POZICE_POSLEDNI_SIMULACI, seed=7001)
            vysl_st = poz_rozbor_tahu(retezec_c, sorted(cisla_c),
                                      pocet_simulaci=PRECHODY_POZICE_POSLEDNI_SIMULACI, seed=7002)
            for rez_n, vv in (("obecný přechod (každý tah → další tah)", vysl_ob),
                              (f"přechod do příštího {_ADJ_GEN[nazev_c]} tahu (řetězec jen {_ADJ[nazev_c]}ch tahů)", vysl_st)):
                print(f" -> Poslední {_ADJ[nazev_c]} tah {sorted(cisla_c)} — {rez_n}:")
                for r in vv["radky"]:
                    if r.get("nedostatek"):
                        print(f"    pozice {r['i']}, {r['a']:02d}: n={r['n']} (málo pozorování)")
                        continue
                    nej = r["nejlepsi"]
                    nej_txt = (f"nejsilnější poziční přechod -> {nej[0]}. {nej[1]:02d}: {nej[2]}× (oček. {nej[3]:.1f}), "
                               f"z={nej[4]:+.2f}, p(sim.)={r['p_sim_komba']:.3f}") if nej else \
                        "nejsilnější poziční přechod: nelze určit (příliš málo pozorování)"
                    print(f"    pozice {r['i']}, {r['a']:02d} (n={r['n']}): průměr dalšího tahu "
                          f"{' · '.join(f'{x:.1f}' for x in r['m'])} | T²={r['t2']:.1f}, p={r['p']:.4f}, "
                          f"p(BH)={r['p_bh']:.3f}, p(sim.)={r['p_sim_t2']:.3f} | {nej_txt}")
            _souhrn_store.append((_ADJ[nazev_c], sorted(cisla_c), rozbor_c, vysl_ob, vysl_st))
            sekce_obecny = _poz_posledni_html(
                nazev_c, cisla_c, vysl_ob, rozbor_c, "Obecný přechod: poslední tah → každý další tah (srovnání se sloupcem „Nejsilnější přechod“)",
                "prechod_m", "prechod_pocet", "prechod_ocekavano", "prechod_p_upravene")
            sekce_stejny = _poz_posledni_html(
                nazev_c, cisla_c, vysl_st, rozbor_c, f"Přechod do příštího {_ADJ_GEN[nazev_c]} tahu (srovnání se sloupcem „Přechod do příštího {'odpoledne' if nazev_c == 'odpoledne' else 'večera'}“)",
                "prechod_m_cas", "prechod_pocet_cas", "prechod_ocekavano_cas", "prechod_p_upravene_cas")
            casti_pp.append(f"""
  <section class="card">
    <h2>Poziční přechody posledního {_ADJ_GEN[nazev_c]} tahu — srovnání s rozborem výše
      <span class="badge badge--good">{PRECHODY_POZICE_POSLEDNI_SIMULACI} simulací férové loterie</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">Poslední {_ADJ[nazev_c]} tah: {' · '.join(f'{c:02d}' for c in sorted(cisla_c))}
      (pozice 1–6 = od nejmenšího po největší)</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .6rem;">
      Pro každé číslo tohoto tahu (číslo <b>a</b> na pozici <b>i</b>) se vezmou všechny jeho historické následné tahy.
      Tabulka A ukazuje průměr 6 pozic dalšího tahu, Hotellingovo T² proti teorii férové loterie a shrinkage součet.
      Tabulka B srovnává dosavadní „nejsilnější přechod“ (bez ohledu na pozici) s jeho rozkladem podle pozic
      a s nejsilnějším pozičním přechodem a@i → b@j. Korekce: BH přes 6 čísel tahu a simulace férové loterie
      (maximum přes těchto 6 čísel — čísla posledního tahu jsou zvolena předem). Čistě popisné; losování nemá
      paměť, historická četnost přechodu neříká nic o dalším tahu.
    </p>
    {sekce_obecny}
    {sekce_stejny}
  </section>
""")
        # --- přechody podle SLOTU NÁSLEDUJÍCÍHO TAHU z historie ---
        _store_nasl = []
        if "odpoledne" in valid_times:
            _p0 = valid_times.index("odpoledne")
            _ix_pm = [t for t in range(_p0, len(valid_times) - 1) if valid_times[t + 1] == "odpoledne"]
            _ix_ev = [t for t in range(_p0, len(valid_times) - 1) if valid_times[t + 1] == "vecer"]
            for _nm, _cs, _rz in (("odpolední", posledni_odpoledne_cisla, rozbor_posledniho_odpoledne),
                                  ("večerní", posledni_vecer_cisla, rozbor_posledniho_vecera)):
                if _rz and _cs:
                    _v_pm = poz_rozbor_tahu(valid_draws, sorted(_cs), pocet_simulaci=PRECHODY_POZICE_POSLEDNI_SIMULACI,
                                            seed=7101, ix_dvojic=_ix_pm)
                    _v_ev = poz_rozbor_tahu(valid_draws, sorted(_cs), pocet_simulaci=PRECHODY_POZICE_POSLEDNI_SIMULACI,
                                            seed=7102, ix_dvojic=_ix_ev)
                    _store_nasl.append((_nm, sorted(_cs), _v_pm, _v_ev))
                    for _lbl, _vv in (("následuje odpolední", _v_pm), ("následuje večerní", _v_ev)):
                        _ok = [r_ for r_ in _vv["radky"] if not r_.get("nedostatek")]
                        if _ok:
                            _mn = min(r_["p_sim_t2"] for r_ in _ok)
                            print(f" -> Čísla {_nm}ho tahu, {_lbl} tah: dvojic {len(_ix_pm if 'odpolední' in _lbl else _ix_ev)}, "
                                  f"nejmenší p T² = {min(r_['p'] for r_ in _ok):.3f}, korigované (sim.) = {_mn:.3f}")
        _poznamka_dalsi = ""
        try:
            if len(raw_dates) == len(valid_times):
                _dO = raw_dates[[i for i, t in enumerate(valid_times) if t == "odpoledne"][-1]]
                _dV = raw_dates[[i for i, t in enumerate(valid_times) if t == "vecer"][-1]]
                _poznamka_dalsi = (f"Poslední odpolední tah je z {_dO}, poslední večerní z {_dV}: po posledním večerním tahu "
                                   f"následuje odpolední tah, takže pro čísla večerního tahu je nejbližší skutečný další tah ve skupině „následuje ODPOLEDNÍ“.")
        except Exception:
            _poznamka_dalsi = ""
        pozice_posledni_html = (_souhrn12_html(_souhrn_store, PRECHODY_POZICE_POSLEDNI_SIMULACI)
                                + _souhrn_nasl_html(_store_nasl, _poznamka_dalsi) + "".join(casti_pp))
        print("-" * 60)

    # 2l5. POROVNÁNÍ S HISTORIÍ: (A) podobné situace po posledním tahu, (B) nedávné okno vs. zbytek
    porovnani_historie_html = ""
    porovnani_interaktivni_html = _POROVNANI_INTERAKTIVNI_SABLONA if POROVNANI_ZAPNOUT else ""
    if POROVNANI_ZAPNOUT and len(valid_draws) > 1000:
        print("[STAV] 2l5. Porovnávám poslední tahy s historií (podobné situace, nedávná okna)...")
        _sr = [sorted(d) for d in valid_draws]
        _sekce_pc = []
        for _nazev_c, _slot in (("odpolední", "odpoledne"), ("večerní", "vecer")):
            _idx = [i for i, t in enumerate(valid_times) if t == _slot]
            if not _idx:
                continue
            _il = _idx[-1]
            _vk = []
            for _rez in POROVNANI_PODOBNOST_REZIMY:
              for _k in POROVNANI_PODOBNOST_K:
                _r = analogie_posledniho_tahu(_sr, _il, _k, pocet_simulaci=POROVNANI_POCET_SIMULACI,
                                              seed=9100 + _k + (50 if _rez == "pozice" else 0), rezim=_rez)
                _vk.append(_r)
                _rez_txt = "shoda čísel" if _rez == "cisla" else "shoda na stejných pozicích"
                if _r.get("malo"):
                    print(f" -> Poslední {_slot} tah {_sr[_il]}: {_rez_txt} ≥{_k}: jen {_r['n']} podobných tahů (málo).")
                else:
                    _m_txt = " · ".join("%.1f" % p_["m"] for p_ in _r["pozice"])
                    print(f" -> Poslední {_slot} tah {_sr[_il]}: {_rez_txt} ≥{_k}: n={_r['n']} (oček. {_r['ocekavano_n']:.0f}), "
                          f"průměr dalšího tahu {_m_txt}, "
                          f"součet {_r['suma']:.1f} (z {_r['z_suma']:+.2f}), T²={_r['t2']:.1f}, p={_r['p']:.3f}")
            _sekce_pc.append((_nazev_c, _sr[_il], _vk))
        _okna_vysl = []
        for _W in POROVNANI_OKNA:
            _rw = porovnej_okno_s_historii(_sr, _W, pocet_simulaci=POROVNANI_POCET_SIMULACI, seed=9200 + _W)
            if _rw is None:
                print(f" !! POROVNANI_OKNA: okno {_W} je mimo rozsah (30 až počet tahů − 500) — přeskakuji.")
                continue
            _okna_vysl.append(_rw)
            print(f" -> Posledních {_W} tahů vs. zbytek: χ² omnibus p={_rw['p_chi']:.3f}, max|z|={_rw['maxz']:.2f} "
                  f"(p korig. {_rw['p_maxz']:.3f}), pozice T² p={_rw['p_t2']:.3f}, součet z={_rw['z_suma']:+.2f}, "
                  f"překryv {_rw['prek_w']:.3f} vs. {_rw['prek_h']:.3f} (z {_rw['z_prek']:+.2f})")
        porovnani_historie_html = _porovnani_html(_sekce_pc, _okna_vysl, POROVNANI_POCET_SIMULACI)
        print("-" * 60)

    # 2l6. NAVAZUJÍCÍ ANALÝZY ČÍSEL POSLEDNÍHO TAHU
    nav_html = ""
    nav_interaktivni_html = _NAV_INTERAKTIVNI_SABLONA if NAV_ZAPNOUT else ""
    if NAV_ZAPNOUT and len(valid_draws) > 4000:
        print("[STAV] 2l6. Navazující analýzy čísel posledního odpoledního a večerního tahu...")
        _srn = [sorted(d) for d in valid_draws]
        _iO = [i for i, t in enumerate(valid_times) if t == "odpoledne"]
        _iV = [i for i, t in enumerate(valid_times) if t == "vecer"]
        if _iO and _iV:
            _cO, _cV = _srn[_iO[-1]], _srn[_iV[-1]]
            _c12 = sorted(set(_cO) | set(_cV))
            _stitek = {c: ("obě" if (c in _cO and c in _cV) else ("odpolední" if c in _cO else "večerní")) for c in _c12}
            _datumy = [str(x) for x in (raw_dates if len(raw_dates) == len(valid_draws) else [])]
            _nav = {"cisla": _c12, "stitek": _stitek}
            _nav["mezery"] = nav_mezery(_srn, pocet_simulaci=NAV_POCET_SIMULACI)
            _nav["navraty"] = nav_navraty(_srn, _c12, max_lag=NAV_MAX_LAG, pocet_simulaci=NAV_POCET_SIMULACI)
            _nav["skupiny"] = [("odpolední", nav_skupiny(_srn, _cO)), ("večerní", nav_skupiny(_srn, _cV))]
            # BH korekce přes všech 70 skupin z obou posledních tahů (obě jsou zvolené předem)
            _vsechny_sk = [r for _n, rs in _nav["skupiny"] for r in rs]
            _bh70 = {x["nazev"]: x["p_upravena"] for x in benjamini_hochberg([(str(i), r["p"]) for i, r in enumerate(_vsechny_sk)])}
            for _i, _r in enumerate(_vsechny_sk):
                _r["p_bh"] = _bh70[str(_i)]
            if _datumy:
                _nav["vyvoj"] = nav_vyvoj(_srn, _datumy, _c12, B=NAV_BLOK)
            _nav["overeni"] = nav_overeni(_srn, H=NAV_OVERENI_H) if NAV_OVERENI_H else None
            if "vyvoj" in _nav:
                nav_html = _nav_html(_nav)
            _top_m = sorted(_nav["mezery"]["radky"], key=lambda r: r["p"])[:3]
            print(" -> 1) mezery: nejdelší " + ", ".join(f"{r['c']:02d} ({r['mezera']} tahů, p BH {r['p_bh']:.3f})" for r in _top_m)
                  + f" · rozdělení mezer: p = {_nav['mezery']['p_glob']:.3f}")
            _min_nv = min(_nav["navraty"]["out"][c]["p_souhrn_bh"] for c in _c12)
            print(f" -> 2) návraty: nejmenší p (BH) součtu lagů = {_min_nv:.3f}")
            _min_sk = min(r["p_bh"] for _n, rs in _nav["skupiny"] for r in rs)
            print(f" -> 3) dvojice/trojice: nejmenší p (BH) = {_min_sk:.3f}")
            if "vyvoj" in _nav:
                _vo = _nav["vyvoj"]["out"]
                print(f" -> 4) vývoj: nejmenší p (BH) χ² = {min(_vo[c]['p_chi_bh'] for c in _c12):.3f}, trend = {min(_vo[c]['p_mk_bh'] for c in _c12):.3f}, "
                      f"rok = {min(_vo[c]['p_rok'] for c in _c12):.3f}")
            if _nav["overeni"]:
                for _r in _nav["overeni"]["radky"]:
                    print(f" -> 5) ověření: {_r['nazev'][:70]}: {_r['o']:.0f} vs. {_r['E']:.1f}, p = {_r['p']:.3f}")
        print("-" * 60)

    # 2l7. VÝBĚR ČÍSEL PRO SÁZENÍ (walk-forward test pravidel + generátor)
    sazeni_html = ""
    if SAZENI_ZAPNOUT and len(valid_draws) > 5000:
        print("[STAV] 2l7. Test pravidel pro výběr čísel (walk-forward) proti náhodě...")
        _sr7 = [sorted(d) for d in valid_draws]
        _bt = sazeni_backtest(_sr7, times=valid_times, W=SAZENI_W, warm=SAZENI_WARMUP)
        _posl7 = {}
        for _g, _slot in (("odpoledne", "odpoledne"), ("vecer", "vecer")):
            _ii = [i for i, t in enumerate(valid_times) if t == _slot]
            if _ii:
                _posl7[_g] = _sr7[_ii[-1]]
        _posl7["vse"] = _sr7[-1]
        for _g, _rs in _bt["radky_g"].items():
            for _r in _rs:
                print(f" -> [{_g:9s}] {_r['pravidlo']:7s}: n={_r['n']}, průměrná shoda {_r['mean']:.4f} (oček. {_bt['E']:.4f}), z={_r['z']:+.2f}, p={_r['p']:.3f}"
                      + ("" if _r["p_bh"] is None else f", p(BH)={_r['p_bh']:.3f}") + f" · tipy: {_r['tipy']}")
        sazeni_html = _sazeni_html(_bt, _posl7)
        print("-" * 60)

    # 2l8. STRUKTURA TAHU A SEKCE (přechody nezávislé na pořadí čísel)
    struktura_html = ""
    if STRUKTURA_ZAPNOUT and len(valid_draws) > 1000:
        print("[STAV] 2l8. Struktura tahu a sekce — přechody z posledních tahů...")
        _sr8 = [sorted(d) for d in valid_draws]
        _iO8 = [i for i, t in enumerate(valid_times) if t == "odpoledne"]
        _iV8 = [i for i, t in enumerate(valid_times) if t == "vecer"]
        if _iO8 and _iV8:
            _posl8 = {"odpolední": _sr8[_iO8[-1]], "večerní": _sr8[_iV8[-1]]}
            _res8 = struktura_analyza(_sr8, {"odpolední": _iO8[-1], "večerní": _iV8[-1]}, pocet_simulaci=STRUKTURA_POCET_SIMULACI)
            _c12_8 = sorted(set(_posl8["odpolední"]) | set(_posl8["večerní"]))
            _stit8 = {c: ("obě" if (c in _posl8["odpolední"] and c in _posl8["večerní"]) else
                          ("odpolední" if c in _posl8["odpolední"] else "večerní")) for c in _c12_8}
            _schemata8 = {}
            for _sn, _pol in PRECHODY_SEKCE.items():
                _schemata8[_sn] = [_popisek_sekce(x) for x in _pol]
            _sek8 = sekce_analyza(_sr8, _c12_8, _schemata8)
            for _fk, _v in _res8["vlastnosti"].items():
                print(f" -> {_v['nazev']}: χ² závislosti {_v['chi']:.1f} (simulace {_v['sim_prumer']:.1f}), p = {_v['p_glob']:.3f}")
            print(f" -> poslední tahy, nejmenší p (BH, 10 testů) = {min(r['p_bh'] for r in _res8['posledni']):.3f}")
            for _sn, _v in _sek8.items():
                print(f" -> sekce „{_sn}“: nejmenší p (BH, 12 čísel) = {min(r['p_bh'] for r in _v['radky']):.3f}")
            struktura_html = _struktura_html(_res8, _posl8, _sek8, _stit8, STRUKTURA_POCET_SIMULACI)
        print("-" * 60)

    # 2l9. SOUSEDNÍ ČÍSLA V ČASE
    sousedni_html = ""
    if SOUSEDNI_ZAPNOUT and len(valid_draws) > 1000 and len(raw_dates) == len(valid_draws):
        print("[STAV] 2l9. Sousední čísla v čase...")
        _rs = sousedni_cas([sorted(d) for d in valid_draws], [str(x) for x in raw_dates], SOUSEDNI_OKNA, B=SOUSEDNI_BLOK)
        print(f" -> teorie: aspoň 1 sousední dvojice v {100 * _rs['T']['p_any']:.1f} % tahů, průměr {_rs['T']['mean']:.3f}; celá historie {100 * _rs['celkem_share']:.1f} %")
        for _x in _rs["okna"]:
            print(f"    posledních {_x['W']:5d}: podíl {100 * _x['share']:.1f} % (z {_x['z_share']:+.2f}, p {_x['p_share']:.3f}, BH {_x['bh_share']:.3f}), "
                  f"průměr dvojic {_x['mean']:.3f} (z {_x['z_mean']:+.2f})")
        print(f" -> trend po blocích: τ = {_rs['mk_all']['tau']:+.3f}, p = {_rs['mk_all']['p']:.3f}; χ² bloků p = {_rs['p_chi']:.3f}")
        sousedni_html = _sousedni_html(_rs, _SOUSEDNI_WIDGET_SABLONA)
        print("-" * 60)

    # 2l10. SOUHRN KONKRÉTNÍCH ČÍSEL NAPŘÍČ ANALÝZAMI (hlasování) — příští tah a tah po něm
    hlasovani_html = ""
    if HLASOVANI_ZAPNOUT and len(valid_draws) > 3000 and "odpoledne" in valid_times and "vecer" in valid_times:
        print("[STAV] 2l10. Souhrn konkrétních čísel napříč analýzami (hlasování)...")
        import datetime as _dt
        _K = HLASOVANI_K
        _N = len(valid_draws)
        _sr10 = [sorted(d) for d in valid_draws]
        _p0 = valid_times.index("odpoledne")
        _posledni_slot = valid_times[-1]
        _nazvy_slotu = {"odpoledne": "odpolední", "vecer": "večerní"}
        _okno100 = {c: sum(1 for d in _sr10[-100:] if c in d) for c in range(1, 50)}
        _last10 = {}
        for _t, _d in enumerate(_sr10):
            for _c in _d:
                _last10[_c] = _t
        _mezera = {c: _N - 1 - _last10.get(c, -1) for c in range(1, 50)}
        try:
            _datum_posl = _dt.date.fromisoformat(str(raw_dates[-1])) if len(raw_dates) == len(valid_draws) else None
        except Exception:
            _datum_posl = None
        _bloky10, _mozn10, _n_analyz, _souhrn_log = [], [], 0, []
        _cile_info = []
        _cile = []
        _s1 = "odpoledne" if _posledni_slot == "vecer" else "vecer"
        _cile.append((_s1, 0))
        _cile.append(("vecer" if _s1 == "odpoledne" else "odpoledne", 1))
        for _pristi_slot, _delta in _cile:
            _pristi_txt = _nazvy_slotu[_pristi_slot]
            _jiny_slot = "vecer" if _pristi_slot == "odpoledne" else "odpoledne"
            # datum cílového tahu: po večerním tahu následuje odpolední tah dalšího dne a po něm večerní téhož dne
            _datum_cil = None
            if _datum_posl is not None:
                if _posledni_slot == "vecer":
                    _datum_cil = _datum_posl + _dt.timedelta(days=1)             # příští i následující tah jsou další den
                else:
                    _datum_cil = _datum_posl if _delta == 0 else _datum_posl + _dt.timedelta(days=1)
            _hlasy, _popisy = {}, {}

            def _reg(nazev, zkr, pravidlo, cisla):
                _hlasy[nazev] = [int(c) for c in cisla][:_K]
                _popisy[nazev] = (zkr, pravidlo)

            # 1) Markovův řetězec zvlášť odpoledne vs. večer
            try:
                _chain = [d for d, t in zip(_sr10, valid_times) if t == _pristi_slot]
                _sk = _prechodove_skore(_chain, [(i, i + 1) for i in range(len(_chain) - 1)], _chain[-1])
                _reg("Markovův řetězec zvlášť: odpoledne vs. večer", "M",
                     f"řetězec jen {_pristi_txt}ch tahů (poslední {_pristi_txt} tah → příští): součet z-skóre přechodů z jeho čísel", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Markov zvlášť: {_e}")
            # 2) Přechody mezi čísly: odpoledne vs. večer (podle času cílového tahu)
            try:
                _krok = 1 + _delta
                _pary = [(t, t + _krok) for t in range(_p0, _N - _krok) if valid_times[t + _krok] == _pristi_slot]
                _sk = _prechodove_skore(_sr10, _pary, _sr10[-1])
                _reg("Přechody mezi čísly: odpoledne vs. večer", "Př",
                     f"přechody do {_pristi_txt}ho tahu{' (o 2 tahy dál)' if _delta else ''} od vzniku odpoledních tahů: součet z-skóre přechodů z čísel posledního tahu", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Přechody odp./več.: {_e}")
            # 3) nejvýraznější odchylky od nezávislosti
            try:
                _kl = "top_odpoledne" if _pristi_slot == "odpoledne" else "top_vecer"
                _rr = [r for rez, r in vysledky_prechody_cas if rez == "cilovy"][0]
                _bb = []
                for _c in sorted([x for x in _rr[_kl] if x["z"] > 0], key=lambda x: -x["z"]):
                    if _c["do"] not in _bb:
                        _bb.append(_c["do"])
                _reg("Nejvýraznější odchylky od nezávislosti", "Od",
                     f"nejvýraznější nadprůměrné přechody a → b do {_pristi_txt}ho tahu (různá čísla b)", _bb)
            except Exception as _e:
                print(f" !! hlasování: Odchylky od nezávislosti: {_e}")
            # 4) poziční (pořádková) analýza
            try:
                _pmf10 = [None] + [rozdeleni_poradove_statistiky(j, 49, 6) for j in range(1, 7)]
                _okno = _sr10[-1000:]
                _cel = []
                for _j in range(6):
                    _cc = {}
                    for _d in _okno:
                        _cc[_d[_j]] = _cc.get(_d[_j], 0) + 1
                    for _v, _pm in _pmf10[_j + 1].items():
                        _E = len(_okno) * _pm
                        if _E >= 5:
                            _cel.append(((_cc.get(_v, 0) - _E) / math.sqrt(_E * (1 - _pm)), _v))
                _bb = []
                for _z, _v in sorted(_cel, reverse=True):
                    if _v not in _bb:
                        _bb.append(_v)
                _reg("Poziční (pořádková) analýza — konkrétní čísla z posledních tahů", "Po",
                     "nejnadprůměrnější čísla (z) na pozicích 1–6 v posledních 1 000 tazích (různá čísla)", _bb)
            except Exception as _e:
                print(f" !! hlasování: Poziční analýza: {_e}")
            # 5) konkrétní výskyt čísel v posledních tazích
            try:
                _n_okno = 100 if 100 in vyskyt_okna_n else vyskyt_okna_n[0]
                _sk = {c: (vyskyt_pocty[_n_okno][c] - vyskyt_ocekavano[_n_okno]) / vyskyt_sd[_n_okno] for c in range(1, 50)}
                _reg("Konkrétní výskyt čísel v posledních tazích", "Vý",
                     f"čísla s největším přebytkem výskytu (z) v posledních {_n_okno} tazích", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Výskyt čísel: {_e}")
            # 6) historicky nejdelší gap
            try:
                _sk = {r["cislo"]: (r["aktualni_gap"] + _delta) / max(r["max_gap"], 1) for r in tabulka_nejdelsi_gap}
                _reg("Historicky nejdelší gap pro každé číslo", "Gp",
                     "čísla s aktuálním gapem nejblíže jejich historickému rekordu (aktuální / maximální gap)", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Nejdelší gap: {_e}")
            # 7) rozbor posledního tahu
            try:
                _stejny, _jiny = ((rozbor_posledniho_odpoledne, rozbor_posledniho_vecera) if _pristi_slot == "odpoledne"
                                  else (rozbor_posledniho_vecera, rozbor_posledniho_odpoledne))
                _fr = {}
                for _ex in _stejny:
                    if _ex.get("prechod_m_cas") is not None:
                        _z = _fr.setdefault(_ex["prechod_m_cas"], [0, 0])
                        _z[0] += 1
                        _z[1] += _ex.get("prechod_pocet_cas", 0)
                for _ex in _jiny:
                    if _ex.get("prechod_m") is not None:
                        _z = _fr.setdefault(_ex["prechod_m"], [0, 0])
                        _z[0] += 1
                        _z[1] += _ex.get("prechod_pocet", 0)
                _bb = [c for c, _ in sorted(_fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))]
                _reg("Rozbor posledního tahu (odpoledního a večerního)", "Ro",
                     "nejsilnější následník a → m u čísel posledního odpoledního i večerního tahu (nejčastěji vybíraná m)", _bb)
            except Exception as _e:
                print(f" !! hlasování: Rozbor posledního tahu: {_e}")
            # 8) porovnání s historií
            try:
                _fr = {}
                _idx_sekce = 0 if _jiny_slot == "odpoledne" else 1
                _res_k = [r for r in _sekce_pc[_idx_sekce][2] if r.get("rezim", "cisla") == "cisla" and not r.get("malo")][0]
                for _poz, (_b, _o, _E, _z, _p) in enumerate(_res_k["top_nad"]):
                    _fr.setdefault(_b, [0, 0])
                    _fr[_b][0] += 1
                    _fr[_b][1] += 7 - _poz
                for _poz, (_b, _o, _E, _z, _p) in enumerate(_okna_vysl[0]["top_nad"]):
                    _fr.setdefault(_b, [0, 0])
                    _fr[_b][0] += 1
                    _fr[_b][1] += 7 - _poz
                _bb = [c for c, _ in sorted(_fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))]
                _reg("Porovnání s historií — vychází z posledních tahů", "Hi",
                     "čísla nad očekáváním po podobných tazích (shoda ≥ 2 čísel) a v nedávném okně vs. historie", _bb)
            except Exception as _e:
                print(f" !! hlasování: Porovnání s historií: {_e}")
            # 9) mezery čísel
            try:
                _reg("Mezery čísel — kolik tahů už číslo nepadlo", "Mz",
                     "čísla s nejdelší aktuální mezerou (tahů bez výskytu)", _top_podle_skore({c: float(g) for c, g in _mezera.items()}, _K))
            except Exception as _e:
                print(f" !! hlasování: Mezery čísel: {_e}")
            # 10) struktura tahu a sekce
            try:
                _nazev_zakladu = _nazvy_slotu[_jiny_slot]
                _fr = {}
                for _r in _res8["posledni"]:
                    if _r["tah"] == _nazev_zakladu:
                        for _poz, (_c, _o, _E, _z, _pr, _ps) in enumerate(_r["nad"]):
                            _fr.setdefault(_c, [0, 0])
                            _fr[_c][0] += 1
                            _fr[_c][1] += _z
                _bb = [c for c, _ in sorted(_fr.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))]
                _reg("Struktura tahu a sekce — přechody z posledních tahů", "St",
                     "čísla nad očekáváním po třídě posledního tahu (součet, rozpětí, liché, nízké, sousední) — nejčastěji vybíraná", _bb)
            except Exception as _e:
                print(f" !! hlasování: Struktura tahu: {_e}")
            # 11) NOVÁ RODINA „kalendář“: den v týdnu × čas dne cílového tahu
            try:
                if _datum_cil is None:
                    raise ValueError("chybí data")
                _wd = _datum_cil.weekday()
                _idx = [t for t in range(_N) if valid_times[t] == _pristi_slot and t >= (_p0 if _pristi_slot == "odpoledne" else 0)
                        and _dt.date.fromisoformat(str(raw_dates[t])).weekday() == _wd]
                _cnt = {c: 0 for c in range(1, 50)}
                for _t in _idx:
                    for _c in _sr10[_t]:
                        _cnt[_c] += 1
                _E = len(_idx) * 6 / 49
                _sk = {c: (_cnt[c] - _E) / math.sqrt(_E * (43 / 49)) for c in range(1, 50)}
                _dny = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]
                _reg("Kalendář: den v týdnu × čas dne", "Ka",
                     f"čísla s největším přebytkem (z) ve všech {_pristi_txt}ch tazích padlých v {_dny[_wd]} ({len(_idx)} tahů)", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Kalendář: {_e}")
            # 12) NOVÁ RODINA „obnova“: návraty podle lagů 1–10
            try:
                _sk = {}
                for _c in range(1, 50):
                    _P = 0
                    for _t, _d in enumerate(_sr10):
                        if _c in _d:
                            _P |= 1 << _t
                    _s = 0.0
                    for _L in range(1, 11):
                        _src = _N + _delta - _L                 # tah, který leží o L tahů před cílovým
                        if _src < 0 or _src >= _N or not (_P >> _src) & 1:
                            continue
                        _pr = (_P & ((1 << (_N - _L)) - 1)).bit_count()
                        _hit = (_P & (_P >> _L)).bit_count()
                        _Ee = _pr * 6 / 49
                        _s += (_hit - _Ee) / math.sqrt(_pr * (6 / 49) * (43 / 49))
                    _sk[_c] = _s
                _reg("Návraty podle lagů 1–10", "Nl",
                     "čísla, která padla před L tahy a po L tazích se historicky vracela nad očekávání (součet z přes lagy 1–10)", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Návraty podle lagů: {_e}")
            # 13) NOVÁ RODINA „obnova“: hazard z vlastní historie mezer (zhlazený)
            try:
                _gaps = {c: [] for c in range(1, 50)}
                _lp = {}
                for _t, _d in enumerate(_sr10):
                    for _c in _d:
                        if _c in _lp:
                            _gaps[_c].append(_t - _lp[_c] - 1)
                        _lp[_c] = _t
                _vse = [g for c in _gaps for g in _gaps[c]]
                def _haz(lst, g):
                    n_ge = sum(1 for x in lst if x >= g)
                    return (sum(1 for x in lst if x == g) / n_ge) if n_ge else 0.0, n_ge
                _sk = {}
                for _c in range(1, 50):
                    _g = _mezera[_c] + _delta
                    _hp, _nge_p = _haz(_vse, _g)
                    _h, _nge = _haz(_gaps[_c], _g)
                    _m = 30.0
                    _hpost = (_h * _nge + _m * _hp) / (_nge + _m)
                    _sk[_c] = _hpost
                _reg("Hazard podle vlastní historie mezer", "Hz",
                     "zhlazená empirická pravděpodobnost návratu čísla po jeho aktuální mezeře (z vlastních historických mezer čísla)", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Hazard: {_e}")
            # 14) NOVÁ RODINA „dvojice“: společné výskyty s čísly posledního tahu
            try:
                _co = [[0] * 50 for _ in range(50)]
                for _d in _sr10:
                    for _a in _d:
                        for _b in _d:
                            if _a != _b:
                                _co[_a][_b] += 1
                _Ep = _N * (6 * 5) / (49 * 48)
                _sd = math.sqrt(_Ep * (1 - 30 / (49 * 48)))
                _sk = {_b: sum((_co[_a][_b] - _Ep) / _sd for _a in _sr10[-1]) for _b in range(1, 50)}
                _reg("Společné výskyty s čísly posledního tahu", "Sp",
                     "čísla, která s čísly posledního tahu nejčastěji padala ve stejném tahu (součet z-skóre dvojic)", _top_podle_skore(_sk, _K))
            except Exception as _e:
                print(f" !! hlasování: Společné výskyty: {_e}")
            _agr = hlasovani_agreguj(_hlasy, HLASOVANI_POCET_VYSLEDNYCH)
            _mc10 = hlasovani_mc(len([v for v in _hlasy.values() if v]), k=_K)
            _datum_txt = f", {_datum_cil.day}. {_datum_cil.month}. {_datum_cil.year}" if _datum_cil else ""
            _ctx = {"mezera": _mezera, "okno100": _okno100,
                    "pristi": (f"příští {_pristi_txt} tah{_datum_txt}" if _delta == 0 else f"{_pristi_txt} tah po příštím tahu{_datum_txt}"),
                    "poznamka": ("" if _delta == 0 else " (tah, který bude následovat až po příštím tahu: analýzy založené na posledním tahu jsou tu jen přibližné, protože jeho přímý předchůdce ještě není znám)")}
            _bloky10.append(_hlasovani_blok_html(_hlasy, _popisy, _agr, HLASOVANI_POCET_VYSLEDNYCH, _mc10, _ctx, _pristi_slot, _delta == 0))
            _mozn10.append((_pristi_slot, ("Příští tah: " if _delta == 0 else "Tah po příštím: ") + _pristi_txt + (f" ({_datum_cil.day}. {_datum_cil.month}.)" if _datum_cil else "") + " — celá historie"))
            _cile_info.append((_pristi_slot, _delta, _datum_cil))
            _n_analyz = len([v for v in _hlasy.values() if v])
            for _n, _c in _hlasy.items():
                print(f" -> [{_pristi_txt[:3]}] {_popisy[_n][0]:3s} {_n[:44]:44s}: {_c}")
            print(f" -> [{_pristi_txt}] výsledná čísla: " + ", ".join(f"{c:02d} ({h})" for c, h, b, an in _agr[:HLASOVANI_POCET_VYSLEDNYCH]))
        # --- celé hlasování přepočítané jen z posledních N tahů ---
        if HLASOVANI_OKNO_DAT and _N > HLASOVANI_OKNO_DAT + 500 and len(raw_dates) == len(valid_draws):
            _W10 = HLASOVANI_OKNO_DAT
            _sub, _subt, _subd = _sr10[-_W10:], valid_times[-_W10:], [str(x) for x in raw_dates][-_W10:]
            for _slot10, _delta10, _dcil10 in _cile_info:
                try:
                    _hl, _po, _mz2 = hlasovani_z_dat(_sub, _subt, _subd, _slot10, _delta10, _dcil10, K=_K)
                    _agr2 = hlasovani_agreguj(_hl, HLASOVANI_POCET_VYSLEDNYCH)
                    _mc2 = hlasovani_mc(len([v for v in _hl.values() if v]), k=_K)
                    _txt2 = _nazvy_slotu[_slot10]
                    _dtxt = f", {_dcil10.day}. {_dcil10.month}. {_dcil10.year}" if _dcil10 else ""
                    _ctx2 = {"mezera": _mezera, "okno100": _okno100,
                             "pristi": (f"příští {_txt2} tah{_dtxt}" if _delta10 == 0 else f"{_txt2} tah po příštím tahu{_dtxt}"),
                             "poznamka": f" — všechny analýzy přepočítané pouze z posledních {_W10} tahů (ne z celé historie)"}
                    _bloky10.append(_hlasovani_blok_html(_hl, _po, _agr2, HLASOVANI_POCET_VYSLEDNYCH, _mc2, _ctx2, f"{_slot10}-{_W10}", False))
                    _mozn10.append((f"{_slot10}-{_W10}", ("Příští tah: " if _delta10 == 0 else "Tah po příštím: ") + _txt2
                                    + (f" ({_dcil10.day}. {_dcil10.month}.)" if _dcil10 else "") + f" — data: posledních {_W10} tahů"))
                    for _n, _c in _hl.items():
                        print(f" -> [{_txt2[:3]} z {_W10}] {_po[_n][0]:3s} {_n[:44]:44s}: {_c}")
                    print(f" -> [{_txt2} z posledních {_W10} tahů] výsledná čísla: " + ", ".join(f"{c:02d} ({h})" for c, h, b, an in _agr2[:HLASOVANI_POCET_VYSLEDNYCH]))
                except Exception as _e:
                    print(f" !! hlasování z posledních {_W10} tahů: {_e}")
        _bt_html = ""
        try:
            if len(raw_dates) == len(valid_draws):
                _bth = hlasovani_backtest(_sr10, valid_times, [str(x) for x in raw_dates], warm=2000, posledni=HLASOVANI_BT_POSLEDNICH)
                for _x in _bth["radky"]:
                    _xr = _x["r"] or {}
                    print(f" -> walk-forward {_x['pravidlo']:10s}: k={_x['k']}, celá hist. shoda {_x['mean']:.4f} (z {_x['z']:+.2f}, p {_x['p']:.3f}) | "
                          f"posledních {_bth['posledni']}: shoda {_xr.get('mean', float('nan')):.4f} (z {_xr.get('z', float('nan')):+.2f}, p {_xr.get('p', float('nan')):.3f}"
                          + ("" if _xr.get("p_bh") is None else f", BH {_xr['p_bh']:.3f}") + ")")
                _bt_html = _hlasovani_bt_html(_bth)
                _bt2 = hlasovani_backtest_zbyle(_sr10, valid_times, warm=2000, krok=HLASOVANI_BT_KROK, posledni=HLASOVANI_BT_POSLEDNICH)
                for _x in _bt2["radky"]:
                    _xr = _x["r"] or {}
                    print(f" -> walk-forward (zjednodušený, každý {HLASOVANI_BT_KROK}. tah) {_x['pravidlo']:8s}: n={_x['n']}, shoda {_x['mean']:.4f} (z {_x['z']:+.2f}, p {_x['p']:.3f}"
                          + ("" if _x["p_bh"] is None else f", BH {_x['p_bh']:.3f}") + f") | posledních {_bt2['posledni']}: n={_xr.get('n', 0)}, shoda {_xr.get('mean', float('nan')):.4f} (z {_xr.get('z', float('nan')):+.2f})")
                _bt_html += _hlasovani_bt2_html(_bt2)
        except Exception as _e:
            print(f" !! hlasování: walk-forward test: {_e}")
        hlasovani_html = _hlasovani_karta_html(_bloky10, _mozn10, 6, _n_analyz, _bt_html)
        print("-" * 60)

    # 2l11. STATICKÁ TABULKA NEJEXTRÉMNĚJŠÍCH POZIČNÍCH PŘECHODŮ
    poztab_html = ""
    if POZICE_TAB_ZAPNOUT and len(valid_draws) > 2000:
        print("[STAV] 2l11. Nejextrémnější poziční přechody číslo@pozice → číslo@pozice (celá historie)...")
        _rt = pozice_prechody_tab([sorted(d) for d in valid_draws], top=POZICE_TAB_TOP, pocet_simulaci=POZICE_TAB_SIM)
        print(f" -> kombinací {_rt['M']}, p<0,05 před korekcí {_rt['pocet_p05']} (oček. {_rt['ocek_p05']:.0f}), největší |z| {_rt['max_z_obs']:.2f} (sim. medián {_rt['sim_median']:.2f})")
        for _x in _rt["radky"][:5]:
            print(f"    {_x['i']}. {_x['a']:02d} → {_x['j']}. {_x['b']:02d}: {_x['o']}× (oček. {_x['E']:.1f}), z={_x['z']:+.2f}, p={_x['p']:.4f}, korig. {_x['p_kor']:.3f}")
        poztab_html = _poztab_html(_rt)
        print("-" * 60)

    # 2m. ANALÝZA VLASTNÍCH SKUPIN (Maxa Kombi/Kombi Plus) — viz VLASTNI_SKUPINY nahoře
    vysledky_vlastnich_skupin = []
    if VLASTNI_SKUPINY:
        print("[STAV] 2m. Počítám historickou četnost a Poissonův test vlastních skupin...")
        vysledky_vlastnich_skupin = analyzuj_vlastni_skupiny(VLASTNI_SKUPINY, recent_first_matrix, total_draws)
        for v in vysledky_vlastnich_skupin:
            znacka = "  <-- VÝZNAMNÉ po BH korekci" if v["vyznamne"] else ""
            print(f"    skupina {v['jmeno']} {v['cisla']} ({v['typ']}): "
                  f"pozorováno {v['pozorovano']}x, očekáváno ~{v['ocekavano']:.1f}x, "
                  f"p={v['p']:.4f}, p(BH)={v['p_upravene']:.4f}{znacka}")
        print("-" * 60)

    print("[STAV] 3. Počítám párové a trojicové vazby horizontů naživo...")

    # Živé propočty horizontů
    e_200, t_200, p_200, s_200, pairs_200, triplets_200 = spocti_cistou_strategii(
        recent_first_matrix[:200], global_hot, delayed_numbers
    )
    e_1000, t_1000, p_1000, s_1000, pairs_1000, triplets_1000 = spocti_cistou_strategii(
        recent_first_matrix[:1000], global_hot, delayed_numbers
    )
    e_all, t_all, p_all, s_all, pairs_all, triplets_all = spocti_cistou_strategii(
        recent_first_matrix, global_hot, delayed_numbers
    )

    # 4. LIVE STROJOVÉ URČENÍ BODU ZLOMU (KONVERGENCE) — optimalizovaně, přírůstkově
    print("[STAV] 4. Skenuji historii a naživo hledám přesný Bod zlomu...")
    bod_zlomu = total_draws
    running_p, running_t = {}, {}
    last_idx = 0
    for w_size in range(10, total_draws, 20):
        novy_usek = recent_first_matrix[last_idx:w_size]
        p_add, t_add = build_counts(novy_usek)
        for k, v in p_add.items():
            running_p[k] = running_p.get(k, 0) + v
        for k, v in t_add.items():
            running_t[k] = running_t.get(k, 0) + v
        last_idx = w_size

        e_test, _, _, _ = vyber_z_vazeb(running_p, running_t, global_hot, delayed_numbers, 8)
        if e_test == e_all:
            bod_zlomu = w_size
            break

    # 5. LIVE KOMBINAČNÍ PRŮNIK PRO VÝSLEDNOU DESÍTKU TIKETU (VÁŽENÁ SUMACE)
    spolecne_triplets = {}
    for t_dict in [triplets_200, triplets_1000, triplets_all]:
        for k, v in t_dict.items():
            spolecne_triplets[k] = spolecne_triplets.get(k, 0) + v

    spolecne_pairs = {}
    for p_dict in [pairs_200, pairs_1000, pairs_all]:
        for k, v in p_dict.items():
            spolecne_pairs[k] = spolecne_pairs.get(k, 0) + v

    super_desitka, super_triplet, super_pairs, super_solo = vyber_z_vazeb(
        spolecne_pairs, spolecne_triplets, global_hot, delayed_numbers, 10
    )

    # PODMNOŽINY FINÁLNÍ DESÍTKY (postupné zúžení podle priority výběru)
    # Pořadí priority = pořadí, v jakém byla čísla do desítky vybírána:
    # 1. trojice (nejsilnější společný výskyt), 2. páry (v pořadí síly),
    # 3. sólo (nejslabší/nejspekulativnější signál), 4. doplněk (dohledané
    # nejčetnější číslo, pokud struktura sama nedala 10 čísel).
    priorita_cisla = []
    for n in list(super_triplet) + [n for par in super_pairs for n in par] + list(super_solo):
        if n not in priorita_cisla:
            priorita_cisla.append(n)
    for n in _doplnky(super_desitka, super_triplet, super_pairs, super_solo):
        if n not in priorita_cisla:
            priorita_cisla.append(n)

    VELIKOSTI_PODMNOZIN = [10, 9, 8, 7, 6, 5, 4, 3]
    podmnoziny_desitky = {
        velikost: sorted(priorita_cisla[:velikost])
        for velikost in VELIKOSTI_PODMNOZIN
        if velikost <= len(priorita_cisla)
    }

    # TEXTOVÝ PROTOKOL DO OKNA KONZOLE (ŽIVÝ VÝSTUP)
    print("\n" + " ŽIVÉ SKUTEČNÉ VÝSLEDKY PRO TIKET ".center(60, "-"))
    print(f" -> SKUPINA A (200 tahů):  Osmička: {e_200} | Trojice: {t_200} | Dvojice: {p_200} | Sólo: {s_200}")
    print(f" -> SKUPINA B (1000 tahů): Osmička: {e_1000} | Trojice: {t_1000} | Dvojice: {p_1000} | Sólo: {s_1000}")
    print(f" -> SKUPINA C (Všechny):   Osmička: {e_all} | Trojice: {t_all} | Dvojice: {p_all} | Sólo: {s_all}")
    print("-" * 60)
    print(f" 🎯 ŽIVĚ SPOČÍTANÝ BOD ZLOMU: {bod_zlomu} tahů.")
    print("-" * 60)
    print(f" 💎 KOMBINAČNÍ PRŮNIK PRO TIKET: {super_desitka}")
    print(f"    Struktura: Trojice spolu: {super_triplet} | Dvojice spolu: {super_pairs} | Sólo: {super_solo}")
    print("-" * 60)
    print(" -> Postupné zúžení (podle priority výběru):")
    for velikost, podmnozina in podmnoziny_desitky.items():
        print(f"    {velikost:>2d} čísel: {podmnozina}")
    print("=" * 60)

    # 5b. TURNAJ STRATEGIÍ (WALK-FORWARD): která metoda skutečně funguje líp?
    print("\n[STAV] 5b. Spouštím turnaj strategií (walk-forward zpětný test)...")
    bt_min_historie = min(200, max(30, total_draws // 4))
    bt_krok = max(10, total_draws // 60)

    NAZVY_STRATEGII = {
        "strukturovana": "Strukturovaná (trojice+dvojice+sólo)",
        "ciste_hot": "Čistě hot (nejčastější)",
        "ciste_cold": "Čistě cold (nejdéle nepadlá)",
        "hybrid_hot_cold": "Hybrid hot+cold (4 nejžhavější + 4 nejchladnější)",
        "kitchen_sink": "Kitchen sink (frekvence + gap + Markov přechod, pořadový součet)",
        "nahoda": "Náhodný výběr",
    }

    if total_draws > bt_min_historie + bt_krok:
        turnaj_vysledky = turnaj_strategii(valid_draws, min_historie=bt_min_historie, krok=bt_krok, cilova_velikost=8)
        pocet_checkpointu = len(turnaj_vysledky["nahoda"])
        teoreticke_ocekavani_bt = 8 * 6 / 49.0

        prumery_strategii = {k: _prumer(v) for k, v in turnaj_vysledky.items()}
        poradi_strategii = sorted(prumery_strategii.items(), key=lambda x: x[1], reverse=True)

        print(f" -> Ověřených bodů (walk-forward): {pocet_checkpointu} "
              f"(min. historie={bt_min_historie}, krok={bt_krok})")
        print(f" -> Teoretické očekávání (8 čísel proti 6/49): {teoreticke_ocekavani_bt:.3f}")
        for klic, prumer in poradi_strategii:
            print(f" -> {NAZVY_STRATEGII[klic]}: {prumer:.3f} čísel/tah")

        # Konkrétní čísla obou "krajních" strategií (hot i jeho opak, cold),
        # s pořadím a hodnotou (počet výskytů / velikost gapu) — aby bylo
        # v reportu vždy vidět, o jaká konkrétní čísla jde, ne jen průměr.
        cisla_hot_8 = [(poradi + 1, cislo, counts_dict.get(cislo, 0)) for poradi, cislo in enumerate(global_hot[:8])]
        cisla_cold_8 = [(poradi + 1, cislo, gaps_dict.get(cislo, 0)) for poradi, cislo in enumerate(delayed_numbers[:8])]

        print(" -> Čistě hot — konkrétní čísla (pořadí, číslo, počet výskytů):")
        for poradi, cislo, hodnota in cisla_hot_8:
            print(f"    {poradi}. místo: číslo {cislo:02d} ({hodnota}×)")
        print(" -> Čistě cold — konkrétní čísla (pořadí, číslo, gap v tazích):")
        for poradi, cislo, hodnota in cisla_cold_8:
            print(f"    {poradi}. místo: číslo {cislo:02d} (gap {hodnota} tahů)")

        # všechny párové z-testy mezi 4 strategiemi (potřebné i pro korekci
        # mnohonásobného testování níže)
        parove_testy = []
        klice = list(turnaj_vysledky.keys())
        for i in range(len(klice)):
            for j in range(i + 1, len(klice)):
                k1, k2 = klice[i], klice[j]
                m1, m2, z_par, p_par = z_test_dvou_vyberu(turnaj_vysledky[k1], turnaj_vysledky[k2])
                parove_testy.append({
                    "dvojice": f"{NAZVY_STRATEGII[k1]} vs. {NAZVY_STRATEGII[k2]}",
                    "z": z_par,
                    "p": p_par,
                })

        print(" -> Párová srovnání (před korekcí na mnohonásobné testování):")
        for pt in parove_testy:
            print(f"    {pt['dvojice']}: z={pt['z']:.2f}, p={pt['p']:.4f}")

        nejlepsi_klic, nejlepsi_prumer = poradi_strategii[0]
        if nejlepsi_klic == "strukturovana":
            turnaj_zaver = (
                "Stávající strukturovaná strategie vyšla v turnaji jako nejlepší — ale jestli je "
                "to skutečně systematické, nebo jen náhoda tohoto konkrétního datasetu, ukáže až "
                "korekce na mnohonásobné testování níže."
            )
        else:
            turnaj_zaver = (
                f"Nejlépe si v turnaji vedla strategie „{NAZVY_STRATEGII[nejlepsi_klic]}“, ne "
                "stávající strukturovaný přístup. U fér loterie se očekává, že žádná metoda "
                "systematicky nevyhrává — rozdíly níže je potřeba posoudit statisticky, ne podle "
                "pouhého pořadí průměrů."
            )
        print(f" -> {turnaj_zaver}")
        backtest_ok = True
    else:
        print(" -> Historie je na spolehlivý zpětný test moc krátká, turnaj se přeskakuje.")
        backtest_ok = False
        pocet_checkpointu = 0
        teoreticke_ocekavani_bt = 0.0
        turnaj_vysledky = {k: [] for k in NAZVY_STRATEGII}
        prumery_strategii = {k: 0.0 for k in NAZVY_STRATEGII}
        poradi_strategii = list(prumery_strategii.items())
        parove_testy = []
        cisla_hot_8 = []
        cisla_cold_8 = []
        turnaj_zaver = "Historie je moc krátká na spolehlivý zpětný test."
    print("-" * 60)

    # 5c. KOMBINATORICKÉ/REDUKČNÍ NÁSTROJE (organizace tiketů, ne predikce)
    print("\n[STAV] 5c. Připravuji kombinatorické nástroje (delta, kolové systémy, vyvážení)...")

    # -- Delta systém --
    delty_osmicka = delta_reprezentace(e_all)
    delty_desitka = delta_reprezentace(super_desitka)
    prumerne_delty = prumerne_delty_historie(valid_draws)
    print(f" -> Delty osmičky (celá historie): {delty_osmicka} = {sorted(e_all)}")
    print(f" -> Delty finální desítky: {delty_desitka} = {sorted(super_desitka)}")
    print(f" -> Průměrné delty napříč historií (pozice 1.-6.): {[round(d, 1) for d in prumerne_delty]}")

    # -- konvergence delt podle velikosti vzorku (posledních N tahů) --
    konvergence = konvergence_delt(recent_first_matrix, total_draws)
    print(" -> Konvergence průměrných delt podle velikosti vzorku:")
    for radek in konvergence:
        znacka = " (průměr přes VŠECHNY tahy)" if radek["je_cela_historie"] else ""
        kumulativni_cisla = []
        soucet = 0.0
        for d in radek["delty"]:
            soucet += d
            kumulativni_cisla.append(round(soucet))
        print(f"    N={radek['velikost']:>6d}{znacka}: {[round(d, 2) for d in radek['delty']]} = {kumulativni_cisla} "
              f"| průměrná odchylka od teorie (50/7≈7,14): {radek['prumerna_odchylka']:.3f}")

    # -- teoretické benchmarky pro vyvažování podle sumy/parity --
    prumer_souctu, smerodatna_souctu = teoreticke_rozlozeni_souctu()
    rozlozeni_sudych_dict = rozlozeni_sudych()
    print(f" -> Teoretický součet 6 čísel: průměr={prumer_souctu:.1f}, směr. odchylka={smerodatna_souctu:.1f} "
          f"(typický rozsah cca {prumer_souctu - smerodatna_souctu:.0f}–{prumer_souctu + smerodatna_souctu:.0f})")

    # -- pravděpodobnost výhry (přesná kombinatorika, univerzálně platná) --
    print("\n[STAV] 5b2. Počítám přesnou pravděpodobnostní tabulku výher...")
    tabulka_pravdep = pravdepodobnost_vyhry()
    for k, pr in tabulka_pravdep.items():
        pomer = f"1 ku {1/pr:,.0f}".replace(",", " ") if pr > 0 else "prakticky nemožné"
        print(f" -> P({k} trefených čísel) = {pr*100:.6f} % ({pomer})")

    vysledek_ev = ocekavana_hodnota_sazky(tabulka_pravdep, CENA_TIKETU, VYHRY_PODLE_POCTU_TREFENYCH)
    if vysledek_ev is not None:
        print(f" -> Cena tiketu: {vysledek_ev['cena_tiketu']} Kč")
        print(f" -> Očekávaná výhra na tiket: {vysledek_ev['ocekavana_vyhra']:.4f} Kč")
        print(f" -> Očekávaná hodnota (EV): {vysledek_ev['ev']:.4f} Kč "
              f"(návratnost {vysledek_ev['navratnost_procenta']:.1f} %)")
    else:
        print(" -> CENA_TIKETU není nastavená — EV se nepočítá. Doplň CENA_TIKETU a "
              "VYHRY_PODLE_POCTU_TREFENYCH na začátku skriptu podle skutečné varianty Maxy.")
    print("-" * 60)

    # -- plné kolo z osmičky: garance 6/6, pokud je všech 6 vylosovaných čísel mezi těmito 8 --
    tikety_plne_kolo = plne_kolo(e_all, 6)
    vyhodnoceni_plne = [
        zhodnot_tiket_vyvazenost(t, prumer_souctu, smerodatna_souctu, rozlozeni_sudych_dict)
        for t in tikety_plne_kolo
    ]
    pocet_vyvazenych_plne = sum(1 for v in vyhodnoceni_plne if v["vyvazeny"])
    print(f" -> Plné kolo z osmičky {sorted(e_all)}: {len(tikety_plne_kolo)} tiketů "
          f"(garance 6/6, pokud padne všech 8 čísel) · vyvážených: {pocet_vyvazenych_plne}/{len(tikety_plne_kolo)}")

    # -- zkrácené kolo z desítky: garance min. 4/6, pokud padnou 4 z těchto 10 čísel --
    tikety_zkracene = zkracene_kolo(super_desitka, min_shoda=4, velikost_tiketu=6)
    vyhodnoceni_zkr = [
        zhodnot_tiket_vyvazenost(t, prumer_souctu, smerodatna_souctu, rozlozeni_sudych_dict)
        for t in tikety_zkracene
    ]
    pocet_vyvazenych_zkr = sum(1 for v in vyhodnoceni_zkr if v["vyvazeny"])
    print(f" -> Zkrácené kolo z desítky {sorted(super_desitka)}: {len(tikety_zkracene)} tiketů "
          f"(garance min. 4/6, pokud padnou 4 z těchto 10) · vyvážených: {pocet_vyvazenych_zkr}/{len(tikety_zkracene)}")
    print("-" * 60)

    # 5d. KOREKCE MNOHONÁSOBNÉHO TESTOVÁNÍ (Benjamini-Hochberg, FDR)
    # Napříč reportem jsme provedli řadu nezávislých statistických testů
    # (chí-kvadrát, test sérií, test závislosti sousedních tahů, párová
    # srovnání strategií z turnaje). Čím víc testů, tím vyšší riziko, že
    # nějaký "vyjde významně" čistě náhodou. BH korekce toto riziko ošetří.
    print("\n[STAV] 5d. Korekce mnohonásobného testování (Benjamini-Hochberg)...")

    vsechny_p_hodnoty = [
        ("Chí-kvadrát test rovnoměrnosti", chi2_p),
        ("Test sérií (runs test)", p_runs),
        ("Statistika sousedících čísel", vysledek_sousede["p"]),
    ]
    if vysledek_lag1 is not None:
        vsechny_p_hodnoty.append(("Test závislosti sousedních tahů", vysledek_lag1["p"]))
    if vysledek_cas is not None:
        vsechny_p_hodnoty.append(("Rozbor odpoledne vs. večer", vysledek_cas["p"]))
    for vysledek_l in vysledky_lag[1:]:  # lag=1 už je zahrnut výše (vysledek_lag1)
        vsechny_p_hodnoty.append((f"Autokorelace lag={vysledek_l['lag']}", vysledek_l["p"]))
    if vysledek_ks is not None:
        vsechny_p_hodnoty.append(("Kolmogorov-Smirnov test gapů", vysledek_ks["p"]))
    if vysledek_mk is not None:
        vsechny_p_hodnoty.append(("Mann-Kendall trendový test", vysledek_mk["p"]))
    if mc_wavelet is not None:
        # Poznámka: MC validace chí-kvadrátu a Mann-Kendalla se sem záměrně
        # nepřidávají — ověřují stejnou hypotézu jako testy už zahrnuté výše,
        # takže by se počítaly dvakrát. Wavelet ale žádnou p-hodnotu jinde
        # nemá, jde o jeho jediný a plnohodnotně nezávislý test.
        vsechny_p_hodnoty.append(("Waveletová analýza (dominantní energie)", mc_wavelet["p_mc"]))
    for pt in parove_testy:
        vsechny_p_hodnoty.append((f"Turnaj: {pt['dvojice']}", pt["p"]))

    bh_vysledky = benjamini_hochberg(vsechny_p_hodnoty)
    pocet_vyznamnych_pred = sum(1 for _, p in vsechny_p_hodnoty if p < 0.05)
    pocet_vyznamnych_po = sum(1 for r in bh_vysledky if r["vyznamne"])

    print(f" -> Celkem testů: {len(vsechny_p_hodnoty)}")
    print(f" -> Významných (p<0,05) PŘED korekcí: {pocet_vyznamnych_pred}")
    print(f" -> Významných PO korekci (FDR<0,05): {pocet_vyznamnych_po}")
    for r in bh_vysledky:
        znacka = "VÝZNAMNÉ" if r["vyznamne"] else "–"
        print(f"    {r['nazev']}: p={r['p']:.4f} -> upravená p={r['p_upravena']:.4f} [{znacka}]")
    print("-" * 60)

    # 6. ZÁPIS DO HTML REPORTU (graficky formátovaný)
    print("[STAV] 6. Zapisuji plnohodnotný HTML report na disk...")

    chi2_badge_trida = "badge--warn" if chi2_p < 0.05 else "badge--good"
    chi2_badge_text = "odchylka od rovnoměrnosti" if chi2_p < 0.05 else "rozdělení v pořádku"

    radky_nad = "".join(
        f"<tr><td class='mono-num'>{n:02d}</td><td class='mono-num'>{d:+.1f}</td></tr>"
        for n, d in nejvic_nadprumerna
    )
    radky_pod = "".join(
        f"<tr><td class='mono-num'>{n:02d}</td><td class='mono-num'>{d:+.1f}</td></tr>"
        for n, d in nejvic_podprumerna
    )

    # -- badge a text pro test sérií (runs test) --
    runs_badge_trida = "badge--warn" if p_runs < 0.05 else "badge--good"
    runs_badge_text = "odchylka detekována" if p_runs < 0.05 else "vypadá nahodile"
    runs_radek = (
        f"R = {pocet_serii} &nbsp;·&nbsp; E[R] = {ocekavane_serie:.1f} &nbsp;·&nbsp; "
        f"z = {z_runs:.2f} &nbsp;·&nbsp; p = {p_runs:.4f}"
        if vysledek_runs is not None
        else "test nebylo možné provést"
    )

    # -- badge a text pro test závislosti sousedních tahů + tabulka rozdělení překryvů --
    if vysledek_lag1 is not None:
        lag1_badge_trida = "badge--warn" if vysledek_lag1["p"] < 0.05 else "badge--good"
        lag1_badge_text = "odchylka detekována" if vysledek_lag1["p"] < 0.05 else "vypadá nezávisle"
        lag1_radek = (
            f"χ² = {vysledek_lag1['chi2']:.2f} &nbsp;·&nbsp; df = {vysledek_lag1['df']} &nbsp;·&nbsp; "
            f"p = {vysledek_lag1['p']:.4f}"
        )
        lag1_prumery = (
            f"Průměrný počet společných čísel se sousedním tahem: "
            f"{vysledek_lag1['prumerny_prekryv']:.3f} (očekáváno {vysledek_lag1['ocekavany_prekryv']:.3f})"
        )
        radky_prekryv = "".join(
            f"<tr><td>{klic}</td><td class='mono-num'>{vysledek_lag1['observed_bins'][klic]}</td>"
            f"<td class='mono-num'>{vysledek_lag1['expected_bins'][klic]:.1f}</td></tr>"
            for klic in vysledek_lag1["observed_bins"]
        )
    else:
        lag1_badge_trida = "badge--good"
        lag1_badge_text = "nelze určit"
        lag1_radek = "test nebylo možné provést"
        lag1_prumery = ""
        radky_prekryv = ""

    # -- badge a text pro statistiku sousedících (po sobě jdoucích) čísel --
    sousede_badge_trida = "badge--warn" if vysledek_sousede["p"] < 0.05 else "badge--good"
    sousede_badge_text = "odchylka detekována" if vysledek_sousede["p"] < 0.05 else "odpovídá kombinatorice"
    sousede_radek = (
        f"χ² = {vysledek_sousede['chi2']:.2f} &nbsp;·&nbsp; df = 1 &nbsp;·&nbsp; "
        f"p = {vysledek_sousede['p']:.4f}"
    )

    # -- badge a text pro rozbor odpoledne vs. večer --
    if vysledek_cas is not None:
        cas_badge_trida = "badge--warn" if vysledek_cas["p"] < 0.05 else "badge--good"
        cas_badge_text = "rozdíl detekován" if vysledek_cas["p"] < 0.05 else "bez rozdílu"
        cas_radek = (
            f"χ² = {vysledek_cas['chi2']:.2f} &nbsp;·&nbsp; df = 1 &nbsp;·&nbsp; "
            f"p = {vysledek_cas['p']:.4f}"
        )
        o_html, v_html = vysledek_cas["odpoledne"], vysledek_cas["vecer"]
    else:
        cas_badge_trida = "badge--good"
        cas_badge_text = "data nedostupná"
        cas_radek = "K dispozici nejsou informace o čase losování."
        o_html = v_html = {"tahy": 0, "nizka": 0, "vysoka": 0}

    # -- řádky pro rozšířenou autokorelaci (lag 1-N) --
    # p_upravena se dohledá z hlavní BH tabulky (lag=1 tam je jako "Test závislosti
    # sousedních tahů", lag 2+ jako "Autokorelace lag=N")
    def _najdi_upravenou_p(nazev_hledany):
        for r in bh_vysledky:
            if r["nazev"] == nazev_hledany:
                return r["p_upravena"], r["vyznamne"]
        return None, False

    radky_lag = ""
    lag_vyznamne_flags = []
    for vysledek_l in vysledky_lag:
        nazev_l = "Test závislosti sousedních tahů" if vysledek_l["lag"] == 1 else f"Autokorelace lag={vysledek_l['lag']}"
        p_uprav_l, vyznam_l = _najdi_upravenou_p(nazev_l)
        lag_vyznamne_flags.append(vyznam_l)
        stav_l = '<span class="stav-ano">významné</span>' if vyznam_l else '<span class="stav-ne">–</span>'
        p_uprav_txt = f"{p_uprav_l:.4f}" if p_uprav_l is not None else "–"
        radky_lag += (
            f"<tr><td class='mono-num'>{vysledek_l['lag']}</td>"
            f"<td class='mono-num'>{vysledek_l['prumerny_prekryv']:.3f}</td>"
            f"<td class='mono-num'>{vysledek_l['ocekavany_prekryv']:.3f}</td>"
            f"<td class='mono-num'>{vysledek_l['p']:.4f}</td>"
            f"<td class='mono-num'>{p_uprav_txt}</td><td>{stav_l}</td></tr>"
        )
    # Badge se řídí STEJNOU (BH-upravenou) významností jako řádky tabulky výše —
    # ne surovou p<0.05, což by při 10 testovaných lagách dávalo cca 40% šanci na
    # falešný poplach i u naprosto férové loterie (stejný look-elsewhere efekt,
    # který řešíme jinde v reportu u bodu zlomu a nejčastější čtveřice).
    lag_badge_trida = "badge--warn" if any(lag_vyznamne_flags) else "badge--good"
    lag_badge_text = "aspoň jeden lag významný i po BH korekci" if any(lag_vyznamne_flags) else "vše v pořádku po BH korekci"

    # -- řádky a souhrn pro Markovův řetězec 1. řádu --
    radky_markov = ""
    for r in bh_markov:
        stav_m = '<span class="stav-ano">významné</span>' if r["vyznamne"] else '<span class="stav-ne">–</span>'
        radky_markov += (
            f"<tr><td class='mono-num'>{r['nazev']}</td><td class='mono-num'>{r['p']:.4f}</td>"
            f"<td class='mono-num'>{r['p_upravena']:.4f}</td><td>{stav_m}</td></tr>"
        )
    radky_prechody = "".join(
        f"<tr><td class='mono-num'>{n_odkud:02d} → {m_kam:02d}</td><td class='mono-num'>{pocet}×</td></tr>"
        for (n_odkud, m_kam), pocet in vsechny_prechody_markov[:10]
    ) if vysledky_markov else ""

    # -- interaktivní výběr: přechody podle ZVOLENÉHO spouštěcího čísla --
    # (seskupení stejných dat po jednotlivých číslech, pro <select> níže)
    prechody_podle_cisla = {}
    if vysledky_markov:
        for (n_odkud, m_kam), pocet in vsechny_prechody_markov:
            prechody_podle_cisla.setdefault(n_odkud, []).append([m_kam, pocet])
        for n_odkud in prechody_podle_cisla:
            prechody_podle_cisla[n_odkud].sort(key=lambda x: x[1], reverse=True)

    if prechody_podle_cisla:
        moznosti_cisel = sorted(prechody_podle_cisla.keys())
        opce_cisel_html = "".join(f'<option value="{n:02d}">{n:02d}</option>' for n in moznosti_cisel)
        vychozi_cislo = f"{moznosti_cisel[0]:02d}"
        prechody_json = json.dumps(
            {f"{n:02d}": radky for n, radky in prechody_podle_cisla.items()}, ensure_ascii=False
        )
        prechod_vyber_html = f"""
        <div style="margin:1rem 0 .8rem;">
          <label for="prechod-select" class="eyebrow" style="display:block; margin-bottom:.35rem;">
            Zobrazit přechody po čísle:
          </label>
          <select id="prechod-select" class="prechod-select">{opce_cisel_html}</select>
        </div>
        <table>
          <thead><tr><th>Přechod</th><th>Počet</th></tr></thead>
          <tbody id="prechod-tbody"></tbody>
        </table>
        <p id="prechod-prazdno" style="color:var(--text-dim); font-size:.85rem; display:none; margin-top:.6rem;">
          Pro tohle číslo nejsou zaznamenané žádné přechody (příliš málo příležitostí).
        </p>
        <script>
        (function() {{
          const data = {prechody_json};
          const vychozi = "{vychozi_cislo}";
          const select = document.getElementById('prechod-select');
          const tbody = document.getElementById('prechod-tbody');
          const prazdno = document.getElementById('prechod-prazdno');
          function vykresli(cislo) {{
            const radky = data[cislo] || [];
            if (radky.length === 0) {{
              tbody.innerHTML = '';
              prazdno.style.display = 'block';
              return;
            }}
            prazdno.style.display = 'none';
            tbody.innerHTML = radky.map(function(r) {{
              const m = String(r[0]).padStart(2, '0');
              return '<tr><td class="mono-num">' + cislo + ' → ' + m +
                     '</td><td class="mono-num">' + r[1] + '×</td></tr>';
            }}).join('');
          }}
          select.value = vychozi;
          select.addEventListener('change', function(e) {{ vykresli(e.target.value); }});
          vykresli(vychozi);
        }})();
        </script>
        """
    else:
        prechod_vyber_html = (
            '<p style="color:var(--text-dim); font-size:.85rem;">'
            'Nedostatek dat pro zobrazení přechodů podle čísla.</p>'
        )

    markov_badge_trida = "badge--warn" if pocet_vyznamnych_markov_po > 0 else "badge--good"
    markov_badge_text = f"{pocet_vyznamnych_markov_po} významných po korekci" if pocet_vyznamnych_markov_po > 0 else "vše v pořádku"

    # -- badge, souhrn a řádky pro Markov zvlášť odpoledne/večer --
    m_odp = vysledky_markov_cas.get("odpoledne")
    m_vec = vysledky_markov_cas.get("vecer")
    if m_odp and m_vec:
        pocet_vyznamnych_cas_celkem = m_odp["po"] + m_vec["po"]
        markov_cas_badge_trida = "badge--warn" if pocet_vyznamnych_cas_celkem > 0 else "badge--good"
        markov_cas_badge_text = (
            f"{pocet_vyznamnych_cas_celkem} významných po korekci (součet obou řetězců)"
            if pocet_vyznamnych_cas_celkem > 0 else "vše v pořádku"
        )
        top_odp = m_odp["top5"][0] if m_odp["top5"] else None
        top_vec = m_vec["top5"][0] if m_vec["top5"] else None
        if top_odp and top_vec:
            shoda_txt = (
                f"Nejčastější přechod se {'SHODUJE' if top_odp[0] == top_vec[0] else 'LIŠÍ'} mezi "
                f"odpoledním ({top_odp[0][0]:02d}→{top_odp[0][1]:02d}) a večerním "
                f"({top_vec[0][0]:02d}→{top_vec[0][1]:02d}) řetězcem."
            )
        else:
            shoda_txt = ""

        radky_markov_odpoledne = "".join(
            f"<tr><td class='mono-num'>{n:02d} → {m:02d}</td><td class='mono-num'>{pocet}×</td></tr>"
            for (n, m), pocet in m_odp["top5"]
        )
        radky_markov_vecer = "".join(
            f"<tr><td class='mono-num'>{n:02d} → {m:02d}</td><td class='mono-num'>{pocet}×</td></tr>"
            for (n, m), pocet in m_vec["top5"]
        )
        markov_cas_info_txt = (
            f"Odpoledne: {m_odp['pocet_tahu']} tahů, otestováno {m_odp['otestovano']} čísel, "
            f"významných před/po = {m_odp['pred']}/{m_odp['po']} · "
            f"Večer: {m_vec['pocet_tahu']} tahů, otestováno {m_vec['otestovano']} čísel, "
            f"významných před/po = {m_vec['pred']}/{m_vec['po']}"
        )
    else:
        markov_cas_badge_trida = "badge--good"
        markov_cas_badge_text = "nedostatek dat"
        radky_markov_odpoledne = radky_markov_vecer = ""
        markov_cas_info_txt = "Nedostatek dat pro rozdělenou analýzu podle času losování."
        shoda_txt = ""

    # -- badge, souhrn a řádky pro Markov podle epoch --
    if vysledky_epoch_prechody:
        radky_epoch_prechody = "".join(
            f"<tr><td class='mono-num'>{e['epocha']}/{len(hranice_epoch)}</td>"
            f"<td class='mono-num'>{e['pocet_tahu']}</td>"
            f"<td class='mono-num'>{e['otestovano']}</td>"
            f"<td class='mono-num'>{e['pred']}</td>"
            f"<td class='mono-num'>{e['po']}</td>"
            f"<td class='mono-num'>{e['shoda_s_historii']}/{e['srovnatelnych']}</td></tr>"
            for e in vysledky_epoch_prechody
        )
        epoch_prechody_badge_trida = "badge--warn" if cisla_stabilni_prechod else "badge--good"
        epoch_prechody_badge_text = (
            f"{len(cisla_stabilni_prechod)}/49 čísel má stabilní TOP přechod napříč všemi epochami"
            if cisla_stabilni_prechod else "žádné číslo nemá stabilní TOP přechod napříč všemi epochami"
        )
        epoch_prechody_zaver_txt = (
            (
                "Čísla se STEJNÝM nejsilnějším přechodem ve všech epochách i v jejich nezávislém "
                "zbytku historie (leave-one-epoch-out — epocha se NIKDY nesrovnává sama se sebou): " +
                ", ".join(f"{c:02d}" for c, _ in cisla_stabilni_prechod) +
                f". Čistě náhodou (48 možných cílů na číslo) by se v jedné epoše čekalo v průměru "
                f"~{ocekavana_nahodna_shoda:.1f} shody z 49 čísel — takže i jednotlivé řádky tabulky "
                f"výše je potřeba poměřovat vůči tomuhle číslu, ne brát absolutně."
            ) if cisla_stabilni_prechod else
            f"Žádné číslo nemělo stejný nejsilnější přechod ve všech epochách zároveň (vůči jejich "
            f"nezávislému zbytku historie). Čistě náhodou by se v jedné epoše čekalo v průměru "
            f"~{ocekavana_nahodna_shoda:.1f} shody z 49 čísel — srovnej s hodnotami ve sloupci "
            f"\"Shoda TOP přechodu\" v tabulce výše."
        )
    else:
        radky_epoch_prechody = ""
        epoch_prechody_badge_trida = "badge--good"
        epoch_prechody_badge_text = "nedostatek dat"
        epoch_prechody_zaver_txt = "Nedostatek dat pro epochové srovnání Markov přechodů."

    # -- badge, souhrn a řádky pro nezávislost času dne (odpoledne/večer) na frekvenci --
    if vysledek_cas_frekvence is not None:
        cas_frekvence_badge_trida = "badge--warn" if vysledek_cas_frekvence["p"] < 0.05 else "badge--good"
        cas_frekvence_badge_text = f"p={vysledek_cas_frekvence['p']:.4f}"
        cas_frekvence_radek_txt = (
            f"χ² = {vysledek_cas_frekvence['chi2']:.2f} · df = {vysledek_cas_frekvence['df']} · "
            f"p = {vysledek_cas_frekvence['p']:.4f}"
        )
        radky_cas_frekvence = "".join(
            f"<tr><td>{cas}</td><td class='mono-num'>{vysledek_cas_frekvence['tahu_v_kategorii'][cas]}</td></tr>"
            for cas in CAS_RADKY_CZ
        )
        top5_odpoledne_frekvence_txt = ", ".join(f"{c:02d} ({n}×)" for c, n in top5_odpoledne_frekvence)
        top5_vecer_frekvence_txt = ", ".join(f"{c:02d} ({n}×)" for c, n in top5_vecer_frekvence)
    else:
        cas_frekvence_badge_trida = "badge--good"
        cas_frekvence_badge_text = "nedostatek dat"
        cas_frekvence_radek_txt = "Chybí pole s časy tahů ve vstupním souboru."
        radky_cas_frekvence = ""
        top5_odpoledne_frekvence_txt = top5_vecer_frekvence_txt = ""

    # -- badge, souhrn a řádky pro nezávislost dne v týdnu / měsíce --
    if vysledek_den_v_tydnu is not None:
        den_badge_trida = "badge--warn" if vysledek_den_v_tydnu["p"] < 0.05 else "badge--good"
        den_badge_text = f"p={vysledek_den_v_tydnu['p']:.4f}"
        den_radek_txt = (
            f"χ² = {vysledek_den_v_tydnu['chi2']:.2f} · df = {vysledek_den_v_tydnu['df']} · "
            f"p = {vysledek_den_v_tydnu['p']:.4f}"
        )
        radky_den_v_tydnu = "".join(
            f"<tr><td>{den}</td><td class='mono-num'>{vysledek_den_v_tydnu['tahu_v_kategorii'][den]}</td></tr>"
            for den in DNY_RADKY_CZ
        )
        radky_top5_dny = "".join(
            f"<tr><td>{den}</td><td class='mono-num'>"
            + ", ".join(f"{c:02d} ({n}×)" for c, n in top5_podle_dne[den])
            + "</td></tr>"
            for den in DNY_RADKY_CZ
        )
    else:
        den_badge_trida = "badge--good"
        den_badge_text = "nedostatek dat"
        den_radek_txt = "Chybí pole s daty tahů (dates) ve vstupním souboru."
        radky_den_v_tydnu = ""
        radky_top5_dny = ""

    if vysledek_mesic is not None:
        mesic_badge_trida = "badge--warn" if vysledek_mesic["p"] < 0.05 else "badge--good"
        mesic_badge_text = f"p={vysledek_mesic['p']:.4f}"
        mesic_radek_txt = (
            f"χ² = {vysledek_mesic['chi2']:.2f} · df = {vysledek_mesic['df']} · "
            f"p = {vysledek_mesic['p']:.4f}"
        )
    else:
        mesic_badge_trida = "badge--good"
        mesic_badge_text = "nedostatek dat"
        mesic_radek_txt = "Chybí pole s daty tahů (dates) ve vstupním souboru."

    # -- badge, souhrn a řádky pro nezávislost kalendářního roku --
    if vysledek_rok is not None:
        rok_badge_trida = "badge--warn" if vysledek_rok["p"] < 0.05 else "badge--good"
        rok_badge_text = f"p={vysledek_rok['p']:.4f}"
        rok_radek_txt = (
            f"χ² = {vysledek_rok['chi2']:.2f} · df = {vysledek_rok['df']} · p = {vysledek_rok['p']:.4f}"
        )
        pocet_vyznamnych_roku_po_html = sum(1 for v in vysledky_rok_jednotlive if v["vyznamne"])
        rok_jednotlive_badge_trida = "badge--warn" if pocet_vyznamnych_roku_po_html > 0 else "badge--good"
        rok_jednotlive_badge_text = (
            f"{pocet_vyznamnych_roku_po_html} let významných po BH korekci"
            if pocet_vyznamnych_roku_po_html > 0 else "vše v pořádku"
        )
        radky_rok_jednotlive_seznam = []
        for v in sorted(vysledky_rok_jednotlive, key=lambda x: x['p']):
            stav_rok_txt = '<span class="stav-ano">významné</span>' if v['vyznamne'] else '<span class="stav-ne">–</span>'
            radky_rok_jednotlive_seznam.append(
                f"<tr><td class='mono-num'>{v['rok']}</td>"
                f"<td class='mono-num'>{v['pocet_tahu']}</td>"
                f"<td class='mono-num'>{v['chi2']:.2f}</td>"
                f"<td class='mono-num'>{v['p']:.4f}</td>"
                f"<td class='mono-num'>{v['p_upravene']:.4f}</td>"
                f"<td>{stav_rok_txt}</td></tr>"
            )
        radky_rok_jednotlive = "".join(radky_rok_jednotlive_seznam)
    else:
        rok_badge_trida = "badge--good"
        rok_badge_text = "nedostatek dat"
        rok_radek_txt = "Chybí pole s daty tahů (dates) ve vstupním souboru."
        rok_jednotlive_badge_trida = "badge--good"
        rok_jednotlive_badge_text = "nedostatek dat"
        radky_rok_jednotlive = ""

    # -- badge, souhrn a řádky pro nezávislost svátek/běžný den --
    if vysledek_svatek is not None:
        svatek_badge_trida = "badge--warn" if vysledek_svatek["p"] < 0.05 else "badge--good"
        svatek_badge_text = f"p={vysledek_svatek['p']:.4f}"
        svatek_radek_txt = (
            f"χ² = {vysledek_svatek['chi2']:.2f} · df = {vysledek_svatek['df']} · p = {vysledek_svatek['p']:.4f}"
        )
        radky_svatek = "".join(
            f"<tr><td>{kat}</td><td class='mono-num'>{vysledek_svatek['tahu_v_kategorii'][kat]}</td></tr>"
            for kat in ["svátek", "běžný den"]
        )
    else:
        svatek_badge_trida = "badge--good"
        svatek_badge_text = "nedostatek dat"
        svatek_radek_txt = "Chybí pole s daty tahů (dates) ve vstupním souboru."
        radky_svatek = ""

    # -- badge, souhrn a řádky pro poziční (pořádkovou) analýzu --
    pozice_badge_trida = "badge--warn" if pocet_vyznamnych_pozice_po > 0 else "badge--good"
    pozice_badge_text = (
        f"{pocet_vyznamnych_pozice_po}/6 pozic významných po korekci"
        if pocet_vyznamnych_pozice_po > 0 else "vše v pořádku"
    )
    radky_pozice_seznam = []
    for v in vysledky_pozice:
        stav_pozice_txt = '<span class="stav-ano">významné</span>' if v["vyznamne"] else '<span class="stav-ne">–</span>'
        radky_pozice_seznam.append(
            f"<tr><td class='mono-num'>{v['pozice']}</td>"
            f"<td class='mono-num'>{v['prumer_poz']:.2f}</td>"
            f"<td class='mono-num'>{v['prumer_teor']:.2f}</td>"
            f"<td class='mono-num'>{v['chi2']:.2f}</td>"
            f"<td class='mono-num'>{v['df']}</td>"
            f"<td class='mono-num'>{v['p']:.4f}</td>"
            f"<td class='mono-num'>{v['p_upravene']:.4f}</td>"
            f"<td>{stav_pozice_txt}</td></tr>"
        )
    radky_pozice = "".join(radky_pozice_seznam)

    # -- badge, hlavička a řádky pro konkrétní výskyt čísel (více oken) --
    posledni_x_badge_trida = "badge--good"
    posledni_x_badge_text = "oken: " + ", ".join(str(_n) for _n in vyskyt_okna_n) + f" · {len(vyskyt_cisla)} čísel"
    vyskyt_nadpis_txt = "Konkrétní výskyt čísel v posledních tazích"
    vyskyt_hlavicka_html = "<th>Číslo</th>" + "".join(
        f"<th>Posl. {_n}<br><span style='font-weight:400;opacity:.7'>oček. {vyskyt_ocekavano[_n]:.1f}×</span></th>"
        for _n in vyskyt_okna_n
    ) + "<th>Mezera<br><span style='font-weight:400;opacity:.7'>tahů od posl. výskytu</span></th>"
    vyskyt_okna_vypis = ", ".join(str(_n) for _n in vyskyt_okna_n)
    _radky_vyskyt = []
    for c in vyskyt_poradi:
        _bunky = [f"<td class='mono-num'>{c:02d}</td>"]
        for _n in vyskyt_okna_n:
            _pocet = vyskyt_pocty[_n][c]
            _z = (_pocet - vyskyt_ocekavano[_n]) / vyskyt_sd[_n] if vyskyt_sd[_n] > 0 else 0.0
            _styl = ""
            if VYSKYT_ZVYRAZNENI_ABS_ROZDIL and abs(_z) >= VYSKYT_ZVYRAZNENI_ABS_ROZDIL:
                _styl = " style='background:rgba(255,193,7,.18);font-weight:600'"
            _bunky.append(
                f"<td class='mono-num'{_styl}>{_pocet}× "
                f"<span style='opacity:.65;font-size:.8em'>({_pocet - vyskyt_ocekavano[_n]:+.1f}; z={_z:+.1f})</span></td>"
            )
        _bunky.append(f"<td class='mono-num'>{vyskyt_mezera[c]}</td>")
        _radky_vyskyt.append("<tr>" + "".join(_bunky) + "</tr>")
    radky_posledni_x = "".join(_radky_vyskyt)

    # -- badge, souhrn a řádky pro nejčastější pětice --
    radky_petice = "".join(
        f"<tr><td class='mono-num'>{'-'.join(f'{c:02d}' for c in petice)}</td>"
        f"<td class='mono-num'>{pocet}×</td>"
        f"<td class='mono-num'>{ocekavano_petice:.2f}×</td></tr>"
        for petice, pocet in top_petice
    )
    if mc_petice is not None:
        petice_badge_trida = "badge--warn" if mc_petice["p_mc"] < 0.05 else "badge--good"
        petice_badge_text = f"p={mc_petice['p_mc']:.4f} vůči férové náhodě"
        petice_mc_txt = (
            f"Monte Carlo ({mc_petice['pocet_simulaci']} simulací férové loterie stejné velikosti): "
            f"nejvyšší náhodný počet výskytů jedné pětice v průměru {mc_petice['prumer_simulaci']:.2f}× "
            f"(rozsah {mc_petice['min_simulaci']}–{mc_petice['max_simulaci']}×)."
        )
    else:
        petice_badge_trida = "badge--good"
        petice_badge_text = "nedostatek dat"
        petice_mc_txt = ""

    # -- badge a text pro runs test na paritě --
    if vysledek_runs is not None:
        runs_badge_trida = "badge--warn" if vysledek_runs["p"] < 0.05 else "badge--good"
        runs_badge_text = f"p={vysledek_runs['p']:.4f}"
        runs_txt = (
            f"Sudé součty: {vysledek_runs['n1']} · liché součty: {vysledek_runs['n2']} · "
            f"pozorováno run: {vysledek_runs['r_pozorovano']} (očekáváno {vysledek_runs['r_ocekavano']:.1f}) · "
            f"z = {vysledek_runs['z']:+.3f} · p = {vysledek_runs['p']:.4f}"
        )
    else:
        runs_badge_trida = "badge--good"
        runs_badge_text = "nedostatek dat"
        runs_txt = "Nedostatek dat pro runs test."

    # -- badge, souhrn a řádky pro nízkou/vysokou vyváženost --
    niz_vys_badge_trida = "badge--warn" if p_niz_vys < 0.05 else "badge--good"
    niz_vys_badge_text = f"p={p_niz_vys:.4f}"
    niz_vys_radek_txt = f"χ² = {chi2_niz_vys:.2f} · df = {df_niz_vys} · p = {p_niz_vys:.4f}"
    radky_niz_vys = "".join(
        f"<tr><td class='mono-num'>{k} nízkých / {6 - k} vysokých</td>"
        f"<td class='mono-num'>{histogram_nizkych[k]}</td>"
        f"<td class='mono-num'>{ocekavano_niz_vys[k]:.1f}</td></tr>"
        for k in range(7)
    )
    top5_nizka_txt = ", ".join(f"{c:02d} ({n}×)" for c, n in top5_nizka)
    top5_vysoka_txt = ", ".join(f"{c:02d} ({n}×)" for c, n in top5_vysoka)

    # -- badge a řádky pro sekvence --
    seq_badge_trida = "badge--warn" if p_sekvence is not None and p_sekvence < 0.05 else "badge--good"
    seq_badge_text = f"p={p_sekvence:.4f}" if p_sekvence is not None else "nelze spočítat"
    radky_sekvence = "".join(
        f"<tr><td class='mono-num'>{k}</td><td class='mono-num'>{histogram_sekvenci[k]}×</td></tr>"
        for k in sorted(histogram_sekvenci)
    )

    # -- badge, souhrn a řádky pro historicky nejdelší gap --
    gap_badge_trida = "badge--warn" if p_mc_gap < 0.05 else "badge--good"
    gap_badge_text = f"p={p_mc_gap:.4f} vůči férové náhodě"
    radky_nejdelsi_gap_seznam = []
    for r in tabulka_nejdelsi_gap[:10]:
        stav_rekord_txt = '<span class="stav-ano">ANO</span>' if r["je_rekord"] else '<span class="stav-ne">–</span>'
        radky_nejdelsi_gap_seznam.append(
            f"<tr><td class='mono-num'>{r['cislo']:02d}</td>"
            f"<td class='mono-num'>{r['max_gap']}</td>"
            f"<td class='mono-num'>{r['aktualni_gap']}</td>"
            f"<td>{stav_rekord_txt}</td></tr>"
        )
    radky_nejdelsi_gap = "".join(radky_nejdelsi_gap_seznam)

    # -- badge, souhrn a řádky pro korelaci po sobě jdoucích gapů --
    if vysledek_gap_korelace_pooled is not None:
        gap_kor_badge_trida = "badge--warn" if pocet_vyznamnych_gap_po > 0 else "badge--good"
        gap_kor_badge_text = (
            f"{pocet_vyznamnych_gap_po}/49 čísel významných po BH korekci"
            if pocet_vyznamnych_gap_po > 0 else "vše v pořádku"
        )
        gap_kor_pooled_txt = (
            f"POOLED test napříč všemi čísly: r = {vysledek_gap_korelace_pooled['r']:+.4f} · "
            f"n = {vysledek_gap_korelace_pooled['n']} · p = {vysledek_gap_korelace_pooled['p']:.4f}"
        )
        gap_kor_info_txt = (
            f"Otestováno {len(vysledky_gap_korelace_cisla)} čísel zvlášť · "
            f"významných před korekcí: {pocet_vyznamnych_gap_pred} · po korekci: {pocet_vyznamnych_gap_po}"
        )
        radky_gap_korelace_seznam = []
        for v in sorted(vysledky_gap_korelace_cisla, key=lambda x: x["p"]):
            pred_txt = '<span class="stav-ano">významné</span>' if v["p"] < 0.05 else '<span class="stav-ne">–</span>'
            stav_txt = '<span class="stav-ano">významné</span>' if v["vyznamne"] else '<span class="stav-ne">–</span>'
            radky_gap_korelace_seznam.append(
                f"<tr><td class='mono-num'>{v['cislo']:02d}</td>"
                f"<td class='mono-num'>{v['r']:+.4f}</td>"
                f"<td class='mono-num'>{v['n']}</td>"
                f"<td class='mono-num'>{v['p']:.4f}</td>"
                f"<td>{pred_txt}</td>"
                f"<td class='mono-num'>{v['p_upravene']:.4f}</td>"
                f"<td>{stav_txt}</td></tr>"
            )
        radky_gap_korelace = "".join(radky_gap_korelace_seznam)
    else:
        gap_kor_badge_trida = "badge--good"
        gap_kor_badge_text = "nedostatek dat"
        gap_kor_pooled_txt = "Nedostatek dat pro test korelace gapů."
        gap_kor_info_txt = ""
        radky_gap_korelace = ""

    # -- badge, souhrn a řádky pro rozbor posledního odpoledního / večerního tahu --
    def _priprav_html_rozbor_tahu(cisla_tahu, vysledek, mc_obecny=None, mc_cas=None):
        pocet_vyznamnych = sum(1 for r in vysledek if r["prechod_vyznamne"])
        if mc_obecny is not None:
            badge_trida = "badge--warn" if mc_obecny["p_mc"] < 0.05 else "badge--good"
            badge_text = (
                f"{pocet_vyznamnych} z {len(vysledek)} významných po BH · u férové loterie "
                f"v průměru {mc_obecny['prumer_simulaci']:.1f} · p(MC)={mc_obecny['p_mc']:.4f}"
            )
        else:
            badge_trida = "badge--warn" if pocet_vyznamnych > 0 else "badge--good"
            badge_text = (
                f"{pocet_vyznamnych} z {len(vysledek)} čísel má výrazný přechod (po BH korekci)"
                if pocet_vyznamnych > 0 else f"žádné z {len(vysledek)} čísel nemá výrazně nadprůměrný přechod"
            )
        cisla_txt = ", ".join(f"{c:02d}" for c in cisla_tahu)
        radky_seznam = []
        for r in vysledek:
            if r["prechod_m"] is not None:
                prechod_txt = f"{r['cislo']:02d} → {r['prechod_m']:02d}"
                prechod_pocet_txt = str(r["prechod_pocet"])
                prechod_ocek_txt = f"{r['prechod_ocekavano']:.1f}"
                prechod_p_txt = f"{r['prechod_p']:.4f}"
                prechod_p_uprav_txt = f"{r['prechod_p_upravene']:.4f}"
            else:
                prechod_txt = prechod_pocet_txt = prechod_ocek_txt = prechod_p_txt = prechod_p_uprav_txt = "—"
            stav_txt = '<span class="stav-ano">výrazné</span>' if r["prechod_vyznamne"] else '<span class="stav-ne">–</span>'

            if r.get("prechod_m_cas") is not None:
                prechod_cas_txt = f"{r['cislo']:02d} → {r['prechod_m_cas']:02d}"
                prechod_cas_pocet_txt = str(r["prechod_pocet_cas"])
                prechod_cas_p_uprav_txt = f"{r['prechod_p_upravene_cas']:.4f}"
                stav_cas_txt = '<span class="stav-ano">výrazné</span>' if r["prechod_vyznamne_cas"] else '<span class="stav-ne">–</span>'
            else:
                prechod_cas_txt = prechod_cas_pocet_txt = prechod_cas_p_uprav_txt = "—"
                stav_cas_txt = "—"

            radky_seznam.append(
                f"<tr><td class='mono-num'>{r['cislo']:02d}</td>"
                f"<td class='mono-num'>{r['poradi_frekvence']}/49</td>"
                f"<td class='mono-num'>{r['cetnost']}×</td>"
                f"<td class='mono-num'>{r['gap_pred']}</td>"
                f"<td class='mono-num'>{prechod_txt}</td>"
                f"<td class='mono-num'>{prechod_pocet_txt}</td>"
                f"<td class='mono-num'>{prechod_ocek_txt}</td>"
                f"<td class='mono-num'>{prechod_p_txt}</td>"
                f"<td class='mono-num'>{prechod_p_uprav_txt}</td>"
                f"<td>{stav_txt}</td>"
                f"<td class='mono-num'>{prechod_cas_txt}</td>"
                f"<td class='mono-num'>{prechod_cas_pocet_txt}</td>"
                f"<td class='mono-num'>{prechod_cas_p_uprav_txt}</td>"
                f"<td>{stav_cas_txt}</td></tr>"
            )
        if mc_cas is not None:
            mc_cas_txt = (
                f"Přechod do příštího stejného času dne: {sum(1 for r in vysledek if r.get('prechod_vyznamne_cas'))} "
                f"z {len(vysledek)} významných po BH · u férové loterie v průměru "
                f"{mc_cas['prumer_simulaci']:.1f} · p(MC)={mc_cas['p_mc']:.4f} ({mc_cas['pocet_simulaci']} simulací)"
            )
        else:
            mc_cas_txt = ""
        return badge_trida, badge_text, cisla_txt, "".join(radky_seznam), mc_cas_txt

    (posledni_odpoledne_badge_trida, posledni_odpoledne_badge_text,
     posledni_odpoledne_cisla_txt, radky_posledni_odpoledne, posledni_odpoledne_mc_cas_txt) = _priprav_html_rozbor_tahu(
        posledni_odpoledne_cisla, rozbor_posledniho_odpoledne, mc_kalibrace_odpoledne_obecny, mc_kalibrace_odpoledne_cas
    ) if rozbor_posledniho_odpoledne else ("badge--good", "nedostatek dat", "", "", "")

    (posledni_vecer_badge_trida, posledni_vecer_badge_text,
     posledni_vecer_cisla_txt, radky_posledni_vecer, posledni_vecer_mc_cas_txt) = _priprav_html_rozbor_tahu(
        posledni_vecer_cisla, rozbor_posledniho_vecera, mc_kalibrace_vecer_obecny, mc_kalibrace_vecer_cas
    ) if rozbor_posledniho_vecera else ("badge--good", "nedostatek dat", "", "", "")

    # -- badge, souhrn a řádky pro nejčastější čtveřice --
    radky_ctverice = "".join(
        f"<tr><td class='mono-num'>{'-'.join(f'{c:02d}' for c in ctverice)}</td>"
        f"<td class='mono-num'>{pocet}×</td>"
        f"<td class='mono-num'>{ocekavano_ctverice:.2f}×</td></tr>"
        for ctverice, pocet in top_ctverice
    )
    if mc_ctverice is not None:
        ctverice_badge_trida = "badge--warn" if mc_ctverice["p_mc"] < 0.05 else "badge--good"
        ctverice_badge_text = (
            f"p={mc_ctverice['p_mc']:.4f} vůči férové náhodě"
        )
        ctverice_mc_txt = (
            f"Monte Carlo ({mc_ctverice['pocet_simulaci']} simulací férové loterie stejné velikosti): "
            f"nejvyšší náhodný počet výskytů jedné čtveřice v průměru {mc_ctverice['prumer_simulaci']:.2f}× "
            f"(rozsah {mc_ctverice['min_simulaci']}–{mc_ctverice['max_simulaci']}×)."
        )
    else:
        ctverice_badge_trida = "badge--good"
        ctverice_badge_text = "nedostatek dat"
        ctverice_mc_txt = ""

    # -- badge a text pro KS test gapů --
    if vysledek_ks is not None:
        ks_badge_trida = "badge--warn" if vysledek_ks["p"] < 0.05 else "badge--good"
        ks_badge_text = "odchylka detekována" if vysledek_ks["p"] < 0.05 else "odpovídá rozdělení"
        ks_radek = f"D = {vysledek_ks['D']:.4f} &nbsp;·&nbsp; p = {vysledek_ks['p']:.4f}"
    else:
        ks_badge_trida = "badge--good"
        ks_badge_text = "nelze určit"
        ks_radek = "test nebylo možné provést"

    # -- badge a text pro Mann-Kendall trendový test --
    if vysledek_mk is not None:
        mk_badge_trida = "badge--warn" if vysledek_mk["p"] < 0.05 else "badge--good"
        mk_badge_text = "trend detekován" if vysledek_mk["p"] < 0.05 else "bez trendu"
        mk_radek = (
            f"S = {vysledek_mk['S']} &nbsp;·&nbsp; z = {vysledek_mk['z']:.2f} &nbsp;·&nbsp; "
            f"τ = {vysledek_mk['tau']:.4f} &nbsp;·&nbsp; p = {vysledek_mk['p']:.4f}"
        )
    else:
        mk_badge_trida = "badge--good"
        mk_badge_text = "nelze určit"
        mk_radek = "test nebylo možné provést"

    # -- řádky a souhrn pro trend výskytu jednotlivých čísel --
    if vysledky_trend:
        radky_trend_rostouci = "".join(
            f"<tr><td class='mono-num'>{v['cislo']:02d}</td><td class='mono-num'>{v['tau']:+.3f}</td>"
            f"<td class='mono-num'>{v['p']:.4f}</td></tr>"
            for v in nejvic_rostouci
        )
        radky_trend_klesajici = "".join(
            f"<tr><td class='mono-num'>{v['cislo']:02d}</td><td class='mono-num'>{v['tau']:+.3f}</td>"
            f"<td class='mono-num'>{v['p']:.4f}</td></tr>"
            for v in nejvic_klesajici
        )
        trend_badge_trida = "badge--warn" if pocet_vyznamnych_trend_po > 0 else "badge--good"
        trend_badge_text = (
            f"{pocet_vyznamnych_trend_po} významných po korekci" if pocet_vyznamnych_trend_po > 0 else "vše v pořádku"
        )
        trend_info_txt = (
            f"Otestováno {len(vysledky_trend)} čísel napříč {pocet_oken_trend} časovými okny · "
            f"významných před korekcí: {pocet_vyznamnych_trend_pred} · po korekci: {pocet_vyznamnych_trend_po}"
        )
        # -- kompletní tabulka VŠECH otestovaných čísel (ne jen top-5 vzorek),
        # seřazená vzestupně podle čísla 01-49, s BH upravenou p-hodnotou --
        bh_trend_lookup = {r["nazev"]: r for r in bh_trend}
        radky_trend_vsechna_seznam = []
        for v in sorted(vysledky_trend, key=lambda x: x["cislo"]):
            r_bh = bh_trend_lookup.get(f"číslo {v['cislo']:02d}")
            p_uprav_txt = f"{r_bh['p_upravena']:.4f}" if r_bh else "–"
            stav_txt = (
                '<span class="stav-ano">významné</span>'
                if (r_bh and r_bh["vyznamne"])
                else '<span class="stav-ne">–</span>'
            )
            radky_trend_vsechna_seznam.append(
                f"<tr><td class='mono-num'>{v['cislo']:02d}</td>"
                f"<td class='mono-num'>{v['tau']:+.3f}</td>"
                f"<td class='mono-num'>{v['z']:+.2f}</td>"
                f"<td class='mono-num'>{v['p']:.4f}</td>"
                f"<td class='mono-num'>{p_uprav_txt}</td>"
                f"<td>{stav_txt}</td></tr>"
            )
        radky_trend_vsechna = "".join(radky_trend_vsechna_seznam)
    else:
        radky_trend_rostouci = radky_trend_klesajici = ""
        radky_trend_vsechna = ""
        trend_badge_trida = "badge--good"
        trend_badge_text = "nelze určit"
        trend_info_txt = "Nedostatek dat pro spolehlivý trendový test jednotlivých čísel."

    # -- badge, souhrn a řádky pro citlivost trendu na velikost okna --
    radky_sweep_trend_seznam = []
    for s in sweep_vysledky_trend:
        velikost_txt = f"~{s['velikost_okna']}" if s["velikost_okna"] else "—"
        oken_txt = str(s["oken_pouzito"]) if s["oken_pouzito"] else "—"
        cisla_txt = ", ".join(f"{c:02d}" for c in s["cisla_vyznamna"]) if s["cisla_vyznamna"] else "—"
        radky_sweep_trend_seznam.append(
            f"<tr><td class='mono-num'>{s['pocet_oken']}</td>"
            f"<td class='mono-num'>{oken_txt}</td>"
            f"<td class='mono-num'>{velikost_txt}</td>"
            f"<td class='mono-num'>{s['pred']}</td>"
            f"<td class='mono-num'>{s['po']}</td>"
            f"<td class='mono-num'>{cisla_txt}</td></tr>"
        )
    radky_sweep_trend = "".join(radky_sweep_trend_seznam)
    if cisla_robustne_vyznamna:
        sweep_badge_trida = "badge--warn"
        sweep_badge_text = f"{len(cisla_robustne_vyznamna)} čísel významných ve 2+ konfiguracích"
        sweep_zaver_txt = (
            "Následující čísla vyšla významná (po BH korekci) ve víc než jedné konfiguraci "
            "počtu oken — to je silnější náznak než významnost jen v jedné volbě, i když pořád "
            "jde jen o popis historie: " +
            ", ".join(f"{c:02d} ({n}/{max_sweep_konfiguraci}×)" for c, n in cisla_robustne_vyznamna)
        )
    else:
        sweep_badge_trida = "badge--good"
        sweep_badge_text = "žádný nález nepřežil víc než 1 konfiguraci"
        sweep_zaver_txt = (
            "Žádné číslo nevyšlo významné ve víc než jedné konfiguraci počtu oken. To naznačuje, "
            "že případný nález při výchozím nastavení (10 oken) je spíš artefakt téhle konkrétní "
            "volby než robustní vzorec v datech."
        )

    # -- badge, souhrn a tabulky pro waveletovou analýzu --
    if wavelet_soucty is not None:
        dominantni_podil_pct = dom_soucty["energie_podil"] * 100
        wavelet_badge_trida = "badge--warn" if dominantni_podil_pct >= 30 else "badge--good"
        wavelet_badge_text = (
            f"soustředěno na 1 škále ({dominantni_podil_pct:.0f} %)"
            if dominantni_podil_pct >= 30 else "energie rozptýlená napříč škálami"
        )
        wavelet_info_txt = (
            f"Historie součtů tahů rozložena na {len(wavelet_soucty['urovne'])} škál "
            f"(z {wavelet_soucty['n_puvodni']} tahů, doplněno na {wavelet_soucty['n_doplneno']})"
        )
        radky_wavelet_urovne = "".join(
            f"<tr><td class='mono-num'>~{u['delka_cyklu']} tahů</td>"
            f"<td class='mono-num'>{u['energie_podil'] * 100:.1f} %</td></tr>"
            for u in wavelet_soucty["urovne"]
        )
        if mc_wavelet is not None:
            wavelet_mc_radek = (
                f"Dominantní škála: cyklus ~{dom_soucty['delka_cyklu']} tahů, podíl energie "
                f"{dominantni_podil_pct:.1f} % &nbsp;·&nbsp; p (Monte Carlo, "
                f"{mc_wavelet['pocet_simulaci']} permutací) = {mc_wavelet['p_mc']:.4f}"
            )
        else:
            wavelet_mc_radek = f"Dominantní škála: cyklus ~{dom_soucty['delka_cyklu']} tahů, podíl energie {dominantni_podil_pct:.1f} %"
    else:
        wavelet_badge_trida = "badge--good"
        wavelet_badge_text = "nelze určit"
        wavelet_info_txt = "Nedostatek dat pro waveletovou analýzu (potřeba alespoň 8 tahů)."
        radky_wavelet_urovne = ""
        wavelet_mc_radek = "test nebylo možné provést"

    if nejvic_periodicka:
        radky_wavelet_cisla = "".join(
            f"<tr><td class='mono-num'>{w['cislo']:02d}</td>"
            f"<td class='mono-num'>~{w['delka_cyklu_oken']} oken</td>"
            f"<td class='mono-num'>{w['energie_podil'] * 100:.1f} %</td></tr>"
            for w in nejvic_periodicka
        )
    else:
        radky_wavelet_cisla = ""

    # -- tabulka pro Monte Carlo validaci existujících nálezů --
    radky_mc_validace_seznam = []
    if mc_chi2 is not None:
        radky_mc_validace_seznam.append(
            f"<tr><td>Chí-kvadrát rovnoměrnosti</td><td class='mono-num'>{chi2_p:.4f}</td>"
            f"<td class='mono-num'>{mc_chi2['p_mc']:.4f}</td>"
            f"<td class='mono-num'>{mc_chi2['pocet_simulaci']}</td></tr>"
        )
    if mc_mk is not None and vysledek_mk is not None:
        radky_mc_validace_seznam.append(
            f"<tr><td>Mann-Kendall (součty tahů)</td><td class='mono-num'>{vysledek_mk['p']:.4f}</td>"
            f"<td class='mono-num'>{mc_mk['p_mc']:.4f}</td>"
            f"<td class='mono-num'>{mc_mk['pocet_simulaci']}</td></tr>"
        )
    if mc_wavelet is not None:
        radky_mc_validace_seznam.append(
            f"<tr><td>Wavelet — dominantní energie (součty tahů)</td><td class='mono-num'>—</td>"
            f"<td class='mono-num'>{mc_wavelet['p_mc']:.4f}</td>"
            f"<td class='mono-num'>{mc_wavelet['pocet_simulaci']}</td></tr>"
        )
    radky_mc_validace = "".join(radky_mc_validace_seznam)

    if mc_chi2 is not None and mc_mk is not None and mc_wavelet is not None:
        rozdil_chi2 = abs(chi2_p - mc_chi2["p_mc"])
        # práh respektuje šum samotného Monte Carla (směrodatná chyba odhadu p)
        _p_mc = mc_chi2["p_mc"]
        _se_mc = math.sqrt(max(_p_mc * (1 - _p_mc), 1e-9) / mc_chi2["pocet_simulaci"])
        _prah_mc = max(0.05, 3 * _se_mc)
        mc_badge_trida = "badge--warn" if rozdil_chi2 > _prah_mc else "badge--good"
        mc_badge_text = "shoda s testy" if rozdil_chi2 <= _prah_mc else "rozchází se — prověřit"
    else:
        mc_badge_trida = "badge--good"
        mc_badge_text = "částečně provedeno"

    # -- data pro INTERAKTIVNÍ analýzu vlastních skupin přímo v prohlížeči --
    # (JS níže počítá historickou četnost, Poissonův test i BH korekci sám,
    # takže se skupiny dají zadat/měnit přímo v reportu bez editace skriptu)
    draws_json_vlastni_skupiny = json.dumps(recent_first_matrix, separators=(",", ":"))
    if VLASTNI_SKUPINY:
        radky_vychozi = []
        for jmeno, cisla in VLASTNI_SKUPINY.items():
            radky_vychozi.append(str(jmeno))
            radky_vychozi.extend(str(c) for c in cisla)
        vychozi_skupiny_text = "\n".join(radky_vychozi)
    else:
        vychozi_skupiny_text = ""

    # -- badge a řádky pro turnaj strategií --
    if backtest_ok:
        nejlepsi_klic_html = poradi_strategii[0][0]
        bt_badge_trida = "badge--warn" if nejlepsi_klic_html != "nahoda" and nejlepsi_klic_html != "strukturovana" else "badge--good"
        # badge jen informuje o pořadí, významnost se posuzuje až po BH korekci níže
        bt_badge_text = f"nejlépe: {NAZVY_STRATEGII[nejlepsi_klic_html]}"
        radky_turnaje = "".join(
            f"<tr><td>{NAZVY_STRATEGII[klic]}</td><td class='mono-num'>{prumer:.3f}</td></tr>"
            for klic, prumer in poradi_strategii
        )
        radky_parove = "".join(
            f"<tr><td>{pt['dvojice']}</td><td class='mono-num'>{pt['z']:.2f}</td>"
            f"<td class='mono-num'>{pt['p']:.4f}</td></tr>"
            for pt in parove_testy
        )
        bt_pocet_bodu_txt = f"Ověřených bodů (walk-forward): {pocet_checkpointu} · teoretické očekávání: {teoreticke_ocekavani_bt:.3f}"
        radky_hot = "".join(
            f"<tr><td class='mono-num'>{poradi}.</td><td class='mono-num'>{cislo:02d}</td>"
            f"<td class='mono-num'>{hodnota}×</td></tr>"
            for poradi, cislo, hodnota in cisla_hot_8
        )
        radky_cold = "".join(
            f"<tr><td class='mono-num'>{poradi}.</td><td class='mono-num'>{cislo:02d}</td>"
            f"<td class='mono-num'>{hodnota} tahů</td></tr>"
            for poradi, cislo, hodnota in cisla_cold_8
        )
    else:
        bt_badge_trida = "badge--good"
        bt_badge_text = "historie moc krátká"
        radky_turnaje = ""
        radky_parove = ""
        bt_pocet_bodu_txt = ""
        radky_hot = ""
        radky_cold = ""

    # -- řádky pro tabulku korekce mnohonásobného testování --
    radky_bh = ""
    for r in bh_vysledky:
        znacka_html = '<span class="stav-ano">významné</span>' if r["vyznamne"] else '<span class="stav-ne">–</span>'
        radky_bh += (
            f"<tr><td>{r['nazev']}</td><td class='mono-num'>{r['p']:.4f}</td>"
            f"<td class='mono-num'>{r['p_upravena']:.4f}</td><td>{znacka_html}</td></tr>"
        )

    # -- postupné zúžení finální desítky: HTML řádky --
    role_mapa_final_desitka = _role_mapa(super_triplet, super_pairs, super_solo)
    radky_podmnozin = "".join(
        f'<div class="vysledek-polozka">'
        f'<div class="vysledek-nadpis">{velikost} čísel</div>'
        f'<div class="kulicky">{_vykresli_skupinu(podmnozina, role_mapa_final_desitka)}</div>'
        f'</div>'
        for velikost, podmnozina in podmnoziny_desitky.items()
    )

    # -- delta systém: HTML řádky --
    delty_osmicka_txt = " → ".join(str(d) for d in delty_osmicka) + "  =  " + ", ".join(
        str(n) for n in sorted(e_all)
    )
    delty_desitka_txt = " → ".join(str(d) for d in delty_desitka) + "  =  " + ", ".join(
        str(n) for n in sorted(super_desitka)
    )
    prumerne_delty_txt = " → ".join(f"{d:.1f}" for d in prumerne_delty)
    teoreticka_delta = 50 / 7  # (N+1)/(k+1) pro N=49 čísel, k=6 tažených
    teoreticka_delta_txt = " → ".join(f"{teoreticka_delta:.1f}" for _ in range(6))

    # -- konvergence delt: HTML řádky --
    radky_konvergence = ""
    for radek in konvergence:
        popisek = f"{radek['velikost']:,}".replace(",", " ") + (" (průměr přes VŠECHNY tahy)" if radek["je_cela_historie"] else "")
        delty_txt = " → ".join(f"{d:.2f}" for d in radek["delty"])
        kumulativni_cisla = []
        soucet = 0.0
        for d in radek["delty"]:
            soucet += d
            kumulativni_cisla.append(round(soucet))
        cisla_txt = ", ".join(str(n) for n in kumulativni_cisla)
        radky_konvergence += (
            f"<tr><td>{popisek}</td><td class='mono-num'>{delty_txt}  =  {cisla_txt}</td>"
            f"<td class='mono-num'>{radek['prumerna_odchylka']:.3f}</td></tr>"
        )

    # -- pravděpodobnostní tabulka výher: HTML řádky --
    radky_pravdepodobnost = ""
    for k, pr in tabulka_pravdep.items():
        pomer_txt = f"1 ku {1/pr:,.0f}".replace(",", " ") if pr > 0 else "prakticky nemožné"
        vyhra_k = VYHRY_PODLE_POCTU_TREFENYCH.get(k)
        vyhra_txt = f"{vyhra_k:,.0f} Kč".replace(",", " ") if vyhra_k else "–"
        radky_pravdepodobnost += (
            f"<tr><td class='mono-num'>{k}/6</td><td class='mono-num'>{pr*100:.6f} %</td>"
            f"<td class='mono-num'>{pomer_txt}</td><td class='mono-num'>{vyhra_txt}</td></tr>"
        )

    if vysledek_ev is not None:
        ev_badge_trida = "badge--good" if vysledek_ev["ev"] >= 0 else "badge--warn"
        ev_badge_text = f"návratnost {vysledek_ev['navratnost_procenta']:.1f} %"
        ev_radek = (
            f"Cena tiketu: {vysledek_ev['cena_tiketu']:.0f} Kč &nbsp;·&nbsp; "
            f"Očekávaná výhra: {vysledek_ev['ocekavana_vyhra']:.2f} Kč &nbsp;·&nbsp; "
            f"EV: {vysledek_ev['ev']:.2f} Kč"
        )
        ev_zaver = (
            "V průměru na jednom tiketu proděláš uvedenou částku EV — to platí pro naprostou "
            "většinu loterií na světě a není to chyba výpočtu, jen matematický fakt "
            "záporné očekávané hodnoty u her, kde si provozovatel bere svůj podíl."
        )
    else:
        ev_badge_trida = "badge--good"
        ev_badge_text = "nenastaveno"
        ev_radek = "Doplň CENA_TIKETU a VYHRY_PODLE_POCTU_TREFENYCH na začátku skriptu."
        ev_zaver = (
            "Bez ceny tiketu a výherní tabulky nejde EV spočítat — Maxa má víc variant "
            "(Šestka, Kombi, HopTrop) s různými cenami i výhrami, tenhle report proto "
            "nehádá čísla, která by mohla být špatně."
        )

    html_obsah = f"""<!DOCTYPE html>
<html lang="cs">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Maxa — živá statistická analýza</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>{_HTML_STYL}</style>
</head>
<body>
{maxa_data_script_html}
<div class="wrap">

  <header class="report-header">
    <div class="eyebrow">Maxa · živý report</div>
    <h1>Statistická analýza tahů</h1>
    <p>Vygenerováno {datetime.now().strftime('%d.%m.%Y %H:%M')} · {total_draws} tahů v historii ·
       poslední tah: <span class="mono">{posledni_cisla_txt}</span></p>
  </header>

  <section class="card">
    <h2>Souhrn: konkrétní čísla dle jednotlivých metod</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Přehled výsledných čísel ze všech hlavních výpočtů na jednom místě, barevně podle role
      (trojice/dvojice/sólo). Detaily a metodika ke každé metodě jsou v příslušných kartách níže.
    </p>

    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Skupina A · posledních 200 tahů</div>
      {_vykresli_strukturu(e_200, t_200, p_200, s_200)}
    </div>
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Skupina B · posledních 1000 tahů</div>
      {_vykresli_strukturu(e_1000, t_1000, p_1000, s_1000)}
    </div>
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Skupina C · celá historie</div>
      {_vykresli_strukturu(e_all, t_all, p_all, s_all)}
    </div>
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Finální desítka · kombinační průnik</div>
      {_vykresli_strukturu(super_desitka, super_triplet, super_pairs, super_solo)}
    </div>
    {_SUMMARY_MARKER}
    {_legenda_html()}
  </section>

  <section class="card">
    <h2>Tři časové horizonty</h2>

    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Posledních 200 tahů</div>
      {_vykresli_strukturu(e_200, t_200, p_200, s_200)}
    </div>
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Posledních 1000 tahů</div>
      {_vykresli_strukturu(e_1000, t_1000, p_1000, s_1000)}
    </div>
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Celá historie</div>
      {_vykresli_strukturu(e_all, t_all, p_all, s_all)}
    </div>

    {_legenda_html()}
  </section>

  <section class="card">
    <h2>Bod zlomu</h2>
    <div class="hero-stat">
      <span class="num">{bod_zlomu}</span>
      <span class="label">tahů do stabilizace osmičky</span>
    </div>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.75rem;">
      Od tohoto počtu posledních tahů se vybraná osmička dál neměnila při přidávání starší historie.
    </p>
  </section>

  <section class="card">
    <h2>Finální desítka pro tiket</h2>
    {_vykresli_strukturu(super_desitka, super_triplet, super_pairs, super_solo)}
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">
      Kombinační průnik vazeb ze všech tří horizontů (200 / 1000 / vše).
    </p>
  </section>

  <section class="card">
    <h2>Chí-kvadrát test rovnoměrnosti
      <span class="badge {chi2_badge_trida}">{chi2_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.95rem; margin:0 0 .6rem;">
      χ² = {chi2_stat:.2f} &nbsp;·&nbsp; df = {stupne_volnosti} &nbsp;·&nbsp; p = {chi2_p:.4f}
    </p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1.1rem;">{chi2_zaver}</p>
    <div class="split">
      <div>
        <div class="eyebrow" style="margin-bottom:.4rem;">Nejvíc nadprůměrná</div>
        <table><thead><tr><th>Číslo</th><th>Odchylka</th></tr></thead><tbody>{radky_nad}</tbody></table>
      </div>
      <div>
        <div class="eyebrow" style="margin-bottom:.4rem;">Nejvíc podprůměrná</div>
        <table><thead><tr><th>Číslo</th><th>Odchylka</th></tr></thead><tbody>{radky_pod}</tbody></table>
      </div>
    </div>
  </section>

  <section class="card">
    <h2>Testy nezávislosti mezi po sobě jdoucími tahy
      <span class="badge {runs_badge_trida}">{runs_badge_text}</span>
    </h2>
    <div class="vysledek-nadpis" style="margin-top:.2rem;">Test sérií (runs test) na součtu čísel v tahu</div>
    <p class="mono" style="font-size:.9rem; margin:.3rem 0 .5rem;">{runs_radek}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1.2rem;">{runs_zaver}</p>

    <div class="vysledek-nadpis">
      Test závislosti sousedních tahů
      <span class="badge {lag1_badge_trida}">{lag1_badge_text}</span>
    </div>
    <p class="mono" style="font-size:.9rem; margin:.3rem 0 .3rem;">{lag1_radek}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .6rem;">{lag1_prumery}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">{lag1_zaver}</p>
    <table>
      <thead><tr><th>Společných čísel</th><th>Pozorováno</th><th>Očekáváno</th></tr></thead>
      <tbody>{radky_prekryv}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Sousedící (po sobě jdoucí) čísla v tazích
      <span class="badge {sousede_badge_trida}">{sousede_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">{sousede_radek}</p>
    <table>
      <tbody>
        <tr><td>Teoretická P(aspoň jedna dvojice čísel za sebou v tahu)</td>
            <td class="mono-num">{vysledek_sousede['p_aspon_jeden_teor']*100:.1f} %</td></tr>
        <tr><td>Pozorováno v historii</td>
            <td class="mono-num">{vysledek_sousede['podil_pozorovany']*100:.1f} % ({vysledek_sousede['tahu_s_alespon_jednim']}/{vysledek_sousede['n']} tahů)</td></tr>
        <tr><td>Očekávaný počet sousedních dvojic na tah</td>
            <td class="mono-num">{vysledek_sousede['ocekavany_pocet_dvojic_na_tah']:.3f}</td></tr>
        <tr><td>Pozorovaný počet sousedních dvojic na tah</td>
            <td class="mono-num">{vysledek_sousede['prumerny_pocet_dvojic_pozorovany']:.3f}</td></tr>
      </tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{sousede_zaver}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.5rem;">
      Číslo je přesná kombinatorika (kolik 6-prvkových podmnožin z 49 čísel neobsahuje
      žádnou sousední dvojici), ne aproximace — proto u fér loterie vychází skoro
      polovina všech tahů s aspoň jednou dvojicí čísel za sebou.
    </p>
  </section>

  <section class="card">
    <h2>Odpoledne vs. večer: nízká (1–24) vs. vysoká (25–49) čísla
      <span class="badge {cas_badge_trida}">{cas_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">{cas_radek}</p>
    <table>
      <thead><tr><th>Čas losování</th><th>Tahů</th><th>Nízká (1–24)</th><th>Vysoká (25–49)</th></tr></thead>
      <tbody>
        <tr><td>Odpoledne</td><td class="mono-num">{o_html['tahy']}</td>
            <td class="mono-num">{o_html['nizka']}</td><td class="mono-num">{o_html['vysoka']}</td></tr>
        <tr><td>Večer</td><td class="mono-num">{v_html['tahy']}</td>
            <td class="mono-num">{v_html['nizka']}</td><td class="mono-num">{v_html['vysoka']}</td></tr>
      </tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{cas_zaver}</p>
  </section>

  <section class="card">
    <h2>Rozšířená autokorelace (lag 1–{MAX_LAG})
      <span class="badge {lag_badge_trida}">{lag_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Ovlivňuje tah před `lag` losováními ten dnešní? Stejná hypergeometrická logika jako
      test závislosti sousedních tahů výše, jen pro víc časových odstupů najednou.
    </p>
    <table>
      <thead><tr><th>Lag</th><th>Průměrný překryv</th><th>Očekáváno</th><th>p</th><th>upravená p</th><th>Stav</th></tr></thead>
      <tbody>{radky_lag}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Markovův řetězec 1. řádu (přechody mezi tahy)
      <span class="badge {markov_badge_trida}">{markov_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Pro každé spouštěcí číslo test, jestli rozdělení čísel v TAHU HNED PO jeho výskytu
      odpovídá teoretickému očekávání. Korekce na mnohonásobné testování (BH) je tu
      spočítaná zvlášť v rámci téhle rodiny testů (až 49 čísel), ne v hlavní tabulce níže.
    </p>
    <table>
      <thead><tr><th>Číslo</th><th>p</th><th>upravená p</th><th>Stav</th></tr></thead>
      <tbody>{radky_markov}</tbody>
    </table>
    <div class="vysledek-nadpis" style="margin-top:1.2rem;">Nejčastější konkrétní přechody (popisně)</div>
    <p style="color:var(--text-dim); font-size:.8rem; margin:.3rem 0 .6rem;">
      Tahle čísla nejsou samostatně testovaná (u 49×48 možných dvojic by bylo testů příliš
      mnoho) — jen orientační žebříček pro zajímavost.
    </p>
    <table>
      <thead><tr><th>Přechod</th><th>Počet</th></tr></thead>
      <tbody>{radky_prechody}</tbody>
    </table>
    {prechod_vyber_html}
  </section>

  <section class="card">
    <h2>Markovův řetězec zvlášť: odpoledne vs. večer
      <span class="badge {markov_cas_badge_trida}">{markov_cas_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Stejná analýza jako výše, ale historie se místo jednoho společného řetězce (který mísí
      přechody odpoledne→večer, večer→odpoledne a občas i odpoledne→odpoledne o svátcích)
      rozdělí na dva SAMOSTATNÉ řetězce: jen odpolední tahy chronologicky za sebou, a jen
      večerní tahy chronologicky za sebou. Otázka: liší se to, co typicky následuje po
      určitém čísle, mezi odpoledním a večerním řetězcem?
    </p>
    <p class="mono" style="font-size:.85rem; margin:0 0 1rem;">{markov_cas_info_txt}</p>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem;">
      <div>
        <div class="vysledek-nadpis">Odpolední řetězec — nejčastější přechody</div>
        <table>
          <thead><tr><th>Přechod</th><th>Počet</th></tr></thead>
          <tbody>{radky_markov_odpoledne}</tbody>
        </table>
      </div>
      <div>
        <div class="vysledek-nadpis">Večerní řetězec — nejčastější přechody</div>
        <table>
          <thead><tr><th>Přechod</th><th>Počet</th></tr></thead>
          <tbody>{radky_markov_vecer}</tbody>
        </table>
      </div>
    </div>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{shoda_txt}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Významnost (BH korekce) se počítá zvlášť pro každý řetězec (znovu napříč 49 čísly).
      I shoda nebo rozdíl mezi řetězci je popisná informace o historii — losování nemá
      paměť, žádná struktura tu nezvyšuje šanci na zásah v příštím tahu.
    </p>
  </section>

  <section class="card">
    <h2>Přechody mezi čísly: odpoledne vs. večer — formální srovnání
      <span class="badge badge--good">{len(vysledky_prechody_cas)} režim(y) · simulace férové loterie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Pro odpolední a večerní tahy se zvlášť spočítá matice přechodů „číslo a v předchozím tahu →
      číslo b v následujícím tahu“ (49×49), a to i agregovaně do logických sekcí (sedminy, desítky,
      nízká/střední/vysoká, sudá/lichá). Lift 1,00 = přesně to, co čekáme při nezávislosti; O = odpoledne,
      V = večer. Rozdíl mezi oběma typy se posuzuje simulací férové loterie se stejnou strukturou
      historie (omnibus test = liší se matice jako celek? a p-hodnota každé buňky korigovaná na
      mnohonásobné testování přes všechny buňky). Žlutě: p po korekci &lt; 0,05; světle žlutě: |z| ≥ 2
      bez korekce. U 2 401 buněk (a desítek sekčních buněk) je velké |z| někde čekáno i při zcela
      férové loterii — popisná informace o historii, žádná předpověď dalšího tahu. Pozor: z u sekčních
      buněk není standardní normální (počty jsou součty závislých dvojic čísel, proto bývá z větší),
      rozhoduje výhradně p-hodnota ze simulace.
    </p>
    {prechody_cas_html}
  </section>

  {prechody_interaktivni_html}
  {pozice_prechody_html}

  <section class="card">
    <h2>Nezávislost frekvence čísel na čase dne (odpoledne/večer)
      <span class="badge {cas_frekvence_badge_trida}">{cas_frekvence_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Doplněk k Markov přechodům podle času výše — tady se netestuje "co následuje po
      čísle", ale rovnou "liší se FREKVENCE jednotlivých čísel mezi odpolednem a večerem?"
      Jeden globální kontingenční chí-kvadrát test (stejná metoda jako u dne v týdnu/měsíce
      níže), plus konkrétní top 5 čísel pro každý čas.
    </p>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">{cas_frekvence_radek_txt}</p>
    <table>
      <thead><tr><th>Čas</th><th>Počet tahů</th></tr></thead>
      <tbody>{radky_cas_frekvence}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.8rem; margin:1rem 0 .3rem;">
      Top 5 nejčastějších čísel (čistě popisné). Pozor: i když je test výše nevýznamný,
      seznamy se nemusí nijak zvlášť překrývat — když jsou si počty čísel navzájem velmi
      blízké (viz konkrétní čísla níže), o pořadí v top 5 může rozhodnout malý šum. Chybějící
      překryv tu tedy NENÍ důkaz rozdílu, přesně tak jako test výše neukázal žádnou závislost:
    </p>
    <p class="mono" style="font-size:.85rem; margin:.3rem 0 0;">Odpoledne: {top5_odpoledne_frekvence_txt}</p>
    <p class="mono" style="font-size:.85rem; margin:.3rem 0 0;">Večer: {top5_vecer_frekvence_txt}</p>
  </section>

  <section class="card">
    <h2>Markovův řetězec podle epoch — srovnání s historií
      <span class="badge {epoch_prechody_badge_trida}">{epoch_prechody_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Historie se rozdělí na {POCET_EPOCH_PRECHODY} chronologických epoch (stejná metoda jako
      u "Trend výskytu jednotlivých čísel v čase") a Markovův řetězec se spočítá ZVLÁŠŤ pro
      každou epochu. Pro každé číslo se pak sleduje, jestli jeho nejsilnější přechod v dané
      epoše odpovídá tomu, co vychází ze ZBYTKU historie BEZ téhle epochy (leave-one-epoch-out
      srovnání — epocha se nikdy nesrovnává sama se sebou, jinak by "shoda" byla mechanicky
      nafouklá tím, že by epocha byla podmnožinou toho, s čím se srovnává).
    </p>
    <table>
      <thead><tr><th>Epocha</th><th>Tahů</th><th>Otestováno čísel</th>
        <th>Významných před</th><th>Významných po (BH)</th><th>Shoda TOP přechodu s historií</th></tr></thead>
      <tbody>{radky_epoch_prechody}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{epoch_prechody_zaver_txt}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      "Shoda TOP přechodu s historií" srovnává jen NEJČETNĚJŠÍ cíl přechodu pro každé číslo —
      je to popisné srovnání, ne dodatečný statistický test (na to by bylo číslo x epocha
      kombinací příliš mnoho). Vysoká shoda může znamenat konzistenci, ale u 48 možných cílů
      na číslo je i částečná shoda napříč epochami do značné míry to, co by dala i čistá
      náhoda — viz podobná diskuze u "Porovnání epoch" a "bodu zlomu" jinde v reportu.
    </p>
  </section>

  <section class="card">
    <h2>Nezávislost dne v týdnu a měsíce na vytažených číslech
      <span class="badge {den_badge_trida}">{den_badge_text}</span>
      <span class="badge {mesic_badge_trida}" style="margin-left:.4rem;">měsíc: {mesic_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Ovlivňuje den v týdnu nebo měsíc v roce, jaká čísla padají? Jeden globální kontingenční
      chí-kvadrát test nezávislosti (kategorie × číslo) — ne 7 nebo 12 samostatných testů,
      které by trpěly stejným problémem mnohonásobného testování jako jinde v reportu.
    </p>
    <div class="eyebrow" style="margin-bottom:.4rem;">Den v týdnu × číslo</div>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">{den_radek_txt}</p>
    <table>
      <thead><tr><th>Den</th><th>Počet tahů</th></tr></thead>
      <tbody>{radky_den_v_tydnu}</tbody>
    </table>

    <div class="eyebrow" style="margin:1.2rem 0 .4rem;">Top 5 nejčastějších čísel podle dne (popisné)</div>
    <p style="color:var(--text-dim); font-size:.8rem; margin:0 0 .6rem;">
      Test výše ({den_badge_text}) ukázal, že mezi dnem a čísly NENÍ statisticky významná
      souvislost — tahle tabulka je tedy čistě popisná, ne žebříček "šťastných čísel". Očekávej,
      že se seznamy mezi dny hodně překrývají, protože jde v podstatě o šum kolem stejného
      průměru (6/49 šance pro každé číslo, bez ohledu na den).
    </p>
    <table>
      <thead><tr><th>Den</th><th>Top 5 čísel (počet výskytů)</th></tr></thead>
      <tbody>{radky_top5_dny}</tbody>
    </table>

    <div class="eyebrow" style="margin:1.2rem 0 .4rem;">Měsíc × číslo</div>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">{mesic_radek_txt}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Losování je bez vracení (6 různých čísel v tahu), proto je při platnosti nulové hypotézy (žádná závislost) očekávaná hodnota χ² přibližně df·43/48, ne df. P-hodnota je spočítaná z χ²·48/43 proti rozdělení χ² s df stupni volnosti (ověřeno simulací férové loterie). Naměřené χ² výrazně pod df·43/48 je v pořádku, výrazně nad ním znamená, že se frekvence čísel mezi kategoriemi liší víc, než by dala náhoda.
    </p>
  </section>

  <section class="card">
    <h2>Nezávislost kalendářního roku na vytažených číslech
      <span class="badge {rok_badge_trida}">{rok_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Jiné dělení než "epochy" jinde v reportu (ty jsou podle POČTU tahů, ne podle
      skutečného kalendáře) — tady jde o to, jestli se čísla liší mezi jednotlivými
      KALENDÁŘNÍMI ROKY. Nejdřív jeden globální kontingenční test (rok × číslo), pak
      samostatný chí-kvadrát test rovnoměrnosti pro KAŽDÝ ROK ZVLÁŠŤ (s BH korekcí napříč
      roky) — ukáže, jestli nějaký konkrétní rok vybočuje, i když je celkový test v pořádku.
    </p>
    <p class="mono" style="font-size:.9rem; margin:0 0 1rem;">{rok_radek_txt}</p>
    <div class="eyebrow" style="margin-bottom:.4rem;">
      Jednotlivé roky
      <span class="badge {rok_jednotlive_badge_trida}" style="margin-left:.4rem;">{rok_jednotlive_badge_text}</span>
    </div>
    <table>
      <thead><tr><th>Rok</th><th>Počet tahů</th><th>χ²</th><th>p</th><th>p (BH)</th><th>stav</th></tr></thead>
      <tbody>{radky_rok_jednotlive}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Nezávislost svátek/běžný den na vytažených číslech
      <span class="badge {svatek_badge_trida}">{svatek_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Víme, že o svátcích (24.–26. 12., 31. 12., 1. 1.) bývá jen JEDNO losování místo dvou
      (viz oprava scraperu jinde v projektu) — ale netestovali jsme, jestli se v ty dny liší
      i SAMOTNÁ ČÍSLA. Binární kontingenční test (svátek vs. běžný den × číslo).
    </p>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">{svatek_radek_txt}</p>
    <table>
      <thead><tr><th>Kategorie</th><th>Počet tahů</th></tr></thead>
      <tbody>{radky_svatek}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Poziční (pořádková) analýza
      <span class="badge {pozice_badge_trida}">{pozice_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Když se tah seřadí od nejmenšího po největší, má KAŽDÁ z 6 pozic svoje vlastní
      teoretické rozdělení (tzv. pořádková statistika) — jiná otázka než celková frekvence
      čísel. Např. "1. (nejmenší) číslo v tahu" má teoreticky očekávaný průměr 50/7≈7,14, ne
      rovnoměrné rozdělení 1–49. Test pro každou pozici zvlášť (binováno do ~8 skupin stejné
      teoretické pravděpodobnosti, aby byl chí-kvadrát test platný), s BH korekcí napříč
      6 pozicemi.
    </p>
    <table>
      <thead><tr><th>Pozice</th><th>Pozorovaný průměr</th><th>Teoretický průměr</th>
        <th>χ²</th><th>df</th><th>p</th><th>p (BH)</th><th>stav</th></tr></thead>
      <tbody>{radky_pozice}</tbody>
    </table>
  </section>

  {pozice_interaktivni_html}

  <section class="card">
    <h2>{vyskyt_nadpis_txt}
      <span class="badge {posledni_x_badge_trida}">{posledni_x_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Čistě popisná tabulka (žádný statistický test) — kolikrát se každé číslo objevilo v
      posledních {vyskyt_okna_vypis} tazích, řazeno {vyskyt_razeni_popis}. V závorce je rozdíl
      oproti teoretickému očekávání a z-skóre (odchylka v jednotkách směrodatné odchylky
      binomického rozdělení); sloupec „Mezera“ říká, kolik tahů uplynulo od posledního výskytu
      čísla (0 = padlo v posledním tahu). Žlutě jsou jen vizuálně označené buňky s |z| ≥
      {VYSKYT_ZVYRAZNENI_ABS_ROZDIL}. Okna, řazení i výběr čísel se nastavují konstantami
      <code>VYSKYT_*</code> na začátku skriptu. U 49 čísel a několika oken je přirozené, že
      se nějaké odchylky objeví i při zcela férové loterii — tabulka nic nepředpovídá a
      žádnou souvislost sama o sobě nedokazuje.
    </p>
    <table>
      <thead><tr>{vyskyt_hlavicka_html}</tr></thead>
      <tbody>{radky_posledni_x}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Nejčastější pětice čísel (doplněk čtveřic, trojic a dvojic)
      <span class="badge {petice_badge_trida}">{petice_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Stejný princip jako u čtveřic, jen pro skupiny 5 čísel. Možných pětic z 49 čísel je
      celkem 1 906 884 — ještě víc než 211 876 čtveřic, takže "nejčastější pětice" se
      posuzuje výhradně přes Monte Carlo srovnání s férovou loterií stejné velikosti, ne
      prostým Poissonovým testem (viz podobná diskuze u čtveřic a bodu zlomu jinde v reportu).
    </p>
    <table>
      <thead><tr><th>Pětice</th><th>Pozorováno</th><th>Očekáváno (teoreticky)</th></tr></thead>
      <tbody>{radky_petice}</tbody>
    </table>
    <p class="mono" style="font-size:.85rem; margin-top:.6rem;">{petice_mc_txt}</p>
  </section>

  <section class="card">
    <h2>Runs test na paritě součtu
      <span class="badge {runs_badge_trida}">{runs_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Doplněk k rozdělení "kolik sudých čísel v tahu" (nízká/vysoká sekce níže) — tady se
      netestuje POČET, ale POŘADÍ: shlukují se sudé/liché součty tahů v čase do delších
      "šňůr" (run), než by dala čistá náhoda? Wald–Wolfowitzův runs test — jiná otázka než
      autokorelace jinde v reportu (ta testuje shodu ČÍSEL mezi tahy, tohle testuje
      uspořádání jedné binární vlastnosti v čase).
    </p>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">{runs_txt}</p>
  </section>

  <section class="card">
    <h2>Nízká (1–24) / vysoká (25–49) vyváženost
      <span class="badge {niz_vys_badge_trida}">{niz_vys_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Kolik nízkých čísel (1–24) padá v jednom tahu — 0 až 6? Porovnání s teoretickým
      hypergeometrickým rozdělením (24 nízkých, 25 vysokých z 49 čísel, 6 tažených).
    </p>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">{niz_vys_radek_txt}</p>
    <table>
      <thead><tr><th>Rozložení</th><th>Pozorováno</th><th>Očekáváno</th></tr></thead>
      <tbody>{radky_niz_vys}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:1rem;">
      Doplněk (čistě popisné, ne "šťastná čísla" — test výše ukázal, že počet nízkých/vysokých
      v tahu odpovídá čisté náhodě): top 5 nejčastějších KONKRÉTNÍCH čísel v každé skupině.
    </p>
    <p class="mono" style="font-size:.85rem; margin:.4rem 0 0;">
      Nízká (1–24): {top5_nizka_txt}
    </p>
    <p class="mono" style="font-size:.85rem; margin:.3rem 0 0;">
      Vysoká (25–49): {top5_vysoka_txt}
    </p>
  </section>

  <section class="card">
    <h2>Sekvence (sousedící čísla) v tahu
      <span class="badge {seq_badge_trida}">{seq_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Jak často se v jednom tahu objeví aspoň jedna dvojice sousedících čísel (např. 14, 15)?
      Teoretická pravděpodobnost počítaná přesně kombinatoricky (ne simulací) — počet
      6-prvkových podmnožin z 49 čísel BEZ dvou sousedících prvků je C(44,6).
    </p>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">
      Alespoň jedna sousedící dvojice: pozorováno {pocet_s_sekvenci}/{total_draws}
      ({pocet_s_sekvenci / total_draws * 100:.2f} %) · teoreticky
      {p_teor_aspon_jedna_sekvence * 100:.2f} % (~{ocekavano_s_sekvenci:.0f} tahů) ·
      p = {p_sekvence:.4f}
    </p>
    <table>
      <thead><tr><th>Počet sousedících dvojic v tahu</th><th>Počet tahů</th></tr></thead>
      <tbody>{radky_sekvence}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Historicky nejdelší gap pro každé číslo
      <span class="badge {gap_badge_trida}">{gap_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Doplněk k "současnému gapu" (jak dlouho číslo NEPADLO až doteď) — jak dlouhá byla
      NEJDELŠÍ pauza v CELÉ historii pro každé číslo, a jestli se současný gap rovná
      historickému rekordu. Vzhledem k tomu, že testujeme 49 čísel najednou (look-elsewhere
      efekt, stejný princip jako u bodu zlomu), se p-hodnota počítá přes Monte Carlo srovnání
      s férovou loterií stejné velikosti — ne přes 49 samostatných testů.
    </p>
    <table>
      <thead><tr><th>Číslo</th><th>Max gap v historii</th><th>Aktuální gap</th><th>Aktuální gap = rekord?</th></tr></thead>
      <tbody>{radky_nejdelsi_gap}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Predikuje délka gapu délku toho následujícího?
      <span class="badge {gap_kor_badge_trida}">{gap_kor_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Přímý test bezpaměťovosti: koreluje délka jednoho gapu čísla s délkou toho
      následujícího? Pokud jsou tahy nezávislé, gapy stejného čísla by měly být navzájem
      nekorelované (Pearsonovo r blízko 0) — dlouhý gap by neměl předznamenávat ani kratší,
      ani delší příští gap. To je jiná otázka než "jak dlouhé gapy jsou" (KS test výše) —
      tady jde o to, jestli po sobě jdoucí gapy SPOLU SOUVISÍ.
    </p>
    <p class="mono" style="font-size:.9rem; margin:0 0 .6rem;">{gap_kor_pooled_txt}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">{gap_kor_info_txt}</p>
    <table>
      <thead><tr><th>Číslo</th><th>r</th><th>n (počet párů gapů)</th><th>p</th><th>před korekcí</th><th>p (BH)</th><th>stav</th></tr></thead>
      <tbody>{radky_gap_korelace}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Testováno zvlášť pro každé z 49 čísel (BH korekce v rámci téhle rodiny testů), navíc
      jeden POOLED test napříč všemi čísly dohromady (nejvyšší statistická síla, jeden
      souhrnný závěr). Záporné i kladné r blízko nuly znamená totéž — žádnou souvislost.
    </p>
  </section>

  <section class="card">
    <h2>Rozbor posledního odpoledního tahu
      <span class="badge {posledni_odpoledne_badge_trida}">{posledni_odpoledne_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">
      Poslední odpolední tah: {posledni_odpoledne_cisla_txt}
    </p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Pro každé číslo posledního ODPOLEDNÍHO tahu: jeho pořadí v celkové frekvenci historie,
      kolikrát celkem padlo, jak dlouho bylo "studené" PŘED tímhle tahem (gap), a dva různé
      přechody — obecný "co padá hned po tomhle čísle" (napříč celou historií) a doplňkový
      "co padá po tomhle čísle v PŘÍŠTÍM odpoledním tahu" (jen odpolední řetězec, jiná
      otázka — přeskakuje mezilehlý večerní tah). Každý má vlastní Poissonův test a BH
      korekci ve své vlastní rodině testů (max. 6 čísel).
    </p>
    <table>
      <thead><tr><th>Číslo</th><th>Pořadí frekvence</th><th>Celkem padlo</th><th>Gap před tahem</th>
        <th>Nejsilnější přechod</th><th>Pozorováno</th><th>Očekáváno</th><th>p</th><th>p (BH)</th><th>stav</th>
        <th>Přechod do příštího odpoledne</th><th>Pozorováno</th><th>p (BH)</th><th>stav</th></tr></thead>
      <tbody>{radky_posledni_odpoledne}</tbody>
    </table>
    <p class="mono" style="font-size:.85rem; margin-top:.6rem;">{posledni_odpoledne_mc_cas_txt}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Badge nahoře i řádek s "přechodem do příštího odpoledne" jsou kalibrované Monte Carlo
      simulací (look-elsewhere korekce) — pro každé číslo se vybírá NEJSILNĚJŠÍ z 48 možných
      cílů, a samotná BH korekce napříč jen 6 čísly tenhle vnitřní výběr nekoriguje. Simulace
      ukazují, kolik "významných" čísel by vyšlo i u naprosto férové loterie stejné velikosti
      — p(MC) říká, jak neobvyklý je pozorovaný počet VŮČI TÉHLE (ne naivní) základně.
    </p>
  </section>

  <section class="card">
    <h2>Rozbor posledního večerního tahu
      <span class="badge {posledni_vecer_badge_trida}">{posledni_vecer_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">
      Poslední večerní tah: {posledni_vecer_cisla_txt}
    </p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Totéž pro poslední VEČERNÍ tah — jiná čísla, jiná historie gapů a přechodů před ním
      (počítáno nezávisle, odpolední tah stejného dne se do "historie před" nepočítá, pokud
      je novější). Doplňkový sloupec "přechod do příštího večera" používá jen večerní
      řetězec (přeskakuje mezilehlý odpolední tah) — jiná otázka než obecný přechod vlevo.
    </p>
    <table>
      <thead><tr><th>Číslo</th><th>Pořadí frekvence</th><th>Celkem padlo</th><th>Gap před tahem</th>
        <th>Nejsilnější přechod</th><th>Pozorováno</th><th>Očekáváno</th><th>p</th><th>p (BH)</th><th>stav</th>
        <th>Přechod do příštího večera</th><th>Pozorováno</th><th>p (BH)</th><th>stav</th></tr></thead>
      <tbody>{radky_posledni_vecer}</tbody>
    </table>
    <p class="mono" style="font-size:.85rem; margin-top:.6rem;">{posledni_vecer_mc_cas_txt}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Obě sekce se přepočítají při každém spuštění na aktuálně nejnovější odpolední/večerní
      tah v datech. Důležité: i "výrazný" přechod je čistě popisná (historická) informace —
      losování nemá paměť, vysoká historická četnost přechodu neznamená vyšší šanci na zásah
      příště.
    </p>
  </section>

  {bt_rozbor_html}

  {pokrocile_html}

  {pozice_posledni_html}

  {porovnani_historie_html}
  {porovnani_interaktivni_html}

  {nav_html}
  {nav_interaktivni_html}

  {struktura_html}

  {sousedni_html}

  {poztab_html}

  {hlasovani_html}

  {sazeni_html}

  <section class="card">
    <h2>Nejčastější čtveřice čísel (doplněk trojic a dvojic)
      <span class="badge {ctverice_badge_trida}">{ctverice_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Stejný princip jako u nejčastějších trojic a dvojic, jen pro skupiny 4 čísel. Rozdíl je
      v tom, že možných čtveřic z 49 čísel je celkem 211 876 — mnohem víc než 18 424 trojic
      nebo 1 176 párů. U tak obřího počtu kandidátů skoro jistě NĚJAKÁ čtveřice vyjde jako
      "nejčastější" i v naprosto férové loterii (stejný "look-elsewhere" efekt jako u bodu
      zlomu), takže se to neposuzuje prostým Poissonovým testem, ale srovnáním s Monte Carlo
      simulací férové loterie stejné velikosti.
    </p>
    <table>
      <thead><tr><th>Čtveřice</th><th>Pozorováno</th><th>Očekáváno (teoreticky)</th></tr></thead>
      <tbody>{radky_ctverice}</tbody>
    </table>
    <p class="mono" style="font-size:.85rem; margin-top:.6rem;">{ctverice_mc_txt}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Pokud pozorovaný nejvyšší počet spadá do rozsahu, jaký dávají i čistě férové simulace
      (viz p-hodnota v badge nahoře), znamená to, že nejčastější čtveřice v datech je
      naprosto v souladu s tím, co byste čekali od férové loterie — ne důkaz nějakého vzorce.
    </p>
  </section>

  <section class="card">
    <h2>Kolmogorov–Smirnovův test rozdělení gapů
      <span class="badge {ks_badge_trida}">{ks_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">{ks_radek}</p>
    <p style="color:var(--text-dim); font-size:.85rem;">{ks_zaver}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      P-hodnota je kalibrovaná Monte Carlo simulací (ne klasickým asymptotickým vzorcem) —
      geometrické rozdělení je diskrétní, klasický KS vzorec je odvozený pro spojitá
      rozdělení a na diskrétních datech by dával nesprávně nízké p-hodnoty.
    </p>
  </section>

  <section class="card">
    <h2>Mann-Kendallův trendový test
      <span class="badge {mk_badge_trida}">{mk_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">{mk_radek}</p>
    <p style="color:var(--text-dim); font-size:.85rem;">{mk_zaver}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Testuje dlouhodobý monotónní trend v součtech tahů napříč celou historií — jiná
      otázka než "je to náhodné teď", spíš "posouvá se to systematicky jedním směrem".
    </p>
  </section>

  <section class="card">
    <h2>Trend výskytu jednotlivých čísel v čase
      <span class="badge {trend_badge_trida}">{trend_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">{trend_info_txt}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Pro každé číslo Mann-Kendallův test na jeho relativní četnosti napříč časovými okny —
      je konkrétní číslo dlouhodobě "na vzestupu" nebo "na sestupu", nebo jde jen o náhodné
      kolísání? BH korekce je tu spočítaná zvlášť v rámci téhle rodiny testů (49 čísel).
    </p>
    <div class="split">
      <div>
        <div class="eyebrow" style="margin-bottom:.4rem;">Nejvíc rostoucí (τ)</div>
        <table>
          <thead><tr><th>Číslo</th><th>τ</th><th>p</th></tr></thead>
          <tbody>{radky_trend_rostouci}</tbody>
        </table>
      </div>
      <div>
        <div class="eyebrow" style="margin-bottom:.4rem;">Nejvíc klesající (τ)</div>
        <table>
          <thead><tr><th>Číslo</th><th>τ</th><th>p</th></tr></thead>
          <tbody>{radky_trend_klesajici}</tbody>
        </table>
      </div>
    </div>
    <details style="margin-top:1.2rem;">
      <summary style="cursor:pointer; color:var(--text-dim); font-size:.85rem;">
        Zobrazit všech {len(vysledky_trend) if vysledky_trend else 0} otestovaných čísel (ne jen top-5 vzorek)
      </summary>
      <table style="margin-top:.6rem;">
        <thead><tr><th>Číslo</th><th>τ</th><th>z</th><th>p</th><th>p (BH upravená)</th><th>stav</th></tr></thead>
        <tbody>{radky_trend_vsechna}</tbody>
      </table>
    </details>
  </section>

  <section class="card">
    <h2>Citlivost trendového testu na velikost časového okna
      <span class="badge {sweep_badge_trida}">{sweep_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Stejný Mann-Kendallův trendový test jako výše, zopakovaný pro víc různých počtů
      časových oken — od hrubšího dělení (méně, delších oken) po jemnější (víc, kratších
      oken). Účel: ověřit, jestli je hlavní výsledek výše (při výchozím nastavení 10 oken)
      robustní, nebo je to artefakt jedné konkrétní volby granularity.
    </p>
    <table>
      <thead><tr><th>Zadáno oken</th><th>Použito oken</th><th>~Velikost okna (tahů)</th>
        <th>Významných před korekcí</th><th>Významných po korekci (BH)</th><th>Která čísla</th></tr></thead>
      <tbody>{radky_sweep_trend}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{sweep_zaver_txt}</p>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      BH korekce se počítá zvlášť pro každou konfiguraci (znovu napříč 49 čísly) — čísla,
      která vyjdou významná ve VÍCE konfiguracích najednou, jsou silnějším náznakem než
      významnost jen při jednom konkrétním počtu oken, i tak ale jde jen o popis historie,
      ne o predikci budoucích tahů.
    </p>
  </section>

  <section class="card">
    <h2>Waveletová analýza trendů v čase
      <span class="badge {wavelet_badge_trida}">{wavelet_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">{wavelet_info_txt}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Haarova waveletová dekompozice součtů tahů napříč celou historií. Na rozdíl od
      Mann-Kendallova testu (výše), který zachytí jen JEDNOSMĚRNÝ monotónní trend, wavelet
      odhalí i KMITÁNÍ s určitou periodou — rozklad na škály ukazuje, jestli je "energie"
      (variabilita) dat soustředěná na konkrétní délce cyklu, nebo rovnoměrně rozptýlená
      napříč všemi škálami (což je to, co by se čekalo u fér, nezávislé loterie).
    </p>
    <table>
      <thead><tr><th>Škála (délka cyklu)</th><th>podíl energie</th></tr></thead>
      <tbody>{radky_wavelet_urovne}</tbody>
    </table>
    <p class="mono" style="font-size:.9rem; margin:.8rem 0 .4rem;">{wavelet_mc_radek}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Wavelet sám o sobě nedává p-hodnotu z žádného známého rozdělení — ta výše je z
      permutační Monte Carlo validace (viz sekce níže), což je pro tenhle typ nálezu
      jediný korektní způsob, jak posoudit významnost.
    </p>
    <div class="eyebrow" style="margin-bottom:.4rem;">Nejsilnější zdánlivá periodicita po číslech (orientační)</div>
    <table>
      <thead><tr><th>Číslo</th><th>cyklus</th><th>podíl energie</th></tr></thead>
      <tbody>{radky_wavelet_cisla}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Tahle tabulka je jen orientační — každé číslo má k dispozici pouze
      {pocet_oken_trend if vysledky_trend else 0} časových oken, takže dekompozice má málo
      úrovní a snadno "najde" nějakou dominantní škálu i z čistého šumu. Pro spolehlivé
      posouzení viz analýzu na součtech tahů výše (mnohem víc datových bodů).
    </p>
  </section>

  <section class="card">
    <h2>Monte Carlo validace existujících nálezů
      <span class="badge {mc_badge_trida}">{mc_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Nezávislé, čistě simulační přeověření vybraných nálezů výše — bez spoléhání na
      asymptotické vzorce. U chí-kvadrátu jde o generativní simulaci (skutečně férová
      losování stejného rozsahu jako reálná historie), u Mann-Kendalla a waveletu o
      permutační test (stejná data, náhodně zamíchané pořadí v čase). Blízké shodě mezi
      sloupci znamená, že se na asymptotickou p-hodnotu dá spolehnout.
    </p>
    <table>
      <thead><tr><th>Nález</th><th>p (asymptotický/pozorovaný)</th><th>p (Monte Carlo)</th><th>počet simulací</th></tr></thead>
      <tbody>{radky_mc_validace}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Wavelet nemá asymptotickou p-hodnotu (proto "—") — jeho jediná p-hodnota pochází
      přímo z téhle Monte Carlo validace a je tak jako jediná z nálezů výše zahrnutá i do
      BH korekce mnohonásobného testování níže. Re-validace chí-kvadrátu a Mann-Kendalla
      se do BH korekce záměrně nezapočítávají znovu — měří stejnou hypotézu jako testy,
      které v korekci už jsou.
    </p>
  </section>

  <section class="card">
    <h2>Analýza vlastních skupin (Kombi / Kombi Plus)
      <span class="badge badge--good" id="vlastni-skupiny-badge">zadej skupiny a klikni na Spočítat</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      U Maxa Kombi/Kombi Plus vyhrává KAŽDÁ skupina (sólo/dvojice/trojice/čtveřice/pětice)
      SAMA ZA SEBE, pokud VŠECHNA její čísla padnou mezi 6 taženými v jednom tahu. Vlož
      svoje skupiny do pole níže — stejný formát, jaký běžně používáš: název skupiny na
      řádku, pod ním její čísla po jednom (nebo klidně čísla oddělená čárkou na jednom
      řádku). Klikni na "Spočítat" a dostaneš historickou četnost, očekávanou hodnotu při
      čisté náhodě, Poissonovu p-hodnotu a BH korekci na mnohonásobné testování — spočítáno
      přímo v tomhle prohlížeči proti celé historii ({total_draws} tahů), bez nutnosti
      cokoliv upravovat ve skriptu.
    </p>
    <div style="border:1px solid var(--panel-border); border-radius:8px; padding:.9rem; margin-bottom:1.2rem; background:rgba(255,255,255,.02);">
      <div class="eyebrow" style="margin-bottom:.4rem;">
        Aktualizovat historii (od vygenerování tohohle reportu: {datetime.now().strftime('%d.%m.%Y %H:%M')})
      </div>
      <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .6rem;">
        Report má v sobě "zamrzlou" historii k datu vygenerování ({total_draws} tahů{doplneno_txt}). Až
        znovu spustíš scraper, nahraj tady rovnou výsledný <code>data.json</code> (nebo
        <code>maxa_full_chronological.json</code>) — nahradí se jím kompletně historie použitá
        ve výpočtu níže, bez nutnosti cokoliv přepočítávat v Pythonu nebo znovu generovat report.
      </p>
      <div style="display:flex; gap:.5rem; flex-wrap:wrap; align-items:center;">
        <button id="json-nahrat" class="prechod-select" style="cursor:pointer;">Nahrát data.json</button>
        <input type="file" id="json-soubor" accept=".json" style="display:none;">
        <span id="json-stav" style="color:var(--text-dim); font-size:.8rem;"></span>
      </div>
      <p id="json-chyba" style="color:#e0785a; font-size:.8rem; display:none; margin-top:.5rem;"></p>

      <details style="margin-top:.8rem;">
        <summary style="cursor:pointer; color:var(--text-dim); font-size:.85rem;">
          Nebo přidej jen pár posledních tahů ručně (bez nahrávání souboru)
        </summary>
        <p style="color:var(--text-dim); font-size:.85rem; margin:.6rem 0;">
          Jeden tah na řádek, 6 čísel oddělených čárkou nebo mezerou. Kombinuje se s historií
          výše (buď vloženou v reportu, nebo právě nahraným JSON souborem). Seznam se průběžně
          ukládá v tomhle prohlížeči (u lokálně otevřených souborů to ale některé prohlížeče
          blokují) — pro jistotu použij "Uložit do souboru".
        </p>
        <textarea id="nove-tahy-vstup" rows="4" spellcheck="false"
          style="width:100%; box-sizing:border-box; background:var(--panel); color:var(--text);
          border:1px solid var(--panel-border); border-radius:8px; padding:.6rem;
          font-family:'IBM Plex Mono',monospace; font-size:.85rem; resize:vertical;"
          placeholder="3, 18, 19, 32, 33, 43&#10;15, 17, 18, 29, 42, 48"></textarea>
        <div style="margin-top:.5rem; display:flex; gap:.5rem; flex-wrap:wrap; align-items:center;">
          <button id="nove-tahy-ulozit" class="prechod-select" style="cursor:pointer;">Uložit do souboru</button>
          <button id="nove-tahy-nacist" class="prechod-select" style="cursor:pointer;">Načíst ze souboru</button>
          <button id="nove-tahy-smazat" class="prechod-select" style="cursor:pointer;">Vymazat seznam</button>
          <input type="file" id="nove-tahy-soubor" accept=".txt,.csv" style="display:none;">
          <span id="nove-tahy-pocet" style="color:var(--text-dim); font-size:.8rem;"></span>
        </div>
        <p id="nove-tahy-chyba" style="color:#e0785a; font-size:.8rem; display:none; margin-top:.5rem;"></p>
      </details>
    </div>
    <div style="border:1px solid var(--panel-border); border-radius:8px; padding:.9rem; margin-bottom:1.2rem; background:rgba(255,255,255,.02);">
      <div class="eyebrow" style="margin-bottom:.4rem;">Automatické rozdělení čísel do trojic a dvojic</div>
      <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .6rem;">
        Zadej 6–14 čísel (jedno pole, oddělené čárkou nebo mezerou) — spočítají se VŠECHNY
        možné dvojice a trojice, které se z nich dají složit, každá proti historii
        (historická četnost + Poissonova p-hodnota vůči teoretickému očekávání). Pak se
        chamtivě (nejvýznamnější kombinace napřed) sestaví rozdělení, kde se žádné číslo
        neopakuje ve dvou skupinách — a rovnou se to propíše do pole "Vlastní skupiny" níže,
        odkud to hned půjde spustit přes backtest, závislosti, graf i EV kalkulačku.
        <b>Ověření výběru:</b> posledních N tahů (pole níže) se při výběru NEPOUŽIJE a slouží k
        nezávislému ověření vybraných skupin. Sloupec „p korig. na výběr“ je navíc simulací férové
        loterie opravené p na to, že se vybíralo z desítek až stovek kandidátů.
      </p>
      <textarea id="rozdeleni-vstup" rows="2" spellcheck="false"
        style="width:100%; box-sizing:border-box; background:var(--panel); color:var(--text);
        border:1px solid var(--panel-border); border-radius:8px; padding:.6rem;
        font-family:'IBM Plex Mono',monospace; font-size:.85rem; resize:vertical;"
        placeholder="3, 8, 14, 19, 24, 31, 40, 47"></textarea>
      <div style="margin-top:.5rem; display:flex; gap:.8rem; flex-wrap:wrap; align-items:end;">
        <div><label class="eyebrow" style="display:block; margin-bottom:.3rem;">Ověřovací tahy (poslední N, 0 = bez ověření)</label>
          <input id="rozdeleni-overeni" type="number" min="0" step="500" value="3000" class="prechod-select" style="width:110px"></div>
        <button id="rozdeleni-spocitat" class="prechod-select" style="cursor:pointer;">Rozdělit podle historie</button>
      </div>
      <p id="rozdeleni-chyba" style="color:#e0785a; font-size:.8rem; display:none; margin-top:.5rem;"></p>
      <table id="rozdeleni-tabulka" style="margin-top:.8rem; display:none;">
        <thead><tr><th>Skupina</th><th>Čísla</th><th>Typ</th><th>Výběr: historicky / očekáváno</th><th>p (výběr)</th>
          <th>p korig. na výběr (simulace)</th><th>Ověření: pozorováno / očekáváno</th><th>p (ověření)</th><th>p (ověření, BH)</th></tr></thead>
        <tbody id="rozdeleni-tbody"></tbody>
      </table>
      <p id="rozdeleni-zbytek" style="color:var(--text-dim); font-size:.85rem; margin-top:.5rem;"></p>
    </div>
    <textarea id="vlastni-skupiny-vstup" rows="14" spellcheck="false"
      style="width:100%; box-sizing:border-box; background:var(--panel); color:var(--text);
      border:1px solid var(--panel-border); border-radius:8px; padding:.7rem;
      font-family:'IBM Plex Mono',monospace; font-size:.85rem; resize:vertical;"
      placeholder="A&#10;14&#10;15&#10;21&#10;B&#10;2&#10;39&#10;46&#10;...">{vychozi_skupiny_text}</textarea>
    <div style="margin-top:.6rem;">
      <button id="vlastni-skupiny-spocitat" class="prechod-select" style="cursor:pointer;">Spočítat</button>
    </div>
    <p id="vlastni-skupiny-chyba" style="color:#e0785a; font-size:.85rem; display:none; margin-top:.6rem;"></p>
    <table style="margin-top:1rem;">
      <thead><tr><th>Skupina</th><th>Čísla</th><th>Typ</th><th>Pozorováno</th><th>Očekáváno</th>
        <th>p</th><th>p (BH)</th><th>stav</th></tr></thead>
      <tbody id="vlastni-skupiny-tbody"></tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
      Důležité: i "významná" odchylka je čistě popisná (historická) informace. Losování
      nemá paměť — vysoká historická četnost skupiny neznamená vyšší šanci na zásah v
      příštím tahu.
    </p>

    <div id="ev-sekce" style="display:none; margin-top:1.6rem; padding-top:1.2rem; border-top:1px solid var(--panel-border);">
      <div class="eyebrow" style="margin-bottom:.4rem;">Kalkulačka očekávané hodnoty (EV) a house edge</div>
      <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
        Zadej cenu za sázku a výhru při zásahu pro KAŽDÝ TYP skupiny (podle skutečné výherní
        tabulky Kombi/Kombi Plus — payout se řídí typem/velikostí skupiny, ne konkrétními
        čísly). Spočítá se přesná očekávaná hodnota založená na SKUTEČNÉ teoretické
        pravděpodobnosti (hypergeometrická, ne na historické četnosti, aby to nebylo zkreslené
        šumem v datech).
      </p>
      <div id="ev-vstupy"></div>
      <table style="margin-top:.8rem;">
        <thead><tr><th>Skupina</th><th>Typ</th><th>P(zásah)</th><th>Cena</th><th>Výhra</th>
          <th>EV (Kč)</th><th>Návratnost</th></tr></thead>
        <tbody id="ev-tbody"></tbody>
      </table>
      <p id="ev-souhrn" class="mono" style="font-size:.9rem; margin-top:.8rem;"></p>
      <p style="color:var(--text-dim); font-size:.8rem; margin-top:.6rem;">
        EV = pravděpodobnost × výhra − cena. Záporná EV znamená, že v průměru prohraješ víc,
        než vyhraješ — u komerční sázkové hry je to očekávané a normální (provozovatel si
        nechává marži/house edge). Tahle kalkulačka jen ukazuje PŘESNOU velikost té marže pro
        tvou konkrétní kombinaci sázek, na základě skutečné pravděpodobnosti, ne historie.
      </p>
    </div>

    <div id="backtest-sekce" style="display:none; margin-top:1.6rem; padding-top:1.2rem; border-top:1px solid var(--panel-border);">
      <div class="eyebrow" style="margin-bottom:.4rem;">Historický backtest celého tiketu</div>
      <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
        Kdybys tuhle přesnou sadu skupin vsadil na KAŽDÝ tah v historii — kolikrát by najednou
        trefilo 0, 1, 2... skupin současně? (Přesně tenhle jev — dvě skupiny trefené v jednom
        tahu — stál za výhrou 200 000 Kč z dřívějška.)
      </p>
      <table>
        <thead><tr><th>Počet skupin trefeno najednou</th><th>Počet tahů v historii</th><th>Podíl</th></tr></thead>
        <tbody id="backtest-tbody"></tbody>
      </table>
      <p id="backtest-max" class="mono" style="font-size:.85rem; margin-top:.6rem;"></p>
    </div>

    <div id="zavislost-sekce" style="display:none; margin-top:1.6rem; padding-top:1.2rem; border-top:1px solid var(--panel-border);">
      <div class="eyebrow" style="margin-bottom:.4rem;">Závislost mezi skupinami (sdílená čísla)</div>
      <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
        Skupiny, které sdílí číslo, NEJSOU statisticky nezávislé — když padne sdílené číslo,
        zvýhodní to obě najednou. "Očekáváno" níže je spočítané SPRÁVNĚ (s ohledem na překryv,
        ne naivním násobením), takže p-hodnota testuje, jestli je společný výskyt výjimečný
        i po zohlednění téhle závislosti.
      </p>
      <table>
        <thead><tr><th>Skupina 1</th><th>Skupina 2</th><th>Sdílená čísla</th>
          <th>Pozorováno spolu</th><th>Očekáváno</th><th>p</th><th>p (BH)</th><th>stav</th></tr></thead>
        <tbody id="zavislost-tbody"></tbody>
      </table>
    </div>

    <div id="graf-sekce" style="display:none; margin-top:1.6rem; padding-top:1.2rem; border-top:1px solid var(--panel-border);">
      <div class="eyebrow" style="margin-bottom:.4rem;">Časový vývoj zásahů (kumulativně)</div>
      <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
        Kumulativní počet zásahů každé skupiny napříč historií (nejstarší tah vlevo, nejnovější
        vpravo). Ukazuje, jestli případný "přebytek" vznikl postupně za celou historii, nebo se
        nahustil do krátkého období.
      </p>
      <div id="graf-historie"></div>
    </div>
    <script>
    (function() {{
      const DRAWS_DATA = {draws_json_vlastni_skupiny};
      const TOTAL_DRAWS = {total_draws};

      // Aktivní historie použitá ve výpočtu - výchozí je vložená v reportu,
      // ale dá se nahradit nahraným data.json (viz nize).
      let aktivniDrawsData = DRAWS_DATA;
      let aktivniTotalDraws = TOTAL_DRAWS;
      let zdrojHistorieTxt = `vložená v reportu (${{TOTAL_DRAWS}} tahů)`;

      // Chronologická (nejstarší-první) verze - POUZE pro časový graf, kde
      // na pořadí záleží. DRAWS_DATA vložené v reportu je nejnovější-první
      // (proto reverse); nahraný data.json má history.draws už chronologicky.
      let aktivniDrawsDataChronologicky = DRAWS_DATA.slice().reverse();

      function logGamma(x) {{
        const g = 7;
        const c = [
          0.99999999999980993, 676.5203681218851, -1259.1392167224028,
          771.32342877765313, -176.61502916214059, 12.507343278686905,
          -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7
        ];
        if (x < 0.5) {{
          return Math.log(Math.PI / Math.sin(Math.PI * x)) - logGamma(1 - x);
        }}
        x -= 1;
        let a = c[0];
        const t = x + g + 0.5;
        for (let i = 1; i < g + 2; i++) a += c[i] / (x + i);
        return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
      }}

      function logPmfPoisson(k, lam) {{
        return -lam + k * Math.log(lam) - logGamma(k + 1);
      }}

      function poissonPHodnotaDvoustranna(pozorovano, ocekavano) {{
        if (!(ocekavano > 0)) return null;
        const logPPoz = logPmfPoisson(Math.round(pozorovano), ocekavano);
        let pCelkem = 0;
        const horniHranice = Math.floor(ocekavano * 8) + 100;
        for (let k = 0; k <= horniHranice; k++) {{
          const lp = logPmfPoisson(k, ocekavano);
          if (lp <= logPPoz + 1e-9) pCelkem += Math.exp(lp);
        }}
        return Math.min(pCelkem, 1.0);
      }}

      function kombinace(n, k) {{
        if (k < 0 || k > n) return 0;
        k = Math.min(k, n - k);
        let vysl = 1;
        for (let i = 0; i < k; i++) vysl = vysl * (n - i) / (i + 1);
        return vysl;
      }}

      function teoretickaPravdepodobnost(k) {{
        if (k < 1 || k > 6) return null;
        return kombinace(49 - k, 6 - k) / kombinace(49, 6);
      }}

      function benjaminiHochberg(polozky) {{
        const serazene = polozky.slice().sort((a, b) => a.p - b.p);
        const m = serazene.length;
        let minTakDaleko = 1.0;
        const upravene = new Array(m);
        for (let i = m - 1; i >= 0; i--) {{
          const rank = i + 1;
          const adj = Math.min(minTakDaleko, serazene[i].p * m / rank);
          upravene[i] = adj;
          minTakDaleko = adj;
        }}
        const vysl = {{}};
        serazene.forEach((v, i) => {{ vysl[v.jmeno] = {{ p: v.p, pUpravena: upravene[i], vyznamne: upravene[i] < 0.05 }}; }});
        return vysl;
      }}

      const TYP_PODLE_VELIKOSTI = {{1:'sólo', 2:'dvojice', 3:'trojice', 4:'čtveřice', 5:'pětice'}};

      function parsujSkupiny(text) {{
        const radky = text.split('\\n').map(r => r.trim()).filter(r => r.length > 0);
        const skupiny = {{}};
        const poradi = [];
        let aktualni = null;
        let autoPocitadlo = 0;
        for (const radek of radky) {{
          const jedinaHodnota = parseInt(radek, 10);
          const jeJedinoCislo = /^\\d{{1,2}}$/.test(radek) && jedinaHodnota >= 1 && jedinaHodnota <= 49;
          if (jeJedinoCislo && aktualni !== null) {{
            skupiny[aktualni].push(jedinaHodnota);
            continue;
          }}
          const tokeny = radek.split(/[,;\\s]+/).filter(Boolean);
          const jeViceCisel = tokeny.length > 1 && tokeny.every(t => /^\\d{{1,2}}$/.test(t) && +t >= 1 && +t <= 49);
          if (jeViceCisel) {{
            autoPocitadlo++;
            aktualni = 'skupina ' + autoPocitadlo;
            skupiny[aktualni] = tokeny.map(Number);
            poradi.push(aktualni);
          }} else if (jeJedinoCislo) {{
            // osamocené číslo bez předchozí skupiny -> založ novou
            autoPocitadlo++;
            aktualni = 'skupina ' + autoPocitadlo;
            skupiny[aktualni] = [jedinaHodnota];
            poradi.push(aktualni);
          }} else {{
            aktualni = radek;
            if (!(aktualni in skupiny)) {{
              skupiny[aktualni] = [];
              poradi.push(aktualni);
            }}
          }}
        }}
        const vysledek = {{}};
        for (const jmeno of poradi) {{
          if (skupiny[jmeno].length > 0 && skupiny[jmeno].length <= 5) vysledek[jmeno] = skupiny[jmeno];
        }}
        return vysledek;
      }}

      function analyzujSkupiny(skupinyObj, drawsData, totalDraws) {{
        const vysledky = [];
        for (const jmeno of Object.keys(skupinyObj)) {{
          const cisla = skupinyObj[jmeno];
          const k = cisla.length;
          const mnozina = cisla;
          let hitCount = 0;
          for (const tah of drawsData) {{
            let vsechnyObsazeny = true;
            for (const c of mnozina) {{
              if (!tah.includes(c)) {{ vsechnyObsazeny = false; break; }}
            }}
            if (vsechnyObsazeny) hitCount++;
          }}
          const pTeor = teoretickaPravdepodobnost(k);
          const ocekavano = pTeor !== null ? totalDraws * pTeor : null;
          const pHodnota = ocekavano !== null ? poissonPHodnotaDvoustranna(hitCount, ocekavano) : null;
          vysledky.push({{
            jmeno, cisla: cisla.slice().sort((a, b) => a - b), typ: TYP_PODLE_VELIKOSTI[k] || (k + '-tice'),
            pozorovano: hitCount, ocekavano, p: pHodnota,
          }});
        }}
        const proBH = vysledky.filter(v => v.p !== null).map(v => ({{ jmeno: v.jmeno, p: v.p }}));
        const bhVysledky = benjaminiHochberg(proBH);
        for (const v of vysledky) {{
          const r = bhVysledky[v.jmeno];
          v.pUpravene = r ? r.pUpravena : null;
          v.vyznamne = r ? r.vyznamne : false;
        }}
        vysledky.sort((a, b) => (a.pUpravene ?? 2) - (b.pUpravene ?? 2));
        return vysledky;
      }}

{_ROZDELENI_JS_BLOK}
      function vykresliVysledky(vysledky, celkemTahu, pocetDoplnenych) {{
        const tbody = document.getElementById('vlastni-skupiny-tbody');
        const badge = document.getElementById('vlastni-skupiny-badge');
        tbody.innerHTML = vysledky.map(function(v) {{
          const cislaTxt = v.cisla.map(c => String(c).padStart(2, '0')).join(', ');
          const pTxt = v.p !== null ? v.p.toFixed(4) : '—';
          const pBhTxt = v.pUpravene !== null ? v.pUpravene.toFixed(4) : '—';
          const ocekTxt = v.ocekavano !== null ? v.ocekavano.toFixed(1) + '×' : '—';
          const stavTxt = v.vyznamne ? '<span class="stav-ano">významné</span>' : '<span class="stav-ne">–</span>';
          return '<tr><td class="mono-num">' + v.jmeno + '</td><td class="mono-num">' + cislaTxt +
                 '</td><td>' + v.typ + '</td><td class="mono-num">' + v.pozorovano + '×</td><td class="mono-num">' +
                 ocekTxt + '</td><td class="mono-num">' + pTxt + '</td><td class="mono-num">' + pBhTxt +
                 '</td><td>' + stavTxt + '</td></tr>';
        }}).join('');
        const pocetVyznamnych = vysledky.filter(v => v.vyznamne).length;
        const doplnekTxt = pocetDoplnenych > 0 ? ` (vč. ${{pocetDoplnenych}} doplněných tahů, celkem ${{celkemTahu}})` : '';
        if (vysledky.length === 0) {{
          badge.className = 'badge badge--good';
          badge.textContent = 'žádné platné skupiny nerozpoznány';
        }} else if (pocetVyznamnych > 0) {{
          badge.className = 'badge badge--warn';
          badge.textContent = pocetVyznamnych + ' významných po BH korekci' + doplnekTxt;
        }} else {{
          badge.className = 'badge badge--good';
          badge.textContent = 'vše v normě (' + vysledky.length + ' skupin)' + doplnekTxt;
        }}
      }}

      // -- 5) EV / house edge kalkulačka --
      const LS_KLIC_EV_HODNOTY = 'maxa_ev_vyherni_tabulka';
      let evVstupyHodnoty = {{}};  // typ -> {{cena, vyhra}}

      function nactiEvHodnotyZPameti() {{
        try {{
          const ulozeno = localStorage.getItem(LS_KLIC_EV_HODNOTY);
          if (ulozeno) evVstupyHodnoty = JSON.parse(ulozeno);
        }} catch (e) {{ /* nevadi */ }}
      }}

      function ulozEvHodnotyDoPameti() {{
        try {{
          localStorage.setItem(LS_KLIC_EV_HODNOTY, JSON.stringify(evVstupyHodnoty));
        }} catch (e) {{ /* file:// nebo soukromy rezim to muze blokovat, v poradku */ }}
      }}

      function vykresliEvVstupy(skupinyObj) {{
        const typy = Array.from(new Set(Object.keys(skupinyObj).map(j => TYP_PODLE_VELIKOSTI[skupinyObj[j].length] || (skupinyObj[j].length + '-tice'))));
        const kontejner = document.getElementById('ev-vstupy');
        kontejner.innerHTML = typy.map(function(typ) {{
          const h = evVstupyHodnoty[typ] || {{ cena: '', vyhra: '' }};
          return `<div style="display:inline-flex; align-items:center; gap:.4rem; margin:.3rem 1rem .3rem 0;">
            <span style="color:var(--text-dim); font-size:.85rem; min-width:70px; display:inline-block;">${{typ}}:</span>
            <input type="number" min="0" step="0.01" class="ev-cena" data-typ="${{typ}}" placeholder="cena Kč"
              value="${{h.cena}}" style="width:90px; background:var(--panel); color:var(--text);
              border:1px solid var(--panel-border); border-radius:6px; padding:.3rem .5rem; font-size:.85rem;">
            <span style="color:var(--text-dim); font-size:.8rem;">→ výhra</span>
            <input type="number" min="0" step="1" class="ev-vyhra" data-typ="${{typ}}" placeholder="výhra Kč"
              value="${{h.vyhra}}" style="width:100px; background:var(--panel); color:var(--text);
              border:1px solid var(--panel-border); border-radius:6px; padding:.3rem .5rem; font-size:.85rem;">
          </div>`;
        }}).join('');

        kontejner.querySelectorAll('.ev-cena, .ev-vyhra').forEach(function(input) {{
          input.addEventListener('input', function() {{
            const typ = input.dataset.typ;
            if (!evVstupyHodnoty[typ]) evVstupyHodnoty[typ] = {{ cena: '', vyhra: '' }};
            if (input.classList.contains('ev-cena')) evVstupyHodnoty[typ].cena = input.value;
            else evVstupyHodnoty[typ].vyhra = input.value;
            ulozEvHodnotyDoPameti();
            prepocitejEV(posledniSkupinyProEV);
          }});
        }});
      }}

      let posledniSkupinyProEV = {{}};

      function prepocitejEV(skupinyObj) {{
        posledniSkupinyProEV = skupinyObj;
        const jmena = Object.keys(skupinyObj);
        const evSekce = document.getElementById('ev-sekce');
        if (jmena.length === 0) {{
          evSekce.style.display = 'none';
          return;
        }}
        evSekce.style.display = 'block';

        const tbody = document.getElementById('ev-tbody');
        let soucetCena = 0, soucetEV = 0, madataVse = true;
        const radky = jmena.map(function(jmeno) {{
          const cisla = skupinyObj[jmeno];
          const k = cisla.length;
          const typ = TYP_PODLE_VELIKOSTI[k] || (k + '-tice');
          const p = teoretickaPravdepodobnost(k);
          const h = evVstupyHodnoty[typ] || {{}};
          const cena = parseFloat(h.cena);
          const vyhra = parseFloat(h.vyhra);
          const maData = !isNaN(cena) && !isNaN(vyhra) && cena > 0;
          let evTxt = '—', navratnostTxt = '—';
          if (maData) {{
            const ev = p * vyhra - cena;
            const navratnost = (p * vyhra / cena) * 100;
            soucetCena += cena;
            soucetEV += ev;
            evTxt = (ev >= 0 ? '+' : '') + ev.toFixed(2) + ' Kč';
            navratnostTxt = navratnost.toFixed(1) + ' %';
          }} else {{
            madataVse = false;
          }}
          return '<tr><td class="mono-num">' + jmeno + '</td><td>' + typ + '</td><td class="mono-num">' +
                 (p * 100).toFixed(4) + ' %</td><td class="mono-num">' + (isNaN(cena) ? '—' : cena) +
                 '</td><td class="mono-num">' + (isNaN(vyhra) ? '—' : vyhra) + '</td><td class="mono-num">' +
                 evTxt + '</td><td class="mono-num">' + navratnostTxt + '</td></tr>';
        }});
        tbody.innerHTML = radky.join('');

        const souhrnEl = document.getElementById('ev-souhrn');
        if (soucetCena > 0) {{
          const celkovaNavratnost = (soucetCena + soucetEV) / soucetCena * 100;
          souhrnEl.textContent = `Celkem: cena ${{soucetCena.toFixed(2)}} Kč · očekávaná hodnota ` +
            `${{soucetEV >= 0 ? '+' : ''}}${{soucetEV.toFixed(2)}} Kč · návratnost ${{celkovaNavratnost.toFixed(1)}} % ` +
            (madataVse ? '' : '(pozn.: ne u všech skupin je vyplněná cena/výhra)');
        }} else {{
          souhrnEl.textContent = 'Vyplň cenu a výhru aspoň u jednoho typu skupiny výše.';
        }}
      }}

      // -- nahrání aktualizovaného data.json (nahrazuje celou historii) --
      function extrahujTahyZJson(obj) {{
        let draws = null;
        if (obj && obj.history && Array.isArray(obj.history.draws)) {{
          draws = obj.history.draws;
        }} else if (obj && Array.isArray(obj.draws)) {{
          draws = obj.draws;
        }}
        if (!draws) return null;
        const platne = draws.every(d => Array.isArray(d) && d.length === 6
          && d.every(n => Number.isInteger(n) && n >= 1 && n <= 49));
        if (!platne) return null;
        return draws;
      }}

      document.getElementById('json-nahrat').addEventListener('click', function() {{
        document.getElementById('json-soubor').click();
      }});

      document.getElementById('json-soubor').addEventListener('change', function(e) {{
        const soubor = e.target.files[0];
        if (!soubor) return;
        const chybaEl = document.getElementById('json-chyba');
        const stavEl = document.getElementById('json-stav');
        chybaEl.style.display = 'none';
        const reader = new FileReader();
        reader.onload = function(ev) {{
          let obj;
          try {{
            obj = JSON.parse(ev.target.result);
          }} catch (err) {{
            chybaEl.textContent = 'Soubor se nepodařilo přečíst jako JSON: ' + err.message;
            chybaEl.style.display = 'block';
            return;
          }}
          const tahy = extrahujTahyZJson(obj);
          if (!tahy) {{
            chybaEl.textContent = 'V souboru jsem nenašel platné pole "history.draws" ani "draws" (šestice čísel 1–49). Zkontroluj, že jde o data.json nebo maxa_full_chronological.json ze scraperu.';
            chybaEl.style.display = 'block';
            return;
          }}
          aktivniDrawsData = tahy;
          aktivniTotalDraws = tahy.length;
          // history.draws je uz chronologicky (nejstarsi-prvni) - staci kopie
          aktivniDrawsDataChronologicky = tahy.slice();
          zdrojHistorieTxt = `nahráno ze souboru "${{soubor.name}}" (${{tahy.length}} tahů)`;
          stavEl.textContent = `✓ ${{zdrojHistorieTxt}}`;
          // pokud uz jsou vyplnene skupiny, rovnou prepocitej
          if (document.getElementById('vlastni-skupiny-vstup').value.trim().length > 0) {{
            document.getElementById('vlastni-skupiny-spocitat').click();
          }}
        }};
        reader.readAsText(soubor);
        e.target.value = '';
      }});


      const LS_KLIC_NOVE_TAHY = 'maxa_nove_tahy_doplnek';

      function parsujNoveTahy(text) {{
        const radky = text.split('\\n').map(r => r.trim()).filter(r => r.length > 0);
        const tahy = [];
        const chybne = [];
        for (const radek of radky) {{
          const tokeny = radek.split(/[,;\\s]+/).filter(Boolean);
          const cisla = tokeny.map(t => parseInt(t, 10));
          const platna = cisla.length === 6
            && cisla.every(n => Number.isInteger(n) && n >= 1 && n <= 49)
            && new Set(cisla).size === 6;
          if (platna) {{
            tahy.push(cisla);
          }} else {{
            chybne.push(radek);
          }}
        }}
        return {{ tahy, chybne }};
      }}

      function ulozNoveTahyDoPaměti() {{
        try {{
          localStorage.setItem(LS_KLIC_NOVE_TAHY, document.getElementById('nove-tahy-vstup').value);
        }} catch (e) {{ /* file:// nebo soukromý režim to může blokovat - v pořádku, jen se neuloží */ }}
      }}

      function nactiNoveTahyZPaměti() {{
        try {{
          const ulozeno = localStorage.getItem(LS_KLIC_NOVE_TAHY);
          if (ulozeno) document.getElementById('nove-tahy-vstup').value = ulozeno;
        }} catch (e) {{ /* nevadi */ }}
      }}

      function aktualizujPocetNovychTahu() {{
        const text = document.getElementById('nove-tahy-vstup').value;
        const {{ tahy, chybne }} = parsujNoveTahy(text);
        const pocetEl = document.getElementById('nove-tahy-pocet');
        const chybaEl = document.getElementById('nove-tahy-chyba');
        pocetEl.textContent = tahy.length > 0 ? `rozpoznáno ${{tahy.length}} nových tahů` : '';
        if (chybne.length > 0) {{
          chybaEl.textContent = `nerozpoznáno ${{chybne.length}} řádků (potřeba přesně 6 různých čísel 1–49 na řádek): ` + chybne.slice(0, 3).join(' | ');
          chybaEl.style.display = 'block';
        }} else {{
          chybaEl.style.display = 'none';
        }}
        return tahy;
      }}

      nactiNoveTahyZPaměti();
      aktualizujPocetNovychTahu();
      nactiEvHodnotyZPameti();

      document.getElementById('nove-tahy-vstup').addEventListener('input', function() {{
        ulozNoveTahyDoPaměti();
        aktualizujPocetNovychTahu();
      }});

      document.getElementById('nove-tahy-smazat').addEventListener('click', function() {{
        document.getElementById('nove-tahy-vstup').value = '';
        ulozNoveTahyDoPaměti();
        aktualizujPocetNovychTahu();
      }});

      document.getElementById('nove-tahy-ulozit').addEventListener('click', function() {{
        const obsah = document.getElementById('nove-tahy-vstup').value;
        const blob = new Blob([obsah], {{ type: 'text/plain;charset=utf-8' }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'maxa_nove_tahy.txt';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }});

      document.getElementById('nove-tahy-nacist').addEventListener('click', function() {{
        document.getElementById('nove-tahy-soubor').click();
      }});

      document.getElementById('nove-tahy-soubor').addEventListener('change', function(e) {{
        const soubor = e.target.files[0];
        if (!soubor) return;
        const reader = new FileReader();
        reader.onload = function(ev) {{
          document.getElementById('nove-tahy-vstup').value = ev.target.result;
          ulozNoveTahyDoPaměti();
          aktualizujPocetNovychTahu();
        }};
        reader.readAsText(soubor);
        e.target.value = '';
      }});

      // -- 1) Historický backtest celého tiketu: kolik skupin trefilo najednou --
      function spocitejBacktestTiketu(skupinyObj, drawsData) {{
        const jmena = Object.keys(skupinyObj);
        const histogram = {{}};
        let maxNaraz = 0;
        for (const tah of drawsData) {{
          let pocet = 0;
          for (const jmeno of jmena) {{
            if (skupinyObj[jmeno].every(c => tah.includes(c))) pocet++;
          }}
          histogram[pocet] = (histogram[pocet] || 0) + 1;
          if (pocet > maxNaraz) maxNaraz = pocet;
        }}
        return {{ histogram, maxNaraz, celkemTahu: drawsData.length }};
      }}

      // -- 2) Závislost mezi skupinami se sdílenými čísly --
      function spocitejZavislostSkupin(skupinyObj, drawsData, totalDraws) {{
        const jmena = Object.keys(skupinyObj);
        if (jmena.length < 2) return [];
        const hitIndexy = {{}};
        for (const j of jmena) hitIndexy[j] = new Set();
        drawsData.forEach(function(tah, idx) {{
          for (const j of jmena) {{
            if (skupinyObj[j].every(c => tah.includes(c))) hitIndexy[j].add(idx);
          }}
        }});
        const vysledky = [];
        for (let i = 0; i < jmena.length; i++) {{
          for (let k = i + 1; k < jmena.length; k++) {{
            const j1 = jmena[i], j2 = jmena[k];
            const c1 = skupinyObj[j1], c2 = skupinyObj[j2];
            const sdilena = c1.filter(c => c2.includes(c));
            const unie = Array.from(new Set(c1.concat(c2)));
            let ocekavano, pHodnota;
            if (unie.length <= 6) {{
              ocekavano = totalDraws * teoretickaPravdepodobnost(unie.length);
            }} else {{
              ocekavano = 0;
            }}
            let spolecne = 0;
            for (const idx of hitIndexy[j1]) if (hitIndexy[j2].has(idx)) spolecne++;
            if (ocekavano > 0) {{
              pHodnota = poissonPHodnotaDvoustranna(spolecne, ocekavano);
            }} else {{
              pHodnota = spolecne > 0 ? 0 : 1;
            }}
            vysledky.push({{ j1, j2, sdilena, spolecne, ocekavano, p: pHodnota }});
          }}
        }}
        const proBH = vysledky.map(v => ({{ jmeno: v.j1 + '|' + v.j2, p: v.p }}));
        const bh = benjaminiHochberg(proBH);
        for (const v of vysledky) {{
          const r = bh[v.j1 + '|' + v.j2];
          v.pUpravene = r ? r.pUpravena : null;
          v.vyznamne = r ? r.vyznamne : false;
        }}
        vysledky.sort((a, b) => (a.pUpravene ?? 2) - (b.pUpravene ?? 2));
        return vysledky;
      }}

      // -- 4) Časový vývoj (kumulativní) zásahů, vykresleno jako inline SVG --
      function vykresliGrafHistorie(skupinyObj, drawsChronologicky) {{
        const jmena = Object.keys(skupinyObj);
        const kontejner = document.getElementById('graf-historie');
        if (jmena.length === 0 || drawsChronologicky.length === 0) {{
          kontejner.innerHTML = '';
          return;
        }}
        const barvy = ['#e0785a', '#5ac8e0', '#8ae05a', '#e0c15a', '#b05ae0', '#5a75e0', '#e05a9d', '#5ae0b0', '#e0a05a', '#9de05a', '#e05a5a', '#5ae0d8'];
        const sirka = 780, vyska = 260, okrajL = 40, okrajB = 22, okrajT = 12, okrajP = 8;
        const plotSirka = sirka - okrajL - okrajP;
        const plotVyska = vyska - okrajT - okrajB;
        const n = drawsChronologicky.length;
        const pocetBodu = Math.min(150, n);
        const krok = Math.max(1, Math.floor(n / pocetBodu));

        let maxY = 0;
        const serie = {{}};
        for (const jmeno of jmena) {{
          const cisla = skupinyObj[jmeno];
          let kum = 0;
          const body = [];
          for (let idx = 0; idx < n; idx++) {{
            if (cisla.every(c => drawsChronologicky[idx].includes(c))) kum++;
            if (idx % krok === 0 || idx === n - 1) body.push([idx, kum]);
          }}
          serie[jmeno] = body;
          if (kum > maxY) maxY = kum;
        }}
        maxY = Math.max(maxY, 1);

        function xPx(idx) {{ return okrajL + (idx / Math.max(n - 1, 1)) * plotSirka; }}
        function yPx(hodnota) {{ return okrajT + plotVyska - (hodnota / maxY) * plotVyska; }}

        let svg = `<svg viewBox="0 0 ${{sirka}} ${{vyska}}" style="width:100%; height:auto;">`;
        svg += `<line x1="${{okrajL}}" y1="${{okrajT}}" x2="${{okrajL}}" y2="${{vyska - okrajB}}" stroke="var(--panel-border)" stroke-width="1"/>`;
        svg += `<line x1="${{okrajL}}" y1="${{vyska - okrajB}}" x2="${{sirka - okrajP}}" y2="${{vyska - okrajB}}" stroke="var(--panel-border)" stroke-width="1"/>`;
        svg += `<text x="${{okrajL - 6}}" y="${{vyska - okrajB + 4}}" text-anchor="end" font-size="9" fill="var(--text-dim)">0</text>`;
        svg += `<text x="${{okrajL - 6}}" y="${{okrajT + 8}}" text-anchor="end" font-size="9" fill="var(--text-dim)">${{maxY}}</text>`;
        svg += `<text x="${{okrajL}}" y="${{vyska - 4}}" font-size="9" fill="var(--text-dim)">nejstarší tah</text>`;
        svg += `<text x="${{sirka - okrajP}}" y="${{vyska - 4}}" text-anchor="end" font-size="9" fill="var(--text-dim)">nejnovější tah</text>`;

        jmena.forEach(function(jmeno, i) {{
          const barva = barvy[i % barvy.length];
          const body = serie[jmeno];
          const cesta = body.map((b, bi) => (bi === 0 ? 'M' : 'L') + xPx(b[0]).toFixed(1) + ',' + yPx(b[1]).toFixed(1)).join(' ');
          svg += `<path d="${{cesta}}" fill="none" stroke="${{barva}}" stroke-width="1.6"/>`;
        }});
        svg += `</svg>`;

        const legenda = jmena.map(function(jmeno, i) {{
          const barva = barvy[i % barvy.length];
          return `<span style="display:inline-flex; align-items:center; gap:.3rem; margin-right:.9rem; margin-top:.3rem; font-size:.8rem; color:var(--text-dim);">
            <span style="width:10px; height:10px; background:${{barva}}; border-radius:2px; display:inline-block;"></span>${{jmeno}}</span>`;
        }}).join('');

        kontejner.innerHTML = svg + '<div style="display:flex; flex-wrap:wrap;">' + legenda + '</div>';
      }}

      document.getElementById('vlastni-skupiny-spocitat').addEventListener('click', function() {{
        const chybaEl = document.getElementById('vlastni-skupiny-chyba');
        chybaEl.style.display = 'none';
        const text = document.getElementById('vlastni-skupiny-vstup').value;
        const skupiny = parsujSkupiny(text);
        if (Object.keys(skupiny).length === 0) {{
          chybaEl.textContent = 'Nerozpoznal jsem žádnou platnou skupinu (1–5 čísel v rozsahu 1–49). Zkontroluj formát.';
          chybaEl.style.display = 'block';
          document.getElementById('vlastni-skupiny-tbody').innerHTML = '';
          return;
        }}
        const noveTahy = aktualizujPocetNovychTahu();
        const kombinovanaData = aktivniDrawsData.concat(noveTahy);
        const kombinovanyTotal = aktivniTotalDraws + noveTahy.length;
        const kombinovanaDataChronologicky = aktivniDrawsDataChronologicky.concat(noveTahy);
        const vysledky = analyzujSkupiny(skupiny, kombinovanaData, kombinovanyTotal);
        vykresliVysledky(vysledky, kombinovanyTotal, noveTahy.length);

        // 5) EV / house edge kalkulačka
        vykresliEvVstupy(skupiny);
        prepocitejEV(skupiny);

        // 1) backtest celého tiketu
        const backtest = spocitejBacktestTiketu(skupiny, kombinovanaData);
        const backtestTbody = document.getElementById('backtest-tbody');
        const pocty = Object.keys(backtest.histogram).map(Number).sort((a, b) => a - b);
        backtestTbody.innerHTML = pocty.map(function(pocet) {{
          const n = backtest.histogram[pocet];
          const podil = (100 * n / backtest.celkemTahu).toFixed(3);
          return '<tr><td class="mono-num">' + pocet + '</td><td class="mono-num">' + n +
                 '</td><td class="mono-num">' + podil + ' %</td></tr>';
        }}).join('');
        document.getElementById('backtest-max').textContent =
          `Nejvíc skupin trefeno najednou v jednom tahu: ${{backtest.maxNaraz}} (z ${{Object.keys(skupiny).length}} zadaných)`;
        document.getElementById('backtest-sekce').style.display = Object.keys(skupiny).length >= 1 ? 'block' : 'none';

        // 2) závislost mezi skupinami se sdílenými čísly
        const zavislost = spocitejZavislostSkupin(skupiny, kombinovanaData, kombinovanyTotal);
        const zavTbody = document.getElementById('zavislost-tbody');
        zavTbody.innerHTML = zavislost.map(function(v) {{
          const sdilenaTxt = v.sdilena.length > 0 ? v.sdilena.map(c => String(c).padStart(2, '0')).join(', ') : '—';
          const stavTxt = v.vyznamne ? '<span class="stav-ano">významné</span>' : '<span class="stav-ne">–</span>';
          return '<tr><td class="mono-num">' + v.j1 + '</td><td class="mono-num">' + v.j2 + '</td><td class="mono-num">' +
                 sdilenaTxt + '</td><td class="mono-num">' + v.spolecne + '×</td><td class="mono-num">' +
                 v.ocekavano.toFixed(2) + '×</td><td class="mono-num">' + v.p.toFixed(4) + '</td><td class="mono-num">' +
                 v.pUpravene.toFixed(4) + '</td><td>' + stavTxt + '</td></tr>';
        }}).join('');
        document.getElementById('zavislost-sekce').style.display = zavislost.length > 0 ? 'block' : 'none';

        // 4) časový graf kumulativních zásahů
        vykresliGrafHistorie(skupiny, kombinovanaDataChronologicky);
        document.getElementById('graf-sekce').style.display = Object.keys(skupiny).length > 0 ? 'block' : 'none';
      }});

      // pokud je pole předvyplněné (z VLASTNI_SKUPINY ve skriptu), spočítej rovnou při načtení
      if (document.getElementById('vlastni-skupiny-vstup').value.trim().length > 0) {{
        document.getElementById('vlastni-skupiny-spocitat').click();
      }}
    }})();
    </script>
  </section>

  <section class="card">
    <h2>Turnaj strategií (walk-forward zpětný test)
      <span class="badge {bt_badge_trida}">{bt_badge_text}</span>
    </h2>
    <p class="mono" style="font-size:.9rem; margin:.2rem 0 .6rem;">{bt_pocet_bodu_txt}</p>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Šest konkurenčních strategií porovnaných NA STEJNÝCH kontrolních bodech historie —
      v každém bodě se počítá jen z dat do té chvíle (žádný únik z budoucnosti). "Kitchen
      sink" je kombinovaný model — pořadový součet frekvence, gapu a síly Markov přechodu
      z předchozího tahu, bez ladění vah (aby se předešlo přeučení na historii).
    </p>
    <table>
      <thead><tr><th>Strategie</th><th>Průměrná shoda / tah</th></tr></thead>
      <tbody>{radky_turnaje}</tbody>
    </table>

    <div class="vysledek-nadpis" style="margin-top:1.2rem;">Párová srovnání (před korekcí)</div>
    <table>
      <thead><tr><th>Dvojice</th><th>z</th><th>p</th></tr></thead>
      <tbody>{radky_parove}</tbody>
    </table>

    <div class="split" style="margin-top:1.2rem;">
      <div>
        <div class="vysledek-nadpis">Čistě hot — konkrétní čísla</div>
        <table>
          <thead><tr><th>Pořadí</th><th>Číslo</th><th>Výskytů</th></tr></thead>
          <tbody>{radky_hot}</tbody>
        </table>
      </div>
      <div>
        <div class="vysledek-nadpis">Čistě cold — konkrétní čísla (opak)</div>
        <table>
          <thead><tr><th>Pořadí</th><th>Číslo</th><th>Gap</th></tr></thead>
          <tbody>{radky_cold}</tbody>
        </table>
      </div>
    </div>

    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">{turnaj_zaver}</p>
  </section>

  <section class="card">
    <h2>Korekce mnohonásobného testování (Benjamini-Hochberg)</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      V reportu proběhla řada nezávislých statistických testů. Čím víc testů, tím vyšší
      šance, že něco „vyjde významně" čistě náhodou — tahle korekce to zohledňuje a říká,
      co zůstává významné i po zohlednění počtu testů.
    </p>
    <table>
      <thead><tr><th>Test</th><th>p (před korekcí)</th><th>upravená p</th><th>stav</th></tr></thead>
      <tbody>{radky_bh}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">
      Významných testů před korekcí: {pocet_vyznamnych_pred} · po korekci: {pocet_vyznamnych_po}
    </p>
  </section>

  <section class="card">
    <h2>Delta systém</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Rozdíly mezi sousedními čísly v seřazené skupině (první delta = vzdálenost od 0).
    </p>
    <table>
      <tbody>
        <tr><td>Osmička (celá historie)</td><td class="mono-num">{delty_osmicka_txt}</td></tr>
        <tr><td>Finální desítka</td><td class="mono-num">{delty_desitka_txt}</td></tr>
        <tr><td>Průměr napříč historií (poz. 1.–6.)</td><td class="mono-num">{prumerne_delty_txt}</td></tr>
        <tr><td>Teoretické očekávání (čistá náhoda)</td><td class="mono-num">{teoreticka_delta_txt}</td></tr>
      </tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">
      Teoretická hodnota (49+1)/(6+1) = 50/7 ≈ 7,14 platí pro čistě náhodný výběr 6 čísel
      z 49 — je to přesný kombinatorický výsledek, ne odhad. Pozorovaný průměr je jí velmi
      blízko, což znamená, že delty v historii neobsahují žádný odklon od náhody — a tedy
      ani žádný signál, ze kterého by šlo predikovat trojici/dvojici/sólo.
    </p>
  </section>

  <section class="card">
    <h2>Konvergence delta systému podle velikosti vzorku</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Stejný výpočet jako "Průměr napříč historií" výše, jen pro postupně rostoucí počet
      posledních tahů — ukazuje, jestli se průměr s přibývajícími daty usazuje k teoretické
      hodnotě (50/7 ≈ 7,14), jak by měl u fér loterie podle zákona velkých čísel.
    </p>
    <p style="color:var(--text-dim); font-size:.8rem; margin:0 0 .8rem; font-style:italic;">
      Pozor, není to totéž co osmička/desítka výše: tahle "čísla" jsou syntetická (kumulativní
      součet PRŮMĚRNÝCH delt ze VŠECH skutečných 6-číselných tahů), ne konkrétní skupina
      vybraná podle frekvence párů/trojic. Proto mají vždy 6 pozic, ne 8 nebo 10.
    </p>
    <table>
      <thead><tr><th>Velikost vzorku</th><th>Delty (poz. 1.–6.)</th><th>Průměrná odchylka od teorie</th></tr></thead>
      <tbody>{radky_konvergence}</tbody>
    </table>
    <p style="color:var(--text-dim); font-size:.85rem; margin-top:.8rem;">
      Odchylka by měla s rostoucím N klesat (přibližně úměrně 1/√N) — pokud místo toho
      zůstává vysoká nebo roste i u velkých vzorků, stálo by za to se na to podívat blíž.
    </p>
  </section>

  <section class="card">
    <h2>Vyvažování podle sumy/parity — teoretický rámec</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0;">
      Teoretický součet 6 čísel z 49: průměr {prumer_souctu:.1f}, směr. odchylka {smerodatna_souctu:.1f}
      (typický rozsah cca {prumer_souctu - smerodatna_souctu:.0f}–{prumer_souctu + smerodatna_souctu:.0f}).
      Tiket označujeme jako „vyvážený", pokud padne do tohoto rozsahu a má běžný poměr sudá/lichá.
    </p>
  </section>

  <section class="card">
    <h2>Pravděpodobnost výhry (přesná kombinatorika)
      <span class="badge {ev_badge_trida}">{ev_badge_text}</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Přesný matematický výsledek — platí pro loterii 6 ze 49 univerzálně, nezávisí na
      žádných datech ani historii. Sloupec "Výhra" je prázdný, dokud nedoplníš
      <code>VYHRY_PODLE_POCTU_TREFENYCH</code> na začátku skriptu podle skutečné varianty Maxy.
    </p>
    <table>
      <thead><tr><th>Trefeno</th><th>Pravděpodobnost</th><th>Šance</th><th>Výhra</th></tr></thead>
      <tbody>{radky_pravdepodobnost}</tbody>
    </table>
    <div class="vysledek-nadpis" style="margin-top:1.2rem;">Očekávaná hodnota (EV) sázky</div>
    <p class="mono" style="font-size:.9rem; margin:.3rem 0 .6rem;">{ev_radek}</p>
    <p style="color:var(--text-dim); font-size:.85rem;">{ev_zaver}</p>
  </section>

  <section class="card">
    <h2>Plné kolo z osmičky {sorted(e_all)}</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      {len(tikety_plne_kolo)} tiketů · garance 6/6, pokud padne všech 8 vybraných čísel ·
      vyvážených {pocet_vyvazenych_plne}/{len(tikety_plne_kolo)}
    </p>
    {_vykresli_strukturu(e_all, t_all, p_all, s_all)}
  </section>

  <section class="card">
    <h2>Zkrácené kolo z desítky {sorted(super_desitka)}</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      {len(tikety_zkracene)} tiketů · garance min. 4/6, pokud padnou 4 z těchto 10 čísel ·
      vyvážených {pocet_vyvazenych_zkr}/{len(tikety_zkracene)}
    </p>
    {_vykresli_strukturu(super_desitka, super_triplet, super_pairs, super_solo)}
  </section>

  {_BLOCK_MARKER}

  <section class="card">
    <h2>Postupné zúžení finální desítky</h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin-bottom:1rem;">
      Podmnožiny finální desítky {sorted(super_desitka)} v pořadí priority, v jakém byla
      čísla vybírána: nejdřív trojice (nejsilnější společný výskyt), pak páry (v pořadí
      síly), pak sólo (nejslabší/nejspekulativnější signál). Při zmenšování se vždy
      odebírá nejméně jisté číslo jako první.
    </p>
    {radky_podmnozin}
    {_legenda_html()}
  </section>

  <footer class="disclaimer">
    Poznámka: u férové loterie je každé losování nezávislé — historická frekvence čísel sama
    o sobě nic nepredikuje o příštím tahu. Tento report slouží jako nástroj pro redukci počtu
    kombinací, ne jako predikce výsledku.
  </footer>

</div>
</body>
</html>
"""

    html_obsah = _pridej_navigaci(html_obsah)
    with open(html_path, "w", encoding="utf-8") as html_file:
        html_file.write(html_obsah)
    print("[ÚSPĚCH] Soubor maxa_report.html byl úspěšně zapsán do složky (s obsahem a navigací).")

    analyza_ok = True

except Exception as e:
    print("\n" + " !!! DETEKOVÁNA KRITICKÁ CHYBA PROGRAMU !!! ".center(60, "!"))
    print(f"Chyba: {e}")
    print("-" * 60)
    traceback.print_exc()
    print("!" * 60)

print("\n" + "=" * 60)

import ast, base64, glob, os

slozka = os.path.dirname(os.path.abspath(__file__))
modul = os.path.join(slozka, "pokrocile_analyzy_modul.py")

zalohy = sorted(glob.glob(modul + ".bak*"), key=os.path.getmtime)
zdroj = None
for z in reversed(zalohy):
    with open(z, "r", encoding="utf-8-sig") as f:
        obs = f.read()
    if "Finanční backtest" in obs and "to-cisla" in obs and "Korelační matice" in obs:
        zdroj = z
        break

if not zdroj:
    print("CHYBA: Nenalezena uplna zaloha.")
    raise SystemExit(1)

print("Nacitam uplny zaklad ze souboru:", os.path.basename(zdroj))
with open(zdroj, "r", encoding="utf-8-sig") as f:
    txt = f.read()

radky = txt.splitlines(keepends=True)
idx_ret = max(i for i, r in enumerate(radky) if r.startswith("    return "))

casti_ret = radky[idx_ret].strip().split(" + ")
unikatni = []
for c in casti_ret:
    if c not in unikatni and c != "html_karta_predikce_ov":
        unikatni.append(c)

txt_pred = "".join(radky[:idx_ret])
txt_pred = txt_pred.replace(
    'value="02, 12, 15, 16, 21, 26, 33, 36, 43, 45"',
    'value="\' + txt_14 + \'"'
)
txt_pred = txt_pred.replace(
    '<option value="auto">Auto</option><option value="vlastni">Vlastní T/D/S</option>',
    '<option value="vlastni" selected>Vlastní T/D/S</option><option value="auto">Auto</option>'
)
txt_pred = txt_pred.replace(
    'id="to-d" type="number" min="0" max="5" value="1"',
    'id="to-d" type="number" min="0" max="5" value="2"'
)
txt_pred = txt_pred.replace(
    'id="to-s" type="number" min="0" max="4" value="2"',
    'id="to-s" type="number" min="0" max="6" value="4"'
)

b64_lines = [
    "CiAgICAjIC0tLSBLT1RWRU5BIFBSRURJS0NOSSBTRVNUQVZBIChWRUxLRSBLT1RWWSkgLS0tCiAg",
    "ICBkZWYgX3Z5cG9jZXRfa290dnkobmF6ZXZfY2FzdSwgaWtvbmFfY2FzdSwgel9wcmlteSwgel9z",
    "dGVqbnksIG1hdF9zKToKICAgICAgICBlbWExNTBfcCA9IFs2IC8gNDkuMF0gKiA1MAogICAgICAg",
    "IGVtYTUwX3AgPSBbNiAvIDQ5LjBdICogNTAKICAgICAgICBhMTUwX3AsIGE1MF9wID0gMiAvIDE1",
    "MS4wLCAyIC8gNTEuMAogICAgICAgIGxhc3Rfc19wID0gWy0xXSAqIDUwCiAgICAgICAgdHJhbnNf",
    "b2JfcCA9IFtbMF0gKiA1MCBmb3IgXyBpbiByYW5nZSg1MCldCiAgICAgICAgZm9yIGlkeF90LCBk",
    "X3QgaW4gZW51bWVyYXRlKGRyYXdzKToKICAgICAgICAgICAgc190ID0gc2V0KGRfdCkKICAgICAg",
    "ICAgICAgZm9yIGMgaW4gcmFuZ2UoMSwgNTApOgogICAgICAgICAgICAgICAgdCA9IDEuMCBpZiBj",
    "IGluIHNfdCBlbHNlIDAuMAogICAgICAgICAgICAgICAgZW1hMTUwX3BbY10gPSBhMTUwX3AgKiB0",
    "ICsgKDEuMCAtIGExNTBfcCkgKiBlbWExNTBfcFtjXQogICAgICAgICAgICAgICAgZW1hNTBfcFtj",
    "XSA9IGE1MF9wICogdCArICgxLjAgLSBhNTBfcCkgKiBlbWE1MF9wW2NdCiAgICAgICAgICAgICAg",
    "ICBpZiBjIGluIHNfdDoKICAgICAgICAgICAgICAgICAgICBsYXN0X3NfcFtjXSA9IGlkeF90CiAg",
    "ICAgICAgICAgIGlmIGlkeF90ID49IDE6CiAgICAgICAgICAgICAgICBmb3IgYSBpbiBkcmF3c1tp",
    "ZHhfdCAtIDFdOgogICAgICAgICAgICAgICAgICAgIGZvciBiIGluIGRfdDoKICAgICAgICAgICAg",
    "ICAgICAgICAgICAgdHJhbnNfb2JfcFthXVtiXSA+=IDEKICAgICAgICBuX3RvdCA9IGxlbihkcmF3",
    "cykKICAgICAgICBnYXB5X3AgPSB7YzogKG5fdG90IC0gMSkgLSBsYXN0X3NfcFtjXSBmb3IgYyBp",
    "biByYW5nZSgxLCA1MCl9CiAgICAgICAgc291Y2V0X3Bvc2wgPSBzdW0oel9wcmlteSkKICAgICAg",
    "ICBpZiBzb3VjZXRfcG9zbCA8IDEyMjoKICAgICAgICAgICAgcmVnX3R4dCA9IGYiTml6a3kgc291",
    "Y2V0ICh7c291Y2V0X3Bvc2x9KSAtPiB0bGFrIG5hIHZ5c3NpIGNpc2xhLiIKICAgICAgICAgICAg",
    "cmVnX2JvbnVzID0gezI1OiAzLjUsIDIxOiAzLjAsIDQwOiAyLjV9CiAgICAgICAgZWxpZiBzb3Vj",
    "ZXRfcG9zbCA+IDE3ODoKICAgICAgICAgICAgcmVnX3R4dCA9IGYiVnlzb2t5IHNvdWNldCAoe3Nv",
    "dWNldF9wb3NsfSkgLT4gdGxhayBuYSBuaXpzaSBjaXNsYS4iCiAgICAgICAgICAgIHJlZ19ib251",
    "cyA9IHs4OiAzLjUsIDE1OiAzLjUsIDIxOiAzLjAsIDU6IDIuNX0KICAgICAgICBlbHNlOgogICAg",
    "ICAgICAgICByZWdfdHh0ID0gZiJWeXZhemVueSBzb3VjZXQgbWludWxlaG8gdGFodSAoe3NvdWNl",
    "dF9wb3NsfSkuIgogICAgICAgICAgICByZWdfYm9udXMgPSB7MTU6IDIuMCwgMzY6IDIuMH0KICAg",
    "ICAgICBza29yZV9zaG9keSA9IHt9CiAgICAgICAgZm9yIGMgaW4gcmFuZ2UoMSwgNTApOgogICAg",
    "ICAgICAgICBzX2VtYSA9IGVtYTE1MF9wW2NdICogNTUuMCArIGVtYTUwX3BbY10gKiAyNS4wCiAg",
    "ICAgICAgICAgIHNfbWt2ID0gc3VtKHRyYW5zX29iX3BbYV1bY10gZm9yIGEgaW4gel9wcmlteSkg",
    "LyBtYXgoMSwgbl90b3QpICogMzUuMAogICAgICAgICAgICBzX3N0aiA9IHN1bShtYXRfc1thXVtj",
    "XSBmb3IgYSBpbiB6X3N0ZWpueSkgLyBtYXgoMSwgbl90b3QgLy8gMikgKiAzMC4wCiAgICAgICAg",
    "ICAgIHNfZ2FwID0gbWluKGdhcHlfcFtjXSwgNDUpICogMC4xNAogICAgICAgICAgICBza29yZV9z",
    "aG9keVtjXSA9IHNfZW1hICsgc19ta3YgKyBzX3N0aiArIHNfZ2FwICsgcmVnX2JvbnVzLmdldChj",
    "LCAwLjApCiAgICAgICAgdG9wMTQgPSBzb3J0ZWQocmFuZ2UoMSwgNTApLCBrZXk9bGFtYmRhIGM6",
    "ICgtc2tvcmVfc2hvZHlbY10sIGMpKVs6MTRdCiAgICAgICAgczQgPSB0b3AxNFs6NF0KICAgICAg",
    "ICB0MSA9IHNvcnRlZCh0b3AxNFs0OjddKQogICAgICAgIGQxID0gc29ydGVkKHRvcDE0Wzc6OV0p",
    "CiAgICAgICAgdDIgPSBzb3J0ZWQodG9wMTRbOToxMl0pCiAgICAgICAgZDIgPSBzb3J0ZWQodG9w",
    "MTRbMTI6MTRdKQogICAgICAgIGZtdCA9IGxhbWJkYSBsc3Q6ICIgLiAiLmpvaW4oZiJ7eDowMmR9",
    "IiBmb3IgeCBpbiBsc3QpCiAgICAgICAgaCA9ICgKICAgICAgICAgICAgZic8ZGl2IHN0eWxlPSJt",
    "YXJnaW4tdG9wOjFyZW07cGFkZGluZzoxcmVtO2JvcmRlcjoxcHggc29saWQgdmFyKC0tcGFuZWwt",
    "Ym9yZGVyKTsiPicKICAgICAgICAgICAgZic8aDM+e2lrb25hX2Nhc3V9IHtuYXpldl9jYXN1fTwv",
    "aDM+JwogICAgICAgICAgICBmJzxwIHN0eWxlPSJmb250LXNpemU6LjgzcmVtO2NvbG9yOnZhcigt",
    "LXRleHQtZGltKTsiPicKICAgICAgICAgICAgZidaZHJvaiBwcmlteTogPGI+e2ZtdChzb3J0ZWQo",
    "el9wcmlteSkpfTwvYj4gfCBTdGVqbnkgY2FzOiA8Yj57Zm10KHNvcnRlZCh6X3N0ZWpueSkpfTwv",
    "Yj4nCiAgICAgICAgICAgIGYnPGJyPntyZWdfdHh0fTwvcD4nCiAgICAgICAgICAgIGYnPGRpdiBz",
    "dHlsZT0iZGlzcGxheTpncmlkO2dyaWQtdGVtcGxhdGUtY29sdW1uczoxZnIgMWZyO2dhcDoxcmVt",
    "OyI+JwogICAgICAgICAgICBmJzxkaXY+PGRpdiBjbGFzcz0idnlzbGVkZWstbmFkcGlzIj5WYXJp",
    "YW50YSBBOiBLb3R2ZW55IHRpa2V0ICg5IGNpc2VsKTwvZGl2PicKICAgICAgICAgICAgZic8dGFi",
    "bGU+PHRoZWFkPjx0cj48dGg+U2suPC90aD48dGg+VHlwPC90aD48dGg+Q2lzbGE8L3RoPjwvdHI+",
    "PC90aGVhZD48dGJvZHk+JwogICAgICAgICAgICBmJzx0cj48dGQ+QTwvdGQ+PHRkPlNvbG88L3Rk",
    "Pjx0ZD48Yj57czRbMF06MDJkfTwvYj4gKGtvdHZhIDEpPC90ZD48L3RyPicKICAgICAgICAgICAg",
    "Zic8dHI+PHRkPkI8L3RkPjx0ZD5Tb2xvPC90ZD48dGQ+PGI+e3M0WzFdOjAyZH08L2I+IChrb3R2",
    "YSAyKTwvdGQ+PC90cj4nCiAgICAgICAgICAgIGYnPHRyPjx0ZD5DPC90ZD48dGQ+U29sbzwvdGQ+",
    "PHRkPjxiPntzNFsyXTowMmR9PC9iPiAoa290dmEgMyk8L3RkPjwvdHI+JwogICAgICAgICAgICBm",
    "Jzx0cj48dGQ+RDwvdGQ+PHRkPlNvbG88L3RkPjx0ZD48Yj57czRbM106MDJkfTwvYj4gKGtvdHZh",
    "IDQpPC90ZD48L3RyPicKICAgICAgICAgICAgZic8dHI+PHRkPkU8L3RkPjx0ZD5Ucm9qaWNlPC90",
    "ZD48dGQ+PGI+e2ZtdCh0MSl9PC9iPjwvdGQ+PC90cj4nCiAgICAgICAgICAgIGYnPHRyPjx0ZD5G",
    "PC90ZD48dGQ+RHZvamljZTwvdGQ+PHRkPjxiPntmbXQoZDEpfTwvYj48L3RkPjwvdHI+JwogICAg",
    "ICAgICAgICBmJzwvdGJvZHk+PC90YWJsZT48L2Rpdj4nCiAgICAgICAgICAgIGYnPGRpdj48ZGl2",
    "IGNsYXNzPSJ2eXNsZWRlay1uYWRwaXMiPlZhcmlhbnRhIEI6IDE0IGNpc2VsIHNob2R5PC9kaXY+",
    "JwogICAgICAgICAgICBmJzx0YWJsZT48dGhlYWQ+PHRyPjx0aD5Tay48L3RoPjx0aD5UeXA8L3Ro",
    "Pjx0aD5DaXNsYTwvdGg+PC90cj48L3RoZWFkPjx0Ym9keT4nCiAgICAgICAgICAgIGYnPHRyPjx0",
    "ZD5BLUQ8L3RkPjx0ZD40eCBTb2xvPC90ZD48dGQ+PGI+e2ZtdChzNCl9PC9iPjwvdGQ+PC90cj4n",
    "CiAgICAgICAgICAgIGYnPHRyPjx0ZD5FPC90ZD48dGQ+VHJvamljZTwvdGQ+PHRkPjxiPntmbXQo",
    "dDEpfTwvYj48L3RkPjwvdHI+JwogICAgICAgICAgICBmJzx0cj48dGQ+RjwvZD48dGQ+VHJvamlj",
    "ZTwvdGQ+PHRkPjxiPntmbXQodDIpfTwvYj48L3RkPjwvdHI+JwogICAgICAgICAgICBmJzx0cj48",
    "dGQ+RzwvdGQ+PHRkPkR2b2ppY2U8L3RkPjx0ZD48Yj57Zm10KGQxKX08L2I+PC90ZD48L3RyPicK",
    "ICAgICAgICAgICAgZic8dHI+PHRkPkg8L3RkPjx0ZD5Edm9qaWNlPC90ZD48dGQ+PGI+e2ZtdChk",
    "Mil9PC9iPjwvdGQ+PC90cj4nCiAgICAgICAgICAgIGYnPC90Ym9keT48L3RhYmxlPjwvZGl2Pjwv",
    "ZGl2PjwvZGl2PicKICAgICAgICApCiAgICAgICAgcmV0dXJuIGgsIHRvcDE0CgogICAgaWR4X29k",
    "cF9wID0gW2kgZm9yIGksIHRtIGluIGVudW1lcmF0ZSh0aW1lcykgaWYgdG0gPT0gIm9kcG9sZWRu",
    "ZSJdCiAgICBpZHhfdmVjX3AgPSBbaSBmb3IgaSwgdG0gaW4gZW51bWVyYXRlKHRpbWVzKSBpZiB0",
    "bSA9PSAidmVjZXIiXQogICAgcG9zbF9vZHBfcCA9IGRyYXdzW2lkeF9vZHBfcFstMV1dIGlmIGlk",
    "eF9vZHBfcCBlbHNlIGRyYXdzWy0xXQogICAgcG9zbF92ZWNfcCA9IGRyYXdzW2lkeF92ZWNfcFst",
    "MV1dIGlmIGlkeF92ZWNfcCBlbHNlIGRyYXdzWy0xXQogICAgbWF0X29kcF9wID0gW1swXSAqIDUw",
    "IGZvciBfIGluIHJhbmdlKDUwKV0KICAgIG1hdF92ZWNfcCA9IFtbMF0gKiA1MCBmb3IgXyBpbiBy",
    "YW5nZSg1MCldCiAgICBmb3IgayBpbiByYW5nZShsZW4oaWR4X29kcF9wKSAtIDEpOgogICAgICAg",
    "IGZvciBhIGluIGRyYXdzW2lkeF9vZHBfcFtrXV06CiAgICAgICAgICAgIGZvciBiIGluIGRyYXdz",
    "W2lkeF9vZHBfcFtrICsgMV1dOgogICAgICAgICAgICAgICAgbWF0X29kcF9wW2FdW2JdICs9IDEK",
    "ICAgIGZvciBrIGluIHJhbmdlKGxlbihpZHhfdmVjX3ApIC0gMSk6CiAgICAgICAgZm9yIGEgaW4g",
    "ZHJhd3NbaWR4X3ZlY19wW2tdXToKICAgICAgICAgICAgZm9yIGIgaW4gZHJhd3NbaWR4X3ZlY19w",
    "W2sgKyAxXV06CiAgICAgICAgICAgICAgICBtYXRfdmVjX3BbYV1bYl0gKz0gMQogICAga19vZHAs",
    "IHQxNF9vID0gX3Z5cG9jZXRfa290dnkoIlByZWRpa2NlIFBPTEVETkUgKDE0OjEwKSIsICJbMTQ6",
    "MTBdIiwgcG9zbF92ZWNfcCwgcG9zbF9vZHBfcCwgbWF0X29kcF9wKQogICAga192ZWMsIHQxNF92",
    "ID0gX3Z5cG9jZXRfa290dnkoIlByZWRpa2NlIFZFQ0VSICgxODoxMCkiLCAiWzE4OjEwXSIsIHBv",
    "c2xfb2RwX3AsIHBvc2xfdmVjX3AsIG1hdF92ZWNfcCkKICAgIGFrdF90MTQgPSB0MTRfbyBpZiAo",
    "dGltZXMgYW5kIHRpbWVzWy0xXSA9PSAidmVjZXIiKSBlbHNlIHQxNF92CiAgICB0eHRfMTQgPSAi",
    "LCAiLmpvaW4oZiJ7eDowMmR9IiBmb3IgeCBpbiBha3RfdDE0KQogICAgaHRtbF9rYXJ0YV9rb3R2",
    "ZW5hX2ZpbmFsID0gKAogICAgICAgICc8c2VjdGlvbiBjbGFzcz0iY2FyZCIgaWQ9ImtvdHZlbmEt",
    "cHJlZGlrY2Utc2VrY2UiPicKICAgICAgICAnPGgyPktvdHZlbmEgcHJlZGlrY25pIGFuYWx5emEg",
    "YSBzZXN0YXZ5ICg0eCBTb2xvICsgVHJvamljZSArIER2b2ppY2UpPC9oMj4nCiAgICAgICAgKyBr",
    "X29kcCArIGtfdmVjICsgJzwvc2VjdGlvbj4nCiAgICApCg=="
]

kod = base64.b64decode("".join(b64_lines)).decode("utf-8")

if "html_karta_kotvena_final" not in unikatni:
    unikatni.append("html_karta_kotvena_final")

novy_obsah = txt_pred + "\n" + kod + "\n    " + " + ".join(unikatni) + "\n" + "".join(radky[idx_ret + 1:])

ast.parse(novy_obsah)
out_file = open(modul, "w", encoding="utf-8")
out_file.write(novy_obsah)
out_file.close()

print("USPECH! Pocet karet v return:", len(unikatni))
print("Karty:", " + ".join(unikatni))
