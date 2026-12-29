// Hlavní Worker skript — kanonizace URL (P1 SEO audit 29.12.2026):
//  1) http → https (301) — Google zatím indexoval http variantu homepage
//  2) www → non-www (301) — konsolidace kanonického hostitele
// Vše ostatní obsluhuje statický assets binding (pretty URLs, 404 handling).
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const kanonizovat =
      url.protocol !== "https:" ||
      url.hostname === "www.historie-loterie.cz";

    if (kanonizovat) {
      const nova = new URL(url.toString());
      nova.protocol = "https:";
      nova.hostname = "historie-loterie.cz";
      return Response.redirect(nova.toString(), 301);
    }

    return env.ASSETS.fetch(request);
  }
};
