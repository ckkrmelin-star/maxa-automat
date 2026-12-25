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

Web volá edge funkci s novými parametry `lottery` a `plan`
(tři plány: **weekly** = týden, **monthly** = měsíc, **quarterly** = čtvrtletí):

```
POST /functions/v1/create-stripe-checkout?plan=monthly&lotery=sportka
body: { "plan": "monthly", "lottery": "sportka" }
```

Ve funkci je potřeba:
1. přečíst `lottery` a `plan` (query nebo body),
2. vybrat podle nich Stripe **Price ID** (každá loterie × plán má vlastní cenu),
3. předat `metadata.lottery` + `metadata.plan` do checkout session
   (aby webhook věděl, ke které loterii a na jak dlouho předplatné patří).

Příklad úpravy (přizpůsob své aktuální funkci):

```js
const CENY = {
  //                týden          měsíc           čtvrtletí
  maxa:       { weekly: "price_XX1", monthly: "price_XX2", quarterly: "price_XX3" },
  megamaxa:   { weekly: "price_XX4", monthly: "price_XX5", quarterly: "price_XX6" },
  sportka:    { weekly: "price_XX7", monthly: "price_XX8", quarterly: "price_XX9" },
  eurojackpot:{ weekly: "price_X10", monthly: "price_X11", quarterly: "price_X12" },
  extrarenta: { weekly: "price_X13", monthly: "price_X14", quarterly: "price_X15" },
  minirenta:  { weekly: "price_X16", monthly: "price_X17", quarterly: "price_X18" },
};

const loterie = (req.body?.lottery) || (new URL(req.url).searchParams.get("lottery")) || "maxa";
const plan    = (req.body?.plan)    || (new URL(req.url).searchParams.get("plan"))    || "monthly";
const cena = (CENY[loterie] || CENY.maxa)[plan] || CENY.maxa.monthly;

const session = await stripe.checkout.sessions.create({
  mode: "subscription",
  line_items: [{ price: cena, quantity: 1 }],
  success_url: "https://historie-loterie.cz/?payment=success",
  cancel_url:  "https://historie-loterie.cz/",
  metadata: { user_id: user.id, lottery: loterie, plan: plan },   // ← klíčové
  subscription_data: { metadata: { user_id: user.id, lottery: loterie, plan: plan } },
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
