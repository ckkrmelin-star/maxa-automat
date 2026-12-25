import json
import os
import time
from datetime import datetime
import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "extrarenta_archiv.json")
LOG_FILE = os.path.join(BASE_DIR, "scraper_extrarenta_log.txt")

API_SLUGS = ["extra-renta", "extrarenta"]
BASE_API = "https://allwyn.cz" + "/api/draw-info"
PAST_DRAWS_TEMPLATE = BASE_API + "/past-draws/{slug}"
DRAW_DETAIL_TEMPLATE = BASE_API + "/draws/universal/v2/{slug}/{draw_id}"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "cs-CZ,cs;q=0.9",
    "Referer": "https://www.allwyn.cz/loterie/extra-renta/kontrola-a-vysledky",
}


def write_log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def get_past_draws(session):
    for slug in API_SLUGS:
        url = PAST_DRAWS_TEMPLATE.format(slug=slug)
        resp = session.get(url, headers=HEADERS, timeout=20)
        if resp.status_code == 200:
            return slug, resp.json()
    raise RuntimeError("Nepodařilo se načíst seznam tahů z Allwyn API (zkontrolujte připojení nebo URL).")


def fetch_draw_detail(session, slug, draw_id):
    url = DRAW_DETAIL_TEMPLATE.format(slug=slug, draw_id=draw_id)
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
    if not drums or len(drums[0]) < 7:
        return None

    cisla_poradi = [int(x) for x in drums[0][:7]]
    extra_num = main_games[0].get("extraNumber")
    extra_num = int(extra_num) if extra_num is not None else None

    return {
        "datum": cz_date,
        "iso_datum": iso_date,
        "cisla_poradi": cisla_poradi,
        "dodatkove": extra_num,
    }


def main():
    existing_draws = {}
    if os.path.exists(JSON_FILE):
        with open(JSON_FILE, "r", encoding="utf-8") as f:
            for item in json.load(f):
                if item.get("iso_datum"):
                    existing_draws[item["iso_datum"]] = item
    print(f"V archivu {JSON_FILE} je aktuálně uloženo {len(existing_draws)} losování.")

    session = requests.Session()
    slug, past_list = get_past_draws(session)
    print(f"API připojeno ({slug}), dostupných záznamů v seznamu: {len(past_list)}")

    # Při prvním spuštění stáhne vše z API, při dalších jen posledních 20 tahů
    limit = len(past_list) if len(existing_draws) == 0 else 20
    added = 0

    for item in past_list[:limit]:
        iso_date = item.get("date", "")[:10]
        draw_id = item.get("id")
        if not iso_date or not draw_id or iso_date in existing_draws:
            continue

        try:
            detail = fetch_draw_detail(session, slug, draw_id)
            if detail:
                existing_draws[iso_date] = detail
                added += 1
                print(f"[+{added}] Doplněno: {detail['datum']} | {detail['cisla_poradi']} + {detail['dodatkove']}")
            time.sleep(0.15)
        except Exception as e:
            write_log(f"CHYBA při stahování drawId={draw_id} ({iso_date}): {e}")

    final_list = sorted(existing_draws.values(), key=lambda x: x["iso_datum"])
    tmp_file = JSON_FILE + ".tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp_file, JSON_FILE)

    write_log(f"OK Extra Renta: Doplněno {added} nových. Celkem v archivu: {len(final_list)}.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        write_log(f"KRITICKÁ CHYBA: {e}")
