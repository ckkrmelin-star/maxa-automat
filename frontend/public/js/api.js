// Tenká obálka nad fetch pro API na stejném původu. Relace žije v HttpOnly cookie
// a každý nebezpečný požadavek nese X-Requested-With, které API vyžaduje kvůli ochraně proti CSRF.

/** Chyba vrácená API (nebo selhání spojení) s HTTP stavem. */
export class ChybaApi extends Error {
  constructor(status, detail) {
    super(detail || `Chyba HTTP ${status}`);
    this.status = status;
  }
}

/** Vytáhne čitelný text chyby z odpovědi API. */
function textChyby(body) {
  if (!body || !body.detail) return null;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail)) return "Zkontrolujte zadané údaje.";
  return null;
}

/** Zavolá API a vrátí rozparsovaný JSON; při chybě vyhodí ChybaApi. */
export async function volejApi(method, path, body) {
  const headers = { Accept: "application/json" };
  const init = { method, headers, credentials: "same-origin" };
  if (method !== "GET") headers["X-Requested-With"] = "fetch";
  if (body instanceof FormData) {
    init.body = body; // multipart nahrávání: Content-Type i s hranicí nastaví prohlížeč
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (_) {
    throw new ChybaApi(0, "Spojení se serverem selhalo.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ChybaApi(res.status, textChyby(data));
  return data;
}

/** GET požadavek. */
export const nacti = (path) => volejApi("GET", path);
/** POST požadavek s JSON tělem. */
export const odesli = (path, body = {}) => volejApi("POST", path, body);
/** DELETE požadavek s JSON tělem. */
export const smaz = (path, body = {}) => volejApi("DELETE", path, body);
/** POST požadavek s multipart formulářem (nahrání souboru). */
export const nahraj = (path, formData) => volejApi("POST", path, formData);
