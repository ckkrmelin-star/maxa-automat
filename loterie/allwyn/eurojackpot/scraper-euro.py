import json
import os
import time
from datetime import date
from bs4 import BeautifulSoup
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_URL = "https://euro-jackpot.net"
VYSTUPNI_SOUBOR = os.path.join(BASE_DIR, "eurojackpot_komplet.json")

# Nastavení relace s automatickým opakováním při výpadku sítě
session = requests.Session()
session.headers.update(
    {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
)
retries = Retry(
    total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504]
)
session.mount("https://", HTTPAdapter(max_retries=retries))

kompletni_data = []

# Dynamicky od 2012 (první rok Eurojackpotu) po aktuální rok
for rok in range(2012, date.today().year + 1):
  archiv_url = f"{BASE_URL}/cs/vysledky-archiv-{rok}"
  print(f"Stahuji rok {rok}...")

  resp = session.get(archiv_url)
  if resp.status_code != 200:
    print(f"Nelze načíst rok {rok}")
    continue

  soup = BeautifulSoup(resp.text, "html.parser")

  for row in soup.select("table tr"):
    cols = row.find_all("td")
    if len(cols) < 2:
      continue

    odkaz = cols[0].find("a")
    datum = cols[0].get_text(strip=True)
    cisla = [li.get_text(strip=True) for li in cols[1].find_all("li")]

    if len(cisla) != 7 or not odkaz:
      continue

    zaznam = {
        "rok": rok,
        "datum": datum,
        "hlavni_cisla": [int(c) for c in cisla[:5]],
        "dodatkova_cisla": [int(c) for c in cisla[5:]],
        "vyhry": [],
    }

    # Stažení detailu výher (výpadek sítě nezabije celý běh)
    detail_url = BASE_URL + odkaz["href"]
    time.sleep(0.4)

    try:
      detail_resp = session.get(detail_url)
    except requests.RequestException as e:
      print(f"  Chyba detailu {detail_url}: {e}")
      detail_resp = None

    if detail_resp is not None and detail_resp.status_code == 200:
      detail_soup = BeautifulSoup(detail_resp.text, "html.parser")
      for v_row in detail_soup.select("table tr"):
        v_cols = v_row.find_all("td")
        if len(v_cols) >= 3:
          zaznam["vyhry"].append({
              "poradi": v_cols[0].get_text(strip=True),
              "vyhra": v_cols[1].get_text(strip=True),
              "pocet_vyhercu": v_cols[2].get_text(strip=True),
          })

    kompletni_data.append(zaznam)

  # Průběžné uložení JSON souboru po dokončení každého roku
  with open(VYSTUPNI_SOUBOR, "w", encoding="utf-8") as f:
    json.dump(kompletni_data, f, ensure_ascii=False, indent=2)
  print(f"  Rok {rok} uložen (celkem záznamů: {len(kompletni_data)})")

print(f"Hotovo! Všechna data jsou v souboru {VYSTUPNI_SOUBOR}.")
