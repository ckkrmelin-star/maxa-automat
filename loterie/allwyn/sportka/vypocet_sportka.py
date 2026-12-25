#!/usr/bin/env python3
import json
import math
import os
import sys
import webbrowser
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations
from pathlib import Path

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "..", ".."))
SDILENE_DIR = os.path.join(ROOT_DIR, "sdilene_moduly")
if SDILENE_DIR not in sys.path:
    sys.path.insert(0, SDILENE_DIR)
from pokrocile_analyzy_modul import ziskej_pokrocila_data
from rozbor_backtest_modul import vyhodnot_rozbor_minuleho_tahu

ARCHIV_FILE = os.path.join(BASE_DIR, "sportka_archiv.json")
OUT_JSON = os.path.join(BASE_DIR, "sportka_vysledky.json")
OUT_HTML = os.path.join(BASE_DIR, "sportka_report.html")

LOTTERY_ID = "sportka"
N_NUMBERS = 49
K_DRAWN = 6


def chi2_uniformity(counts_list, expected):
    if expected <= 0:
        return 0.0, 1.0
    chi2 = sum(((c - expected) ** 2) / expected for c in counts_list)
    df = len(counts_list) - 1
    z = ((chi2 / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
    p_val = 0.5 * math.erfc(z / math.sqrt(2))
    return round(chi2, 2), round(max(0.0, min(1.0, p_val)), 4)


def poisson_upper_p(observed, lam):
    if lam <= 0:
        return 1.0 if observed == 0 else 0.0
    if observed <= 0:
        return 1.0
    term = math.exp(-lam)
    cdf = term
    for k in range(1, observed):
        term *= lam / k
        cdf += term
        if cdf >= 1.0:
            return 0.0
    return max(0.0, min(1.0, 1.0 - cdf))


def bh_correction(p_values):
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    q_vals = [1.0] * m
    prev_q = 1.0
    for rank_idx in range(m - 1, -1, -1):
        orig_idx, p_val = indexed[rank_idx]
        rank = rank_idx + 1
        q = min(prev_q, (p_val * m) / rank)
        q_vals[orig_idx] = round(min(1.0, q), 4)
        prev_q = q
    return q_vals


def pearson_corr_p(xs, ys):
    n = len(xs)
    if n < 3:
        return 0.0, 1.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = sum((x - mx) ** 2 for x in xs)
    den_y = sum((y - my) ** 2 for y in ys)
    if den_x <= 0 or den_y <= 0:
        return 0.0, 1.0
    r = num / math.sqrt(den_x * den_y)
    r = max(-0.999999, min(0.999999, r))
    t_stat = abs(r) * math.sqrt((n - 2) / (1.0 - r * r))
    p_val = math.erfc(t_stat / math.sqrt(2))
    return round(r, 4), round(max(0.0, min(1.0, p_val)), 4)


def analyze_window(draws_slice):
    cnt = Counter()
    pairs = Counter()
    triplets = Counter()
    for d in draws_slice:
        nums = d["cisla"]
        cnt.update(nums)
        pairs.update(combinations(nums, 2))
        triplets.update(combinations(nums, 3))

    top_nums = [n for n, _ in sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[:10]]
    top_pairs = [{"cisla": list(p), "pocet": c} for p, c in pairs.most_common(10)]
    top_triplets = [{"cisla": list(t), "pocet": c} for t, c in triplets.most_common(10)]
    solo_top = [{"cislo": n, "pocet": cnt[n]} for n in top_nums]
    return {
        "cisla": top_nums,
        "trojice": top_triplets,
        "dvojice": top_pairs,
        "solo": solo_top,
    }


def evaluate_30_theories(tahy):
    # Pokud je dostupny sdileny modul, zkusime ho nacist, zaroven mame plny backtest M01-M30 pro Sportku
    test_len = min(300, max(50, len(tahy) // 5))
    start_idx = len(tahy) - test_len

    theories = [
        ("M01", "Frekvence celá historie", "freq_all"),
        ("M02", "Frekvence okno 50", "freq_50"),
        ("M03", "Frekvence okno 100", "freq_100"),
        ("M04", "Frekvence okno 200", "freq_200"),
        ("M05", "Frekvence okno 500", "freq_500"),
        ("M06", "Frekvence okno 1000", "freq_1000"),
        ("M07", "Studená čísla celá historie", "cold_all"),
        ("M08", "Studená čísla okno 100", "cold_100"),
        ("M09", "Studená čísla okno 200", "cold_200"),
        ("M10", "Nejdelší aktuální gap", "max_gap"),
        ("M11", "Střední gap (návrat k průměru)", "mid_gap"),
        ("M12", "Krátký gap (momentum 1-3 tahy)", "short_gap"),
        ("M13", "Opakování z minulého tahu", "repeat_last"),
        ("M14", "Sousední čísla (+-1 od minulého)", "neighbors"),
        ("M15", "EMA rychlá (N=50)", "ema_50"),
        ("M16", "EMA střední (N=150)", "ema_150"),
        ("M17", "EMA pomalá (N=400)", "ema_400"),
        ("M18", "Markov 1. řádu (přímý následník)", "markov_1"),
        ("M19", "Markov 2. řádu (přes 1 tah)", "markov_2"),
        ("M20", "Specifický tah (1. vs 2. tah)", "same_session"),
        ("M21", "Poziční váha (1.-6. míček)", "pos_weight"),
        ("M22", "Dvojice korelace (okno 300)", "pair_300"),
        ("M23", "Nízká čísla (1-24) převaha", "low_bias"),
        ("M24", "Vysoká čísla (25-49) převaha", "high_bias"),
        ("M25", "Lichá čísla převaha", "odd_bias"),
        ("M26", "Sudá čísla převaha", "even_bias"),
        ("M27", "Zrcadlová čísla (50 - n)", "mirror"),
        ("M28", "Hybrid EMA150 + Gap", "hybrid_ema_gap"),
        ("M29", "Hybrid Markov + Frekvence 200", "hybrid_markov_f200"),
        ("M30", "Konsenzus vážený (Top mix)", "consensus"),
    ]

    hits = Counter()
    ema50 = {n: 6.0 / 49.0 for n in range(1, 50)}
    ema150 = {n: 6.0 / 49.0 for n in range(1, 50)}
    ema400 = {n: 6.0 / 49.0 for n in range(1, 50)}
    a50, a150, a400 = 2.0 / 51.0, 2.0 / 151.0, 2.0 / 401.0

    # Zahřívací fáze EMA před testovacím oknem
    warmup_start = max(0, start_idx - 500)
    for i in range(warmup_start, start_idx):
        s_draw = set(tahy[i]["cisla"])
        for n in range(1, 50):
            val = 1.0 if n in s_draw else 0.0
            ema50[n] = a50 * val + (1 - a50) * ema50[n]
            ema150[n] = a150 * val + (1 - a150) * ema150[n]
            ema400[n] = a400 * val + (1 - a400) * ema400[n]

    for i in range(start_idx, len(tahy)):
        actual = set(tahy[i]["cisla"])
        prev_draw = tahy[i - 1]["cisla"]
        prev2_draw = tahy[i - 2]["cisla"] if i >= 2 else prev_draw
        hist = tahy[max(0, i - 1000):i]

        c_all = Counter(x for d in hist for x in d["cisla"])
        c_50 = Counter(x for d in hist[-50:] for x in d["cisla"])
        c_100 = Counter(x for d in hist[-100:] for x in d["cisla"])
        c_200 = Counter(x for d in hist[-200:] for x in d["cisla"])
        c_500 = Counter(x for d in hist[-500:] for x in d["cisla"])

        last_pos = {}
        for idx_h, d in enumerate(hist):
            for x in d["cisla"]:
                last_pos[x] = idx_h
        gaps = {n: (len(hist) - 1 - last_pos[n]) if n in last_pos else len(hist) for n in range(1, 50)}

        for code, _, mode in theories:
            if mode == "freq_all":
                pick = sorted(range(1, 50), key=lambda n: (-c_all[n], n))[:10]
            elif mode == "freq_50":
                pick = sorted(range(1, 50), key=lambda n: (-c_50[n], n))[:10]
            elif mode == "freq_100":
                pick = sorted(range(1, 50), key=lambda n: (-c_100[n], n))[:10]
            elif mode == "freq_200":
                pick = sorted(range(1, 50), key=lambda n: (-c_200[n], n))[:10]
            elif mode == "freq_500":
                pick = sorted(range(1, 50), key=lambda n: (-c_500[n], n))[:10]
            elif mode == "freq_1000":
                pick = sorted(range(1, 50), key=lambda n: (-c_all[n], n))[:10]
            elif mode == "cold_all":
                pick = sorted(range(1, 50), key=lambda n: (c_all[n], n))[:10]
            elif mode == "cold_100":
                pick = sorted(range(1, 50), key=lambda n: (c_100[n], n))[:10]
            elif mode == "cold_200":
                pick = sorted(range(1, 50), key=lambda n: (c_200[n], n))[:10]
            elif mode == "max_gap":
                pick = sorted(range(1, 50), key=lambda n: (-gaps[n], n))[:10]
            elif mode == "mid_gap":
                pick = sorted(range(1, 50), key=lambda n: (abs(gaps[n] - 8), n))[:10]
            elif mode == "short_gap":
                pick = sorted(range(1, 50), key=lambda n: (abs(gaps[n] - 2), n))[:10]
            elif mode == "repeat_last":
                pick = list(prev_draw) + [n for n in sorted(range(1, 50), key=lambda x: -c_100[x]) if n not in prev_draw][:4]
            elif mode == "neighbors":
                nb = set()
                for x in prev_draw:
                    if x > 1:
                        nb.add(x - 1)
                    if x < 49:
                        nb.add(x + 1)
                pick = sorted(nb)[:10]
            elif mode == "ema_50":
                pick = sorted(range(1, 50), key=lambda n: (-ema50[n], n))[:10]
            elif mode == "ema_150":
                pick = sorted(range(1, 50), key=lambda n: (-ema150[n], n))[:10]
            elif mode == "ema_400":
                pick = sorted(range(1, 50), key=lambda n: (-ema400[n], n))[:10]
            elif mode == "markov_1":
                mc = Counter()
                for j in range(max(0, len(hist) - 250), len(hist) - 1):
                    if set(hist[j]["cisla"]) & set(prev_draw):
                        mc.update(hist[j + 1]["cisla"])
                pick = sorted(range(1, 50), key=lambda n: (-mc[n], n))[:10]
            elif mode == "markov_2":
                mc2 = Counter()
                for j in range(max(0, len(hist) - 250), len(hist) - 2):
                    if set(hist[j]["cisla"]) & set(prev2_draw):
                        mc2.update(hist[j + 2]["cisla"])
                pick = sorted(range(1, 50), key=lambda n: (-mc2[n], n))[:10]
            elif mode == "same_session":
                cur_cas = tahy[i]["cas"]
                cs = Counter(x for d in hist[-300:] if d["cas"] == cur_cas for x in d["cisla"])
                pick = sorted(range(1, 50), key=lambda n: (-cs[n], n))[:10]
            elif mode == "pos_weight":
                pick = sorted(range(1, 50), key=lambda n: (-c_200[n] - (1 if 10 <= n <= 40 else 0), n))[:10]
            elif mode == "pair_300":
                pc = Counter()
                for d in hist[-300:]:
                    if set(d["cisla"]) & set(prev_draw):
                        pc.update(d["cisla"])
                pick = sorted(range(1, 50), key=lambda n: (-pc[n], n))[:10]
            elif mode == "low_bias":
                pick = sorted(range(1, 25), key=lambda n: (-c_200[n], n))[:10]
            elif mode == "high_bias":
                pick = sorted(range(25, 50), key=lambda n: (-c_200[n], n))[:10]
            elif mode == "odd_bias":
                pick = sorted([n for n in range(1, 50) if n % 2 == 1], key=lambda n: (-c_200[n], n))[:10]
            elif mode == "even_bias":
                pick = sorted([n for n in range(1, 50) if n % 2 == 0], key=lambda n: (-c_200[n], n))[:10]
            elif mode == "mirror":
                mir = [50 - x for x in prev_draw]
                pick = mir + [n for n in sorted(range(1, 50), key=lambda x: -ema150[x]) if n not in mir][:4]
            elif mode == "hybrid_ema_gap":
                pick = sorted(range(1, 50), key=lambda n: (-(ema150[n] * 100 + gaps[n] * 0.2), n))[:10]
            elif mode == "hybrid_markov_f200":
                pick = sorted(range(1, 50), key=lambda n: (-(c_200[n] + (2 if n in prev_draw else 0)), n))[:10]
            else:
                pick = sorted(range(1, 50), key=lambda n: (-(ema150[n] * 120 + c_200[n] * 0.5), n))[:10]

            hits[code] += len(set(pick) & actual)

        for n in range(1, 50):
            val = 1.0 if n in actual else 0.0
            ema50[n] = a50 * val + (1 - a50) * ema50[n]
            ema150[n] = a150 * val + (1 - a150) * ema150[n]
            ema400[n] = a400 * val + (1 - a400) * ema400[n]

    expected_per_draw = 6.0 * (10.0 / 49.0)
    ranking = list()
    for code, name, _ in theories:
        avg_hit = hits[code] / test_len
        edge_pct = ((avg_hit - expected_per_draw) / expected_per_draw) * 100.0
        ranking.append({
            "kod": code,
            "nazev": name,
            "prumer_zasahu": round(avg_hit, 3),
            "odchylka_pct": round(edge_pct, 2),
        })
    ranking.sort(key=lambda x: (-x["prumer_zasahu"], x["kod"]))
    return ranking, test_len


def balls_html(nums, extra=None):
    res = "".join(f"<span class='ball'>{n}</span>" for n in nums)
    if extra is not None:
        res += f" <span class='ball extra'>+{extra}</span>"
    return res


def vygeneruj_html_report(p):
    sp = p["specifika_sportka"]
    st = p["statistiky"]

    hist_rows = list()
    for h in st["historie_10"]:
        poradi_txt = " -> ".join(str(x) for x in h["poradi"])
        b_txt = balls_html(h["cisla"], h["dodatkove"])
        hist_rows.append(
            f"<tr><td>{h['datum']}</td><td><b>{h['cas']}</b></td>"
            f"<td>{b_txt}</td><td style='color:#94a3b8'>{poradi_txt}</td></tr>"
        )

    rozbor_rows = list()
    for item in sp["rozbor_posledni_tah_1"]:
        ob_txt = ", ".join(
            f"<b>{x['cislo']}</b> ({x['pocet']}x, p={x['p']}, q={x['q_bh']})"
            for x in item["obecne_prechody"]
        )
        dp_txt = ", ".join(
            f"<b>{x['cislo']}</b> ({x['pocet']}x, p={x['p']}, q={x['q_bh']})"
            for x in item["doplnkove_prechody_t1_t1"]
        )
        rozbor_rows.append(
            f"<tr><td><span class='ball sm'>{item['cislo']}</span></td>"
            f"<td>#{item['poradi_historie']} ({item['celkem_padlo']}x)</td>"
            f"<td><b>{item['gap_pred_tahem']}</b> tahu</td>"
            f"<td style='font-size:0.83rem'>{ob_txt}</td>"
            f"<td style='font-size:0.83rem'>{dp_txt}</td></tr>"
        )

    diff_rows = list()
    for d in sp["markov_rozdil_t1_t2"][:10]:
        diff_rows.append(
            f"<tr><td><b>{d['z_cisla']} -> {d['na_cislo']}</b></td>"
            f"<td>{d['p_t1_pct']} % ({d['cnt_t1']}x)</td>"
            f"<td>{d['p_t2_pct']} % ({d['cnt_t2']}x)</td>"
            f"<td><b>+{d['rozdil_pct']} %</b> ({d['dominuje']})</td></tr>"
        )

    m_rows = list()
    for idx_m, m in enumerate(sp["zebricek_teorii_30"], 1):
        hl = " style='background:#0f172a;color:#38bdf8;font-weight:700'" if idx_m == 1 else ""
        m_rows.append(
            f"<tr{hl}><td>{idx_m}.</td><td>{m['kod']}</td><td>{m['nazev']}</td>"
            f"<td>{m['prumer_zasahu']} / 6</td><td>{m['odchylka_pct']:+.2f} %</td></tr>"
        )

    pozice_rows = list()
    celkem_tahu = max(1, p["celkem_tahu"])
    for idx in range(1, 7):
        items_sorted = sp["pozice_serazene"][f"pozice_{idx}"][:3]
        items_raw = sp["pozice_micku"][f"micek_{idx}"][:3]

        s_badges = "".join(
            f"<span class='pill'><span class='ball sm'>{x['cislo']}</span>"
            f"<b>{x['pocet']}×</b> <small>({x['pocet'] / celkem_tahu * 100:.1f} %)</small></span>"
            for x in items_sorted
        )
        r_badges = "".join(
            f"<span class='pill'><span class='ball extra sm'>{x['cislo']}</span>"
            f"<b>{x['pocet']}×</b> <small>({x['pocet'] / celkem_tahu * 100:.1f} %)</small></span>"
            for x in items_raw
        )

        pozice_rows.append(
            f"<tr><td><b>{idx}. pozice</b></td>"
            f"<td>{s_badges}</td>"
            f"<td>{r_badges}</td></tr>"
        )


    gap_rows = [
        f"<tr><td><span class='ball sm'>{g['cislo']}</span></td>"
        f"<td><b>{g['mezera']}</b> tahu</td><td>{g['rekord']} tahu</td></tr>"
        for g in st["nejdelsi_mezery"][:12]
    ]

    dod_rows = [
        f"<tr><td><span class='ball extra sm'>{d['cislo']}</span></td>"
        f"<td><b>{d['pocet']}x</b></td><td>{d['mezera']} tahu</td></tr>"
        for d in sp["dodatkova_top"][:8]
    ]

    mem = sp["test_pameti_gapu"]
    winner = sp["zebricek_teorii_30"][0]
    pos_trans_rows = list()
    for pt in sp.get("pozicni_prechody_posledni", list()):
        st_txt = ", ".join(f"<b>{x['cislo']}</b> ({x['pocet']}×)" for x in pt["na_stejnou_pozici"])
        jin_c_txt = ", ".join(f"<b>{x['cislo']}</b> ({x['pocet']}×)" for x in pt["na_jinou_pozici_cisla"])
        jin_p_txt = ", ".join(
            f"<b>{x['cilova_pozice']}. poz. → {x['cislo']}</b> ({x['pocet']}×)"
            for x in pt["na_jinou_pozici_detail"]
        )
        pos_trans_rows.append(
            f"<tr><td><b>{pt['pozice']}. míček</b></td>"
            f"<td><span class='ball sm'>{pt['cislo']}</span> ({pt['vyskytu_na_pozici']}×)</td>"
            f"<td>{st_txt}</td>"
            f"<td>{jin_c_txt}</td>"
            f"<td>{jin_p_txt}</td></tr>"
        )
    parts = [
        "<!DOCTYPE html><html lang='cs'><head><meta charset='UTF-8'>",
        f"<title>Sportka Analyticky Report ({p['celkem_tahu']} tahu)</title>",
        "<style>body{font-family:Segoe UI,Roboto,sans-serif;background:#0f172a;color:#f8fafc;margin:0;padding:24px}",
        ".wrap{max-width:1280px;margin:0 auto}h1{margin:0 0 6px;font-size:1.8rem;color:#38bdf8}",
        ".sub{color:#94a3b8;margin-bottom:24px;line-height:1.5}",
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:18px;margin-bottom:24px}",
        ".grid-6{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}",
        ".card{background:#1e293b;border:1px solid #334155;border-radius:12px;padding:18px;margin-bottom:20px}",
        ".mini-card{background:#0f172a;border:1px solid #334155;border-radius:8px;padding:12px}",
        ".mini-card h4{margin:0 0 8px;color:#38bdf8;font-size:0.95rem}",
        ".stat-row{display:flex;flex-direction:column;font-size:0.82rem;padding:4px 0;border-bottom:1px solid #1e293b}",
        "h2{margin:0 0 12px;font-size:1.15rem;color:#e2e8f0;border-bottom:1px solid #334155;padding-bottom:8px}",
        ".ball{display:inline-flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:50%;background:#0284c7;color:#fff;font-weight:700;margin-right:4px;font-size:0.88rem}",
        ".ball.extra{background:#d97706}.ball.sm{width:25px;height:25px;font-size:0.78rem}",
        "table{width:100%;border-collapse:collapse;font-size:0.88rem}th,td{text-align:left;padding:8px 6px;border-bottom:1px solid #334155}",
        "th{color:#94a3b8}.badge{display:inline-block;padding:3px 10px;border-radius:999px;background:#0f172a;border:1px solid #38bdf8;color:#38bdf8;font-size:0.8rem;margin-right:6px}",
        ".pill{display:inline-flex;align-items:center;gap:6px;background:#0f172a;border:1px solid #334155;border-radius:999px;padding:3px 10px 3px 4px;margin:2px 6px 2px 0;font-size:0.84rem}",
        ".pill small{color:#94a3b8;font-size:0.76rem}</style></head>",
	"<body><div class='wrap'><h1>Sportka - Jednotny Analyticky Report</h1>",
        f"<div class='sub'>Aktualizovano: {p['cas_vypoctu']} | Celkem: <b>{p['celkem_tahu']} tahu</b> | ",
        f"<span class='badge'>chi2 = {st['chi2_stat']} (p = {st['chi2_p']})</span>",
        f"<span class='badge'>Vitez M01-M30: {winner['kod']} {winner['nazev']} ({winner['prumer_zasahu']} zasahu)</span></div>",
        "<div class='card'><h2>1. Hloubkovy rozbor posledniho 1. TAHU (Poissonuv test + BH korekce, rodina 6 testu)</h2>",
        f"<p>Posledni 1. tah: {balls_html(p['posledni_tah_1'])}</p>",
        "<table><thead><tr><th>Cislo</th><th>Poradi a cetnost</th><th>Gap PRED tahem</th>",
        "<th>Obecny prechod (hned v dalsim tahu)</th><th>Doplnkovy prechod (pristi 1. tah, preskakuje 2. tah)</th></tr></thead>",
        f"<tbody>{''.join(rozbor_rows)}</tbody></table></div>",
        "<div class='grid'><div class='card'><h2>2. Tri casove ramce (200 / 1000 / cela historie)</h2>",
        f"<p><b>Okno 200 tahu:</b><br>{balls_html(p['horizonty']['h200']['cisla'])}</p>",
        f"<p><b>Okno 1000 tahu:</b><br>{balls_html(p['horizonty']['h1000']['cisla'])}</p>",
        f"<p><b>Cela historie:</b><br>{balls_html(p['horizonty']['all']['cisla'])}</p>",
        f"<p><b>Finalni konsenzus:</b><br>{balls_html(p['finalni_desitka']['cisla'])}</p></div>",
        "<div class='card'><h2>3. Test pameti gapu a historicke rekordy</h2>",
        f"<p><b>Predikuje delka gapu delku nasledujiciho?</b><br>Korelace r = <b>{mem['korelace_r']}</b>, p-hodnota = <b>{mem['p_hodnota']}</b> ({mem['zaver']})</p>",
        f"<table><thead><tr><th>Cislo</th><th>Aktualni gap</th><th>Historicky nejdelisi gap</th></tr></thead><tbody>{''.join(gap_rows[:7])}</tbody></table></div></div>",
        "<div class='grid'><div class='card'><h2>4. Markov 1. radu: Nejvetsi rozdil (1. tah vs. 2. tah)</h2>",
        "<table><thead><tr><th>Prechod</th><th>Po 1. tahu</th><th>Po 2. tahu</th><th>Rozdil</th></tr></thead>",
        f"<tbody>{''.join(diff_rows)}</tbody></table></div>",
        "<div class='card'><h2>5. Dodatkova cisla Sportky (Top cetnost a mezery)</h2>",
        f"<table><thead><tr><th>Cislo</th><th>Cetnost</th><th>Aktualni gap</th></tr></thead><tbody>{''.join(dod_rows)}</tbody></table></div></div>",
               "<div class='card'><h2>6. Poziční analýza čísel (seřazené pozice 1–6 vs. pořadí tažení z osudí)</h2>",
        "<table><thead><tr><th style='width:110px'>Pozice</th>"
        "<th>Seřazená pozice (vzestupně 1 → 49)</th>"
        "<th>Pořadí tažení míčku z osudí (1. → 6. míček)</th></tr></thead>",
        f"<tbody>{''.join(pozice_rows)}</tbody></table></div>",

        f"<div class='card'><h2>7. Celkovy zebricek uspesnosti 30 teorii (M01-M30, backtest {sp['backtest_pocet_tahu']} tahu)</h2>",
        "<table><thead><tr><th>Poradi</th><th>Kod</th><th>Teorie</th><th>Prumer zasahu (z 10 cisel)</th><th>Odchylka od nahody</th></tr></thead>",
        f"<tbody>{''.join(m_rows)}</tbody></table></div>",
        "<div class='card'><h2>8. Poslednich 10 tahu Sportky</h2>",
        f"<table><thead><tr><th>Datum</th><th>Tah</th><th>Vylosovana cisla</th><th>Poradi z osudi</th></tr></thead><tbody>{''.join(hist_rows)}</tbody></table></div>",
        "</div></body></html>",
    ]

    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))


def main():
    if not os.path.exists(ARCHIV_FILE):
        raise FileNotFoundError(f"Chybi archivni soubor: {ARCHIV_FILE}")

    with open(ARCHIV_FILE, "r", encoding="utf-8") as f:
        raw_slosovani = json.load(f)

    tahy = list()
    dodatkova_vse = list()
    for item in raw_slosovani:
        datum = item.get("datum")
        iso = item.get("iso_datum")
        t1 = item.get("tah_1_poradi") or list()
        t2 = item.get("tah_2_poradi") or list()
        d1 = item.get("tah_1_dodatkove")
        d2 = item.get("tah_2_dodatkove")

        if len(t1) == 6:
            tahy.append({
                "datum": datum,
                "iso": iso,
                "cas": "1. tah",
                "cisla": sorted(int(x) for x in t1),
                "poradi": [int(x) for x in t1],
                "dodatkove": int(d1) if d1 is not None else None,
            })
            if d1 is not None:
                dodatkova_vse.append(int(d1))

        if len(t2) == 6:
            tahy.append({
                "datum": datum,
                "iso": iso,
                "cas": "2. tah",
                "cisla": sorted(int(x) for x in t2),
                "poradi": [int(x) for x in t2],
                "dodatkove": int(d2) if d2 is not None else None,
            })
            if d2 is not None:
                dodatkova_vse.append(int(d2))

    total_draws = len(tahy)
    if total_draws == 0:
        raise RuntimeError("Archiv Sportky neobsahuje zadne platne tahy.")

    counts_all = Counter()
    counts_t1 = Counter()
    counts_t2 = Counter()
    for t in tahy:
        counts_all.update(t["cisla"])
        if t["cas"] == "1. tah":
            counts_t1.update(t["cisla"])
        else:
            counts_t2.update(t["cisla"])

    expected_freq = (total_draws * K_DRAWN) / N_NUMBERS
    chi2_stat, chi2_p = chi2_uniformity(
        [counts_all[n] for n in range(1, N_NUMBERS + 1)], expected_freq
    )

    sorted_by_freq = sorted(range(1, N_NUMBERS + 1), key=lambda n: (-counts_all[n], n))
    rank_map = {n: idx + 1 for idx, n in enumerate(sorted_by_freq)}
    hot_8 = [{"cislo": n, "pocet": counts_all[n]} for n in sorted_by_freq[:8]]
    cold_8 = [{"cislo": n, "pocet": counts_all[n]} for n in sorted_by_freq[-8:][::-1]]

    last_seen = {}
    max_gap = defaultdict(int)
    all_gap_pairs_x = list()
    all_gap_pairs_y = list()

    for n in range(1, N_NUMBERS + 1):
        occ = [idx for idx, t in enumerate(tahy) if n in t["cisla"]]
        if not occ:
            max_gap[n] = total_draws
            continue
        gaps_n = [occ[0]]
        for j in range(1, len(occ)):
            gaps_n.append(occ[j] - occ[j - 1] - 1)
        max_gap[n] = max(gaps_n)
        last_seen[n] = occ[-1]
        for j in range(len(gaps_n) - 1):
            all_gap_pairs_x.append(gaps_n[j])
            all_gap_pairs_y.append(gaps_n[j + 1])

    corr_r, corr_p = pearson_corr_p(all_gap_pairs_x, all_gap_pairs_y)
    mem_zaver = (
        "Statisticky vyznamna zavislost (p < 0,05)"
        if corr_p < 0.05
        else "Bez vyznamne zavislosti (p >= 0,05 - delka gapu nepredikuje dalsi gap)"
    )

    gap_table = list()
    for n in range(1, N_NUMBERS + 1):
        cur_g = (total_draws - 1 - last_seen[n]) if n in last_seen else total_draws
        rec_g = max(max_gap[n], cur_g)
        gap_table.append({"cislo": n, "mezera": cur_g, "rekord": rec_g})
    gap_table.sort(key=lambda x: (-x["mezera"], x["cislo"]))

    trans_all = defaultdict(Counter)
    trans_from_t1 = defaultdict(Counter)
    trans_from_t2 = defaultdict(Counter)
    occ_from_t1 = Counter()
    occ_from_t2 = Counter()

    for i in range(len(tahy) - 1):
        cur_t = tahy[i]
        nxt_t = tahy[i + 1]
        is_t1 = cur_t["cas"] == "1. tah"
        for a in cur_t["cisla"]:
            if is_t1:
                occ_from_t1[a] += 1
            else:
                occ_from_t2[a] += 1
            for b in nxt_t["cisla"]:
                trans_all[a][b] += 1
                if is_t1:
                    trans_from_t1[a][b] += 1
                else:
                    trans_from_t2[a][b] += 1

    markov_top = {
        str(n): [{"cislo": b, "pocet": c} for b, c in trans_all[n].most_common(3)]
        for n in range(1, N_NUMBERS + 1)
    }

    markov_diffs = list()
    for a in range(1, N_NUMBERS + 1):
        if occ_from_t1[a] < 50 or occ_from_t2[a] < 50:
            continue
        for b in range(1, N_NUMBERS + 1):
            p1 = trans_from_t1[a][b] / occ_from_t1[a]
            p2 = trans_from_t2[a][b] / occ_from_t2[a]
            diff = abs(p1 - p2)
            markov_diffs.append({
                "z_cisla": a,
                "na_cislo": b,
                "cnt_t1": trans_from_t1[a][b],
                "cnt_t2": trans_from_t2[a][b],
                "p_t1_pct": round(p1 * 100, 1),
                "p_t2_pct": round(p2 * 100, 1),
                "rozdil_pct": round(diff * 100, 1),
                "dominuje": "1. tah" if p1 > p2 else "2. tah",
            })
    markov_diffs.sort(key=lambda x: (-x["rozdil_pct"], x["z_cisla"], x["na_cislo"]))

    idx_last_t1 = max(i for i, t in enumerate(tahy) if t["cas"] == "1. tah")
    last_t1_draw = tahy[idx_last_t1]
    t1_only = [t for t in tahy if t["cas"] == "1. tah"]

    trans_t1_to_t1 = defaultdict(Counter)
    occ_t1_t1 = Counter()
    for i in range(len(t1_only) - 1):
        for a in t1_only[i]["cisla"]:
            occ_t1_t1[a] += 1
            for b in t1_only[i + 1]["cisla"]:
                trans_t1_to_t1[a][b] += 1

    rozbor_t1 = list()
    for n in last_t1_draw["cisla"]:
        prev_occ = [idx for idx in range(idx_last_t1) if n in tahy[idx]["cisla"]]
        gap_before = (idx_last_t1 - 1 - prev_occ[-1]) if prev_occ else idx_last_t1

        n_opp_gen = sum(1 for i in range(len(tahy) - 1) if n in tahy[i]["cisla"])
        lam_gen = n_opp_gen * (6.0 / 49.0)
        top6_gen = trans_all[n].most_common(6)
        p_gen_raw = [poisson_upper_p(cnt, lam_gen) for _, cnt in top6_gen]
        q_gen = bh_correction(p_gen_raw)
        obecne_list = [
            {
                "cislo": b,
                "pocet": cnt,
                "p": round(p_gen_raw[idx_k], 4),
                "q_bh": q_gen[idx_k],
            }
            for idx_k, (b, cnt) in enumerate(top6_gen)
        ]

        n_opp_t1 = occ_t1_t1[n]
        lam_t1 = n_opp_t1 * (6.0 / 49.0)
        top6_t1 = trans_t1_to_t1[n].most_common(6)
        p_t1_raw = [poisson_upper_p(cnt, lam_t1) for _, cnt in top6_t1]
        q_t1 = bh_correction(p_t1_raw)
        doplnkove_list = [
            {
                "cislo": b,
                "pocet": cnt,
                "p": round(p_t1_raw[idx_k], 4),
                "q_bh": q_t1[idx_k],
            }
            for idx_k, (b, cnt) in enumerate(top6_t1)
        ]

        rozbor_t1.append({
            "cislo": n,
            "poradi_historie": rank_map[n],
            "celkem_padlo": counts_all[n],
            "gap_pred_tahem": gap_before,
            "obecne_prechody": obecne_list,
            "doplnkove_prechody_t1_t1": doplnkove_list,
        })

    pozice_serazene = {}
    pozice_micku = {}
    for pos in range(6):
        c_sort = Counter(t["cisla"][pos] for t in tahy)
        pozice_serazene[f"pozice_{pos + 1}"] = [{"cislo": n, "pocet": c} for n, c in c_sort.most_common(5)]
        c_raw = Counter(t["poradi"][pos] for t in tahy if len(t["poradi"]) == 6)
        pozice_micku[f"micek_{pos + 1}"] = [{"cislo": n, "pocet": c} for n, c in c_raw.most_common(5)]

    dod_counts = Counter(dodatkova_vse)
    dod_last = {n: idx for idx, n in enumerate(dodatkova_vse)}
    dod_stats = sorted(
        [
            {
                "cislo": n,
                "pocet": dod_counts[n],
                "mezera": (len(dodatkova_vse) - 1 - dod_last[n]) if n in dod_last else len(dodatkova_vse),
            }
            for n in range(1, N_NUMBERS + 1)
        ],
        key=lambda x: (-x["pocet"], x["cislo"]),
    )

    h200 = analyze_window(tahy[-200:])
    h1000 = analyze_window(tahy[-1000:])
    h_all = analyze_window(tahy)

    ranking_30, backtest_n = evaluate_30_theories(tahy)

    scores = Counter()
    for idx_rank, n in enumerate(h200["cisla"]):
        scores[n] += (10 - idx_rank) * 1.5
    for idx_rank, n in enumerate(h1000["cisla"]):
        scores[n] += (10 - idx_rank) * 1.2
    for idx_rank, n in enumerate(h_all["cisla"]):
        scores[n] += (10 - idx_rank) * 1.0
    for ln in tahy[-1]["cisla"]:
        for item in markov_top.get(str(ln), list()):
            scores[item["cislo"]] += 2.0

    hlasovani_top = [
        {"cislo": n, "body": round(sc, 1), "cetnost_celkem": counts_all[n]}
        for n, sc in scores.most_common(20)
    ]
    super_desitka = [x["cislo"] for x in hlasovani_top[:10]]

    posledni_t1 = last_t1_draw["cisla"]
    posledni_t2 = next((t["cisla"] for t in reversed(tahy) if t["cas"] == "2. tah"), list())
    historie_10 = [
        {
            "datum": t["datum"],
            "cas": t["cas"],
            "cisla": t["cisla"],
            "poradi": t["poradi"],
            "dodatkove": t["dodatkove"],
        }
        for t in reversed(tahy[-10:])
    ]
    # Poziční přechody posledního tahu (dle přesného pořadí losování míčků 1 až 6)
    posledni_poradi = tahy[-1]["poradi"]
    pozicni_prechody_posledni = list()

    for pos_idx, num in enumerate(posledni_poradi):
        stejna_pozice_cnt = Counter()
        jina_pozice_cnt = Counter()
        jina_pozice_kam = Counter()
        celkem_vyskytu_na_pozici = 0

        for i in range(len(tahy) - 1):
            p_cur = tahy[i]["poradi"]
            p_nxt = tahy[i + 1]["poradi"]
            if len(p_cur) == 6 and len(p_nxt) == 6 and p_cur[pos_idx] == num:
                celkem_vyskytu_na_pozici += 1
                # 1. Stejná pozice v dalším tahu
                stejna_pozice_cnt[p_nxt[pos_idx]] += 1
                # 2. Jiná pozice v dalším tahu
                for nxt_pos, nxt_val in enumerate(p_nxt):
                    if nxt_pos != pos_idx:
                        jina_pozice_cnt[nxt_val] += 1
                        jina_pozice_kam[(nxt_pos + 1, nxt_val)] += 1

        pozicni_prechody_posledni.append({
            "pozice": pos_idx + 1,
            "cislo": num,
            "vyskytu_na_pozici": celkem_vyskytu_na_pozici,
            "na_stejnou_pozici": [
                {"cislo": b, "pocet": c} for b, c in stejna_pozice_cnt.most_common(4)
            ],
            "na_jinou_pozici_cisla": [
                {"cislo": b, "pocet": c} for b, c in jina_pozice_cnt.most_common(4)
            ],
            "na_jinou_pozici_detail": [
                {"cilova_pozice": p_c, "cislo": b, "pocet": c}
                for (p_c, b), c in jina_pozice_kam.most_common(4)
            ],
        })
    draws_pro_moduly = [t["cisla"] for t in tahy]
    times_pro_moduly = ["odpoledne" if t["cas"] == "1. tah" else "vecer" for t in tahy]
    dates_pro_moduly = [t["iso"] for t in tahy]

    pokr_data = ziskej_pokrocila_data(draws_pro_moduly, times_pro_moduly, dates_pro_moduly, warmup=1000)
    rozbor_bt_html = vyhodnot_rozbor_minuleho_tahu(draws_pro_moduly, times_pro_moduly, warmup=1000)

    cas_ted = datetime.now().strftime("%d.%m.%Y %H:%M")

    payload_pro = {
        "lottery_id": LOTTERY_ID,
        "cas_vypoctu": cas_ted,
        "celkem_tahu": total_draws,
        "posledni_tah": tahy[-1]["cisla"],
        "posledni_tah_1": posledni_t1,
        "posledni_tah_2": posledni_t2,
        "hlasovani_top": hlasovani_top,
        "horizonty": {"h200": h200, "h1000": h1000, "all": h_all},
        "finalni_desitka": {
            "cisla": super_desitka,
            "dvojice": [{"cisla": list(p), "pocet": 0} for p in combinations(super_desitka[:6], 2)][:6],
        },
        "markov_naslednici": markov_top,
        "pokrocile_html": pokr_data.get("html", ""),
        "backtest_html": rozbor_bt_html,
        "ml_model": {
            "vahy": pokr_data.get("w_popis", ""),
            "prumer_zasahu": pokr_data.get("ml_prum", 0.0),
            "top10": pokr_data.get("ml_top10", {}),
            "rozpisy": pokr_data.get("rozpisy", {}),
        },
      
	"specifika_sportka": {
            "rozbor_posledni_tah_1": rozbor_t1,
            "markov_rozdil_t1_t2": markov_diffs[:15],
            "test_pameti_gapu": {
                "korelace_r": corr_r,
                "p_hodnota": corr_p,
                "zaver": mem_zaver,
            },
            "zebricek_teorii_30": ranking_30,
            "backtest_pocet_tahu": backtest_n,
            "pozice_serazene": pozice_serazene,
            "pozice_micku": pozice_micku,
            "pozicni_prechody_posledni": pozicni_prechody_posledni,
            "dodatkova_top": dod_stats[:10],
            "dodatkova_nejdelsi_mezera": sorted(dod_stats, key=lambda x: -x["mezera"])[:10],
            "top_tah_1": [{"cislo": n, "pocet": c} for n, c in counts_t1.most_common(8)],
            "top_tah_2": [{"cislo": n, "pocet": c} for n, c in counts_t2.most_common(8)],
        },
        "statistiky": {
            "chi2_stat": chi2_stat,
            "chi2_p": chi2_p,
            "hot_8": hot_8,
            "cold_8": cold_8,
            "nejdelsi_mezery": gap_table,
            "historie_10": historie_10,
        },
    }


    payload_free = {
        "lottery_id": LOTTERY_ID,
        "cas_vypoctu": cas_ted,
        "celkem_tahu": total_draws,
        "historie_2": historie_10[:2],
        "top_nejcastejsi": hot_8[:5],
        "nejmene_tazene": cold_8[:5],
    }

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"pro": payload_pro, "free": payload_free}, f, ensure_ascii=False, indent=2)

    vygeneruj_html_report(payload_pro)
    print(f"[OK] Sportka vypoctena ({total_draws} tahu, chi2 p={chi2_p}, vitez M01-M30: {ranking_30[0]['kod']}).")
    print(f"     JSON: {OUT_JSON}")
    print(f"     HTML: {OUT_HTML}")

    if os.environ.get("CLOUD_AUTO") != "1":
        webbrowser.open(Path(OUT_HTML).as_uri())

    supa_url = os.environ.get("SUPABASE_URL")
    supa_key = os.environ.get("SUPABASE_KEY")
    if supa_url and supa_key:
        from supabase import create_client
        sb = create_client(supa_url, supa_key)
        sb.table("predikce").insert({"lottery_id": LOTTERY_ID, "data": payload_pro}).execute()
        sb.table("public_stats").insert({"lottery_id": LOTTERY_ID, "data": payload_free}).execute()
        print("[CLOUD] USPECH! Data Sportky odeslana do Supabase (PRO i FREE).")


if __name__ == "__main__":
    main()

