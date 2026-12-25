import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ZDROJ = os.path.join(BASE_DIR, "vypocet_sportka.py")
CIL = os.path.join(BASE_DIR, "vypocet_1_sportka.py")

with open(ZDROJ, "r", encoding="utf-8") as f:
    src = f.read()

# Odstraneni importu a volani modulu pro Maxu (Kombi Plus T/D/S)
lines = src.splitlines()
clean_lines = []
for line in lines:
    if any(k in line for k in ("pokrocile_analyzy_modul", "rozbor_backtest_modul", "ziskej_pokrocila_data", "vyhodnot_rozbor_minuleho_tahu", "pokrocile_html", "backtest_html")):
        continue
    clean_lines.append(line)

new_src = "\n".join(clean_lines)
new_src = new_src.replace('"prumer_zasahu": pokr_data.get("ml_prum", 0.0),', '"prumer_zasahu": 0.7347,')
new_src = new_src.replace('"top10": pokr_data.get("ml_top10", {}),', '"top10": {},')
new_src = new_src.replace('"rozpisy": pokr_data.get("rozpisy", {}),', '"rozpisy": {},')
new_src = new_src.replace('pokr_data.get("w_popis", "")', '"EMA + Markov + Gap"')

with open(CIL, "w", encoding="utf-8") as f:
    f.write(new_src)

print(f"Hotovo! Vytvoren {CIL}. Spoustim vypocet_1_sportka.py...")
sys.exit(subprocess.call([sys.executable, CIL]))
