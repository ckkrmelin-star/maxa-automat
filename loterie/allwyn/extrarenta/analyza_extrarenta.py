import os
import json
import math
import html
import random
import webbrowser
from datetime import datetime
from collections import Counter, defaultdict

OUTPUT_HTML = "extrarenta_report.html"

def comb(n, k):
    return math.comb(n, k) if 0 <= k <= n else 0

def normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))

def runs_test(seq):
    n1 = sum(seq)
    n0 = len(seq) - n1
    if n1 == 0 or n0 == 0:
        return 0, 0.0, 0.0, 1.0
    runs = 1 + sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])
    exp_r = 1.0 + (2.0 * n1 * n0) / (n1 + n0)
    var_r = (2.0 * n1 * n0 * (2.0 * n1 * n0 - n1 - n0)) / (((n1 + n0) ** 2) * (n1 + n0 - 1))
    z = (runs - exp_r) / math.sqrt(var_r) if var_r > 0 else 0.0
    return runs, exp_r, z, 2.0 * (1.0 - normal_cdf(abs(z)))

def find_and_load_data(base_dir):
    preferred = os.path.join(base_dir, "extrarenta_archiv.json")
    target = preferred if os.path.exists(preferred) else None
    if not target:
        for fn in sorted(os.listdir(base_dir)):
            if fn.lower().endswith(".json"):
                p = os.path.join(base_dir, fn)
                try:
                    with open(p, "r", encoding="utf-8-sig") as f:
                        sample = json.load(f)
                    if isinstance(sample, list) and sample and "cisla_poradi" in sample[0]:
                        target = p
                        break
                except Exception:
                    continue
    if not target:
        raise FileNotFoundError("Nebyl nalezen soubor extrarenta_archiv.json ani jiný JSON s daty Extra Renty.")
    with open(target, "r", encoding="utf-8-sig") as f:
        raw = json.load(f)
    raw.sort(key=lambda x: x.get("iso_datum", ""))
    draws = []
    for item in raw:
        nums = item.get("cisla_poradi", [])
        if isinstance(nums, list) and len(nums) == 7:
            draws.append({
                "datum": item.get("datum", ""),
                "iso": item.get("iso_datum", ""),
                "poradi": [int(x) for x in nums],
                "sorted": sorted(int(x) for x in nums),
                "dodatkove": int(item["dodatkove"]) if item.get("dodatkove") is not None else None,
            })
    return draws, os.path.basename(target)

def compute_analytics(draws):
    N = len(draws)
    if N == 0:
        raise ValueError("Soubor neobsahuje žádné platné tahy.")

    freq_all = Counter({n: 0 for n in range(1, 34)})
    freq_100 = Counter({n: 0 for n in range(1, 34)})
    freq_30 = Counter({n: 0 for n in range(1, 34)})

    for idx, d in enumerate(draws):
        for x in d["sorted"]:
            freq_all[x] += 1
            if idx >= N - 100:
                freq_100[x] += 1
            if idx >= N - 30:
                freq_30[x] += 1

    exp_freq = N * 7.0 / 33.0
    chi2_raw = sum(((freq_all[n] - exp_freq) ** 2) / exp_freq for n in range(1, 34))
    chi2_corr = chi2_raw * (32.0 / 26.0)

    last_seen = {n: -1 for n in range(1, 34)}
    max_gap = {n: 0 for n in range(1, 34)}
    last_date = {n: "nikdy" for n in range(1, 34)}

    for idx, d in enumerate(draws):
        for n in d["sorted"]:
            g = idx - last_seen[n] - 1
            if g > max_gap[n]:
                max_gap[n] = g
            last_seen[n] = idx
            last_date[n] = d["datum"]

    curr_gap = {}
    for n in range(1, 34):
        cg = N - 1 - last_seen[n]
        curr_gap[n] = cg
        if cg > max_gap[n]:
            max_gap[n] = cg

    def calc_ema(span):
        alpha = 2.0 / (span + 1.0)
        ema = {n: 7.0 / 33.0 for n in range(1, 34)}
        for d in draws:
            s = set(d["sorted"])
            for n in range(1, 34):
                ema[n] = alpha * (1.0 if n in s else 0.0) + (1.0 - alpha) * ema[n]
        return ema

    ema30 = calc_ema(30)
    ema100 = calc_ema(100)
    ema300 = calc_ema(300)

    trans = [[0] * 34 for _ in range(34)]
    for i in range(N - 1):
        for a in draws[i]["sorted"]:
            for b in draws[i + 1]["sorted"]:
                trans[a][b] += 1

    pairs_count = Counter()
    for d in draws:
        ns = d["sorted"]
        for i in range(7):
            for j in range(i + 1, 7):
                pairs_count[(ns[i], ns[j])] += 1

    sums = [sum(d["sorted"]) for d in draws]
    mean_sum = sum(sums) / N
    med_sum = sorted(sums)[N // 2]
    runs_s, exp_runs_s, z_runs_s, p_runs_s = runs_test([1 if s > med_sum else 0 for s in sums])

    overlaps = [len(set(draws[i]["sorted"]) & set(draws[i + 1]["sorted"])) for i in range(N - 1)]
    obs_ov = Counter(overlaps)
    mean_ov = sum(overlaps) / len(overlaps) if overlaps else 0.0
    theo_ov = 49.0 / 33.0

    adj_counts = [sum(1 for i in range(6) if d["sorted"][i + 1] - d["sorted"][i] == 1) for d in draws]
    draws_with_adj = sum(1 for c in adj_counts if c >= 1)
    p_theo_adj = 1.0 - (comb(27, 7) / comb(33, 7))

    thirds_def = [(1, "01–11 (Nízká)", list(range(1, 12))), (2, "12–22 (Střední)", list(range(12, 23))), (3, "23–33 (Vysoká)", list(range(23, 34)))]
    thirds_stats = []
    for t_idx, t_label, t_nums in thirds_def:
        t_gap = 0
        for i in range(N - 1, -1, -1):
            if any(x in t_nums for x in draws[i]["sorted"]):
                break
            t_gap += 1
        occ_15 = sum(sum(1 for x in d["sorted"] if x in t_nums) for d in draws[-15:])
        thirds_stats.append({"idx": t_idx, "label": t_label, "gap": t_gap, "occ_15": occ_15, "exp_15": 35.0, "top_ema": sorted(t_nums, key=lambda x: -ema100[x])})

    order_draws = [d for d in draws if d["iso"] >= "2022-02-28"]
    pos_matrix = [[0] * 7 for _ in range(34)]
    for d in order_draws:
        for pos_i, num in enumerate(d["poradi"]):
            if 1 <= num <= 33:
                pos_matrix[num][pos_i] += 1

    dod_draws = [d for d in draws if d["dodatkove"] is not None]
    freq_dod = Counter({n: 0 for n in range(1, 34)})
    last_dod = {n: -1 for n in range(1, 34)}
    dod_to_main = 0
    dod_opp = 0
    for idx, d in enumerate(dod_draws):
        dv = d["dodatkove"]
        if 1 <= dv <= 33:
            freq_dod[dv] += 1
            last_dod[dv] = idx
            if idx + 1 < len(dod_draws):
                dod_opp += 1
                if dv in dod_draws[idx + 1]["sorted"]:
                    dod_to_main += 1
    curr_dod_gap = {n: (len(dod_draws) - 1 - last_dod[n]) for n in range(1, 34)}

    last_nums = draws[-1]["sorted"]
    trans_scores = {b: sum(trans[a][b] for a in last_nums) for b in range(1, 34)}
    co_scores = {n: sum(pairs_count[tuple(sorted((n, a)))] for a in last_nums if n != a) for n in range(1, 34)}

    votes_detail = {
        "M (Markovovy přechody)": sorted(range(1, 34), key=lambda x: (-trans_scores[x], x))[:7],
        "EMA30 (Trend N=30)": sorted(range(1, 34), key=lambda x: (-ema30[x], x))[:7],
        "EMA100 (Trend N=100)": sorted(range(1, 34), key=lambda x: (-ema100[x], x))[:7],
        "HOT (Celková četnost)": sorted(range(1, 34), key=lambda x: (-freq_all[x], x))[:7],
        "HOT100 (Posl. 100 tahů)": sorted(range(1, 34), key=lambda x: (-freq_100[x], x))[:7],
        "GAP (Nejdelší mezera)": sorted(range(1, 34), key=lambda x: (-curr_gap[x], x))[:7],
        "REK (GAP / rekord)": sorted(range(1, 34), key=lambda x: (-(curr_gap[x] / max_gap[x] if max_gap[x] > 0 else 0), x))[:7],
        "SP (Společné dvojice)": sorted(range(1, 34), key=lambda x: (-co_scores[x], x))[:7],
        "DOD (Dodatková čísla)": sorted(range(1, 34), key=lambda x: (-freq_dod[x], x))[:7],
        "TŘE (Regrese třetin)": [x for t in sorted(thirds_stats, key=lambda k: k["occ_15"]) for x in t["top_ema"][:3]][:7],
    }

    vote_counts = Counter()
    vote_points = Counter()
    vote_sources = defaultdict(list)
    for m_name, picks in votes_detail.items():
        for rank, num in enumerate(picks):
            vote_counts[num] += 1
            vote_points[num] += 7 - rank
            vote_sources[num].append(f"{m_name.split(' ')[0]} (#{rank + 1})")

    top_voted = sorted(range(1, 34), key=lambda x: (-vote_counts[x], -vote_points[x], x))

    def pick7(cands, fallback):
        res_l = []
        for c in cands + fallback:
            if 1 <= c <= 33 and c not in res_l:
                res_l.append(c)
            if len(res_l) == 7:
                break
        return sorted(res_l)

    hot_l = sorted(range(1, 34), key=lambda x: (-freq_all[x], x))
    cold_l = sorted(range(1, 34), key=lambda x: (-curr_gap[x], x))
    trans_l = sorted(range(1, 34), key=lambda x: (-trans_scores[x], x))
    ema30_l = sorted(range(1, 34), key=lambda x: (-ema30[x], x))
    ema100_l = sorted(range(1, 34), key=lambda x: (-ema100[x], x))
    ema300_l = sorted(range(1, 34), key=lambda x: (-ema300[x], x))
    co_l = sorted(range(1, 34), key=lambda x: (-co_scores[x], x))
    bayes_l = sorted(range(1, 34), key=lambda x: (-(0.5 * (freq_all[x] / N) + 0.5 * ema100[x]), x))

    low_p = sorted(range(1, 17), key=lambda x: -ema100[x])
    high_p = sorted(range(17, 34), key=lambda x: -ema100[x])
    t_by_cold = sorted(thirds_stats, key=lambda k: k["occ_15"])
    tc, tm, th = t_by_cold[0]["top_ema"], t_by_cold[1]["top_ema"], t_by_cold[2]["top_ema"]

    proposals = [
        ("M06", "Společné výskyty s minulým tahem", "7 čísel nejčastěji tažených společně s posl. tahem", pick7(co_l, hot_l)),
        ("R1", "Vážený konsenzus 10 metod", "Nejvyšší shoda napříč všemi 10 modely", pick7(top_voted, hot_l)),
        ("R2", "Historická elita (Čistě HOT)", "7 nejčastěji tažených čísel celé historie", pick7(hot_l, ema100_l)),
        ("R3", "Strukturální mix (3 HOT + 2 Přechod + 2 COLD)", "Vyvážený mix četnosti, přechodů a mezer", pick7(hot_l[:3] + trans_l[:3] + cold_l[:3], hot_l)),
        ("R4", "Inverzní regrese (Spící favorité)", "7 čísel s nejdelší aktuální mezerou (GAP)", pick7(cold_l, hot_l)),
        ("R5", "Bankovní jádro + přechody", "2 favorité konsenzu + 5 následníků po posl. tahu", pick7(top_voted[:2] + trans_l[:7], hot_l)),
        ("R6", "EMA kombinovaný profil", "Spojení EMA N=30, N=100 a N=300", pick7(ema30_l[:3] + ema100_l[:3] + ema300_l[:3], hot_l)),
        ("R7", "Krátkodobá EMA vlna (N=30)", "Aktuální forma posledních 30 losování", pick7(ema30_l, hot_l)),
        ("R8", "Střednědobá EMA (N=100) + Přechody", "4 čísla půlročního trendu + 3 přímé přechody", pick7(ema100_l[:4] + trans_l[:5], hot_l)),
        ("R9", "Vyvážené krytí (Nízká / Vysoká)", "4 čísla z 01–16 + 3 čísla z 17–33", pick7(low_p[:4] + high_p[:3], hot_l)),
        ("R10", "Pravděpodobnostní Bayes EMA", "Historie vyhlazená o momentum EMA 100", pick7(bayes_l, hot_l)),
        ("R11", "Křížový rozpis třetin", "Rovnoměrné pokrytí všech tří třetin osudí", pick7([tc[0], tm[0], th[0], tc[1], tm[1], th[1], tc[2]], hot_l)),
        ("R12", "Teplotní segmentový mix", "3 z podchlazené + 2 z neutrální + 2 z přehřáté třetiny", pick7(tc[:3] + tm[:2] + th[:2], hot_l)),
    ]

    test_start = max(60, N - 250)
    bt_hits = defaultdict(list)
    r_freq = {n: 0 for n in range(1, 34)}
    r_ema = {n: 7.0 / 33.0 for n in range(1, 34)}
    r_last = {n: -1 for n in range(1, 34)}
    r_trans = [[0] * 34 for _ in range(34)]

    for i in range(test_start):
        s = set(draws[i]["sorted"])
        for n in range(1, 34):
            v = 1.0 if n in s else 0.0
            if v:
                r_freq[n] += 1
                r_last[n] = i
            r_ema[n] = (2.0 / 101.0) * v + (99.0 / 101.0) * r_ema[n]
        if i > 0:
            for a in draws[i - 1]["sorted"]:
                for b in draws[i]["sorted"]:
                    r_trans[a][b] += 1

    rng = random.Random(42)
    for i in range(test_start, N):
        act = set(draws[i]["sorted"])
        hs = sorted(range(1, 34), key=lambda x: (-r_freq[x], x))
        cs = sorted(range(1, 34), key=lambda x: (-(i - 1 - r_last[x]), x))
        es = sorted(range(1, 34), key=lambda x: (-r_ema[x], x))
        prev = draws[i - 1]["sorted"]
        tsc = {b: sum(r_trans[a][b] for a in prev) for b in range(1, 34)}
        ts = sorted(range(1, 34), key=lambda x: (-tsc[x], x))

        bt_hits["T1 · Strukturovaná (EMA 100)"].append(len(act & set(es[:7])))
        bt_hits["T2 · Čistě HOT (historie)"].append(len(act & set(hs[:7])))
        bt_hits["T3 · Čistě COLD (nejdelší GAP)"].append(len(act & set(cs[:7])))
        bt_hits["T4 · Hybrid HOT + COLD (4+3)"].append(len(act & set(pick7(hs[:4] + cs[:4], hs))))
        rh = {n: idx for idx, n in enumerate(hs)}
        rc = {n: idx for idx, n in enumerate(cs)}
        rt = {n: idx for idx, n in enumerate(ts)}
        ks = sorted(range(1, 34), key=lambda n: rh[n] + rc[n] + rt[n])[:7]
        bt_hits["T5 · Kitchen Sink (HOT+COLD+Přechod)"].append(len(act & set(ks)))
        bt_hits["ETALON · Náhodný výběr (kontrola)"].append(len(act & set(rng.sample(range(1, 34), 7))))

        for n in range(1, 34):
            v = 1.0 if n in act else 0.0
            if v:
                r_freq[n] += 1
                r_last[n] = i
            r_ema[n] = (2.0 / 101.0) * v + (99.0 / 101.0) * r_ema[n]
        for a in prev:
            for b in act:
                r_trans[a][b] += 1

    rkh = {n: i for i, n in enumerate(hot_l)}
    rkc = {n: i for i, n in enumerate(cold_l)}
    rkt = {n: i for i, n in enumerate(trans_l)}
    ks_now = sorted(range(1, 34), key=lambda n: rkh[n] + rkc[n] + rkt[n])[:7]
    tournament_picks = [
        ("T1", "Strukturovaná (EMA 100)", "7 nejsilnějších čísel trendu EMA 100", sorted(ema100_l[:7])),
        ("T2", "Čistě HOT", "7 nejčastějších čísel celé historie", sorted(hot_l[:7])),
        ("T3", "Čistě COLD", "7 nejdéle nepadlých čísel (GAP)", sorted(cold_l[:7])),
        ("T4", "Hybrid HOT + COLD", "4 nejčastější + 3 nejdéle nepadlá čísla", pick7(hot_l[:4] + cold_l[:4], hot_l)),
        ("T5", "Kitchen Sink", "Součet pořadí: četnost + GAP + přechod", sorted(ks_now)),
    ]

    tot_c = comb(33, 7)
    prize_tiers = [
        ("1. pořadí (7 čísel)", 1 / tot_c, "100 000 Kč / měs. na 20 let (24 mil. Kč)", 24000000),
        ("2. pořadí (6 + dodatkové)", 7 / tot_c, "100 000 Kč / měs. na 1 rok (1,2 mil. Kč)", 1200000),
        ("3. pořadí (6 čísel)", 175 / tot_c, "10 000 Kč", 10000),
        ("4. pořadí (5 čísel)", 6825 / tot_c, "1 000 Kč", 1000),
        ("5. pořadí (4 čísla)", 91000 / tot_c, "100 Kč", 100),
        ("6. pořadí (3 čísla)", 523250 / tot_c, "25 Kč (vrácení vkladu)", 25),
    ]
    # Rozdělení podle dnů v týdnu (0=Pondělí, 3=Čtvrtek, 5=Sobota)
    day_names = {0: "Pondělí", 3: "Čtvrtek", 5: "Sobota"}
    day_groups = {0: [], 3: [], 5: []}
    for d in draws:
        try:
            wd = datetime.strptime(d["iso"], "%Y-%m-%d").weekday()
            if wd in day_groups:
                day_groups[wd].append(d)
        except Exception:
            pass

    sd_all = math.sqrt(N * (7.0 / 33.0) * (26.0 / 33.0))
    z_all = {n: (freq_all[n] - exp_freq) / sd_all for n in range(1, 34)}

    days_stats = {}
    all_deviations = []
    for n in range(1, 34):
        all_deviations.append(("Celá historie", n, freq_all[n], exp_freq, z_all[n]))

    for wd, d_label in day_names.items():
        sub = day_groups[wd]
        cnt_d = len(sub)
        f_d = Counter({n: 0 for n in range(1, 34)})
        for item in sub:
            for x in item["sorted"]:
                f_d[x] += 1
        exp_d = cnt_d * 7.0 / 33.0
        sd_d = math.sqrt(cnt_d * (7.0 / 33.0) * (26.0 / 33.0)) if cnt_d > 0 else 1.0
        z_d = {n: (f_d[n] - exp_d) / sd_d for n in range(1, 34)}
        mean_sum_d = sum(sum(x["sorted"]) for x in sub) / cnt_d if cnt_d > 0 else 0.0
        top_d = sorted(range(1, 34), key=lambda x: (-f_d[x], x))[:5]
        low_d = sorted(range(1, 34), key=lambda x: (f_d[x], x))[:5]
        days_stats[wd] = {
            "label": d_label, "count": cnt_d, "freq": f_d,
            "exp": exp_d, "z": z_d, "mean_sum": mean_sum_d,
            "top": top_d, "low": low_d,
        }
        for n in range(1, 34):
            all_deviations.append((d_label, n, f_d[n], exp_d, z_d[n]))

    top_deviations = sorted(all_deviations, key=lambda x: -abs(x[4]))[:15]

    return {
        "N": N, "first_date": draws[0]["datum"], "last_date": draws[-1]["datum"], "last_draw": draws[-1],
        "last_10": draws[-10:][::-1], "freq_all": freq_all, "freq_100": freq_100, "freq_30": freq_30,
        "exp_freq": exp_freq, "chi2_corr": chi2_corr, "curr_gap": curr_gap, "max_gap": max_gap,
        "last_date_num": last_date, "ema100": ema100, "mean_sum": mean_sum, "runs_s": runs_s,
        "exp_runs_s": exp_runs_s, "z_runs_s": z_runs_s, "p_runs_s": p_runs_s, "mean_ov": mean_ov,
        "theo_ov": theo_ov, "obs_ov": obs_ov, "draws_with_adj": draws_with_adj, "p_theo_adj": p_theo_adj,
        "thirds_stats": thirds_stats, "order_count": len(order_draws), "pos_matrix": pos_matrix,
        "dod_count": len(dod_draws), "freq_dod": freq_dod, "curr_dod_gap": curr_dod_gap,
        "dod_to_main": dod_to_main, "dod_opp": dod_opp, "votes_detail": votes_detail,
        "vote_counts": vote_counts, "vote_points": vote_points, "vote_sources": vote_sources,
        "top_voted": top_voted, "proposals": proposals, "bt_hits": bt_hits, "bt_count": N - test_start,
        "tournament_picks": tournament_picks, "prize_tiers": prize_tiers,
        "draws_compact": [[d["datum"], d["sorted"], d["dodatkove"]] for d in draws],
    }

def tag(name, content="", attrs=""):
    return f"<{name}{' ' + attrs if attrs else ''}>{content}</{name}>"

def fmt_balls(nums, cls="b-blue"):
    return " ".join(tag("span", f"{int(n):02d}", f'class="ball {cls}"') for n in nums)

def build_table(headers, rows_html):
    return tag("table", tag("thead", tag("tr", "".join(tag("th", h) for h in headers))) + tag("tbody", rows_html))

def build_html(res, source_name):
    gen_time = datetime.now().strftime("%d.%m.%Y %H:%M")
    ld = res["last_draw"]
    last_nums_str = ", ".join(f"{x:02d}" for x in ld["poradi"])
    last_dod_str = f" + dodatkové {ld['dodatkove']:02d}" if ld["dodatkove"] is not None else ""

    rows_last10 = "".join(
        tag("tr", tag("td", tag("strong", d["datum"]))
            + tag("td", fmt_balls(d["poradi"], "b-pair") + (" " + tag("span", f"+{d['dodatkove']:02d}", 'class="badge-dod"') if d["dodatkove"] is not None else ""))
            + tag("td", f"Σ = {sum(d['poradi'])}")
            + tag("td", f"{sum(1 for x in d['poradi'] if x % 2 == 1)}L / {7 - sum(1 for x in d['poradi'] if x % 2 == 1)}S"))
        for d in res["last_10"]
    )

    s_freq = sorted(range(1, 34), key=lambda x: (-res["freq_all"][x], x))
    rows_over = "".join(tag("tr", tag("td", fmt_balls([n], "b-triple")) + tag("td", f"{res['freq_all'][n]}x") + tag("td", f"{res['freq_all'][n] - res['exp_freq']:+.1f}", 'class="pos"')) for n in s_freq[:5])
    rows_under = "".join(tag("tr", tag("td", fmt_balls([n], "b-solo")) + tag("td", f"{res['freq_all'][n]}x") + tag("td", f"{res['freq_all'][n] - res['exp_freq']:+.1f}", 'class="neg"')) for n in s_freq[-5:][::-1])
    rows_gap_top = "".join(tag("tr", tag("td", fmt_balls([n], "b-pair")) + tag("td", tag("strong", f"{res['curr_gap'][n]} tahů")) + tag("td", f"{res['max_gap'][n]} tahů")) for n in sorted(range(1, 34), key=lambda x: (-res["curr_gap"][x], x))[:5])

    rows_thirds = ""
    for t in res["thirds_stats"]:
        st = tag("span", "podchlazená (regrese)", 'class="tag-up"') if t["occ_15"] < t["exp_15"] - 4.0 else (tag("span", "přehřátá (útlum)", 'class="tag-down"') if t["occ_15"] > t["exp_15"] + 4.0 else "v normě")
        rows_thirds += tag("tr", tag("td", tag("strong", t["label"])) + tag("td", f"{t['gap']} tahů") + tag("td", f"{t['occ_15']}x (oček. {t['exp_15']:.1f}x)") + tag("td", st) + tag("td", fmt_balls(t["top_ema"][:4], "b-pair")))

    rows_votes = "".join(
        tag("tr", tag("td", tag("strong", f"{rank}.")) + tag("td", fmt_balls([n], "b-triple" if rank <= 7 else "b-pair"))
            + tag("td", tag("strong", str(res["vote_counts"][n])) + f" / {len(res['votes_detail'])}")
            + tag("td", str(res["vote_points"][n])) + tag("td", f"{res['curr_gap'][n]} tahů")
            + tag("td", html.escape(" | ".join(res["vote_sources"][n])), 'class="small-txt"'))
        for rank, n in enumerate(res["top_voted"][:12], 1)
    )

    rows_proposals = ""
    for code, title, desc, nums7 in res["proposals"]:
        s7 = sum(nums7)
        odd7 = sum(1 for x in nums7 if x % 2 == 1)
        c_str = ", ".join(f"{x:02d}" for x in nums7)
        btn = f'<button type="button" class="copy-btn" onclick="copyCol(\'{c_str}\', this)">Kopírovat</button>'
        rows_proposals += tag("tr", tag("td", tag("strong", code)) + tag("td", tag("strong", html.escape(title)) + "<br>" + tag("span", html.escape(desc), 'class="small-txt"')) + tag("td", fmt_balls(nums7, "b-triple")) + tag("td", f"Σ={s7} · {odd7}L/{7 - odd7}S", 'class="small-txt"') + tag("td", btn))

    rows_bt = ""
    theo_bt = 49.0 / 33.0
    for idx, (m_name, hits) in enumerate(sorted(res["bt_hits"].items(), key=lambda x: -(sum(x[1]) / len(x[1]))), 1):
        tot = len(hits)
        avg_h = sum(hits) / tot
        diff_h = avg_h - theo_bt
        h3 = sum(1 for h in hits if h >= 3)
        h4 = sum(1 for h in hits if h >= 4)
        rows_bt += tag("tr", tag("td", tag("strong", f"{idx}.")) + tag("td", tag("strong", html.escape(m_name))) + tag("td", tag("strong", f"{avg_h:.4f}")) + tag("td", f"{diff_h:+.4f}", f'class="{"pos" if diff_h >= 0 else "neg"}"') + tag("td", f"{h3}x ({h3 / tot * 100:.1f} %)") + tag("td", f"{h4}x ({h4 / tot * 100:.2f} %)"))

    rows_tpicks = ""
    for code, title, desc, nums7 in res["tournament_picks"]:
        s7 = sum(nums7)
        odd7 = sum(1 for x in nums7 if x % 2 == 1)
        c_str = ", ".join(f"{x:02d}" for x in nums7)
        btn = f'<button type="button" class="copy-btn" onclick="copyCol(\'{c_str}\', this)">Kopírovat</button>'
        rows_tpicks += tag("tr", tag("td", tag("strong", code)) + tag("td", tag("strong", html.escape(title)) + "<br>" + tag("span", html.escape(desc), 'class="small-txt"')) + tag("td", fmt_balls(nums7, "b-pair")) + tag("td", f"Σ={s7} · {odd7}L/{7 - odd7}S", 'class="small-txt"') + tag("td", btn))

    exp_pos = res["order_count"] / 33.0
    sd_pos = math.sqrt(res["order_count"] * (1.0 / 33.0) * (32.0 / 33.0)) if res["order_count"] > 0 else 1.0
    rows_pos = ""
    for n in range(1, 34):
        cells = tag("td", tag("strong", f"{n:02d}"))
        for p_i in range(7):
            cnt = res["pos_matrix"][n][p_i]
            z = (cnt - exp_pos) / sd_pos
            cells += tag("td", f"{cnt}x ({z:+.1f})", 'class="cell-hot"' if abs(z) >= 2.0 else "")
        rows_pos += tag("tr", cells)

    dod_exp = res["dod_count"] / 33.0
    rows_dod_top = "".join(tag("tr", tag("td", fmt_balls([n], "b-solo")) + tag("td", f"{res['freq_dod'][n]}x") + tag("td", f"{res['freq_dod'][n] - dod_exp:+.1f}") + tag("td", f"{res['curr_dod_gap'][n]} tahů")) for n in sorted(range(1, 34), key=lambda x: (-res["freq_dod"][x], x))[:8])
    rows_dod_gap = "".join(tag("tr", tag("td", fmt_balls([n], "b-extra")) + tag("td", tag("strong", f"{res['curr_dod_gap'][n]} tahů")) + tag("td", f"{res['freq_dod'][n]}x")) for n in sorted(range(1, 34), key=lambda x: (-res["curr_dod_gap"][x], x))[:8])

    rows_prizes = ""
    ev_sum_25 = 0.0
    for label, prob, prize_txt, win_kc in res["prize_tiers"]:
        ev_sum_25 += prob * win_kc
        odds = f"1 : {1.0 / prob:,.0f}".replace(",", " ")
        rows_prizes += tag("tr", tag("td", tag("strong", label)) + tag("td", f"{prob * 100:.6f} %") + tag("td", odds) + tag("td", prize_txt))
    ev_net_25 = ev_sum_25 - 25.0
    rtp_pct = (ev_sum_25 / 25.0) * 100.0

    rows_all33 = ""
    for n in range(1, 34):
        diff = res["freq_all"][n] - res["exp_freq"]
        rows_all33 += tag("tr", tag("td", tag("strong", f"{n:02d}")) + tag("td", f"{res['freq_all'][n]}x " + tag("span", f"({diff:+.1f})", f'class="{"pos" if diff > 0 else "neg"}"')) + tag("td", f"{res['freq_100'][n]}x") + tag("td", f"{res['freq_30'][n]}x") + tag("td", f"{res['freq_dod'][n]}x") + tag("td", tag("strong", str(res["curr_gap"][n]))) + tag("td", str(res["max_gap"][n])) + tag("td", f"{res['ema100'][n] * 100:.2f} %") + tag("td", res["last_date_num"][n], 'class="small-txt"'), 'class="row-hot"' if res["curr_gap"][n] >= 12 else "")

    css = """
    :root { --bg: #0f172a; --card: #1e293b; --subcard: #0f172a; --text: #f8fafc; --muted: #94a3b8; --border: #334155; --accent: #38bdf8; --triple: #2563eb; --pair: #0d9488; --solo: #d97706; --extra: #7c3aed; }
    * { box-sizing: border-box; }
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 0; line-height: 1.55; }
    header { background: linear-gradient(135deg, #020617 0%, #1e3a8a 100%); color: #fff; padding: 28px 20px; border-bottom: 3px solid var(--accent); }
    .container { max-width: 1220px; margin: 0 auto; padding: 0 20px; }
    .badge-top { display: inline-block; background: rgba(56,189,248,0.18); color: #7dd3fc; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; }
    h1 { margin: 8px 0 6px; font-size: 28px; }
    .subtitle { color: #cbd5e1; font-size: 14px; }
    nav.toc { background: #020617; border-bottom: 1px solid var(--border); padding: 12px 0; position: sticky; top: 0; z-index: 50; }
    .toc-links { display: flex; flex-wrap: wrap; gap: 7px; font-size: 12.5px; }
    .toc-links a { text-decoration: none; color: #e2e8f0; background: #1e293b; padding: 5px 10px; border-radius: 6px; font-weight: 500; border: 1px solid var(--border); }
    .toc-links a:hover { background: #0284c7; color: #fff; border-color: #38bdf8; }
    section.card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 22px; margin: 22px 0; }
    h2 { margin-top: 0; font-size: 19px; border-bottom: 1px solid var(--border); padding-bottom: 10px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
    .sec-badge { font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px; background: rgba(56,189,248,0.15); color: #7dd3fc; border: 1px solid rgba(56,189,248,0.3); }
    .sec-ok { background: rgba(34,197,94,0.15); color: #86efac; border-color: rgba(34,197,94,0.3); }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; }
    .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }
    .subcard { border: 1px solid var(--border); border-radius: 10px; padding: 14px; background: var(--subcard); }
    .subcard h3 { margin: 0 0 10px; font-size: 15px; color: #e2e8f0; }
    .ball { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; border-radius: 50%; font-weight: 700; font-size: 13px; color: #fff; margin: 2px; }
    .b-triple { background: var(--triple); }
    .b-pair { background: var(--pair); }
    .b-solo { background: var(--solo); }
    .b-extra { background: var(--extra); }
    .b-blue { background: #334155; }
    .badge-dod { display: inline-block; background: rgba(245,158,11,0.2); color: #fcd34d; border: 1px solid rgba(245,158,11,0.4); font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 999px; margin-left: 6px; }
    table { width: 100%; border-collapse: collapse; font-size: 13.5px; margin-top: 8px; }
    th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
    th { background: #0f172a; font-weight: 600; color: #94a3b8; font-size: 12px; text-transform: uppercase; }
    .row-hot { background: rgba(245,158,11,0.08); }
    .cell-hot { background: rgba(56,189,248,0.18); font-weight: 700; color: #7dd3fc; }
    .pos { color: #4ade80; font-weight: 600; }
    .neg { color: #f87171; font-weight: 600; }
    .small-txt { font-size: 12px; color: var(--muted); }
    .tag-up { background: rgba(34,197,94,0.2); color: #86efac; padding: 2px 8px; border-radius: 6px; font-size: 12px; font-weight: 600; }
    .tag-down { background: rgba(239,68,68,0.2); color: #fca5a5; padding: 2px 8px; border-radius: 6px; font-size: 12px; font-weight: 600; }
    .tickets-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 8px; margin-top: 12px; }
    .ticket-chip { background: var(--subcard); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 13px; }
    .controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 10px 0; }
    input, button { padding: 7px 12px; border: 1px solid var(--border); border-radius: 6px; font-size: 13.5px; background: #0f172a; color: #fff; }
    button { background: #0284c7; border: none; font-weight: 600; cursor: pointer; }
    .copy-btn { padding: 4px 10px; font-size: 12px; background: #334155; }
    .note-box { background: rgba(15,23,42,0.8); border-left: 4px solid var(--accent); padding: 12px 16px; border-radius: 6px; font-size: 13px; color: #cbd5e1; margin-top: 14px; }
    """

    embedded_json = json.dumps(res["draws_compact"], ensure_ascii=False)
    js = f"""
    const DRAWS_DATA = {embedded_json};
    function copyCol(txt, btn) {{
      navigator.clipboard.writeText(txt);
      const old = btn.textContent;
      btn.textContent = 'Zkopírováno!';
      btn.style.background = '#16a34a';
      setTimeout(() => {{ btn.textContent = old; btn.style.background = ''; }}, 1400);
    }}
    function parseNums(str) {{
      return [...new Set(str.split(/[\\s,;]+/).map(x => parseInt(x, 10)).filter(x => x >= 1 && x <= 33))];
    }}
    function generateTickets() {{
      const count = parseInt(document.getElementById('genCount').value, 10) || 6;
      const max31 = parseInt(document.getElementById('max31').value, 10) || 6;
      const sumMin = parseInt(document.getElementById('sumMin').value, 10) || 95;
      const sumMax = parseInt(document.getElementById('sumMax').value, 10) || 145;
      const must = parseNums(document.getElementById('mustNums').value);
      const out = document.getElementById('genOutput');
      out.innerHTML = '';
      let found = 0, attempts = 0;
      while (found < count && attempts < 25000) {{
        attempts++;
        const set = new Set(must);
        while (set.size < 7) set.add(Math.floor(Math.random() * 33) + 1);
        const arr = [...set].sort((a, b) => a - b);
        const s = arr.reduce((a, b) => a + b, 0);
        const c31 = arr.filter(x => x <= 31).length;
        if (s >= sumMin && s <= sumMax && c31 <= max31) {{
          found++;
          const odd = arr.filter(x => x % 2 === 1).length;
          out.innerHTML += '<div class="ticket-chip">Sloupec #' + found + ': <strong>' + arr.map(x => String(x).padStart(2,'0')).join(' ') + '</strong> <span>(Σ=' + s + ', ' +           out.innerHTML += '<div class="ticket-chip">Sloupec #' + found + ': <strong>' + arr.map(x => String(x).padStart(2,'0')).join(' ') + '</strong> <span>(Σ=' + s + ', ' + odd + 'L/' + (7-odd) + 'S)</span></div>';
        }}
      }}
      if (found === 0) out.innerHTML = 'Nepodařilo se najít kombinaci splňující zadané filtry.';
    }}
    function checkCustomCombo() {{
      const nums = parseNums(document.getElementById('checkNums').value);
      const resDiv = document.getElementById('checkResult');
      if (nums.length < 3 || nums.length > 7) {{
        resDiv.innerHTML = 'Zadejte prosím 3 až 7 platných čísel (1–33).';
        return;
      }}
      let exactHits = 0, hitDates = [];
      let dist = {{0:0, 1:0, 2:0, 3:0, 4:0, 5:0, 6:0, 7:0}};
      for (const d of DRAWS_DATA) {{
        const drawSet = new Set(d[1]);
        let m = 0;
        for (const x of nums) if (drawSet.has(x)) m++;
        dist[m]++;
        if (m === nums.length) {{ exactHits++; hitDates.push(d[0]); }}
      }}
      resDiv.innerHTML = '<strong>Kombinace [' + nums.map(x=>String(x).padStart(2,'0')).join(', ') + ']</strong> padla celá v historii <strong>' + exactHits + 'x</strong> z ' + DRAWS_DATA.length + ' tahů.<br><span class="small-txt">Rozdělení shod: 0: ' + dist[0] + 'x | 1: ' + dist[1] + 'x | 2: ' + dist[2] + 'x | 3: ' + dist[3] + 'x | 4: ' + dist[4] + 'x | 5: ' + dist[5] + 'x | 6: ' + dist[6] + 'x | 7: ' + dist[7] + 'x</span>' + (hitDates.length ? '<br><span class="small-txt">Výskyty: ' + hitDates.join(', ') + '</span>' : '');
    }}
    """


    nav_links = "".join(f'<a href="#k{i}">{lbl}</a>' for i, lbl in [(1, "1. Posledních 10 tahů"), (2, "2. Chí-kvadrát 1–33"), (3, "3. Nezávislost & Delty"), (4, "4. Třetiny osudí"), (5, "5. Konsenzus 10 metod"), (6, "6. Návrhy sloupců (M06, R1–R12)"), (7, "7. Turnaj strategií (T1–T5)"), (8, "8. Poziční analýza (1.–7.)"), (9, "9. Dodatkové číslo"), (10, "10. Výhry & EV"), (11, "11. Generátor & Ověření"), (12, "12. Tabulka 1–33")])

    k1 = tag("section", tag("h2", "1. Kontrola posledních 10 slosování (pořadí tažení) " + tag("span", "7 z 33 + dodatkové", 'class="sec-badge"')) + build_table(["Datum", "Tažená čísla v pořadí z osudí (+ dodatkové)", "Součet", "Parita"], rows_last10), 'class="card" id="k1"')
    k2 = tag("section", tag("h2", "2. Chí-kvadrát test rovnoměrnosti osudí (1–33) " + tag("span", f"χ² = {res['chi2_corr']:.2f} · df = 32", 'class="sec-badge sec-ok"')) + tag("p", f"Očekávaný počet tažení každého čísla při {res['N']} tazích: " + tag("strong", f"{res['exp_freq']:.1f}x") + " (pravděpodobnost 7/33 = 21,21 %).") + tag("div", tag("div", tag("h3", "Nejvíc nadprůměrná") + build_table(["Číslo", "Taženo", "Odchylka"], rows_over), 'class="subcard"') + tag("div", tag("h3", "Nejvíc podprůměrná") + build_table(["Číslo", "Taženo", "Odchylka"], rows_under), 'class="subcard"') + tag("div", tag("h3", "Nejdéle netažená (GAP)") + build_table(["Číslo", "Akt. GAP", "Max. GAP"], rows_gap_top), 'class="subcard"'), 'class="grid-3"'), 'class="card" id="k2"')
    k3 = tag("section", tag("h2", "3. Nezávislost tahů, sousední čísla a rozestupy (Delty) " + tag("span", f"Runs p = {res['p_runs_s']:.4f}", 'class="sec-badge sec-ok"')) + tag("div", tag("div", tag("h3", "Součty sedmic a Runs test") + tag("p", f"Průměrný součet: <strong>{res['mean_sum']:.2f}</strong> (teorie <strong>119,0</strong>). Série: {res['runs_s']} (oček. {res['exp_runs_s']:.1f}) · p = {res['p_runs_s']:.4f}."), 'class="subcard"') + tag("div", tag("h3", "Překryv sousedních tahů") + tag("p", f"Průměrná shoda s předchozím tahem: <strong>{res['mean_ov']:.3f}</strong> (teorie <strong>{res['theo_ov']:.3f}</strong>)."), 'class="subcard"') + tag("div", tag("h3", "Sousedící čísla a Delta") + tag("p", f"Tahů s sousední dvojicí: <strong>{res['draws_with_adj']}/{res['N']} ({res['draws_with_adj']/res['N']*100:.1f} %)</strong> · teorie: <strong>{res['p_theo_adj']*100:.1f} %</strong>. Teor. delta: <strong>4,25</strong>."), 'class="subcard"'), 'class="grid-3"'), 'class="card" id="k3"')
    k4 = tag("section", tag("h2", "4. Segmentová analýza (Třetiny osudí 1–33) " + tag("span", "3 bloky × 11 čísel", 'class="sec-badge"')) + build_table(["Třetina", "Mezera bloku", "Výskyt (posl. 15 tahů)", "Regresní stav", "Nejaktivnější čísla (EMA 100)"], rows_thirds), 'class="card" id="k4"')
    k5 = tag("section", tag("h2", "5. Křížový konsenzus 10 analytických metod " + tag("span", "Hlasování pro příští sloupec", 'class="sec-badge"')) + build_table(["Pořadí", "Číslo", "Hlasy", "Body", "Akt. GAP", "Které metody číslo vybraly"], rows_votes), 'class="card" id="k5"')
    k6 = tag("section", tag("h2", "6. Návrhy sloupců pro Extra Rentu (M06 a R1–R12 · 7 čísel) " + tag("span", "13 variant po 7 číslech", 'class="sec-badge"')) + build_table(["Kód", "Strategie a metodika", "Navržený sloupec (7 čísel)", "Parametry", "Akce"], rows_proposals), 'class="card" id="k6"')
    k7 = tag("section", tag("h2", f"7. Walk-forward turnaj strategií (T1–T5 · test na {res['bt_count']} tazích) " + tag("span", "Teorie: 1,4848 trefy / tah", 'class="sec-badge"')) + build_table(["#", "Strategie", "Průměr tref", "Vs. teorie", "3+ trefy", "4+ trefy"], rows_bt) + tag("h3", "Konkrétní 7číselné výběry T1–T5 pro příští losování", 'style="margin-top:18px;"') + build_table(["Kód", "Strategie", "Sloupec (7 čísel)", "Parametry", "Akce"], rows_tpicks), 'class="card" id="k7"')
    k8 = tag("section", tag("h2", "8. Poziční analýza (1. až 7. tažený míček z osudí) " + tag("span", f"Od 28.02.2022 ({res['order_count']} tahů)", 'class="sec-badge"')) + tag("p", f"Počítáno výhradně z tahů od 28.02.2022 (reálné pořadí losování). Očekávaný výskyt na pozici: <strong>{exp_pos:.2f}x</strong>.", 'class="small-txt"') + tag("div", build_table(["Číslo", "1. míček", "2. míček", "3. míček", "4. míček", "5. míček", "6. míček", "7. míček"], rows_pos), 'style="overflow-x:auto;"'), 'class="card" id="k8"')
    k9 = tag("section", tag("h2", "9. Analýza dodatkového čísla Extra Renty " + tag("span", f"Od 23.10.2025 ({res['dod_count']} tahů)", 'class="sec-badge"')) + tag("p", f"Očekávaný výskyt: <strong>{dod_exp:.2f}x</strong>. Přechod dodatkového čísla do hlavní sedmičky v příštím tahu: <strong>{res['dod_to_main']}/{res['dod_opp']}</strong> ({(res['dod_to_main']/res['dod_opp']*100 if res['dod_opp'] else 0):.1f} %, teorie 21,2 %).") + tag("div", tag("div", tag("h3", "Nejčastější dodatková čísla") + build_table(["Číslo", "Počet", "Odchylka", "Akt. GAP"], rows_dod_top), 'class="subcard"') + tag("div", tag("h3", "Nejdelší mezery (dodatkové)") + build_table(["Číslo", "Mezera", "Celkem"], rows_dod_gap), 'class="subcard"'), 'class="grid-2"'), 'class="card" id="k9"')
    k10 = tag("section", tag("h2", "10. Výherní tabulka, pravděpodobnosti a EV " + tag("span", f"RTP: {rtp_pct:.2f} %", 'class="sec-badge"')) + build_table(["Výherní pořadí", "Pravděpodobnost", "Šance", "Výhra (sázka 25 Kč)"], rows_prizes) + tag("div", f"<strong>Očekávaná hodnota (EV) sloupce za 25 Kč:</strong> Hrubá výhra <strong>{ev_sum_25:.2f} Kč</strong>, čistá EV <strong>{ev_net_25:+.2f} Kč</strong> (návratnost {rtp_pct:.2f} %).", 'class="note-box"'), 'class="card" id="k10"')
    k11 = tag("section", tag("h2", "11. Interaktivní generátor sloupců a ověření vlastních čísel " + tag("span", "7 z 33", 'class="sec-badge"')) + tag("div", tag("h3", "Generátor 7číselných sloupců Extra Renty") + tag("div", 'Sloupců: <input type="number" id="genCount" value="6" min="1" max="30" style="width:70px"> Max. ≤31: <input type="number" id="max31" value="6" min="4" max="7" style="width:65px"> Součet od: <input type="number" id="sumMin" value="95" style="width:75px"> do: <input type="number" id="sumMax" value="145" style="width:75px"> Povinná: <input type="text" id="mustNums" placeholder="např. 12, 25" style="width:130px"> <button type="button" onclick="generateTickets()">Vygenerovat</button>', 'class="controls"') + tag("div", "", 'id="genOutput" class="tickets-grid"'), 'class="subcard"') + tag("div", tag("h3", f"Ověření vlastní kombinace proti historii ({res['N']} tahů)") + tag("div", '<input type="text" id="checkNums" placeholder="Zadejte 3 až 7 čísel (1–33)" style="width:320px"> <button type="button" onclick="checkCustomCombo()">Ověřit v historii</button>', 'class="controls"') + tag("div", "", 'id="checkResult" style="margin-top:8px; font-size:14px;"'), 'class="subcard" style="margin-top:16px;"'), 'class="card" id="k11"')
    k12 = tag("section", tag("h2", "12. Kompletní přehled všech čísel osudí (1–33) " + tag("span", "Četnosti + Dodatkové + GAP + EMA", 'class="sec-badge"')) + build_table(["Číslo", "Celkem", "Posl. 100", "Posl. 30", "Dodatkové", "Akt. GAP", "Max. GAP", "EMA 100", "Naposledy taženo"], rows_all33), 'class="card" id="k12"')

    header_html = tag("header", tag("div", tag("span", "EXTRA RENTA · STATISTICKÝ REPORT (7 Z 33)", 'class="badge-top"') + tag("h1", "Statistická analýza tahů Extra Renty") + tag("div", f"Vygenerováno {gen_time} · Zdroj: {html.escape(source_name)} · <strong>{res['N']}</strong> slosování ({res['first_date']} – {res['last_date']})<br>Poslední tah (<strong>{ld['datum']}</strong>): <strong>{last_nums_str}</strong>{last_dod_str}", 'class="subtitle"'), 'class="container"'))
    nav_html = tag("nav", tag("div", nav_links, 'class="container toc-links"'), 'class="toc"')
    main_html = tag("main", k1 + k2 + k3 + k4 + k5 + k6 + k7 + k8 + k9 + k10 + k11 + k12, 'class="container"')
    head_html = tag("head", '<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">' + tag("title", "Extra Renta — statistická analýza tahů (7 z 33)") + tag("style", css))
    full_doc = "<!DOCTYPE html>\n" + tag("html", head_html + tag("body", header_html + nav_html + main_html + tag("script", js)), 'lang="cs"')

    base_dir = os.path.dirname(os.path.abspath(__file__))
    out_path = os.path.join(base_dir, OUTPUT_HTML)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(full_doc)
    print(f"Hotovo! HTML report vygenerován: {out_path}")
    webbrowser.open(f"file:///{out_path}")

if __name__ == "__main__":
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        print("Hledám datový soubor Extra Renty ve složce...")
        draws, src_name = find_and_load_data(base_dir)
        print(f"Načteno {len(draws)} tahů ze souboru {src_name}. Počítám analýzy...")
        analytics = compute_analytics(draws)
        build_html(analytics, src_name)
    except Exception as e:
        print(f"CHYBA: {e}")
        input("\nStiskněte Enter pro ukončení...")

