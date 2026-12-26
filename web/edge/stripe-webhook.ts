// ============================================================================
//  SUPABASE EDGE FUNCTION: stripe-webhook
//  Nahradit stávající webhook (Dashboard → Edge Functions → stripe-webhook)
//
//  Požadované secrets:
//    STRIPE_SECRET_KEY       = sk_test_...
//    STRIPE_WEBHOOK_SECRET   = whsec_... (z Stripe: Developers → Webhooks)
//
//  Registrace endpointu v Stripe (Developers → Webhooks → Add endpoint):
//    URL:      https://<tvuj-projekt>.supabase.co/functions/v1/stripe-webhook
//    Eventy:   checkout.session.completed, customer.subscription.updated,
//              customer.subscription.deleted, invoice.payment_failed
// ============================================================================

import Stripe from "npm:stripe@14.21.0";
import { createClient } from "npm:@supabase/supabase-js@2";

const stripe = new Stripe(Deno.env.get("STRIPE_SECRET_KEY") ?? "", {
  apiVersion: "2024-12-18.acacia" as any,
});

const supa = createClient(
  Deno.env.get("SUPABASE_URL")!,
  Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
);

// web používá "maxa"; Stripe metadata mohou obsahovat "maxa_2x"
function webLoterie(loterie: string | undefined): string {
  if (!loterie) return "maxa";
  return loterie === "maxa_2x" ? "maxa" : loterie;
}

Deno.serve(async (req) => {
  const signature = req.headers.get("stripe-signature");
  if (!signature) return new Response("Chybí podpis.", { status: 400 });

  let event: Stripe.Event;
  try {
    const payload = await req.text();
    event = await stripe.webhooks.constructEventAsync(
      payload,
      signature,
      Deno.env.get("STRIPE_WEBHOOK_SECRET") ?? "",
    );
  } catch (e) {
    return new Response(`Neplatný podpis: ${e.message}`, { status: 400 });
  }

  try {
    switch (event.type) {
      // -------------------------------------------------------------------
      //  DOKONČENÝ CHECKOUT (měsíční / čtvrtletní / týdenní)
      // -------------------------------------------------------------------
      case "checkout.session.completed": {
        const session = event.data.object as Stripe.Checkout.Session;
        const meta = (session.metadata ?? {}) as Record<string, string>;
        const userId = meta.user_id ?? session.client_reference_id ?? "";
        const loterieWeb = webLoterie(meta.web_lottery ?? meta.lottery);
        const plan = meta.plan ?? "monthly";
        if (!userId) break;

        let validUntil: Date | null = null;
        let stripeSubscriptionId: string | null = null;
        let stripeCustomerId: string | null = null;

        if (session.mode === "subscription" && typeof session.subscription === "string") {
          // předplatné – vezmeme konec aktuálního období
          // (novější Stripe API posílá period na items/faktuře, ne na subscription)
          const sub = await stripe.subscriptions.retrieve(session.subscription);
          stripeSubscriptionId = sub.id;
          stripeCustomerId = typeof sub.customer === "string" ? sub.customer : null;
          let periodEnd: number | null = (sub as any).current_period_end ?? null;
          if (!periodEnd && (sub as any).items?.data?.length) {
            periodEnd = (sub as any).items.data[0].current_period_end ?? null;
          }
          if (!periodEnd) {
            const invs = await stripe.invoices.list({ subscription: sub.id, limit: 1 });
            const inv: any = invs.data[0];
            periodEnd = inv?.period_end ?? inv?.lines?.data?.[0]?.period?.end ?? null;
          }
          validUntil = periodEnd ? new Date(periodEnd * 1000) : null;
        } else {
          // týdenní one-time → přístup na 7 dní
          stripeCustomerId = typeof session.customer === "string" ? session.customer : null;
          validUntil = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000);
        }

        const { error } = await supa.from("subscriptions").upsert({
          user_id: userId,
          lottery_id: loterieWeb,
          status: "active",
          valid_until: validUntil ? validUntil.toISOString() : null,
          stripe_customer_id: stripeCustomerId,
          stripe_subscription_id: stripeSubscriptionId,
        }, { onConflict: "user_id,lottery_id" });

        if (error) console.error("Upsert selhal:", error.message);
        else console.log(`✔ ${loterieWeb} (${plan}) aktivováno pro user ${userId} do ${validUntil?.toISOString()}`);
        break;
      }

      // -------------------------------------------------------------------
      //  ZMĚNA / ZRUŠENÍ PŘEDPLATNÉHO (měsíční, čtvrtletní)
      // -------------------------------------------------------------------
      case "customer.subscription.updated":
      case "customer.subscription.deleted": {
        const sub = event.data.object as Stripe.Subscription;
        const meta = (sub.metadata ?? {}) as Record<string, string>;
        const userId = meta.user_id ?? "";
        const loterieWeb = webLoterie(meta.web_lottery ?? meta.lottery);
        if (!userId) break;

        const aktivni = sub.status === "active" || sub.status === "trialing";
        let periodEnd: number | null = (sub as any).current_period_end ?? null;
        if (!periodEnd && (sub as any).items?.data?.length) {
          periodEnd = (sub as any).items.data[0].current_period_end ?? null;
        }
        if (!periodEnd) {
          try {
            const invs = await stripe.invoices.list({ subscription: sub.id, limit: 1 });
            const inv: any = invs.data[0];
            periodEnd = inv?.period_end ?? inv?.lines?.data?.[0]?.period?.end ?? null;
          } catch { /* fallback níže */ }
        }
        if (!periodEnd) {
          const mesicu = (sub as any).items?.data?.[0]?.price?.recurring?.interval_count ?? 1;
          periodEnd = (sub as any).created + mesicu * 31 * 24 * 3600;
        }
        await supa.from("subscriptions").upsert({
          user_id: userId,
          lottery_id: loterieWeb,
          status: aktivni ? "active" : sub.status,
          valid_until: periodEnd ? new Date(periodEnd * 1000).toISOString() : null,
          stripe_customer_id: typeof sub.customer === "string" ? sub.customer : null,
          stripe_subscription_id: sub.id,
        }, { onConflict: "user_id,lottery_id" });
        console.log(`✔ subscription ${sub.status}: ${loterieWeb} / user ${userId}`);
        break;
      }

      // -------------------------------------------------------------------
      //  NEÚSPĚŠNÁ PLATBA → pozastavit
      // -------------------------------------------------------------------
      case "invoice.payment_failed": {
        const invoice = event.data.object as Stripe.Invoice;
        const parentId = typeof invoice.subscription === "string" ? invoice.subscription : null;
        if (!parentId) break;
        const sub = await stripe.subscriptions.retrieve(parentId);
        const meta = (sub.metadata ?? {}) as Record<string, string>;
        const userId = meta.user_id ?? "";
        const loterieWeb = webLoterie(meta.web_lottery ?? meta.lottery);
        if (!userId) break;
        await supa.from("subscriptions").update({ status: "past_due" })
          .eq("user_id", userId).eq("lottery_id", loterieWeb);
        break;
      }
    }
  } catch (e) {
    console.error("Webhook error:", e.message);
    return new Response("OK (zpracováno s chybou)", { status: 200 });
  }

  return new Response(JSON.stringify({ received: true }), {
    headers: { "Content-Type": "application/json" },
  });
});
