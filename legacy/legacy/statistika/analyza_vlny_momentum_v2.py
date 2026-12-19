import json, os, traceback, webbrowser
from datetime import datetime

def nacti_tahy(cesta):
    with open(cesta, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict):
        raw = data.get("draws") or data.get("recent_draws") or []
        dates_arr = data.get("dates") or []
        times_arr = data.get("times") or []
    else:
        raw = data
        dates_arr = []
        times_arr = []

    tahy = []
    for idx, item in enumerate(raw):
        if isinstance(item, dict):
            nums = item.get("numbers") or item.get("cisla") or []
            seq = item.get("seq", idx)
            cas = str(item.get("time", "")).lower()
            datum = str(item.get("date", "")) + " (" + cas + ")"
        elif isinstance(item, list):
            nums = [int(x) for x in item if isinstance(x, (int, float))]
            seq = idx
            cas = str(times_arr[idx]).lower() if idx < len(times_arr) else ("odpoledne" if idx % 2 == 0 else "vecer")
            d_str = str(dates_arr[idx]) if idx < len(dates_arr) else f"Tah #{idx + 1}"
            datum = f"{d_str} ({cas})"
        else:
            continue
        if len(nums) == 6:
            tahy.append({"seq": seq, "numbers": nums, "datum": datum.strip(), "time": cas})

    if tahy and isinstance(tahy[0]["seq"], int) and tahy[0]["seq"] != tahy[-1]["seq"]:
        tahy.sort(key=lambda x: x["seq"])
    return tahy

def spocitej_rezim(tahy_sub, nazev):
    posledni = tahy_sub[-1]
    posl_cisla = posledni["numbers"]
    posl_datum = posledni["datum"]
    n_tot = len(tahy_sub)

    alpha = 2.0 / 151.0
    ema150 = {c: 6.0 / 49.0 for c in range(1, 50)}
    prechody = {a: {b: 0 for b in range(1, 50)} for a in range(1, 50)}
    souvyskyt = {a: {b: 0 for b in range(1, 50)} for a in range(1, 50)}
    gapy_hist = {c: [] for c in range(1, 50)}
    posl_idx = {c: None for c in range(1, 50)}

    for idx, t in enumerate(tahy_sub):
        nums = set(t["numbers"])
        for c in range(1, 50):
            ema150[c] = alpha * (1.0 if c in nums else 0.0) + (1.0 - alpha) * ema150[c]
            if c in nums:
                if posl_idx[c] is not None:
                    gapy_hist[c].append(idx - posl_idx[c] - 1)
                posl_idx[c] = idx
        for a in nums:
            for b in nums:
                if a != b:
                    souvyskyt[a][b] += 1
        if idx > 0:
            for a in tahy_sub[idx - 1]["numbers"]:
                for b in nums:
                    prechody[a][b] += 1

    w20, w50, w100, w500 = tahy_sub[-20:], tahy_sub[-50:], tahy_sub[-100:], tahy_sub[-500:]
    vysledky = []
    for c in range(1, 50):
        c20 = sum(1 for t in w20 if c in t["numbers"])
        c50 = sum(1 for t in w50 if c in t["numbers"])
        c100 = sum(1 for t in w100 if c in t["numbers"])
        c500 = sum(1 for t in w500 if c in t["numbers"])
        c_all = sum(1 for t in tahy_sub if c in t["numbers"])

        gap = (n_tot - 1 - posl_idx[c]) if posl_idx[c] is not None else n_tot
        gh = gapy_hist[c]
        avg_gap = round(sum(gh) / len(gh), 2) if gh else 7.17
        max_gap = max(gh) if gh else gap
        dosazeno = sum(1 for g in gh if g >= gap)
        padlo_hned = sum(1 for g in gh if g == gap)
        hazard_pct = round(((padlo_hned + 1.0) / (dosazeno + 8.17)) * 100.0, 2)
        gap_ratio = round(gap / max(0.1, avg_gap), 2)

        mom = round(((c20 / max(1, len(w20))) - (c500 / max(1, len(w500)))) * 100.0, 2)
        ema_pct = round(ema150[c] * 100.0, 2)
        mkv_hits = sum(prechody[a][c] for a in posl_cisla)
        cooc_hits = sum(souvyskyt[a][c] for a in posl_cisla)

        if c100 >= 15 and c20 >= 3 and gap <= 4:
            rezim, barva = "ROZJETA VLNA", "#3fb950"
        elif (c100 >= 13 or ema_pct >= 13.0 or c500 >= 68) and c20 >= 2 and 3 <= gap <= 9:
            rezim, barva = "ZDRAVY NAVRAT", "#58a6ff"
        elif c20 == 0 and gap >= 18:
            rezim, barva = "ZMRZLE (vyradit z D/T)", "#f85149"
        elif mom < -3.0 or gap >= 12:
            rezim, barva = "UTLUM (brzdi)", "#d29922"
        else:
            rezim, barva = "NEUTRALNI", "#8b949e"

        gap_bonus = 2.0 if (0.5 <= gap_ratio <= 1.4) else (-1.5 if gap_ratio > 2.5 else 0.0)
        skore_vlna = ema_pct * 2.1 + mom * 0.40 + (mkv_hits / max(1, n_tot)) * 170.0 + hazard_pct * 0.25 + gap_bonus
        if "ZMRZLE" in rezim:
            skore_vlna -= 7.5
        elif "UTLUM" in rezim:
            skore_vlna -= 2.5

        # Srovnavaci skore ve stylu maxa_report (Krizovy prunik + Markov + Souvyskyt + Regrese mezer)
        rep_score = (
            (c_all / max(1, n_tot)) * 120.0
            + (c100 / max(1, len(w100))) * 80.0
            + (mkv_hits / max(1, n_tot)) * 220.0
            + (cooc_hits / max(1, n_tot)) * 160.0
            + min(gap, 35) * 0.45
            + ema_pct * 0.9
        )

        vysledky.append({
            "c": c, "c20": c20, "c50": c50, "c100": c100, "c500": c500,
            "gap": gap, "avg_gap": avg_gap, "max_gap": max_gap, "gap_ratio": gap_ratio,
            "hazard": hazard_pct, "mom": mom, "ema": ema_pct,
            "rezim": rezim, "barva": barva,
            "skore": round(skore_vlna, 2),
            "rep_score": round(rep_score, 2),
            "hlasy": 0, "rank_vlna": 0, "rank_rep": 0
        })

    # Vypocet hlasu z 8 dilcich strategii (obdoba Krizoveho pruniku v maxa_report)
    metriky = [
        lambda x: x["ema"],
        lambda x: x["c50"],
        lambda x: x["c100"],
        lambda x: x["c500"],
        lambda x: x["mom"],
        lambda x: x["hazard"],
        lambda x: x["rep_score"],
        lambda x: x["gap"]
    ]
    for fn in metriky:
        top8 = sorted(vysledky, key=fn, reverse=True)[:8]
        for item in top8:
            item["hlasy"] += 1

    # Poradi v Report modelu (Krizovy prunik + prechody + gapy)
    by_rep = sorted(vysledky, key=lambda x: (x["hlasy"], x["rep_score"]), reverse=True)
    for idx, item in enumerate(by_rep):
        item["rank_rep"] = idx + 1

    # Poradi v Modelu Vlna & Momentum
    by_vlna = sorted(vysledky, key=lambda x: x["skore"], reverse=True)
    for idx, item in enumerate(by_vlna):
        item["rank_vlna"] = idx + 1

    # Sestavy pro oba modely a jejich prunik
    aktivni_vlna = [x for x in by_vlna if "ZMRZLE" not in x["rezim"]]
    vlna_sola = [x["c"] for x in aktivni_vlna[:4]]
    vlna_troj = sorted([x["c"] for x in aktivni_vlna[:3]])
    vlna_dvoj = sorted([x["c"] for x in aktivni_vlna[4:6]])

    rep_sola = [x["c"] for x in by_rep[:4]]
    rep_troj = sorted([x["c"] for x in by_rep[:3]])
    rep_dvoj = sorted([x["c"] for x in by_rep[3:5]])

    # Kompromisni spojeni (Kotvy z EMA/Vlny + Prunik s Reportem bez zmrzlych cisel)
    by_combo = sorted(aktivni_vlna, key=lambda x: (x["skore"] + x["rep_score"] * 0.65 + x["hlasy"] * 2.2), reverse=True)
    combo_sola = [x["c"] for x in by_combo[:4]]
    combo_troj = sorted([x["c"] for x in by_combo[:3]])
    combo_dvoj = sorted([x["c"] for x in by_combo[4:6]])

    shoda_top10 = sorted(list(set([x["c"] for x in by_vlna[:10]]) & set([x["c"] for x in by_rep[:10]])))

    return {
        "nazev": nazev,
        "pocet": n_tot,
        "posl_datum": posl_datum,
        "posl_cisla": ", ".join(f"{n:02d}" for n in posl_cisla),
        "vlna_trojice": ", ".join(f"{n:02d}" for n in vlna_troj),
        "vlna_dvojice": ", ".join(f"{n:02d}" for n in vlna_dvoj),
        "vlna_sola": ", ".join(f"{n:02d}" for n in vlna_sola),
        "rep_trojice": ", ".join(f"{n:02d}" for n in rep_troj),
        "rep_dvojice": ", ".join(f"{n:02d}" for n in rep_dvoj),
        "rep_sola": ", ".join(f"{n:02d}" for n in rep_sola),
        "combo_trojice": ", ".join(f"{n:02d}" for n in combo_troj),
        "combo_dvojice": ", ".join(f"{n:02d}" for n in combo_dvoj),
        "combo_sola": ", ".join(f"{n:02d}" for n in combo_sola),
        "shoda_top10": ", ".join(f"{n:02d}" for n in shoda_top10) if shoda_top10 else "zadna v TOP 10",
        "rows": by_vlna
    }

try:
    slozka = os.path.dirname(os.path.abspath(__file__))
    f_full = os.path.join(slozka, "maxa_full_chronological.json")
    f_recent = os.path.join(slozka, "maxa_recent.json")

    if os.path.exists(f_full):
        tahy_all = nacti_tahy(f_full)
    elif os.path.exists(f_recent):
        tahy_all = nacti_tahy(f_recent)
    else:
        print("CHYBA: Nenalezen maxa_full_chronological.json ani maxa_recent.json.")
        input("Stiskni ENTER...")
        raise SystemExit(1)

    tahy_odp = [t for t in tahy_all if "odpo" in t["time"] or "14" in t["time"]]
    tahy_vec = [t for t in tahy_all if "vec" in t["time"] or "18" in t["time"]]
    if len(tahy_odp) < 50:
        tahy_odp = tahy_all[0::2]
    if len(tahy_vec) < 50:
        tahy_vec = tahy_all[1::2]

    balicek = {
        "all": spocitej_rezim(tahy_all, "Vsechny tahy (kombinovane)"),
        "odp": spocitej_rezim(tahy_odp, "Pouze ODPOLEDNI retezec (14:10)"),
        "vec": spocitej_rezim(tahy_vec, "Pouze VECERNI retezec (18:10)")
    }

    now_str = datetime.now().strftime("%d.%m.%Y %H:%M")
    p_all = str(balicek["all"]["pocet"])
    p_odp = str(balicek["odp"]["pocet"])
    p_vec = str(balicek["vec"]["pocet"])

    html_lines = [
        "<!doctype html><html><head><meta charset='utf-8'><title>Vlna, Momentum & Srovnani s Maxa Reportem</title>",
        "<style>body{background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif;padding:24px;max-width:1280px;margin:auto;}",
        ".card{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:18px;margin-bottom:20px;}",
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:14px;margin-top:12px;}",
        ".box{background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:14px;line-height:1.6;font-size:14px;}",
        "table{width:100%;border-collapse:collapse;font-size:13px;}th,td{padding:8px 8px;border-bottom:1px solid #21262d;text-align:left;}",
        "th{color:#58a6ff;cursor:pointer;user-select:none;}th:hover{text-decoration:underline;}",
        ".btns{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px;}",
        ".btn{background:#21262d;color:#e6edf3;border:1px solid #30363d;padding:8px 14px;border-radius:6px;cursor:pointer;font-weight:600;}",
        ".btn.active{background:#1f6feb;border-color:#58a6ff;color:#fff;}",
        ".badge{display:inline-block;padding:2px 7px;border-radius:12px;font-size:11.5px;font-weight:600;}</style></head><body>",
        "<div class='card'><h2>Srovnani: Ziva Vlna & Momentum (500) vs. Maxa Report (Krizovy prunik)</h2>",
        "<div class='btns'>",
        "<button id='b-all' data-k='all' class='btn active' onclick='prepni(this.dataset.k)'>Vsechny tahy (" + p_all + ")</button>",
        "<button id='b-odp' data-k='odp' class='btn' onclick='prepni(this.dataset.k)'>Odpoledne 14:10 (" + p_odp + ")</button>",
        "<button id='b-vec' data-k='vec' class='btn' onclick='prepni(this.dataset.k)'>Vecer 18:10 (" + p_vec + ")</button>",
        "</div><p id='meta' style='margin:6px 0 10px 0'></p>",
        "<div id='compare-grid' class='grid'></div>",
        "<p style='font-size:12.5px;color:#8b949e;margin:12px 0 0 0'>Vygenerovano: " + now_str + " | Kliknutim na zahlavi sloupce (napr. <b># Vlna</b> nebo <b># Report</b>) tabulku okamzite preradis.</p></div>",
        "<div class='card'><table id='tbl'><thead><tr>",
        "<th onclick='sortTbl(0)'># Vlna</th><th onclick='sortTbl(1)'># Report</th><th onclick='sortTbl(2)'>Cislo</th>",
        "<th onclick='sortTbl(3)'>EMA 150 (%)</th><th>Okna (20/50/100/500)</th><th onclick='sortTbl(5)'>Akt. Gap</th>",
        "<th onclick='sortTbl(6)'>Avg Gap (pomer)</th><th onclick='sortTbl(7)'>Hazard %</th><th onclick='sortTbl(8)'>Momentum (500)</th>",
        "<th onclick='sortTbl(9)'>Hlasy (z 8)</th><th onclick='sortTbl(10)'>Rezim vlny</th>",
        "<th onclick='sortTbl(11)'>Skore Vlna</th><th onclick='sortTbl(12)'>Skore Report</th></tr></thead><tbody id='tb'></tbody></table></div>",
        "<script>var DATA = " + json.dumps(balicek) + "; var asc = true;",
        "function pad(n){return n<10?'0'+n:''+n;}",
        "function prepni(k){",
        "['all','odp','vec'].forEach(function(x){document.getElementById('b-'+x).classList.toggle('active',x===k);});",
        "var d=DATA[k];",
        "document.getElementById('meta').innerHTML='Rezim: <b>'+d.nazev+'</b> | Posledni zdrojovy tah: <b>'+d.posl_datum+': '+d.posl_cisla+'</b><br>Prunik TOP 10 obou modelu (absolutni shoda): <b style=color:#3fb950>'+d.shoda_top10+'</b>';",
        "document.getElementById('compare-grid').innerHTML=",
        "'<div class=box style=border-left:4px solid #3fb950><b style=color:#3fb950>1. Model Ziva Vlna & Momentum (500)</b><br><span style=color:#8b949e;font-size:12.5px>Uprednostnuje rozjetou vlnu, vyrazuje zmrzla cisla</span><br>A (Trojice): <b>'+d.vlna_trojice+'</b><br>B (Dvojice): <b>'+d.vlna_dvojice+'</b><br>4x Solo: <b>'+d.vlna_sola+'</b></div>'+",
        "'<div class=box style=border-left:4px solid #58a6ff><b style=color:#58a6ff>2. Model Maxa Report (Krizovy prunik)</b><br><span style=color:#8b949e;font-size:12.5px>Markovovy prechody + souvyskyty + tlak dlouhych mezer</span><br>A (Trojice): <b>'+d.rep_trojice+'</b><br>B (Dvojice): <b>'+d.rep_dvojice+'</b><br>4x Solo: <b>'+d.rep_sola+'</b></div>'+",
        "'<div class=box style=border-left:4px solid #d2a8ff><b style=color:#d2a8ff>3. Spojeny prunik (Vlna + Report bez zmrzlych)</b><br><span style=color:#8b949e;font-size:12.5px>Kombinace obou pristupu s ochranou proti zmrzlym cislum</span><br>A (Trojice): <b>'+d.combo_trojice+'</b><br>B (Dvojice): <b>'+d.combo_dvojice+'</b><br>4x Solo: <b>'+d.combo_sola+'</b></div>';",
        "var h='';d.rows.forEach(function(x){var mc=x.mom>0?'#3fb950':'#f85149',ms=(x.mom>=0?'+':'')+x.mom.toFixed(2)+' %';",
        "var diff=x.rank_vlna-x.rank_rep,shodaTxt=Math.abs(diff)<=5?' <span class=badge style=background:#1f6feb33;color:#58a6ff>SHODA</span>':'';",
        "h+='<tr><td><b>'+x.rank_vlna+'</b></td><td><b>'+x.rank_rep+'</b></td><td><b>'+pad(x.c)+'</b>'+shodaTxt+'</td><td>'+x.ema.toFixed(2)+'</td><td>'+x.c20+' / '+x.c50+' / '+x.c100+' / <b>'+x.c500+'</b></td><td><b>'+x.gap+'</b></td><td>'+x.avg_gap.toFixed(2)+' ('+x.gap_ratio.toFixed(2)+'x)</td><td>'+x.hazard.toFixed(2)+' %</td><td style=color:'+mc+'><b>'+ms+'</b></td><td><b>'+x.hlasy+' / 8</b></td><td style=color:'+x.barva+';font-weight:600>'+x.rezim+'</td><td><b>'+x.skore.toFixed(2)+'</b></td><td>'+x.rep_score.toFixed(2)+'</td></tr>';});",
        "document.getElementById('tb').innerHTML=h;}",
        "function sortTbl(col){var tb=document.getElementById('tb'),rows=Array.from(tb.rows);asc=!asc;",
        "rows.sort(function(a,b){var x=parseFloat(a.cells[col].textContent.replace(/[^0-9.-]/g,'')),y=parseFloat(b.cells[col].textContent.replace(/[^0-9.-]/g,''));",
        "if(!isNaN(x)&&!isNaN(y))return asc?x-y:y-x;return asc?a.cells[col].textContent.localeCompare(b.cells[col].textContent):b.cells[col].textContent.localeCompare(a.cells[col].textContent);});",
        "rows.forEach(function(r){tb.appendChild(r);});}",
        "prepni('all');</script></body></html>"
    ]

    html_out = os.path.join(slozka, "vlna_momentum_report.html")
    with open(html_out, "w", encoding="utf-8") as f:
        f.write("\n".join(html_lines))

    print("USPECH! Srovnavaci HTML report otevren:", html_out)
    webbrowser.open("file:///" + html_out.replace(chr(92), "/"))

except Exception as e:
    print("CHYBA:", e)
    traceback.print_exc()

input("Stiskni ENTER...")
