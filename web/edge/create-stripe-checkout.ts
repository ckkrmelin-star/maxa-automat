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
//  Vygenerováno 26.12.2026 skriptem web/stripe_produkty.py
// ---------------------------------------------------------------------------
const CENY: Record<string, Record<string, string>> = {
  maxa: {
    weekly:    "price_1UqofgJxx0MRPlfjlyurMGt6", // 78 Kč, one-time (7 dní)
    monthly:   "price_1UqofhJxx0MRPlfjVV9ZLpIF", // 270 Kč / měsíc
    quarterly: "price_1UqofiJxx0MRPlfjP8IAqlgb", // 690 Kč / 3 měsíce
  },
  megamaxa: {
    weekly:    "price_1UqofjJxx0MRPlfjJt6aHnXy", // 68 Kč, one-time
    monthly:   "price_1UqofkJJxx0MRPlfj02FRXurh", // 230 Kč / měsíc
    quarterly: "price_1UqoflJxx0MRPlfjCcySGLPb", // 590 Kč / 3 měsíce
  },
  sportka: {
    weekly:    "price_1UqofmJxx0MRPlfjGm8ok7ug", // 68 Kč, one-time
    monthly:   "price_1UqofnJxx0MRPlfjyuJF35W3", // 230 Kč / měsíc
    quarterly: "price_1UqofnJxx0MRPlfjAWlBv82m", // 590 Kč / 3 měsíce
  },
  eurojackpot: {
    weekly:    "price_1UqofpJxx0MRPlfjbUcUR8iB", // 58 Kč, one-time
    monthly:   "price_1UqofqJxx0MRPlfjQh8mkqrs", // 190 Kč / měsíc
    quarterly: "price_1UqofrJxx0MRPlfjHY88wlRe", // 490 Kč / 3 měsíce
  },
  extrarenta: {
    weekly:    "price_1UqoftJxx0MRPlfjJjaM2ScY", // 48 Kč, one-time
    monthly:   "price_1UqofuJxx0MRPlfje2BhKQxW", // 150 Kč / měsíc
    quarterly: "price_1UqofvJxx0MRPlfj978eiPEv", // 390 Kč / 3 měsíce
  },
  minirenta: {
    weekly:    "price_1UqofyJxx0MRPlfj5s5ay3Pb", // 48 Kč, one-time
    monthly:   "price_1UqofzJxx0MRPlfjhBSv1nwF", // 150 Kč / měsíc
    quarterly: "price_1Uqog0Jxx0MRPlfjItZeqNET", // 390 Kč / 3 měsíce
  },
  "20mega": {
    weekly:    "price_1UrK9XJxx0MRPlfjGtkWkzbd", // 79 Kč, one-time (7 dní)
    monthly:   "price_1UrK9YJxx0MRPlfjCemPdg6Z", // 270 Kč / měsíc
    quarterly: "price_1UrK9ZJxx0MRPlfj24yhgu3G", // 690 Kč / 3 měsíce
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
