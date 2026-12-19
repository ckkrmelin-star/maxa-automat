# Místní skripty z C:\maxa (a C:\LOTERIE\SPORTKA), které nejsou na GitHubu

Zkopírováno 19. 12. 2026 16:48. Jde jen o kopie, původní soubory zůstaly na místě.

Nejnovější scraper pro Maxu (`maxa_scraper.py` z 12. 12. 2026) už v repozitáři je, tady není.

| Soubor | Zdroj | Upraveno | Bajtů | Co to je |
|---|---|---|---|---|
| `scraper/sportka_scraper.py` | `C:\LOTERIE\SPORTKA\sportka_scraper.py` | 17.12.2026 | 3465 | Sportka: stahuje poslední tah z sportkasazka.cz přes requests + BeautifulSoup (bez prohlížeče). Na GitHubu není. |
| `scraper/maxa_scraper_MAXA2_2026-12-09.py` | `C:\maxa\MAXA1\MAXA2\maxa_scraper.py` | 09.12.2026 | 14447 | Maxa: verze, kterou spouštějí naplánované úlohy v PC (14:25 a 18:25). Selenium + headless Chrome. |
| `scraper/maxa_scraper_maxa3_2026-08-27.py` | `C:\maxa\MAXA1\MAXA2\maxa3\maxa_scraper.py` | 27.08.2026 | 18981 | Maxa: verze s podrobným logem, kterou běží ranní stažení celé historie. Selenium + headless Chrome. |
| `statistika/pokrocile_analyzy_modul_MAXA2_2026-12-12.py` | `C:\maxa\MAXA1\MAXA2\pokrocile_analyzy_modul.py` | 12.12.2026 | 32460 | Plná verze modulu pokročilých analýz (742 řádků, 10 funkcí: ML žebříček, FFT, rozpisy, struktury). Na GitHubu je jen 184řádková verze pro cloud. |
| `statistika/pokrocile_analyzy_modul_maxa-app_2026-12-12.py` | `C:\maxa\MAXA1\MAXA2\maxa3\maxa-app\NOVA-\1\2\4\github\pokrocile_analyzy_modul.py` | 12.12.2026 | 93292 | Nejrozsáhlejší verze téhož modulu (17 funkcí: Krok 1–3, R15, R16, srovnání, optimalizátor). Na GitHubu není. |
| `statistika/analyza_vlny_momentum_v2.py` | `C:\maxa\MAXA1\MAXA2\analyza_vlny_momentum_v2.py` | 09.12.2026 | 15549 | Model Vlna & Momentum: srovnávací skóre (křížový průnik + Markov + souvýskyt + regrese mezer). Na GitHubu jen v podobě JS v index.html. |
| `statistika/analyza_vlny_momentum.py` | `C:\maxa\MAXA1\MAXA2\analyza_vlny_momentum.py` | 08.12.2026 | 10788 | Starší verze téhož modelu. |
| `statistika/maxa_backtest.py` | `C:\maxa\MAXA1\MAXA2\maxa_backtest.py` | 20.07.2026 | 5494 | Samostatný zpětný test (červenec 2026). |
| `statistika/maxa_finance.py` | `C:\maxa\MAXA1\MAXA2\maxa_finance.py` | 21.07.2026 | 5512 | Finanční simulace v Kč (červenec 2026). |
| `statistika/maxa_prazdroj.py` | `C:\maxa\MAXA1\MAXA2\maxa_prazdroj.py` | 21.07.2026 | 10391 | Srovnávací finanční report (červenec 2026). |
| `statistika/ensemble_analjza.py` | `C:\maxa\MAXA1\MAXA2\ensemble_analjza.py` | 19.07.2026 | 6502 | Ensemble analýza (červenec 2026). |
| `statistika/verifikace-28-7.py` | `C:\maxa\MAXA1\MAXA2\verifikace-28-7.py` | 28.07.2026 | 9234 | Ověření výpočtu struktury 3T + 3D + 1S (červenec 2026). |
| `statistika/html/maxa_advanced.html` | `C:\maxa\MAXA1\MAXA2\maxa_advanced (3).html` | 26.06.2026 | 42227 | Pokročilá statistická analýza (nejnovější ze 4 kopií, 26. 6. 2026). |
| `statistika/html/maxa_bayesian.html` | `C:\maxa\maxa_bayesian.html` | 09.06.2026 | 48872 | Kombi Plus & Kombi optimalizátor (bayesovský). |
| `statistika/html/maxa_cusum.html` | `C:\maxa\maxa_cusum.html` | 10.06.2026 | 6863 | CUSUM analýza. |
| `statistika/html/maxa_timeseries.html` | `C:\maxa\MAXA1\MAXA2\maxa_timeseries.html` | 17.06.2026 | 34665 | Analýza časových řad. |
| `statistika/html/maxa_kombi_doporuceni.html` | `C:\maxa\MAXA1\MAXA2\maxa_kombi_doporuceni (2).html` | 26.07.2026 | 41350 | Kombi doporučení (nejnovější ze 3 kopií). |
| `statistika/html/AI_CUSUM_dvojic.html` | `C:\maxa\AI.html` | 10.06.2026 | 10044 | CUSUM analýza dvojic. |
| `statistika/html/AI_textovy_analyzator.html` | `C:\maxa\AI-1.html` | 10.06.2026 | 10323 | Textový analyzátor Kombi Plus. |

Dohromady 19 souborů, 410 kB.

## Co tady záměrně není

- `nahraj_na_github.py` (obě kopie): obsahuje přihlašovací token GitHubu.
- `api kliče.txt` ve složce `maxa-app`: klíče k službám.
- PDF a textové soubory s osobními údaji (potvrzení o platbě, tiket, finanční report).
- Zálohy, staré verze `vypocet-2-8--*.py`, opravné a instalační skripty: jejich výsledek už je v `vypocet.py`.
- Vygenerované reporty, data (JSON, Excel).

## Poznámka ke scraperu pro Maxu

REST API maxa.cz vrací bez relace nastavené JavaScriptem stránky odpověď `401 Unauthenticated`. Scraper proto potřebuje skutečný prohlížeč (headless Chrome), obyčejný HTTP klient stačí jen u Sportky.
