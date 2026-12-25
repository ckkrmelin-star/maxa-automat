import json
import os
import time
from datetime import datetime
import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "sportka_archiv.json")
CONTROL_FILE = os.path.join(BASE_DIR, "poslednich_10_tahu.txt")
LOG_FILE = os.path.join(BASE_DIR, "scraper_log.txt")

PAST_DRAWS_URL = "https://www.allwyn.cz/api/draw-info/past-draws/sportka"
DRAW_DETAIL_URL = "https://www.allwyn.cz/api/draw-info/draws/universal/v2/sportka/{draw_id}"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "cs-CZ,cs;q=0.9",
    "Referer": "https://www.allwyn.cz/loterie/sportka/kontrola-a-vysledky",
}


def write_log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def log_last_10(draws_list):
    """Vypíše posledních 10 tahů do konzole a uloží je pro kontrolu do TXT souboru."""
    last_10 = draws_list[-10:]
    lines = ["=== KONTROLA: POSLEDNÍCH 10 LOSOVÁNÍ (ŘAZENÍ DLE TAŽENÍ) ==="]
    for d in last_10:
        t1 = f"{d['tah_1_poradi']} + {d['tah_1_dodatkove']}" if d.get("tah_1_poradi") else "neuvedeno"
        t2 = f"{d['tah_2_poradi']} + {d['tah_2_dodatkove']}" if d.get("tah_2_poradi") else "neuvedeno"
        sance = "".join(map(str, d["sance"])) if d.get("sance") else "neuvedeno"
        lines.append(f"{d['datum']} | 1. tah: {t1} | 2. tah: {t2} | Šance: {sance}")

    report = "\n".join(lines)
    print("\n" + report)
    with open(CONTROL_FILE, "w", encoding="utf-8") as f:
        f.write(report + "\n")
    print(f"\nKontrolní přehled uložen do souboru: {CONTROL_FILE}")


def fetch_draw_detail(session, draw_id):
    """Stáhne detail jednoho slosování přímo z oficiálního API Allwyn v přesném pořadí tažení."""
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
    addon_nums = numbers_obj.get("addonNumbers") or []

    if len(main_games) < 2:
        return None

    drums_1 = main_games[0].get("drawingDrums") or []
    drums_2 = main_games[1].get("drawingDrums") or []

    if not drums_1 or not drums_2 or len(drums_1[0]) < 6 or len(drums_2[0]) < 6:
        return None

    tah_1 = [int(x) for x in drums_1[0][:6]]
    dod_1 = main_games[0].get("extraNumber")
    dod_1 = int(dod_1) if dod_1 is not None else None

    tah_2 = [int(x) for x in drums_2[0][:6]]
    dod_2 = main_games[1].get("extraNumber")
    dod_2 = int(dod_2) if dod_2 is not None else None

    sance = [int(x) for x in addon_nums[:6]] if addon_nums else []

    return {
        "datum": cz_date,
        "iso_datum": iso_date,
        "tah_1_poradi": tah_1,
        "tah_1_dodatkove": dod_1,
        "tah_2_poradi": tah_2,
        "tah_2_dodatkove": dod_2,
        "sance": sance,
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
    print(f"Stahuji seznam slosování z API: {PAST_DRAWS_URL}")
    resp = session.get(PAST_DRAWS_URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    past_list = resp.json()

    # Kontrola posledních 15 slosování ze seznamu Allwyn
    recent_items = past_list[:15]
    added = 0
    updated = 0

    for item in recent_items:
        iso_date = item.get("date", "")[:10]
        draw_id = item.get("id")
        if not iso_date or not draw_id:
            continue

        need_fetch = False
        if iso_date not in existing_draws:
            need_fetch = True
        else:
            old = existing_draws[iso_date]
            # Aktualizujeme i záznamy, které byly uloženy vzestupně nebo bez hry Šance
            if (
                not old.get("sance")
                or old.get("tah_1_poradi") == sorted(old.get("tah_1_poradi", []))
                or old.get("tah_2_poradi") == sorted(old.get("tah_2_poradi", []))
            ):
                need_fetch = True

        if not need_fetch:
            continue

        try:
            detail = fetch_draw_detail(session, draw_id)
            if detail:
                if iso_date not in existing_draws:
                    existing_draws[iso_date] = detail
                    added += 1
                    print(f"[+{added}] Doplněno: {detail['datum']} | 1. tah: {detail['tah_1_poradi']} + {detail['tah_1_dodatkove']} | 2. tah: {detail['tah_2_poradi']} + {detail['tah_2_dodatkove']}")
                else:
                    old = existing_draws[iso_date]
                    if old != detail:
                        existing_draws[iso_date] = detail
                        updated += 1
                        print(f"[~{updated}] Opraveno na pořadí tažení: {detail['datum']} | 1. tah: {detail['tah_1_poradi']} | 2. tah: {detail['tah_2_poradi']}")
            time.sleep(0.2)
        except Exception as e:
            write_log(f"CHYBA při stahování drawId={draw_id} ({iso_date}): {e}")

    final_list = sorted(existing_draws.values(), key=lambda x: x["iso_datum"])
    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(final_list, f, ensure_ascii=False, indent=2)

    write_log(f"OK: Doplněno {added} nových, opraveno {updated}. Celkem v archivu: {len(final_list)}.")
    if final_list:
        log_last_10(final_list)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        write_log(f"KRITICKÁ CHYBA: {e}")
