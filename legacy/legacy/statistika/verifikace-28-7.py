import os
import sys
import math
import xml.etree.ElementTree as ET
import zipfile

print("====================================================")
print("  FINÁLNÍ VERIFIKACE LOTERIE: BAYES & CHI-KVADRÁT   ")
print("====================================================")

# Automatické nastavení pracovní složky podle umístění skriptu
SLOZKA_SKRIPTU = os.path.dirname(os.path.abspath(__file__))
if SLOZKA_SKRIPTU:
    os.chdir(SLOZKA_SKRIPTU)

VSTUP_EXCEL = "maxa_data.xlsx"
VYSTUP_HTML = "VÝSLEDEK_VERIFIKACE.html"

if not os.path.exists(VSTUP_EXCEL) and os.path.exists("maxa_data"):
    VSTUP_EXCEL = "maxa_data"

if not os.path.exists(VSTUP_EXCEL):
    print(f"\n[CHYBA] Soubor '{VSTUP_EXCEL}' nebyl nalezen v této složce!")
    input("\nStiskněte Enter pro ukončení...")
    sys.exit()

def nacti_sloupce_d_az_i_z_xlsx(soubor_path):
    print(f"-> Otevírám soubor: {soubor_path}...")
    print("-> Provádím hloubkový sken struktury řádků (skrz celý dokument)...")
    tahy = []
    try:
        with zipfile.ZipFile(soubor_path, 'r') as z:
            strings = []
            if 'xl/sharedStrings.xml' in z.namelist():
                sst_xml = z.read('xl/sharedStrings.xml')
                root_sst = ET.fromstring(sst_xml)
                for si in root_sst.findall('{http://openxmlformats.org}si'):
                    # Podpora pro různé formáty uložení textu v buňce
                    t_el = si.find('{http://openxmlformats.org}t')
                    if t_el is not None:
                        strings.append(t_el.text)
                    else:
                        strings.append("")

            sheet_xml = z.read('xl/worksheets/sheet1.xml')
            root_sheet = ET.fromstring(sheet_xml)
            
            rows_data = {}
            for row in root_sheet.findall('.//{http://openxmlformats.org}row'):
                r_idx = int(row.get('r'))
                
                row_nums = []
                for c in row.findall('{http://openxmlformats.org}c'):
                    r_ref = c.get('r')
                    col_letter = "".join([char for char in r_ref if char.isalpha()])
                    
                    # Kontrola výhradně vašich sloupců D až I
                    if col_letter in ['D', 'E', 'F', 'G', 'H', 'I']:
                        v_el = c.find('{http://openxmlformats.org}v')
                        if v_el is not None:
                            val_str = v_el.text
                            t_attr = c.get('t')
                            
                            if t_attr == 's':
                                idx = int(val_str)
                                val_str = strings[idx] if idx < len(strings) else ""
                                
                            try:
                                num = int(float(val_str))
                                if 1 <= num <= 49:
                                    row_nums.append(num)
                            except:
                                pass
                
                # Pokud řádek obsahuje přesně 6 platných čísel, uložíme ho
                if len(row_nums) == 6:
                    rows_data[r_idx] = sorted(row_nums)
                    
            # Extrakce všech nalezených řádků bez ohledu na to, kde začínají
            for k in sorted(rows_data.keys()):
                tahy.append(rows_data[k])
    except Exception as e:
        print(f"[CHYBA ČTEČKY] Selhalo vnitřní čtení XML struktury: {e}")
        return []
    return tahy

tahy_data = nacti_sloupce_d_az_i_z_xlsx(VSTUP_EXCEL)
total_draws = len(tahy_data)

if total_draws == 0:
    print("\n[CHYBA] Nepodařilo se extrahovat data.")
    print("Zkontrolujte, zda tabulka není uložena v jiném listu než v prvním.")
    print("\n----------------------------------------------------")
    input("Stiskněte Enter pro ukončení...")
    sys.exit()

print(f"-> Úspěšně nalezeno a zpracováno {total_draws} tahů z vaší historie.")
print("-> Spouštím Chi-kvadrát test dobré shody a Bayesův odhad...")

counts = {i: 0 for i in range(1, 50)}
for row in tahy_data:
    for val in row:
        counts[val] += 1

expected_count = total_draws * (6 / 49)
global_chi2 = 0.0
rows_html = ""

def vypocitej_p_hodnotu(x2):
    if x2 < 0: return 1.0
    try:
        p = math.exp(-x2 / 2.0) / math.sqrt(math.pi * x2 / 2.0)
        return min(max(p, 0.0), 1.0)
    except:
        return 1.0

for i in range(1, 50):
    empiric = counts[i]
    x2_val = ((empiric - expected_count) ** 2) / expected_count
    global_chi2 += x2_val
    
    p_val = vypocitej_p_hodnotu(x2_val)
    status = "SIGNÁL (Anomálie)" if p_val < 0.05 else "Náhoda (Šum)"
    status_class = "signal-true" if p_val < 0.05 else "signal-false"
    
    bayes_prob = ((6 + empiric) / (49 + total_draws)) * 100

    rows_html += f"""
    <tr>
        <td><strong>Číslo {i}</strong></td>
        <td>{empiric}x</td>
        <td>{expected_count:.2f}x</td>
        <td>{x2_val:.4f}</td>
        <td>{p_val:.4f}</td>
        <td><span class="{status_class}">{status}</span></td>
        <td><strong>{bayes_prob:.4f} %</strong></td>
    </tr>
    """

def vypocitej_global_p(x2):
    df = 48
    a = 2.0 / (9.0 * df)
    try:
        z = (math.pow(x2 / df, 1.0/3.0) - (1.0 - a)) / math.sqrt(a)
        t = 1.0 / (1.0 + 0.2316419 * abs(z))
        d = 0.3989423 * math.exp(-z * z / 2.0)
        p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))))
        if z > 0: p = 1.0 - p
        return min(max(p, 0.0), 1.0)
    except:
        return 0.5

global_p = vypocitej_global_p(global_chi2)

html_content = f"""<!DOCTYPE html>
<html lang="cs">
<head>
    <meta charset="UTF-8">
    <title>Matematická Verifikace Loterie</title>
    <style>
        body {{ font-family: 'Segoe UI', sans-serif; background-color: #f8fafc; color: #1e293b; padding: 30px; }}
        .container {{ max-width: 1300px; margin: 0 auto; }}
        h1 {{ color: #0f172a; border-bottom: 2px solid #e2e8f0; padding-bottom: 15px; font-size: 26px; }}
        .global-stats {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 25px; }}
        .stat-card {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); border-top: 4px solid #334155; }}
        .stat-card.alert-active {{ border-top: 4px solid #ef4444; background-color: #fef2f2; }}
        .stat-card h3 {{ margin: 0 0 10px 0; font-size: 14px; color: #64748b; text-transform: uppercase; }}
        .stat-card .value {{ font-size: 24px; font-weight: bold; color: #0f172a; }}
        .stat-card .desc {{ font-size: 13px; color: #64748b; margin-top: 5px; }}
        table {{ width: 100%; border-collapse: collapse; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        th {{ background-color: #334155; color: white; padding: 12px; text-align: left; font-size: 14px; }}
        td {{ padding: 12px; border-bottom: 1px solid #f1f5f9; font-size: 14px; }}
        .signal-true {{ background-color: #fee2e2; color: #991b1b; font-weight: bold; padding: 2px 6px; border-radius: 4px; }}
        .signal-false {{ color: #64748b; }}
    </style>
</head>
<body>
<div class="container">
    <h1>Matematicko-Statistická Verifikace Osudí</h1>
    
    <div class="global-stats">
        <div class="stat-card {'alert-active' if global_p < 0.05 else ''}">
            <h3>Globální Chi-Kvadrát Test Osudí</h3>
            <div class="value">p = {global_p:.4f}</div>
            <div class="desc">{'⚠️ OSUDÍ VYSOKÝ SIGNÁL ANOMÁLIE!' if global_p < 0.05 else '✅ ČISTÁ NÁHODA (ŠUM): Odchylky osudí jsou v normě.'} (Hodnota Chi2 = {global_chi2:.2f})</div>
        </div>
        <div class="stat-card">
            <h3>Rozsah a Velikost Dat</h3>
            <div class="value">{total_draws:,} tahů</div>
            <div class="desc">Data úspěšně načtena interním dekodérem XML ze sloupců D až I.</div>
        </div>
    </div>

    <h2>Výsledky testu shody a Bayesovské konvergence pro čísla 1-49</h2>
    <table>
        <thead>
            <tr>
                <th>Číslo</th>
                <th>Empirický výskyt (N)</th>
                <th>Očekávaný výskyt (E)</th>
                <th>Chi-Kvadrát hodnota</th>
                <th>p-hodnota čísla</th>
                <th>Statistický status</th>
                <th>Bayesovská pravděpodobnost (%)</th>
            </tr>
        </thead>
        <tbody>
            {rows_html}
        </tbody>
    </table>
</div>
</body>
</html>
"""

with open(VYSTUPNI_HTML, "w", encoding="utf-8") as f:
    f.write(html_content)

print(f"\n[OK] Hotovo! Celá historie byla úspěšně prohledána a analyzována.")
print(f"Výsledná vědecká zpráva byla uložena do: '{VYSTUPNI_HTML}'")
print("\n----------------------------------------------------")
input("Stiskněte Enter pro ukončení programu...")
