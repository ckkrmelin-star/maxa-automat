# Slovník pojmů v kódu

Názvy funkcí, metod a tříd jsou česky bez diakritiky (snake_case, třídy PascalCase),
komentáře a docstringy česky s diakritikou — podle vzoru `vypocet.py`.
Jeden pojem = jeden český termín. Beze změny zůstávají vnější kontrakty: cesty a JSON klíče
API, názvy tabulek/sloupců DB, proměnné prostředí `APP_*`, názvy polí Settings, atributy
SQLAlchemy modelů, CLI příkazy (`init-db`, `compute`, `import-csv`) a jména z knihoven.

## Doména

| anglicky            | česky v kódu            | příklad                                   |
|---------------------|-------------------------|-------------------------------------------|
| draw / draws        | tah / tahy              | `nacti_tahy`, `uloz_tahy`, `VstupniTah`    |
| game                | hra                     | `Hra`, `najdi_hru`, `seznam_her`           |
| pool (number pool)  | osudi                   | `Osudi`, `hra.hlavni_osudi`               |
| slot (time of draw) | cas_tahu                | `normalizuj_cas_tahu`, `porovnej_casy_tahu` |
| slice (data subset) | vyrez                   | `analyzuj_vyrez`, `KontextVyrezu`         |
| number              | cislo / cisla           | `tabulka_cisel`, `rozeber_cisla`          |
| pick (how many)     | vyber / pocet_vyberu    | `vychozi_pocet_vyberu`                    |
| row (file row)      | radek                   | `ChybaRadku`                              |
| card (UI card)      | karta                   | `puvodni_karty`                           |
| analysis            | analyza                 | `spocitej_a_uloz`, `posledni_analyza`     |
| statistics          | statistiky              | `statistiky_mezer`                        |
| free / pro view     | verejny / pro pohled    | `verejny_pohled`, `pro_pohled`            |
| import / parse      | import / rozbor         | `rozeber_soubor`, `VysledekRozboru`       |
| seed (history file) | historie MAXA           | `importuj_historii_maxa`                  |

## Statistika

| anglicky              | česky                  | příklad                                 |
|-----------------------|------------------------|-----------------------------------------|
| gap                   | mezera                 | `teoreticka_mezera`, `statistiky_mezer` |
| transition            | prechod                | `prechody_z_posledniho`                 |
| co-occurrence         | spoluvyskyt            | `matice` (prechody + spoluvyskyt)       |
| pair / triple / tuple | dvojice / trojice / n-tice | `nejcastejsi_kombinace`             |
| uniformity            | rovnomernost           | `testuj_rovnomernost`                   |
| p-value / q-value     | p_hodnota / q_hodnota  | `dvoustranna_normalni_p`                |
| BH correction         | bh_korekce             | `bh_korekce`                            |
| window                | okno                   | `radky_okna`                            |
| epoch                 | epocha                 |                                         |
| regime / wave         | rezim / vlna           | `model_vlny`, `Prahy.rezim`             |
| threshold             | prah                   | `Prahy`                                 |
| backtest              | zpetny test            | `postupny_zpetny_test`                  |
| hazard                | hazard (míra ukončení) |                                         |
| pmf / sf              | rozdeleni / pravd. přežití | `rozdeleni_souctu`, `chi2_p_hodnota` |

## Účty a platby

| anglicky            | česky              | příklad                                    |
|---------------------|--------------------|--------------------------------------------|
| user                | uzivatel           | `vyzaduj_uzivatele`                        |
| admin               | spravce            | `vyzaduj_spravce`, `je_spravce`            |
| subscription / plan | predplatne / tarif | `zrus_predplatne`                          |
| checkout / order    | objednavka         | `vytvor_objednavku`                        |
| session             | relace             | `vytvor_token_relace`                      |
| password            | heslo              | `zahashuj_heslo`, `over_heslo`             |
| e-mail / mail       | mail               | `posli_mail`, `mail_overeni`               |
| settings            | nastaveni          | `Nastaveni`, `nacti_nastaveni`             |
| rate limiter        | omezovac           | `OmezovacPozadavku`                        |
| headers             | hlavicky           | `nastav_hlavicky`                          |
| frontend            | frontend           | `pripoj_frontend`                          |

## Slovesa (začátek názvu funkce)

`nacti_` load/get · `uloz_` store · `vytvor_` create · `spocitej_` compute ·
`prepocitej_` recompute · `rozeber_` parse · `over_` verify · `vyzaduj_` require ·
`testuj_` statistical test (ne `test_…`; pytest sbírá jen `test_*`, viz pyproject.toml) ·
`zrus_` cancel/delete · `posli_` send · `najdi_` find · `je_` / `ma_` is / has.

Testy: prefix `test_` (vyžaduje pytest), zbytek česky, např. `test_nahrani_csv_vlozi_tahy`.
Ve frontendu (JS) platí stejné termíny v camelCase: `nactiTahy`, `casTahu`, `osudi`.
