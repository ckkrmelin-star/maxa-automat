import json
import os
from itertools import combinations
import sys

SOUBOR_DAT = "data.json"

if not os.path.exists(SOUBOR_DAT):
    print(f"❌ CHYBA: Soubor '{SOUBOR_DAT}' nebyl v této složce nalezen!")
    print("Ujistěte se, že váš aktualizovaný soubor se jmenuje data.json a je v této složce.")
    input("Stiskněte Enter pro ukončení...")
    exit()

print(f"📖 Načítám historii ze souboru {SOUBOR_DAT}...")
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

if total_draws < 1005:
    print(f"❌ CHYBA: Soubor obsahuje pouze {total_draws} tahů. Pro finanční simulaci 1000 tahů je potřeba větší historie.")
    input("Stiskněte Enter pro ukončení...")
    exit()

last_draw_real = draws[-1]

# =====================================================================
# ČÁST 1: FINANČNÍ SIMULACE MINULOSTI (1000 TAHŮ)
# =====================================================================
TEST_WINDOW = 1000 
START_INDEX = total_draws - TEST_WINDOW

vklad_kombi_plus = 0
vyhra_kombi_plus = 0
plus_trefa_3 = 0
plus_trefa_2 = 0

vklad_kombi_klasik = 0
vyhra_kombi_klasik = 0
klasik_trefa_dvojic = 0
klasik_trefa_trojic = 0

print(f"\n⏳ Spouštím simultánní finanční simulaci za posledních {TEST_WINDOW} tahů...")

for count, t in enumerate(range(START_INDEX, total_draws), start=1):
    if count % 100 == 0 or count == TEST_WINDOW:
        sys.stdout.write(f"\r-> Výpočet minulosti: {(count/TEST_WINDOW)*100:.0f}% hotovo...")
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
        for num_a in past_history[idx]:
            for num_b in past_history[idx + 1]: correlation_matrix[num_a][num_b] += 1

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
    
    # --- SIMULACE TYPU KOMBI PLUS ---
    vsechny_trojice = list(combinations(top_10_numbers, 3))
    vklad_kombi_plus += 240
    for trojice in vsechny_trojice:
        trefeno = len(set(trojice).intersection(realny_vysledek))
        if trefeno == 3:
            vyhra_kombi_plus += 5000
            plus_trefa_3 += 1
        elif trefeno == 2:
            vyhra_kombi_plus += 40
            plus_trefa_2 += 1

    # --- SIMULACE TYPU KOMBI KLASIK ---
    d1, d2, d3 = top_10_numbers[:2], top_10_numbers[2:4], top_10_numbers[4:6]
    t1, t2, t3 = top_10_numbers[:3], top_10_numbers[3:6], top_10_numbers[5:8]
    vklad_kombi_klasik += 60
    for skupina_2 in [d1, d2, d3]:
        if set(skupina_2).issubset(realny_vysledek):
            vyhra_kombi_klasik += 100
            klasik_trefa_dvojic += 1
    for skupina_3 in [t1, t2, t3]:
        if set(skupina_3).issubset(realny_vysledek):
            vyhra_kombi_klasik += 2500
            klasik_trefa_trojic += 1

report_text = f"""
==================================================
 📊 SROVNÁVACÍ FINANČNÍ REPORT MINULOSTI ({TEST_WINDOW} TAHŮ)
==================================================
📊 VERIFIKACE DATABÁZE:
 -> Celkový počet načtených slosování v souboru: {total_draws}
 -> Úplně poslední evidovaný reálný tah:         {last_draw_real}
--------------------------------------------------
1. TYP SÁZKY: KOMBI PLUS (Rozpis 120 trojic z TOP 10)
 -> Celkem investováno: {vklad_kombi_plus} Kč
 -> Celkem vyhráno:     {vyhra_kombi_plus} Kč
 -> Čistý zisk:        {vyhra_kombi_plus - vklad_kombi_plus} Kč
 -> Návratnost (ROI):   {(vyhra_kombi_plus / vklad_kombi_plus) * 100:.2f} %
 -> Trefené plné trojice (5 000 Kč): {plus_trefa_3}x
--------------------------------------------------
2. TYP SÁZKY: KOMBI KLASIK (Zúžené 3 dvojice + 3 trojice)
 -> Celkem investováno: {vklad_kombi_klasik} Kč
 -> Celkem vyhráno:     {vyhra_kombi_klasik} Kč
 -> Čistý zisk/ztráta:  {vyhra_kombi_klasik - vklad_kombi_klasik} Kč
 -> Návratnost (ROI):   {(vyhra_kombi_klasik / vklad_kombi_klasik) * 100:.2f} %
 -> Zásahů skupin Dvojic (100 Kč): {klasik_trefa_dvojic}x
 -> Zásahů skupin Trojic (2 500 Kč): {klasik_trefa_trojic}x
==================================================
"""

print(report_text)

with open("financni_report.txt", "w", encoding="utf-8") as f_fin:
    f_fin.write(report_text)

# =====================================================================
# ČÁST 2: AKTUÁLNÍ PŘEDPOVĚDI PRO REÁLNÉ SÁZKY (DNES)
# =====================================================================
print("🔮 Generuji finální rozbory a tikety pro nadcházející tah...")

global_counts = {i: 0 for i in range(1, 50)}
for tah in draws:
    for num in tah: global_counts[num] += 1

short_counts = {i: 0 for i in range(1, 50)}
for tah in draws[-50:]:
    for num in tah: short_counts[num] += 1

absence = {i: 0 for i in range(1, 50)}
for i in range(1, 50):
    steps = 0
    for j in range(total_draws - 1, -1, -1):
        if i in draws[j]: break
        steps += 1
    absence[i] = steps

correlation_matrix = {i: {j: 0 for j in range(1, 50)} for i in range(1, 50)}
for idx in range(total_draws - 1):
    for num_a in draws[idx]:
        for num_b in draws[idx + 1]: correlation_matrix[num_a][num_b] += 1

m4_scores = {i: 0 for i in range(1, 50)}
m5_scores = {i: 0.0 for i in range(1, 50)}
for i in range(1, 50):
    m4_scores[i] = sum(correlation_matrix[last_num][i] for last_num in last_draw_real)
    m5_scores[i] = sum(correlation_matrix[last_num][i] / max(1, global_counts[last_num]) for last_num in last_draw_real)

min1, max1 = get_min_max(global_counts)
min2, max2 = get_min_max(short_counts)
min3, max3 = get_min_max(absence)
min4, max4 = get_min_max(m4_scores)
min5, max5 = get_min_max(m5_scores)

final_scores = []
for i in range(1, 50):
    score = (norm(global_counts[i], min1, max1) * 0.15) + (norm(short_counts[i], min2, max2) * 0.25) + (norm(absence[i], min3, max3) * 0.25) + (norm(m4_scores[i], min4, max4) * 0.20) + (norm(m5_scores[i], min5, max5) * 0.15)
    final_scores.append({"number": i, "score": score})

final_scores.sort(key=lambda x: x["score"], reverse=True)
top_10 = [item["number"] for item in final_scores[:10]]

d1, d2, d3 = top_10[:2], top_10[2:4], top_10[4:6]
t1, t2, t3 = top_10[:3], top_10[3:6], top_10[5:8]

print("\n==================================================")
print(" 🎯 AKTUÁLNÍ ROZPISY PRO VAŠE TIKETY")
print("==================================================")
print(f"Top 10 nejsilnějších čísel modelu: {top_10}")
print("-" * 50)
print("👉 VARIANTA A: ČISTÉ KOMBI KLASIK (Cena: 60 Kč)")
print(f" Skupina Dvojice 1: {d1} [10 Kč]")
print(f" Skupina Dvojice 2: {d2} [10 Kč]")
print(f" Skupina Dvojice 3: {d3} [10 Kč]")
print(f" Skupina Trojice 1: {t1} [10 Kč]")
print(f" Skupina Trojice 2: {t2} [10 Kč]")
print(f" Skupina Trojice 3: {t3} [10 Kč]")
print("-" * 50)
print("👉 VARIANTA B: KOMBI PLUS (Cena: 240 Kč)")
print(f" Na tiketu zaškrtněte celou desítku: {top_10}")
print(f" Zvolte rozpis na 'Trojice' s vkladem 2 Kč na kombinaci.")
print("==================================================")

with open("tiket.txt", "w", encoding="utf-8") as f:
    f.write(f"==================================================\n")
    f.write(f"🎯 MAXA PREDIKCE - NAČTENO {total_draws} TAHŮ\n")
    f.write(f"==================================================\n\n")
    f.write(f"Všech 10 čísel: {top_10}\n\n")
    f.write("A) ROZPIS PRO ČISTÉ KOMBI KLASIK:\n")
    f.write(f"Dvojice: {d1}, {d2}, {d3}\nTrojice: {t1}, {t2}, {t3}\n\n")
    f.write("B) ROZPIS PRO KOMBI PLUS:\n")
    f.write(f"Všech 10 čísel rozepsat na kompletní trojice (120 kombinací po 2 Kč).\n")

print("\n💾 Statistiky uloženy do 'financni_report.txt' a tikety do 'tiket.txt'.")
input("\nVýpočty kompletně dokončeny. Stiskněte Enter pro zavření...")
