# LOTERIE CLOUD

Kompletní systém pro stahování, analýzu a publikaci historie českých loterií.

**Cesta dat:** scrapery (lokální PC) → GitHub (toto repo) → GitHub Actions (výpočet) → Supabase (publikace) → web `web/index.html`.

## Struktura

```
loterie/
  allwyn/                    # loterie provozované Allwynem (Sazka)
    sportka/                 #   scraper (oficiální API) + kompletní analýzy + report
    eurojackpot/             #   scraper API + scraper euro-jackpot.net + čištění dat
    extrarenta/              #   scraper + archiv
    minirenta/               #   scraper + archiv
  maxa/
    2x_denne/                # Maxa 2× denně – scraper (Selenium) + hlavní výpočet
    megamaxa/                #   Mega Maxa – scraper + archiv

sdilene_moduly/              # sdílené analytické moduly (pokročilé analýzy, backtest)
  pokrocile_analyzy_modul.py
  rozbor_backtest_modul.py

web/                         # veřejná web aplikace (Maxa Analytický Přehled)
  index.html                 #   dashboard – data z GitHub raw + Supabase
  manifest.json, icon.svg, sw.js, metodika.html

.github/workflows/maxa.yml   # automatizace (GitHub Actions)
```

## Jak to funguje

### 1. Stahování výsledků (lokálně na PC)
```bash
python loterie/maxa/2x_denne/maxa_scraper.py          # Maxa 2× denně (~19 500 tahů)
python loterie/allwyn/sportka/scraper_allwyn_api.py   # Sportka
python loterie/allwyn/eurojackpot/scraper_eurojackpot.py
python loterie/allwyn/extrarenta/scraper_extrarenta.py
python loterie/allwyn/minirenta/scraper_minirenta.py
python loterie/maxa/megamaxa/scraper_megamaxa.py
```
Scrapery ukládají archivy JSON přímo ve svých složkách. Maxa navíc zapisuje
`maxa_recent.json` (poslední tahy) a `maxa_full_chronological.json` (celá historie).

### 2. Push na GitHub → automatický výpočet
Po pushi souboru `loterie/maxa/2x_denne/maxa_recent.json` se spustí
[GitHub Actions workflow](.github/workflows/maxa.yml):

1. spustí `loterie/maxa/2x_denne/vypocet_maxa_2x.py.py` (~40 statistik,
   Markov, Monte Carlo, backtesty, report `maxa_report.html`),
2. výsledky odešle do **Supabase** (tabulky `predikce` = PRO data,
   `public_stats` = FREE data pro web),
3. sloučenou historii tahů commitne zpět do repa.

Workflow lze spustit i ručně (tlačítkem *Run workflow* na kartě Actions).

### 3. Web
`web/index.html` načítá:
- historii tahů z `raw.githubusercontent.com` (toto repo),
- aktuální statistiky a předikce z Supabase,
- autentizaci/předplatné přes Supabase Auth + Stripe.

## Požadavky

```bash
pip install -r requirements.txt
```
Pro Maxu scraper je potřeba nainstalovaný Chrome (Selenium headless).

## Proměnné prostředí (upload do Supabase)

| Proměnná | Význam |
|---|---|
| `SUPABASE_URL` | URL projektu Supabase |
| `SUPABASE_KEY` | service key (v GitHub Secrets, ne v kódu!) |
| `CLOUD_AUTO=1` | potlačí otevírání prohlížeče s reportem (pro CI) |

## Poznámka k nasazení webu

Web je servírován přes Cloudflare Workers (`wrangler.jsonc`, assets ve složce `web/`).
Po změnách v `web/` je potřeba redeploy (automaticky, pokud je Cloudflare
napojen na toto repo přes Git integraci).
