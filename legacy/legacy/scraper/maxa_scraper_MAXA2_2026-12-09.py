import os
#!/usr/bin/env python3
import json, re, sys, time, argparse
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta

parser = argparse.ArgumentParser()
parser.add_argument("--output-dir", default=None, help="Slozka pro vystupni soubory")
parser.add_argument("--recent", type=int, default=50, help="Pocet poslednich losovani v data.json")
args, _ = parser.parse_known_args()

OUT_DIR = Path(args.output_dir) if args.output_dir else Path(__file__).parent
OUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_JSON   = OUT_DIR / "data.json"          # HLAVNI soubor - vse
STATS_JSON  = OUT_DIR / "maxa_stats.json"    # cetnosti pro HTML aplikace
RECENT_N    = args.recent

print("=" * 55)
print("  MAXA LOTERIE - Stahuje kompletni archiv do data.json")
print("=" * 55)

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
    print("  Importy OK")
except ImportError as e:
    print("  CHYBA: pip install selenium webdriver-manager"); sys.exit(1)

opts = Options()
opts.add_argument("--headless=new")
opts.add_argument("--disable-gpu")
opts.add_argument("--no-sandbox")
opts.add_argument("--disable-dev-shm-usage")
opts.add_argument("--window-size=1920,1080")
opts.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36")
opts.add_experimental_option("excludeSwitches", ["enable-logging"])

try:
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=opts)
    wait = WebDriverWait(driver, 15)
    print("  Chrome OK")
except Exception as e:
    print("  CHYBA Chrome: " + str(e)[:120]); sys.exit(1)

# Datove struktury
counts = defaultdict(int)
seen_keys = set()
found = 0
all_draws = []  # seznam dict s plnymi informacemi

def parse_api(data):
    global found
    added = 0
    if not data: return 0
    content = data.get("content", []) if isinstance(data, dict) else []
    for day_item in content:
        if not isinstance(day_item, dict): continue
        day_date = day_item.get("date", "")[:10]  # YYYY-MM-DD
        for draw in day_item.get("draws", []):
            if not isinstance(draw, dict): continue
            drawn = draw.get("drawn", {})
            if not isinstance(drawn, dict): continue
            nums_raw = drawn.get("numbers", [])
            if not nums_raw: continue
            nums = tuple(int(n) for n in nums_raw)
            if len(nums) == 6 and all(1 <= n <= 49 for n in nums) and len(set(nums)) == 6:
                draw_dt = draw.get("date", day_date)
                # Zjisti cas (odpoledne/vecer)
                draw_time = "odpoledne"
                hour = 0
                if isinstance(draw_dt, str) and "T" in draw_dt:
                    try:
                        hour = int(draw_dt.split("T")[1][:2])
                        draw_time = "vecer" if hour >= 17 else "odpoledne"
                    except: pass

                # Unikatni klic - preferuj draw ID z API, fallback na datum+cas
                draw_id = draw.get("id", None)
                key = str(draw_id) if draw_id else (day_date + "|" + draw_time)
                if key not in seen_keys:
                    seen_keys.add(key)
                    for n in nums: counts[n] += 1
                    all_draws.append({
                        "id": found + 1,
                        "draw_id": draw_id,
                        "date": day_date,
                        "datetime": draw_dt if isinstance(draw_dt, str) else day_date,
                        "time": draw_time,
                        "hour": hour,
                        "numbers": sorted(list(nums)),  # setridena cisla
                        "numbers_raw": list(nums),      # v poradi jak padla
                        "sum": sum(nums),
                        "even": sum(1 for n in nums if n % 2 == 0),
                        "odd": sum(1 for n in nums if n % 2 != 0),
                    })
                    found += 1
                    added += 1
    return added

def fetch(url):
    try:
        return driver.execute_async_script("""
            var done = arguments[arguments.length - 1];
            fetch(arguments[0], {method:'GET', credentials:'include',
                headers:{'Accept':'application/json','Accept-Language':'cs-CZ,cs;q=0.9'}})
            .then(r => r.ok ? r.json().then(d=>done({ok:true,data:d})) : done({error:r.status}))
            .catch(e => done({error:e.toString()}));
        """, url)
    except Exception as e:
        return {"error": str(e)}

# Nacti stranku pro session
print("  Nacitam maxa.cz ...")
driver.get("https://www.maxa.cz/archiv-vysledku/denni")
time.sleep(5)
try:
    btn = wait.until(EC.element_to_be_clickable((By.XPATH,
        "//button[contains(text(),'CHVÁLIT')] | //button[contains(text(),'ROZUM')] | "
        "//button[contains(text(),'Souhlasím')] | //button[contains(text(),'Přijmout')]"
    )))
    driver.execute_script("arguments[0].click()", btn)
    print("  Cookies OK")
    time.sleep(3)
except: print("  Cookies nenalezeny")

BASE = "https://www.maxa.cz/rest/maxa/v4/statistics/draws/grouped"
today = datetime.today()
MAX_DRAWS = 25000
MAX_YEARS = 1 if os.environ.get("CLOUD_FAST") == "1" else 30
empty_streak = 0

print("  Stahuji archiv (limit %d slosovani, max %d let) ..." % (MAX_DRAWS, MAX_YEARS))

for year_back in range(0, MAX_YEARS):
    if found >= MAX_DRAWS: break

    block_end   = today - timedelta(days=year_back * 365)
    block_start = today - timedelta(days=(year_back + 1) * 365)
    date_from = block_start.strftime("%Y-%m-%d")
    date_to   = block_end.strftime("%Y-%m-%d")
    print("  Blok %d: %s - %s" % (year_back+1, date_from, date_to))

    page = 0
    block_pages = 999
    block_total = 0

    while page < block_pages and found < MAX_DRAWS:
        url = (BASE + "?from=" + date_from + "&to=" + date_to +
               "&lotteryType=DAILY&page=" + str(page) +
               "&size=200&sort=date%2Cdesc")
        result = fetch(url)

        if "error" in result:
            print("    Chyba: " + str(result.get("error","?"))[:80]); break
        if not result.get("ok"):
            print("    Neznamy format"); break

        data = result["data"]
        if page == 0:
            pag = data.get("pagination", {}) if isinstance(data, dict) else {}
            block_pages = int(pag.get("totalPages", 1))
            block_total = pag.get("totalElements", "?")
            print("    %s dni, %d stranek" % (block_total, block_pages))
            if str(block_total) == "0" or block_total == "?":
                break

        added = parse_api(data)
        print("    Strana %d: +%d (celkem %d)" % (page, added, found))

        if added == 0 and page == 0: break
        if block_pages <= 1: break
        page += 1
        time.sleep(0.4)

    if str(block_total) == "0" or block_total == "?":
        empty_streak += 1
        if empty_streak >= 3:
            print("  3x prazdny blok - konec archivu")
            break
    else:
        empty_streak = 0

driver.quit()

print("")
print("Celkem: %d slosovani, %d unikatnich cisel" % (found, len(counts)))
if found < 10:
    print("MALO DAT"); sys.exit(1)

# Doplnit chybejici cisla
avg = int(sum(counts.values()) / len(counts)) if counts else 0
for n in range(1, 50):
    if n not in counts: counts[n] = avg

# Seradit chronologicky (nejstarsi prvni)
all_draws.sort(key=lambda x: (x["date"], x["time"]))

# Pridej poradi index
for i, d in enumerate(all_draws):
    d["seq"] = i + 1  # poradi od 1 (1=nejstarsi)

# === VYPOCITEJ STATISTIKY ===
freq = {str(n): int(counts[n]) for n in sorted(counts.keys())}
total_sl = found

# Posledni tazena cisla (poslednich RECENT_N)
recent = all_draws[-RECENT_N:] if len(all_draws) >= RECENT_N else all_draws

# Cetnosti poslednich 50/200/vsechno
def freq_window(window):
    c = defaultdict(int)
    for d in window:
        for n in d["numbers"]: c[n] += 1
    return {str(n): int(c.get(n, 0)) for n in range(1, 50)}

freq_recent_50  = freq_window(all_draws[-50:])   if len(all_draws) >= 50  else freq_window(all_draws)
freq_recent_200 = freq_window(all_draws[-200:])  if len(all_draws) >= 200 else freq_window(all_draws)
freq_recent_500 = freq_window(all_draws[-500:])  if len(all_draws) >= 500 else freq_window(all_draws)

# Gap od posledniho vyskytu (kolik tahu uplynulo)
last_seen = {}
for i, d in enumerate(all_draws):
    for n in d["numbers"]:
        last_seen[n] = i
gap = {}
for n in range(1, 50):
    if n in last_seen:
        gap[str(n)] = found - last_seen[n] - 1  # 0 = padlo v poslednim tahu
    else:
        gap[str(n)] = found  # nikdy nespadlo

# Prumerna perioda vyskytu
avg_period = {}
for n in range(1, 50):
    c = counts.get(n, 0)
    avg_period[str(n)] = round(found / c, 1) if c > 0 else 0

# === SESTAV DATA.JSON ===
data_out = {
    "meta": {
        "generated": today.strftime("%Y-%m-%d %H:%M"),
        "total_draws": found,
        "date_from": all_draws[0]["date"] if all_draws else "",
        "date_to":   all_draws[-1]["date"] if all_draws else "",
        "numbers_range": "1-49",
        "lottery": "Maxa / Korunka (Tipsport)",
        "draw_times": "odpoledne (~14:10), vecer (~18:10)",
        "recent_n": RECENT_N,
    },

    # Statistiky cetnosti (pro Bayesian/Dirichlet modely)
    "stats": {
        "frequency_all":    freq,           # cetnost za cely archiv
        "frequency_50":     freq_recent_50, # cetnost poslednich 50 tahu
        "frequency_200":    freq_recent_200,
        "frequency_500":    freq_recent_500,
        "gap_since_last":   gap,            # kolik tahu od posledniho vyskytu
        "avg_period":       avg_period,     # prumerna perioda vyskytu (v tazich)
    },

    # Posledni losovani (pro zobrazeni a ETS)
    "recent": [
        {
            "seq":      d["seq"],
            "date":     d["date"],
            "time":     d["time"],
            "numbers":  d["numbers"],
            "sum":      d["sum"],
            "even":     d["even"],
            "odd":      d["odd"],
        }
        for d in recent
    ],

    # Uplna chronologicka historie (pole cisel pro autokorelaci/ML)
    "history": {
        "draws":    [d["numbers"] for d in all_draws],
        "dates":    [d["date"]    for d in all_draws],
        "times":    [d["time"]    for d in all_draws],
        "sums":     [d["sum"]     for d in all_draws],
        "evens":    [d["even"]    for d in all_draws],
        "seqs":     [d["seq"]     for d in all_draws],
    },

    # Posledni tah (pro rychly prehled)
    "last_draw": all_draws[-1] if all_draws else None,
    "last_5_draws": [
        {"date": d["date"], "time": d["time"], "numbers": d["numbers"]}
        for d in all_draws[-5:]
    ] if all_draws else [],
}

# Uloz data.json
with open(DATA_JSON, "w", encoding="utf-8") as f:
    json.dump(data_out, f, indent=2, ensure_ascii=False)
print("Ulozen: " + str(DATA_JSON))
print("Velikost: %.1f MB" % (DATA_JSON.stat().st_size / 1024 / 1024))

# Uloz maxa_stats.json (zpetna kompatibilita s HTML aplikacemi)
with open(STATS_JSON, "w", encoding="utf-8") as f:
    json.dump(freq, f, indent=2, ensure_ascii=False)
print("Ulozen: " + str(STATS_JSON))

# Uloz maxa_full_chronological.json (zpetna kompatibilita s maxa_timeseries.html a maxa_advanced.html)
FULL_JSON = OUT_DIR / "maxa_full_chronological.json"
full_out = {
    "count": found,
    "downloaded": today.strftime("%Y-%m-%d %H:%M"),
    "order": "chronological_ascending",
    "note": "draws[0]=nejstarsi, draws[-1]=nejnovejsi. Pro autokorelaci/regresi/ML pouzij tento soubor.",
    "draws": [d["numbers"] for d in all_draws],
    "dates": [d["date"]    for d in all_draws],
    "times": [d["time"]    for d in all_draws],
}
with open(FULL_JSON, "w", encoding="utf-8") as f:
    json.dump(full_out, f, indent=2, ensure_ascii=False)
print("Ulozen: " + str(FULL_JSON))
print("Velikost: %.1f MB" % (FULL_JSON.stat().st_size / 1024 / 1024))

# Uloz maxa_recent.json (zpetna kompatibilita)
RECENT_JSON = OUT_DIR / "maxa_recent.json"
recent_out = {
    "count": len(recent),
    "total_available": found,
    "downloaded": today.strftime("%Y-%m-%d %H:%M"),
    "order": "chronological_ascending",
    "note": "Poslednich %d slosovani. draws[0]=nejstarsi v okne, draws[-1]=nejnovejsi." % RECENT_N,
    "draws": [d["numbers"] for d in recent],
    "dates": [d["date"]    for d in recent],
    "times": [d["time"]    for d in recent],
}
with open(RECENT_JSON, "w", encoding="utf-8") as f:
    json.dump(recent_out, f, indent=2, ensure_ascii=False)
print("Ulozen: " + str(RECENT_JSON) + " (%d slosovani)" % len(recent))

# Tisk posledniho losovani
if all_draws:
    last = all_draws[-1]
    print("")
    print("Posledni losovani: %s %s" % (last["date"], last["time"]))
    print("Cisla: " + " ".join(str(n) for n in last["numbers"]))
    print("")
    print("Poslednich 5 losovani:")
    for d in all_draws[-5:]:
        print("  %s %s: %s  (soucet=%d, suda=%d)" % (
            d["date"], d["time"],
            " ".join("%2d" % n for n in d["numbers"]),
            d["sum"], d["even"]
        ))

top5 = sorted(freq.items(), key=lambda x: -x[1])[:5]
bot5 = sorted(freq.items(), key=lambda x:  x[1])[:5]
print("")
print("Top 5 historicky: " + ", ".join("%s(%sx)" % (n,c) for n,c in top5))
print("Bot 5 historicky: " + ", ".join("%s(%sx)" % (n,c) for n,c in bot5))
print("")
print("")
print("Soubory ulozeny v: " + str(OUT_DIR))
print("  data.json                   <- hlavni soubor se vsim")
print("  maxa_stats.json             <- cetnosti (pro Bayesian/Dirichlet)")
print("  maxa_full_chronological.json <- vsechny tahy chronologicky (pro timeseries/advanced)")
print("  maxa_recent.json            <- poslednich %d tahy (pro trend analyzu)" % RECENT_N)
