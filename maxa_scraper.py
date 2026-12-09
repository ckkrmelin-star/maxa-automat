#!/usr/bin/env python3
import os, json, re, sys, time, argparse, traceback
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta

parser = argparse.ArgumentParser()
parser.add_argument("--output-dir", default=None, help="Slozka pro vystupni soubory")
parser.add_argument("--recent", type=int, default=50, help="Pocet poslednich losovani v data.json")
args, _ = parser.parse_known_args()

OUT_DIR = Path(args.output_dir) if args.output_dir else Path(__file__).parent
OUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_JSON   = OUT_DIR / "data.json"
STATS_JSON  = OUT_DIR / "maxa_stats.json"
RECENT_N    = args.recent

class _Tee:
    def __init__(self, *streamy):
        self.streamy = streamy
    def write(self, data):
        for s in self.streamy:
            s.write(data)
            s.flush()
    def flush(self):
        for s in self.streamy:
            s.flush()

LOG_SOUBOR = OUT_DIR / "maxa_scraper_log.txt"
_log_handle = open(LOG_SOUBOR, "w", encoding="utf-8")
sys.stdout = _Tee(sys.__stdout__, _log_handle)
sys.stderr = _Tee(sys.__stderr__, _log_handle)

print("=" * 55)
print("  MAXA LOTERIE - Stahuje archiv do data.json")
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
if os.environ.get("CLOUD_FAST") != "1":
    opts.add_argument("--headless=new")
opts.add_argument("--disable-gpu")
opts.add_argument("--no-sandbox")
opts.add_argument("--disable-dev-shm-usage")
opts.add_argument("--disable-blink-features=AutomationControlled")
opts.add_argument("--window-size=1920,1080")
opts.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
opts.add_experimental_option("excludeSwitches", ["enable-logging", "enable-automation"])
opts.add_experimental_option("useAutomationExtension", False)

try:
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=opts)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })
    wait = WebDriverWait(driver, 15)
    print("  Chrome OK")
except Exception as e:
    print("  CHYBA Chrome: " + str(e)[:120]); sys.exit(1)

counts = defaultdict(int)
seen_keys = set()
found = 0
all_draws = []

def _je_letni_cas_eu(dt_utc):
    rok = dt_utc.year
    def posledni_nedele(mesic):
        if mesic == 12:
            d = datetime(rok + 1, 1, 1) - timedelta(days=1)
        else:
            d = datetime(rok, mesic + 1, 1) - timedelta(days=1)
        while d.weekday() != 6:
            d -= timedelta(days=1)
        return d
    zacatek = posledni_nedele(3).replace(hour=1, minute=0, second=0, microsecond=0)
    konec = posledni_nedele(10).replace(hour=1, minute=0, second=0, microsecond=0)
    return zacatek <= dt_utc < konec

def _utc_na_prahu(dt_utc):
    posun_hodin = 2 if _je_letni_cas_eu(dt_utc) else 1
    return dt_utc + timedelta(hours=posun_hodin)

def _urci_cas_tahu(draw_dt):
    if not isinstance(draw_dt, str) or "T" not in draw_dt:
        return "odpoledne", 0
    dt_str = draw_dt.strip()
    try:
        if dt_str.endswith("Z"):
            dt_utc = datetime.fromisoformat(dt_str[:-1])
            dt_mistni = _utc_na_prahu(dt_utc)
        else:
            dt_obj = datetime.fromisoformat(dt_str)
            if dt_obj.tzinfo is not None:
                dt_utc = (dt_obj - dt_obj.utcoffset()).replace(tzinfo=None)
                dt_mistni = _utc_na_prahu(dt_utc)
            else:
                dt_mistni = dt_obj
        hour = dt_mistni.hour
        return ("vecer" if hour >= 17 else "odpoledne"), hour
    except Exception:
        try:
            hour = int(dt_str.split("T")[1][:2])
            return ("vecer" if hour >= 17 else "odpoledne"), hour
        except Exception:
            return "odpoledne", 0

def parse_api(data):
    global found
    added = 0
    if not data: return 0
    content = data.get("content", []) if isinstance(data, dict) else []
    for day_item in content:
        if not isinstance(day_item, dict): continue
        day_date = day_item.get("date", "")[:10]
        for draw in day_item.get("draws", []):
            if not isinstance(draw, dict): continue
            drawn = draw.get("drawn", {})
            if not isinstance(drawn, dict): continue
            nums_raw = drawn.get("numbers", [])
            if not nums_raw: continue
            nums = tuple(int(n) for n in nums_raw)
            if len(nums) == 6 and all(1 <= n <= 49 for n in nums) and len(set(nums)) == 6:
                draw_dt = draw.get("date", day_date)
                draw_time, hour = _urci_cas_tahu(draw_dt)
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
                        "numbers": sorted(list(nums)),
                        "numbers_raw": list(nums),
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

print("  Nacitam maxa.cz ...")
driver.get("https://www.maxa.cz/archiv-vysledku/denni")
time.sleep(6)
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
            break
    else:
        empty_streak = 0

driver.quit()

print("Celkem: %d slosovani, %d unikatnich cisel" % (found, len(counts)))
if found < 10:
    print("MALO DAT"); sys.exit(1)

avg = int(sum(counts.values()) / len(counts)) if counts else 0
for n in range(1, 50):
    if n not in counts: counts[n] = avg

all_draws.sort(key=lambda x: (x["date"], x["time"]))
for i, d in enumerate(all_draws):
    d["seq"] = i + 1

freq = {str(n): int(counts[n]) for n in sorted(counts.keys())}
recent = all_draws[-RECENT_N:] if len(all_draws) >= RECENT_N else all_draws

def freq_window(window):
    c = defaultdict(int)
    for d in window:
        for n in d["numbers"]: c[n] += 1
    return {str(n): int(c.get(n, 0)) for n in range(1, 50)}

last_seen = {}
for i, d in enumerate(all_draws):
    for n in d["numbers"]:
        last_seen[n] = i
gap = {str(n): (found - last_seen[n] - 1 if n in last_seen else found) for n in range(1, 50)}
avg_period = {str(n): (round(found / counts.get(n, 0), 1) if counts.get(n, 0) > 0 else 0) for n in range(1, 50)}

data_out = {
    "meta": {
        "generated": today.strftime("%Y-%m-%d %H:%M"),
        "total_draws": found,
        "date_from": all_draws[0]["date"] if all_draws else "",
        "date_to": all_draws[-1]["date"] if all_draws else "",
        "numbers_range": "1-49",
        "lottery": "Maxa / Korunka (Tipsport)",
        "recent_n": RECENT_N
    },
    "stats": {
        "frequency_all": freq,
        "frequency_50": freq_window(all_draws[-50:]),
        "frequency_200": freq_window(all_draws[-200:]),
        "frequency_500": freq_window(all_draws[-500:]),
        "gap_since_last": gap,
        "avg_period": avg_period
    },
    "recent": [
        {
            "seq": d["seq"],
            "date": d["date"],
            "time": d["time"],
            "numbers": d["numbers"],
            "sum": d["sum"],
            "even": d["even"],
            "odd": d["odd"]
        }
        for d in recent
    ],
    "history": {
        "draws": [d["numbers"] for d in all_draws],
        "dates": [d["date"] for d in all_draws],
        "times": [d["time"] for d in all_draws],
        "sums": [d["sum"] for d in all_draws],
        "evens": [d["even"] for d in all_draws],
        "seqs": [d["seq"] for d in all_draws]
    },
    "last_draw": all_draws[-1] if all_draws else None,
    "last_5_draws": [
        {"date": d["date"], "time": d["time"], "numbers": d["numbers"]}
        for d in all_draws[-5:]
    ] if all_draws else []
}

def uloz_json(cesta, data, popis):
    try:
        with open(cesta, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        traceback.print_exc()
        return False

FULL_JSON = OUT_DIR / "maxa_full_chronological.json"
full_out = {
    "count": found,
    "downloaded": today.strftime("%Y-%m-%d %H:%M"),
    "order": "chronological_ascending",
    "draws": [d["numbers"] for d in all_draws],
    "dates": [d["date"] for d in all_draws],
    "times": [d["time"] for d in all_draws]
}

RECENT_JSON = OUT_DIR / "maxa_recent.json"
recent_out = {
    "count": len(recent),
    "total_available": found,
    "downloaded": today.strftime("%Y-%m-%d %H:%M"),
    "order": "chronological_ascending",
    "draws": [d["numbers"] for d in recent],
    "dates": [d["date"] for d in recent],
    "times": [d["time"] for d in recent]
}

vysledky_ukladani = {
    "data.json": uloz_json(DATA_JSON, data_out, "hlavni soubor"),
    "maxa_stats.json": uloz_json(STATS_JSON, freq, "cetnosti"),
    "maxa_full_chronological.json": uloz_json(FULL_JSON, full_out, "kompletni chronologicka historie") if os.environ.get("CLOUD_FAST") != "1" else True,
    "maxa_recent.json": uloz_json(RECENT_JSON, recent_out, "posledni tahy")
}

if not all(vysledky_ukladani.values()):
    sys.exit(1)
print("Scraper uspesne dokoncen.")
