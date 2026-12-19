# Automatické stahování tahů

Tahy se dají nahrávat ručně (správa `/admin.html`, `import-csv`), nebo je stahují **zdroje**:
malé třídy v `backend/app/stahovani/`, jedna na hru. Zdroj jen stáhne a rozebere data;
kontrolu, odstranění duplicit, uložení a přepočet statistik dělá společný rámec
(`app/stahovani/zaklad.py`) a příkaz `python -m app.cli stahni`.

## Registrované zdroje

| hra | modul | odkud | jak |
|---|---|---|---|
| `sportka` | `app/stahovani/sportka.py` | https://www.sportkasazka.cz/vysledky-archiv/ (+ stránky dnů `/vysledky-YYYY-MM-DD/`) | `urllib` + `html.parser`, bez prohlížeče |
| `maxa` | `app/stahovani/maxa.py` | REST API `https://www.maxa.cz/rest/maxa/v4/statistics/draws/grouped` | headless Chromium přes Selenium |

Oba jsou převzaté z místních skriptů v `legacy/legacy/scraper/` (stejné adresy, hlavičky, User-Agent
a postup), převedené na `VstupniTah`.

**Sportka** — archiv ukazuje poslední tažení (1. TAH, 2. TAH po 6 číslech + dodatkové, ŠANCE).
Když je `od` starší, zdroj projde z kalendáře archivu (jen aktuální rok) i stránky jednotlivých
dní, nejvýš 31. Tah: `source_id = sportkasazka|YYYY-MM-DD`, line 1/`tah1` a 2/`tah2`, `drawn_at`
= den 19:00 (stejně jako dosavadní tahy Sportky v DB, takže se shodují i podle času),
`meta = {"zdroj", "dodatkove", "sance"}` (Šance jen u řádku 1).

**MAXA** — API bez relace nastavené JavaScriptem stránky vrací `401 Unauthenticated`, proto zdroj
(stejně jako skript `maxa_scraper.py` z PC) spustí headless Chromium, načte
`https://www.maxa.cz/archiv-vysledku/denni`, počká 5 s, zkusí odkliknout lištu cookies a API volá
přes `fetch(..., {credentials: "include"})` z kontextu stránky. Chyba API (např. 401/403) →
výjimka s HTTP kódem a titulkem stránky (u Cloudflare výzvy je v titulku „Just a moment…“).
Čas tahu: API vrací UTC (`…T13:00:00.000Z`) a `type` AFTERNOON/EVENING; slot se bere z `type`,
`drawn_at` je oficiální čas 14:10/18:10, skutečný čas je v `meta.cas_api`, ID tahu v
`meta.id_tahu`. Klíč `YYYY-MM-DD|<slot>` jako historie. Při `od=None` stahuje celou historii po
ročních blocích (do tří prázdných let za sebou).

Pozor na historii ze seedu: o svátcích (24.–26. 12., 31. 12., 1. 1.) se večerní tah losuje už
odpoledne (např. 15:00) a starý skript ho podle hodiny označil jako druhý odpolední tah
(`…|odpoledne`, line 2). Zdroj ho podle `type` správně uloží jako `…|vecer`; kdo stáhne znovu
starší období (`--od` přes svátky), dostane tyto tahy podruhé pod večerním klíčem.

Selenium je v `backend/requirements.txt`, Chromium a chromedriver (balíčky Debianu
`chromium`, `chromium-driver`) jen v cíli `api` Dockerfile — obraz tím naroste zhruba o 750 MB.
Cesty jdou přepsat `APP_CHROMIUM` a `APP_CHROMEDRIVER`; mimo obraz (lokálně) je najde Selenium
Manager. Selenium se importuje až při stahování, API proces ho nenačítá.

## Rozhraní zdroje

```python
class Zdroj(Protocol):
    hra: str                                                # slug z app/games.py
    def stahni(self, od: datetime | None) -> list[VstupniTah]: ...
```

- `hra` — jedna z `maxa`, `sportka`, `eurojackpot`, `euromiliony`, `stastnych10`, `keno`, `rychla6`.
- `stahni(od)` — vrátí tahy vylosované **od `od` včetně** (`od` je pražský místní čas bez
  zóny). `od=None` znamená „nic uloženého zatím není“ — vrať celou historii, kterou zdroj umí
  (nebo rozumný začátek). Vrátit víc, než je potřeba, nevadí: už uložené tahy se přeskočí.
- `od` rámec počítá jako *poslední uložený tah hry − 2 dny* (`PREKRYV`), takže se opožděně
  zveřejněné nebo opravené tahy chytí i při výpadku. Ručně ho jde přepsat `--od`.
- Chyba sítě nebo nečekaný formát stránky → **vyhoď výjimku**. Rámec ji zaloguje, daný zdroj
  přeskočí, ostatní doběhnou a příkaz skončí kódem 1. Nevracej tiše prázdný seznam.
- Třída se vytváří bez argumentů (`Trida()`), konstruktor nesmí sahat na síť.

## Kam soubor dát a jak ho zaregistrovat

1. Zkopíruj šablonu `backend/app/stahovani/ukazka.py` do `backend/app/stahovani/<hra>.py`
   (např. `sportka.py`). Jméno modulu nesmí začínat `_` a nesmí být `zaklad`/`ukazka`.
2. Nahraď `_nacti_surova_data` skutečným stažením a rozborem (`urllib.request` ze standardní
   knihovny, nebo přidej např. `httpx2` do `backend/requirements.txt` — zatím je jen ve vývojových, kvůli TestClientu).
3. Označ třídu dekorátorem:

```python
from app.stahovani import registruj_zdroj

@registruj_zdroj
class ZdrojSportka:
    hra = "sportka"

    def stahni(self, od):
        ...
        return [VstupniTah(...), ...]
```

`nacti_zdroje()` při spuštění `stahni` naimportuje všechny moduly balíčku, dekorátor zapíše
instanci do registru `ZDROJE[hra]`. Pro jednu hru smí existovat jen jeden zdroj. Ukázkový
zdroj (`ukazka.py`, generuje tahy MAXA bez sítě) se registruje jen s `APP_STAHOVANI_UKAZKA=1` a nahradí skutečný zdroj MAXA.

## Kontrakt `VstupniTah` (`app/sources/types.py`)

| pole | význam |
|---|---|
| `game` | slug hry, musí se rovnat `hra` zdroje |
| `source_id` | stabilní klíč tahu u zdroje, max 64 znaků. Stejný tah = vždy stejný klíč (číslo slosování, datum + čas tahu…) |
| `line` | 1–9; rozlišuje víc tahů pod jedním `source_id` (Sportka: 1. a 2. tah) |
| `drawn_at` | `datetime` — **pražský místní čas bez časové zóny** (tak ho ukládá import i DB). Čas se zónou (`tzinfo`) rámec převede na Europe/Prague sám |
| `slot` | čas tahu podle `Hra.slots` (`maxa`: `odpoledne`/`vecer`, `sportka`: `tah1`/`tah2`, `stastnych10`: `poledne`/`vecer`), jinak `None` |
| `numbers` | `{název osudí: [čísla v pořadí tažení]}` podle `app/games.py`, např. Eurojackpot `{"main": [5 čísel], "euro": [2 čísla]}` |
| `meta` | volitelný slovník (JSON), např. `{"zdroj": "allwyn", "id_slosovani": 123}` |

Pravidla kontroly jsou stejná jako u ručního nahrávání (`chyba_validace`): správný počet
různých čísel v rozsahu, známá osudí a časy tahu. Navíc rámec kontroluje typ, `game`,
neprázdné `source_id` a jeho délku. **Neplatné tahy se zalogují (WARNING) a přeskočí**,
platné se uloží; počet neplatných je v souhrnném řádku logu.

Duplicity: tah se neuloží, pokud už v DB je se stejným `(game, source_id, line)` (ON CONFLICT
DO NOTHING) **nebo** se stejným `(drawn_at, slot, line)` — to zachytí tahy nahrané dřív ručně
pod jiným klíčem. Pro MAXA přesto používej klíč `YYYY-MM-DD|<slot>` jako historie a ruční
nahrávky. Ruční nahrávky jiných her mají klíč `manual|<drawn_at>|<slot>`.

## Příkaz `stahni`

```
python -m app.cli stahni [--hra SLUG] [--od YYYY-MM-DD] [--suchy-beh]
```

- bez `--hra` projde všechny registrované zdroje (žádný registrovaný → nic, kód 0);
- `--od` přepíše výchozí začátek (poslední tah − 2 dny);
- `--suchy-beh` stáhne, zkontroluje a spočítá nové tahy, ale nic neuloží ani nepřepočítá.

Po uložení nových tahů se přepočítají statistiky dané hry (jako `compute --game`).
Log na konci každého zdroje:

```
Stahování maxa (od 2025-01-05 18:10:00): staženo=9 platných=9 neplatných=0 nových=4 vloženo=4 duplicit=5
```

Návratové kódy: **0** v pořádku, **1** některý zdroj nebo přepočet selhal (ostatní doběhly),
**2** `--hra` nemá registrovaný zdroj.

## Lokální vyzkoušení

```
docker compose up -d --build                                   # db + migrace + api
docker compose run --rm jobs stahni --hra maxa --suchy-beh     # nic neuloží, jen vypíše počty (živě z maxa.cz)
docker compose run --rm jobs stahni --hra sportka --suchy-beh  # živě ze sportkasazka.cz
docker compose run --rm jobs stahni --hra maxa                 # uloží a přepočítá
docker compose run --rm -e APP_STAHOVANI_UKAZKA=1 jobs stahni --hra maxa --suchy-beh  # ukázkový zdroj
```

Po změně kódu zdroje znovu sestav obraz (`docker compose build migrate`). Testy:
`docker compose --profile test run --rm --build test`. Test zdroje bez sítě: podstrč
`_nacti_surova_data` (nebo HTTP odpověď) uloženou ukázkou stránky a ověř výsledné
`VstupniTah` (skutečné zdroje: `backend/tests/test_zdroje_tahu.py` s odpověďmi uloženými ze
živého běhu v `backend/tests/fixtures/`); jak testovat přes CLI s vlastním registrem, ukazuje `backend/tests/test_stahovani.py`.

## Provoz v Kubernetes

Deploy chart (repo `deploy-lottery`, chart `lottery`) má pro každou hru CronJob
`<release>-stahni-<hra>` se stejným obrazem jako API a argumenty
`-m app.cli stahni --hra <hra>`. Řídí se hodnotami:

```yaml
stahovani:
  maxa: { enabled: true, schedule: "20 14,18 * * *" }   # po odpoledním a večerním tahu
  keno: { enabled: false, schedule: "*/10 * * * *" }
```

Ve výchozím stavu jsou všechny vypnuté; zapni jen hry, které mají registrovaný zdroj
(jinak úloha skončí kódem 2 a Kubernetes ji označí jako neúspěšnou). Registrované jsou
`sportka` a `maxa`.

Chromium pro MAXA: zdroj ho spouští s `--disable-dev-shm-usage`, takže nepotřebuje velké
`/dev/shm` (výchozích 64 MiB v podu stačí, sdílená paměť jde do `/tmp`). Potřebuje zapisovatelné
`/tmp` (v chartu emptyDir; kořen kontejneru je jen pro čtení) a když `HOME` není zapisovatelný,
spustí Chromium s `HOME=/tmp` sám. Špička paměti celého podu je kolem 480 MiB (ověřeno s
`--read-only`, uživatelem 10001 a bez capabilities), limit úloh stahování v chartu je 1 GiB.
Běh trvá kolem 30 s (5 s čekání na stránku + až 15 s na lištu cookies). Časy jsou v zóně
Europe/Prague, souběh je zakázaný (`concurrencyPolicy: Forbid`) — pomalý běh se nepřekryje
s dalším. Selhání (kód ≠ 0) je vidět ve stavu Jobu a v logu podu.
