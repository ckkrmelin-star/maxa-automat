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
//  MAPA CEN (Stripe TEST) — loterie × plán → Price ID
//  Aktualizováno 28.12.2026 (nové ceník: týden one-off / měsíc / kvartál)
// ---------------------------------------------------------------------------
const CENY: Record<string, Record<string, string>> = {
  maxa: {
    weekly:    "price_1UrZlJJxx0MRPlfjRaHb3leD", // 89 Kč, one-time (7 dní)
    monthly:   "price_1UrZlKJxx0MRPlfjyGoVA8jB", // 319 Kč / měsíc
    quarterly: "price_1UrZlLJxx0MRPlfjeEy9DKZ8", // 789 Kč / 3 měsíce
  },
  megamaxa: {
    weekly:    "price_1UrZlQJxx0MRPlfjpoFgDRPJ", // 69 Kč, one-time
    monthly:   "price_1UrZlRJxx0MRPlfjXBNUFb7x", // 249 Kč / měsíc
    quarterly: "price_1UrZlSJxx0MRPlfjnzQBm7AK", // 629 Kč / 3 měsíce
  },
  sportka: {
    weekly:    "price_1UrZlXJxx0MRPlfjMBJbAWn2", // 79 Kč, one-time
    monthly:   "price_1UrZlYJxx0MRPlfjFesYRPaB", // 289 Kč / měsíc
    quarterly: "price_1UrZlZJxx0MRPlfjBRTctuVA", // 729 Kč / 3 měsíce
  },
  eurojackpot: {
    weekly:    "price_1UrZlfJxx0MRPlfj8qNxtX1G", // 59 Kč, one-time
    monthly:   "price_1UrZlgJxx0MRPlfjUa114VOx", // 219 Kč / měsíc
    quarterly: "price_1UrZlhJxx0MRPlfjO8sfc5pz", // 569 Kč / 3 měsíce
  },
  extrarenta: {
    weekly:    "price_1UrZluJxx0MRPlfjqqBWjxl5", // 69 Kč, one-time
    monthly:   "price_1UrZlvJxx0MRPlfj3NRhXOei", // 249 Kč / měsíc
    quarterly: "price_1UrZlwJxx0MRPlfjjHHwGUn3", // 629 Kč / 3 měsíce
  },
  minirenta: {
    weekly:    "price_1UrZm1Jxx0MRPlfjUeWMd8im", // 59 Kč, one-time
    monthly:   "price_1UrZm2Jxx0MRPlfjhqy6Fa30", // 219 Kč / měsíc
    quarterly: "price_1UrZm3Jxx0MRPlfjAWIHXj09", // 569 Kč / 3 měsíce
  },
  "20mega": {
    weekly:    "price_1UrZlmJxx0MRPlfjWOIZegt7", // 79 Kč, one-time (7 dní)
    monthly:   "price_1UrZlnJxx0MRPlfjh1ZusfPx", // 289 Kč / měsíc
    quarterly: "price_1UrZloJxx0MRPlfjyxSLRj4C", // 729 Kč / 3 měsíce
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
