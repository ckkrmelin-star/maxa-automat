# Inventář statistik: původní aplikace → nová aplikace

Zdroj původní aplikace: původní `index.html` (FREE karty a PRO karty #1–#28, výpočet v prohlížeči
`computeLocalRegimeModel`), `vypocet.py` (HTML report + payload do Supabase: finální desítka, bod zlomu, chí²),
`pokrocile_analyzy_modul.py` (karty #20–#22) a `rozbor_backtest_modul.py`.

Nová aplikace přebírá **stejnou sadu karet, stejné názvy, pořadí a metriky** (algoritmy přeportované do
`backend/app/stats/{wave,audit,daily,report,original}.py`, vykreslení `frontend/public/js/render/{free,original,original2}.js`).
Na datech MAXA (19 505 tahů) byly výsledky porovnány s původním JavaScriptem spuštěným v Node a s funkcemi
`vypocet.py` / `pokrocile_analyzy_modul.py`: všech 49 řádků × 19 metrik, skupiny, turnaj T1–T5, audit, sestava A–F,
rozbor posledního tahu, finální desítka a bod zlomu se shodují (pro všechny tři režimy).

Rámec: **popisná statistika, ne predikce** – mění se jen formulace: žádné „Predikce“, „tip“, „Sniper“, „AI“
ani tlačítko „Kopírovat tip“; každá karta s výběrem čísel nese poznámku „Výběr podle historického pravidla,
nezvyšuje šanci na výhru.“ a tam, kde je pravidlo auditované, i zpětnou úspěšnost proti náhodě.

Zobecnění na ostatní hry: konstanty 6/49 se počítají z p = k/N (prahy režimů se škálují poměrem p/p_MAXA, mezery
opačně), velikost výběru = `vychozi_pocet_vyberu` (8 u 6/49), náhodná základna auditu (12,24 % u MAXA) se počítá pro každou hru.
Karty s časy tahů jen u her se sloty; dodatkové osudí (Euro čísla, doplňkové číslo) má jen kartu četností.
U velkých osudí (Šťastných 10) se model počítá z posledních ⌊6 000 000 / k²⌋ tahů a finální desítka se přeskočí
nad limitem práce.

## 0. Mapování karet původní aplikace

| Karta (původně) | Nově | Změna formulace |
|---|---|---|
| FREE „Nejčastější čísla (celý řetězec)“ – TOP 5, 5 nejméně, rekordman | FREE karta 1 | – |
| FREE „Markovův řetězec: Odpoledne vs. Večer“ (TOP 5 přechodů na slot) | FREE karta 2 (`free_markov`); u her bez slotů jeden sloupec | – |
| FREE „Top 4 nejčastější čísla podle dne“ (p dne v týdnu) | FREE karta 3 (`calendar.weekday`) | – |
| #28 Denní analytický rozbor & sestava A–F + Sniper 7 | #28, `model.daily` | „Sniper 7“ → „Skupina 7“, role čísel popisně |
| #1 Model Živá Vlna & Momentum | #1, `model.vlna` + audit | poznámka + zpětný test |
| #2 Model Maxa Report | #2, `model.rep` + audit | dtto |
| #3 Spojený průnik | #3, `model.combo` + audit | dtto |
| #4 Finální desítka | #4, `model.final.final_ten` (vypocet.py `vyber_z_vazeb`) | tag „Predikce“ → „Výběr pravidlem“ |
| #5 Doporučená osmička | #5 „Vybraná osmička“ (záložní výpočet originálu: Report) | „Doporučená“ → „Vybraná“ |
| #6 Hlasování TOP čísel (8 metrik) | #6 | – |
| #7 Rozjetá vlna & Zdravý návrat | #7 | – |
| #8 Zmrzlá čísla (Vyřadit z D/T) | #8 „Zmrzlá čísla (0× za posledních 20 tahů)“ | bez pokynu „vyřadit“ |
| #9 Nejvyšší Hazard % (pravděpodobnost zlomu) | #9 „(empirická míra ukončení mezery)“ + poznámka, že šance je stále p | ano |
| #10 EMA 150 & Momentum, #11 Okna, #12 Mezery, #13 Markov, #14 Dvojice, #15 Nejčastější | #10–#15 | – |
| #16 Rozbor posledního tahu | #16, `model.last_table` (přímý přechod + přechod v řetězci stejného času, BH) | – |
| #17 Ortogonální rozpis Kombi Plus (odp./več.) | #17, `orthogonal` (blok na slot, jinak jeden blok) | – |
| #18 Bod zlomu & Chi² (v originálu skrytá) | #18 (chí² s korekcí, bod zlomu z vypocet.py) | – |
| #20 Pokročilé AI: Poziční maxima (v originálu skrytá) | #20 „Pokročilé: …“ | „AI“ odstraněno |
| #21 Pokročilé AI: Následné přechody | #21 „Pokročilé: …“ (režim Všechny = varianta vypocet.py, sloty = varianta prohlížeče jako v originálu) | dtto |
| #22 Pokročilé AI: Kombi trojice/dvojice | #22 „Pokročilé: …“ | dtto |
| #26 Turnaj strategií T1–T5 — predikce osmiček | #26 „— výběr 8 čísel a rozklad Kombi Plus“ | „predikce“ → „výběr“ |
| #27 Audit úspěšnosti modelů | #27 + sloupec „Rozdíl od náhody“ (z-test) a náhodné hodnoty u každého řádku | „Lídr“ → „Nejvyšší průměr“ |
| #19 Kompletní srovnávací tabulka 1–49 | #19 (řaditelná, stejné sloupce, SHODA) | – |
| tlačítko „📋 Kopírovat tip“, kontrola vlastního tiketu | odstraněno | právní důvody |
| přepínač režimů Všechny / Pouze Odpoledne (14:10) / Pouze Večer (18:10) | řezy `all` / `odpoledne` / `vecer` se stejnými popisky | – |

Pod kartami je sbalitelná sekce **„Statistické testy z původního reportu“** se statistikami z HTML reportu
`vypocet.py` (tabulky níže).

## 1. Četnosti, mezery, trendy čísel

| Analýza (původně) | Co počítá | Kde v originálu | Hry | Stav | Nově |
|---|---|---|---|---|---|
| Nejčastější / nejméně tažená čísla, rekordman | četnosti TOP/BOTTOM | index.html FREE #15, `spocti_frekvence_a_gapy` | MAXA | ported | `free.most/least`, FREE karta |
| Chí² test rovnoměrnosti (korekce bez vracení) | Pearson × (N−1)/(N−k) | vypocet.py 2b, `chi2_p_hodnota_loterie` | MAXA | ported | `uniformity` |
| Výskyt v oknech 20/50/100/500 | četnost v posledních W tazích | index #11, 2g_posledni_x | MAXA | ported | `numbers[].windows` |
| Odchylka od očekávání (z) | binomické z | 2g_posledni_x | MAXA | ported | `numbers[].z` |
| Aktuální mezera, průměrná a max. mezera | gap analýza | index #12, 2g_gap | MAXA | ported | `numbers[].gap/mean_gap/max_gap` |
| Aktuální mezera = historický rekord | příznak rekordu | 2g_gap | MAXA | added | zvýraznění v tabulce čísel |
| EMA 150 a Momentum | exp. vážený podíl, krátké − dlouhé okno | index #10, #1 | MAXA | ported | `numbers[].ema_pct/momentum_pp` |
| Kompletní tabulka 1–49 (Vlna vs. Report) | řaditelná matice | index #19 | MAXA | ported | tabulka čísel (bez „skóre modelů“) |
| Teoretická mezera | (1−p)/p | — | vše | ported | `theoretical_gap` |
| Rozdělení mezer vs. geometrické (KS test) | shoda gapů s geometrickým rozdělením | 2h, `ks_test_geometricke_rozdeleni` | MAXA | added | `serial.gaps.gof` (chí² místo KS – KS je pro diskrétní data nepřesný) |
| Hazard % (pravděpodobnost „zlomu“ mezery) | empirická P(padne | mezera = g) | index #9 | MAXA | reframed → added | `serial.gaps.hazard` – srovnání s konstantou p (bezpaměťovost), bez „doporučení“ |
| Korelace po sobě jdoucích mezer | Pearson r, pooled + po číslech s BH | 2g_gap_korelace | MAXA | added | `serial.gaps.corr` (pooled) |
| MC: nejdelší gap ve férové loterii | look-elsewhere simulace | 2g_gap MC | MAXA | dropped | technická validace; rekordy jsou v tabulce čísel |
| Trend výskytu čísel (Mann-Kendall v oknech, BH) | roste/klesá četnost čísla v čase | 2j, `trend_vyskytu_cisel` | MAXA | added | `serial.number_trends` |
| Citlivost trendu na počet oken | MK pro 5/10/20 oken | 2j2 | MAXA | added | `serial.number_trends.sweep` |
| Vývoj čísel posledního tahu po blocích/rocích | `nav_vyvoj` | 2l6 | MAXA | dropped | pokryto trendy čísel + kalendářem |
| Návraty čísel posledního tahu (lag 1–10) | `nav_navraty` | 2l6 | MAXA | dropped | pokryto testem překryvu tahů (lag 1–10) |
| Nedávné okno vs. zbytek historie | homogenita četností okna W vs. historie, součty | 2l5 `porovnej_okno_s_historii` | MAXA | added | `serial.windows` (W = 100/500/1000) |
| Zmrzlá čísla (0× za 20 tahů, gap ≥ 18) | filtr pro sázení | index #8 | MAXA | dropped | prediktivní štítek; data jsou v tabulce čísel |
| Rozjetá vlna & zdravý návrat | režimy pro sázení | index #7 | MAXA | reframed | pravidlo „EMA“ ve zpětném testu |

## 2. Struktura tahu (popis jednoho tahu)

| Analýza (původně) | Co počítá | Kde v originálu | Hry | Stav | Nově |
|---|---|---|---|---|---|
| Součet tahu: průměr a SD vs. teorie | přesné momenty | `teoreticke_rozlozeni_souctu`, sum_stats | MAXA | ported | `sums` |
| Rozdělení součtů do kvantilových tříd | přesné rozdělení součtu (DP), 5 tříd | `struktura_definice` | MAXA | added | `structure.sum_classes` |
| Sudá/lichá (počet sudých v tahu) | hypergeometrické rozdělení | `rozlozeni_sudych`, „Vyvažování“ | MAXA | ported → added test | `structure.odd` (+ chí² GOF), FREE teaser |
| Nízká/vysoká (1–24 / 25–49) | hypergeometrické rozdělení, chí² | 2g_niz_vys | MAXA | added | `structure.low` |
| TOP 5 čísel v nízké a vysoké skupině | popis | 2g_niz_vys | MAXA | added | `structure.low.top_low/top_high` |
| Rozpětí (max − min) | přesné rozdělení, třídy | `struktura_definice` | MAXA | added | `structure.range_classes` |
| Sousední čísla v tahu (23,24) | P(≥1 dvojice), počet dvojic, chí²/binom | 2d, 2g_seq, `test_sousedicich_cisel` | MAXA | added | `structure.consecutive` |
| Sousední čísla v čase (okna, bloky, roky) | z-testy podílu v oknech | 2l9 `sousedni_cas` | MAXA | added | `structure.consecutive.windows` |
| Dekády / skupiny čísel | rozložení čísel do desítek | `sekce_analyza` (schémata sekcí) | MAXA | added | `structure.groups` |
| Delta systém | průměrné rozdíly sousedních čísel na pozicích | `prumerne_delty_historie` | MAXA | added | `order_stats.deltas` vs. (N+1)/(k+1) |
| Konvergence delt podle velikosti vzorku | delty pro rostoucí N | `konvergence_delt` | MAXA | dropped | jen ilustrace zákona velkých čísel |
| Hodnocení tiketu (vyváženost součet/parita) | popis tiketu | `zhodnot_tiket_vyvazenost` | MAXA | dropped | slouží k sestavení tiketu |

## 3. Pořadí a pozice

| Analýza (původně) | Co počítá | Kde v originálu | Hry | Stav | Nově |
|---|---|---|---|---|---|
| Poziční maxima 1.–6. pozice | nejčastější číslo na pozici seřazeného tahu | index #20, `pokrocile` pozicni_top | MAXA | added | `order_stats.positions[].top` |
| Pořádková statistika: test na pozici + BH | přesné rozdělení i-tého nejmenšího, chí² | 2g_pozice, `test_poradove_statistiky` | MAXA | added | `order_stats.positions[].p/q` |
| Pořadí tažení (Rychlá 6) | nejčastější číslo na pozici tažení | — | Rychlá 6 | ported | `positions` |
| Poziční přechody (T², shrinkage), matice | číslo@pozice → číslo@pozice dalšího tahu | 2l3, 2l4, 2l11 | MAXA | dropped | výpočetně drahé, překrývá Markovův test; výsledky tam byly v souladu s náhodou |

## 4. Vazby mezi tahy (sériová závislost)

| Analýza (původně) | Co počítá | Kde v originálu | Hry | Stav | Nově |
|---|---|---|---|---|---|
| Překryv sousedních tahů (lag 1) | počet společných čísel vs. hypergeometrie | 2c `test_zavislosti_sousednich_tahu` | MAXA | added | `serial.lags[0]` |
| Rozšířená autokorelace lag 1–10 | totéž pro lag 1..10, BH | 2f | MAXA | added | `serial.lags` |
| Runs test na součtu (nad/pod mediánem) | Wald-Wolfowitz | 2c `runs_test` | MAXA | added | `serial.runs.sum_median` |
| Runs test na paritě součtu | Wald-Wolfowitz | 2g_runs | MAXA | added | `serial.runs.sum_parity` |
| Mann-Kendall trend součtů | monotónní trend | 2i | MAXA | added | `serial.sum_trend` |
| Waveletová analýza součtů (Haar) | energie po škálách | 2k | MAXA | added | `serial.wavelet` (srovnání s bílým šumem) |
| Wavelet po číslech | periodicita čísel | 2k | MAXA | dropped | 10 bodů na číslo – jen šum |
| MC validace chí², MK, waveletu | permutační/generativní MC | 2l | MAXA | dropped | technická validace vzorců (máme jednotkové testy kalibrace) |
| Struktura tahu → struktura dalšího tahu | kontingence tříd t vs. t+1 | 2l8 `struktura_analyza` | MAXA | added | `serial.structure_serial` |
| Markovův řetězec 1. řádu + BH | test řádku přechodové matice pro každé číslo | 2g `test_markov_1_radu` | MAXA | added | `markov` |
| Nejčastější přechody n→m | popis | index #13, 2g | MAXA | added | `markov.top` |
| Markov podle epoch | počet významných v epochách | 2g_epoch | MAXA | added | `markov.epochs` |
| Markov odpoledne vs. večer | oddělené řetězce | 2g_cas, FREE karta | MAXA | added | `markov` v řezu odpoledne/večer |
| Formální srovnání přechodových matic odp./več. | MC omnibus | 2l2 | MAXA | dropped | drahá simulace; nahrazeno Markovem v řezech + homogenitou časů |
| Přechody z posledního tahu (+ BH) | nejsilnější následníci | index #21, 2g2 | MAXA | ported | `transitions` |
| Look-elsewhere kalibrace počtu významných přechodů | MC | 2g2b | MAXA | dropped | BH q nad všemi buňkami řeší totéž |
| Sekce dalšího tahu po čísle (T²) | `sekce_analyza` | 2l8 | MAXA | dropped | překrývá Markovův test |

## 5. Dvojice a větší skupiny

| Analýza (původně) | Co počítá | Kde v originálu | Hry | Stav | Nově |
|---|---|---|---|---|---|
| Nejčastější dvojice (+ Poisson, BH) | souvýskyt | index #14, #22 | MAXA | ported | `pairs` |
| Nejčastější trojice | souvýskyt | index #22 | MAXA | ported | `triples` |
| Nejčastější čtveřice + MC look-elsewhere | souvýskyt | 2g3 | MAXA | added | `quads` (BH místo MC) |
| Nejčastější pětice + MC | souvýskyt | 2g_petice | MAXA | added | `quints` (BH místo MC; jen loterie s k ≤ 7) |
| Vlastní skupiny (Kombi/Kombi Plus) | uživatelské skupiny | 2m `analyzuj_vlastni_skupiny` | MAXA | dropped | vyžaduje vstup uživatele; patří k sázení |

## 6. Kalendář a časy tahů

| Analýza (původně) | Co počítá | Kde v originálu | Hry | Stav | Nově |
|---|---|---|---|---|---|
| Odpoledne vs. večer: homogenita četností | kontingenční chí² | 2g_cas_frekvence | MAXA | ported | `slot_comparison` |
| Odpoledne vs. večer: nízká/vysoká | 2×2 chí² | 2e `rozbor_odpoledne_vecer` | MAXA | added | `slot_structure` (součet, lichá, nízká) |
| Den v týdnu × číslo | kontingenční chí² | 2g_den | MAXA | added | `calendar.weekday` |
| TOP 4 čísla podle dne (FREE karta, p) | popis | index FREE „dny“ | MAXA | added | `calendar.weekday.top` |
| Měsíc × číslo | kontingenční chí² | 2g_den | MAXA | added | `calendar.month` |
| Rok × číslo + rovnoměrnost po rocích s BH | kontingence + per-rok test | 2g_rok | MAXA | added | `calendar.year`, `calendar.years` |
| Svátek vs. běžný den | kontingenční chí² | 2g_svatek | MAXA | added | `calendar.holiday` |

## 7. Rozbor posledního tahu

| Analýza (původně) | Co počítá | Kde v originálu | Hry | Stav | Nově |
|---|---|---|---|---|---|
| Rozbor posledního tahu (pořadí, gap, přechod) | per číslo posledního tahu | index #16, 2g2 | MAXA | added | `last_draw.numbers` |
| Struktura posledního tahu vs. teorie | percentil součtu, lichá, nízká, sousední | `struktura_analyza` posledni | MAXA | added | `last_draw.structure` |
| Analogie posledního tahu | minulé tahy se shodou ≥ m čísel | 2l5 `analogie_posledniho_tahu` | MAXA | reframed → added | jen počet analogií vs. očekávání; „co následovalo“ vypuštěno |
| Denní analytický rozbor & sestava skupin A–F + Sniper 7 | tipy | index #28, `rozbor_backtest_modul` | MAXA | dropped | predikce / generování tiketů |

## 8. Modely, výběry a zpětné testy

Všechny karty modelů jsou převzaté (viz sekce 0). Navíc z reportu:

| Analýza (původně) | Kde | Stav | Nově |
|---|---|---|---|
| Turnaj strategií walk-forward (vypocet.py 5b) | `turnaj_strategii` | ported | `backtest` (rozšířeno o EMA, hybrid, konsenzus) ve skryté sekci |
| Pravděpodobnost výhry (přesná kombinatorika) | `pravdepodobnost_vyhry` | added | `match_odds` |
| Plné / zkrácené kolo, generátor tiketů | 5c, 2l7 | dropped | generování tiketů |
| Vlastní skupiny Kombi | 2m | dropped | vyžaduje vstup uživatele |
| Očekávaná hodnota sázky | `ocekavana_hodnota_sazky` | dropped | chybí výherní tabulky všech her |
| Hlasování napříč analýzami reportu + MC (2l10) | `hlasovani_*` | dropped | karta #6 pokrývá hlasování aplikace |

## Souhrn

- Karty původní aplikace: 3 FREE + 24 PRO (#1–#22, #26–#28) – všechny převzaté (#18 a #20 byly v originálu skryté, nyní zobrazené).
- Statistiky z reportu vypocet.py: ported 16, added 38 (sekce „Statistické testy z původního reportu“).
- Vypuštěno: tlačítko kopírování tipu, kontrola vlastního tiketu, generátor tiketů a kolové systémy, vlastní skupiny,
  EV sázky, technické Monte Carlo validace, poziční přechody T², sekce dalšího tahu, wavelet po číslech,
  vývoj/návraty čísel posledního tahu, konvergence delt, hlasování napříč analýzami reportu.

Výkon: analýzy, jejichž cena roste s C(k, r) (trojice+ ), se přeskočí nad limitem práce
(`MAX_COMBO_WORK`); čtveřice a pětice jen pro hry s k ≤ 7; Markovův test nad limitem `MAX_MARKOV_WORK`.
Kalendářní testy se počítají jen pro řez „všechny tahy“.
