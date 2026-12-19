import math
import random
import json
from collections import Counter


def ziskej_pokrocila_data(draws, times, dates, warmup=1000):
    """
    Vypocita pokrocile analyzy a vraci slovnik obsahujici jak 'html' pro report,
    tak strukturovana data ('ml_top10', 'rozpisy', 'w_popis', 'ml_prum') pro export do Supabase.
    """
    n = len(draws)
    if n <= warmup + 100:
        return {"html": "", "ml_top10": {}, "rozpisy": {}, "w_popis": "", "ml_prum": 0.0}

    print("[STAV] 2g2_pokr. Pocitam korelacni matici nezavislosti rodin metod...")

    # =========================================================================
    # KROK 1: KORELACNI MATICE NEZAVISLOSTI RODIN METOD (JACCARD)
    # =========================================================================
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
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Ukazuje, jak moc se jednotlive rodiny metod prekryvaji pri vyberu top 8 cisel (Jaccardova shoda v %).
      <b>Zelene (&lt; 15 %):</b> vysoce nezavisle metody — idealni pro kombinovani do rozpisu Kombi Plus.
      <b>Oranzove (&gt; 35 %):</b> silne provazane metody, ktere vybiraji podobna cisla.
    </p>
    <div style="overflow-x:auto">
      <table>
        <thead><tr>{hlavicka_k1}</tr></thead>
        <tbody>{''.join(radky_kor)}</tbody>
      </table>
    </div>
  </section>
"""

    # =========================================================================
    # KROK 2: ML LOGISTICKA REGRESE (L2, 7 PRIZNAKU) + FFT SPEKTRALNI ANALYZA
    # =========================================================================
    print("[STAV] 2g2_pokr_2. Trenuji ML logistickou regresi (L2, 7 priznaku) a pocitam FFT spektrum...")

    w = [-1.96, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    l2_reg = 0.0025

    last_ml = [-1] * 50
    ema50_ml = [6 / 49.0] * 50
    ema1000_ml = [6 / 49.0] * 50
    trans_ob_ml = [[0] * 50 for _ in range(50)]
    trans_cas_ml = {
        "odpoledne": [[0] * 50 for _ in range(50)],
        "vecer": [[0] * 50 for _ in range(50)],
    }
    last_idx_cas = {"odpoledne": -1, "vecer": -1}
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
    hist_ml_top9 = {}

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
        if cas_t in ("odpoledne", "vecer"):
            pi = last_idx_cas[cas_t]
            if pi >= 0:
                for a in draws[pi]:
                    for b in tah:
                        trans_cas_ml[cas_t][a][b] += 1
            last_idx_cas[cas_t] = t

        if t >= 128 and t % 32 == 0:
            _aktualizuj_fft(t)

        if t >= 200:
            cil_cas_next = times[t + 1] if (t + 1) < len(times) else "vecer"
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
            hist_ml_top9[t] = serazene_c[:9]
            if t >= warmup:
                ml_hits += len(set(serazene_c[:8]) & dalsi_set)
                ml_tests += 1

    posl_t = draws[-1]
    pred_posl_t = draws[-2] if n >= 2 else []
    cas_posl = times[-1] if times else None
    for c in posl_t:
        last_ml[c] = n - 1
    for c in range(1, 50):
        val = 1.0 if c in posl_t else 0.0
        ema50_ml[c] = a50_m * val + (1 - a50_m) * ema50_ml[c]
        ema1000_ml[c] = a1000_m * val + (1 - a1000_m) * ema1000_ml[c]
    if n >= 2:
        for a in pred_posl_t:
            for b in posl_t:
                trans_ob_ml[a][b] += 1
    if cas_posl in ("odpoledne", "vecer"):
        pi = last_idx_cas[cas_posl]
        if pi >= 0 and pi < n - 1:
            for a in draws[pi]:
                for b in posl_t:
                    trans_cas_ml[cas_posl][a][b] += 1
        last_idx_cas[cas_posl] = n - 1

    _aktualizuj_fft(n - 1)

    okno_fft = draws[-256:] if n >= 256 else draws
    M_fft = len(okno_fft)
    fft_vysledky = []
    for c in range(1, 50):
        sig = [1.0 if c in d else 0.0 for d in okno_fft]
        mean_s = sum(sig) / M_fft
        sig_c = [x - mean_s for x in sig]
        tot_pow = sum(x * x for x in sig_c) or 1.0
        best_period, best_pow, best_vrchol = 0.0, 0.0, 0.0
        for k in range(3, M_fft // 4):
            ang = 2.0 * math.pi * k / M_fft
            re_p = sum(sig_c[ti] * math.cos(ang * ti) for ti in range(M_fft))
            im_p = sum(sig_c[ti] * math.sin(ang * ti) for ti in range(M_fft))
            pw = (re_p * re_p + im_p * im_p) / (M_fft * tot_pow)
            if pw > best_pow:
                best_pow = pw
                best_period = round(M_fft / k, 1)
                faze = math.atan2(-im_p, re_p)
                best_vrchol = math.cos(2.0 * math.pi * k + faze)
        gap_now = (n - 1) - last_ml[c]
        faze_pomer = gap_now / best_period if best_period > 0 else 0.0
        fft_vysledky.append((best_pow, best_vrchol, c, best_period, gap_now, faze_pomer))
    fft_vysledky.sort(reverse=True)
    top_fft_cisla = [item[2] for item in fft_vysledky]

    idx_odp_all = [i for i, tm in enumerate(times) if tm == "odpoledne"]
    idx_vec_all = [i for i, tm in enumerate(times) if tm == "vecer"]
    posl_odp = draws[idx_odp_all[-1]] if idx_odp_all else posl_t
    posl_vec = draws[idx_vec_all[-1]] if idx_vec_all else posl_t

    def _spocitej_ml_zebricek(ref_prima, ref_stejny, prev_ref, cil_cas):
        feats_c = _priznaky(n - 1, ref_prima, ref_stejny, prev_ref, cil_cas)
        vysl = []
        for c in range(1, 50):
            z = sum(wi * xi for wi, xi in zip(w, feats_c[c]))
            vysl.append((_sigmoid(z) * 100.0, c, feats_c[c]))
        vysl.sort(reverse=True)
        return vysl

    ml_odp = _spocitej_ml_zebricek(posl_vec, posl_odp, posl_odp, "odpoledne")
    ml_vec = _spocitej_ml_zebricek(posl_odp, posl_vec, posl_vec, "vecer")
    ml_all = _spocitej_ml_zebricek(posl_t, posl_t, pred_posl_t, "vse")

    ml_prum = ml_hits / max(1, ml_tests)
    w_popis = (
        f"EMA50: {w[1]:+.3f} · EMA1000: {w[2]:+.3f} · Gap: {w[3]:+.3f} · "
        f"Mkv: {w[4]:+.3f} · MkvCas: {w[5]:+.3f} · FFT: {w[6]:+.3f} · Zona: {w[7]:+.3f}"
    )

    def _tabulka_ml_html(zebricek):
        radky = []
        for por, (prob_pct, cis, fx) in enumerate(zebricek[:10], 1):
            dz_txt = "<span style='color:#e0674f'>pretizena</span>" if fx[7] < 0 else "<span style='color:#5fbf7a'>volna</span>"
            radky.append(
                f"<tr><td class='mono-num'><b>{por}.</b></td>"
                f"<td class='mono-num'><b style='color:#ffd54f;font-size:1.05em'>{cis:02d}</b></td>"
                f"<td class='mono-num'><b>{prob_pct:.2f} %</b></td>"
                f"<td class='mono-num'>{(n - 1) - last_ml[cis]} tahu</td>"
                f"<td>{dz_txt}</td></tr>"
            )
        return (
            "<table><thead><tr><th>#</th><th>Cislo</th><th>ML Odhad</th><th>Gap</th><th>Zona</th></tr></thead>"
            f"<tbody>{''.join(radky)}</tbody></table>"
        )

    radky_fft = []
    for pw, vrch, cis, per, gp, faz in fft_vysledky[:8]:
        stav_cyklu = "na vrcholu vlny (ocek. navrat)" if 0.8 <= faz <= 1.25 else ("ve fazi utlumu" if faz < 0.8 else "po periode")
        radky_fft.append(
            f"<tr><td class='mono-num'><b>{cis:02d}</b></td>"
            f"<td class='mono-num'>~{per} tahu</td>"
            f"<td class='mono-num'>{pw * 100:.1f} %</td>"
            f"<td class='mono-num'>{gp} tahu</td>"
            f"<td>{stav_cyklu}</td></tr>"
        )

    html_krok2 = f"""
  <section class="card">
    <h2>ML Logisticka regrese (L2 regularizace) &amp; FFT Spektralni analyza cyklu
      <span class="badge badge--good">Krok 2 · 7 priznaku + casova navaznost</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      <b>A) Sjednocena Logisticka regrese (L2):</b> Model se uci optimalni vahy 7 priznaku s potlacenim preuceni
      (naucene vahy: <span class="mono">{w_popis}</span>). Prumerna shoda top 8 cisel ve zpetnem testu: <b>{ml_prum:.4f}</b> (teorie 0,9796).
    </p>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem;">
      <div>
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:.4rem; flex-wrap:wrap; gap:.4rem;">
          <div class="vysledek-nadpis" style="margin:0;">Top 10 cisel podle ML modelu</div>
          <select id="ml-rezim-select" class="prechod-select" style="padding:.25rem .5rem; font-size:.82rem;">
            <option value="odp" selected>Pristi odpoledni tah (14:10)</option>
            <option value="vec">Pristi vecerni tah (18:10)</option>
            <option value="all">Cela historie (kombinovane)</option>
          </select>
        </div>
        <div id="ml-tab-odp">{_tabulka_ml_html(ml_odp)}</div>
        <div id="ml-tab-vec" style="display:none;">{_tabulka_ml_html(ml_vec)}</div>
        <div id="ml-tab-all" style="display:none;">{_tabulka_ml_html(ml_all)}</div>
      </div>
      <div>
        <div class="vysledek-nadpis">FFT Spektralni analyza (nejsilnejsi cykly v posl. {M_fft} tazich)</div>
        <table>
          <thead><tr><th>Cislo</th><th>Perioda</th><th>Sila vlny</th><th>Akt. gap</th><th>Faze cyklu</th></tr></thead>
          <tbody>{''.join(radky_fft)}</tbody>
        </table>
      </div>
    </div>
    <script>
    (function() {{
      var sel = document.getElementById('ml-rezim-select');
      if (!sel) return;
      sel.addEventListener('change', function() {{
        var v = sel.value;
        document.getElementById('ml-tab-odp').style.display = (v === 'odp') ? '' : 'none';
        document.getElementById('ml-tab-vec').style.display = (v === 'vec') ? '' : 'none';
        document.getElementById('ml-tab-all').style.display = (v === 'all') ? '' : 'none';
      }});
    }})();
    </script>
  </section>
"""

    # =========================================================================
    # KROK 3: FINANCNI BACKTEST, MAX DRAWDOWN A ROI SIMULATOR (VSE / ODP / VEC)
    # =========================================================================
    print("[STAV] 2g2_pokr_3. Pocitam financni backtest a Max Drawdown (Vse / Odpoledne / Vecer)...")

    okno_bt = min(1000, n - warmup)
    start_bt = n - okno_bt

    freq_bt = [0] * 50
    last_bt = [-1] * 50
    trans_bt = [[0] * 50 for _ in range(50)]
    ema150_bt = [6 / 49.0] * 50
    a150_b = 2 / 151.0

    for t in range(start_bt):
        tah = draws[t]
        s_tah = set(tah)
        for c in tah:
            freq_bt[c] += 1
            last_bt[c] = t
        for c in range(1, 50):
            x = 1.0 if c in s_tah else 0.0
            ema150_bt[c] = a150_b * x + (1 - a150_b) * ema150_bt[c]
        if t >= 1:
            for a in draws[t - 1]:
                for b in tah:
                    trans_bt[a][b] += 1

    modely_meta = [
        ("pyramida", "Bezpecna pyramida (10 cisel · 1×T + 2×D + 4×S)", 7),
        ("sniper7", "Sniper 7 (7 cisel · 1×T + 3×D + 1×S)", 5),
        ("ml_r15", "R15: ML Regrese + FFT (9 cisel · 2×T + 1×D + 1×S)", 4),
        ("ema150", "EMA 150 rozpis (9 cisel · 2×T + 1×D + 1×S)", 4),
        ("nahoda", "Nahodny vyber (kontrola · 2×T + 1×D + 1×S)", 4),
    ]

    rng_roi = random.Random(2026)
    sim_zaznamy = []

    for t in range(start_bt, n - 1):
        tah = draws[t]
        s_tah = set(tah)
        for c in tah:
            freq_bt[c] += 1
            last_bt[c] = t
        for c in range(1, 50):
            x = 1.0 if c in s_tah else 0.0
            ema150_bt[c] = a150_b * x + (1 - a150_b) * ema150_bt[c]
        if t >= 1:
            for a in draws[t - 1]:
                for b in tah:
                    trans_bt[a][b] += 1

        dalsi_set = set(draws[t + 1])
        cil_cas_t = times[t + 1] if (t + 1) < len(times) else "vecer"
        cas_kod = 0 if cil_cas_t == "odpoledne" else 1

        tip_ml9 = hist_ml_top9.get(t, sorted(range(1, 50), key=lambda c: (-ema150_bt[c], c))[:9])
        tip_ml10 = list(tip_ml9)
        for c in sorted(range(1, 50), key=lambda c: (-ema150_bt[c], c)):
            if c not in tip_ml10:
                tip_ml10.append(c)
            if len(tip_ml10) == 10:
                break

        tip_ema9 = sorted(range(1, 50), key=lambda c: (-ema150_bt[c], c))[:9]
        tip_rnd9 = rng_roi.sample(range(1, 50), 9)

        th_p = 1 if set(tip_ml10[0:3]) <= dalsi_set else 0
        dh_p = (1 if set(tip_ml10[3:5]) <= dalsi_set else 0) + (1 if set(tip_ml10[5:7]) <= dalsi_set else 0)
        sh_p = sum(1 for c in tip_ml10[6:10] if c in dalsi_set)

        th_s = 1 if set(tip_ml9[0:3]) <= dalsi_set else 0
        dh_s = (
            (1 if {tip_ml9[0], tip_ml9[3]} <= dalsi_set else 0)
            + (1 if {tip_ml9[1], tip_ml9[4]} <= dalsi_set else 0)
            + (1 if {tip_ml9[2], tip_ml9[5]} <= dalsi_set else 0)
        )
        sh_s = 1 if tip_ml9[6] in dalsi_set else 0

        th_m = (1 if set(tip_ml9[0:3]) <= dalsi_set else 0) + (1 if set(tip_ml9[3:6]) <= dalsi_set else 0)
        dh_m = 1 if set(tip_ml9[6:8]) <= dalsi_set else 0
        sh_m = 1 if tip_ml9[8] in dalsi_set else 0

        th_e = (1 if set(tip_ema9[0:3]) <= dalsi_set else 0) + (1 if set(tip_ema9[3:6]) <= dalsi_set else 0)
        dh_e = 1 if set(tip_ema9[6:8]) <= dalsi_set else 0
        sh_e = 1 if tip_ema9[8] in dalsi_set else 0

        th_r = (1 if set(tip_rnd9[0:3]) <= dalsi_set else 0) + (1 if set(tip_rnd9[3:6]) <= dalsi_set else 0)
        dh_r = 1 if set(tip_rnd9[6:8]) <= dalsi_set else 0
        sh_r = 1 if tip_rnd9[8] in dalsi_set else 0

        sim_zaznamy.append([
            cas_kod,
            [th_p, dh_p, sh_p],
            [th_s, dh_s, sh_s],
            [th_m, dh_m, sh_m],
            [th_e, dh_e, sh_e],
            [th_r, dh_r, sh_r],
        ])

    sim_json = json.dumps(sim_zaznamy, separators=(",", ":"))
    meta_json = json.dumps(modely_meta, separators=(",", ":"))

    html_krok3 = f"""
  <section class="card" id="roi-simulator-karta">
    <h2>Financni backtest, Max Drawdown a ROI simulator v Kc (Maxa Kombi Plus)
      <span class="badge badge--good">Krok 3 · sjednoceny ML engine · poslednich {len(sim_zaznamy)} tahu</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Simulace realne bilance v Kc vc. <b>Max Drawdownu</b> (nejvetsiho propadu kapitalu od vrcholu po dno).
      Zahrnuje nove rozpisy <b>Bezpecna pyramida (10 cisel)</b> a <b>Sniper 7 (7 cisel)</b> napojene primo na natrenovany ML model.
    </p>
    <div style="display:flex; flex-wrap:wrap; gap:1rem; margin-bottom:1rem; align-items:end;">
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Rezim losovani</label>
        <select id="roi-rezim-cas" class="prechod-select" style="width:205px;">
          <option value="all" selected>Vsechny tahy (kombinovane)</option>
          <option value="odp">Pouze Odpoledne (14:10)</option>
          <option value="vec">Pouze Vecer (18:10)</option>
        </select>
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Vklad na 1 skupinu (Kc)</label>
        <input id="roi-vklad-sk" type="number" min="1" step="1" value="10" class="prechod-select" style="width:110px;">
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Kurz Solo (x)</label>
        <input id="roi-kurz-s" type="number" min="1" step="0.5" value="7" class="prechod-select" style="width:95px;">
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Kurz Dvojice (x)</label>
        <input id="roi-kurz-d" type="number" min="1" step="1" value="60" class="prechod-select" style="width:95px;">
      </div>
      <div>
        <label class="eyebrow" style="display:block; margin-bottom:.25rem;">Kurz Trojice (x)</label>
        <input id="roi-kurz-t" type="number" min="1" step="10" value="650" class="prechod-select" style="width:105px;">
      </div>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th>Sazkovy model (rozpis Kombi Plus)</th>
            <th>Trefy (T / D / S)</th>
            <th>Vyhernich tahu</th>
            <th>Max. serie proher</th>
            <th>Max Drawdown</th>
            <th>Celkem vklad</th>
            <th>Cista bilance</th>
            <th>ROI (%)</th>
          </tr>
        </thead>
        <tbody id="roi-sim-tbody"></tbody>
      </table>
    </div>
    <p style="color:var(--text-dim); font-size:.8rem; margin-top:.7rem;">
      Sloupec <i>Max Drawdown</i> ukazuje nejhlubsi propad v Kc behem testovaneho obdobi. <b>Bezpecna pyramida</b> ma diky 4 solum a 2 dvojicim vyrazne mensi propady nez ciste trojicove rozpisy.
    </p>
    <script>
    (function() {{
      var DATA_SIM = {sim_json};
      var META = {meta_json};
      function prepocitejROI() {{
        var rez = document.getElementById('roi-rezim-cas').value;
        var vkladSk = parseFloat(document.getElementById('roi-vklad-sk').value) || 10;
        var kS = parseFloat(document.getElementById('roi-kurz-s').value) || 7;
        var kD = parseFloat(document.getElementById('roi-kurz-d').value) || 60;
        var kT = parseFloat(document.getElementById('roi-kurz-t').value) || 650;

        var rowsHtml = '';
        for (var m = 0; m < META.length; m++) {{
          var nazev = META[m][1];
          var skupin = META[m][2];
          var th = 0, dh = 0, sh = 0, vyhernich = 0, tahu = 0;
          var serie = 0, maxSerie = 0;
          var equity = 0, peak = 0, maxDD = 0;

          for (var i = 0; i < DATA_SIM.length; i++) {{
            var row = DATA_SIM[i];
            if (rez === 'odp' && row[0] !== 0) continue;
            if (rez === 'vec' && row[0] !== 1) continue;
            tahu++;
            var h = row[m + 1];
            th += h[0]; dh += h[1]; sh += h[2];
            var vkladTah = skupin * vkladSk;
            var vyhraTah = (h[0] * kT + h[1] * kD + h[2] * kS) * vkladSk;
            if (vyhraTah > 0) {{
              vyhernich++;
              serie = 0;
            }} else {{
              serie++;
              if (serie > maxSerie) maxSerie = serie;
            }}
            equity += (vyhraTah - vkladTah);
            if (equity > peak) peak = equity;
            var dd = peak - equity;
            if (dd > maxDD) maxDD = dd;
          }}

          var celkemVklad = tahu * skupin * vkladSk;
          var roi = celkemVklad > 0 ? (equity / celkemVklad) * 100.0 : 0.0;
          var col = equity >= 0 ? '#5fbf7a' : '#e0674f';
          var pctVyh = tahu > 0 ? (vyhernich / tahu * 100).toFixed(1) : '0.0';

          rowsHtml += '<tr>' +
            '<td><b>' + nazev + '</b></td>' +
            '<td class="mono-num">' + th + '× / ' + dh + '× / ' + sh + '×</td>' +
            '<td class="mono-num">' + vyhernich + '× (' + pctVyh + ' %)</td>' +
            '<td class="mono-num">' + maxSerie + ' tahu</td>' +
            '<td class="mono-num" style="color:#e0674f">-' + Math.round(maxDD).toLocaleString('cs-CZ') + ' Kc</td>' +
            '<td class="mono-num">' + Math.round(celkemVklad).toLocaleString('cs-CZ') + ' Kc</td>' +
            '<td class="mono-num" style="color:' + col + ';font-weight:600">' + (equity >= 0 ? '+' : '') + Math.round(equity).toLocaleString('cs-CZ') + ' Kc</td>' +
            '<td class="mono-num" style="color:' + col + '">' + (roi >= 0 ? '+' : '') + roi.toFixed(1) + ' %</td>' +
          '</tr>';
        }}
        document.getElementById('roi-sim-tbody').innerHTML = rowsHtml;
      }}
      ['roi-rezim-cas', 'roi-vklad-sk', 'roi-kurz-s', 'roi-kurz-d', 'roi-kurz-t'].forEach(function(id) {{
        var el = document.getElementById(id);
        if (el) el.addEventListener('change', prepocitejROI);
        if (el) el.addEventListener('input', prepocitejROI);
      }});
      prepocitejROI();
    }})();
    </script>
  </section>
"""

    # =========================================================================
    # KROK 4: SJEDNOCENE ROZPISY KOMBI PLUS (ODPOLEDNE / VECER / CELA HISTORIE)
    # =========================================================================
    def _badge_sk(typ, cisla, bg, bd, col):
        c_txt = " · ".join(f"{x:02d}" for x in sorted(cisla))
        styl = (
            f"display:inline-block;padding:.22rem .55rem;border-radius:6px;"
            f"margin:.15rem .3rem .15rem 0;font-family:monospace;"
            f"font-size:.85rem;background:{bg};border:1px solid {bd};color:{col};"
        )
        return f"<span style='{styl}'><b>{typ}:</b> {c_txt}</span>"

    def _sestav_struktury_dict(zebricek_ml):
        top_ml = [item[1] for item in zebricek_ml]
        fft_doplnek = [c for c in top_fft_cisla if c not in top_ml[:6]]
        return {
            "r15": {
                "cisla": sorted(top_ml[0:6] + fft_doplnek[0:3]),
                "trojice": [sorted(top_ml[0:3]), sorted(top_ml[3:6])],
                "dvojice": [sorted(fft_doplnek[0:2])],
                "solo": [fft_doplnek[2]],
            },
            "bezpecna_pyramida": {
                "cisla": sorted(top_ml[0:10]),
                "trojice": [sorted(top_ml[0:3])],
                "dvojice": [sorted(top_ml[3:5]), sorted(top_ml[5:7])],
                "solo": sorted(top_ml[6:10]),
            },
            "sniper7": {
                "cisla": sorted(top_ml[0:7]),
                "trojice": [sorted(top_ml[0:3])],
                "dvojice": [
                    sorted([top_ml[0], top_ml[3]]),
                    sorted([top_ml[1], top_ml[4]]),
                    sorted([top_ml[2], top_ml[5]]),
                ],
                "solo": [top_ml[6]],
            },
        }

    struktury_odp = _sestav_struktury_dict(ml_odp)
    struktury_vec = _sestav_struktury_dict(ml_vec)
    struktury_all = _sestav_struktury_dict(ml_all)

    def _sestav_rozpisy_pro_zebricek(st_dict, popisek_rezimu, zdroj_info):
        r15 = st_dict["r15"]
        pyr = st_dict["bezpecna_pyramida"]
        snp = st_dict["sniper7"]

        r15_html = (
            _badge_sk("T1 (ML)", r15["trojice"][0], "rgba(232,147,74,0.18)", "#e8934a", "#f3b078")
            + _badge_sk("T2 (ML)", r15["trojice"][1], "rgba(232,147,74,0.18)", "#e8934a", "#f3b078")
            + _badge_sk("D1 (FFT)", r15["dvojice"][0], "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb")
            + _badge_sk("S1 (FFT)", r15["solo"], "rgba(95,191,159,0.18)", "#5fbf9f", "#8ce0c4")
        )

        pyr_html = (
            _badge_sk("T1 (jadro)", pyr["trojice"][0], "rgba(232,147,74,0.18)", "#e8934a", "#f3b078")
            + _badge_sk("D1", pyr["dvojice"][0], "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb")
            + _badge_sk("D2", pyr["dvojice"][1], "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb")
            + _badge_sk("4x Solo", pyr["solo"], "rgba(95,191,159,0.18)", "#5fbf9f", "#8ce0c4")
        )

        snp_html = (
            _badge_sk("T1 (top3)", snp["trojice"][0], "rgba(232,147,74,0.18)", "#e8934a", "#f3b078")
            + _badge_sk("D1", snp["dvojice"][0], "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb")
            + _badge_sk("D2", snp["dvojice"][1], "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb")
            + _badge_sk("D3", snp["dvojice"][2], "rgba(79,168,216,0.18)", "#4fa8d8", "#82c6eb")
            + _badge_sk("S1", snp["solo"], "rgba(95,191,159,0.18)", "#5fbf9f", "#8ce0c4")
        )

        return (
            f"<tr><td><b>{popisek_rezimu}</b><br><span style='font-size:.78em;color:var(--text-dim)'>R15 (ML + FFT, 9 cisel)<br>{zdroj_info}</span></td><td>{r15_html}</td></tr>"
            f"<tr><td><b>{popisek_rezimu}</b><br><span style='font-size:.78em;color:var(--text-dim)'>Bezpecna pyramida (10 cisel, 7 skupin)</span></td><td>{pyr_html}</td></tr>"
            f"<tr><td><b>{popisek_rezimu}</b><br><span style='font-size:.78em;color:var(--text-dim)'>Sniper 7 (7 cisel, 5 skupin)</span></td><td>{snp_html}</td></tr>"
        )

    fmt_t = lambda lst: " · ".join(f"{x:02d}" for x in sorted(lst))
    radky_sjednocene = (
        _sestav_rozpisy_pro_zebricek(
            struktury_odp,
            "A) Pristi ODPOLEDNI (14:10)",
            f"primy: {fmt_t(posl_vec)} | stejny cas: {fmt_t(posl_odp)}"
        )
        + _sestav_rozpisy_pro_zebricek(
            struktury_vec,
            "B) Pristi VECERNI (18:10)",
            f"primy: {fmt_t(posl_odp)} | stejny cas: {fmt_t(posl_vec)}"
        )
        + _sestav_rozpisy_pro_zebricek(
            struktury_all,
            "C) CELA HISTORIE (kombinovane)",
            f"posledni tah v datech: {fmt_t(posl_t)}"
        )
    )

    html_krok4 = f"""
  <section class="card">
    <h2>Sjednocene rozpisy Kombi Plus: R15 (ML + FFT), Bezpecna pyramida &amp; Sniper 7
      <span class="badge badge--good">odpoledne (14:10) · vecer (18:10) · cela historie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 .8rem;">
      Vsechny tri varianty vychazeji primo ze sjednoceneho ML modelu z Kroku 2 (vc. casove navaznosti 14:10 / 18:10 a FFT cyklu),
      samostatne propocitane pro odpoledni tahy, vecerni tahy i celou historii.
    </p>
    <div style="overflow-x:auto">
      <table>
        <thead><tr><th style="width:32%">Cilove losovani a varianta</th><th>Doporucene skupiny Maxa Kombi Plus</th></tr></thead>
        <tbody>{radky_sjednocene}</tbody>
      </table>
    </div>
  </section>
"""

    return {
        "html": html_krok1 + html_krok2 + html_krok3 + html_krok4,
        "w_popis": w_popis,
        "ml_prum": round(ml_prum, 4),
        "ml_top10": {
            "odpoledne": [{"cislo": c, "pravdepodobnost_pct": round(p, 2)} for p, c, _ in ml_odp[:10]],
            "vecer": [{"cislo": c, "pravdepodobnost_pct": round(p, 2)} for p, c, _ in ml_vec[:10]],
            "cela_historie": [{"cislo": c, "pravdepodobnost_pct": round(p, 2)} for p, c, _ in ml_all[:10]],
        },
        "rozpisy": {
            "odpoledne": struktury_odp,
            "vecer": struktury_vec,
            "cela_historie": struktury_all,
        },
    }


def spocitej_pokrocile_analyzy(draws, times, dates, warmup=1000):
    """
    Zpetne kompatibilni obalka vracejici pouze HTML retezec pro report.
    """
    return ziskej_pokrocila_data(draws, times, dates, warmup=warmup)["html"]
