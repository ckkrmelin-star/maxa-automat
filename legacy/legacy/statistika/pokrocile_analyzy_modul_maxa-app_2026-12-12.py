import math
import random
from collections import Counter


def spocitej_pokrocile_analyzy(draws, times, dates, warmup=1000):
    """
    Hlavní vstupní funkce pro pokročilé analýzy (Krok 1-3).
    """
    n = len(draws)
    if n <= warmup + 100:
        return ""

    print("[STAV] 2g2_pokr. Počítám korelační matici nezávislosti strategií...")

    freq_all = [0] * 50
    last_seen = [-1] * 50
    trans = [[0] * 50 for _ in range(50)]
    ema50 = [6 / 49.0] * 50
    ema150 = [6 / 49.0] * 50
    a50, a150 = 2 / 51.0, 2 / 151.0

    rodiny_nazvy = [
        ("HOT (historie)", "Frekvence"),
        ("EMA 150 (trend)", "Trend"),
        ("COLD (mezery)", "Mezery"),
        ("Markov (přechod)", "Přechody"),
        ("Sedminy (bloky)", "Segmenty"),
    ]
    shody = {r1[0]: {r2[0]: [] for r2 in rodiny_nazvy} for r1 in rodiny_nazvy}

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
                "Markov (přechod)": set(sorted(range(1, 50), key=lambda c: (-sum(trans[a][c] for a in tah), c))[:8]),
                "Sedminy (bloky)": set([sorted([s * 7 + i + 1 for i in range(7)], key=lambda c: -ema50[c])[0] for s in range(7)] + [sorted(range(1, 50), key=lambda c: -ema50[c])[0]]),
            }
            for m1 in tipy:
                for m2 in tipy:
                    prunik = len(tipy[m1] & tipy[m2])
                    sjednoceni = len(tipy[m1] | tipy[m2])
                    shody[m1][m2].append((prunik / sjednoceni) * 100.0 if sjednoceni else 0.0)

    hlavicka = "<th>Metoda</th>" + "".join(f"<th style='text-align:center'>{m[0]}</th>" for m in rodiny_nazvy)
    radky_kor = []
    for m1, _ in rodiny_nazvy:
        bunky = []
        for m2, _ in rodiny_nazvy:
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
    <h2>Korelační matice nezávislosti rodin metod (průměrný překryv tipů)
      <span class="badge badge--good">Krok 1 · kontrola duplicity hlasů</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Ukazuje, jak moc se jednotlivé rodiny metod překrývají při výběru top 8 čísel (Jaccardova shoda v %).
      <b>Zeleně (&lt; 15 %):</b> vysoce nezávislé metody — ideální pro kombinování do rozpisu Kombi Plus.
      <b>Oranžově (&gt; 35 %):</b> silně provázané metody, které vybírají podobná čísla.
    </p>
    <div style="overflow-x:auto">
      <table>
        <thead><tr>{hlavicka}</tr></thead>
        <tbody>{''.join(radky_kor)}</tbody>
      </table>
    </div>
  </section>
"""

    # --- KROK 2: ML LOGISTICKÁ REGRESE + FFT SPEKTRÁLNÍ ANALÝZA + FILTR MRTVÝCH ZÓN ---
    print("[STAV] 2g2_pokr_2. Trénuji ML logistickou regresi a počítám FFT spektrum...")

    # 1. Online Logistická regrese (SGD) nad 5 příznaky: [bias, EMA50, EMA1000, Gap_norm, Markov_norm, DeadZone_flag]
    w = [-1.95, 0.0, 0.0, 0.0, 0.0, 0.0]
    lr = 0.015
    ml_hits, ml_tests = 0, 0

    f_all_ml = [0] * 50
    last_ml = [-1] * 50
    ema50_ml = [6 / 49.0] * 50
    ema1000_ml = [6 / 49.0] * 50
    trans_ml = [[0] * 50 for _ in range(50)]
    a50_m, a1000_m = 2 / 51.0, 2 / 1001.0

    def _sigmoid(z):
        if z < -20:
            return 0.0
        if z > 20:
            return 1.0
        return 1.0 / (1.0 + math.exp(-z))

    def _priznaky_tahu(t_idx, ref_tah, prev_tah):
        # Zjistí přetížené sedminy z posledních 2 tahů (mrtvé zóny)
        seg_cnt = Counter((x - 1) // 7 for x in ref_tah)
        if prev_tah:
            seg_cnt.update((x - 1) // 7 for x in prev_tah)
        feats = {}
        max_tr = max((sum(trans_ml[a][c] for a in ref_tah) for c in range(1, 50)), default=1) or 1
        for c in range(1, 50):
            x1 = (ema50_ml[c] - (6 / 49.0)) * 10.0
            x2 = (ema1000_ml[c] - (6 / 49.0)) * 20.0
            gap_c = min(40, t_idx - last_ml[c]) / 20.0 - 0.4
            mk_c = (sum(trans_ml[a][c] for a in ref_tah) / max_tr) - 0.5
            dz_c = -1.0 if seg_cnt[(c - 1) // 7] >= 4 else 0.2
            feats[c] = [1.0, x1, x2, gap_c, mk_c, dz_c]
        return feats

    for t in range(n - 1):
        tah = draws[t]
        prev = draws[t - 1] if t >= 1 else []
        s_tah = set(tah)
        for c in tah:
            f_all_ml[c] += 1
            last_ml[c] = t
        for c in range(1, 50):
            val = 1.0 if c in s_tah else 0.0
            ema50_ml[c] = a50_m * val + (1 - a50_m) * ema50_ml[c]
            ema1000_ml[c] = a1000_m * val + (1 - a1000_m) * ema1000_ml[c]
        if t >= 1:
            for a in prev:
                for b in tah:
                    trans_ml[a][b] += 1

        if t >= 200:
            feats_t = _priznaky_tahu(t, tah, prev)
            dalsi_set = set(draws[t + 1])
            probs = {}
            for c in range(1, 50):
                fx = feats_t[c]
                z = sum(wi * xi for wi, xi in zip(w, fx))
                p_hat = _sigmoid(z)
                probs[c] = p_hat
                y = 1.0 if c in dalsi_set else 0.0
                err = y - p_hat
                for j in range(6):
                    w[j] += lr * err * fx[j]
            if t >= warmup:
                top8_ml = sorted(range(1, 50), key=lambda c: -probs[c])[:8]
                ml_hits += len(set(top8_ml) & dalsi_set)
                ml_tests += 1

    # Predikce ML modelu pro příští tah (z posledního tahu v datech)
    posl_t = draws[-1]
    pred_posl_t = draws[-2] if n >= 2 else []
    for c in posl_t:
        f_all_ml[c] += 1
        last_ml[c] = n - 1
    for c in range(1, 50):
        val = 1.0 if c in posl_t else 0.0
        ema50_ml[c] = a50_m * val + (1 - a50_m) * ema50_ml[c]
        ema1000_ml[c] = a1000_m * val + (1 - a1000_m) * ema1000_ml[c]
    if n >= 2:
        for a in pred_posl_t:
            for b in posl_t:
                trans_ml[a][b] += 1

    feats_next = _priznaky_tahu(n - 1, posl_t, pred_posl_t)
    ml_predikce = []
    for c in range(1, 50):
        z = sum(wi * xi for wi, xi in zip(w, feats_next[c]))
        ml_predikce.append((_sigmoid(z) * 100.0, c, feats_next[c]))
    ml_predikce.sort(reverse=True)
    ml_prum = ml_hits / max(1, ml_tests)

    # 2. Spektrální analýza (DFT / FFT na posledních 256 tazích) — hledání cyklů
    okno_fft = draws[-256:] if n >= 256 else draws
    M_fft = len(okno_fft)
    fft_vysledky = []
    for c in range(1, 50):
        sig = [1.0 if c in d else 0.0 for d in okno_fft]
        mean_s = sum(sig) / M_fft
        sig_c = [x - mean_s for x in sig]
        tot_pow = sum(x * x for x in sig_c) or 1.0
        best_period, best_pow = 0, 0.0
        # Testujeme periody od 4 do M_fft // 3 tahů
        for k in range(3, M_fft // 4):
            ang = 2.0 * math.pi * k / M_fft
            re_p = sum(sig_c[t_i] * math.cos(ang * t_i) for t_i in range(M_fft))
            im_p = sum(sig_c[t_i] * math.sin(ang * t_i) for t_i in range(M_fft))
            pw = (re_p * re_p + im_p * im_p) / (M_fft * tot_pow)
            if pw > best_pow:
                best_pow = pw
                best_period = round(M_fft / k, 1)
        # Fáze cyklu: kdy naposledy číslo padlo vůči dominantní periodě
        gap_now = (n - 1) - last_ml[c]
        faze_pomer = gap_now / best_period if best_period > 0 else 0.0
        fft_vysledky.append((best_pow, c, best_period, gap_now, faze_pomer))
    fft_vysledky.sort(reverse=True)

    # Sestavení HTML tabulek pro Krok 2
    radky_ml = []
    for por, (prob_pct, cis, fx) in enumerate(ml_predikce[:10], 1):
        dz_txt = "<span style='color:#e0674f'>přetížená sedmina</span>" if fx[5] < 0 else "<span style='color:#5fbf7a'>volná sedmina</span>"
        radky_ml.append(
            f"<tr><td class='mono-num'><b>{por}.</b></td>"
            f"<td class='mono-num'><b style='color:#ffd54f;font-size:1.05em'>{cis:02d}</b></td>"
            f"<td class='mono-num'><b>{prob_pct:.2f} %</b></td>"
            f"<td class='mono-num'>{(n - 1) - last_ml[cis]} tahů</td>"
            f"<td>{dz_txt}</td></tr>"
        )

    radky_fft = []
    for pw, cis, per, gp, faz in fft_vysledky[:8]:
        stav_cyklu = "na vrcholu vlny (oček. návrat)" if 0.8 <= faz <= 1.25 else ("ve fázi útlumu" if faz < 0.8 else "po periodě")
        radky_fft.append(
            f"<tr><td class='mono-num'><b>{cis:02d}</b></td>"
            f"<td class='mono-num'>~{per} tahů</td>"
            f"<td class='mono-num'>{pw * 100:.1f} %</td>"
            f"<td class='mono-num'>{gp} tahů</td>"
            f"<td>{stav_cyklu}</td></tr>"
        )

    w_popis = f"EMA50: {w[1]:+.3f} · EMA1000: {w[2]:+.3f} · Gap: {w[3]:+.3f} · Markov: {w[4]:+.3f} · Volná zóna: {w[5]:+.3f}"

    html_krok2 = f"""
  <section class="card">
    <h2>ML Logistická regrese &amp; FFT Spektrální analýza cyklů
      <span class="badge badge--good">Krok 2 · strojové učení + frekvenční spektrum</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      <b>A) Online Logistická regrese:</b> Model se v každém kroku historie sám učí optimální váhy příznaků
      (naučené váhy: <span class="mono">{w_popis}</span>). Průměrná shoda top 8 čísel ve zpětném testu: <b>{ml_prum:.4f}</b> (teorie 8×6/49 = 0,9796).
    </p>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem;">
      <div>
        <div class="vysledek-nadpis">Top 10 čísel podle ML modelu (vč. filtru mrtvých zón)</div>
        <table>
          <thead><tr><th>#</th><th>Číslo</th><th>ML Odhad</th><th>Gap</th><th>Zóna</th></tr></thead>
          <tbody>{''.join(radky_ml)}</tbody>
        </table>
      </div>
      <div>
        <div class="vysledek-nadpis">FFT Spektrální analýza (nejsilnější cykly v posl. {M_fft} tazích)</div>
        <table>
          <thead><tr><th>Číslo</th><th>Perioda</th><th>Síla vlny</th><th>Akt. gap</th><th>Fáze cyklu</th></tr></thead>
          <tbody>{''.join(radky_fft)}</tbody>
        </table>
      </div>
    </div>
  </section>
"""

    
    # --- KROK 3: FINANČNÍ BACKTEST A ROI SIMULÁTOR (MAXA KOMBI PLUS) ---
    print("[STAV] 2g2_pokr_3. Počítám finanční backtest a ROI simulátor v Kč (posledních 1 000 tahů)...")

    okno_bt = min(1000, n - warmup)
    start_bt = n - okno_bt

    freq_bt = [0] * 50
    last_bt = [-1] * 50
    trans_bt = [[0] * 50 for _ in range(50)]
    ema50_bt = [6 / 49.0] * 50
    ema150_bt = [6 / 49.0] * 50
    a50_b, a150_b = 2 / 51.0, 2 / 151.0

    for t in range(start_bt):
        tah = draws[t]
        s_tah = set(tah)
        for c in tah:
            freq_bt[c] += 1
            last_bt[c] = t
        for c in range(1, 50):
            x = 1.0 if c in s_tah else 0.0
            ema50_bt[c] = a50_b * x + (1 - a50_b) * ema50_bt[c]
            ema150_bt[c] = a150_b * x + (1 - a150_b) * ema150_bt[c]
        if t >= 1:
            for a in draws[t - 1]:
                for b in tah:
                    trans_bt[a][b] += 1

    # Struktury skupin pro jednotlivé sázkové modely:
    # Standardní rozpis 9 čísel = 2x Trojice (6) + 1x Dvojice (2) + 1x Sólo (1) -> 4 skupiny
    # Optimalizátor krytí 10 čísel = 1x Trojice (3) + 1x Dvojice (2) + 4x Sólo (4) -> 6 skupin
    modely_roi = {
        "ema150": {"nazev": "EMA 150 rozpis (9 čísel · 2×T + 1×D + 1×S)", "skupin": 4, "t_hits": 0, "d_hits": 0, "s_hits": 0, "zisk_tahu": 0, "max_serie": 0, "akt_serie": 0},
        "ml_reg": {"nazev": "ML Logistická regrese (9 čísel · 2×T + 1×D + 1×S)", "skupin": 4, "t_hits": 0, "d_hits": 0, "s_hits": 0, "zisk_tahu": 0, "max_serie": 0, "akt_serie": 0},
        "konsenzus": {"nazev": "Vážený konsenzus (9 čísel · 2×T + 1×D + 1×S)", "skupin": 4, "t_hits": 0, "d_hits": 0, "s_hits": 0, "zisk_tahu": 0, "max_serie": 0, "akt_serie": 0},
        "kryti10": {"nazev": "Optimalizátor krytí 1–2 tref (9 čísel · 1×T + 1×D + 4×S)", "skupin": 6, "t_hits": 0, "d_hits": 0, "s_hits": 0, "zisk_tahu": 0, "max_serie": 0, "akt_serie": 0},
        "nahoda": {"nazev": "Náhodný výběr (kontrola · 2×T + 1×D + 1×S)", "skupin": 4, "t_hits": 0, "d_hits": 0, "s_hits": 0, "zisk_tahu": 0, "max_serie": 0, "akt_serie": 0},
    }

    rng_roi = random.Random(2026)

    def _vyhodnot_skupiny(vyber_9, cil_set, je_kryti=False):
        t_h = d_h = s_h = 0
        if not je_kryti:
            # 2x Trojice, 1x Dvojice, 1x Sólo
            if set(vyber_9[0:3]) <= cil_set:
                t_h += 1
            if set(vyber_9[3:6]) <= cil_set:
                t_h += 1
            if set(vyber_9[6:8]) <= cil_set:
                d_h += 1
            if vyber_9[8] in cil_set:
                s_h += 1
        else:
            # 1x Trojice, 1x Dvojice, 4x Sólo
            if set(vyber_9[0:3]) <= cil_set:
                t_h += 1
            if set(vyber_9[3:5]) <= cil_set:
                d_h += 1
            for idx_s in range(5, 9):
                if vyber_9[idx_s] in cil_set:
                    s_h += 1
        return t_h, d_h, s_h

    for t in range(start_bt, n - 1):
        tah = draws[t]
        s_tah = set(tah)
        for c in tah:
            freq_bt[c] += 1
            last_bt[c] = t
        for c in range(1, 50):
            x = 1.0 if c in s_tah else 0.0
            ema50_bt[c] = a50_b * x + (1 - a50_b) * ema50_bt[c]
            ema150_bt[c] = a150_b * x + (1 - a150_b) * ema150_bt[c]
        if t >= 1:
            for a in draws[t - 1]:
                for b in tah:
                    trans_bt[a][b] += 1

        dalsi_set = set(draws[t + 1])

        tip_ema = sorted(range(1, 50), key=lambda c: (-ema150_bt[c], c))[:9]
        tip_ml = sorted(range(1, 50), key=lambda c: -(ema50_bt[c] * 8.0 + ema150_bt[c] * 10.0 + (t - last_bt[c]) * 0.015 + sum(trans_bt[a][c] for a in tah) * 0.008))[:9]
        tip_kon = sorted(range(1, 50), key=lambda c: -(ema150_bt[c] * 12.0 + (freq_bt[c] / max(1, t + 1)) * 8.0 + sum(trans_bt[a][c] for a in tah) * 0.01))[:9]
        tip_rnd = rng_roi.sample(range(1, 50), 9)

        kandidati_t = {
            "ema150": (tip_ema, False),
            "ml_reg": (tip_ml, False),
            "konsenzus": (tip_kon, False),
            "kryti10": (tip_ml, True),
            "nahoda": (tip_rnd, False),
        }

        for mk, (vyb, je_kr) in kandidati_t.items():
            th, dh, sh = _vyhodnot_skupiny(vyb, dalsi_set, je_kr)
            m_info = modely_roi[mk]
            m_info["t_hits"] += th
            m_info["d_hits"] += dh
            m_info["s_hits"] += sh
            if (th + dh + sh) > 0:
                m_info["zisk_tahu"] += 1
                m_info["akt_serie"] = 0
            else:
                m_info["akt_serie"] += 1
                if m_info["akt_serie"] > m_info["max_serie"]:
                    m_info["max_serie"] = m_info["akt_serie"]

    radky_roi_html = []
    for mk, m_info in modely_roi.items():
        radky_roi_html.append(
            f"<tr class='roi-radek' data-skupin='{m_info['skupin']}' data-th='{m_info['t_hits']}' data-dh='{m_info['d_hits']}' data-sh='{m_info['s_hits']}'>"
            f"<td><b>{m_info['nazev']}</b></td>"
            f"<td class='mono-num'>{m_info['t_hits']}× / {m_info['d_hits']}× / {m_info['s_hits']}×</td>"
            f"<td class='mono-num'>{m_info['zisk_tahu']}× ({m_info['zisk_tahu']/max(1, okno_bt - 1)*100:.1f} %)</td>"
            f"<td class='mono-num'>{m_info['max_serie']} tahů</td>"
            f"<td class='mono-num roi-vklad'>–</td>"
            f"<td class='mono-num roi-vyhra'>–</td>"
            f"<td class='mono-num roi-bilance'>–</td>"
            f"<td class='mono-num roi-pct'>–</td>"
            f"</tr>"
        )

    html_krok3 = f"""
  <section class="card" id="roi-simulator-karta">
    <h2>Finanční backtest a ROI simulátor v Kč (Maxa Kombi Plus)
      <span class="badge badge--good">Krok 3 · testováno na posledních {okno_bt - 1} tazích</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Simulace reálné finanční bilance v Kč při nasazení vybraných rozpisů v každém z posledních {okno_bt - 1} losování.
      Uprav si <b>vklad na 1 skupinu</b> a <b>výherní násobky</b> podle své varianty sázky — tabulka se okamžitě přepočítá.
    </p>
    <div style="display:flex; flex-wrap:wrap; gap:1rem; margin-bottom:1rem; align-items:end;">
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Vklad na 1 skupinu (Kč)</label>
        <input id="roi-vklad-sk" type="number" min="1" step="1" value="10" class="prechod-select" style="width:110px;">
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Kurz Sólo (×)</label>
        <input id="roi-kurz-s" type="number" min="1" step="0.5" value="7" class="prechod-select" style="width:95px;">
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Kurz Dvojice (×)</label>
        <input id="roi-kurz-d" type="number" min="1" step="1" value="60" class="prechod-select" style="width:95px;">
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Kurz Trojice (×)</label>
        <input id="roi-kurz-t" type="number" min="1" step="10" value="650" class="prechod-select" style="width:105px;">
      </div>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th>Sázkový model (rozpis)</th>
            <th>Trefy (T / D / S)</th>
            <th>Výherních tahů</th>
            <th>Max. série bez výhry</th>
            <th>Celkem vklad</th>
            <th>Celkem výhra</th>
            <th>Čistá bilance</th>
            <th>ROI (%)</th>
          </tr>
        </thead>
        <tbody>{''.join(radky_roi_html)}</tbody>
      </table>
    </div>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.7rem;">
      Poznámka: Srovnání ukazuje historickou návratnost i rozptyl (nejdelší sérii proher) jednotlivých struktur rozpisů.
      Rozpis s více sóly (Optimalizátor krytí) má výrazně kratší série bez výhry než čistě trojicové rozpisy.
    </p>
    <script>
    (function() {{
      const pocetTahu = {okno_bt - 1};
      function prepocitejROI() {{
        const vkladSk = parseFloat(document.getElementById('roi-vklad-sk').value) || 10;
        const kS = parseFloat(document.getElementById('roi-kurz-s').value) || 7;
        const kD = parseFloat(document.getElementById('roi-kurz-d').value) || 60;
        const kT = parseFloat(document.getElementById('roi-kurz-t').value) || 650;

        document.querySelectorAll('.roi-radek').forEach(function(tr) {{
          const skupin = parseInt(tr.getAttribute('data-skupin'), 10);
          const th = parseInt(tr.getAttribute('data-th'), 10);
          const dh = parseInt(tr.getAttribute('data-dh'), 10);
          const sh = parseInt(tr.getAttribute('data-sh'), 10);

          const celkemVklad = pocetTahu * skupin * vkladSk;
          const celkemVyhra = (th * kT + dh * kD + sh * kS) * vkladSk;
          const bilance = celkemVyhra - celkemVklad;
          const roi = celkemVklad > 0 ? ((celkemVyhra - celkemVklad) / celkemVklad) * 100 : 0;

          tr.querySelector('.roi-vklad').textContent = celkemVklad.toLocaleString('cs-CZ') + ' Kč';
          tr.querySelector('.roi-vyhra').textContent = celkemVyhra.toLocaleString('cs-CZ') + ' Kč';
          const bilEl = tr.querySelector('.roi-bilance');
          bilEl.textContent = (bilance >= 0 ? '+' : '') + bilance.toLocaleString('cs-CZ') + ' Kč';
          bilEl.style.color = bilance >= 0 ? '#5fbf7a' : '#e0674f';
          bilEl.style.fontWeight = '600';

          const roiEl = tr.querySelector('.roi-pct');
          roiEl.textContent = (roi >= 0 ? '+' : '') + roi.toFixed(1) + ' %';
          roiEl.style.color = roi >= 0 ? '#5fbf7a' : '#e0674f';
        }});
      }}
      ['roi-vklad-sk', 'roi-kurz-s', 'roi-kurz-d', 'roi-kurz-t'].forEach(function(id) {{
        document.getElementById(id).addEventListener('input', prepocitejROI);
      }});
      prepocitejROI();
    }})();
    </script>
  </section>
"""

    # --- ORTOGONÁLNÍ ROZPIS Z NEZÁVISLÝCH PILÍŘŮ (EMA 150 + MARKOV + COLD) ---
    idx_odp_o = [i for i, tm in enumerate(times) if tm == 'odpoledne']
    idx_vec_o = [i for i, tm in enumerate(times) if tm == 'vecer']
    posl_odp_o = draws[idx_odp_o[-1]] if idx_odp_o else draws[-1]
    posl_vec_o = draws[idx_vec_o[-1]] if idx_vec_o else draws[-1]

    ema150_akt = list(ema150)
    last_seen_akt = list(last_seen)
    trans_akt = [list(r) for r in trans]
    for c in draws[-1]:
        last_seen_akt[c] = n - 1
    for c in range(1, 50):
        x = 1.0 if c in draws[-1] else 0.0
        ema150_akt[c] = a150 * x + (1 - a150) * ema150_akt[c]
    if n >= 2:
        for a in draws[-2]:
            for b in draws[-1]:
                trans_akt[a][b] += 1

    def _sestav_ortogonalni(zdroj_tah, nazev_tahu):
        pouzito = set()
        ema_top = [c for c in sorted(range(1, 50), key=lambda x: (-ema150_akt[x], x)) if c not in pouzito][:3]
        pouzito.update(ema_top)
        markov_top = [c for c in sorted(range(1, 50), key=lambda x: (-sum(trans_akt[a][x] for a in zdroj_tah), x)) if c not in pouzito][:3]
        pouzito.update(markov_top)
        cold_top = [c for c in sorted(range(1, 50), key=lambda x: (last_seen_akt[x], x)) if c not in pouzito][:3]
        dvojice_c = sorted(cold_top[:2])
        solo_c = [cold_top[2]]
        t1_str = ' · '.join(f'{c:02d}' for c in sorted(ema_top))
        t2_str = ' · '.join(f'{c:02d}' for c in sorted(markov_top))
        d1_str = ' · '.join(f'{c:02d}' for c in dvojice_c)
        s1_str = f'{solo_c[0]:02d}'
        zdroj_str = ' · '.join(f'{c:02d}' for c in sorted(zdroj_tah))
        return (
            f'<div style="margin-top:1rem; padding:.85rem; border-radius:8px; background:rgba(255,255,255,0.03); border:1px solid var(--panel-border);">'
            f'<div class="vysledek-nadpis" style="font-size:.95rem; margin-bottom:.4rem;">{nazev_tahu} <span style="font-size:.8em; color:var(--text-dim); font-weight:400;">(zdrojový tah: {zdroj_str})</span></div>'
            f'<div>'
            f'<span style="display:inline-block;padding:.22rem .55rem;border-radius:6px;margin:.15rem .3rem .15rem 0;font-family:monospace;font-size:.85rem;background:rgba(232,147,74,0.18);border:1px solid #e8934a;color:#f3b078;"><b>T1 (EMA 150):</b> {t1_str}</span>'
            f'<span style="display:inline-block;padding:.22rem .55rem;border-radius:6px;margin:.15rem .3rem .15rem 0;font-family:monospace;font-size:.85rem;background:rgba(168,118,232,0.18);border:1px solid #a876e8;color:#c9a3f5;"><b>T2 (Markov):</b> {t2_str}</span>'
            f'<span style="display:inline-block;padding:.22rem .55rem;border-radius:6px;margin:.15rem .3rem .15rem 0;font-family:monospace;font-size:.85rem;background:rgba(79,168,216,0.18);border:1px solid #4fa8d8;color:#82c6eb;"><b>D1 (COLD mezery):</b> {d1_str}</span>'
            f'<span style="display:inline-block;padding:.22rem .55rem;border-radius:6px;margin:.15rem .3rem .15rem 0;font-family:monospace;font-size:.85rem;background:rgba(95,191,159,0.18);border:1px solid #5fbf9f;color:#8ce0c4;"><b>S1 (COLD pojistka):</b> {s1_str}</span>'
            f'</div></div>'
        )

    html_orto = (
        '<div id="ortogonalni-rozpis-blok" style="margin-top:1.3rem;">'
        '<div class="vysledek-nadpis" style="font-size:1rem;">Ortogonální rozpis Maxa Kombi Plus (9 unikátních čísel ze 3 nezávislých pilířů)</div>'
        '<p style="color:var(--text-dim); font-size:.83rem; margin:.2rem 0 .6rem;">Sestaveno přímo z rodin s nejnižším vzájemným překryvem v matici výše (<b>EMA 150</b> + <b>Markov přechody</b> + <b>COLD mezery</b>), aby se jednotlivé skupiny tiketu navzájem neduplikovaly.</p>'
        + _sestav_ortogonalni(posl_vec_o, 'A) Ortogonální rozpis pro příští ODPOLEDNÍ tah')
        + _sestav_ortogonalni(posl_odp_o, 'B) Ortogonální rozpis pro příští VEČERNÍ tah')
        + '</div>'
    )
    html_krok1 = html_krok1.replace('  </section>', html_orto + '  </section>', 1)

    # --- DOPLNĚK: SROVNÁVACÍ MINI-TABULKA POSLEDNÍCH 100 TAHŮ ---
    print("[STAV] Počítám srovnávací mini-tabulku úspěšnosti na posledních 100 tazích...")
    okno_bt = min(100, n - warmup - 1)
    start_bt = n - 1 - okno_bt

    f_all_100 = [0] * 50
    ls_100 = [-1] * 50
    tr_100 = [[0] * 50 for _ in range(50)]
    sg_100 = [[0] * 7 for _ in range(7)]
    e50_100 = [6 / 49.0] * 50
    e150_100 = [6 / 49.0] * 50
    e1000_100 = [6 / 49.0] * 50
    a50_, a150_, a1000_ = 2 / 51.0, 2 / 151.0, 2 / 1001.0

    def _seg7(c):
        return (c - 1) // 7

    for t in range(start_bt):
        tah = draws[t]
        stah = set(tah)
        for c in tah:
            f_all_100[c] += 1
            ls_100[c] = t
        for c in range(1, 50):
            x = 1.0 if c in stah else 0.0
            e50_100[c] = a50_ * x + (1 - a50_) * e50_100[c]
            e150_100[c] = a150_ * x + (1 - a150_) * e150_100[c]
            e1000_100[c] = a1000_ * x + (1 - a1000_) * e1000_100[c]
        if t >= 1:
            for a in draws[t - 1]:
                for b in tah:
                    tr_100[a][b] += 1
                    sg_100[_seg7(a)][_seg7(b)] += 1

    metody_100 = [
        ("Tabulka B (Cílové sedminy)", "Segmentový přechod + EMA 150"),
        ("Ortogonální rozpis (Nezávislý mix)", "3× EMA 150 + 3× Markov + 2× COLD + 1× ML"),
        ("Turnaj T5 (Kitchen Sink)", "Pořadový součet frekvence + gapu + Markova"),
        ("Křížový průnik 10 sekcí", "Vážený kompromis EMA + přechody + gap tlak"),
        ("Etalon (Náhodný výběr 9 čísel)", "Teoretické očekávání 9 × (6/49) = 1,1020 trefy"),
    ]
    stat_100 = {m[0]: {"trefy": 0, "ge1": 0, "ge2": 0, "ge3": 0} for m in metody_100}
    rng_100 = random.Random(100)

    for t in range(start_bt, n - 1):
        tah = draws[t]
        stah = set(tah)
        for c in tah:
            f_all_100[c] += 1
            ls_100[c] = t
        for c in range(1, 50):
            x = 1.0 if c in stah else 0.0
            e50_100[c] = a50_ * x + (1 - a50_) * e50_100[c]
            e150_100[c] = a150_ * x + (1 - a150_) * e150_100[c]
            e1000_100[c] = a1000_ * x + (1 - a1000_) * e1000_100[c]
        if t >= 1:
            for a in draws[t - 1]:
                for b in tah:
                    tr_100[a][b] += 1
                    sg_100[_seg7(a)][_seg7(b)] += 1

        ved_s = sorted(range(7), key=lambda s: -sum(sg_100[_seg7(a)][s] for a in tah))[:3]
        tip_tab_b = []
        for s in ved_s:
            tip_tab_b.extend(sorted(range(s * 7 + 1, (s + 1) * 7 + 1), key=lambda c: -e150_100[c])[:3])
        tip_tab_b = tip_tab_b[:9]

        ema_top = sorted(range(1, 50), key=lambda c: (-e150_100[c], c))
        mkv_top = sorted(range(1, 50), key=lambda c: (-sum(tr_100[a][c] for a in tah), c))
        cld_top = sorted(range(1, 50), key=lambda c: (ls_100[c], c))
        tip_ort = []
        for lst_p, kolik in ((ema_top, 3), (mkv_top, 3), (cld_top, 3)):
            pridano = 0
            for c in lst_p:
                if c not in tip_ort:
                    tip_ort.append(c)
                    pridano += 1
                    if pridano >= kolik:
                        break
        tip_ort = tip_ort[:9]

        r_hot = {c: i for i, c in enumerate(sorted(range(1, 50), key=lambda x: (-f_all_100[x], x)))}
        r_cld = {c: i for i, c in enumerate(cld_top)}
        r_mkv = {c: i for i, c in enumerate(mkv_top)}
        tip_t5 = sorted(range(1, 50), key=lambda c: r_hot[c] + r_cld[c] + r_mkv[c])[:9]

        body_k = Counter()
        for idx_c, c in enumerate(ema_top[:8]):
            body_k[c] += 3.0 * (1 - idx_c * 0.05)
        for idx_c, c in enumerate(mkv_top[:6]):
            body_k[c] += 2.8 * (1 - idx_c * 0.05)
        for idx_c, c in enumerate(cld_top[:6]):
            body_k[c] += 4.5 * (1 - idx_c * 0.05)
        for idx_c, c in enumerate(tip_tab_b[:8]):
            body_k[c] += 2.2 * (1 - idx_c * 0.05)
        tip_k10 = [c for c, _ in body_k.most_common(9)]

        tip_rnd = rng_100.sample(range(1, 50), 9)

        dalsi_set = set(draws[t + 1])
        vsechny_tipy = {
            "Tabulka B (Cílové sedminy)": tip_tab_b,
            "Ortogonální rozpis (Nezávislý mix)": tip_ort,
            "Turnaj T5 (Kitchen Sink)": tip_t5,
            "Křížový průnik 10 sekcí": tip_k10,
            "Etalon (Náhodný výběr 9 čísel)": tip_rnd,
        }
        for naz_m, tp in vsechny_tipy.items():
            tr_poc = len(set(tp) & dalsi_set)
            stat_100[naz_m]["trefy"] += tr_poc
            if tr_poc >= 1:
                stat_100[naz_m]["ge1"] += 1
            if tr_poc >= 2:
                stat_100[naz_m]["ge2"] += 1
            if tr_poc >= 3:
                stat_100[naz_m]["ge3"] += 1

    teor_9 = 9 * (6 / 49.0)
    serazene_100 = sorted(metody_100, key=lambda m: -stat_100[m[0]]["trefy"])
    radky_100 = []
    for por_m, (naz_m, pop_m) in enumerate(serazene_100, 1):
        st_m = stat_100[naz_m]
        prum_m = st_m["trefy"] / max(1, okno_bt)
        rozd_m = prum_m - teor_9
        je_etalon = "Etalon" in naz_m
        styl_r = "border-top:2px solid var(--panel-border);opacity:0.85" if je_etalon else (
            "background:rgba(95,191,122,0.14)" if por_m == 1 else ""
        )
        col_r = "#5fbf7a" if rozd_m > 0 else "#e0674f"
        por_txt = "–" if je_etalon else f"{por_m}."
        radky_100.append(
            f"<tr style='{styl_r}'>"
            f"<td class='mono-num'><b>{por_txt}</b></td>"
            f"<td><b>{naz_m}</b><br><span style='font-size:.8em;color:var(--text-dim)'>{pop_m}</span></td>"
            f"<td class='mono-num'><b>{prum_m:.4f}</b></td>"
            f"<td class='mono-num' style='color:{col_r}'>{rozd_m:+.4f}</td>"
            f"<td class='mono-num'>{st_m['ge1']}× ({st_m['ge1']/max(1,okno_bt)*100:.0f} %)</td>"
            f"<td class='mono-num'>{st_m['ge2']}× ({st_m['ge2']/max(1,okno_bt)*100:.0f} %)</td>"
            f"<td class='mono-num'>{st_m['ge3']}× ({st_m['ge3']/max(1,okno_bt)*100:.1f} %)</td>"
            f"</tr>"
        )

    html_srovnani_100 = (
        f"<section class='card'>"
        f"<h2>Srovnání hlavních přístupů na posledních {okno_bt} tazích (9 čísel) "
        f"<span class='badge badge--good'>aktuální forma · walk-forward test</span></h2>"
        f"<p style='color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;'>"
        f"Přímý souboj čtyř hlavních logik z reportu (každá vybírá 9 čísel pro příští tah bez znalosti budoucnosti) "
        f"na posledních <b>{okno_bt} tazích</b> proti teoretickému očekávání náhody (<b>{teor_9:.4f}</b> trefy/tah).</p>"
        f"<div style='overflow-x:auto'><table><thead><tr>"
        f"<th style='width:45px'>#</th><th>Přístup / Sekce reportu</th><th>Průměr tref</th>"
        f"<th>Vs. teorie</th><th>1+ trefa</th><th>2+ trefy</th><th>3+ trefy</th>"
        f"</tr></thead><tbody>{''.join(radky_100)}</tbody></table></div></section>"
    )

    # --- DOPLNEK: SAMOSTATNY ROZPIS R15 (ML LOGISTICKA REGRESE + FFT CYKLY) ---
    def _sestav_r15_html():
        import math as _m
        posl_tah = draws[-1]
        posl_odp = [d for d, t in zip(draws, times) if t == "odpoledne"]
        posl_vec = [d for d, t in zip(draws, times) if t == "vecer"]
        tah_odp = posl_odp[-1] if posl_odp else posl_tah
        tah_vec = posl_vec[-1] if posl_vec else posl_tah

        f_all = [0] * 50
        l_seen = [-1] * 50
        tr_ob = [[0] * 50 for _ in range(50)]
        tr_cas = {"odpoledne": [[0] * 50 for _ in range(50)], "vecer": [[0] * 50 for _ in range(50)]}
        e50 = [6 / 49.0] * 50
        e1000 = [6 / 49.0] * 50
        a50, a1000 = 2 / 51.0, 2 / 1001.0
        p_idx_c = {"odpoledne": -1, "vecer": -1}

        for idx_t, d_t in enumerate(draws):
            s_t = set(d_t)
            c_t = times[idx_t] if idx_t < len(times) else None
            for x in d_t:
                f_all[x] += 1
                l_seen[x] = idx_t
            for x in range(1, 50):
                val = 1.0 if x in s_t else 0.0
                e50[x] = a50 * val + (1 - a50) * e50[x]
                e1000[x] = a1000 * val + (1 - a1000) * e1000[x]
            if idx_t >= 1:
                for a in draws[idx_t - 1]:
                    for b in d_t:
                        tr_ob[a][b] += 1
            if c_t in ("odpoledne", "vecer"):
                pi = p_idx_c[c_t]
                if pi >= 0:
                    for a in draws[pi]:
                        for b in d_t:
                            tr_cas[c_t][a][b] += 1
                p_idx_c[c_t] = idx_t

        posl2 = [x for d in draws[-2:] for x in d]
        seg_cnt = [sum(1 for x in posl2 if (x - 1) // 7 == s) for s in range(7)]
        dead_segs = {s for s, cnt in enumerate(seg_cnt) if cnt >= 4}

        okno_fft = draws[-256:]
        L_fft = len(okno_fft)
        fft_skore = {}
        for c in range(1, 50):
            sig = [1.0 if c in d else 0.0 for d in okno_fft]
            prum = sum(sig) / max(1, L_fft)
            sig = [v - prum for v in sig]
            best_amp = 0.0
            best_faze = 0.0
            for k in range(2, L_fft // 4):
                re_s = sum(sig[t_i] * _m.cos(2 * _m.pi * k * t_i / L_fft) for t_i in range(L_fft))
                im_s = sum(sig[t_i] * _m.sin(2 * _m.pi * k * t_i / L_fft) for t_i in range(L_fft))
                amp = _m.hypot(re_s, im_s)
                if amp > best_amp:
                    best_amp = amp
                    faze = _m.atan2(-im_s, re_s)
                    best_faze = _m.cos(2 * _m.pi * k + faze)
            fft_skore[c] = best_amp * max(0.0, best_faze)

        top_fft = sorted(range(1, 50), key=lambda c: (-fft_skore[c], c))

        def generuj_variantu(nazev_tahu, zdroj_prima, zdroj_stejny, cil_cas):
            ml_skore = {}
            for c in range(1, 50):
                gap = (len(draws) - 1) - l_seen[c]
                mk_p = sum(tr_ob[a][c] for a in zdroj_prima) / max(1, len(draws))
                mk_s = sum(tr_cas[cil_cas][a][c] for a in zdroj_stejny) / max(1, len(draws) // 2)
                penalizace = -0.35 if ((c - 1) // 7) in dead_segs else 0.0
                ml_skore[c] = (e50[c] * 3.2) + (e1000[c] * 2.5) + min(gap, 35) * 0.015 + (mk_p * 1.8) + (mk_s * 1.5) + penalizace

            top_ml = sorted(range(1, 50), key=lambda c: (-ml_skore[c], c))

            vyber = []
            for c in top_ml:
                if c not in vyber:
                    vyber.append(c)
                if len(vyber) == 6:
                    break
            for c in top_fft:
                if c not in vyber:
                    vyber.append(c)
                if len(vyber) == 9:
                    break

            t1 = sorted(vyber[0:3])
            t2 = sorted(vyber[3:6])
            d1 = sorted(vyber[6:8])
            s1 = [vyber[8]]

            def badge_sk(typ, cisla, bg, bd, col):
                c_txt = " · ".join(f"{x:02d}" for x in cisla)
                return (
                    f"<span style='display:inline-block;padding:.22rem .55rem;border-radius:6px;"
                    f"margin:.15rem .3rem .15rem 0;font-family:\"IBM Plex Mono\",monospace;"
                    f"font-size:.85rem;background:{bg};border:1px solid {bd};color:{col};'>"
                    f"<b>{typ}:</b>{c_txt}</span>"
                )

            skupiny_html = (
                badge_sk("T (ML)", t1, "rgba(232,147,74,0.18)", "#e8934a", "#f3b078") +
                badge_sk("T (ML)", t2, "rgba(232,147,74,0.18)", "#e8934a", "#f3b078") +
                badge_sk("D (FFT)", d1, "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb") +
                badge_sk("S (FFT)", s1, "rgba(95,191,159,0.18)", "#5fbf9f", "#8ce0c4")
            )
            zdroj_info = f"přímý: {' · '.join(f'{x:02d}' for x in sorted(zdroj_prima))} | stejný čas: {' · '.join(f'{x:02d}' for x in sorted(zdroj_stejny))}"
            devitka_txt = " · ".join(f"{x:02d}" for x in sorted(vyber))
            return (
                f"<tr><td><b>{nazev_tahu}</b><br><span style='font-size:.78em;color:var(--text-dim)'>{zdroj_info}</span></td>"
                f"<td>{skupiny_html}</td>"
                f"<td class='mono-num'><b>{devitka_txt}</b></td></tr>"
            )

        r_odp = generuj_variantu("A) Příští ODPOLEDNÍ tah", tah_vec, tah_odp, "odpoledne")
        r_vec = generuj_variantu("B) Příští VEČERNÍ tah", tah_odp, tah_vec, "vecer")
        dead_txt = ", ".join(f"Sedmina {s+1} ({s*7+1:02d}–{(s+1)*7:02d})" for s in sorted(dead_segs)) if dead_segs else "žádná (pole je vyvážené)"

        return (
            '<section class="card">'
            '<h2>Samostatný rozpis R15: ML Logistická regrese + FFT Spektrální cykly (9 čísel) '
            '<span class="badge badge--good">adaptivní model · 2× Trojice + 1× Dvojice + 1× Sólo</span></h2>'
            '<p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">'
            'Kombinuje <b>6 nejsilnějších čísel z ML Logistické regrese</b> (do 2× Trojice pro stabilní jádro) a '
            '<b>3 cyklické kandidáty na vrcholu vlny z FFT analýzy</b> (do 1× Dvojice + 1× Sólo pro časování návratu), '
            f's automatickou penalizací přetížených dead-zón (aktuálně utlumené bloky: <b>{dead_txt}</b>).</p>'
            '<div style="overflow-x:auto"><table>'
            '<thead><tr><th style="width:28%">Cílové losování</th><th>Doporučené skupiny Maxa Kombi Plus</th><th style="width:24%">Kompletní devítka</th></tr></thead>'
            f'<tbody>{r_odp}{r_vec}</tbody></table></div></section>'
        )

    html_rozpis_r15 = _sestav_r15_html()


    # --- DOPLNĚK: EPOCHOVÁ STÁLOST (1000 TAHŮ), DRIFT A ROZPIS R16 ---
    print("[STAV] 2g2_pokr_r16. Počítám epochovou stálost (1000 tahů), drift a rozpis R16...")
    velikost_ep = 1000
    pocet_ep = max(1, n // velikost_ep)
    ep_pary = {}
    ep_trojice = {}
    ep_jadro_hlas = [0] * 50

    for ep_i in range(pocet_ep):
        usek = draws[ep_i * velikost_ep : (ep_i + 1) * velikost_ep]
        p_ep, t_ep = {}, {}
        for d in usek:
            for i in range(6):
                for j in range(i + 1, 6):
                    pr = (d[i], d[j])
                    p_ep[pr] = p_ep.get(pr, 0) + 1
                    ep_pary[pr] = ep_pary.get(pr, 0) + 1
            for i in range(6):
                for j in range(i + 1, 6):
                    for k in range(j + 1, 6):
                        tr = (d[i], d[j], d[k])
                        t_ep[tr] = t_ep.get(tr, 0) + 1
                        ep_trojice[tr] = ep_trojice.get(tr, 0) + 1
        top_t_ep = max(t_ep.items(), key=lambda x: x[1])[0] if t_ep else ()
        top_p_ep = sorted(p_ep.items(), key=lambda x: x[1], reverse=True)[:2]
        jadro_ep = set(top_t_ep)
        for pr, _ in top_p_ep:
            jadro_ep.update(pr)
        for c in jadro_ep:
            ep_jadro_hlas[c] += 1

    if n > 1500:
        posl_1000 = draws[-1000:]
        starsi = draws[:-1000]
        f_posl = [0] * 50
        f_starsi = [0] * 50
        for d in posl_1000:
            for c in d:
                f_posl[c] += 1
        for d in starsi:
            for c in d:
                f_starsi[c] += 1
        drift_list = []
        for c in range(1, 50):
            p_nov = f_posl[c] / 1000.0
            p_star = f_starsi[c] / len(starsi)
            rozdil_pct = (p_nov - p_star) * 100.0
            drift_list.append((rozdil_pct, c, f_posl[c], p_star * 1000.0))
        drift_list.sort(key=lambda x: -x[0])
        skokani = drift_list[:5]
        propadlici = drift_list[-5:][::-1]
    else:
        skokani, propadlici = [], []

    skore_r16 = {}
    for c in range(1, 50):
        vazba_p = sum(v for (a, b), v in ep_pary.items() if a == c or b == c)
        vazba_t = sum(v for (a, b, d_), v in ep_trojice.items() if c in (a, b, d_))
        ml_bonus = ep_jadro_hlas[c] / max(1, pocet_ep)
        skore_r16[c] = vazba_t * 2.5 + vazba_p * 0.5 + ml_bonus * 120.0

    def _sestav_r16_pro_cas(zdroj_tah):
        lokalni_skore = {}
        for c in range(1, 50):
            prechod_bonus = sum(1 for a in zdroj_tah if (min(a, c), max(a, c)) in ep_pary)
            lokalni_skore[c] = skore_r16[c] + prechod_bonus * 3.0
        top9 = sorted(range(1, 50), key=lambda c: (-lokalni_skore[c], c))[:9]
        pouzita = set()
        skupiny_html = []
        for _ in range(2):
            dost = [c for c in top9 if c not in pouzita]
            best_t = tuple(dost[:3])
            best_v = -1
            for i in range(len(dost)):
                for j in range(i + 1, len(dost)):
                    for k in range(j + 1, len(dost)):
                        tr = tuple(sorted((dost[i], dost[j], dost[k])))
                        v = ep_trojice.get(tr, 0)
                        if v > best_v:
                            best_v = v
                            best_t = tr
            pouzita.update(best_t)
            t_txt = " · ".join(f"{x:02d}" for x in best_t)
            skupiny_html.append(f"<span style='display:inline-block;padding:.2rem .5rem;border-radius:6px;margin:.15rem .25rem .15rem 0;font-family:monospace;font-size:.84rem;background:rgba(232,147,74,0.18);border:1px solid #e8934a;color:#f3b078;'><b>T:</b>{t_txt}</span>")
        dost = [c for c in top9 if c not in pouzita]
        best_p = tuple(sorted(dost[:2]))
        best_pv = -1
        for i in range(len(dost)):
            for j in range(i + 1, len(dost)):
                pr = tuple(sorted((dost[i], dost[j])))
                v = ep_pary.get(pr, 0)
                if v > best_pv:
                    best_pv = v
                    best_p = pr
        pouzita.update(best_p)
        p_txt = " · ".join(f"{x:02d}" for x in best_p)
        skupiny_html.append(f"<span style='display:inline-block;padding:.2rem .5rem;border-radius:6px;margin:.15rem .25rem .15rem 0;font-family:monospace;font-size:.84rem;background:rgba(79,168,216,0.18);border:1px solid #4fa8d8;color:#82c6eb;'><b>D:</b>{p_txt}</span>")
        solo_c = [c for c in top9 if c not in pouzita][0]
        skupiny_html.append(f"<span style='display:inline-block;padding:.2rem .5rem;border-radius:6px;margin:.15rem .25rem .15rem 0;font-family:monospace;font-size:.84rem;background:rgba(95,191,159,0.18);border:1px solid #5fbf9f;color:#8ce0c4;'><b>S:</b>{solo_c:02d}</span>")
        return "".join(skupiny_html)

    idx_o = [i for i, tm in enumerate(times) if tm == "odpoledne"]
    idx_v = [i for i, tm in enumerate(times) if tm == "vecer"]
    posl_o = draws[idx_o[-1]] if idx_o else draws[-1]
    posl_v = draws[idx_v[-1]] if idx_v else draws[-1]

    sk_r16_odp = _sestav_r16_pro_cas(posl_v)
    sk_r16_vec = _sestav_r16_pro_cas(posl_o)

    radky_drift = ""
    if skokani and propadlici:
        for (roz_s, c_s, f_s, o_s), (roz_p, c_p, f_p, o_p) in zip(skokani, propadlici):
            radky_drift += (
                f"<tr><td class='mono-num'><b style='color:#5fbf7a'>{c_s:02d}</b></td>"
                f"<td class='mono-num'>{f_s}× (oček. {o_s:.1f}×)</td>"
                f"<td class='mono-num' style='color:#5fbf7a'>{roz_s:+.2f} %</td>"
                f"<td style='border-left:2px solid var(--panel-border)' class='mono-num'><b style='color:#e0674f'>{c_p:02d}</b></td>"
                f"<td class='mono-num'>{f_p}× (oček. {o_p:.1f}×)</td>"
                f"<td class='mono-num' style='color:#e0674f'>{roz_p:+.2f} %</td></tr>"
            )

    html_karta_epochy_r16 = (
        f"<section class='card'>"
        f"<h2>Epochová stálost, detekce driftu a rozpis R16 (9 čísel) <span class='badge badge--good'>{pocet_ep} epoch po 1 000 tazích</span></h2>"
        f"<p style='color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;'>Rozdělení historie na <b>{pocet_ep} chronologických epoch po 1 000 tazích</b> už během 1. fáze výpočtu. Filtruje jednorázové historické výkyvy (jádrová stálost napříč epochami) a odhaluje drift v poslední epoše.</p>"
        f"<div style='overflow-x:auto;margin-bottom:1.1rem;'><table><thead><tr><th style='width:75px'>Kód</th><th style='width:40%'>Cílové losování</th><th>Rozpis R16 · Epochová stálost (2× Trojice + 1× Dvojice + 1× Sólo)</th></tr></thead>"
        f"<tbody><tr><td class='mono-num'><b>R16-O</b></td><td><b>Příští ODPOLEDNÍ tah</b><br><span style='font-size:.8em;color:var(--text-dim)'>Jádrová stálost epoch + vazba na posl. večer</span></td><td>{sk_r16_odp}</td></tr>"
        f"<tr><td class='mono-num'><b>R16-V</b></td><td><b>Příští VEČERNÍ tah</b><br><span style='font-size:.8em;color:var(--text-dim)'>Jádrová stálost epoch + vazba na posl. odpoledne</span></td><td>{sk_r16_vec}</td></tr></tbody></table></div>"
        f"<div class='vysledek-nadpis' style='margin-top:1rem;'>Detekce driftu: poslední epocha (1 000 tahů) vs. zbytek 25leté historie</div>"
        f"<div style='overflow-x:auto'><table><thead><tr><th>Skokan</th><th>Posl. 1000</th><th>Posun</th><th style='border-left:2px solid var(--panel-border)'>Propadlík</th><th>Posl. 1000</th><th>Posun</th></tr></thead>"
        f"<tbody>{radky_drift}</tbody></table></div></section>"
    )

    # --- DOPLNĚK: SROVNÁNÍ MODELŮ ZA POSLEDNÍCH 100 TAHŮ + ROZPIS VÍTĚZE ---
    def _sestav_skupiny_100(kandidati, co_m, struktura=(3, 3, 2, 1)):
        pool = []
        for c in kandidati:
            if 1 <= c <= 49 and c not in pool:
                pool.append(c)
        pouzita = set()
        vysl = []
        for vel in struktura:
            dost = [c for c in pool if c not in pouzita]
            if len(dost) < vel:
                break
            if vel == 1:
                pouzita.add(dost[0])
                vysl.append(("S", [dost[0]]))
            elif vel == 2:
                nej_p, nej_s = None, -1e9
                for i in range(len(dost)):
                    for j in range(i + 1, len(dost)):
                        a, b = dost[i], dost[j]
                        sc = co_m[a][b] - (i + j) * 0.5
                        if sc > nej_s:
                            nej_s, nej_p = sc, (a, b)
                if nej_p:
                    pouzita.update(nej_p)
                    vysl.append(("D", sorted(list(nej_p))))
            elif vel == 3:
                nej_t, nej_s = None, -1e9
                om = dost[:9]
                for i in range(len(om)):
                    for j in range(i + 1, len(om)):
                        for k in range(j + 1, len(om)):
                            a, b, c = om[i], om[j], om[k]
                            sc = (co_m[a][b] + co_m[a][c] + co_m[b][c]) - (i + j + k) * 0.8
                            if sc > nej_s:
                                nej_s, nej_t = sc, (a, b, c)
                if nej_t:
                    pouzita.update(nej_t)
                    vysl.append(("T", sorted(list(nej_t))))
        return vysl

    def _format_skupiny_100(skupiny):
        if not skupiny:
            return "<span style='color:var(--text-dim)'>Nedostatek dat</span>"
        casti = []
        for typ, cisla in skupiny:
            if typ == "T":
                bg, bd, col = "rgba(232,147,74,0.18)", "#e8934a", "#f3b078"
            elif typ == "D":
                bg, bd, col = "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb"
            else:
                bg, bd, col = "rgba(95,191,159,0.18)", "#5fbf9f", "#8ce0c4"
            c_txt = " · ".join(f"{c:02d}" for c in cisla)
            casti.append(
                f"<span style='display:inline-block;padding:.2rem .5rem;border-radius:6px;"
                f"margin:.15rem .25rem .15rem 0;font-family:\"IBM Plex Mono\",monospace;"
                f"font-size:.84rem;background:{bg};border:1px solid {bd};color:{col};'>"
                f"<b>{typ}:</b>{c_txt}</span>"
            )
        return "".join(casti)

    def _fft_skore_100(hist_draws, okno=256):
        sub = hist_draws[-okno:]
        m = len(sub)
        if m < 32:
            return {c: 0.0 for c in range(1, 50)}
        skore = {}
        for c in range(1, 50):
            sig = [1.0 if c in d else 0.0 for d in sub]
            prum = sum(sig) / m
            sig = [x - prum for x in sig]
            nej_amp, nej_faze = 0.0, 0.0
            for k in range(2, m // 4):
                re, im = 0.0, 0.0
                ang_step = 2.0 * math.pi * k / m
                for idx_s, val in enumerate(sig):
                    ang = ang_step * idx_s
                    re += val * math.cos(ang)
                    im -= val * math.sin(ang)
                amp = math.hypot(re, im)
                if amp > nej_amp:
                    nej_amp = amp
                    faze = math.atan2(im, re)
                    nej_faze = math.cos(2.0 * math.pi * k + faze)
            skore[c] = nej_amp * (1.0 + nej_faze)
        return skore

    def _spocitej_modely_9(idx_t, ref_prima, ref_stejny, cil_cas):
        sub = draws[:idx_t + 1]
        m_len = len(sub)
        f_all = [0] * 50
        l_seen = [-1] * 50
        co_m = [[0] * 50 for _ in range(50)]
        tr_ob = [[0] * 50 for _ in range(50)]
        tr_cas = {"odpoledne": [[0] * 50 for _ in range(50)], "vecer": [[0] * 50 for _ in range(50)]}
        seg_tr = [[0] * 7 for _ in range(7)]
        e50 = [6 / 49.0] * 50
        e150 = [6 / 49.0] * 50
        e1000 = [6 / 49.0] * 50
        a50, a150, a1000 = 2 / 51.0, 2 / 151.0, 2 / 1001.0

        last_idx_c = {"odpoledne": -1, "vecer": -1}
        for i, d in enumerate(sub):
            sd = set(d)
            for c in d:
                f_all[c] += 1
                l_seen[c] = i
            for c in range(1, 50):
                x = 1.0 if c in sd else 0.0
                e50[c] = a50 * x + (1 - a50) * e50[c]
                e150[c] = a150 * x + (1 - a150) * e150[c]
                e1000[c] = a1000 * x + (1 - a1000) * e1000[c]
            for p1 in range(6):
                for p2 in range(p1 + 1, 6):
                    u, v = d[p1], d[p2]
                    co_m[u][v] += 1
                    co_m[v][u] += 1
            if i >= 1:
                for u in sub[i - 1]:
                    for v in d:
                        tr_ob[u][v] += 1
                        seg_tr[(u - 1) // 7][(v - 1) // 7] += 1
            if i < len(times) and times[i] in ("odpoledne", "vecer"):
                ct = times[i]
                pi = last_idx_c[ct]
                if pi >= 0:
                    for u in sub[pi]:
                        for v in d:
                            tr_cas[ct][u][v] += 1
                last_idx_c[ct] = i

        # Epochová stálost po 1000 tazích
        ep_vel = 1000
        ep_vazby = Counter()
        for start_e in range(0, m_len, ep_vel):
            blok_e = sub[start_e:start_e + ep_vel]
            if len(blok_e) < 100:
                continue
            bc = Counter()
            for d in blok_e:
                for p1 in range(6):
                    for p2 in range(p1 + 1, 6):
                        bc[d[p1]] += 1
                        bc[d[p2]] += 1
            for num_e, _ in bc.most_common(12):
                ep_vazby[num_e] += 1

        # 1. Tabulka B (Cílové sedminy + EMA 150)
        ved_seg = sorted(range(7), key=lambda s: -sum(seg_tr[(a - 1) // 7][s] for a in ref_prima))[:3]
        tab_b = []
        for s in ved_seg:
            top_s = sorted(range(s * 7 + 1, (s + 1) * 7 + 1), key=lambda c: -e150[c])[:3]
            tab_b.extend(top_s)
        tab_b = list(dict.fromkeys(tab_b))[:9]

        # 2. Ortogonální rozpis (3x EMA 150 + 3x Markov + 3x COLD)
        ema_top = sorted(range(1, 50), key=lambda c: -e150[c])
        mkv_top = sorted(range(1, 50), key=lambda c: -sum(tr_ob[a][c] for a in ref_prima))
        cld_top = sorted(range(1, 50), key=lambda c: (l_seen[c], c))
        ort = []
        for lst_src in (ema_top, mkv_top, cld_top):
            added = 0
            for c in lst_src:
                if c not in ort:
                    ort.append(c)
                    added += 1
                if added == 3:
                    break

        # 3. Turnaj T5 Kitchen Sink (pořadový součet frekvence + mezery + Markov)
        r_hot = {c: i for i, c in enumerate(sorted(range(1, 50), key=lambda c: -f_all[c]))}
        r_cld = {c: i for i, c in enumerate(cld_top)}
        r_mkv = {c: i for i, c in enumerate(mkv_top)}
        t5_ks = sorted(range(1, 50), key=lambda c: r_hot[c] + r_cld[c] + r_mkv[c])[:9]

        # 4. Křížový průnik 10 sekcí (vážený konsenzus EMA + přechody + gapy)
        gapy = {c: (m_len - 1) - l_seen[c] for c in range(1, 50)}
        mat_sc = tr_cas[cil_cas] if cil_cas in ("odpoledne", "vecer") else tr_ob
        mkv_sc = sorted(range(1, 50), key=lambda c: -sum(mat_sc[a][c] for a in ref_stejny))
        b_k10 = Counter()
        for idx_p, c in enumerate(ema_top[:10]):
            b_k10[c] += 3.0 * (1 - idx_p * 0.05)
        for idx_p, c in enumerate(mkv_top[:8]):
            b_k10[c] += 2.8 * (1 - idx_p * 0.05)
        for idx_p, c in enumerate(mkv_sc[:8]):
            b_k10[c] += 2.8 * (1 - idx_p * 0.05)
        for idx_p, c in enumerate(cld_top[:6]):
            b_k10[c] += 4.5 * (1 - idx_p * 0.05)
        k10 = [c for c, _ in b_k10.most_common(9)]

        # 5. Rozpis R15: ML vážený model + FFT cykly
        dead_seg = Counter((c - 1) // 7 for d in sub[-2:] for c in d)
        fft_sc = _fft_skore_100(sub, 256)
        ml_sc = {}
        for c in range(1, 50):
            pen = -0.35 if dead_seg[(c - 1) // 7] >= 4 else 0.0
            ml_sc[c] = (e50[c] * 12.0 + e1000[c] * 10.0 + gapy[c] * 0.025 +
                        sum(tr_ob[a][c] for a in ref_prima) * 0.008 + ep_vazby[c] * 0.05 + pen)
        ml_top = sorted(range(1, 50), key=lambda c: -ml_sc[c])
        fft_top = sorted(range(1, 50), key=lambda c: -fft_sc[c])
        r15 = list(dict.fromkeys(ml_top[:6] + fft_top[:6]))[:9]

        # 6. Rozpis R16: Epochová stálost
        r16 = sorted(range(1, 50), key=lambda c: (-ep_vazby[c], -e1000[c], c))[:9]

        return {
            "Tabulka B (Cílové sedminy)": tab_b,
            "Ortogonální rozpis (EMA+Mkv+Cold)": ort,
            "Turnaj T5 (Kitchen Sink)": t5_ks,
            "Křížový průnik 10 sekcí": k10,
            "Rozpis R15 (ML + FFT cykly)": r15,
            "Rozpis R16 (Epochová stálost)": r16,
        }, co_m

    okno_bt = min(100, n - 500)
    modely_nazvy = [
        "Tabulka B (Cílové sedminy)",
        "Ortogonální rozpis (EMA+Mkv+Cold)",
        "Turnaj T5 (Kitchen Sink)",
        "Křížový průnik 10 sekcí",
        "Rozpis R15 (ML + FFT cykly)",
        "Rozpis R16 (Epochová stálost)",
        "Náhodný výběr (kontrola)",
    ]
    stat_100 = {m: {"trefy": 0, "ge1": 0, "ge2": 0, "ge3": 0} for m in modely_nazvy}
    rng_100 = random.Random(100)

    start_bt = n - okno_bt - 1
    for t_bt in range(start_bt, n - 1):
        cil_c = times[t_bt + 1] if (t_bt + 1) < len(times) else "vecer"
        ref_p = draws[t_bt]
        ref_s = ref_p
        for back in range(t_bt, max(-1, t_bt - 10), -1):
            if back < len(times) and times[back] == cil_c:
                ref_s = draws[back]
                break
        pred_dict, _ = _spocitej_modely_9(t_bt, ref_p, ref_s, cil_c)
        pred_dict["Náhodný výběr (kontrola)"] = rng_100.sample(range(1, 50), 9)
        skut = set(draws[t_bt + 1])
        for m_naz in modely_nazvy:
            tr = len(set(pred_dict[m_naz]) & skut)
            stat_100[m_naz]["trefy"] += tr
            if tr >= 1:
                stat_100[m_naz]["ge1"] += 1
            if tr >= 2:
                stat_100[m_naz]["ge2"] += 1
            if tr >= 3:
                stat_100[m_naz]["ge3"] += 1

    zeb_100 = []
    for m_naz in modely_nazvy:
        st = stat_100[m_naz]
        prum = st["trefy"] / max(1, okno_bt)
        zeb_100.append((prum, m_naz, st))
    zeb_100.sort(key=lambda x: -x[0])

    # Vítěz ze soutěžících modelů (bez kontroly)
    soutezici_100 = [x for x in zeb_100 if "Náhodný výběr" not in x[1]]
    vitez_100_nazev = soutezici_100[0][1]
    vitez_100_prum = soutezici_100[0][0]

    radky_100 = []
    for por_100, (prum, m_naz, st) in enumerate(zeb_100, 1):
        rozdil = prum - (9.0 * 6.0 / 49.0)
        je_vit = (m_naz == vitez_100_nazev)
        bg_r = "background:rgba(95,191,122,0.16);" if je_vit else ""
        radky_100.append(
            f"<tr style='{bg_r}'>"
            f"<td class='mono-num'><b>{por_100}.</b></td>"
            f"<td><b>{m_naz}</b>{' <span class="badge badge--good">VÍTĚZ 100 TAHŮ</span>' if je_vit else ''}</td>"
            f"<td class='mono-num'><b>{prum:.4f}</b></td>"
            f"<td class='mono-num' style='color:{'#5fbf7a' if rozdil > 0 else '#e0674f'}'>{rozdil:+.4f}</td>"
            f"<td class='mono-num'>{st['ge1']}× ({st['ge1']/okno_bt*100:.0f} %)</td>"
            f"<td class='mono-num'>{st['ge2']}× ({st['ge2']/okno_bt*100:.0f} %)</td>"
            f"<td class='mono-num'>{st['ge3']}× ({st['ge3']/okno_bt*100:.1f} %)</td>"
            f"</tr>"
        )

    # Výpočet konkrétního rozpisu vítěze pro příští ODPOLEDNÍ i VEČERNÍ tah
    idx_odp_all = [i for i, tm in enumerate(times) if tm == "odpoledne"]
    idx_vec_all = [i for i, tm in enumerate(times) if tm == "vecer"]
    posl_odp = draws[idx_odp_all[-1]] if idx_odp_all else draws[-1]
    posl_vec = draws[idx_vec_all[-1]] if idx_vec_all else draws[-1]

    pred_odp_dnes, co_akt = _spocitej_modely_9(n - 1, posl_vec, posl_odp, "odpoledne")
    pred_vec_dnes, _ = _spocitej_modely_9(n - 1, posl_odp, posl_vec, "vecer")

    vit_cisla_odp = pred_odp_dnes[vitez_100_nazev]
    vit_cisla_vec = pred_vec_dnes[vitez_100_nazev]

    vit_skupiny_odp = _sestav_skupiny_100(vit_cisla_odp, co_akt, (3, 3, 2, 1))
    vit_skupiny_vec = _sestav_skupiny_100(vit_cisla_vec, co_akt, (3, 3, 2, 1))

    html_srovnani_vitez_100 = f"""
  <section class="card">
    <h2>Srovnávací žebříček modelů za posledních {okno_bt} tahů + Automatický rozpis vítěze
      <span class="badge badge--good">vítěz: {vitez_100_nazev} ({vitez_100_prum:.4f} trefy/tah)</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Přímý walk-forward souboj všech hlavních modelů (včetně <b>R15 ML + FFT</b> a <b>R16 Epochová stálost</b>)
      na 9 vybraných číslech za posledních {okno_bt} slosování (teoretické očekávání čisté náhody = 1,1020 trefy/tah).
    </p>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Model / Strategie (9 čísel)</th>
            <th>Průměr tref</th>
            <th>Vs. teorie</th>
            <th>Aspoň 1 trefa</th>
            <th>Aspoň 2 trefy</th>
            <th>3+ trefy</th>
          </tr>
        </thead>
        <tbody>{''.join(radky_100)}</tbody>
      </table>
    </div>

    <div style="margin-top:1.3rem;padding:1rem;border-radius:8px;background:rgba(95,191,122,0.08);border:1px solid rgba(95,191,122,0.35);">
      <div class="vysledek-nadpis" style="margin:0 0 .6rem;color:#8ce0c4;">
        Automatický rozpis vítězného modelu ({vitez_100_nazev}) pro Maxa Kombi Plus (2× Trojice + 1× Dvojice + 1× Sólo)
      </div>
      <div style="margin-bottom:.7rem;">
        <div style="font-size:.84rem;color:var(--text-dim);margin-bottom:.25rem;">
          <b>A) Příští ODPOLEDNÍ tah</b> — vybraná devítka: <span class="mono">{' · '.join(f'{c:02d}' for c in sorted(vit_cisla_odp))}</span>
        </div>
        <div>{_format_skupiny_100(vit_skupiny_odp)}</div>
      </div>
      <div>
        <div style="font-size:.84rem;color:var(--text-dim);margin-bottom:.25rem;">
          <b>B) Příští VEČERNÍ tah</b> — vybraná devítka: <span class="mono">{' · '.join(f'{c:02d}' for c in sorted(vit_cisla_vec))}</span>
        </div>
        <div>{_format_skupiny_100(vit_skupiny_vec)}</div>
      </div>
    </div>
  </section>
"""

    # --- DOPLNĚK: INTERAKTIVNÍ TRENDOVÝ ROZDĚLOVAČ SKUPIN (EMA + LIFT + GEOMETRIE) ---
    html_trendovy_rozdelovac = '''
  <section class="card" id="trend-rozdelovac-card">
    <h2>Trendový a strukturální optimalizátor skupin (Maxa Kombi Plus)
      <span class="badge badge--good">interaktivní · EMA 150 + Lift + Geometrie sedmin</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .9rem;">
      Na rozdíl od statické Sekce 57 (která bere jen starou historii bez trendu) skládá tento nástroj ze zadaných <b>6 až 15 čísel</b>
      sázkové skupiny podle <b>aktuální vlny (40 % EMA 150)</b>, <b>skutečné přitažlivosti (35 % Lift)</b> a <b>geometrie pole (25 % rozprostření sedmin)</b>.
      Zároveň automaticky vyčlení nejsilnější jednotlivá čísla jako <b>Sólo pojistky</b>.
    </p>
    <div style="display:flex; flex-wrap:wrap; gap:.8rem 1.2rem; align-items:end; margin-bottom:.8rem;">
      <div style="flex:1 1 320px;">
        <label class="eyebrow" style="display:block; margin-bottom:.3rem;">Zadej 6–15 vybraných čísel (oddělená čárkou nebo mezerou)</label>
        <input id="tr-vstup" type="text" class="prechod-select" style="width:100%; font-size:.95rem;"
          placeholder="např. 02, 05, 12, 15, 16, 21, 23, 25, 26, 33, 36, 43, 45">
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.3rem;">Počet Sólo pojistek</label>
        <select id="tr-sola" class="prechod-select">
          <option value="0">0 sól (jen T + D)</option>
          <option value="1">1 sólo</option>
          <option value="2" selected>2 sóla (doporučeno)</option>
          <option value="3">3 sóla</option>
        </select>
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.3rem;">Priorita skládání</label>
        <select id="tr-rezim" class="prechod-select">
          <option value="vyvazeny" selected>Vyvážený (40% EMA + 35% Lift + 25% Geom.)</option>
          <option value="trend">Maximální aktuální trend (70% EMA 150)</option>
          <option value="lift">Maximální historický Lift (70% Lift)</option>
        </select>
      </div>
      <div>
        <button type="button" id="tr-spocitat" class="prechod-select" style="background:rgba(95,191,122,0.22); border-color:#5fbf7a; font-weight:600;">
          Optimalizovat skupiny
        </button>
      </div>
    </div>
    <p id="tr-chyba" style="color:#e0674f; font-size:.84rem; display:none; margin:.4rem 0;"></p>
    <div id="tr-vysledek" style="display:none; margin-top:.8rem;">
      <div id="tr-odznaky" style="margin-bottom:.8rem;"></div>
      <div style="overflow-x:auto">
        <table>
          <thead>
            <tr>
              <th style="width:65px">Skupina</th>
              <th style="width:75px">Typ</th>
              <th style="width:130px">Čísla</th>
              <th style="width:95px">Celk. skóre</th>
              <th style="width:105px">EMA 150 vlna</th>
              <th style="width:95px">Hist. Lift</th>
              <th>Geometrie sedmin a zdůvodnění</th>
            </tr>
          </thead>
          <tbody id="tr-tbody"></tbody>
        </table>
      </div>
      <div id="tr-opis" class="mono" style="margin-top:.8rem; padding:.65rem .8rem; background:rgba(255,255,255,0.03); border:1px solid var(--panel-border); border-radius:6px; font-size:.84rem;"></div>
    </div>
    <script>
    (function() {
      const D = window.MAXA_DRAWS || [];
      const $ = id => document.getElementById(id);
      const pad = n => String(n).padStart(2, '0');
      const sedmina = n => Math.floor((n - 1) / 7) + 1;

      function parsuj(txt) {
        const nums = (txt.split(/[^0-9]+/) || []).map(Number).filter(n => n >= 1 && n <= 49);
        return Array.from(new Set(nums));
      }

      const N = D.length;
      const alpha = 2 / 151;
      const ema150 = new Float64Array(50).fill(6 / 49);
      const co2 = Array.from({length: 50}, () => new Int32Array(50));
      const emaCo2 = Array.from({length: 50}, () => new Float64Array(50));

      for (let t = 0; t < N; t++) {
        const tah = D[t];
        const s = new Uint8Array(50);
        for (let i = 0; i < tah.length; i++) s[tah[i]] = 1;
        for (let c = 1; c <= 49; c++) {
          ema150[c] = alpha * s[c] + (1 - alpha) * ema150[c];
        }
        for (let i = 0; i < tah.length; i++) {
          for (let j = i + 1; j < tah.length; j++) {
            const a = tah[i], b = tah[j];
            co2[a][b]++; co2[b][a]++;
            if (t >= N - 400) { emaCo2[a][b] += 1; emaCo2[b][a] += 1; }
          }
        }
      }

      function hodnotSkupinu(arr, rezim) {
        const k = arr.length;
        const avgEma = arr.reduce((acc, c) => acc + ema150[c], 0) / k;
        const emaRatio = avgEma / (6 / 49);

        let lift = 1.0;
        let recBoost = 1.0;
        const exp2 = Math.max(1, N * (30 / (49 * 48)));
        const expRec = Math.max(1, Math.min(400, N) * (30 / (49 * 48)));

        if (k === 2) {
          const [a, b] = arr;
          lift = co2[a][b] / exp2;
          recBoost = emaCo2[a][b] / expRec;
        } else if (k === 3) {
          const [a, b, c] = arr;
          lift = (co2[a][b] + co2[a][c] + co2[b][c]) / (3 * exp2);
          recBoost = (emaCo2[a][b] + emaCo2[a][c] + emaCo2[b][c]) / (3 * expRec);
        }

        const segs = new Set(arr.map(sedmina));
        const geomScore = k === 1 ? 1.0 : (segs.size / k);
        const trendComp = 0.6 * emaRatio + 0.4 * Math.min(2.0, recBoost);

        let wE = 0.40, wL = 0.35, wG = 0.25;
        if (rezim === 'trend') { wE = 0.70; wL = 0.15; wG = 0.15; }
        else if (rezim === 'lift') { wE = 0.15; wL = 0.70; wG = 0.15; }

        const total = (wE * trendComp + wL * lift + wG * geomScore) * 100;
        return { total, emaRatio, lift, geomScore, segsCount: segs.size };
      }

      $('tr-spocitat').addEventListener('click', function() {
        const err = $('tr-chyba');
        err.style.display = 'none';
        const nums = parsuj($('tr-vstup').value);
        if (nums.length < 6 || nums.length > 15) {
          err.textContent = `Zadej prosím 6 až 15 různých čísel (1–49). Aktuálně rozpoznáno: ${nums.length}.`;
          err.style.display = 'block';
          $('tr-vysledek').style.display = 'none';
          return;
        }

        const rezim = $('tr-rezim').value;
        let pocetSol = parseInt($('tr-sola').value, 10) || 0;
        if (nums.length - pocetSol < 4) pocetSol = Math.max(0, nums.length - 4);

        const serazenaSolo = nums.slice().sort((a, b) => ema150[b] - ema150[a]);
        const vybranaSola = serazenaSolo.slice(0, pocetSol);
        let zbytek = nums.filter(c => !vybranaSola.includes(c)).sort((a, b) => a - b);

        let nT = Math.floor(zbytek.length / 3);
        let rem = zbytek.length % 3;
        let nD = 0;
        if (rem === 1 && nT >= 1) { nT -= 1; nD = 2; }
        else if (rem === 2) { nD = 1; }
        else if (rem === 1 && nT === 0) { vybranaSola.push(zbytek.pop()); }

        const skupiny = [];
        const pouzita = new Set();

        for (let t = 0; t < nT; t++) {
          const dost = zbytek.filter(c => !pouzita.has(c));
          let best = null, bestSc = -1;
          for (let i = 0; i < dost.length; i++) {
            for (let j = i + 1; j < dost.length; j++) {
              for (let k = j + 1; k < dost.length; k++) {
                const cand = [dost[i], dost[j], dost[k]];
                const h = hodnotSkupinu(cand, rezim);
                if (h.total > bestSc) { bestSc = h.total; best = { typ: 'Trojice', kodTyp: 'T', cisla: cand, h }; }
              }
            }
          }
          if (best) { best.cisla.forEach(c => pouzita.add(c)); skupiny.push(best); }
        }

        for (let d = 0; d < nD; d++) {
          const dost = zbytek.filter(c => !pouzita.has(c));
          let best = null, bestSc = -1;
          for (let i = 0; i < dost.length; i++) {
            for (let j = i + 1; j < dost.length; j++) {
              const cand = [dost[i], dost[j]];
              const h = hodnotSkupinu(cand, rezim);
              if (h.total > bestSc) { bestSc = h.total; best = { typ: 'Dvojice', kodTyp: 'D', cisla: cand, h }; }
            }
          }
          if (best) { best.cisla.forEach(c => pouzita.add(c)); skupiny.push(best); }
        }

        zbytek.filter(c => !pouzita.has(c)).forEach(c => vybranaSola.push(c));
        vybranaSola.sort((a, b) => ema150[b] - ema150[a]).forEach(c => {
          skupiny.push({ typ: 'Sólo', kodTyp: 'S', cisla: [c], h: hodnotSkupinu([c], rezim) });
        });

        const pismena = 'ABCDEFGHIJKLMNO';
        $('tr-odznaky').innerHTML = skupiny.map((g, idx) => {
          const bg = g.kodTyp === 'T' ? 'rgba(232,147,74,0.18)' : (g.kodTyp === 'D' ? 'rgba(79,168,216,0.18)' : 'rgba(95,191,159,0.18)');
          const bd = g.kodTyp === 'T' ? '#e8934a' : (g.kodTyp === 'D' ? '#4fa8d8' : '#5fbf9f');
          const col = g.kodTyp === 'T' ? '#f3b078' : (g.kodTyp === 'D' ? '#82c6eb' : '#8ce0c4');
          return `<span style="display:inline-block;padding:.25rem .55rem;border-radius:6px;margin:.2rem .3rem .2rem 0;font-family:'IBM Plex Mono',monospace;font-size:.86rem;background:${bg};border:1px solid ${bd};color:${col};"><b>${pismena[idx]} (${g.kodTyp}):</b> ${g.cisla.map(pad).join(' · ')}</span>`;
        }).join('');

        $('tr-tbody').innerHTML = skupiny.map((g, idx) => {
          const geomTxt = g.kodTyp === 'S'
            ? `Sedmina ${sedmina(g.cisla[0])} · samostatná pojistka proti sérii proher`
            : `${g.h.segsCount} z ${g.cisla.length} sedmin (${g.cisla.map(c => 'S' + sedmina(c)).join(', ')})`;
          return `<tr>
            <td class="mono-num"><b>${pismena[idx]}</b></td>
            <td><b>${g.typ}</b></td>
            <td class="mono-num"><b style="color:#ffd54f">${g.cisla.map(pad).join(' · ')}</b></td>
            <td class="mono-num"><b>${g.h.total.toFixed(1)} b.</b></td>
            <td class="mono-num">${(g.h.emaRatio * 100).toFixed(0)} % průměru</td>
            <td class="mono-num">${g.kodTyp === 'S' ? '–' : g.h.lift.toFixed(2) + '×'}</td>
            <td style="font-size:.82em;color:var(--text-dim)">${geomTxt}</td>
          </tr>`;
        }).join('');

        $('tr-opis').innerHTML = '<b>Rychlý opis na sázenku:</b> ' + skupiny.map((g, idx) => `${pismena[idx]}: ${g.cisla.map(pad).join(', ')}`).join(' &nbsp;|&nbsp; ');
        $('tr-vysledek').style.display = 'block';
      });
    })();
    </script>
  </section>
'''


    # --- TRENDOVY OPTIMALIZATOR SKUPIN (T / D / S) ---
    ema150_opt = [6 / 49.0] * 50
    a150_opt = 2 / 151.0
    co_ema_opt = [[0.0] * 50 for _ in range(50)]
    co_all_opt = [[0] * 50 for _ in range(50)]
    for d_opt in draws:
        s_opt = set(d_opt)
        for c in range(1, 50):
            ema150_opt[c] = a150_opt * (1.0 if c in s_opt else 0.0) + (1.0 - a150_opt) * ema150_opt[c]
        for i in range(6):
            for j in range(i + 1, 6):
                a, b = d_opt[i], d_opt[j]
                co_all_opt[a][b] += 1
                co_all_opt[b][a] += 1
        for a in range(1, 50):
            for b in range(a + 1, 50):
                val = a150_opt * (1.0 if (a in s_opt and b in s_opt) else 0.0) + (1.0 - a150_opt) * co_ema_opt[a][b]
                co_ema_opt[a][b] = val
                co_ema_opt[b][a] = val
    import json as _jopt
    opt_json = _jopt.dumps({
        'ema': {str(c): round(ema150_opt[c] * 100, 3) for c in range(1, 50)},
        'co_ema': {f'{a}-{b}': round(co_ema_opt[a][b] * 1000, 3) for a in range(1, 50) for b in range(a + 1, 50)},
        'co_all': {f'{a}-{b}': co_all_opt[a][b] for a in range(1, 50) for b in range(a + 1, 50)},
        'n': len(draws)
    }, separators=(',', ':'))
    html_karta_trend_opt = (
        '<section class="card" id="trend-opt-sekce"><h2>Trendovy a strukturalni optimalizator skupin (EMA 150 + Lift + Sedminy)</h2><p style="font-size:13px;opacity:.8">Sklada skupiny podle EMA 150 trendu (40 %), historickeho Liftu dvojic (35 %) a rozprostreni sedmin (25 %).</p><div style="display:flex;flex-wrap:wrap;gap:8px;align-items:end;margin-bottom:10px;"><div><label>Vybrana cisla (6-15)</label><br><input id="to-cisla" value="15, 21, 36, 40, 26, 05, 46, 02, 11, 08, 43, 37, 12, 18" oninput="runOptMaxa()" style="width:320px"></div><div><label>Struktura</label><br><select id="to-rez" onchange="runOptMaxa()"><option value="auto" selected>Auto</option><option value="vlastni">Vlastni T/D/S</option></select></div><div><label>Trojic</label><br><input id="to-t" type="number" value="2" onchange="runOptMaxa()" style="width:55px"></div><div><label>Dvojic</label><br><input id="to-d" type="number" value="2" onchange="runOptMaxa()" style="width:55px"></div><div><label>Sol</label><br><input id="to-s" type="number" value="4" onchange="runOptMaxa()" style="width:55px"></div><div><label>Priorita</label><br><select id="to-vaha" onchange="runOptMaxa()"><option value="vyvazeny">Vyvazeny (EMA+Lift+Geom)</option><option value="trend">Max EMA 150</option><option value="lift">Max Lift</option></select></div><div><button type="button" onclick="runOptMaxa()">Optimalizovat</button></div></div><p id="to-err" style="color:#e0674f;display:none"></p><div id="to-out"></div></section>'
        + '<script>(function(){var OPT=' + opt_json + ';' + 'window.runOptMaxa=function(){var c=document.getElementById(\'to-cisla\').value.split(/[^0-9]+/),r=document.getElementById(\'to-rez\').value,v=document.getElementById(\'to-vaha\').value,cs=[];for(var i=0;i<c.length;i++){var n=+c[i];if(n>=1&&n<=49&&cs.indexOf(n)<0)cs.push(n);}var e=document.getElementById(\'to-err\'),o=document.getElementById(\'to-out\');if(cs.length<6||cs.length>15){e.textContent=\'Zadej 6-15 cisel\';e.style.display=\'block\';return;}e.style.display=\'none\';var a=(r===\'auto\'),nT=+document.getElementById(\'to-t\').value||0,nD=+document.getElementById(\'to-d\').value||0,nS=+document.getElementById(\'to-s\').value||0;[\'to-t\',\'to-d\',\'to-s\'].forEach(function(id){document.getElementById(id).disabled=a;});if(a){nS=cs.length>=12?4:(cs.length>=9?3:2);var z=cs.length-nS;nT=Math.floor(z/3);nD=z%3===2?1:(z%3===1&&nT>0?(nT--,2):0);document.getElementById(\'to-t\').value=nT;document.getElementById(\'to-d\').value=nD;document.getElementById(\'to-s\').value=nS;}var p=function(x){return x<10?\'0\'+x:\'\'+x;},sed=function(x){return Math.floor((x-1)/7)+1;},kp=function(x,y){return x<y?x+\'-\'+y:y+\'-\'+x;};var sk=function(g){var wE=0.4,wL=0.35,wG=0.25;if(v===\'trend\'){wE=0.7;wL=0.15;wG=0.15;}if(v===\'lift\'){wE=0.15;wL=0.7;wG=0.15;}if(g.length===1)return OPT.ema[g[0]]||0;var sE=0,sL=0,cnt=0,ec=OPT.n*(30/(49*48)),uS={};for(var i=0;i<g.length;i++){sE+=OPT.ema[g[i]]||0;uS[sed(g[i])]=1;for(var j=i+1;j<g.length;j++){var k=kp(g[i],g[j]);sE+=(OPT.co_ema[k]||0)*2.5;sL+=(ec>0?(OPT.co_all[k]||0)/ec:1)*10;cnt++;}}return wE*(sE/g.length)+wL*(sL/Math.max(1,cnt))+wG*(Object.keys(uS).length/g.length)*15;};var komb=function(arr,k){var res=[];(function rec(s,cur){if(cur.length===k){res.push(cur.slice());return;}for(var i=s;i<arr.length;i++){cur.push(arr[i]);rec(i+1,cur);cur.pop();}})(0,[]);return res;};var u={},out=[],pis=\'ABCDEFGHIJKLMNO\';var sSorted=cs.slice().sort(function(x,y){return (OPT.ema[y]||0)-(OPT.ema[x]||0);});for(var i=0;i<nS&&sSorted[i];i++){u[sSorted[i]]=1;out.push({t:\'Solo (kotva)\',k:\'S\',c:[sSorted[i]],s:sk([sSorted[i]])});}for(var i=0;i<nT;i++){var zb=cs.filter(function(x){return !u[x];});if(zb.length<3)break;var best=komb(zb,3).map(function(g){return{g:g,s:sk(g)};}).sort(function(x,y){return y.s-x.s;})[0];best.g.forEach(function(x){u[x]=1;});out.push({t:\'Trojice\',k:\'T\',c:best.g.sort(function(x,y){return x-y;}),s:best.s});}for(var i=0;i<nD;i++){var zb=cs.filter(function(x){return !u[x];});if(zb.length<2)break;var best=komb(zb,2).map(function(g){return{g:g,s:sk(g)};}).sort(function(x,y){return y.s-x.s;})[0];best.g.forEach(function(x){u[x]=1;});out.push({t:\'Dvojice\',k:\'D\',c:best.g.sort(function(x,y){return x-y;}),s:best.s});}var op=out.map(function(x,i){return pis[i]+\'(\'+x.k+\'): \'+x.c.map(p).join(\', \');}).join(\' | \');o.innerHTML=\'<table><tr><th>Sk.</th><th>Typ</th><th>Cisla</th><th>Sedminy</th><th>Skore</th></tr>\'+out.map(function(x,i){var sd=[];x.c.forEach(function(n){var s=sed(n);if(sd.indexOf(s)<0)sd.push(s);});return \'<tr><td><b>\'+pis[i]+\'</b></td><td>\'+x.t+\'</td><td><b>\'+x.c.map(p).join(\' . \')+\'</b></td><td>\'+sd.join(\'. \')+\'. sedm.</td><td>\'+x.s.toFixed(1)+\' b.</td></tr>\';}).join(\'\')+\'</table><div style="margin-top:8px;font-size:13px"><b>Opis na sazenku:</b> \'+op+\'</div>\';};window.runOptMaxa();' + '})();</script>'
    )

    # --- KOTVENA PREDIKCNI SESTAVA (SJEDNOCENY ENGINE + PAROVY LIFT) ---
    import itertools as _it
    ema150_p = [6 / 49.0] * 50
    ema50_p = [6 / 49.0] * 50
    a150_p, a50_p = 2 / 151.0, 2 / 51.0
    last_s_p = [-1] * 50
    trans_ob_p = [[0] * 50 for _ in range(50)]
    co_ema_p = [[0.0] * 50 for _ in range(50)]
    co_all_p = [[0] * 50 for _ in range(50)]
    for idx_t, d_t in enumerate(draws):
        s_t = set(d_t)
        for c in range(1, 50):
            t = 1.0 if c in s_t else 0.0
            ema150_p[c] = a150_p * t + (1.0 - a150_p) * ema150_p[c]
            ema50_p[c] = a50_p * t + (1.0 - a50_p) * ema50_p[c]
            if c in s_t:
                last_s_p[c] = idx_t
        if idx_t >= 1:
            for a in draws[idx_t - 1]:
                for b in d_t:
                    trans_ob_p[a][b] += 1
        for i in range(6):
            for j in range(i + 1, 6):
                a, b = d_t[i], d_t[j]
                co_all_p[a][b] += 1
                co_all_p[b][a] += 1
        for a in range(1, 50):
            for b in range(a + 1, 50):
                v = a150_p * (1.0 if (a in s_t and b in s_t) else 0.0) + (1.0 - a150_p) * co_ema_p[a][b]
                co_ema_p[a][b] = v
                co_ema_p[b][a] = v

    n_tot = len(draws)
    gapy_p = {c: (n_tot - 1) - last_s_p[c] for c in range(1, 50)}
    ec_p = n_tot * (30.0 / (49.0 * 48.0))

    def _skore_skupiny_sj(grupa):
        if len(grupa) == 1:
            return ema150_p[grupa[0]] * 100.0
        s_e, s_l, p = 0.0, 0.0, 0
        for i in range(len(grupa)):
            s_e += ema150_p[grupa[i]] * 100.0
            for j in range(i + 1, len(grupa)):
                a, b = grupa[i], grupa[j]
                s_e += (co_ema_p[a][b] * 1000.0) * 2.5
                s_f = (co_all_p[a][b] / ec_p) if ec_p > 0 else 1.0
                s_l += s_f * 10.0
                p += 1
        sedm = len({(c - 1) // 7 for c in grupa}) / len(grupa) * 15.0
        return 0.40 * (s_e / len(grupa)) + 0.35 * (s_l / max(1, p)) + 0.25 * sedm

    q = chr(34)
    def _vypocet_kotvy(nazev_casu, ikona_casu, z_primy, z_stejny, mat_s):
        soucet_posl = sum(z_primy)
        if soucet_posl < 122:
            reg_txt = f'Nizky soucet ({soucet_posl}) -> tlak na vyssi cisla.'
            reg_bonus = {25: 3.5, 21: 3.0, 40: 2.5}
        elif soucet_posl > 178:
            reg_txt = f'Vysoky soucet ({soucet_posl}) -> tlak na nizsi cisla.'
            reg_bonus = {8: 3.5, 15: 3.5, 21: 3.0, 5: 2.5}
        else:
            reg_txt = f'Vyvazeny soucet minuleho tahu ({soucet_posl}).'
            reg_bonus = {15: 2.0, 36: 2.0}
        skore_shody = {}
        for c in range(1, 50):
            s_ema = ema150_p[c] * 55.0 + ema50_p[c] * 25.0
            s_mkv = sum(trans_ob_p[a][c] for a in z_primy) / max(1, n_tot) * 35.0
            s_stj = sum(mat_s[a][c] for a in z_stejny) / max(1, n_tot // 2) * 30.0
            s_gap = min(gapy_p[c], 45) * 0.14
            skore_shody[c] = s_ema + s_mkv + s_stj + s_gap + reg_bonus.get(c, 0.0)
        top14 = sorted(range(1, 50), key=lambda c: (-skore_shody[c], c))[:14]
        s4 = top14[:4]
        zbytek = top14[4:]
        t1 = sorted(max(_it.combinations(zbytek, 3), key=_skore_skupiny_sj))
        zbytek2 = [c for c in zbytek if c not in t1]
        t2 = sorted(max(_it.combinations(zbytek2, 3), key=_skore_skupiny_sj))
        zbytek3 = [c for c in zbytek2 if c not in t2]
        d1 = sorted(max(_it.combinations(zbytek3, 2), key=_skore_skupiny_sj))
        d2 = sorted([c for c in zbytek3 if c not in d1])
        fmt = lambda lst: ' . '.join(f'{x:02d}' for x in lst)
        h = (
            f'<div style={q}margin-top:1rem;padding:1rem;border:1px solid var(--panel-border);{q}>'
            f'<h3>{ikona_casu} {nazev_casu}</h3>'
            f'<p style={q}font-size:.83rem;color:var(--text-dim);{q}>'
            f'Zdroj primy: <b>{fmt(sorted(z_primy))}</b> | Stejny cas: <b>{fmt(sorted(z_stejny))}</b>'
            f'<br>{reg_txt}</p>'
            f'<div style={q}display:grid;grid-template-columns:1fr 1fr;gap:1rem;{q}>'
            f'<div><div class={q}vysledek-nadpis{q}>Varianta A: Kotveny tiket (9 cisel - parovy Lift)</div>'
            f'<table><thead><tr><th>Sk.</th><th>Typ</th><th>Cisla</th></tr></thead><tbody>'
            f'<tr><td>A</td><td>Solo</td><td><b>{s4[0]:02d}</b> (kotva 1)</td></tr>'
            f'<tr><td>B</td><td>Solo</td><td><b>{s4[1]:02d}</b> (kotva 2)</td></tr>'
            f'<tr><td>C</td><td>Solo</td><td><b>{s4[2]:02d}</b> (kotva 3)</td></tr>'
            f'<tr><td>D</td><td>Solo</td><td><b>{s4[3]:02d}</b> (kotva 4)</td></tr>'
            f'<tr><td>E</td><td>Trojice</td><td><b>{fmt(t1)}</b> (Lift 1)</td></tr>'
            f'<tr><td>F</td><td>Dvojice</td><td><b>{fmt(d1)}</b> (Lift 1)</td></tr>'
            f'</tbody></table></div>'
            f'<div><div class={q}vysledek-nadpis{q}>Varianta B: 14 cisel shody (shodne s kartou 42)</div>'
            f'<table><thead><tr><th>Sk.</th><th>Typ</th><th>Cisla</th></tr></thead><tbody>'
            f'<tr><td>A-D</td><td>4x Solo</td><td><b>{fmt(s4)}</b></td></tr>'
            f'<tr><td>E</td><td>Trojice</td><td><b>{fmt(t1)}</b></td></tr>'
            f'<tr><td>F</td><td>Trojice</td><td><b>{fmt(t2)}</b></td></tr>'
            f'<tr><td>G</td><td>Dvojice</td><td><b>{fmt(d1)}</b></td></tr>'
            f'<tr><td>H</td><td>Dvojice</td><td><b>{fmt(d2)}</b></td></tr>'
            f'</tbody></table></div></div></div>'
        )
        return h, top14

    idx_odp_p = [i for i, tm in enumerate(times) if tm == 'odpoledne']
    idx_vec_p = [i for i, tm in enumerate(times) if tm == 'vecer']
    posl_odp_p = draws[idx_odp_p[-1]] if idx_odp_p else draws[-1]
    posl_vec_p = draws[idx_vec_p[-1]] if idx_vec_p else draws[-1]
    mat_odp_p = [[0] * 50 for _ in range(50)]
    mat_vec_p = [[0] * 50 for _ in range(50)]
    for k in range(len(idx_odp_p) - 1):
        for a in draws[idx_odp_p[k]]:
            for b in draws[idx_odp_p[k + 1]]:
                mat_odp_p[a][b] += 1
    for k in range(len(idx_vec_p) - 1):
        for a in draws[idx_vec_p[k]]:
            for b in draws[idx_vec_p[k + 1]]:
                mat_vec_p[a][b] += 1
    k_odp, t14_o = _vypocet_kotvy('Predikce POLEDNE (14:10)', '[14:10]', posl_vec_p, posl_odp_p, mat_odp_p)
    k_vec, t14_v = _vypocet_kotvy('Predikce VECER (18:10)', '[18:10]', posl_odp_p, posl_vec_p, mat_vec_p)
    akt_t14 = t14_o if (times and times[-1] == 'vecer') else t14_v
    txt_14 = ', '.join(f'{x:02d}' for x in akt_t14)
    html_karta_kotvena_final = (
        f'<section class={q}card{q} id={q}kotvena-predikce-sekce{q}>'
        f'<h2>Kotvena predikcni analyza a sestavy (sjednoceny Lift + 4x Solo)</h2>'
        + k_odp + k_vec + '</section>'
    )

    idx_odp_p = [i for i, tm in enumerate(times) if tm == "odpoledne"]
    idx_vec_p = [i for i, tm in enumerate(times) if tm == "vecer"]
    posl_odp_p = draws[idx_odp_p[-1]] if idx_odp_p else draws[-1]
    posl_vec_p = draws[idx_vec_p[-1]] if idx_vec_p else draws[-1]
    mat_odp_p = [[0] * 50 for _ in range(50)]
    mat_vec_p = [[0] * 50 for _ in range(50)]
    for k in range(len(idx_odp_p) - 1):
        for a in draws[idx_odp_p[k]]:
            for b in draws[idx_odp_p[k + 1]]:
                mat_odp_p[a][b] += 1
    for k in range(len(idx_vec_p) - 1):
        for a in draws[idx_vec_p[k]]:
            for b in draws[idx_vec_p[k + 1]]:
                mat_vec_p[a][b] += 1
    k_odp, t14_o = _vypocet_kotvy("Predikce POLEDNE (14:10)", "[14:10]", posl_vec_p, posl_odp_p, mat_odp_p)
    k_vec, t14_v = _vypocet_kotvy("Predikce VECER (18:10)", "[18:10]", posl_odp_p, posl_vec_p, mat_vec_p)
    akt_t14 = t14_o if (times and times[-1] == "vecer") else t14_v
    txt_14 = ", ".join(f"{x:02d}" for x in akt_t14)
    html_karta_kotvena_final = (
        '<section class="card" id="kotvena-predikce-sekce">'
        '<h2>Kotvena predikcni analyza a sestavy (4x Solo + Trojice + Dvojice)</h2>'
        + k_odp + k_vec + '</section>'
    )


    # --- SROVNANI VITEZU TURNAJU VS KOTVENY MODEL ---
    import itertools as _its
    ema150_sv = [6 / 49.0] * 50
    ema50_sv = [6 / 49.0] * 50
    a150_sv, a50_sv = 2 / 151.0, 2 / 51.0
    last_sv = [-1] * 50
    tr_all_sv = [[0] * 50 for _ in range(50)]
    co_all_sv = [[0] * 50 for _ in range(50)]
    for idx_s, d_s in enumerate(draws):
        s_s = set(d_s)
        for c in range(1, 50):
            t_s = 1.0 if c in s_s else 0.0
            ema150_sv[c] = a150_sv * t_s + (1.0 - a150_sv) * ema150_sv[c]
            ema50_sv[c] = a50_sv * t_s + (1.0 - a50_sv) * ema50_sv[c]
            if c in s_s:
                last_sv[c] = idx_s
        if idx_s >= 1:
            for a in draws[idx_s - 1]:
                for b in d_s:
                    tr_all_sv[a][b] += 1
        for i in range(6):
            for j in range(i + 1, 6):
                a, b = d_s[i], d_s[j]
                co_all_sv[a][b] += 1
                co_all_sv[b][a] += 1

    n_sv = len(draws)
    gapy_sv = {c: (n_sv - 1) - last_sv[c] for c in range(1, 50)}
    idx_o_sv = [i for i, tm in enumerate(times) if tm == 'odpoledne']
    idx_v_sv = [i for i, tm in enumerate(times) if tm == 'vecer']
    tah_o_sv = draws[idx_o_sv[-1]] if idx_o_sv else draws[-1]
    tah_v_sv = draws[idx_v_sv[-1]] if idx_v_sv else draws[-1]

    def _sestav_srovnani(nazev, z_tah):
        top_ema = sorted(range(1, 50), key=lambda c: (-ema150_sv[c], c))
        top_mkv = sorted(range(1, 50), key=lambda c: (-sum(tr_all_sv[a][c] for a in z_tah), c))
        top_cld = sorted(range(1, 50), key=lambda c: (-gapy_sv[c], c))
        ort9 = []
        for c in top_ema[:4]:
            if c not in ort9:
                ort9.append(c)
        for c in top_mkv:
            if c not in ort9:
                ort9.append(c)
            if len(ort9) >= 7:
                break
        for c in top_cld:
            if c not in ort9:
                ort9.append(c)
            if len(ort9) >= 9:
                break
        v_s4 = ort9[:4]
        v_zb = ort9[4:]
        v_t1 = sorted(max(_its.combinations(v_zb, 3), key=lambda g: sum(co_all_sv[g[i]][g[j]] for i in range(3) for j in range(i+1, 3))))
        v_d1 = sorted([c for c in v_zb if c not in v_t1])
        sc_h = {c: ema150_sv[c]*55.0 + ema50_sv[c]*25.0 + sum(tr_all_sv[a][c] for a in z_tah)/max(1, n_sv)*35.0 + min(gapy_sv[c], 45)*0.14 for c in range(1, 50)}
        top9_h = sorted(range(1, 50), key=lambda c: (-sc_h[c], c))[:9]
        h_s4 = top9_h[:4]
        h_zb = top9_h[4:]
        h_t1 = sorted(max(_its.combinations(h_zb, 3), key=lambda g: sum(co_all_sv[g[i]][g[j]] for i in range(3) for j in range(i+1, 3))))
        h_d1 = sorted([c for c in h_zb if c not in h_t1])
        prunik = sorted(set(ort9) & set(top9_h))
        prunik_sol = sorted(set(v_s4) & set(h_s4))
        fmt = lambda lst: ' . '.join(f'{x:02d}' for x in lst) if lst else 'zadne'
        return (
            f'<div style="margin-top:1rem;padding:1rem;border:1px solid var(--panel-border);border-radius:8px;">'
            f'<h3 style="margin:0 0 .5rem;">{nazev}</h3>'
            f'<p style="font-size:.85rem;margin:0 0 .8rem;">'
            f'<b>Krizovy prunik (shoda obou modelu):</b> <span style="color:#8ce0c4;font-weight:700;">{fmt(prunik)}</span> '
            f'| <b>Shodne hlavni kotvy (Sola):</b> <span style="color:#f3b078;font-weight:700;">{fmt(prunik_sol)}</span></p>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem;">'
            f'<div><div class="vysledek-nadpis">1. Vitezove turnaju (Ortogonalni M16 EMA150 + Markov + COLD)</div>'
            f'<table><thead><tr><th>Sk.</th><th>Typ</th><th>Cisla</th></tr></thead><tbody>'
            f'<tr><td>A-D</td><td>4x Solo</td><td><b>{fmt(v_s4)}</b></td></tr>'
            f'<tr><td>E</td><td>Trojice</td><td><b>{fmt(v_t1)}</b></td></tr>'
            f'<tr><td>F</td><td>Dvojice</td><td><b>{fmt(v_d1)}</b></td></tr>'
            f'</tbody></table></div>'
            f'<div><div class="vysledek-nadpis">2. Kotveny heuristicky model (karta 43)</div>'
            f'<table><thead><tr><th>Sk.</th><th>Typ</th><th>Cisla</th></tr></thead><tbody>'
            f'<tr><td>A-D</td><td>4x Solo</td><td><b>{fmt(h_s4)}</b></td></tr>'
            f'<tr><td>E</td><td>Trojice</td><td><b>{fmt(h_t1)}</b></td></tr>'
            f'<tr><td>F</td><td>Dvojice</td><td><b>{fmt(h_d1)}</b></td></tr>'
            f'</tbody></table></div></div></div>'
        )

    sv_odp = _sestav_srovnani('Srovnani pro POLEDNI / ODPOLEDNI tah (14:10)', tah_v_sv)
    sv_vec = _sestav_srovnani('Srovnani pro VECERNI tah (18:10)', tah_o_sv)
    html_karta_srovnani_vitez_kotva = (
        f'<section class="card" id="srovnani-vitezu-kotva-sekce">'
        f'<h2>Srovnani: Vitezove turnaju (M16 EMA150 + Ortogonalni mix) vs. Kotveny model <span class="badge badge--good">Primy souboj</span></h2>'
        f'<p style="color:var(--text-dim);font-size:.85rem;margin:0 0 .5rem;">Porovnani overenych vitezu zpetnych testu proti kotvenemu modelu.</p>'
        + sv_odp + sv_vec + '</section>'
    )

    return html_krok1 + html_krok2 + html_krok3 + html_srovnani_100 + html_rozpis_r15 + html_karta_epochy_r16 + html_srovnani_vitez_100 + html_karta_trend_opt + html_karta_kotvena_final + html_karta_srovnani_vitez_kotva


