#!/usr/bin/env python3
"""Vygeneruje stránky klasických loterií (eurojackpot.html, extrarenta.html,
minirenta.html, megamaxa.html) z jediné šablony. Spouští se ručně po změně
vzhledu:  python web/_generuj_klasiky.py
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))

KONFIG = {
    "extrarenta":  {"nazev": "Extra renta", "emoji": "💰", "popis": "7 čísel + doplňkové číslo (Allwyn)"},
    "minirenta":   {"nazev": "Mini renta", "emoji": "🪙", "popis": "7 čísel, denní losování (Allwyn)"},
}
# Eurojackpot má vlastní stránku (K10 + rozbor + dny út/pá) — web/eurojackpot.html
# Mega Maxa má vlastní stránku (rodina Maxy) — web/megamaxa.html

SABLONA = """<!DOCTYPE html>
<html lang="cs">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{nazev} – Analytický Přehled</title>
  <link rel="manifest" href="/manifest.json" />
  <link rel="icon" type="image/svg+xml" href="/icon.svg" />
  <meta name="theme-color" content="#0b1120" />
  <meta name="description" content="{popis} – statistiky, gapy, predikce a historie tahů." />
  <link rel="stylesheet" href="/css/spolecne.css" />
  <style>
    .draw-strip {{ display: flex; flex-wrap: wrap; gap: 0.8rem; }}
    .draw-box {{ background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 0.6rem 0.9rem; min-width: 200px; }}
    .draw-meta {{ display: flex; justify-content: space-between; font-size: 0.8rem; color: var(--text-dim); margin-bottom: 0.4rem; }}
    .sekce h2 {{ display: flex; align-items: baseline; gap: 0.6rem; }}
    .sekce h2 .cislo {{
      display: inline-flex; align-items: center; justify-content: center;
      min-width: 26px; height: 26px; border-radius: 7px;
      background: rgba(56, 189, 248, 0.15); border: 1px solid rgba(56, 189, 248, 0.4);
      color: var(--accent); font-size: 0.82rem; font-weight: 700;
    }}
    .dva-sloupce {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 1rem; }}
    .kgrid {{ display: flex; flex-wrap: wrap; gap: 0.3rem; margin-top: 0.4rem; }}
    .sort-bar {{ display: flex; flex-wrap: wrap; gap: 0.3rem; margin: 0.5rem 0 0.6rem; }}
    .sort-btn {{
      padding: 0.22rem 0.65rem; font-size: 0.76rem; border-radius: 8px;
      background: var(--bg); border: 1px solid var(--border);
      color: var(--text-dim); cursor: pointer; font-family: inherit;
    }}
    .sort-btn:hover {{ border-color: var(--accent); color: var(--text); }}
    .sort-btn.active {{
      background: rgba(56, 189, 248, 0.15); border-color: rgba(56, 189, 248, 0.5);
      color: var(--accent); font-weight: 700;
    }}
    .kball {{
      display: inline-flex; align-items: center; justify-content: center;
      width: 32px; height: 32px; border-radius: 50%;
      background: var(--bg); border: 1px solid var(--border);
      color: var(--text); font-weight: 700; font-size: 0.78rem;
      cursor: pointer; transition: background 0.12s ease, border-color 0.12s ease;
    }}
    .kball:hover {{ border-color: var(--accent); }}
    .kball.drawn {{ box-shadow: 0 0 0 2px rgba(74, 222, 128, 0.5); }}
    .kball.vybrano {{ background: var(--accent); border-color: var(--accent); color: #06121f; }}
    .kball.vybrano.drawn {{ box-shadow: 0 0 0 2px rgba(74, 222, 128, 0.9); }}
    @media (max-width: 640px) {{ .dva-sloupce {{ grid-template-columns: 1fr; gap: 0.7rem; }} }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="header-left">
        <h1>
          {emoji} <a href="/">{nazev}</a>
          <span class="badge" id="totalDrawsBadge">Načítám…</span>
        </h1>
        <div class="status-line" id="sourceStatus">Synchronizuji…</div>
      </div>
      <div class="auth-bar">
        <span class="user-pill" id="authStatusBadge">FREE verze</span>
        <button id="btnAuthModal" class="btn-outline" type="button">Přihlásit se</button>
        <button id="btnManageSub" class="btn-outline" type="button" style="display:none;">Spravovat předplatné</button>
        <button id="btnLogout" class="btn-outline" type="button" style="display:none;">Odhlásit</button>
        <a href="/" class="btn-outline" style="text-decoration:none;">🏠 Loterie</a>
        <a href="/metodika.html" class="btn-outline" style="text-decoration:none;">📖 Metodika</a>
        <button id="btnRefresh" class="btn-outline" type="button">↻ Obnovit</button>
      </div>
    </header>

    <div class="disclaimer-bar" role="note">
      <strong>Upozornění:</strong> LOTERIE NEMÁ PAMĚŤ. Statistiky a predikce vycházejí pouze ze zpětné
      analýzy historických dat ({popis}). Nejde o předpověď budoucích tahů ani sázkové poradenství.
    </div>

    <main class="cards-grid" id="cardsGrid"></main>

    <footer>
      <span>{nazev} · data aktualizována z GitHub Actions → Supabase</span>
      <span><a href="/">← Všechny loterie</a></span>
    </footer>
  </div>

  <script>
    window.LOTERIE = "{loterie}";
    window.poPrihlaseni = () => window.nactiDataLoterie();
    window.poOdhlaseni = () => window.nactiDataLoterie();
  </script>
  <script src="/js/sdilene.js"></script>
  <script src="/js/klasicka.js"></script>
</body>
</html>
"""

for loterie, cfg in KONFIG.items():
    cesta = os.path.join(BASE, f"{loterie}.html")
    with open(cesta, "w", encoding="utf-8") as f:
        f.write(SABLONA.format(loterie=loterie, **cfg))
    print("OK  ", cesta)

print("\nHotovo — stránky klasických loterií vygenerovány.")
