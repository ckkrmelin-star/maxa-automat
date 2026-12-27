# LOTERIE CLOUD / Historie Loterie

Kompletní systém pro stahování, analýzu a publikaci historie **šesti českých
loterií** s vlastními předplatnými pro každou z nich.

**Cesta dat:** scrapery → GitHub (toto repo) → GitHub Actions (výpočty) →
Supabase (publikace PRO/FREE) → web (Cloudflare Workers).

## Loterie

| Loterie | Stránka | Data | Výpočet | Předplatné |
|---|---|---|---|---|
| Maxa 2× denně | `/maxa.html` | `loterie/maxa/2x_denne/` | maxa filozofie (40+ statistik) | samostatné PRO |
| Mega Maxa | `/megamaxa.html` | `loterie/maxa/megamaxa/` | **maxa filozofie** (gapy+hazard, Markov, EMA, sedminy, turnaj) | samostatné PRO |
| Sportka | `/sportka.html` | `loterie/allwyn/sportka/` | sportka filozofie (M01–M30, ML, FFT) | samostatné PRO |
| Eurojackpot | `/eurojackpot.html` | `loterie/allwyn/eurojackpot/` | klasický rozbor | samostatné PRO |
| Extra renta | `/extrarenta.html` | `loterie/allwyn/extrarenta/` | klasický rozbor | samostatné PRO |
| Mini renta | `/minirenta.html` | `loterie/allwyn/minirenta/` | klasický rozbor | samostatné PRO |

> Mega Maxa patří do **rodiny loterií Maxa** (maxa.cz / Tipsport) — na webu je
> vizuálně i datově zařazená k Maxe, ale má vlastní předplatné a výpočet
> dle filozofie Maxy přizpůsobený krátké historii.

Landing page s přehledem všech loterií je na `/` (index.html).

## Struktura

```
loterie/
  allwyn/                    # loterie provozované Allwynem (Sazka)
    sportka/                 #   scraper (oficiální API) + sportka_vse.py (výpočet+upload)
    eurojackpot/             #   scraper API + scraper euro-jackpot.net + čištění
    extrarenta/              #   scraper + archiv
    minirenta/               #   scraper + archiv
  maxa/                      # RODINA MAXY (maxa.cz / Tipsport)
    2x_denne/                #   Maxa 2× denně – scraper (Selenium) + vypocet_maxa_2x.py.py
    megamaxa/                #   Mega Maxa – scraper + vypocet_megamaxa.py (maxa filozofie)
  vypocet_klasik.py          # sjednocený výpočet EJ / ER / MR + upload do Supabase

sdilene_moduly/              # sdílené analytické moduly (pokročilé analýzy, backtest)

web/                         # veřejná aplikace
  index.html                 #   landing page (přehled loterií)
  maxa.html, sportka.html …  #   stránky jednotlivých loterií
  js/sdilene.js              #   sdílené auth + předplatné (dle loterie) + Stripe
  js/klasicka.js             #   renderer klasických loterií
  css/spolecne.css           #   sdílené styly
  _generuj_klasiky.py        #   generátor stránek klasických loterií
  NASTAVENI.md               #   postup: Supabase migrace + Stripe edge funkce
  supabase_migrace.sql       #   SQL migrace na lottery_id

.github/workflows/loterie.yml  # automatizace (GitHub Actions)
```

## Jak to funguje

### 1. Automatizace (GitHub Actions, workflow „Lotte­rie Výpočet")

Běží **automaticky po každém tahu loterií**, při pushi datových souborů
nebo ručně (tlačítko *Run workflow*):

| Běh (SEČ) | Co se aktualizuje |
|---|---|
| 14:40 denně | Maxa odpoledne (14:10) |
| 18:40 denně | Maxa večer (18:10), Mini renta, Extra renta |
| 20:30 denně | Sportka (st/pá/ne ~20:00), Mega Maxa (čt/ne) |
| 21:40 út+pá | Eurojackpot (21:00) |
| při pushi | změna datových souborů **nebo výpočetního kódu** → přepočet |

Každý běh:
1. stáhne nové tahy **všech loterií** – Allwyn přes API (requests),
   rodinu Maxy přes Selenium+Chrome (rovněž v runneru),
2. spustí výpočty pro **všechny loterie** (respektují losovací politiku:
   řady 1./2. tah Sportky, odpoledne/večer Maxy, varianty dnů
   středa/pátek/neděle pro Sportku),
3. uploadne PRO data do tabulky `predikce` a FREE data do `public_stats`
   (vždy se `lottery_id`),
4. commitne aktualizovaná data zpět do repa → Cloudflare Workers
   web se automaticky aktualizuje.

> Scrapery lze spustit i lokálně (fallback): `python loterie/maxa/2x_denne/maxa_scraper.py --days 10`
> a pushnout `maxa_recent.json` – workflow se pak spustí sama.

### 2. Předplatná

Každá loterie má **samostatné PRO předplatné** (tabulka `subscriptions`
se sloupcem `lottery_id`). Web kontroluje stav pro stránku, na které
uživatel je. Sdílený modul `web/js/sdilene.js` zajišťuje přihlášení
(e-mail + heslo / magic link), paywall i Stripe checkout s parametrem
`lottery`.

> Úvodní nastavení (Supabase migrace + Stripe edge funkce) popisuje
> [web/NASTAVENI.md](web/NASTAVENI.md).

### 3. Spuštění lokálně

```bash
pip install -r requirements.txt

# scrapery (Allwyn loterie – čisté API)
python loterie/allwyn/sportka/scraper_allwyn_api.py
python loterie/allwyn/eurojackpot/scraper_eurojackpot.py
python loterie/allwyn/extrarenta/scraper_extrarenta.py
python loterie/allwyn/minirenta/scraper_minirenta.py

# scraper Maxy (vyžaduje Chrome + Selenium)
python loterie/maxa/2x_denne/maxa_scraper.py            # celý archiv (~90 min)
python loterie/maxa/2x_denne/maxa_scraper.py --days 10  # RYCHLÝ režim (~20 s, jen maxa_recent.json)

# výpočty
python loterie/maxa/2x_denne/vypocet_maxa_2x.py.py     # Maxa
python loterie/allwyn/sportka/sportka_vse.py           # Sportka
python loterie/maxa/megamaxa/vypocet_megamaxa.py       # Mega Maxa (maxa filozofie)
python loterie/vypocet_klasik.py                       # EJ/ER/MR
```

Upload do Supabase se provede, jen když jsou nastavené proměnné
`SUPABASE_URL` a `SUPABASE_KEY` (v GitHub Secrets, ne v kódu).
Proměnná `CLOUD_AUTO=1` potlačí otevírání reportu v prohlížeči (CI).

## Nasazení webu

Cloudflare Workers (`wrangler.jsonc`, assets ve složce `web/`).
Po pushi do `main` se web nasadí automaticky (Git integrace).
