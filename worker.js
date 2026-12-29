// Hlavní Worker skript — kanonizace URL (P1 SEO audit 29.12.2026):
//  1) http → https (301) — Google zatím indexoval http variantu homepage
//  2) www → non-www (301) — konsolidace kanonického hostitele
// Vše ostatní obsluhuje statický assets binding (pretty URLs, 404 handling).
// run_worker_first: true — worker vidí KAŽDÝ požadavek (jinak by assets
// obsloužily http/www varianty dřív, než by redirect proběhl).
export default {
  async fetch(request, env) {
    try {
      const url = new URL(request.url);

      const presmerovat =
        url.protocol !== "https:" ||
        url.hostname === "www.historie-loterie.cz";

      if (presmerovat) {
        const nova = new URL(url.toString());
        nova.protocol = "https:";
        nova.hostname = "historie-loterie.cz";
        return Response.redirect(nova.toString(), 301);
      }

      if (!env.ASSETS || typeof env.ASSETS.fetch !== "function") {
        return new Response(
          "ASSETS binding neni dostupny — viz wrangler.jsonc (binding: ASSETS)",
          { status: 500, headers: { "Content-Type": "text/plain; charset=utf-8" } }
        );
      }

      return env.ASSETS.fetch(request);
    } catch (chyba) {
      return new Response(
        "Worker vyjimka: " + (chyba && chyba.message ? chyba.message : String(chyba)),
        { status: 500, headers: { "Content-Type": "text/plain; charset=utf-8" } }
      );
    }
  }
};
