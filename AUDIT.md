# Audit projektu maxa-automat

**Datum:** 19. 12. 2026

**Rozsah:** scraper (`maxa_scraper.py`), `vypocet.py` a jeho dva moduly, `index.html`, `metodika.html`, CI workflow (`.github/workflows/maxa.yml`), konfigurace Cloudflare (`wrangler.jsonc`).

**Mimo rozsah:** Stripe checkout a webhook (Supabase Edge Functions), databázové tabulky a jejich přístupová pravidla (Supabase RLS) nejsou v repozitáři, proto je nešlo zkontrolovat. Body označené **ověřit** závisí právě na nich.

**Shrnutí:** Největší problém je právní: produkt se prodává jako „predikce“ loterie a to české spotřebitelské právo zakazuje přímo. Paywall jde navíc obejít v prohlížeči a tlačítka tarifů možná účtují špatnou cenu.

---

## 1. Bezpečnost a návrh

### Kritické

- **Paywall existuje jen v prohlížeči.** Všechny PRO modely se počítají v `index.html` z veřejných dat na raw.githubusercontent. Stačí v konzoli prohlížeče nastavit `isSubscribed = true` a odemkne se vše kromě řádku `predikce`. Zdrojový kód algoritmů je také veřejný.
- **Tlačítka tarifů posílají špatný plán** (`index.html:2063-2085`):

  | Tlačítko | Posílá plán |
  |---|---|
  | Týdenní 78 Kč | `monthly` |
  | Měsíční 270 Kč | `quarterly` |
  | 3 měsíce 690 Kč | `yearly` |

  Pokud checkout funkce tyto názvy mapuje doslova, zákazníkům se účtuje špatná cena. **Ověřit.**
- **Podvržená data by mohla spustit kód v prohlížečích uživatelů (ověřit přístupová pravidla).** Data ze Supabase se vkládají do stránky bez escapování (`renderBallGroup` → `innerHTML`) a přihlašovací token leží v localStorage. Pokud jde do `public_stats`, `predikce` nebo `subscriptions` zapisovat veřejným klíčem, nebo si uživatel může upravit vlastní řádek předplatného, útočník může vložit kód, ukrást tokeny nebo si přidělit PRO. Ověřit také, že čtení `predikce` vyžaduje aktivní předplatné, ne jen přihlášení.

### Vysoké

- **Potvrzení e-mailu je vypnuté** („okamžitý přístup bez čekání na e-mail“). Kdokoli se může zaregistrovat na cizí e-mail a pod ním zaplatit.
- **Přihlášení tiše vyprší.** Ukládá se jen access token bez obnovy, takže po zhruba hodině platící uživatel nepozorovaně spadne do FREE zobrazení.
- **Statistiky zamrznou kolem 2. 1. 2027.** CI job commituje `maxa_full_chronological.json`, ale `vypocet.py` ho nikdy nezapisuje, takže soubor stojí na 8. 12. 2026. Soubor s posledními 50 tahy se s ním kolem 2. 1. 2027 přestane překrývat. Pak se sloučení odmítne jen s varováním a do Supabase přestanou chodit nové tahy.
- **Cloudflare publikuje celý repozitář.** `wrangler.jsonc` servíruje `"."`, tedy i `.py` soubory, `.github` a možná i `.git`. Přidat `.assetsignore` nebo složku `public/`.

### Střední

- Listenery pro odhlášení, obnovení a přepnutí režimu jsou zaregistrované dvakrát (`index.html:2953-2985`). Každé obnovení stáhne 2,2 MB soubor dvakrát a dvakrát spustí náročný výpočet v hlavním vlákně, což je na telefonech pomalé.
- Cache-busting při každém načtení znamená, že PRO uživatelé pokaždé stahují 2,2 MB.
- `sw.js` nikdy neplní cache, takže offline režim nefunguje.
- Frontend čte `historie_5`, ale Python zapisuje `historie_10`, takže se tahy z cloudu nikdy nesloučí.
- FREE karty obsahují natvrdo zapsaná čísla, která už jsou zastaralá („8 807 tahů“, tabulky podle dnů v týdnu, „19 507+“ v titulku).
- Stránka nemá Content-Security-Policy, používá inline `onclick` a modální okno nemá focus trap ani zavírání klávesou ESC.
- V CI není připnutá verze `pip install supabase`, actions nejsou připnuté na SHA a `git push` selže, pokud ve stejnou chvíli dorazí push z PC.

V historii gitu jsem nenašel žádná uniklá tajemství; klíč `sb_publishable_` má být veřejný.

---

## 2. Právní stránka (VOP, platby, podmínky)

> Jde o technické čtení, ne o právní radu. Před přijímáním plateb nechte vše zkontrolovat českým advokátem.

- **🔴 Zakázaná obchodní praktika.** Příloha č. 1 bod 16 zákona 634/1992 Sb. (černá listina směrnice EU o nekalých obchodních praktikách) zakazuje tvrdit, že produkt usnadňuje výhru ve hrách o štěstí. Je to nekalé samo o sobě, bez dalšího testu. Přesně tomu odpovídají popisky „Predikce“, „Doporučená osmička“, „Sniper 7“, „Pokročilé AI“, „pravděpodobnost zlomu“ a „Audit úspěšnosti vs. náhoda“. Upozornění „loterie nemá paměť“ produktu odporuje, a nijak ho tedy neléčí. Produkt přerámovat na popisnou statistiku nebo vzdělávání a odstranit jazyk predikcí, včetně názvu v manifestu „Maxa Predikce“.
- **🔴 VOP obsahují nevyplněné zástupné texty.** `[DOPLŇTE IČO]`, adresa i jméno provozovatele jsou prázdné, takže provozovatel není identifikován, jak vyžadují § 1811 a § 1820 OZ. Potřebujete také živnostenské oprávnění a daňovou registraci.
- **🔴 Vzdání se práva na odstoupení pravděpodobně neplatí.** § 1837 písm. l) OZ vyžaduje předchozí výslovný souhlas spotřebitele, jeho potvrzení, že tím právo na odstoupení ztrácí, a potvrzení na trvalém nosiči. Dnes jde jen o větu na stránce v patičce, bez zaškrtávacího pole a bez e-mailu. V současném stavu mohou zákazníci nejspíš do 14 dnů odstoupit a žádat vrácení peněz. Zkontrolujte také pravidla EU o „tlačítku pro odstoupení“ (směrnice 2023/2673, použitelná od 19. 6. 2026).
- **VOP neodpovídají tlačítkům.** Podle VOP je týdenní tarif jednorázový bez automatického obnovení, ale tlačítko posílá `monthly`.
- **GDPR je neúplné.** Chybí: právní základ zpracování, seznam zpracovatelů (Supabase, Stripe, GitHub, Cloudflare), předávání mimo EU, právo podat stížnost u ÚOOÚ a pravidla uchování zohledňující 10letou účetní povinnost.
- **Kontext hazardu.** Aplikace pomáhá sestavovat tikety Maxa Kombi. Doplnit upozornění 18+ a upozornění na zodpovědné hraní s odkazem na pomoc.
- **„Maxa“ je cizí značka.** Její použití v názvu produktu a v manifestu přináší riziko sporu o ochrannou známku a záměnu. Přejmenovat, nebo aspoň doplnit upozornění „není spojeno s MAXA/Tipsport“.
- **Scraping.** Scraper skrývá, že jde o automat (přepsání `navigator.webdriver` a podvržený user agent), aby stáhl archiv výsledků z maxa.cz pro placený produkt. To nejspíš porušuje jejich podmínky a může zasahovat do jejich práva pořizovatele databáze (§ 88 a násl. zákona 121/2000 Sb.). Požádat je o svolení, nebo používat oficiálně zveřejněné výsledky.
- **Stripe.** Služby predikcí loterie mohou spadat mezi omezené nebo zakázané obory Stripe. Potvrdit se Stripe, jinak hrozí zmrazení účtu a zadržení prostředků.
- **Daně.** Pokud jste plátce DPH, ceny musí DPH obsahovat, a prodej v rámci celé EU může vyžadovat režim OSS.

---

## 3. Algoritmy

- **Jádro v Pythonu je statisticky v pořádku.** Chí-kvadrát test je správně upravený pro losování bez vracení (faktor 48/43), turnaj strategií testuje každý tah jen na datech před ním a používá Benjamini-Hochbergovu korekci a Monte Carlo srovnání.
- **Data odpovídají férové loterii.** Upravené chí² je 53,7 při 48 stupních volnosti (p ≈ 0,27).
- **Vlastní kontrola nenašla žádnou výhodu.** Zpětně jsem otestoval 17 505 tahů; před každým tahem se vybralo 8 čísel jen z dřívějších dat. Očekávaný počet trefených čísel při čisté náhodě je 0,980 na tah:

  | Strategie | Trefeno na tah | z |
  |---|---|---|
  | Hot (nejčastější) | 0,985 | 0,85 |
  | Cold (nejdéle nepadlá) | 0,977 | −0,41 |
  | Markov | 0,984 | 0,70 |
  | Náhodný výběr | 0,986 | 0,97 |

  Žádná strategie se od náhody neliší. Produkt nemůže poctivě tvrdit, že dává výhodu.
- **Modely v prohlížeči jsou šum.** Používají ručně zvolené váhy (2,1, 170, 220…). „Audit“ na 500 tazích má směrodatnou chybu zhruba 0,04 trefy a nezobrazuje interval spolehlivosti. Při šesti modelech jeden často „porazí náhodu“ čistě shodou okolností, což v UI vypadá jako výhoda.
- **`pokrocile_analyzy_modul.py` trpí výběrovým zkreslením.**
  - Nejčastější dvojice a trojice mají poměr nad 1 už z konstrukce, protože jde o maximum z 1 176, resp. 18 424 kandidátů.
  - Docstring slibuje Poissonovy p-hodnoty, které se nepočítají.
  - Sčítaná z-skóre nemají korekci na mnohonásobné testování.
  - „Poziční maxima“ jsou triviálně vysvětlitelná pořadovými statistikami.
- **„Hazard %“ odporuje vlastnímu testu v kódu.** Mezery mají geometrické rozdělení bez paměti, takže skutečný hazard je konstantní 6/49. Přesně to ověřuje KS test přímo v kódu.
- **Kvalita kódu:**
  - `vypocet.py` je skript o 12 tisících řádcích, který se spouští už při importu a spoléhá na kontroly `'_agr' in locals()`.
  - Pomocné funkce jsou zdvojené (dvě normální CDF, dva runs testy).
  - Generuje `maxa_report.html`, který CI zahodí.
  - Scraper doplňuje chybějící čísla průměrným počtem, čímž data vymýšlí.

---

## 4. Nasazení přes ArgoCD do k8s

Je to proveditelné a nic zásadního tomu nebrání:

| Komponenta | V k8s |
|---|---|
| Statický frontend | nginx image (jen `index.html`, `metodika.html`, `sw.js`, `manifest.json`, `icon.svg`), sestavený v GitHub Actions a nahraný do GHCR. Deployment, Service a Ingress s cert-managerem. |
| `vypocet.py` | CronJob s Python image, limity zdrojů a `activeDeadlineSeconds`. Potřebuje trvalou historii tahů: PVC nebo tabulku v Supabase místo commitů do gitu. |
| Scraper | CronJob na image s headless Chrome (např. selenium/standalone-chrome). Nahradí ruční pushe „z PC“, viz ale právní bod o scrapingu. |
| Tajemství | `SUPABASE_URL` a `SUPABASE_KEY` přes SealedSecrets, External Secrets nebo SOPS. ArgoCD samo hodnoty tajemství nespravuje. |
| Stripe a přihlašování | Zůstávají na Supabase Edge Functions (beze změny). |

**Navržená struktura:** složka `deploy/` s Kustomize base a prod overlay a ArgoCD `Application` s automatickou synchronizací. Tag image ať zvyšuje ArgoCD Image Updater nebo commit z CI. Frontend přesměrovat na stejnou doménu `/data/*` místo raw.githubusercontent.

**Předpoklad:** datová pipeline musí nejdřív přestat záviset na commitech do gitu, což zároveň opraví chybu se zastaralou historií.

---

## Doporučené pořadí kroků

1. Přepsat rámování produktu a popisky tak, aby nešlo o „predikce“.
2. Vyplnit údaje provozovatele ve VOP a přidat do checkoutu zaškrtávací pole se souhlasem a potvrzovací e-mail.
3. Opravit mapování tlačítek tarifů.
4. Zkontrolovat přístupová pravidla Supabase u všech tří tabulek (`predikce`, `public_stats`, `subscriptions`) a kdo do nich smí zapisovat.
5. Opravit datovou pipeline dřív, než se sloučení kolem 2. 1. 2027 rozbije.
6. Přesunout výpočet PRO modelů na server, nebo přijmout, že paywall jde obejít.
7. Přidat Dockerfile, Kustomize manifesty a ArgoCD Application.
