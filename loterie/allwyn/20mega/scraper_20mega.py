#!/usr/bin/env python3
"""Scraper 20 Mega z oficiálního Allwyn API (20 čísel z 80)."""
import json
import os
import time
from datetime import datetime

import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "20mega_archiv.json")
LOG_FILE = os.path.join(BASE_DIR, "scraper_20mega_log.txt")

PAST_DRAWS_URL = "https://www.allwyn.cz/api/draw-info/past-draws/20mega"
DRAW_DETAIL_URL = "https://www.allwyn.cz/api/draw-info/draws/universal/v2/20mega/{draw_id}"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "cs-CZ,cs;q=0.9",
    "Referer": "https://www.allwyn.cz/loterie/20-mega/kontrola-a-vysledky",
}


def write_log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main():
    existing_draws = {}
    if os.path.exists(JSON_FILE):
        with open(JSON_FILE, "r", encoding="utf-8") as f:
            for item in json.load(f):
                if item.get("iso_datum"):
                    existing_draws[item["iso_datum"]] = item
    print(f"V archivu {JSON_FILE} je aktuálně uloženo {len(existing_draws)} losování.")

    session = requests.Session()
    print(f"Stahuji seznam losování z API: {PAST_DRAWS_URL}")
    resp = session.get(PAST_DRAWS_URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    past_list = resp.json()

    limit = len(past_list) if len(existing_draws) == 0 else 10
    added = 0

    for item in past_list[:limit]:
        iso_date = item.get("date", "")[:10]
        draw_id = item.get("id")
        if not iso_date or not draw_id or iso_date in existing_draws:
            continue

        try:
            detail = fetch_draw_detail(session, draw_id)
            if detail:
                existing_draws[iso_date] = detail
                added += 1
                print(f"[+{added}] Doplněno: {detail['datum']} | {detail['cisla_poradi'][:5]}… ({len(detail['cisla_poradi'])} čísel)")
            time.sleep(0.15)
        except Exception as e:
            write_log(f"CHYBA při stahování drawId={draw_id} ({iso_date}): {e}")

    final_list = sorted(existing_draws.values(), key=lambda x: x["iso_datum"])
    tmp = JSON_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, JSON_FILE)

    write_log(f"OK 20 Mega: Doplněno {added} nových. Celkem v archivu: {len(final_list)}.")


def fetch_draw_detail(session, draw_id):
    """Stáhne detail jednoho slosování – 20 čísel z 80 v přesném pořadí tažení."""
    url = DRAW_DETAIL_URL.format(draw_id=draw_id)
    resp = session.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    data = resp.json()

    draw_date_raw = data.get("drawDate", "")[:10]
    if not draw_date_raw:
        return None

    dt = datetime.strptime(draw_date_raw, "%Y-%m-%d")
    iso_date = dt.strftime("%Y-%m-%d")
    cz_date = dt.strftime("%d.%m.%Y")

    numbers_obj = data.get("numbers") or {}
    main_games = numbers_obj.get("mainGameNumbers") or []
    if not main_games:
        return None

    drums = main_games[0].get("drawingDrums") or []
    if not drums or not drums[0] or len(drums[0]) < 20:
        return None

    cisla_poradi = [int(x) for x in drums[0][:20]]
    if not all(1 <= n <= 80 for n in cisla_poradi):
        return None

    return {
        "datum": cz_date,
        "iso_datum": iso_date,
        "cisla_poradi": cisla_poradi,
        "cisla": sorted(cisla_poradi),
        "soucet": sum(cisla_poradi),
    }


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        write_log(f"KRITICKÁ CHYBA: {e}")
