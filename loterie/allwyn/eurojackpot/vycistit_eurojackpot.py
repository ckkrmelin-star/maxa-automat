import json
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_FILE = os.path.join(BASE_DIR, "eurojackpot_komplet.json")
OUT_FILE = os.path.join(BASE_DIR, "eurojackpot_archiv.json")

MESICE = {
    "ledna": 1, "února": 2, "března": 3, "dubna": 4,
    "května": 5, "června": 6, "července": 7, "srpna": 8,
    "září": 9, "října": 10, "listopadu": 11, "prosince": 12
}

with open(SRC_FILE, "r", encoding="utf-8") as f:
    raw_data = json.load(f)

cleaned = {}
for item in raw_data:
    datum_txt = item.get("datum", "")
    m = re.search(r"(\d{1,2})\.\s*([a-záéíóúůýčďěňřšťž]+)\s*(\d{4})", datum_txt, re.IGNORECASE)
    if not m:
        continue
    den = int(m.group(1))
    mesic_str = m.group(2).lower()
    rok = int(m.group(3))
    mesic = MESICE.get(mesic_str)
    if not mesic:
        continue

    iso_datum = f"{rok:04d}-{mesic:02d}-{den:02d}"
    cz_datum = f"{den:02d}.{mesic:02d}.{rok:04d}"

    hlavni = item.get("hlavni_cisla", [])
    euro = item.get("dodatkova_cisla", [])
    if len(hlavni) == 5 and len(euro) == 2:
        cleaned[iso_datum] = {
            "datum": cz_datum,
            "iso_datum": iso_datum,
            "hlavni_poradi": [int(x) for x in hlavni],
            "euro_poradi": [int(x) for x in euro],
        }

final_list = sorted(cleaned.values(), key=lambda x: x["iso_datum"])
with open(OUT_FILE, "w", encoding="utf-8") as f:
    json.dump(final_list, f, ensure_ascii=False, separators=(",", ":"))

print(f"Vyčištěno! Celkem uloženo {len(final_list)} tahů do {OUT_FILE} (od {final_list[0]['datum']} do {final_list[-1]['datum']}).")

