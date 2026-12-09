import math
import random
from collections import Counter

def _sestav_skupiny_kombi(kandidati, co_matice, struktura=(3, 3, 2, 1), bankovni=0):
    """
    Sestaví sázkové skupiny pro Maxa Kombi Plus bez opakování čísel
    (kromě případných bankovních čísel).
    """
    if not kandidati:
        return []
    
    pool = []
    for c in kandidati:
        if 1 <= c <= 49 and c not in pool:
            pool.append(c)

    if bankovni > 0 and len(pool) >= bankovni + 6:
        bank = pool[:bankovni]
        zbytek = pool[bankovni:]
        vysledek = []
        idx = 0
        for vel in struktura:
            if vel == 3 and len(bank) == 2 and idx < len(zbytek):
                b_cislo = bank[len(vysledek) % 2]
                if idx + 1 < len(zbytek):
                    sk = sorted([b_cislo, zbytek[idx], zbytek[idx + 1]])
                    idx += 2
                    vysledek.append(("T", sk, bank))
                    continue
            potreba = vel
            if idx + potreba <= len(zbytek):
                sk = sorted(zbytek[idx:idx + potreba])
                idx += potreba
                typ = "T" if vel == 3 else ("D" if vel == 2 else "S")
                vysledek.append((typ, sk, bank))
        return vysledek

    pouzita = set()
    vysledek = []

    for vel in struktura:
        dostupna = [c for c in pool if c not in pouzita]
        if len(dostupna) < vel:
            break
        if vel == 1:
            c = dostupna[0]
            pouzita.add(c)
            vysledek.append(("S", [c], []))
        elif vel == 2:
            nej_par = None
            nej_skore = -1
            for i in range(len(dostupna)):
                for j in range(i + 1, len(dostupna)):
                    a, b = dostupna[i], dostupna[j]
                    skore = co_matice[a][b] - (i + j) * 0.5
                    if skore > nej_skore:
                        nej_skore = skore
                        nej_par = (a, b)
            if nej_par:
                pouzita.update(nej_par)
                vysledek.append(("D", sorted(list(nej_par)), []))
        elif vel == 3:
            nej_troj = None
            nej_skore = -1
            omezeni = dostupna[:10]
            for i in range(len(omezeni)):
                for j in range(i + 1, len(omezeni)):
                    for k in range(j + 1, len(omezeni)):
                        a, b, c = omezeni[i], omezeni[j], omezeni[k]
                        skore = (co_matice[a][b] + co_matice[a][c] + co_matice[b][c]) - (i + j + k) * 0.8
                        if skore > nej_skore:
                            nej_skore = skore
                            nej_troj = (a, b, c)
            if nej_troj:
                pouzita.update(nej_troj)
                vysledek.append(("T", sorted(list(nej_troj)), []))
    return vysledek


def _format_skupiny_html(skupiny):
    """Vykreslí barevné štítky skupin T, D, S a bankovních čísel."""
    if not skupiny:
        return "<span style='color:var(--text-dim)'>Nedostatek dat</span>"
    casti = []
    for typ, cisla, bank in skupiny:
        if typ == "T":
            bg = "rgba(232,147,74,0.18)"
            bd = "#e8934a"
            col = "#f3b078"
        elif typ == "D":
            bg = "rgba(79,168,216,0.18)"
            bd = "#4fa8d8"
            col = "#82c6eb"
        else:
            bg = "rgba(95,191,159,0.18)"
            bd = "#5fbf9f"
            col = "#8ce0c4"
        
        c_str = []
        for c in cisla:
            if c in bank:
                c_str.append(f"<b style='color:#ffd54f'>{c:02d}★</b>")
            else:
                c_str.append(f"{c:02d}")
        
        casti.append(
            f"<span style='display:inline-block;padding:.2rem .5rem;border-radius:6px;"
            f"margin:.15rem .25rem .15rem 0;font-family:\"IBM Plex Mono\",monospace;"
            f"font-size:.84rem;background:{bg};border:1px solid {bd};color:{col};'>"
            f"<b>{typ}:</b>{' · '.join(c_str)}</span>"
        )
    return "".join(casti)


def vyhodnot_rozbor_minuleho_tahu(draws, times, warmup=1000):
    """
    Hlavní vstupní funkce volaná z hlavního skriptu.
    Provede walk-forward backtest rozboru minulého tahu (a->m),
    porovná 30 metod (M01-M30), rozdělí segmentovou analýzu na 2 přehledné tabulky,
    sestaví rozpisy pro Maxa Kombi Plus (M06, R1-R14) a vypíše konkrétní osmičky
    z Turnaje strategií (T1-T5).
    """
    n = len(draws)
    if n <= warmup + 50:
        return ""

    print("[STAV] 2g2_bt. Počítám zpětnou úspěšnost, žebříček M01–M30, segmenty a Turnaj...")

    # --- 1. BACKTEST ROZBORU MINULÉHO TAHU (a -> m) ---
    trans_ob = [[0] * 50 for _ in range(50)]
    trans_cas = {
        "odpoledne": [[0] * 50 for _ in range(50)],
        "vecer": [[0] * 50 for _ in range(50)],
    }
    posl_idx_cas = {"odpoledne": -1, "vecer": -1}

    def novy_stav():
        return {"tahy": 0, "trefy_hist": {k: 0 for k in range(7)}, "soucet_tref": 0, "soucet_ocek": 0.0, "soucet_tipu": 0}

    st_ob = novy_stav()
    st_cas = {"odpoledne": novy_stav(), "vecer": novy_stav()}

    def ziskej_am(tah, mat):
        tipy = set()
        for a in tah:
            bm, bp = 0, 0
            for m in range(1, 50):
                if mat[a][m] > bp:
                    bp = mat[a][m]
                    bm = m
            if bm > 0:
                tipy.add(bm)
        return tipy

    # --- 2. WALK-FORWARD PRO 30 METOD (M01 - M30) ---
    metody_meta = [
        ("M01", "Čistě HOT (celá historie)", "Frekvenční", "6 nejčastějších čísel z celé dosavadní historie."),
        ("M02", "HOT okno 100", "Frekvenční", "6 nejčastějších čísel v posledních 100 slosováních."),
        ("M03", "Čistě COLD (nejdelší mezery)", "Mezery", "6 čísel, která nepadla nejdelší dobu."),
        ("M04", "Strukturovaná (vazby)", "Strukturální", "Výběr z nejsilnějších trojic, dvojic a sóla."),
        ("M05", "Markovův řetězec (přímý)", "Přechodové", "Nejsilnější následníci (a → m) v bezprostředně dalším tahu."),
        ("M06", "Společné výskyty", "Přechodové", "6 čísel nejčastěji padajících společně s čísly minulého tahu."),
        ("M07", "Vážený konsenzus", "Kombinované", "Bodový součet napříč metodami vážený jejich přesností."),
        ("M08", "Strukturální mix", "Kombinované", "Kombinace HOT trojic, přechodové dvojice a COLD sóla."),
        ("M09", "Průnik HOT ∩ Společné", "Kombinované", "Čísla silná jak v celkové frekvenci, tak ve společném výskytu."),
        ("M10", "Monte Carlo stabilita", "Strukturální", "Nejstabilnější čísla podle váženého rozptylu výskytů."),
        ("M11", "Delta systém (rozestupy)", "Strukturální", "Výběr podle typických mezer (~7) mezi sousedními čísly."),
        ("M12", "Sekční rotace (Sedminy)", "Strukturální", "Zástupci ze sedmin zaostávajících za průměrem."),
        ("M13", "Inverzní regrese", "Mezery", "Spící favoriti: dlouhodobě častá čísla s útlumem v posl. 80 tazích."),
        ("M14", "Poziční filtr (1.–6. pozice)", "Strukturální", "Kandidáti odpovídající středním hodnotám pořádkových statistik."),
        ("M15", "EMA krátká (N=50)", "EMA trendy", "Exponenciální klouzavý průměr reagující na poslední týdny."),
        ("M16", "EMA střední (N=150)", "EMA trendy", "Střednědobý exponenciální trend (~půl roku)."),
        ("M17", "EMA dlouhá (N=1 000)", "EMA trendy", "Víceletý exponenciální trend (~3 roky)."),
        ("M18", "EMA celohistorická (N=5 000)", "EMA trendy", "Pokrývá celou historii s jemným zvýhodněním novějších tahů."),
        ("M19", "Přechody stejného času dne", "Přechodové", "Oddělené řetězce: Odpoledne → Odpoledne a Večer → Večer."),
        ("M20", "Asociační pravidla (Lift)", "Přechodové", "Čísla s nejvyšším nadprůměrným zdvihem (Lift) po minulém tahu."),
        ("M21", "Maticová podobnost (SVD/Cos)", "Strukturální", "Vektorová podobnost shluků čísel v historii."),
        ("M22", "Gradientní skóre příznaků", "Kombinované", "Vážený model spojující EMA 50, EMA 150, mezery a přechody."),
        ("M23", "Bayesovská pravděpodobnost", "EMA trendy", "Apriorní pravděpodobnost z celé historie upravená o EMA 150."),
        ("M24", "EMA Momentum (50 vs 5000)", "EMA trendy", "Zrychlení výskytu v posledních týdnech vůči 25letému standardu."),
        ("M25", "Časově vážený EMA profil", "EMA trendy", "Kombinace 40% Historie + 35% EMA 1000 + 25% EMA 50."),
        ("M26", "Sedminy — Přímá návaznost (7×7)", "Segmentové", "Matice přechodů mezi 7 bloky (1–7 až 43–49) z minulého tahu."),
        ("M27", "Sedminy — Stejný čas dne", "Segmentové", "Oddělené matice 7×7 pro Odpoledne → Odpoledne a Večer → Večer."),
        ("M28", "Sedminy — Regrese bloků", "Segmentové", "Výběr z podchlazených sedmin v posledních 15 tazích."),
        ("M29", "Teplotní segmenty", "Segmentové", "Vyvážený mix košů: 3 Horká + 2 Neutrální + 1 Spící číslo."),
        ("M30", "Koncové číslice (Mod 10)", "Segmentové", "Výběr z vedoucích skupin podle poslední číslice (0–9)."),
    ]

    wf_stat = {m[0]: {"trefy": 0, "tahy": 0, "ge2": 0, "ge3": 0} for m in metody_meta}
    wf_stat["RND"] = {"trefy": 0, "tahy": 0, "ge2": 0, "ge3": 0}

    freq_all = [0] * 50
    co_mat = [[0] * 50 for _ in range(50)]
    last_seen = [-1] * 50
    ema50 = [6 / 49.0] * 50
    ema150 = [6 / 49.0] * 50
    ema1000 = [6 / 49.0] * 50
    ema5000 = [6 / 49.0] * 50
    a50, a150, a1000, a5000 = 2 / 51.0, 2 / 151.0, 2 / 1001.0, 2 / 5001.0

    seg_trans_ob = [[0] * 7 for _ in range(7)]
    seg_trans_cas = {"odpoledne": [[0] * 7 for _ in range(7)], "vecer": [[0] * 7 for _ in range(7)]}

    rng = random.Random(42)

    def sedmina(c):
        return (c - 1) // 7

    def vygeneruj_kandidaty(t, ref_tah, ref_tah_stejny_cas, cil_cas, plny_pocet=6):
        """Vypočítá žebříček všech 49 čísel pro každou z 30 metod."""
        res = {}
        res["M01"] = sorted(range(1, 50), key=lambda c: (-freq_all[c], c))[:plny_pocet]
        okno100 = draws[max(0, t - 99):t + 1]
        f100 = Counter(x for d in okno100 for x in d)
        res["M02"] = sorted(range(1, 50), key=lambda c: (-f100[c], -freq_all[c], c))[:plny_pocet]
        res["M03"] = sorted(range(1, 50), key=lambda c: (last_seen[c], c))[:plny_pocet]
        res["M04"] = sorted(range(1, 50), key=lambda c: (-sum(co_mat[c]), c))[:plny_pocet]
        res["M05"] = sorted(range(1, 50), key=lambda c: (-sum(trans_ob[a][c] for a in ref_tah), c))[:plny_pocet]
        res["M06"] = sorted(range(1, 50), key=lambda c: (-sum(co_mat[a][c] for a in ref_tah if a != c), c))[:plny_pocet]
        res["M15"] = sorted(range(1, 50), key=lambda c: (-ema50[c], c))[:plny_pocet]
        res["M16"] = sorted(range(1, 50), key=lambda c: (-ema150[c], c))[:plny_pocet]
        res["M17"] = sorted(range(1, 50), key=lambda c: (-ema1000[c], c))[:plny_pocet]
        res["M18"] = sorted(range(1, 50), key=lambda c: (-ema5000[c], c))[:plny_pocet]
        if cil_cas in ("odpoledne", "vecer") and ref_tah_stejny_cas:
            mat_c = trans_cas[cil_cas]
            res["M19"] = sorted(range(1, 50), key=lambda c: (-sum(mat_c[a][c] for a in ref_tah_stejny_cas), c))[:plny_pocet]
        else:
            res["M19"] = res["M05"]
        okno80 = draws[max(0, t - 79):t + 1]
        f80 = Counter(x for d in okno80 for x in d)
        res["M13"] = sorted(range(1, 50), key=lambda c: (-(freq_all[c] / max(1, t + 1)) + (f80[c] / max(1, len(okno80))) * 1.5, c))[:plny_pocet]
        res["M20"] = sorted(range(1, 50), key=lambda c: (-(sum(co_mat[a][c] for a in ref_tah if a != c) / max(1, freq_all[c])), c))[:plny_pocet]
        res["M23"] = sorted(range(1, 50), key=lambda c: (-((freq_all[c] + 150 * ema150[c]) / (t + 151)), c))[:plny_pocet]
        res["M24"] = sorted(range(1, 50), key=lambda c: (-(ema50[c] - ema5000[c]), c))[:plny_pocet]
        res["M25"] = sorted(range(1, 50), key=lambda c: (-(0.40 * (freq_all[c] / max(1, t + 1)) + 0.35 * ema1000[c] + 0.25 * ema50[c]), c))[:plny_pocet]
        seg_skore_ob = [sum(seg_trans_ob[sedmina(a)][s] for a in ref_tah) for s in range(7)]
        res["M26"] = sorted(range(1, 50), key=lambda c: (-seg_skore_ob[sedmina(c)], -ema150[c], c))[:plny_pocet]
        if cil_cas in ("odpoledne", "vecer") and ref_tah_stejny_cas:
            mat_sc = seg_trans_cas[cil_cas]
            seg_skore_c = [sum(mat_sc[sedmina(a)][s] for a in ref_tah_stejny_cas) for s in range(7)]
            res["M27"] = sorted(range(1, 50), key=lambda c: (-seg_skore_c[sedmina(c)], -ema150[c], c))[:plny_pocet]
        else:
            res["M27"] = res["M26"]
        okno15 = draws[max(0, t - 14):t + 1]
        seg_f15 = Counter(sedmina(x) for d in okno15 for x in d)
        res["M28"] = sorted(range(1, 50), key=lambda c: (seg_f15[sedmina(c)], -freq_all[c], c))[:plny_pocet]
        horke = res["M15"][:15]
        spici = res["M03"][:15]
        neutr = [c for c in res["M01"] if c not in horke and c not in spici]
        mix_tep = horke[:3] + neutr[:2] + spici[:2] + horke[3:6] + neutr[2:5] + spici[2:4]
        res["M29"] = mix_tep[:plny_pocet]
        mod_f = Counter(x % 10 for d in okno80 for x in d)
        res["M30"] = sorted(range(1, 50), key=lambda c: (-mod_f[c % 10], -ema150[c], c))[:plny_pocet]
        res["M10"] = sorted(range(1, 50), key=lambda c: (-ema1000[c], -ema5000[c], c))[:plny_pocet]
        res["M11"] = sorted(range(1, 50), key=lambda c: (-sum(1 for a in ref_tah if abs(a - c) in (6, 7, 8)), -ema150[c], c))[:plny_pocet]
        res["M12"] = [sorted([s * 7 + i + 1 for i in range(7)], key=lambda c: -ema150[c])[0] for s in range(7)] + res["M01"][:plny_pocet]
        res["M12"] = list(dict.fromkeys(res["M12"]))[:plny_pocet]
        poz_stredy = [7, 14, 21, 29, 36, 43]
        res["M14"] = sorted(range(1, 50), key=lambda c: (min(abs(c - p) for p in poz_stredy), -freq_all[c], c))[:plny_pocet]
        res["M21"] = sorted(range(1, 50), key=lambda c: (-sum(co_mat[a][c] for a in ref_tah) / math.sqrt(max(1, freq_all[c])), c))[:plny_pocet]
        res["M22"] = sorted(range(1, 50), key=lambda c: (-(ema50[c] * 10 + ema150[c] * 10 + (t - last_seen[c]) * 0.02 + sum(trans_ob[a][c] for a in ref_tah) * 0.01), c))[:plny_pocet]
        m08 = []
        for c in res["M01"][:4] + res["M05"][:3] + res["M03"][:3] + res["M15"][:4]:
            if c not in m08:
                m08.append(c)
        res["M08"] = m08[:plny_pocet]
        prunik = [c for c in res["M01"][:18] if c in res["M06"][:18]]
        for c in res["M01"]:
            if c not in prunik:
                prunik.append(c)
        res["M09"] = prunik[:plny_pocet]
        body = Counter()
        for mk, lst in res.items():
            w = 1.0 + max(0.0, (wf_stat[mk]["trefy"] / max(1, wf_stat[mk]["tahy"])) - 0.7347) * 5.0
            for idx_p, c in enumerate(lst[:10]):
                body[c] += (10 - idx_p) * w
        res["M07"] = [c for c, _ in body.most_common(plny_pocet)]
        return res

    # Hlavní smyčka historií
    for t in range(n - 1):
        tah_t = draws[t]
        cas_t = times[t] if t < len(times) else None
        s_tah_t = set(tah_t)

        for c in tah_t:
            freq_all[c] += 1
            last_seen[c] = t
        for c in range(1, 50):
            x = 1.0 if c in s_tah_t else 0.0
            ema50[c] = a50 * x + (1 - a50) * ema50[c]
            ema150[c] = a150 * x + (1 - a150) * ema150[c]
            ema1000[c] = a1000 * x + (1 - a1000) * ema1000[c]
            ema5000[c] = a5000 * x + (1 - a5000) * ema5000[c]

        for i in range(6):
            for j in range(i + 1, 6):
                a, b = tah_t[i], tah_t[j]
                co_mat[a][b] += 1
                co_mat[b][a] += 1

        if t >= 1:
            for a in draws[t - 1]:
                for b in tah_t:
                    trans_ob[a][b] += 1
                    seg_trans_ob[sedmina(a)][sedmina(b)] += 1

        if t >= warmup:
            tipy_am = ziskej_am(tah_t, trans_ob)
            if tipy_am:
                dalsi = set(draws[t + 1])
                tr = len(tipy_am & dalsi)
                st_ob["tahy"] += 1
                st_ob["trefy_hist"][tr] += 1
                st_ob["soucet_tref"] += tr
                st_ob["soucet_ocek"] += len(tipy_am) * (6 / 49.0)
                st_ob["soucet_tipu"] += len(tipy_am)

            if t % 2 == 0:
                cas_dalsi = times[t + 1] if (t + 1) < len(times) else None
                ref_stejny = draws[posl_idx_cas[cas_dalsi]] if (cas_dalsi in posl_idx_cas and posl_idx_cas[cas_dalsi] >= 0) else tah_t
                kand = vygeneruj_kandidaty(t, tah_t, ref_stejny, cas_dalsi, plny_pocet=6)
                dalsi_set = set(draws[t + 1])
                for mk, lst in kand.items():
                    tr_m = len(set(lst[:6]) & dalsi_set)
                    wf_stat[mk]["trefy"] += tr_m
                    wf_stat[mk]["tahy"] += 1
                    if tr_m >= 2:
                        wf_stat[mk]["ge2"] += 1
                    if tr_m >= 3:
                        wf_stat[mk]["ge3"] += 1
                rnd_tip = set(rng.sample(range(1, 50), 6))
                tr_r = len(rnd_tip & dalsi_set)
                wf_stat["RND"]["trefy"] += tr_r
                wf_stat["RND"]["tahy"] += 1
                if tr_r >= 2:
                    wf_stat["RND"]["ge2"] += 1
                if tr_r >= 3:
                    wf_stat["RND"]["ge3"] += 1

        if cas_t in ("odpoledne", "vecer"):
            p_idx = posl_idx_cas[cas_t]
            if p_idx >= 0:
                if p_idx >= warmup:
                    tipy_c = ziskej_am(draws[p_idx], trans_cas[cas_t])
                    if tipy_c:
                        tr_c = len(tipy_c & s_tah_t)
                        sc = st_cas[cas_t]
                        sc["tahy"] += 1
                        sc["trefy_hist"][tr_c] += 1
                        sc["soucet_tref"] += tr_c
                        sc["soucet_ocek"] += len(tipy_c) * (6 / 49.0)
                        sc["soucet_tipu"] += len(tipy_c)
                for a in draws[p_idx]:
                    for b in tah_t:
                        trans_cas[cas_t][a][b] += 1
                        seg_trans_cas[cas_t][sedmina(a)][sedmina(b)] += 1
            posl_idx_cas[cas_t] = t

    # Doplnění úplně posledního tahu (n-1)
    posl_tah = draws[-1]
    for c in posl_tah:
        freq_all[c] += 1
        last_seen[c] = n - 1
    for c in range(1, 50):
        x = 1.0 if c in posl_tah else 0.0
        ema50[c] = a50 * x + (1 - a50) * ema50[c]
        ema150[c] = a150 * x + (1 - a150) * ema150[c]
        ema1000[c] = a1000 * x + (1 - a1000) * ema1000[c]
        ema5000[c] = a5000 * x + (1 - a5000) * ema5000[c]
    for a in draws[-2]:
        for b in posl_tah:
            trans_ob[a][b] += 1
            seg_trans_ob[sedmina(a)][sedmina(b)] += 1

    idx_odp = [i for i, tm in enumerate(times) if tm == "odpoledne"]
    idx_vec = [i for i, tm in enumerate(times) if tm == "vecer"]
    posl_odp_tah = draws[idx_odp[-1]] if idx_odp else posl_tah
    posl_vec_tah = draws[idx_vec[-1]] if idx_vec else posl_tah

    # --- 3. SESTAVENÍ HTML KARTY 1: ÚSPĚŠNOST ROZBORU MINULÉHO TAHU ---
    radky_bt_s, radky_bt_r = [], []
    for nazev, st in [
        ("Obecný přechod (každý tah → hned další tah)", st_ob),
        ("Odpolední řetězec (odpoledne → příští odpoledne)", st_cas["odpoledne"]),
        ("Večerní řetězec (večer → příští večer)", st_cas["vecer"]),
    ]:
        if st["tahy"] == 0:
            continue
        p_tr = st["soucet_tref"] / st["tahy"]
        p_oc = st["soucet_ocek"] / st["tahy"]
        p_tp = st["soucet_tipu"] / st["tahy"]
        roz = p_tr - p_oc
        a1 = sum(st["trefy_hist"][k] for k in range(1, 7))
        a2 = sum(st["trefy_hist"][k] for k in range(2, 7))
        a3 = sum(st["trefy_hist"][k] for k in range(3, 7))
        radky_bt_s.append(
            f"<tr><td>{nazev}</td><td class='mono-num'>{st['tahy']}</td><td class='mono-num'>{p_tp:.2f}</td>"
            f"<td class='mono-num'><b>{p_tr:.4f}</b></td><td class='mono-num'>{p_oc:.4f}</td>"
            f"<td class='mono-num' style='color:{'#5fbf7a' if roz > 0 else '#e0674f'}'>{roz:+.4f}</td>"
            f"<td class='mono-num'>{a1}× ({a1/st['tahy']*100:.1f} %)</td>"
            f"<td class='mono-num'>{a2}× ({a2/st['tahy']*100:.1f} %)</td>"
            f"<td class='mono-num'>{a3}× ({a3/st['tahy']*100:.2f} %)</td></tr>"
        )
        bunky_h = "".join(
            f"<td class='mono-num'>{st['trefy_hist'][k]}×<br><span style='font-size:.78em;opacity:.7'>{st['trefy_hist'][k]/st['tahy']*100:.1f} %</span></td>"
            for k in range(7)
        )
        radky_bt_r.append(f"<tr><td>{nazev}</td>{bunky_h}</tr>")

    html_karta_1 = f"""
  <section class="card">
    <h2>Úspěšnost rozboru minulého tahu v historii (zpětné ověření přechodů a → m)
      <span class="badge badge--good">walk-forward · bez úniku budoucnosti</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Zpětný test (po úvodních {warmup} tazích): v každém kroku se pouze z dosavadní historie určí nejčastější následník <b>m</b>
      pro každé ze 6 tažených čísel a porovná se se skutečně taženými čísly.
    </p>
    <div style="overflow-x:auto">
      <table>
        <thead><tr><th>Typ přechodu</th><th>Testováno</th><th>Průměr tipů</th><th>Průměr tref</th><th>Teorie</th><th>Rozdíl</th><th>Aspoň 1 trefa</th><th>Aspoň 2 trefy</th><th>Aspoň 3 trefy</th></tr></thead>
        <tbody>{''.join(radky_bt_s)}</tbody>
      </table>
    </div>
    <div class="vysledek-nadpis" style="margin-top:1.2rem;">Rozdělení podle počtu trefených čísel</div>
    <div style="overflow-x:auto">
      <table>
        <thead><tr><th>Typ přechodu</th><th>0 tref</th><th>1 trefa</th><th>2 trefy</th><th>3 trefy</th><th>4 trefy</th><th>5 tref</th><th>6 tref</th></tr></thead>
        <tbody>{''.join(radky_bt_r)}</tbody>
      </table>
    </div>
  </section>
"""

    # --- 4. SESTAVENÍ HTML KARTY 2: ŽEBŘÍČEK 30 METOD (M01-M30) ---
    rodina_barvy = {
        "Frekvenční": ("rgba(232,147,74,0.14)", "#f3b078"),
        "Mezery": ("rgba(79,168,216,0.14)", "#82c6eb"),
        "Přechodové": ("rgba(168,118,232,0.14)", "#c9a3f5"),
        "Strukturální": ("rgba(95,191,159,0.14)", "#8ce0c4"),
        "Kombinované": ("rgba(255,213,79,0.14)", "#ffe082"),
        "EMA trendy": ("rgba(232,108,154,0.14)", "#f49ac1"),
        "Segmentové": ("rgba(100,181,246,0.16)", "#90caf9"),
    }

    zebricek = []
    for kod, nazev, rodina, popis in metody_meta:
        st = wf_stat[kod]
        prum = st["trefy"] / max(1, st["tahy"])
        zebricek.append((prum, kod, nazev, rodina, popis, st))
    zebricek.sort(key=lambda x: -x[0])

    vitez_kod = zebricek[0][1]
    vitez_nazev = zebricek[0][2]
    rnd_prum = wf_stat["RND"]["trefy"] / max(1, wf_stat["RND"]["tahy"])

    radky_zeb = []
    for idx_z, (prum, kod, nazev, rodina, popis, st) in enumerate(zebricek, 1):
        bg, col = rodina_barvy.get(rodina, ("transparent", "var(--text)"))
        rozdil = prum - 0.7347
        radky_zeb.append(
            f"<tr style='background:{bg}'>"
            f"<td class='mono-num'><b>{idx_z}.</b></td>"
            f"<td class='mono-num'><b style='color:{col}'>{kod}</b></td>"
            f"<td><b>{nazev}</b><br><span style='font-size:.8em;color:var(--text-dim)'>{popis}</span></td>"
            f"<td><span style='font-size:.78em;padding:.15rem .45rem;border-radius:4px;border:1px solid {col};color:{col}'>{rodina}</span></td>"
            f"<td class='mono-num'><b>{prum:.4f}</b></td>"
            f"<td class='mono-num' style='color:{'#5fbf7a' if rozdil > 0 else '#e0674f'}'>{rozdil:+.4f}</td>"
            f"<td class='mono-num'>{st['ge2']}× ({st['ge2']/max(1,st['tahy'])*100:.1f} %)</td>"
            f"<td class='mono-num'>{st['ge3']}× ({st['ge3']/max(1,st['tahy'])*100:.2f} %)</td>"
            f"</tr>"
        )

    st_r = wf_stat["RND"]
    radky_zeb.append(
        f"<tr style='border-top:2px solid var(--panel-border);opacity:.8'>"
        f"<td class='mono-num'>–</td><td class='mono-num'><b>ETALON</b></td>"
        f"<td><b>Náhodný výběr (kontrola)</b><br><span style='font-size:.8em;color:var(--text-dim)'>Teoretický průměr 6 čísel ze 49 = 0,7347 trefy na tah.</span></td>"
        f"<td>Kontrola</td><td class='mono-num'>{rnd_prum:.4f}</td><td class='mono-num'>{rnd_prum - 0.7347:+.4f}</td>"
        f"<td class='mono-num'>{st_r['ge2']}× ({st_r['ge2']/max(1,st_r['tahy'])*100:.1f} %)</td>"
        f"<td class='mono-num'>{st_r['ge3']}× ({st_r['ge3']/max(1,st_r['tahy'])*100:.2f} %)</td></tr>"
    )

    html_karta_2 = f"""
  <section class="card">
    <h2>Celkový žebříček úspěšnosti všech 30 teorií (M01–M30)
      <span class="badge badge--good">vítěz: {vitez_kod} ({vitez_nazev})</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Porovnání všech 30 metod na naprosto stejných historických tazích (6 vybraných čísel proti skutečnému výsledku).
    </p>
    <div style="overflow-x:auto">
      <table>
        <thead><tr><th>#</th><th>Kód</th><th>Metoda a princip</th><th>Rodina</th><th>Průměr tref</th><th>Vs. teorie</th><th>2+ trefy</th><th>3+ trefy</th></tr></thead>
        <tbody>{''.join(radky_zeb)}</tbody>
      </table>
    </div>
  </section>
"""

    # --- 5. SESTAVENÍ HTML KARTY 3: SEGMENTOVÁ ANALÝZA SEDMIN (ROZDĚLENO NA 2 TABULKY) ---
    okno15_posl = draws[max(0, n - 15):]
    seg_vyskyt_15 = Counter(sedmina(c) for d in okno15_posl for c in d)
    ocek_15 = 15 * 6 / 7.0  # ~12.86 čísla na sedminu za 15 tahů

    top3_v_sedmine = {}
    for s in range(7):
        top3_v_sedmine[s] = sorted(range(s*7+1, (s+1)*7+1), key=lambda c: -ema150[c])[:3]

    radky_seg_stav = []
    radky_seg_prechody = []

    for s in range(7):
        rozsah = f"{s*7+1:02d}–{(s+1)*7:02d}"
        posl_s = max(last_seen[s*7+1:(s+1)*7+1])
        mezera_s = (n - 1) - posl_s
        vysk_15 = seg_vyskyt_15[s]
        rozdil_15 = vysk_15 - ocek_15
        stav_txt = "podchlazený (regrese ▲)" if rozdil_15 < -2.0 else ("přehřátý (útlum ▼)" if rozdil_15 > 2.0 else "v normě")
        stav_col = "#82c6eb" if rozdil_15 < -2.0 else ("#e0674f" if rozdil_15 > 2.0 else "var(--text-dim)")
        top_vlastni_txt = " · ".join(f"{c:02d}" for c in top3_v_sedmine[s])

        radky_seg_stav.append(
            f"<tr>"
            f"<td class='mono-num'><b>Sedmina {s+1} ({rozsah})</b></td>"
            f"<td class='mono-num'>{mezera_s} tahů</td>"
            f"<td class='mono-num'>{vysk_15}× <span style='font-size:.8em;opacity:.7'>(oček. {ocek_15:.1f}×)</span></td>"
            f"<td style='color:{stav_col};font-size:.85rem'>{stav_txt}</td>"
            f"<td class='mono-num'><b>{top_vlastni_txt}</b></td>"
            f"</tr>"
        )

        # Cílové sedminy a jejich konkrétní top 3 čísla
        naj_ob = max(range(7), key=lambda k: seg_trans_ob[s][k])
        naj_od = max(range(7), key=lambda k: seg_trans_cas["odpoledne"][s][k])
        naj_ve = max(range(7), key=lambda k: seg_trans_cas["vecer"][s][k])

        def cil_bunka(cil_s):
            c_rozsah = f"{cil_s*7+1:02d}–{(cil_s+1)*7:02d}"
            c_top = " · ".join(f"{c:02d}" for c in top3_v_sedmine[cil_s])
            return f"<b>Sedmina {cil_s+1} ({c_rozsah})</b><br><span style='font-size:.82em;color:#8ce0c4'>Top 3: {c_top}</span>"

        radky_seg_prechody.append(
            f"<tr>"
            f"<td class='mono-num'><b>Sedmina {s+1} ({rozsah})</b></td>"
            f"<td class='mono-num'>{cil_bunka(naj_ob)}</td>"
            f"<td class='mono-num'>{cil_bunka(naj_od)}</td>"
            f"<td class='mono-num'>{cil_bunka(naj_ve)}</td>"
            f"</tr>"
        )

    html_karta_3 = f"""
  <section class="card">
    <h2>Segmentová analýza (Sedminy 1–49) — stav bloků a přechody do dalších tahů
      <span class="badge badge--good">7 bloků × 7 čísel</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Rozdělení osudí na 7 bloků po 7 číslech. Pro přehlednost je analýza rozdělena na <b>aktuální stav samotného bloku</b>
      a na <b>přechody do cílových bloků</b> včetně konkrétních nejlepších čísel z cílové sedminy.
    </p>

    <div class="vysledek-nadpis" style="font-size:.95rem; margin-bottom:.4rem;">
      Tabulka A: Aktuální stav jednotlivých sedmin (výchozí bloky)
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th>Výchozí segment</th>
            <th>Mezera bloku</th>
            <th>Výskyt (posl. 15 tahů)</th>
            <th>Regresní stav</th>
            <th>Top 3 čísla uvnitř tohoto bloku (EMA 150)</th>
          </tr>
        </thead>
        <tbody>{''.join(radky_seg_stav)}</tbody>
      </table>
    </div>

    <div class="vysledek-nadpis" style="font-size:.95rem; margin:1.3rem 0 .4rem;">
      Tabulka B: Kam hra přeskakuje dál (cílové sedminy a jejich konkrétní čísla)
    </div>
    <p style="color:var(--text-dim); font-size:.82rem; margin:0 0 .6rem;">
      Najdi v levém sloupci sedminu, ze které padlo číslo v minulém tahu — vpravo uvidíš, do které cílové sedminy
      hra historicky nejčastěji přechází a jaká jsou <b>3 nejsilnější čísla přímo v této cílové sedmině</b>.
    </p>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th>Pokud padla výchozí sedmina</th>
            <th>Nejsilnější přímý přechod (t → t+1)</th>
            <th>Odpoledne → Odpoledne</th>
            <th>Večer → Večer</th>
          </tr>
        </thead>
        <tbody>{''.join(radky_seg_prechody)}</tbody>
      </table>
    </div>
  </section>
"""

    # --- 6. SESTAVENÍ HTML KARTY 4: AUTOMATICKÉ ROZPISY KOMBI PLUS (M06 + R1-R14) ---
    def vytvor_tabulku_rozpisu(nazev_ciloveho_tahu, zdroj_prima, zdroj_stejny, cil_cas):
        kand = vygeneruj_kandidaty(n - 1, zdroj_prima, zdroj_stejny, cil_cas, plny_pocet=15)
        
        vedouci_seg = sorted(range(7), key=lambda s: -sum(seg_trans_ob[sedmina(a)][s] for a in zdroj_prima))[:3]
        s_pools = [[c for c in range(s*7+1, (s+1)*7+1) if c in kand["M25"]] or sorted(range(s*7+1, (s+1)*7+1), key=lambda c: -ema150[c]) for s in vedouci_seg]
        
        # Bezpečné doplnění na min. 3 čísla v každém ze 3 vedoucích bloků
        for idx_sp in range(3):
            s_id = vedouci_seg[idx_sp]
            vse_v_s = sorted(range(s_id*7+1, (s_id+1)*7+1), key=lambda c: -ema150[c])
            for c_add in vse_v_s:
                if c_add not in s_pools[idx_sp]:
                    s_pools[idx_sp].append(c_add)

        r12_skupiny = [
            ("T", sorted([s_pools[0][0], s_pools[1][0], s_pools[2][0]]), []),
            ("T", sorted([s_pools[0][1], s_pools[1][1], s_pools[2][1]]), []),
            ("D", sorted(kand["M26"][:2]), []),
            ("S", [kand["M28"][0]], []),
        ]

        r13_skupiny = [
            ("T", sorted(s_pools[0][:3]), []),
            ("T", sorted(s_pools[1][:3]), []),
            ("D", sorted(s_pools[2][:2]), []),
            ("S", [kand["M27"][0]], []),
        ]

        definice_rozpisu = [
            ("M06", "Společné výskyty (6 čísel)", "M06", "Čísla nejčastěji tažená společně s minulým tahem (1×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand["M06"][:6], co_mat, (3, 2, 1))),
            ("R1", f"Vítěz žebříčku ({vitez_kod} · 9 čísel)", vitez_kod, f"Sestaveno z historicky nejúspěšnější metody {vitez_nazev} (2×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand[vitez_kod][:9], co_mat, (3, 3, 2, 1))),
            ("R2", "Vážený konsenzus (9 čísel)", "M07", "Největší shoda napříč všemi 30 metodami vážená přesností (2×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand["M07"][:9], co_mat, (3, 3, 2, 1))),
            ("R3", "Strukturální mix (9 čísel)", "M08 (M01 + M05 + M03)", "Kombinace HOT trojic, přechodové dvojice a COLD sóla (2×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand["M08"][:9], co_mat, (3, 3, 2, 1))),
            ("R4", "Kompaktní inverzní regrese (7 čísel)", "M13", "Úsporný rozpis ze spících favoritů (2×T + 1×S).",
             _sestav_skupiny_kombi(kand["M13"][:7], co_mat, (3, 3, 1))),
            ("R5", "Široký rozpis s bankovními čísly (12 unikátních čísel)", "M07 + M01", "Pokrytí 12 čísel se 2 bankovními čísly (★) opakovanými max 2× (3×T + 2×D + 1×S).",
             _sestav_skupiny_kombi(kand["M07"][:12], co_mat, (3, 3, 3, 2, 2, 1), bankovni=2)),
            ("R6", "EMA kombinovaný profil (9 čísel)", "M15–M18 + M25", "Spojení krátké, střední, dlouhé i celohistorické EMA (2×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand["M25"][:9], co_mat, (3, 3, 2, 1))),
            ("R7", "Krátkodobá EMA N=50 (8 čísel)", "M15", "Aktuální vlna posledních týdnů v kompaktní sestavě (2×T + 1×D).",
             _sestav_skupiny_kombi(kand["M15"][:8], co_mat, (3, 3, 2))),
            ("R8", "Střednědobá EMA N=150 + Přechody (10 čísel)", "M16 + M05", "Půlroční trend doplněný o přímé přechody z minulého tahu (2×T + 2×D).",
             _sestav_skupiny_kombi(list(dict.fromkeys(kand["M16"][:6] + kand["M05"][:6]))[:10], co_mat, (3, 3, 2, 2))),
            ("R9", "Přechody stejného času dne (9 čísel)", "M19", "Oddělený řetězec Odpoledne → Odpoledne / Večer → Večer (2×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand["M19"][:9], co_mat, (3, 3, 2, 1))),
            ("R10", "Optimalizátor krytí 1–2 tref (10 čísel)", "M20 + M22", "4× Sólo pro okamžitou výhru při 1 trefě + 1× Trojice + 1× Dvojice.",
             _sestav_skupiny_kombi(kand["M22"][:10], co_mat, (3, 2, 1, 1, 1, 1))),
            ("R11", "Pravděpodobnostní Bayes EMA profil (9 čísel)", "M23 + M24", "Celá 25letá historie vyhlazená o aktuální EMA momentum (2×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand["M23"][:9], co_mat, (3, 3, 2, 1))),
            ("R12", "Segmenty: Křížový rozpis sedmin (9 čísel)", "M26 + M27", "Každá trojice bere 1 číslo ze 3 nejaktivnějších sedmin (rovnoměrné pokrytí).",
             r12_skupiny),
            ("R13", "Segmenty: Blokový rozpis sedmin (9 čísel)", "M26 + M28", "Každá trojice složena uvnitř jedné sedminy + dvojice a sólo.",
             r13_skupiny),
            ("R14", "Teplotní segmentový mix (9 čísel)", "M29", "Vyvážené spojení Horkého, Neutrálního a Spícího segmentu (2×T + 1×D + 1×S).",
             _sestav_skupiny_kombi(kand["M29"][:9], co_mat, (3, 3, 2, 1))),
        ]

        radky = []
        for kod_r, nazev_r, vazba, popis_r, sk in definice_rozpisu:
            radky.append(
                f"<tr>"
                f"<td class='mono-num'><b>{kod_r}</b></td>"
                f"<td><b>{nazev_r}</b><br>"
                f"<span style='font-size:.78em;color:#82c6eb'>Vazba: {vazba}</span> · "
                f"<span style='font-size:.78em;color:var(--text-dim)'>{popis_r}</span></td>"
                f"<td>{_format_skupiny_html(sk)}</td>"
                f"</tr>"
            )

        zdroj_txt = f"přímý tah: {' · '.join(f'{c:02d}' for c in sorted(zdroj_prima))} | stejný čas: {' · '.join(f'{c:02d}' for c in sorted(zdroj_stejny))}"
        return f"""
    <div class="vysledek-nadpis" style="margin-top:1.4rem;font-size:1rem;">
      {nazev_ciloveho_tahu} <span style="font-size:.8em;color:var(--text-dim);font-weight:400">({zdroj_txt})</span>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead><tr><th style="width:65px">Kód</th><th style="width:45%">Varianta a vazba na teorie</th><th>Doporučené skupiny pro Maxa Kombi Plus</th></tr></thead>
        <tbody>{''.join(radky)}</tbody>
      </table>
    </div>
"""

    tab_odp = vytvor_tabulku_rozpisu("A) Návrhy rozpisů pro příští ODPOLEDNÍ tah", posl_vec_tah, posl_odp_tah, "odpoledne")
    tab_vec = vytvor_tabulku_rozpisu("B) Návrhy rozpisů pro příští VEČERNÍ tah", posl_odp_tah, posl_vec_tah, "vecer")

    html_karta_4 = f"""
  <section class="card">
    <h2>Automatické návrhy rozpisů pro Maxa Kombi Plus (M06 a R1–R14)
      <span class="badge badge--good">odpolední i večerní varianta</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Hotové rozpisy pro Maxa Kombi Plus rozdělené podle cílového losování. Využívají jak přímou návaznost z bezprostředně předchozího tahu,
      tak oddělené časové řetězce a segmentaci do sedmin.
    </p>
    {tab_odp}
    {tab_vec}
  </section>
"""

    # --- 7. SESTAVENÍ HTML KARTY 5: KONKRÉTNÍ ČÍSLA Z TURNAJE STRATEGIÍ (T1-T5) ---
    def vytvor_turnaj_predikce(nazev_tahu, zdroj_tah):
        hot8 = sorted(range(1, 50), key=lambda c: (-freq_all[c], c))[:8]
        cold8 = sorted(range(1, 50), key=lambda c: (last_seen[c], c))[:8]
        hybrid8 = list(dict.fromkeys(hot8[:4] + cold8[:4]))
        for c in hot8 + cold8:
            if len(hybrid8) < 8 and c not in hybrid8:
                hybrid8.append(c)
        strukt8 = sorted(range(1, 50), key=lambda c: (-sum(co_mat[c]), c))[:8]

        por_hot = {c: i for i, c in enumerate(sorted(range(1, 50), key=lambda c: (-freq_all[c], c)))}
        por_cold = {c: i for i, c in enumerate(sorted(range(1, 50), key=lambda c: (last_seen[c], c)))}
        por_trans = {c: i for i, c in enumerate(sorted(range(1, 50), key=lambda c: (-sum(trans_ob[a][c] for a in zdroj_tah), c)))}
        ks8 = sorted(range(1, 50), key=lambda c: (por_hot[c] + por_cold[c] + por_trans[c], c))[:8]

        turnaj_polozky = [
            ("T1", "Strukturovaná", "Nejsilnější vazby celé historie (1×T + 2×D + 1×S).", strukt8),
            ("T2", "Čistě HOT", "8 absolutně nejčastějších čísel celé 25leté historie.", hot8),
            ("T3", "Čistě COLD", "8 nejdéle nepadlých čísel (nejdelší aktuální mezery).", cold8),
            ("T4", "Hybrid HOT + COLD", "4 nejčastější + 4 nejdéle nepadlá čísla.", hybrid8),
            ("T5", "Kitchen Sink", "Součet pořadí: frekvence + mezera + přechod po minulém tahu.", ks8),
        ]

        radky_t = []
        for tkod, tnazev, tpopis, osm in turnaj_polozky:
            osm_txt = " · ".join(f"<b>{c:02d}</b>" for c in sorted(osm))
            sk_kombi = _sestav_skupiny_kombi(osm, co_mat, (3, 2, 2, 1))
            radky_t.append(
                f"<tr>"
                f"<td class='mono-num'><b>{tkod}</b></td>"
                f"<td><b>{tnazev}</b><br><span style='font-size:.78em;color:var(--text-dim)'>{tpopis}</span></td>"
                f"<td class='mono-num'>{osm_txt}</td>"
                f"<td>{_format_skupiny_html(sk_kombi)}</td>"
                f"</tr>"
            )
        return f"""
    <div class="vysledek-nadpis" style="margin-top:1.2rem;font-size:.95rem;">{nazev_tahu}</div>
    <div style="overflow-x:auto">
      <table>
        <thead><tr><th style="width:55px">Kód</th><th style="width:32%">Strategie z turnaje</th><th style="width:26%">Vybraná osmička (8 čísel)</th><th>Rozklad do skupin Kombi Plus</th></tr></thead>
        <tbody>{''.join(radky_t)}</tbody>
      </table>
    </div>
"""

    t_odp_html = vytvor_turnaj_predikce("A) Turnajové predikce pro příští ODPOLEDNÍ tah", posl_vec_tah)
    t_vec_html = vytvor_turnaj_predikce("B) Turnajové predikce pro příští VEČERNÍ tah", posl_odp_tah)

    html_karta_5 = f"""
  <section class="card">
    <h2>Konkrétní čísla z Turnaje strategií (T1–T5) — predikce osmiček a rozklad do skupin
      <span class="badge badge--good">přímý výstup ze zpětného testu</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Konkrétní výběry 8 čísel ze všech 5 aktivních strategií Turnaje strategií včetně automatického rozkladu
      do sázkových skupin pro Maxa Kombi Plus (1× Trojice + 2× Dvojice + 1× Sólo).
    </p>
    {t_odp_html}
    {t_vec_html}
  </section>
"""

    print(f" -> Walk-forward žebříček M01–M30 hotov. Vítěz: {vitez_kod} ({vitez_nazev}) s průměrem {zebricek[0][0]:.4f} trefy/tah.")

    # --- KRIZOVY KONSENZUS 10 SEKCI ---
    def _vytvor_konsenzus_10(nazev_cil, zdroj_prima, zdroj_stejny, cil_cas):
        kand_k = vygeneruj_kandidaty(n - 1, zdroj_prima, zdroj_stejny, cil_cas, plny_pocet=12)
        body_k = Counter()
        zdroje_k = {c: [] for c in range(1, 50)}
        def _hlas(lst, vaha, nazev_sekce):
            for c in lst:
                if 1 <= c <= 49:
                    body_k[c] += vaha
                    if nazev_sekce not in zdroje_k[c]:
                        zdroje_k[c].append(nazev_sekce)
        _hlas(kand_k['M19'][:6], 2.5, '11. Markov (stejny cas)')
        _hlas(kand_k['M05'][:6], 2.5, '12. Prime prechody')
        _hlas(list(ziskej_am(posl_odp_tah, trans_ob)), 2.5, '28. Rozbor posl. odpoledniho')
        _hlas(list(ziskej_am(posl_vec_tah, trans_ob)), 3.0, '29. Rozbor posl. vecerniho')
        _hlas(kand_k['M26'][:6], 2.0, '32. Tabulka B (Cilove sedminy)')
        _hlas(kand_k['M06'][:6], 2.0, '33. Rozpis M06 (Spolecne)')
        _hlas(kand_k['M16'][:8], 2.5, '33. Rozpis R1 (EMA 150)')
        _hlas(kand_k['M07'][:8], 2.5, '33. Rozpis R2 (Konsenzus)')
        _hlas(kand_k['M01'][:8], 2.0, '34. Turnaj (Ciste HOT)')
        _hlas(kand_k['M22'][:8], 2.5, '34. Turnaj (Kitchen Sink)')
        _hlas(kand_k['M03'][:6], 2.0, '26+37. Mezery / Gap tlak')
        _hlas(kand_k['M25'][:8], 2.5, '42. Souhrn hlasovani (EMA profil)')
        top10_k = body_k.most_common(10)
        top10_cisla = [c for c, _ in top10_k]
        radky_k = []
        for por, (c, sc) in enumerate(top10_k, 1):
            gap_c = (n - 1) - last_seen[c]
            p_est = (0.40 * (freq_all[c] / max(1, n)) + 0.35 * ema1000[c] + 0.25 * ema50[c]) * 100
            zdr_str = ' · '.join(zdroje_k[c])
            radky_k.append(f'<tr><td class="mono-num"><b>{por}.</b></td><td class="mono-num"><b style="font-size:1.05em;color:#ffd54f">{c:02d}</b></td><td class="mono-num"><b>{len(zdroje_k[c])} / 10 sekci</b> ({sc:.1f} b.)</td><td class="mono-num">{p_est:.2f} %</td><td class="mono-num">{gap_c} tahu</td><td style="font-size:.8em;color:var(--text-dim)">{zdr_str}</td></tr>')
        sk_kombi = _sestav_skupiny_kombi(top10_cisla, co_mat, (3, 3, 2, 1, 1))
        return f'<div class="vysledek-nadpis" style="margin-top:1.3rem;font-size:1rem;">{nazev_cil}</div><div style="margin:.4rem 0 .8rem;padding:.6rem .8rem;background:rgba(255,213,79,0.08);border:1px solid rgba(255,213,79,0.35);border-radius:8px;"><span style="font-size:.85rem;color:#ffe082;font-weight:600;">Doporucene slozeni Kombi Plus z prunikove desitky: </span>{_format_skupiny_html(sk_kombi)}</div><div style="overflow-x:auto"><table><thead><tr><th>#</th><th>Cislo</th><th>Shoda napric sekcemi</th><th>EMA pravdep.</th><th>Mezera</th><th>Zastoupeni v konkretnich sekcich</th></tr></thead><tbody>{''.join(radky_k)}</tbody></table></div>'
    html_karta_konsenzus10 = (
        '<section class="card">'
        '<h2>Krizovy konsenzus 10 sledovanych sekci - nejcastejsi a nejpravdepodobnejsi cisla <span class="badge badge--good">prunik 10 sekci reportu</span></h2>'
        '<p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">Automaticky prunik napric 10 sledovanymi sekcemi (Markov odp/vec, Prechody, Max gap, Rozbory poslednich tahu, Tabulka B, Rozpisy M06 a R1-R14, Turnaj, Mezery, Hlasovani).</p>'
        + _vytvor_konsenzus_10('A) Prunikova desitka pro pristi ODPOLEDNI tah', posl_vec_tah, posl_odp_tah, 'odpoledne')
        + _vytvor_konsenzus_10('B) Prunikova desitka pro pristi VEČERNI tah', posl_odp_tah, posl_vec_tah, 'vecer')
        + '</section>'
    )
    # --- DOPLNĚK: KŘÍŽOVÝ KONSENZUS 10 SLEDOVANÝCH SEKCÍ (VYVÁŽENÉ VÁHY) ---
    def _vypocet_konsenzus_10(zdroj_prima, zdroj_stejny, cil_cas, nadpis_tahu):
        kand_loc = vygeneruj_kandidaty(n - 1, zdroj_prima, zdroj_stejny, cil_cas, plny_pocet=15)
        body_k = Counter()
        zdroje_k = {c: [] for c in range(1, 50)}

        def _hlas(lst, vaha, nazev_sekce):
            for idx_h, c in enumerate(lst):
                if 1 <= c <= 49:
                    body_k[c] += vaha * (1.0 - idx_h * 0.05)
                    if nazev_sekce not in zdroje_k[c]:
                        zdroje_k[c].append(nazev_sekce)

        # 1. Markov a přechody + rozbory posledních tahů
        _hlas(kand_loc["M05"][:6], 2.8, "Markov přímý")
        _hlas(kand_loc["M19"][:6], 2.8, "Přechody stejný čas")
        _hlas(list(ziskej_am(posl_vec_tah, trans_ob)), 3.2, "Rozbor posl. večera")
        _hlas(list(ziskej_am(posl_odp_tah, trans_ob)), 2.8, "Rozbor posl. odpoledne")

        # 2. Tabulka B: Cílové sedminy
        cil_seg_c = []
        for a in zdroj_prima:
            cs = max(range(7), key=lambda k: seg_trans_ob[sedmina(a)][k])
            cil_seg_c.extend(sorted(range(cs * 7 + 1, (cs + 1) * 7 + 1), key=lambda x: -ema150[x])[:2])
        _hlas(list(dict.fromkeys(cil_seg_c))[:8], 2.2, "Cílové sedminy (Tab. B)")

        # 3. Mezery čísel / Gap tlak + Regresní pojistka (posíleno pro sóla)
        gapy_akt = {c: (n - 1) - last_seen[c] for c in range(1, 50)}
        _hlas(sorted(range(1, 50), key=lambda x: -gapy_akt[x])[:6], 4.5, "Mezery / Gap tlak")
        _hlas(kand_loc["M13"][:6], 2.2, "Inverzní regrese (M13)")
        _hlas(kand_loc["M03"][:5], 2.0, "Turnaj COLD (M03)")

        # 4. Rozpisy M06 + R1–R14 a Turnajové predikce (sjednocená váha EMA)
        for mk in ("M06", "M07", "M15", "M16", "M22", "M23", "M25"):
            _hlas(kand_loc[mk][:8], 0.9, f"Rozpis {mk}")
        _hlas(kand_loc["M08"][:8], 2.0, "Turnaj Hybrid")
        _hlas(kand_loc["M22"][:8], 2.6, "Turnaj Kitchen Sink")

        top10 = body_k.most_common(10)
        top10_cisla = [c for c, _ in top10]

        radky_t = []
        for por, (cis, sk) in enumerate(top10, 1):
            p_odhad = (0.40 * (freq_all[cis] / max(1, n)) + 0.35 * ema1000[cis] + 0.25 * ema50[cis]) * 100
            f100_c = sum(1 for d in draws[max(0, n - 100):] if cis in d)
            zdr_s = " · ".join(zdroje_k[cis])
            radky_t.append(
                f"<tr>"
                f"<td class='mono-num'><b>{por}.</b></td>"
                f"<td class='mono-num'><b style='font-size:1.08em;color:#ffd54f'>{cis:02d}</b></td>"
                f"<td class='mono-num'><b>{len(zdroje_k[cis])} / 10</b> ({sk:.1f} b.)</td>"
                f"<td class='mono-num'>{p_odhad:.2f} %</td>"
                f"<td class='mono-num'>{gapy_akt[cis]} tahů</td>"
                f"<td class='mono-num'>{f100_c}×</td>"
                f"<td style='font-size:.82em;color:var(--text-dim)'>{zdr_s}</td>"
                f"</tr>"
            )

        sk_kombi = _sestav_skupiny_kombi(top10_cisla, co_mat, (3, 3, 2, 1, 1))
        return f"""
    <div class="vysledek-nadpis" style="margin-top:1.3rem;font-size:1rem;">{nadpis_tahu}</div>
    <div style="margin:.4rem 0 .8rem;">
      <span style="font-size:.84rem;color:var(--text-dim);margin-right:.5rem;">Doporučené složení Kombi Plus z průnikové desítky:</span>
      {_format_skupiny_html(sk_kombi)}
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th style="width:45px">#</th>
            <th style="width:65px">Číslo</th>
            <th style="width:135px">Shoda sekcí</th>
            <th style="width:110px">EMA Pravděp.</th>
            <th style="width:105px">Aktuální gap</th>
            <th style="width:95px">Posl. 100</th>
            <th>Hlavní opora v reportu</th>
          </tr>
        </thead>
        <tbody>{''.join(radky_t)}</tbody>
      </table>
    </div>
"""

    tab_k10_odp = _vypocet_konsenzus_10(posl_vec_tah, posl_odp_tah, "odpoledne", "A) Křížový průnik 10 sekcí pro příští ODPOLEDNÍ tah")
    tab_k10_vec = _vypocet_konsenzus_10(posl_odp_tah, posl_vec_tah, "vecer", "B) Křížový průnik 10 sekcí pro příští VEČERNÍ tah")

    html_karta_konsenzus10 = f"""
  <section class="card">
    <h2>Křížový konsenzus 10 sledovaných sekcí — vyvážené váhy (EMA + Přechody + Gapy)
      <span class="badge badge--good">syntéza 10 sekcí · odpoledne i večer</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Automatický vážený průnik 10 klíčových sekcí reportu se zesílenou regresní pojistkou dlouhých mezer (gapů)
      a sjednocenou vahou EMA trendů.
    </p>
    {tab_k10_odp}
    {tab_k10_vec}
  </section>
"""

    return (html_karta_1 + html_karta_2 + html_karta_3 + html_karta_4 + html_karta_5) + html_karta_konsenzus10

