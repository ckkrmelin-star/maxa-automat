import json
import os
import numpy as np
import pandas as pd

# =====================================================================
# 1. NAČTENÍ REÁLNÉHO SOUBORU S HISTORIÍ TAHŮ
# =====================================================================
# SEM NAPIŠTE PŘESNÝ NÁZEV VAŠEHO JSON SOUBORU:
NAZEV_SOUBORU = "data.json"

if not os.path.exists(NAZEV_SOUBORU):
    print(
        f"❌ CHYBA: Soubor '{NAZEV_SOUBORU}' nebyl v této složce nalezen!"
    )
    print("Ujistěte se, že je skript i JSON soubor ve stejném adresáři.")
    exit()

print(f"📖 Načítám reálná data ze souboru: {NAZEV_SOUBORU}...")

with open(NAZEV_SOUBORU, "r", encoding="utf-8") as f:
    data = json.load(f)

# Kontrola struktury vašeho třetího JSON souboru
if "draws" not in data:
    print(
        "❌ CHYBA: Načtený soubor nemá správnou strukturu. Chybí klíč 'draws'."
    )
    exit()

draws = data["draws"]
total_draws = len(draws)
TOTAL_NUMBERS = 49
last_draw = draws[-1]

print(f"✅ Úspěšně načteno {total_draws} chronologických slosování.")
print(f"📅 Datum stažení dat: {data.get('downloaded', 'Neznámo')}")
print(f"🔮 Poslední odehraný tah v databázi: {last_draw}\n")

# Příprava tabulky pro ukládání dat z pěti sub-modelů
ensemble_df = pd.DataFrame({"Cislo": range(1, TOTAL_NUMBERS + 1)})

# =====================================================================
# SUB-MODEL 1: GLOBÁLNÍ FREKVENCE (Váha v Ensemble: 15%)
# =====================================================================
global_counts = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
for tah in draws:
    for num in tah:
        if 1 <= num <= TOTAL_NUMBERS:
            global_counts[num] += 1

m1_scores = [global_counts[i] for i in range(1, TOTAL_NUMBERS + 1)]
ensemble_df["M1_Global"] = (m1_scores - np.min(m1_scores)) / (
    np.max(m1_scores) - np.min(m1_scores)
)

# =====================================================================
# SUB-MODEL 2: KRÁTKODOBÉ MOMENTUM / TREND (Váha v Ensemble: 25%)
# =====================================================================
window_size = 50
short_counts = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
for tah in draws[-window_size:]:
    for num in tah:
        if 1 <= num <= TOTAL_NUMBERS:
            short_counts[num] += 1

m2_scores = [short_counts[i] for i in range(1, TOTAL_NUMBERS + 1)]
ensemble_df["M2_Momentum"] = (m2_scores - np.min(m2_scores)) / (
    np.max(m2_scores) - np.min(m2_scores)
)

# =====================================================================
# SUB-MODEL 3: ANALÝZA ABSENCE / COLD NUMBERS (Váha v Ensemble: 25%)
# =====================================================================
absence = {i: 0 for i in range(1, TOTAL_NUMBERS + 1)}
for i in range(1, TOTAL_NUMBERS + 1):
    steps = 0
    for j in range(len(draws) - 1, -1, -1):
        if i in draws[j]:
            break
        steps += 1
    absence[i] = steps

m3_scores = [absence[i] for i in range(1, TOTAL_NUMBERS + 1)]
ensemble_df["M3_Gap"] = (m3_scores - np.min(m3_scores)) / (
    np.max(m3_scores) - np.min(m3_scores)
)

# =====================================================================
# SUB-MODEL 4: PÁROVÁ KORELACE / MATICE SOUVISLOSTÍ (Váha v Ensemble: 20%)
# =====================================================================
correlation_matrix = np.zeros((TOTAL_NUMBERS + 1, TOTAL_NUMBERS + 1))
for idx in range(len(draws) - 1):
    tah_aktualni = draws[idx]
    tah_nasledujici = draws[idx + 1]
    for num_a in tah_aktualni:
        for num_b in tah_nasledujici:
            if 1 <= num_a <= TOTAL_NUMBERS and 1 <= num_b <= TOTAL_NUMBERS:
                correlation_matrix[num_a][num_b] += 1

m4_scores = []
for i in range(1, TOTAL_NUMBERS + 1):
    score_for_num = sum(
        [
            correlation_matrix[last_num][i]
            for last_num in last_draw
            if 1 <= last_num <= TOTAL_NUMBERS
        ]
    )
    m4_scores.append(score_for_num)

ensemble_df["M4_Correlation"] = (m4_scores - np.min(m4_scores)) / (
    np.max(m4_scores) - np.min(m4_scores)
)

# =====================================================================
# SUB-MODEL 5: MARKOVOVY ŘETĚZCE / PŘECHODOVÝ STAV (Váha v Ensemble: 15%)
# =====================================================================
transition_counts = {
    i: {j: 0 for j in range(1, TOTAL_NUMBERS + 1)}
    for i in range(1, TOTAL_NUMBERS + 1)
}
for idx in range(len(draws) - 1):
    for n1 in draws[idx]:
        for n2 in draws[idx + 1]:
            if 1 <= n1 <= TOTAL_NUMBERS and 1 <= n2 <= TOTAL_NUMBERS:
                transition_counts[n1][n2] += 1

m5_scores = []
for i in range(1, TOTAL_NUMBERS + 1):
    markov_sum = sum(
        [
            transition_counts[last_num][i] / max(1, global_counts[last_num])
            for last_num in last_draw
            if 1 <= last_num <= TOTAL_NUMBERS
        ]
    )
    m5_scores.append(markov_sum)

ensemble_df["M5_Markov"] = (m5_scores - np.min(m5_scores)) / (
    np.max(m5_scores) - np.min(m5_scores)
)

# =====================================================================
# 3. KOMBINOVANÉ VÁŽENÉ HLASOVÁNÍ (WEIGHTED VOTING ENSEMBLE)
# =====================================================================
ensemble_df["Final_Ensemble_Score"] = (
    (ensemble_df["M1_Global"] * 0.15)
    + (ensemble_df["M2_Momentum"] * 0.25)
    + (ensemble_df["M3_Gap"] * 0.25)
    + (ensemble_df["M4_Correlation"] * 0.20)
    + (ensemble_df["M5_Markov"] * 0.15)
)

# Seřazení a výběr 5 metodologicky nejlepších čísel
top_5_robust = ensemble_df.sort_values(
    by="Final_Ensemble_Score", ascending=False
).head(5)

# =====================================================================
# 4. FINÁLNÍ VÝSTUP DO KONZOLE
# =====================================================================
print("📊 VÝSTUP 5S-ENSEMBLE MODELU NAD REÁLNÝMI DATA:")
print("-" * 75)
for idx, row in top_5_robust.iterrows():
    num = int(row["Cislo"])
    print(
        f"Číslo: {num:2d} | Celkové skóre: {row['Final_Ensemble_Score']:.4f} "
        f"(Absence: {absence[num]:2d} tahů, Celkem v historii: {global_counts[num]}x, V okně 50 tahů: {short_counts[num]}x)"
    )
print("-" * 75)
print(
    f"🎯 DOPORUČENÁ PĚTKA PRO MAXA KOMBI PLUS: {list(top_5_robust['Cislo'].astype(int))}"
)
