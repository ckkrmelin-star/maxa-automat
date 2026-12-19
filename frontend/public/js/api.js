// Thin wrapper around fetch for the same-origin API. The session lives in an HttpOnly cookie,
// and every unsafe request carries X-Requested-With, which the API requires against CSRF.

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `HTTP ${status}`);
    this.status = status;
  }
}

function detailText(body) {
  if (!body || !body.detail) return null;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail)) return "Zkontrolujte zadané údaje.";
  return null;
}

export async function api(method, path, body) {
  const headers = { Accept: "application/json" };
  const init = { method, headers, credentials: "same-origin" };
  if (method !== "GET") headers["X-Requested-With"] = "fetch";
  if (body instanceof FormData) {
    init.body = body; // multipart upload: the browser sets Content-Type with the boundary
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (_) {
    throw new ApiError(0, "Spojení se serverem selhalo.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, detailText(data));
  return data;
}

export const get = (path) => api("GET", path);
export const post = (path, body = {}) => api("POST", path, body);
export const del = (path, body = {}) => api("DELETE", path, body);
export const upload = (path, formData) => api("POST", path, formData);
