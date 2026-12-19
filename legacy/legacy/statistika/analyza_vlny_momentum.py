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

    alpha = 2.0 / 151.0
    ema150 = {c: 6.0 / 49.0 for c in range(1, 50)}
    prechody = {a: {b: 0 for b in range(1, 50)} for a in range(1, 50)}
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

        gap = (len(tahy_sub) - 1 - posl_idx[c]) if posl_idx[c] is not None else len(tahy_sub)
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
        skore = ema_pct * 2.1 + mom * 0.40 + (mkv_hits / max(1, len(tahy_sub))) * 170.0 + hazard_pct * 0.25 + gap_bonus
        if "ZMRZLE" in rezim:
            skore -= 7.5
        elif "UTLUM" in rezim:
            skore -= 2.5

        vysledky.append({
            "c": c, "c20": c20, "c50": c50, "c100": c100, "c500": c500,
            "gap": gap, "avg_gap": avg_gap, "max_gap": max_gap, "gap_ratio": gap_ratio,
            "hazard": hazard_pct, "mom": mom, "ema": ema_pct,
            "rezim": rezim, "barva": barva, "skore": round(skore, 2)
        })

    vysledky.sort(key=lambda x: x["skore"], reverse=True)
    aktivni = [x for x in vysledky if "ZMRZLE" not in x["rezim"]]
    sola = [x["c"] for x in aktivni[:4]]
    trojice = sorted([x["c"] for x in aktivni[:3]])
    dvojice = sorted([x["c"] for x in aktivni[4:6]])

    return {
        "nazev": nazev,
        "pocet": len(tahy_sub),
        "posl_datum": posl_datum,
        "posl_cisla": ", ".join(f"{n:02d}" for n in posl_cisla),
        "trojice": ", ".join(f"{n:02d}" for n in trojice),
        "dvojice": ", ".join(f"{n:02d}" for n in dvojice),
        "sola": ", ".join(f"{n:02d}" for n in sola),
        "rows": vysledky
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
        "<!doctype html><html><head><meta charset='utf-8'><title>Vlna a Momentum Maxa</title>",
        "<style>body{background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif;padding:24px;max-width:1180px;margin:auto;}",
        ".card{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:18px;margin-bottom:20px;}",
        "table{width:100%;border-collapse:collapse;font-size:13.5px;}th,td{padding:8px 9px;border-bottom:1px solid #21262d;text-align:left;}",
        "th{color:#58a6ff;cursor:pointer;user-select:none;}th:hover{text-decoration:underline;}",
        ".btns{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px;}",
        ".btn{background:#21262d;color:#e6edf3;border:1px solid #30363d;padding:8px 14px;border-radius:6px;cursor:pointer;font-weight:600;}",
        ".btn.active{background:#1f6feb;border-color:#58a6ff;color:#fff;}</style></head><body>",
        "<div class='card'><h2>Detekce aktualni vlny, Momenta (20 vs. 500) & Profilu gapu (Maxa)</h2>",
        "<div class='btns'>",
        "<button id='b-all' data-k='all' class='btn active' onclick='prepni(this.dataset.k)'>Vsechny tahy (" + p_all + ")</button>",
        "<button id='b-odp' data-k='odp' class='btn' onclick='prepni(this.dataset.k)'>Odpoledne 14:10 (" + p_odp + ")</button>",
        "<button id='b-vec' data-k='vec' class='btn' onclick='prepni(this.dataset.k)'>Vecer 18:10 (" + p_vec + ")</button>",
        "</div><p id='meta'></p><p id='tiket' style='font-size:15px;line-height:1.6'></p>",
        "<p style='font-size:12.5px;color:#8b949e;margin:0'>Vygenerovano: " + now_str + " - Klikni na zahlavi sloupce pro serazeni.</p></div>",
        "<div class='card'><table id='tbl'><thead><tr>",
        "<th onclick='sortTbl(0)'>#</th><th onclick='sortTbl(1)'>Cislo</th><th onclick='sortTbl(2)'>EMA 150 (%)</th>",
        "<th>Okna (20/50/100/500)</th><th onclick='sortTbl(4)'>Akt. Gap</th><th onclick='sortTbl(5)'>Avg Gap (pomer)</th>",
        "<th onclick='sortTbl(6)'>Max Gap</th><th onclick='sortTbl(7)'>Hazard %</th><th onclick='sortTbl(8)'>Momentum (500)</th>",
        "<th onclick='sortTbl(9)'>Rezim vlny</th><th onclick='sortTbl(10)'>Skore</th></tr></thead><tbody id='tb'></tbody></table></div>",
        "<script>var DATA = " + json.dumps(balicek) + "; var asc = false;",
        "function pad(n){return n<10?'0'+n:''+n;}",
        "function prepni(k){",
        "['all','odp','vec'].forEach(function(x){document.getElementById('b-'+x).classList.toggle('active',x===k);});",
        "var d=DATA[k];",
        "document.getElementById('meta').innerHTML='Rezim: <b>'+d.nazev+'</b> | Zdrojovy tah: <b>'+d.posl_datum+': '+d.posl_cisla+'</b>';",
        "document.getElementById('tiket').innerHTML='<b>Doporuceny tiket ('+d.nazev+'):</b><br>A (Trojice): <b>'+d.trojice+'</b> | B (Dvojice): <b>'+d.dvojice+'</b> | 4x Solo: <b>'+d.sola+'</b>';",
        "var h='';d.rows.forEach(function(x,i){var mc=x.mom>0?'#3fb950':'#f85149',ms=(x.mom>=0?'+':'')+x.mom.toFixed(2)+' %';",
        "h+='<tr><td>'+(i+1)+'</td><td><b>'+pad(x.c)+'</b></td><td>'+x.ema.toFixed(2)+'</td><td>'+x.c20+' / '+x.c50+' / '+x.c100+' / <b>'+x.c500+'</b></td><td><b>'+x.gap+'</b></td><td>'+x.avg_gap.toFixed(2)+' ('+x.gap_ratio.toFixed(2)+'x)</td><td>'+x.max_gap+'</td><td>'+x.hazard.toFixed(2)+' %</td><td style=color:'+mc+'><b>'+ms+'</b></td><td style=color:'+x.barva+';font-weight:600>'+x.rezim+'</td><td><b>'+x.skore.toFixed(2)+'</b></td></tr>';});",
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

    print("USPECH! HTML report otevren:", html_out)
    webbrowser.open("file:///" + html_out.replace(chr(92), "/"))

except Exception as e:
    print("CHYBA:", e)
    traceback.print_exc()

input("Stiskni ENTER...")
