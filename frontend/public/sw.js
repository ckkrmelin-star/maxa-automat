// Offline obálka: statické soubory se ukládají do mezipaměti, odpovědi API nikdy.
const CACHE = "shell-v7";
const SHELL = [
  "/", "/index.html", "/metodika.html", "/admin.html", "/css/admin.css", "/manifest.json", "/icon.svg",
  "/css/base.css", "/css/mobile.css", "/css/components.css", "/css/additions.css", "/css/doc.css",
  "/js/main.js", "/js/api.js", "/js/auth.js", "/js/billing.js", "/js/util.js",
  "/js/admin.js", "/js/admin-upload.js", "/js/admin-form.js", "/js/admin-table.js",
  "/js/render/common.js", "/js/render/free.js", "/js/render/pro.js", "/js/render/original.js",
  "/js/render/original2.js", "/js/render/tests.js", "/js/render/karty.js",
  "/generator.html", "/sady.html", "/css/generator.css", "/js/generator.js", "/js/generator-vysledek.js",
  "/js/generator-rozpis.js", "/js/sady.js",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  // Nejdřív síť, aby se nové nasazení projevilo hned; mezipaměť jen jako záloha bez připojení.
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res.ok) caches.open(CACHE).then((c) => c.put(event.request, res.clone()));
        return res;
      })
      .catch(() => caches.match(event.request)),
  );
});
