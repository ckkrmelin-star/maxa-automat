import math
import random
from collections import Counter
from itertools import combinations


def _sestav_tikety_z_poolu(kandidati, pocet_cisel=6):
    pool = []
    for c in kandidati:
        if 1 <= c <= 49 and c not in pool:
            pool.append(c)
    if len(pool) < 6:
        return []
    if pocet_cisel == 6:
        return [sorted(pool[:6])]
    if pocet_cisel == 7:
        return [list(c) for c in combinations(sorted(pool[:7]), 6)]
    if pocet_cisel == 8:
        b = sorted(pool[:8])
        return [
            sorted([b[0], b[1], b[2], b[3], b[4], b[5]]),
            sorted([b[0], b[1], b[2], b[3], b[6], b[7]]),
            sorted([b[0], b[1], b[4], b[5], b[6], b[7]]),
            sorted([b[2], b[3], b[4], b[5], b[6], b[7]]),
        ]
    b = sorted(pool[:10])
    return [
        sorted([b[0], b[1], b[2], b[3], b[4], b[5]]),
        sorted([b[0], b[1], b[2], b[6], b[7], b[8]]),
        sorted([b[0], b[3], b[4], b[6], b[7], b[9]]),
        sorted([b[1], b[3], b[5], b[6], b[8], b[9]]),
        sorted([b[2], b[4], b[5], b[7], b[8], b[9]]),
        sorted([b[0], b[1], b[5], b[7], b[8], b[9]]),
    ]


def _format_sloupce_html(sloupce):
    if not sloupce:
        return "<span style='color:#94a3b8'>Nedostatek dat</span>"
    casti = []
    for idx, sl in enumerate(sloupce, 1):
        c_str = " · ".join(f"{c:02d}" for c in sl)
        casti.append(
            f"<span style='display:inline-block;padding:.22rem .55rem;border-radius:6px;"
            f"margin:.15rem .3rem .15rem 0;font-family:monospace;font-size:.84rem;"
            f"background:rgba(2,132,199,0.18);border:1px solid #0284c7;color:#7dd3fc;'>"
            f"<b>Sl.{idx}:</b> {c_str} <small style='opacity:.75'>(Σ {sum(sl)})</small></span>"
        )
    return "".join(casti)


def ziskej_pokrocila_data_sportka(draws, times, dates, warmup=1000):
    n = len(draws)
    if n <= warmup + 100:
        return {"html": "", "ml_top10": {}, "rozpisy": {}, "w_popis": "", "ml_prum": 0.0}

    print("[STAV] Sportka pokr. 1: Korelacni matice nezavislosti rodin metod...")

    freq_all = [0] * 50
    last_seen = [-1] * 50
    trans = [[0] * 50 for _ in range(50)]
    ema50 = [6 / 49.0] * 50
    ema150 = [6 / 49.0] * 50
    a50, a150 = 2 / 51.0, 2 / 151.0

    rodiny_nazvy = [
        "HOT (historie)",
        "EMA 150 (trend)",
        "COLD (mezery)",
        "Markov (prechod)",
        "Sedminy (bloky)",
    ]
    shody = {r1: {r2: [] for r2 in rodiny_nazvy} for r1 in rodiny_nazvy}

    for t in range(n - 1):
        tah = draws[t]
        s_tah = set(tah)
        for c in tah:
            freq_all[c] += 1
            last_seen[c] = t
        for c in range(1, 50):
            x = 1.0 if c in s_tah else 0.0
            ema50[c] = a50 * x + (1 - a50) * ema50[c]
            ema150[c] = a150 * x + (1 - a150) * ema150[c]
        if t >= 1:
            for a in draws[t - 1]:
                for b in tah:
                    trans[a][b] += 1

        if t >= warmup and t % 5 == 0:
            tipy = {
                "HOT (historie)": set(sorted(range(1, 50), key=lambda c: (-freq_all[c], c))[:8]),
                "EMA 150 (trend)": set(sorted(range(1, 50), key=lambda c: (-ema150[c], c))[:8]),
                "COLD (mezery)": set(sorted(range(1, 50), key=lambda c: (last_seen[c], c))[:8]),
                "Markov (prechod)": set(sorted(range(1, 50), key=lambda c: (-sum(trans[a][c] for a in tah), c))[:8]),
                "Sedminy (bloky)": set(
                    [sorted([s * 7 + i + 1 for i in range(7)], key=lambda c: -ema50[c])[0] for s in range(7)]
                    + [sorted(range(1, 50), key=lambda c: -ema50[c])[0]]
                ),
            }
            for m1 in rodiny_nazvy:
                for m2 in rodiny_nazvy:
                    prunik = len(tipy[m1] & tipy[m2])
                    sjednoceni = len(tipy[m1] | tipy[m2])
                    shody[m1][m2].append((prunik / sjednoceni) * 100.0 if sjednoceni else 0.0)

    hlavicka_k1 = "<th>Metoda</th>" + "".join(f"<th style='text-align:center'>{m}</th>" for m in rodiny_nazvy)
    radky_kor = []
    for m1 in rodiny_nazvy:
        bunky = []
        for m2 in rodiny_nazvy:
            val = sum(shody[m1][m2]) / max(1, len(shody[m1][m2]))
            if m1 == m2:
                st = "background:rgba(127,127,127,0.15);font-weight:600"
            elif val < 15.0:
                st = "background:rgba(95,191,122,0.18);color:#8ce0c4"
            elif val > 35.0:
                st = "background:rgba(232,147,74,0.18);color:#f3b078"
            else:
                st = ""
            bunky.append(f"<td class='mono-num' style='text-align:center;{st}'>{val:.1f} %</td>")
        radky_kor.append(f"<tr><td><b>{m1}</b></td>{''.join(bunky)}</tr>")

    html_krok1 = f"""
  <section class="card">
    <h2>Korelacni matice nezavislosti rodin metod (prumerny prekryv tipu)
      <span class="badge badge--good">Krok 1 · kontrola duplicity hlasu</span>
    </h2>
    <p style="color:#94a3b8; font-size:.85rem; margin:0 0 1rem;">
      Ukazuje prekryv metod pri vyberu top 8 cisel (Jaccardova shoda v %).
      <b>Zelene (&lt; 15 %):</b> vysoce nezavisle metody vhodne ke kombinovani do sloupcu Sportky.
    </p>
    <div style="overflow-x:auto">
      <table><thead><tr>{hlavicka_k1}</tr></thead><tbody>{''.join(radky_kor)}</tbody></table>
    </div>
  </section>
"""

    print("[STAV] Sportka pokr. 2: Trenuji ML logistickou regresi (L2, 7 priznaku) a FFT...")

    w = [-1.96, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    l2_reg = 0.0025

    last_ml = [-1] * 50
    ema50_ml = [6 / 49.0] * 50
    ema1000_ml = [6 / 49.0] * 50
    trans_ob_ml = [[0] * 50 for _ in range(50)]
    trans_cas_ml = {
        "1. tah": [[0] * 50 for _ in range(50)],
        "2. tah": [[0] * 50 for _ in range(50)],
    }
    last_idx_cas = {"1. tah": -1, "2. tah": -1}
    a50_m, a1000_m = 2 / 51.0, 2 / 1001.0
    fft_cache = [0.0] * 50

    def _aktualizuj_fft(koncovy_idx):
        zac = max(0, koncovy_idx - 255)
        okno = draws[zac:koncovy_idx + 1]
        m_len = len(okno)
        if m_len < 32:
            return
        for c in range(1, 50):
            sig = [1.0 if c in d else 0.0 for d in okno]
            prum = sum(sig) / m_len
            sig_c = [v - prum for v in sig]
            tot_pow = sum(v * v for v in sig_c) or 1.0
            best_score = 0.0
            for k in range(3, m_len // 4):
                ang = 2.0 * math.pi * k / m_len
                re_p = sum(sig_c[ti] * math.cos(ang * ti) for ti in range(m_len))
                im_p = sum(sig_c[ti] * math.sin(ang * ti) for ti in range(m_len))
                pw = (re_p * re_p + im_p * im_p) / (m_len * tot_pow)
                faze = math.atan2(-im_p, re_p)
                vrchol = math.cos(2.0 * math.pi * k + faze)
                sc = pw * (1.0 + vrchol)
                if sc > best_score:
                    best_score = sc
            fft_cache[c] = best_score

    def _sigmoid(z):
        if z < -20.0:
            return 0.0
        if z > 20.0:
            return 1.0
        return 1.0 / (1.0 + math.exp(-z))

    def _priznaky(t_idx, ref_prima, ref_stejny, prev_tah, cil_cas):
        seg_cnt = Counter((x - 1) // 7 for x in ref_prima)
        if prev_tah:
            seg_cnt.update((x - 1) // 7 for x in prev_tah)
        max_tr = max((sum(trans_ob_ml[a][c] for a in ref_prima) for c in range(1, 50)), default=1) or 1
        mat_s = trans_cas_ml.get(cil_cas, trans_ob_ml)
        max_ts = max((sum(mat_s[a][c] for a in ref_stejny) for c in range(1, 50)), default=1) or 1

        feats = {}
        for c in range(1, 50):
            x1 = (ema50_ml[c] - (6 / 49.0)) * 10.0
            x2 = (ema1000_ml[c] - (6 / 49.0)) * 20.0
            gap_c = min(40, t_idx - last_ml[c]) / 20.0 - 0.4
            mk_ob = (sum(trans_ob_ml[a][c] for a in ref_prima) / max_tr) - 0.5
            mk_cs = (sum(mat_s[a][c] for a in ref_stejny) / max_ts) - 0.5
            fft_c = fft_cache[c] * 5.0
            dz_c = -1.0 if seg_cnt[(c - 1) // 7] >= 4 else 0.2
            feats[c] = [1.0, x1, x2, gap_c, mk_ob, mk_cs, fft_c, dz_c]
        return feats

    ml_hits, ml_tests = 0, 0

    for t in range(n - 1):
        tah = draws[t]
        prev = draws[t - 1] if t >= 1 else []
        s_tah = set(tah)
        cas_t = times[t] if t < len(times) else None

        for c in tah:
            last_ml[c] = t
        for c in range(1, 50):
            val = 1.0 if c in s_tah else 0.0
            ema50_ml[c] = a50_m * val + (1 - a50_m) * ema50_ml[c]
            ema1000_ml[c] = a1000_m * val + (1 - a1000_m) * ema1000_ml[c]
        if t >= 1:
            for a in prev:
                for b in tah:
                    trans_ob_ml[a][b] += 1
        if cas_t in ("1. tah", "2. tah"):
            pi = last_idx_cas[cas_t]
            if pi >= 0:
                for a in draws[pi]:
                    for b in tah:
                        trans_cas_ml[cas_t][a][b] += 1
            last_idx_cas[cas_t] = t

        if t >= 128 and t % 32 == 0:
            _aktualizuj_fft(t)

        if t >= 200:
            cil_cas_next = times[t + 1] if (t + 1) < len(times) else "2. tah"
            idx_st = last_idx_cas.get(cil_cas_next, -1)
            ref_st = draws[idx_st] if idx_st >= 0 else tah
            feats_t = _priznaky(t, tah, ref_st, prev, cil_cas_next)
            dalsi_set = set(draws[t + 1])

            lr_akt = 0.015 / (1.0 + t / 15000.0)
            probs = {}
            for c in range(1, 50):
                fx = feats_t[c]
                z = sum(wi * xi for wi, xi in zip(w, fx))
                p_hat = _sigmoid(z)
                probs[c] = p_hat
                y = 1.0 if c in dalsi_set else 0.0
                err = y - p_hat
                w[0] += lr_akt * err
                for j in range(1, 8):
                    w[j] += lr_akt * (err * fx[j] - l2_reg * w[j])

            serazene_c = sorted(range(1, 50), key=lambda c: (-probs[c], c))
            if t >= warmup:
                ml_hits += len(set(serazene_c[:6]) & dalsi_set)
                ml_tests += 1
    ml_prum = ml_hits / max(1, ml_tests)
    return {"html": html_krok1, "w_popis": "EMA + Markov + Gap", "ml_prum": round(ml_prum, 4), "ml_top10": {}, "rozpisy": {}}

def vyhodnot_rozbor_sportka(draws, times, warmup=1000):
    n = len(draws)
    if n <= warmup + 50:
        return ""

    print("[STAV] Sportka pokr. 3: Zpetna uspesnost a zebricek 30 metod (M01-M30)...")

    trans_ob = [[0] * 50 for _ in range(50)]
    trans_cas = {
        "1. tah": [[0] * 50 for _ in range(50)],
        "2. tah": [[0] * 50 for _ in range(50)],
    }
    posl_idx_cas = {"1. tah": -1, "2. tah": -1}

    def novy_stav():
        return {"tahy": 0, "trefy_hist": {k: 0 for k in range(7)}, "soucet_tref": 0, "soucet_ocek": 0.0, "soucet_tipu": 0}

    st_ob = novy_stav()
    st_cas = {"1. tah": novy_stav(), "2. tah": novy_stav()}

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

    metody_meta = [
        ("M01", "Ciste HOT (cela historie)", "Frekvencni", "6 nejcastejsich cisel z cele historie Sportky."),
        ("M02", "HOT okno 100", "Frekvencni", "6 nejcastejsich cisel v poslednich 100 tazich."),
        ("M03", "Ciste COLD (nejdelsi mezery)", "Mezery", "6 cisel, ktera nepadla nejdelsi dobu."),
        ("M04", "Strukturovana (vazby)", "Strukturalni", "6 cisel s nejsilnejsimi spolecnymi vazbami."),
        ("M05", "Markovuv retezec (primy)", "Prechodove", "Nejsilnejsi naslednici (a -> m) v dalsim tahu."),
        ("M06", "Spolecne vyskyty", "Prechodove", "6 cisel nejcasteji padajicich s minulym tahem."),
        ("M07", "Vazeny konsenzus", "Kombinovane", "Bodovy soucet napric metodami vazeny presnosti."),
        ("M08", "Strukturalni mix", "Kombinovane", "Kombinace HOT, prechodovych a COLD cisel."),
        ("M09", "Prunik HOT a Spolecne", "Kombinovane", "Cisla silna v frekvenci i spolecnem vyskytu."),
        ("M10", "Monte Carlo stabilita", "Strukturalni", "Nejstabilnejsi cisla podle vazeneho rozptylu."),
        ("M11", "Delta system (rozestupy)", "Strukturalni", "Vyber podle typickych mezer (~7) mezi cisly."),
        ("M12", "Sekcni rotace (Sedminy)", "Strukturalni", "Zastupci ze sedmin zaostavajicich za prumerem."),
        ("M13", "Inverzni regrese", "Mezery", "Spici favoriti s utlumem v posl. 80 tazich."),
        ("M14", "Pozicni filtr (1.-6. pozice)", "Strukturalni", "Kandidati podle strednich hodnot poradi."),
        ("M15", "EMA kratka (N=50)", "EMA trendy", "Exponencialni prumer pro posledni tydny."),
        ("M16", "EMA stredni (N=150)", "EMA trendy", "Strednedoby exponencialni trend."),
        ("M17", "EMA dlouha (N=1 000)", "EMA trendy", "Vicelety exponencialni trend."),
        ("M18", "EMA celohistoricka (N=5 000)", "EMA trendy", "Cela historie s jemnou vahou novych tahu."),
        ("M19", "Prechody stejneho tahu (1./2.)", "Prechodove", "Oddelene retezce 1. tah -> 1. tah a 2. tah -> 2. tah."),
        ("M20", "Asociacni pravidla (Lift)", "Prechodove", "Cisla s nejvyssim zdvihem po minulem tahu."),
        ("M21", "Maticova podobnost (Cos)", "Strukturalni", "Vektorova podobnost shluku cisel."),
        ("M22", "Gradientni skore priznaku", "Kombinovane", "Vazeny model EMA 50, EMA 150, gapu a prechodu."),
        ("M23", "Bayesovska pravdepodobnost", "EMA trendy", "Historie upravena o aktualni EMA 150."),
        ("M24", "EMA Momentum (50 vs 5000)", "EMA trendy", "Zrychleni vyskytu v poslednich tydnech."),
        ("M25", "Casove vazeny EMA profil", "EMA trendy", "40 % Historie + 35 % EMA 1000 + 25 % EMA 50."),
        ("M26", "Sedminy - Prima navaznost", "Segmentove", "Matice prechodu mezi 7 bloky (1-7 az 43-49)."),
        ("M27", "Sedminy - Stejny tah (1./2.)", "Segmentove", "Oddelene matice 7x7 pro 1. tah a 2. tah."),
        ("M28", "Sedminy - Regrese bloku", "Segmentove", "Vyber z podchlazenych sedmin v posl. 15 tazich."),
        ("M29", "Teplotni segmenty", "Segmentove", "Mix 3 Horka + 2 Neutralni + 1 Spici cislo."),
        ("M30", "Koncove cislice (Mod 10)", "Segmentove", "Vyber podle posledni cislice (0-9)."),
    ]

    wf_stat = {m[0]: {"trefy": 0, "tahy": 0, "ge3": 0, "ge4": 0} for m in metody_meta}
    wf_stat["RND"] = {"trefy": 0, "tahy": 0, "ge3": 0, "ge4": 0}

    freq_all = [0] * 50
    co_mat = [[0] * 50 for _ in range(50)]
    last_seen = [-1] * 50
    ema50 = [6 / 49.0] * 50
    ema150 = [6 / 49.0] * 50
    ema1000 = [6 / 49.0] * 50
    ema5000 = [6 / 49.0] * 50
    a50, a150, a1000, a5000 = 2 / 51.0, 2 / 151.0, 2 / 1001.0, 2 / 5001.0

    seg_trans_ob = [[0] * 7 for _ in range(7)]
    seg_trans_cas = {"1. tah": [[0] * 7 for _ in range(7)], "2. tah": [[0] * 7 for _ in range(7)]}
    rng = random.Random(42)

    def sedmina(c):
        return (c - 1) // 7

    def vygeneruj_kandidaty(t, ref_tah, ref_tah_stejny_cas, cil_cas, plny_pocet=6):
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
        if cil_cas in ("1. tah", "2. tah") and ref_tah_stejny_cas:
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
        if cil_cas in ("1. tah", "2. tah") and ref_tah_stejny_cas:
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
        res["M12"] = list(dict.fromkeys([sorted([s * 7 + i + 1 for i in range(7)], key=lambda c: -ema150[c])[0] for s in range(7)] + res["M01"][:plny_pocet]))[:plny_pocet]
        poz_stredy = [7, 14, 21, 29, 36, 43]
        res["M14"] = sorted(range(1, 50), key=lambda c: (min(abs(c - p) for p in poz_stredy), -freq_all[c], c))[:plny_pocet]
        res["M21"] = sorted(range(1, 50), key=lambda c: (-sum(co_mat[a][c] for a in ref_tah) / math.sqrt(max(1, freq_all[c])), c))[:plny_pocet]
        res["M22"] = sorted(range(1, 50), key=lambda c: (-(ema50[c] * 10 + ema150[c] * 10 + (t - last_seen[c]) * 0.02 + sum(trans_ob[a][c] for a in ref_tah) * 0.01), c))[:plny_pocet]
        m08 = list(dict.fromkeys(res["M01"][:3] + res["M05"][:3] + res["M03"][:3] + res["M15"][:3]))
        res["M08"] = m08[:plny_pocet]
        prunik = [c for c in res["M01"][:18] if c in res["M06"][:18]]
        for c in res["M01"]:
            if c not in prunik:
                prunik.append(c)
        res["M09"] = prunik[:plny_pocet]
        body = Counter()
        for mk, lst in res.items():
            w_m = 1.0 + max(0.0, (wf_stat[mk]["trefy"] / max(1, wf_stat[mk]["tahy"])) - 0.7347) * 5.0
            for idx_p, c in enumerate(lst[:10]):
                body[c] += (10 - idx_p) * w_m
        res["M07"] = [c for c, _ in body.most_common(plny_pocet)]
        return res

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
                    if tr_m >= 3:
                        wf_stat[mk]["ge3"] += 1
                    if tr_m >= 4:
                        wf_stat[mk]["ge4"] += 1
                rnd_tip = set(rng.sample(range(1, 50), 6))
                tr_r = len(rnd_tip & dalsi_set)
                wf_stat["RND"]["trefy"] += tr_r
                wf_stat["RND"]["tahy"] += 1
                if tr_r >= 3:
                    wf_stat["RND"]["ge3"] += 1
                if tr_r >= 4:
                    wf_stat["RND"]["ge4"] += 1

        if cas_t in ("1. tah", "2. tah"):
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
    idx_t1 = [i for i, tm in enumerate(times) if tm == "1. tah"]
    idx_t2 = [i for i, tm in enumerate(times) if tm == "2. tah"]
    posl_t1_tah = draws[idx_t1[-1]] if idx_t1 else posl_tah
    posl_t2_tah = draws[idx_t2[-1]] if idx_t2 else posl_tah

    def _tag(t_name, body_txt, cls=""):
        c_attr = f" class='{cls}'" if cls else ""
        return f"<{t_name}{c_attr}>{body_txt}</{t_name}>"

    radky_bt_s = list()
    for nazev, st in [
        ("Obecny prechod (kazdy tah -> hned dalsi tah)", st_ob),
        ("Retezec 1. tahu (1. tah -> pristi 1. tah)", st_cas["1. tah"]),
        ("Retezec 2. tahu (2. tah -> pristi 2. tah)", st_cas["2. tah"]),
    ]:
        if st["tahy"] == 0:
            continue
        p_tr = st["soucet_tref"] / st["tahy"]
        p_oc = st["soucet_ocek"] / st["tahy"]
        p_tp = st["soucet_tipu"] / st["tahy"]
        roz = p_tr - p_oc
        a3 = sum(st["trefy_hist"][k] for k in range(3, 7))
        a4 = sum(st["trefy_hist"][k] for k in range(4, 7))
        bunky = (
            _tag("td", nazev)
            + _tag("td", str(st["tahy"]), "mono-num")
            + _tag("td", f"{p_tp:.2f}", "mono-num")
            + _tag("td", _tag("b", f"{p_tr:.4f}"), "mono-num")
            + _tag("td", f"{p_oc:.4f}", "mono-num")
            + _tag("td", f"{roz:+.4f}", "mono-num")
            + _tag("td", f"{a3}x ({a3/st['tahy']*100:.2f} %)", "mono-num")
            + _tag("td", f"{a4}x ({a4/st['tahy']*100:.2f} %)", "mono-num")
        )
        radky_bt_s.append(_tag("tr", bunky))

    html_karta_1 = _tag(
        "section",
        _tag("h2", "Uspesnost rozboru minuleho tahu Sportky (prechody a -> m, 1. tah vs. 2. tah)")
        + _tag(
            "table",
            _tag("thead", _tag("tr", "".join(_tag("th", h) for h in ["Typ prechodu", "Testovano", "Prumer tipu", "Prumer tref", "Teorie", "Rozdil", "3+ trefy", "4+ trefy"])))
            + _tag("tbody", "".join(radky_bt_s)),
        ),
        "card",
    )

    kand_akt = vygeneruj_kandidaty(n - 1, posl_tah, posl_t1_tah, "1. tah", plny_pocet=10)
    zebricek = list()
    for kod, nazev, rodina, popis in metody_meta:
        st = wf_stat[kod]
        prum = st["trefy"] / max(1, st["tahy"])
        zebricek.append((prum, kod, nazev, rodina, popis, st))
    zebricek.sort(key=lambda x: -x[0])

    vitez_kod = zebricek[0][1]
    vitez_nazev = zebricek[0][2]

    radky_zeb = list()
    for idx_z, (prum, kod, nazev, rodina, popis, st) in enumerate(zebricek, 1):
        rozdil = prum - 0.7347
        sl6 = sorted(kand_akt[kod][:6])
        sl_txt = " · ".join(f"{c:02d}" for c in sl6)
        bunky = (
            _tag("td", _tag("b", f"{idx_z}."), "mono-num")
            + _tag("td", _tag("b", kod), "mono-num")
            + _tag("td", f"{_tag('b', nazev)} ({rodina}) — {popis}")
            + _tag("td", f"{_tag('b', f'{prum:.4f}')} ({rozdil:+.4f})", "mono-num")
            + _tag("td", f"{st['ge3']}x / {st['ge4']}x", "mono-num")
            + _tag("td", _tag("b", sl_txt), "mono-num")
        )
        radky_zeb.append(_tag("tr", bunky))

    html_karta_2 = _tag(
        "section",
        _tag("h2", f"Celkovy zebricek 30 teorii Sportky (M01-M30) — vitez: {vitez_kod} ({vitez_nazev})")
        + _tag(
            "table",
            _tag("thead", _tag("tr", "".join(_tag("th", h) for h in ["#", "Kod", "Metoda a princip", "Prumer tref (vs. teorie)", "3+ / 4+ trefy", "Konkretni sloupec (6 cisel)"])))
            + _tag("tbody", "".join(radky_zeb)),
        ),
        "card",
    )

    def _vypocet_konsenzus_sportka(zdroj_prima, zdroj_stejny, cil_cas, nadpis):

        kand_loc = vygeneruj_kandidaty(n - 1, zdroj_prima, zdroj_stejny, cil_cas, plny_pocet=12)
        body_k = Counter()
        zdroje_k = {c: list() for c in range(1, 50)}

        def _hlas(lst, vaha, nazev_sekce):
            for idx_h, c in enumerate(lst):
                if 1 <= c <= 49:
                    body_k[c] += vaha * (1.0 - idx_h * 0.05)
                    if nazev_sekce not in zdroje_k[c]:
                        zdroje_k[c].append(nazev_sekce)

        _hlas(kand_loc["M05"][:6], 2.8, "Markov primy")
        _hlas(kand_loc["M19"][:6], 2.8, "Prechody stejny tah")
        _hlas(list(ziskej_am(posl_t1_tah, trans_ob)), 3.0, "Rozbor posl. 1. tahu")
        _hlas(list(ziskej_am(posl_t2_tah, trans_ob)), 3.0, "Rozbor posl. 2. tahu")
        gapy_akt = {c: (n - 1) - last_seen[c] for c in range(1, 50)}
        _hlas(sorted(range(1, 50), key=lambda x: -gapy_akt[x])[:6], 4.0, "Mezery / Gap tlak")
        _hlas(kand_loc["M13"][:6], 2.2, "Inverzni regrese")
        for mk in ("M07", "M15", "M16", "M22", "M23", "M25"):
            _hlas(kand_loc[mk][:8], 1.1, f"Metoda {mk}")

        top10 = body_k.most_common(10)
        top10_cisla = [c for c, _ in top10]
        radky_t = list()
        for por, (cis, sk) in enumerate(top10, 1):
            p_odhad = (0.40 * (freq_all[cis] / max(1, n)) + 0.35 * ema1000[cis] + 0.25 * ema50[cis]) * 100
            bunky = (
                _tag("td", _tag("b", f"{por}."), "mono-num")
                + _tag("td", _tag("b", f"{cis:02d}"), "mono-num")
                + _tag("td", f"{len(zdroje_k[cis])} sekci ({sk:.1f} b.)", "mono-num")
                + _tag("td", f"{p_odhad:.2f} %", "mono-num")
                + _tag("td", f"{gapy_akt[cis]} tahu", "mono-num")
                + _tag("td", " · ".join(zdroje_k[cis]))
            )
            radky_t.append(_tag("tr", bunky))

        sl6_primy = [sorted(top10_cisla[:6])]
        sys8_sloupce = _sestav_tikety_z_poolu(top10_cisla[:8], 8)
        return (
            _tag("h3", nadpis)
            + _tag("p", f"Hlavni 6ciselny sloupec: {_format_sloupce_html(sl6_primy)}")
            + _tag("p", f"Zkraceny rozpis 8 cisel (4 sloupce): {_format_sloupce_html(sys8_sloupce)}")
            + _tag(
                "table",
                _tag("thead", _tag("tr", "".join(_tag("th", h) for h in ["#", "Cislo", "Shoda sekci", "EMA pravdep.", "Gap", "Opora v reportu"])))
                + _tag("tbody", "".join(radky_t)),
            )
        )

    html_karta_4 = _tag(
        "section",
        _tag("h2", "Krizovy konsenzus 10 sledovanych sekci Sportky (1. tah i 2. tah)")
        + _vypocet_konsenzus_sportka(posl_t2_tah, posl_t1_tah, "1. tah", "A) Konsenzus pro pristi 1. TAH Sportky")
        + _vypocet_konsenzus_sportka(posl_t1_tah, posl_t2_tah, "2. tah", "B) Konsenzus pro pristi 2. TAH Sportky"),
        "card",
    )

    return html_karta_1 + html_karta_2 + html_karta_4
