#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
from datetime import datetime, timedelta

OUT_DIR = Path(__file__).parent
JSON_FILE = OUT_DIR / "megamaxa_archiv.json"
LOG_SOUBOR = OUT_DIR / "scraper_megamaxa_log.txt"

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
except ImportError:
    print("CHYBA: pip install selenium webdriver-manager")
    sys.exit(1)

def write_log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(LOG_SOUBOR, "a", encoding="utf-8") as f:
        f.write(line + "\n")

existing_draws = {}
if JSON_FILE.exists():
    with open(JSON_FILE, "r", encoding="utf-8") as f:
        for item in json.load(f):
            if item.get("iso_datum"):
                existing_draws[item["iso_datum"]] = item

opts = Options()
opts.add_argument("--headless=new")
opts.add_argument("--disable-gpu")
opts.add_argument("--no-sandbox")
opts.add_argument("--disable-dev-shm-usage")
opts.add_argument("--window-size=1920,1080")
opts.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36")
opts.add_experimental_option("excludeSwitches", ["enable-logging"])

driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)
wait = WebDriverWait(driver, 15)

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

def extract_mega(drawn):
    for key in ("extraNumbers", "additionalNumbers", "bonusNumbers", "megaNumbers"):
        val = drawn.get(key)
        if isinstance(val, list) and len(val) > 0:
            return int(val[0])
    for key in ("extraNumber", "megaNumber", "bonusNumber", "mega"):
        val = drawn.get(key)
        if val is not None:
            return int(val)
    nums = drawn.get("numbers", [])
    if len(nums) >= 7:
        return int(nums[6])
    return None

added = 0
try:
    print("Nacitam maxa.cz/archiv-vysledku/velka ...")
    driver.get("https://www.maxa.cz" + "/archiv-vysledku/velka")
    time.sleep(5)
    try:
        btn = wait.until(EC.element_to_be_clickable((By.XPATH,
            "//button[contains(text(),'CHVÁLIT')] | //button[contains(text(),'ROZUM')] | "
            "//button[contains(text(),'Souhlasím')] | //button[contains(text(),'Přijmout')]"
        )))
        driver.execute_script("arguments[0].click()", btn)
        time.sleep(2)
    except Exception:
        pass

    BASE = "https://www.maxa.cz" + "/rest/maxa/v4/statistics/draws/grouped"
    today = datetime.today()
    need_full_history = len(existing_draws) < 200
    years_to_fetch = 3 if need_full_history else 1
    days_step = 365 if need_full_history else 60

    for year_back in range(years_to_fetch):
        block_end = today - timedelta(days=year_back * 365)
        block_start = block_end - timedelta(days=days_step)
        date_from = block_start.strftime("%Y-%m-%d")
        date_to = block_end.strftime("%Y-%m-%d")
        print(f"Stahuji blok {date_from} az {date_to} ...")

        page = 0
        total_pages = 1
        while page < total_pages:
            url = f"{BASE}?from={date_from}&to={date_to}&lotteryType=BIG&page={page}&size=200&sort=date%2Cdesc"
            res = fetch(url)
            if not res.get("ok"):
                print("Chyba API:", res.get("error"))
                break
            data = res["data"]
            if page == 0:
                total_pages = int(data.get("pagination", {}).get("totalPages", 1))

            for day_item in data.get("content", []):
                iso_date = day_item.get("date", "")[:10]
                if not iso_date:
                    continue
                cz_date = datetime.strptime(iso_date, "%Y-%m-%d").strftime("%d.%m.%Y")
                for draw in day_item.get("draws", []):
                    drawn = draw.get("drawn", {})
                    nums_raw = drawn.get("numbers", [])
                    hlavni = [int(n) for n in nums_raw[:6]]
                    mega = extract_mega(drawn)
                    if len(hlavni) == 6 and len(set(hlavni)) == 6 and all(1 <= n <= 49 for n in hlavni):
                        if iso_date not in existing_draws:
                            existing_draws[iso_date] = {
                                "datum": cz_date,
                                "iso_datum": iso_date,
                                "hlavni_cisla": sorted(hlavni),
                                "hlavni_poradi": hlavni,
                                "mega_cislo": mega,
                            }
                            added += 1
                            print(f"[+{added}] {cz_date} | {sorted(hlavni)} + Mega: {mega}")
            page += 1
            time.sleep(0.4)
finally:
    driver.quit()

final_list = sorted(existing_draws.values(), key=lambda x: x["iso_datum"])
tmp_file = JSON_FILE.with_suffix(".json.tmp")
with open(tmp_file, "w", encoding="utf-8") as f:
    json.dump(final_list, f, ensure_ascii=False, separators=(",", ":"))
os.replace(tmp_file, JSON_FILE)

if final_list:
    write_log(f"OK Megamaxa: Doplneno {added} novych. Celkem v archivu: {len(final_list)} (od {final_list[0]['datum']} do {final_list[-1]['datum']}).")
else:
    write_log("OK Megamaxa: Doplneno 0 novych. Celkem v archivu: 0.")


