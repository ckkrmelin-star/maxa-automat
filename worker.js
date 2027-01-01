// Hlavní Worker skript — SEO kanonizace URL:
//  1) http → https (301)
//  2) www.historie-loterie.cz → historie-loterie.cz (301)
//  3) *.workers.dev (duplicitní hostitel) → historie-loterie.cz (301)
//  4) /stranka.html → /stranka a /stranka/ → /stranka (301),
//     aby Cloudflare Assets nevracel dočasné 307.
// Vše ostatní obsluhuje statický assets binding (pretty URLs, 404 handling).
// run_worker_first: true — worker vidí KAŽDÝ požadavek (jinak by assets
// obsloužily http/www/... varianty dřív, než by redirect proběhl).

const PRIMARY_HOST = "historie-loterie.cz";

export default {
  async fetch(request, env) {
    try {
      const url = new URL(request.url);
      const host = url.hostname.toLowerCase();

      // 1) Kanonické schéma a hostitel.
      const needsHostRedirect =
        url.protocol !== "https:" ||
        host === `www.${PRIMARY_HOST}` ||
        host.endsWith(".workers.dev");

      if (needsHostRedirect) {
        const target = new URL(url.toString());
        target.protocol = "https:";
        target.hostname = PRIMARY_HOST;
        target.port = "";
        return Response.redirect(target.toString(), 301);
      }

      // 2) Kanonická cesta: bez .html přípony a bez koncového lomítka.
      //    Kořen "/" se zachovává; query string zůstává nedotčen.
      if (request.method === "GET" || request.method === "HEAD") {
        let canonicalPath = null;

        if (/\.html$/i.test(url.pathname)) {
          const bezPripony = url.pathname.replace(/\.html$/i, "");
          canonicalPath = bezPripony === "/index" ? "/" : bezPripony;
        } else if (url.pathname.length > 1 && url.pathname.endsWith("/")) {
          canonicalPath = url.pathname.replace(/\/+$/, "");
        }

        if (canonicalPath !== null && canonicalPath !== url.pathname) {
          const target = new URL(url.toString());
          target.pathname = canonicalPath;
          return Response.redirect(target.toString(), 301);
        }
      }

      // 3) Blokace stažení zdrojových / citlivých souborů, které nesmí být veřejné.
      //    (Repo může být veřejné, ale web je nemá vydávat jako soubory.)
      const p = url.pathname.toLowerCase();
      const blokovano =
        p.endsWith(".py") ||
        p.endsWith(".sql") ||
        p.endsWith(".md") ||
        p.endsWith(".ts") ||
        p.endsWith(".toml") ||
        p.endsWith(".yml") ||
        p.endsWith(".yaml") ||
        p.endsWith(".env") ||
        p.startsWith("/stripe_price_mapa") ||
        p.includes("/.git") ||
        p.includes("/edge/");
      if (blokovano) {
        return new Response("Not Found", {
          status: 404,
          headers: { "Content-Type": "text/plain; charset=utf-8", "X-Robots-Tag": "noindex" },
        });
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
