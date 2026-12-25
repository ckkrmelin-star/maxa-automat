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

Web volá edge funkci s novým parametrem `lottery`:

```
POST /functions/v1/create-stripe-checkout?plan=monthly&lotery=sportka
body: { "plan": "monthly", "lottery": "sportka" }
```

Ve funkci je potřeba:
1. přečíst `lottery` (query nebo body),
2. vybrat podle ní Stripe **Price ID** (každá loterie má vlastní produkt/cenu),
3. předat `metadata.lottery` do checkout session
   (aby webhook věděl, ke které loterii předplatné patří).

Příklad úpravy (přizpůsob své aktuální funkci):

```js
const CENY = {
  maxa:       "price_XXXX1", // Maxa PRO 230 Kč/měs
  sportka:    "price_XXXX2", // Sportka PRO 190 Kč/měs
  eurojackpot:"price_XXXX3",
  extrarenta: "price_XXXX4",
  minirenta:  "price_XXXX5",
  megamaxa:   "price_XXXX6",
};

const loterie = (req.body?.lottery) || (new URL(req.url).searchParams.get("lottery")) || "maxa";
const cena = CENY[loterie] || CENY.maxa;

const session = await stripe.checkout.sessions.create({
  mode: "subscription",
  line_items: [{ price: cena, quantity: 1 }],
  success_url: "https://historie-loterie.cz/?payment=success",
  cancel_url:  "https://historie-loterie.cz/",
  metadata: { user_id: user.id, lottery: loterie },   // ← klíčové
  subscription_data: { metadata: { user_id: user.id, lottery: loterie } },
});
```

> ⚠️ `success_url` nastav na finální doménu (nyní workers.dev) – jinak se
> uživatel po platbě vrátí na starou adresu.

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
