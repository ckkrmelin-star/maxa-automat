// ============================================================================
//  SUPABASE EDGE FUNCTION: create-stripe-checkout
//  Nahradit stávající funkci (Dashboard → Edge Functions → create-stripe-checkout)
//
//  Požadované secrets (Edge Functions → Secrets):
//    STRIPE_SECRET_KEY      = sk_test_... (test režim)
//    SITE_URL               = https://maxa-automat.predikce.workers.dev
//    (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY jsou k dispozici automaticky
//     jako SUPABASE_URL a SUPABASE_SERVICE_ROLE_KEY)
// ============================================================================

import Stripe from "npm:stripe@14.21.0";
import { createClient } from "npm:@supabase/supabase-js@2";

const stripe = new Stripe(Deno.env.get("STRIPE_SECRET_KEY") ?? "", {
  apiVersion: "2024-12-18.acacia" as any,
});

const SITE_URL = Deno.env.get("SITE_URL") ?? "https://maxa-automat.predikce.workers.dev";

// ---------------------------------------------------------------------------
//  MAPA CEN (Stripe LIVE) — loterie × plán → Price ID
//  Vytvořeno 28.12.2026 přechodem na live provoz (rk_live klíč)
// ---------------------------------------------------------------------------
const CENY: Record<string, Record<string, string>> = {
  "maxa": {
    weekly:    "price_1Urg0UF6A6JjZdQU2LIZCV9f", // 89 Kč, one-time (7 dní)
    monthly:   "price_1Urg0VF6A6JjZdQUhlXmNoDO", // 319 Kč / měsíc
    quarterly: "price_1Urg0WF6A6JjZdQUej0rri1Q", // 789 Kč / 3 měsíce
  },
  "megamaxa": {
    weekly:    "price_1Urg0YF6A6JjZdQUV883J7an", // 69 Kč, one-time (7 dní)
    monthly:   "price_1Urg0ZF6A6JjZdQUXRcQZT0Q", // 249 Kč / měsíc
    quarterly: "price_1Urg0aF6A6JjZdQUg4XnMPoT", // 629 Kč / 3 měsíce
  },
  "sportka": {
    weekly:    "price_1Urg0cF6A6JjZdQU107Akal5", // 79 Kč, one-time (7 dní)
    monthly:   "price_1Urg0dF6A6JjZdQUTkCjCqgT", // 289 Kč / měsíc
    quarterly: "price_1Urg0eF6A6JjZdQUFmmXJpzs", // 729 Kč / 3 měsíce
  },
  "eurojackpot": {
    weekly:    "price_1Urg0fF6A6JjZdQUNisKxREn", // 59 Kč, one-time (7 dní)
    monthly:   "price_1Urg0gF6A6JjZdQUeKoZtaRd", // 219 Kč / měsíc
    quarterly: "price_1Urg0hF6A6JjZdQUU0xhapKt", // 569 Kč / 3 měsíce
  },
  "20mega": {
    weekly:    "price_1Urg0jF6A6JjZdQUiHOB2Bye", // 79 Kč, one-time (7 dní)
    monthly:   "price_1Urg0kF6A6JjZdQU6ij697Ln", // 289 Kč / měsíc
    quarterly: "price_1Urg0lF6A6JjZdQUh2frr5Ew", // 729 Kč / 3 měsíce
  },
  "extrarenta": {
    weekly:    "price_1Urg0nF6A6JjZdQUktomq75E", // 69 Kč, one-time (7 dní)
    monthly:   "price_1Urg0oF6A6JjZdQUyD6n2UC9", // 249 Kč / měsíc
    quarterly: "price_1Urg0pF6A6JjZdQUFXobbmBh", // 629 Kč / 3 měsíce
  },
  "minirenta": {
    weekly:    "price_1Urg0qF6A6JjZdQUoEwTJMcu", // 59 Kč, one-time (7 dní)
    monthly:   "price_1Urg0rF6A6JjZdQUu10DarZI", // 219 Kč / měsíc
    quarterly: "price_1Urg0sF6A6JjZdQUizxbp9ow", // 569 Kč / 3 měsíce
  },
};

// web používá "maxa", Stripe metadata dle zadání "maxa_2x"
const WEB_LOTERIE: Record<string, string> = {
  maxa_2x: "maxa", megamaxa: "megamaxa", sportka: "sportka",
  eurojackpot: "eurojackpot", extrarenta: "extrarenta", minirenta: "minirenta",
  "20mega": "20mega",
};

const PLAN_NAZVY: Record<string, string> = {
  weekly: "týdenní", monthly: "měsíční", quarterly: "čtvrtletní",
};

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
};

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });

  try {
    // --- ověření přihlášeného uživatele (JWT) ---
    const authHeader = req.headers.get("Authorization") ?? "";
    const token = authHeader.replace("Bearer ", "");
    if (!token) throw new Error("Chybí přihlášení.");

    const supa = createClient(
      Deno.env.get("SUPABASE_URL")!,
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
    );
    const { data: userData, error: userErr } = await supa.auth.getUser(token);
    if (userErr || !userData?.user) throw new Error("Neplatné přihlášení.");
    const user = userData.user;

    // --- parametry loterie a plánu ---
    const url = new URL(req.url);
    let body: any = {};
    try { body = await req.json(); } catch { /* prázdné tělo je OK */ }

    const loterieRaw = (body.lottery ?? url.searchParams.get("lottery") ?? "maxa").toString();
    const plan = (body.plan ?? url.searchParams.get("plan") ?? "monthly").toString();

    // loterie může přijít jako "maxa" (web) i "maxa_2x" (Stripe metadata)
    const loterieStripe = CENY[loterieRaw] ? loterieRaw : WEB_LOTERIE[loterieRaw];
    const loterieWeb = WEB_LOTERIE[loterieRaw] ?? loterieRaw;
    if (!loterieStripe || !CENY[loterieStripe]) throw new Error(`Neznámá loterie: ${loterieRaw}`);

    const cenaId = CENY[loterieStripe][plan];
    if (!cenaId) throw new Error(`Neznámý plán: ${plan} (weekly | monthly | quarterly)`);

    // --- vytvoření checkout session ---
    // weekly = one-time (zkušební vstup na 7 dní) → mode "payment"
    // monthly/quarterly = předplatné → mode "subscription"
    const jednorazove = plan === "weekly";

    const session = await stripe.checkout.sessions.create({
      mode: jednorazove ? "payment" : "subscription",
      line_items: [{ price: cenaId, quantity: 1 }],
      customer_email: user.email ?? undefined,
      client_reference_id: user.id,
      success_url: `${SITE_URL}/?payment=success&loterie=${loterieWeb}`,
      cancel_url: `${SITE_URL}/`,
      metadata: {
        user_id: user.id,
        lottery: loterieStripe,          // např. "maxa_2x" (dle zadání)
        web_lottery: loterieWeb,         // např. "maxa" (používá web/Supabase)
        plan: plan,
      },
      ...(jednorazove ? {} : {
        subscription_data: {
          metadata: {
            user_id: user.id,
            lottery: loterieStripe,
            web_lottery: loterieWeb,
            plan: plan,
          },
        },
      }),
    });

    return new Response(JSON.stringify({ url: session.url }), {
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  } catch (e) {
    return new Response(JSON.stringify({ error: e.message }), {
      status: 400,
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  }
});
