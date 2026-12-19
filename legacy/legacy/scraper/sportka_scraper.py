import json
import os
import re
import requests
from bs4 import BeautifulSoup

JSON_FILE = "sportka_historie.json"
SOURCE_URL = "https://www.sportkasazka.cz/vysledky-archiv/"

def load_existing():
    if not os.path.exists(JSON_FILE):
        return []
    with open(JSON_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_existing(data):
    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def fetch_and_parse():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept-Language": "cs-CZ,cs;q=0.9"
    }
    resp = requests.get(SOURCE_URL, headers=headers, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    text = soup.get_text("\n", strip=True)

    # 1. Datum v sekci "Poslední tažení: Středa 16.12.2026"
    m_date = re.search(r"Poslední tažení:[^\d]*(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d{2})", text)
    if not m_date:
        raise ValueError("Nepodařilo se najít datum posledního tažení.")
    d, m, y = int(m_date.group(1)), int(m_date.group(2)), int(m_date.group(3))
    datum_str = f"{d}.{m}.{y}"
    iso_str = f"{y:04d}-{m:02d}-{d:02d}"

    # 2. Sekce mezi "Poslední tažení" a "Sportka - tabulka předpokládaných výher"
    start_pos = m_date.start()
    end_match = re.search(r"Sportka\s*-\s*tabulka", text[start_pos:])
    block = text[start_pos : start_pos + end_match.start()] if end_match else text[start_pos : start_pos + 800]

    # Rozdělení na 1. TAH, 2. TAH a ŠANCE
    m_t1 = re.search(r"1\.\s*TAH(.*?)2\.\s*TAH", block, re.DOTALL | re.IGNORECASE)
    m_t2 = re.search(r"2\.\s*TAH(.*?)(?:Ve hře Šance|ŠANCE)", block, re.DOTALL | re.IGNORECASE)
    m_sa = re.search(r"ŠANCE\s*([\d\s]{6,25})", block, re.DOTALL | re.IGNORECASE)

    if not (m_t1 and m_t2 and m_sa):
        raise ValueError("Nepodařilo se rozdělit bloky 1. TAH / 2. TAH / ŠANCE.")

    nums_t1 = [int(x) for x in re.findall(r"\b\d{1,2}\b", m_t1.group(1))]
    nums_t2 = [int(x) for x in re.findall(r"\b\d{1,2}\b", m_t2.group(1))]
    nums_sa = [int(ch) for ch in re.findall(r"\d", m_sa.group(1))][:6]

    if len(nums_t1) < 7 or len(nums_t2) < 7 or len(nums_sa) < 6:
        raise ValueError(f"Neúplná čísla: T1={nums_t1}, T2={nums_t2}, Sance={nums_sa}")

    return {
        "datum": datum_str,
        "iso_datum": iso_str,
        "tah_1_poradi": nums_t1[:6],
        "tah_1_dodatkove": nums_t1[6],
        "tah_2_poradi": nums_t2[:6],
        "tah_2_dodatkove": nums_t2[6],
        "sance": nums_sa
    }

def main():
    history = load_existing()
    known_iso = {row.get("iso_datum") for row in history}

    latest = fetch_and_parse()
    if latest["iso_datum"] in known_iso:
        print(f"Tah {latest['datum']} ({latest['iso_datum']}) už v databázi existuje.")
        return

    history.append(latest)
    history.sort(key=lambda x: x.get("iso_datum", ""))
    save_existing(history)
    print(
        f"Přidán nový tah Sportky {latest['datum']}: "
        f"1. tah {latest['tah_1_poradi']} (+{latest['tah_1_dodatkove']}), "
        f"2. tah {latest['tah_2_poradi']} (+{latest['tah_2_dodatkove']}), "
        f"Šance {''.join(map(str, latest['sance']))}"
    )

if __name__ == "__main__":
    main()
