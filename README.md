# Loterijní statistiky

Webová aplikace s **popisnou statistikou** výsledků českých loterií (MAXA, Sportka,
Eurojackpot, Euromiliony, Šťastných 10, Keno, Rychlá 6): četnosti čísel, zpoždění, páry,
rozložení součtů a podobně. Aplikace **nic nepředpovídá** – losování jsou nezávislé
náhodné pokusy a žádná statistika z minulosti nezvyšuje šanci na výhru. Metodika a právní
informace jsou v `frontend/public/metodika.html`.

## Architektura

```
prohlížeč ── Ingress (Traefik, TLS) ── lottery (FastAPI: /api + statický web) ──▶ PostgreSQL
                                                                  ▲
                                           CronJob compute ───────┘
```

| Část | Technologie | Kde |
|---|---|---|
| Backend | Python 3.15, FastAPI, SQLAlchemy 2, Alembic (migrace), PostgreSQL | `backend/` |
| Frontend | statické HTML + ES moduly bez build kroku; servíruje je týž FastAPI proces (`/`), kód zůstává v `frontend/public` | `frontend/public/` |
| Úlohy | CLI `python -m app.cli …` (migrace, import, přepočet statistik) | `backend/app/cli.py` |
| Platby | Stripe Checkout + Customer Portal, webhook | `backend/app/billing.py` |

Jeden obraz `ghcr.io/ckkrmelin-star/maxa-automat` (`Dockerfile` v kořeni, build context = kořen
repozitáře, target `api`): uvicorn na portu 8000 pod uid 10001, servíruje `/api/*` i statický
frontend (`frontend/public` → `/app/static`, `APP_STATIC_DIR`), obsahuje i CLI úloh. Bezpečnostní
hlavičky (CSP, HSTS, `X-Frame-Options`, COOP, …), `Cache-Control: no-cache` pro statické soubory,
gzip, kontrolu CSRF a hlavičky Host a limity velikosti požadavků řeší aplikace sama
(`backend/app/ochrana.py`, `backend/app/web.py`), žádný nginx před ní není. Neznámé `/api/*`
vrací JSON 404.

Bezpečnost v kostce (podrobnosti v docstringech modulů):

- **Limit těla** se počítá ze skutečně přijatých bajtů, platí tedy i pro `Transfer-Encoding: chunked`:
  import tahů `APP_UPLOAD_MAX_BYTES` + 1 MB, ostatní `/api/*` 1 MB, statické soubory žádné tělo → 413.
  Import (multipart) se parsuje až po ověření správce (anonymně 401 i s rozbitým tělem), nejvýš
  jeden soubor a dvě pole.
- **IP klienta** (omezovače pokusů) se z `X-Forwarded-For` bere jen od proxy v
  `APP_TRUSTED_PROXIES` (uvicorn běží s `--no-proxy-headers`, hlavičky vyhodnocuje aplikace).
  Kromě limitů podle IP platí limity podle e-mailu: 10 neúspěšných přihlášení k jednomu účtu za
  15 min, 3 ověřovací / resetovací maily na adresu za hodinu.
- **Hostitel:** v produkci jen host z `APP_PUBLIC_BASE_URL` (+ `APP_ALLOWED_HOSTS`); sondy
  `/api/health`, `/api/ready`, `/healthz` jsou výjimka (kubelet posílá IP podu).
- **Relace:** JWT v HttpOnly cookie, platnost `APP_SESSION_TTL_HOURS` (72 h), při používání se
  klouzavě obnovuje. Odhlášení zneplatní token na serveru (tabulka `revoked_sessions`),
  `POST /api/auth/logout-all` zneplatní všechny relace (`users.session_version`), změna hesla také.
  V produkci (`APP_COOKIE_SECURE=true`) se cookie jmenuje `__Host-session`; starší cookie `session`
  se přechodně přijímá a hned vymění. Čtení starého názvu (`app/relace.py`, `token_z_pozadavku`)
  lze odstranit 72 h po nasazení.
- **Registrace** u existujícího e-mailu vrací 409 (frontend po registraci rovnou přihlašuje);
  výčet účtů brzdí limit podle IP. Žádost o reset hesla vrací vždy 204 a mail se posílá až po
  odpovědi.
- **E-maily:** tělo ani odkazy s tokeny se nelogují. Produkce bez `APP_SMTP_HOST` nenastartuje;
  ve vývoji bez SMTP se zaloguje jen odkaz.
- **Stripe:** webhook je idempotentní (tabulka `stripe_events`), produkt se odvozuje z ceny,
  ne z metadat; výmaz účtu zruší ve Stripe všechna předplatná zákazníka a zákazníka smaže
  (viz Stripe níže).
- **Chromium (zdroj MAXA)** běží s `--no-sandbox`: sandbox Chromia potřebuje neprivilegované
  user namespaces, které profil seccomp `RuntimeDefault` (k8s i Docker) zakazuje (ověřeno: bez
  `--no-sandbox` „No usable sandbox!“). Povolit by to šlo jen vlastním profilem seccomp na uzlech
  nebo setuid pomocníkem (vyžaduje `allowPrivilegeEscalation`), obojí je horší. Dopad zmírňuje,
  že úlohy stahování dostávají jen `APP_DATABASE_URL` (žádné klíče Stripe/JWT/SMTP), běží jako
  uid 10001 s read-only kořenem a bez capabilities.

Health endpointy: `GET /api/health` (liveness), `GET /api/ready` (kontroluje DB),
`GET /healthz` (alias `/api/health`).

## Zdroje dat

Výsledky losování **nahrává ručně administrátor** – žádné scrapery ani automatické
stahování v provozu neběží.

| Způsob | Použití |
|---|---|
| Admin stránka webu | nahrání CSV/JSON s výsledky (import + přepočet statistik) |
| `python -m app.cli import-csv --game SLUG soubor.csv` | hromadný import, např. starší historie |
| Seed MAXA | `backend/seed/maxa_full_chronological.json` – historie MAXA, nahraje se automaticky při `init-db`, pokud je DB prázdná |
| Přepočet při nasazení | `init-db` přepočítá hry, které mají tahy, ale chybí jim analýza nebo je ve starém formátu bez karet (čerstvé nasazení tak karty ukáže hned) |

Formát CSV (UTF-8, hlavička povinná):

```
drawn_at,slot,line,<názvy osudí…>
2024-05-01T20:00,vecer,1,3 7 12 25 33 41
```

- `drawn_at` – ISO datum nebo datum a čas (`2024-05-01`, `2024-05-01T20:00`),
- `slot` – volitelný (např. `odpoledne`/`vecer` u MAXA, `tah1`/`tah2` u Sportky),
- `line` – volitelné číslo řady (výchozí 1),
- sloupce osudí podle hry (`main`, `euro`, `bonus`), čísla oddělená mezerou.

Hry (`SLUG`): `maxa`, `sportka`, `eurojackpot` (`main`, `euro`), `euromiliony`
(`main`, `bonus`), `stastnych10`, `keno`, `rychla6`. Import je idempotentní –
opakované nahrání stejného tahu nic nezduplikuje.

## Lokální spuštění (docker compose)

```bash
docker compose up -d --build                  # db + api (API i web) na http://localhost:8080
docker compose run --rm jobs compute          # přepočet statistik
docker compose --profile test run --rm test   # testy backendu proti Postgresu
```

Lokální konfigurace je v `docker-compose.yml` (`APP_ENV=dev`: vypnuté kontroly tajemství a
hlavičky Host, zapnuté `/api/docs`). Bez `APP_SMTP_HOST` se do logu zapíše jen odkaz z e-mailu.
Port 8080 je publikovaný jen na `127.0.0.1`.

Import CSV lokálně:

```bash
docker compose run --rm -v "$PWD/data:/data:ro" jobs import-csv --game sportka /data/sportka.csv
```

## Konfigurace

Všechna nastavení jsou proměnné prostředí s prefixem `APP_` (`backend/app/config.py`).

| Proměnná | Tajná | Popis |
|---|---|---|
| `APP_DATABASE_URL` | ano | `postgresql+psycopg://user:heslo@host:5432/db` |
| `APP_JWT_SECRET` | ano | náhodný řetězec, min. 32 znaků |
| `APP_STRIPE_SECRET_KEY`, `APP_STRIPE_WEBHOOK_SECRET` | ano | klíče Stripe (ceny se zadávají v `/admin-ceny.html`) |
| `APP_SMTP_HOST`, `APP_SMTP_PORT`, `APP_SMTP_USER`, `APP_SMTP_PASSWORD` | ano | odchozí pošta (bez `APP_SMTP_HOST` produkce nenastartuje) |
| `APP_SMTP_FROM` | ne | odesílatel e-mailů |
| `APP_ENV` | ne | `prod` (výchozí) nebo `dev` |
| `APP_PUBLIC_BASE_URL` | ano | `https://<host>` – odkazy v e-mailech, návraty ze Stripe, povolený Host |
| `APP_TRUSTED_PROXIES` | ne | IP/CIDR proxy, jejichž `X-Forwarded-For` se respektuje (čárkou; výchozí `127.0.0.1`, `*` v produkci zakázáno). V k8s adresy, ze kterých se k podu připojuje Traefik: běží s `hostNetwork` na ingress uzlu, takže je to adresa `cni0` (`10.42.<n>.1`, pod na stejném uzlu) a `flannel.1` (`10.42.<n>.0`, pod na jiném uzlu) tohoto uzlu – v clusteru `10.42.0.0,10.42.0.1` (ingress uzel `k8s-master`, podCIDR `10.42.0.0/24`). Celý pod CIDR nedávat: pak by IP mohl podvrhnout kterýkoli pod. |
| `APP_ALLOWED_HOSTS` | ne | další povolené hodnoty hlavičky Host (čárkou) |
| `APP_SESSION_TTL_HOURS` | ne | platnost relace, výchozí 72 (klouzavě se obnovuje) |
| `APP_COOKIE_SECURE` | ne | `true` v produkci (cookie `__Host-session`) |
| `APP_LOG_LEVEL` | ne | `INFO` |

Proměnné `APP_STRIPE_PRICE_*` z dřívějších verzí se už nepoužívají (ceny jsou v databázi).

## Testy

```bash
docker compose --profile test run --rm test
```

nebo bez Dockeru (potřebuje Postgres s databází `lottery_test`):

```bash
cd backend
pip install -r requirements-dev.txt
export APP_TEST_DATABASE_URL=postgresql+psycopg://lottery:lottery@localhost:5432/lottery_test
ruff check app tests migrations && pytest -q
```

## CI (GitHub Actions)

`.github/workflows/ci.yml`:

1. Na každý PR i push do `main`: ruff, `pip-audit` (známé zranitelnosti závislostí) a pytest proti
   službě `postgres:17`. Akce jsou připnuté SHA commitu (tag v komentáři).
2. Na push do `main` po úspěšných testech: build a push obrazu `maxa-automat` do GHCR s tagy `main-<YYYYMMDDHHmmss>` (čas commitu v UTC) a
   `sha-<krátký sha>`.

CI do žádného repozitáře nic necommituje. Nasazení nového tagu řeší Argo CD Image Updater.

## Nasazení (Kubernetes, Argo CD)

Kubernetes manifesty **nejsou v tomto repozitáři**. Aplikace běží z GitOps repozitáře
`Sourcelab/deploy` (`ssh://git@git.sc-l.eu:2222/Sourcelab/deploy.git`):

| Co | Kde (deploy repo) |
|---|---|
| Helm chart | `charts/lottery` – Deployment `lottery` (API i statický web, port 8000, 1 replika, `Recreate`, init container `python -m app.cli init-db`), Ingress `lottery` (Traefik, cert-manager `letsencrypt-prod`), ConfigMap `lottery`, CronJob `lottery-compute` (každých 30 min) |
| Application | `apps/sites/lottery.yaml` (namespace `sites`, projekt `miksa`, host `loterie.sc-l.eu`) |
| Image Updater | `apps/image-updaters.yaml` – sleduje nejnovější `main-\d{14}` obrazu `maxa-automat` |

API běží vždy v **jedné replice**: omezovač pokusů o přihlášení je v paměti procesu, víc
replik by limit násobilo.

Release: push do `main` → CI otestuje a nahraje obraz → Image Updater nastaví nový tag na
Application → Argo CD nasadí (init container nejdřív spustí migrace).

### Kroky na straně Ansible / provozu (jednorázově)

1. **Secret `lottery`** v namespace `sites` (`secrets/sites.vault.yml`, `k8s_secrets`) s klíči
   `APP_DATABASE_URL`
   (`postgresql+psycopg://lottery:<heslo>@postgres-direct.services.svc.cluster.local:5432/lottery`),
   `APP_JWT_SECRET`, `APP_STRIPE_SECRET_KEY`, `APP_STRIPE_WEBHOOK_SECRET`,
   `APP_SMTP_HOST`, `APP_SMTP_PORT`, `APP_SMTP_USER`, `APP_SMTP_PASSWORD`; pak `make argocd`.
2. **Databáze a role `lottery`** na sdíleném Postgresu (+ pravidlo v `pg_hba`).
3. **DNS** pro host (`loterie.sc-l.eu` nebo finální doménu) → ingress uzel.
4. Po prvním úspěšném buildu v `main` přepnout balíček `maxa-automat` v GHCR na **public**
   (nové balíčky jsou soukromé), jinak je potřeba
   pull secret pro cluster i pro Image Updater.
5. V GitHub repozitáři přidat webhook *Registry packages* na
   `https://argocd.sc-l.eu/webhook?type=ghcr.io` (jinak Image Updater jen polluje).
6. Teprve potom mergnout větev `feat/lottery` v deploy repozitáři (`make lint test`).

Prvotní data: po nasazení nahrát výsledky přes admin stránku, nebo jednorázově:

```bash
pod=$(kubectl -n sites get pod -l app=lottery -o name | cut -d/ -f2)
kubectl -n sites cp sportka.csv "$pod:/tmp/sportka.csv"
kubectl -n sites exec "$pod" -- python -m app.cli import-csv --game sportka /tmp/sportka.csv
kubectl -n sites create job --from=cronjob/lottery-compute lottery-compute-now
```

## Stripe

1. Ceny nastavit v aplikaci na `/admin-ceny.html` (správce): řádky = loterie + balíček „Všechny
   loterie“ (`vse`), sloupce = tarify, celé Kč. Aplikace přes Stripe API sama založí Product (jednou
   na produkt) a Price (týdenní = **jednorázová**, měsíční = opakovaná měsíčně, čtvrtletní = každé
   3 měsíce, měna CZK). Změna částky vytvoří novou Price a starou deaktivuje. Bez nastavené ceny se
   tarif neprodává. Ceny uložené bez Stripe klíče se ve Stripe doplní při dalším uložení nebo při
   první objednávce.
2. Webhook endpoint `https://<host>/api/billing/webhook` s událostmi:
   - `checkout.session.completed`
   - `checkout.session.async_payment_succeeded`
   - `customer.subscription.created`
   - `customer.subscription.updated`
   - `customer.subscription.deleted`

   Jeho signing secret patří do `APP_STRIPE_WEBHOOK_SECRET`. Verzi API webhooku nastavit na
   **`2026-12-16.endive`** – stejnou, jakou aplikace posílá ve všech požadavcích (konstanta
   `STRIPE_API_VERZE` v `backend/app/stripe_api.py`, knihovna `stripe` 17.x přes `StripeClient`).
   Verze je přišpendlená v kódu; při povýšení knihovny ji měnit vědomě a zároveň u webhooku.
   Opakované doručení téže události nic nezmění (tabulka `stripe_events`); jedna jednorázová
   objednávka přidá týden jen jednou. Produkt a tarif se berou z ceny položky (tabulka `prices`,
   starší deaktivované ceny podle Stripe Productu produktu), ne z metadat: neznámá cena nedá
   přístup, jen se zaloguje.
3. Zapnout Customer Portal (zrušení / změna předplatného). Změna tarifu na jiný produkt v portálu
   se promítne (původní produkt končí hned).
4. Výmaz účtu (`DELETE /api/auth/me`) ve Stripe vypíše a zruší všechna předplatná zákazníka,
   expiruje jeho otevřené objednávky a zákazníka smaže; když Stripe selže, účet se nesmaže (502).
   Faktury a platby zákazníka zůstávají ve Stripe i po smazání zákazníka (účetní doklady).
5. Nejdřív vyzkoušet v test módu (`sk_test_…`), pak přepnout na live klíče.

## Před spuštěním

- [ ] Vyplnit všechna místa `[DOPLŇTE]` ve `frontend/public/metodika.html` (provozovatel,
      IČO, sídlo, rejstřík, plátcovství DPH).
- [ ] Nastavit SMTP (ověřovací e-maily a reset hesla) a ověřit doručitelnost (SPF/DKIM).
- [ ] Právní kontrola textů (obchodní podmínky, GDPR, reklama na hazardní hry, žádné
      sliby výhry) advokátem.
- [ ] Ověřit u Stripe, že je tento typ podnikání povolený (statistiky k loteriím mohou
      spadat do „restricted businesses“) – před prvním ostrým prodejem.
- [ ] Silný náhodný `APP_JWT_SECRET`, `APP_COOKIE_SECURE=true`, správné `APP_PUBLIC_BASE_URL`.
- [ ] Zálohy databáze `lottery` (sdílený Postgres – ověřit, že je zahrnutá).
- [ ] Nahrát počáteční data všech her a zkontrolovat statistiky.

## Struktura repozitáře

```
backend/            FastAPI aplikace, migrace, testy, seed MAXA
frontend/public/    statický web (servíruje ho FastAPI)
Dockerfile          jediný obraz (API + statický web), context = kořen
deploy/postgres-init/  SQL pro lokální compose (testovací DB)
docker-compose.yml  lokální vývoj
.github/workflows/  CI
AUDIT.md            audit původní verze
```

Původní soubory v kořeni (`index.html`, `vypocet.py`, `maxa_scraper.py`, …) jsou pozůstatky
staré verze, ponechané dočasně jako reference.
