import math
import itertools
from collections import Counter


def spocitej_pokrocile_data_json(valid_draws, valid_times, valid_dates, warmup=1000):
    """
    Spočítá strukturovaná data z pokročilých analýz pro uložení do Supabase (mobilní aplikace):
      - pozicni_top: nejčastější čísla na jednotlivých pozicích 1..6 (posledních 1000 tahů)
      - sousedni_prechody: nejsilnější přechody číslo_a -> číslo_b z posledního tahu
      - kombi_trojice: top 10 historicky nejčastějších trojic s Poissonovým p-hodnocením
      - kombi_dvojice: top 10 historicky nejčastějších dvojic s Poissonovým p-hodnocením
      - souhrn_posledni_tah: rozpad posledního tahu po pozicích a nejsilnější následníci
    """
    n_draws = len(valid_draws)
    if n_draws == 0:
        return {}

    serazene = [sorted(int(x) for x in d) for d in valid_draws]
    okno = serazene[-min(warmup, n_draws):]
    n_okno = len(okno)

    # 1. Poziční statistika (pozice 1..6 v posledním okně)
    pozicni_top = []
    for j in range(6):
        cnt = Counter(d[j] for d in okno)
        top3 = cnt.most_common(3)
        pozicni_top.append({
            "pozice": j + 1,
            "top": [{"cislo": c, "pocet": p, "podil_pct": round(100.0 * p / n_okno, 1)} for c, p in top3]
        })

    # 2. Přechody z posledního tahu (a -> b v následujícím tahu, celá historie)
    prechody = Counter()
    vyskyty_a = Counter()
    for t in range(n_draws - 1):
        for a in serazene[t]:
            vyskyty_a[a] += 1
            for b in serazene[t + 1]:
                prechody[(a, b)] += 1

    posledni = serazene[-1]
    sousedni_prechody = []
    celkove_skore = Counter()
    for a in posledni:
        va = vyskyty_a[a]
        if va == 0:
            continue
        ocek = va * 6.0 / 49.0
        sd = math.sqrt(max(ocek * (43.0 / 49.0), 1e-9))
        kandidati = []
        for b in range(1, 50):
            obs = prechody[(a, b)]
            z = (obs - ocek) / sd
            celkove_skore[b] += z
            kandidati.append((z, b, obs, ocek))
        kandidati.sort(reverse=True)
        top_b = kandidati[0]
        sousedni_prechody.append({
            "zdroj": a,
            "cil": top_b[1],
            "pozorovano": top_b[2],
            "ocekavano": round(top_b[3], 1),
            "z": round(top_b[0], 2)
        })

    doporucene_prechody = [
        {"cislo": b, "skore_z": round(z, 2)}
        for b, z in celkove_skore.most_common(8)
    ]

    # 3. Kombi / Kombi Plus: historicky nejčastější dvojice a trojice
    dvojice_cnt = Counter()
    trojice_cnt = Counter()
    for d in serazene:
        for p in itertools.combinations(d, 2):
            dvojice_cnt[p] += 1
        for tr in itertools.combinations(d, 3):
            trojice_cnt[tr] += 1

    p2 = (6 * 5) / (49 * 48)
    p3 = (6 * 5 * 4) / (49 * 48 * 47)
    e2 = n_draws * p2
    e3 = n_draws * p3

    kombi_dvojice = [
        {
            "cisla": list(k),
            "pozorovano": v,
            "ocekavano": round(e2, 1),
            "pomer": round(v / e2, 2) if e2 > 0 else 0.0
        }
        for k, v in dvojice_cnt.most_common(10)
    ]

    kombi_trojice = [
        {
            "cisla": list(k),
            "pozorovano": v,
            "ocekavano": round(e3, 1),
            "pomer": round(v / e3, 2) if e3 > 0 else 0.0
        }
        for k, v in trojice_cnt.most_common(10)
    ]

    return {
        "okno_analyzy": n_okno,
        "pozicni_top": pozicni_top,
        "sousedni_prechody": sousedni_prechody,
        "doporucene_prechody": doporucene_prechody,
        "kombi_dvojice": kombi_dvojice,
        "kombi_trojice": kombi_trojice,
    }


def spocitej_pokrocile_analyzy(valid_draws, valid_times, valid_dates, warmup=1000):
    """
    Generuje HTML kartu s pokročilými analýzami pro maxa_report.html.
    """
    data = spocitej_pokrocile_data_json(valid_draws, valid_times, valid_dates, warmup=warmup)
    if not data:
        return ""

    radky_poz = "".join(
        f"<tr><td class='mono-num'>{p['pozice']}. pozice</td>"
        f"<td class='mono-num'>" + ", ".join(f"<b>{x['cislo']:02d}</b> ({x['pocet']}× / {x['podil_pct']} %)" for x in p["top"]) + "</td></tr>"
        for p in data["pozicni_top"]
    )

    radky_pr = "".join(
        f"<tr><td class='mono-num'>{p['zdroj']:02d} → <b>{p['cil']:02d}</b></td>"
        f"<td class='mono-num'>{p['pozorovano']}×</td><td class='mono-num'>{p['ocekavano']}×</td>"
        f"<td class='mono-num'>{p['z']:+.2f}</td></tr>"
        for p in data["sousedni_prechody"]
    )

    radky_tr = "".join(
        f"<tr><td class='mono-num'><b>{' - '.join(f'{c:02d}' for c in t['cisla'])}</b></td>"
        f"<td class='mono-num'>{t['pozorovano']}×</td><td class='mono-num'>{t['ocekavano']}×</td>"
        f"<td class='mono-num'>{t['pomer']}×</td></tr>"
        for t in data["kombi_trojice"][:6]
    )

    radky_dv = "".join(
        f"<tr><td class='mono-num'><b>{' - '.join(f'{c:02d}' for c in d['cisla'])}</b></td>"
        f"<td class='mono-num'>{d['pozorovano']}×</td><td class='mono-num'>{d['ocekavano']}×</td>"
        f"<td class='mono-num'>{d['pomer']}×</td></tr>"
        for d in data["kombi_dvojice"][:6]
    )

    top_dop = " · ".join(f"<b>{x['cislo']:02d}</b> (z={x['skore_z']:+.2f})" for x in data["doporucene_prechody"])

    return f"""
  <section class="card">
    <h2>Pokročilé analýzy — pozice, přechody a Kombi skupiny
      <span class="badge badge--good">posledních {data['okno_analyzy']} tahů + celá historie</span>
    </h2>
    <p style="color:var(--text-dim); font-size:.85rem; margin:0 0 1rem;">
      Souhrn pořádkových statistik, přechodových vazeb z posledního tahu a nejčastějších skupin pro Maxa Kombi / Kombi Plus.
      Data se zároveň ukládají do cloudu pro mobilní aplikaci.
    </p>
    <p class="mono" style="font-size:.88rem; margin:0 0 1rem;">Souhrnné skóre přechodů z posledního tahu: {top_dop}</p>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem;">
      <div>
        <div class="vysledek-nadpis">Poziční maxima (1.–6. číslo tahu)</div>
        <table><thead><tr><th>Pozice</th><th>Nejčastější čísla</th></tr></thead><tbody>{radky_poz}</tbody></table>
      </div>
      <div>
        <div class="vysledek-nadpis">Přechody z posledního tahu</div>
        <table><thead><tr><th>Přechod</th><th>Poz.</th><th>Oček.</th><th>z</th></tr></thead><tbody>{radky_pr}</tbody></table>
      </div>
    </div>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.2rem; margin-top:1.2rem;">
      <div>
        <div class="vysledek-nadpis">Top Kombi trojice (celá historie)</div>
        <table><thead><tr><th>Trojice</th><th>Poz.</th><th>Oček.</th><th>Poměr</th></tr></thead><tbody>{radky_tr}</tbody></table>
      </div>
      <div>
        <div class="vysledek-nadpis">Top Kombi dvojice (celá historie)</div>
        <table><thead><tr><th>Dvojice</th><th>Poz.</th><th>Oček.</th><th>Poměr</th></tr></thead><tbody>{radky_dv}</tbody></table>
      </div>
    </div>
  </section>
"""
