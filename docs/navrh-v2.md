# Návrh v2: předplatné per loterie, karty per loterie, stahování, generátor

Společné rozhraní pro paralelní práci. Kdo co vlastní, je v posledním oddílu. Názvy v kódu
česky podle `docs/slovnik.md`. Každý soubor ≤ 400 řádků, žádné inline styly/skripty (CSP).

## 1. Předplatné per loterie (fáze 1, agent „předplatné“)

- **Produkt** = jedna loterie (`slug` hry) nebo balíček **`vse`** (všechny loterie).
- **Tarify** beze změny: `weekly` (jednorázová platba, 7 dní, sčítá se), `monthly`, `quarterly`
  (předplatné).
- **Ceny v administraci**: tabulka `prices` (migrace **0002**): `id, product (slug|'vse'),
  plan, amount_czk (int, haléře ne — celé Kč), active, stripe_price_id, stripe_product_id,
  updated_at`, unikátní `(product, plan)`. Při uložení ceny aplikace přes Stripe API vytvoří
  Product (jednou na produkt) a novou Price (Stripe ceny jsou neměnné → stará se deaktivuje).
  Bez Stripe klíče (dev) se cena uloží jen do DB.
- **Předplatné**: tabulka `subscriptions` dostane sloupec `product` (slug|'vse'); unikátní
  `(user_id, product)` místo `user_id`. Stávající řádky migrace převede na `product='vse'`.
- **Přístup**: `ma_pristup(uzivatel, slug, ted) -> bool` (aktivní předplatné na `slug` nebo
  `vse`), v `deps.py` závislost `vyzaduj_pristup_ke_hre(slug)`. 402 bez přístupu.
- **`GET /api/auth/me`** vrací navíc `pristup: [slug…]` (aktivní hry; balíček rozbalí na
  všechny) a `predplatna: [{product, plan, status, valid_until}]`. `pro` = `len(pristup) > 0`.
- **Ceník**: `GET /api/billing/prices?product=<slug>` → ceny pro hru + balíček `vse`.
  `POST /api/billing/checkout` tělo `{product, plan, accept_terms, waive_withdrawal}`.
- **Admin**: `GET/PUT /api/admin/prices` + stránka `admin-ceny.html` (`js/admin-ceny.js`).
- **Frontend**: `js/billing.js` exportuje `htmlCeniku(ja, hra)` (async data načte
  `nactiCenik(hra)` předem) a `navazCenik(koren, ja, hra)`; účet v dialogu ukáže seznam
  předplatných.

## 2. Karty per loterie (fáze 1, agent „karty“)

- **Registr karet** v kódu (`app/karty/registr.py`): pro každou kartu `klic`, název,
  funkce výpočtu, **schéma parametrů** (název, typ int/float/bool/výběr, výchozí, min, max,
  popisek), pro které hry dává smysl (podle osudí/časů tahu), výchozí `verejna` (FREE)
  a pořadí. Výchozí hodnoty = dnešní stav (výsledky se nesmí změnit).
- **Konfigurace v DB**: tabulka `card_configs` (migrace **0003**, `down_revision="0002"`):
  `game, card_key, enabled, public, position, params JSONB, updated_at`, unikátní
  `(game, card_key)`. Chybějící řádek = výchozí z registru.
- `analysis.py` počítá jen zapnuté karty s jejich parametry; veřejný/PRO pohled se
  skládá podle `public`. Výstup analýzy obsahuje `karty: [{klic, nazev, verejna, data}]`
  v pořadí `position`, frontend vykresluje podle `klic` (registr rendererů v JS).
- **Admin**: `GET /api/admin/games/{slug}/cards`, `PUT …/cards` (validace podle schématu,
  po uložení přepočet) + stránka `admin-karty.html` (`js/admin-karty.js`).
- **Pro pohled** `GET /api/games/{slug}/pro` chrání `vyzaduj_pristup_ke_hre` (z bodu 1).
- **`js/main.js`**: PRO pohled jen když `ja.pristup.includes(hra.slug)`; jinak veřejný
  pohled + `htmlCeniku(ja, hra)`.

## 3. Automatické stahování (fáze 1, agent „stahování“)

- Rozhraní zdroje: `app/stahovani/zaklad.py` — `class Zdroj(Protocol)`: `hra: str`,
  `def stahni(self, od: datetime | None) -> list[VstupniTah]`. Registr zdrojů
  `app/stahovani/__init__.py` (`ZDROJE: dict[slug, Zdroj]`), zatím prázdný + ukázkový
  `app/stahovani/ukazka.py` (nečte síť, slouží jako šablona a k testům).
- CLI: `python -m app.cli stahni --hra <slug>` (nebo všechny registrované) → uloží přes
  `uloz_tahy` (ON CONFLICT), pak přepočte statistiky dané hry. Návratový kód ≠ 0 při chybě.
- Stejný image, jiný příkaz. Deploy chart: CronJob per hra z `values` (`stahovani: {maxa:
  {schedule: "...", enabled: false}, …}`), ve výchozím stavu vypnuté, dokud zdroje nedodá
  uživatel.

## 4. Generátor a rozpis (fáze 2, po fázi 1)

- Výběr metody (z registru karet, které vybírají čísla) + parametry → vybraná čísla
  + zpětný test proti náhodě.
- Rozpis do sázek podle pravidel hry (MAXA Kombi/Kombi Plus skupiny, Sportka sloupce,
  systémové sázky) s počtem kombinací a cenou; ceny sázek v administraci.
- Export CSV + tisková verze (CSS @media print), uložené sady (tabulka, migrace **0004**)
  s vyhodnocením proti dalším tahům.
- Rámování neutrální: „Rozpis čísel podle zvolené metody“, vždy zpětný test a upozornění,
  jen přihlášení s přístupem ke hře.

## Kdo co vlastní (fáze 1)

| Agent | Soubory |
|---|---|
| předplatné | `app/billing.py`, `app/api/billing.py`, `app/api/auth.py`, `app/deps.py`, `app/models.py` (Price, Subscription), migrace 0002, `js/billing.js`, `js/auth.js`, `admin-ceny.html`, `js/admin-ceny.js`, testy billing/auth |
| karty | `app/karty/*`, `app/analysis.py`, `app/stats/*`, `app/api/games.py`, `app/api/admin_karty.py` (nový router), `app/models.py` (CardConfig — jen přidat třídu na konec), migrace 0003, `js/main.js`, `js/render/*`, `admin-karty.html`, `js/admin-karty.js`, `css/additions.css`, testy stats/karty |
| stahování | `app/stahovani/*`, `app/cli.py`, testy stahování, deploy chart (worktree `~/projects/deploy-lottery`) |

`app/main.py` (registrace routerů) a `admin.html` (odkazy na nové stránky) upraví každý
agent jen přidáním svého řádku. `models.py` sdílí dva agenti: každý jen přidává/upravuje
své třídy.
