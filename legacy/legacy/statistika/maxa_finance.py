import json
import os
from itertools import combinations
import sys

SOUBOR_DAT = "data.json"

if not os.path.exists(SOUBOR_DAT):
    print("CHYBA: Soubor data.json nenalezen!")
    input("Stisknite Enter pro zavreni...")
    exit()

print("Nacitam data.json...")
draws = []
current_draw = []

with open(SOUBOR_DAT, "r", encoding="utf-8") as f:
    for line in f:
        numbers = ""
        for char in line:
            if char.isdigit():
                numbers += char
            elif numbers:
                num = int(numbers)
                if 1 <= num <= 49:
                    current_draw.append(num)
                    if len(current_draw) == 6:
                        draws.append(current_draw)
                        current_draw = []
                numbers = ""

total_draws = len(draws)
print(f"Nacteno {total_draws} tahu.")

TEST_WINDOW = 1000
START_INDEX = total_draws - TEST_WINDOW

celkove_investovano = 0
celkove_vyhrano = 0
trefa_3_celkem = 0
trefa_2_celkem = 0

print("Spoustim financni simulaci Kombi Plus (1000 tahu)...")

# --- HLAVNÍ SIMULAČNÍ SMYČKA S INDIKÁTOREM PRŮBĚHU ---
for count, t in enumerate(range(START_INDEX, total_draws), start=1):
    
    # Každých 50 tahů vypíšeme aktuální procenta, aby uživatel viděl pokrok
    if count % 50 == 0 or count == TEST_WINDOW:
        procenta = (count / TEST_WINDOW) * 100
        sys.stdout.write(f"\r⏳ Pokrok simulace: {procenta:.0f}% hotovo ({count}/{TEST_WINDOW} tahu)...")
        sys.stdout.flush()

    past_history = draws[:t]
    realny_vysledek = set(draws[t])
    last_draw_known = past_history[-1]
    TOTAL_NUMBERS = 49

    global_counts = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    for tah in past_history:
        for num in tah: global_counts[num] += 1

    short_counts = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    for tah in past_history[-50:]:
        for num in tah: short_counts[num] += 1

    absence = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    for i in range(1, TOTAL_NUMBERS + 1):
        steps = 0
        for j in range(len(past_history) - 1, -1, -1):
            if i in past_history[j]: break
            steps += 1
        absence[i] = steps

    correlation_matrix = {i: {j: 0 for j in range(1, TOTAL_NUMBERS + 1)} for i in range(1, TOTAL_NUMBERS + 1)}
    for idx in range(len(past_history) - 1):
        tah_a = past_history[idx]
        tah_b = past_history[idx + 1]
        for num_a in tah_a:
            for num_b in tah_b: correlation_matrix[num_a][num_b] += 1

    m4_scores = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    m5_scores = {i: 0.0 for i in range(1, TOTAL_NUMBERS + 1)}

    for i in range(1, TOTAL_NUMBERS + 1):
        m4_scores[i] = sum(correlation_matrix[last_num][i] for last_num in last_draw_known)
        m5_scores[i] = sum(correlation_matrix[last_num][i] / max(1, global_counts[last_num]) for last_num in last_draw_known)

    def get_min_max(d):
        vals = d.values()
        return min(vals), max(vals)

    min1, max1 = get_min_max(global_counts)
    min2, max2 = get_min_max(short_counts)
    min3, max3 = get_min_max(absence)
    min4, max4 = get_min_max(m4_scores)
    min5, max5 = get_min_max(m5_scores)

    def norm(val, v_min, v_max): return 0 if v_max == v_min else (val - v_min) / (v_max - v_min)

    final_scores = []
    for i in range(1, TOTAL_NUMBERS + 1):
        score = (norm(global_counts[i], min1, max1) * 0.15) + (norm(short_counts[i], min2, max2) * 0.25) + (norm(absence[i], min3, max3) * 0.25) + (norm(m4_scores[i], min4, max4) * 0.20) + (norm(m5_scores[i], min5, max5) * 0.15)
        final_scores.append({"number": i, "score": score})

    final_scores.sort(key=lambda x: x["score"], reverse=True)
    
    top_10_numbers = [item["number"] for item in final_scores[:10]]
    vsechny_trojice = list(combinations(top_10_numbers, 3))
    
    celkove_investovano += 240
    
    for trojice in vsechny_trojice:
        trefeno = len(set(trojice).intersection(realny_vysledek))
        if trefeno == 3:
            celkove_vyhrano += 5000
            trefa_3_celkem += 1
        elif trefeno == 2:
            celkove_vyhrano += 40
            trefa_2_celkem += 1

print("\n\n==================================================")
print(" REPORT FINANCNI SIMULACE (KOMBI PLUS - TROJICE)")
print("==================================================")
print(f"Celkem investovano: {celkove_investovano} Kc")
print(f"Celkem vyhrano:     {celkove_vyhrano} Kc")
print(f"Cisty zisk/ztrata:  {celkove_vyhrano - celkove_investovano} Kc")
print(f"Navratnost (ROI):   {(celkove_vyhrano / celkove_investovano) * 100:.2f} %")
print(f"Trefene trojice (5000 Kc): {trefa_3_celkem}x")
print(f"Trefene dvojice (40 Kc):   {trefa_2_celkem}x")
print("==================================================")

with open("financni_report.txt", "w") as f:
    f.write(f"Celkem investovano: {celkove_investovano} Kc\n")
    f.write(f"Celkem vyhrano:     {celkove_vyhrano} Kc\n")
    f.write(f"Cisty zisk/ztrata:  {celkove_vyhrano - celkove_investovano} Kc\n")
    f.write(f"ROI:                {(celkove_vyhrano / celkove_investovano) * 100:.2f} %\n")
    f.write(f"Trojice:            {trefa_3_celkem}x\n")
    f.write(f"Dvojice:            {trefa_2_celkem}x\n")

print("\nZapis do souboru 'financni_report.txt' byl uspesne dokoncen.")
input("\nVypocet hotov. Stisknite Enter pro ukonceni...")

