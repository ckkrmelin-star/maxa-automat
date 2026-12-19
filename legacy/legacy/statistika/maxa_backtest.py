import json
import os

SOUBOR_DAT = "data.json"

if not os.path.exists(SOUBOR_DAT):
    print(f"❌ CHYBA: Soubor '{SOUBOR_DAT}' nebyl nalezen!")
    exit()

print(f"📖 Načítám kompletní historii z {SOUBOR_DAT} pro zpětné testování...")

# --- 1. RYCHLÉ NAČTENÍ DAT ---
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
print(f"✅ Úspěšně načteno {total_draws} slosování.")

# --- CONFIGURACE BACKTESTU ---
# Kolik posledních tahů budeme simulovat (testovat zpětně)
TEST_WINDOW = 1000 
START_INDEX = total_draws - TEST_WINDOW

print(f"⏳ Spouštím simulaci sázek nad posledními {TEST_WINDOW} tahy...")
print("To může trvat cca 5-10 sekund, model počítá 5 vrstev pro každý tah samostatně...\n")

# Statistiky tref
hits_stats = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0}

# --- 2. SIMULAČNÍ SMYČKA TAH PO TAHU ---
for t in range(START_INDEX, total_draws):
    # Model smí znát historii POUZE do tahu t-1 (žádné nahlížení do budoucnosti!)
    past_history = draws[:t]
    realny_vysledek = set(draws[t])
    last_draw_known = past_history[-1]
    
    TOTAL_NUMBERS = 49

    # 1. Globální frekvence do bodu t-1
    global_counts = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    for tah in past_history:
        for num in tah:
            global_counts[num] += 1

    # 2. Krátkodobé momentum do bodu t-1
    short_counts = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    for tah in past_history[-50:]:
        for num in tah:
            short_counts[num] += 1

    # 3. Gap / Absence do bodu t-1
    absence = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    for i in range(1, TOTAL_NUMBERS + 1):
        steps = 0
        for j in range(len(past_history) - 1, -1, -1):
            if i in past_history[j]:
                break
            steps += 1
        absence[i] = steps

    # 4 & 5. Korelační matice a Markov do bodu t-1
    correlation_matrix = {i: {j: 0 for j in range(1, TOTAL_NUMBERS + 1)} for i in range(1, TOTAL_NUMBERS + 1)}
    for idx in range(len(past_history) - 1):
        tah_a = past_history[idx]
        tah_b = past_history[idx + 1]
        for num_a in tah_a:
            for num_b in tah_b:
                correlation_matrix[num_a][num_b] += 1

    m4_scores = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
    m5_scores = {i: 0.0 for i in range(1, TOTAL_NUMBERS + 1)}

    for i in range(1, TOTAL_NUMBERS + 1):
        m4_scores[i] = sum(correlation_matrix[last_num][i] for last_num in last_draw_known)
        m5_scores[i] = sum(correlation_matrix[last_num][i] / max(1, global_counts[last_num]) for last_num in last_draw_known)

    # Normalizace
    def get_min_max(d):
        vals = d.values()
        return min(vals), max(vals)

    min1, max1 = get_min_max(global_counts)
    min2, max2 = get_min_max(short_counts)
    min3, max3 = get_min_max(absence)
    min4, max4 = get_min_max(m4_scores)
    min5, max5 = get_min_max(m5_scores)

    def norm(val, v_min, v_max):
        return 0 if v_max == v_min else (val - v_min) / (v_max - v_min)

    final_scores = []
    for i in range(1, TOTAL_NUMBERS + 1):
        n1 = norm(global_counts[i], min1, max1)
        n2 = norm(short_counts[i], min2, max2)
        n3 = norm(absence[i], min3, max3)
        n4 = norm(m4_scores[i], min4, max4)
        n5 = norm(m5_scores[i], min5, max5)

        score = (n1 * 0.15) + (n2 * 0.25) + (n3 * 0.25) + (n4 * 0.20) + (n5 * 0.15)
        final_scores.append({"number": i, "score": score})

    # Výběr robustní pětky modelem
    final_scores.sort(key=lambda x: x["score"], reverse=True)
    predikovana_petka = set([item["number"] for item in final_scores[:5]])

    # --- VYHODNOCENÍ TREFY ---
    # Zjistíme průnik (kolik čísel z predikované 5 reálně padlo v tahu 6 čísel)
    trefena_cisla = predikovana_petka.intersection(realny_vysledek)
    pocet_tref = len(trefena_cisla)
    
    hits_stats[pocet_tref] += 1

# --- 3. FINÁLNÍ STATISTICKÝ REPORT ---
print("=========================================================================")
print(f"📊 REPORT ZPĚTNÉHO TESTOVÁNÍ (BACKTEST) ZA POSLEDNÍCH {TEST_WINDOW} TAHŮ")
print("=========================================================================")
print(f"Celkem podáno simulovaných sázek: {TEST_WINDOW}")
print("-" * 75)
for trefa, pocet in hits_stats.items():
    procenta = (pocet / TEST_WINDOW) * 100
    print(f"Trefených čísel: {trefa}x | Nastalo v: {pocet:3d} případech | Úspěšnost: {procenta:6.2f} %")
print("=========================================================================")

# Srovnání s čistou náhodou pro 3 a více tref
úsp_3_model = (hits_stats[3]/TEST_WINDOW)*100
print(f"💡 Poznámka: Model dosáhl u trefy 3 čísel úspěšnosti {úsp_3_model:.2f} %.")
print("Čistě náhodné sázení pěti čísel má u trefy 3 čísel teoretickou šanci cca 1.15 %.")

