# Nastavení víceloteriového provozu

Tento dokument popisuje kroky potřebné k plnému provozu webu s více
loteriemi a samostatnými předplatnými. Většina je už hotová v kódu –
zbývají dva zásahy, které vyžadují přístup do dashboardů (nelze udělat
z repa): **Supabase migrace** a **úprava Stripe edge funkcí**.

---

## 1. Supabase migrace (NUTNÉ – udělej jako první)

Ve Supabase Dashboard → **SQL Editor** vlož obsah souboru
[`web/supabase_migrace.sql`](supabase_migrace.sql) a spusť ho.

Přidá sloupec `lottery_id` do tabulek `predikce`, `public_stats`
a `subscriptions` a stávající řádky označí jako `maxa`.

**Bez migrace** web běží ve zpětně kompatibilním režimu (filtry se
přeskočí), ale:
- stránky loterií kromě Maxy by čtla data Maxy (poslední řádek bez filtru),
- uploady z Actions s `lottery_id` by selhávaly.

---

## 2. Stripe edge funkce (create-stripe-checkout)

> ✅ **Hotové šablony s namapovanými cenami jsou v repu:**
> - [`web/edge/create-stripe-checkout.ts`](edge/create-stripe-checkout.ts)
> - [`web/edge/stripe-webhook.ts`](edge/stripe-webhook.ts)
>
> Obsah zkopíruj do příslušných funkcí v Supabase (Dashboard → Edge Functions).
> Produkty a ceny (test režim) vytvořil skript [`web/stripe_produkty.py`](stripe_produkty.py),
> mapa Price ID je v [`web/stripe_price_mapa.json`](stripe_price_mapa.json).

Web volá edge funkci s parametry `lottery` a `plan`
(tři plány: **weekly** = týden, **monthly** = měsíc, **quarterly** = čtvrtletí):

```
POST /functions/v1/create-stripe-checkout?plan=monthly&lotery=sportka
body: { "plan": "monthly", "lottery": "sportka" }
```

Důležité detaily implementace:
- **týdenní cena je ONE-TIME** → checkout běží v `mode="payment"` a webhook
  zapíše přístup na 7 dní (`valid_until = nyní + 7 dní`), nejde o Stripe subscription
- **měsíční/čtvrtletní** běží v `mode="subscription"` → webhook čte `current_period_end`
- **Překlad identifikátorů:** Stripe metadata používají u Maxy `lottery_id="maxa_2x"`
  (dle zadání), ale web a Supabase používají `"maxa"` — edge funkce i webhook
  proto překládají `maxa_2x → maxa` (pomocná metadata `web_lottery`/`web_lottery_id`)
- tabulka `subscriptions` potřebuje unique constraint:
  ```sql
  ALTER TABLE public.subscriptions
    ADD CONSTRAINT subscriptions_user_lottery_uniq UNIQUE (user_id, lottery_id);
  ```
  (bez něj `onConflict: "user_id,lottery_id"` v upsertu selže)

### Povinné secrets v Supabase (Edge Functions → Secrets)
| Secret | Hodnota |
|---|---|
| `STRIPE_SECRET_KEY` | `sk_test_...` (po přechodu na live: `sk_live_...`) |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` ze Stripe → Developers → Webhooks |
| `SITE_URL` | `https://historie-loterie.cz` |

### Registrace webhooku v Stripe
Developers → Webhooks → **Add endpoint**:
- URL: `https://btctvysgipfkhouovwxr.supabase.co/functions/v1/stripe-webhook`
- Eventy: `checkout.session.completed`, `customer.subscription.updated`,
  `customer.subscription.deleted`, `invoice.payment_failed`

> ✅ Doména `historie-loterie.cz` je připojena k Workeru přes custom domains
> v `wrangler.jsonc` (apex + www). Záložní adresa
> `https://maxa-automat.predikce.workers.dev` zůstává aktivní.

## 3. Stripe webhook (zápis předplatného)

Webhook (funkce typu `stripe-webhook`) musí při `checkout.session.completed`
/ `customer.subscription.*` zapisovat `lottery_id` do tabulky `subscriptions`:

```js
const loterie = (event.data.object.metadata?.lottery) || "maxa";

// při vytvoření předplatného:
await supabase.from("subscriptions").upsert({
  user_id: userId,
  lottery_id: loterie,        // ← nový sloupec
  stripe_customer_id: customer,
  stripe_subscription_id: subscription,
  status: "active",
  valid_until: new Date(...),
}, { onConflict: "user_id,lottery_id" });
```

> Pole v `onConflict` musí odpovídat unique constraintu – po migraci
> případně přidej: `ALTER TABLE public.subscriptions
> ADD CONSTRAINT subscriptions_user_lottery_uniq UNIQUE (user_id, lottery_id);`

## 4. Spuštění výpočtů pro všechny loterie

Po migraci spusť workflow ručně:
**Actions → „Lotte­rie Výpočet" → Run workflow** (spustí výpočty pro
všechny loterie a uploadne data se `lottery_id`).

Od té doby běží automaticky:
- **2× denně** (14:30 a 21:30 SEČ) – stáhne Allwyn loterie, spočítá vše,
- **při pushi** změn některého datového souboru,
- Maxu/Mega Maxu stahuješ lokálně (Selenium) a pushneš `maxa_recent.json`.

## 5. Kontrola

| Co | Kde | Očekávaný výsledek |
|---|---|---|
| Landing | `https://…workers.dev/` | karty 6 loterií s posledními tahy |
| Maxa | `/maxa.html` | původní aplikace (PRO/FREE dle předplatného maxa) |
| Sportka | `/sportka.html` | Konzensus, M01–M30, ML, FFT |
| Klasiky | `/eurojackpot.html` … | statistiky, gapy, predikce |
| Supabase | Table Editor → `public_stats` | řádky s `lottery_id` pro každou loterii |
