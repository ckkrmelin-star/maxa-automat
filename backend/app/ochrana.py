"""Ochrana na úrovni ASGI: hlavička Host, CSRF, limit velikosti těla a bezpečnostní hlavičky odpovědí.

Čistý ASGI middleware (ne BaseHTTPMiddleware): rozhoduje podle surové cesty `scope["path"]`,
ne podle `request.url`, který se skládá i z hlavičky Host (`Host: x/y?` by jinak cestu změnil).

Limit těla se počítá ze skutečně přečtených bajtů (RequestBodyLimitMiddleware ze Starlette), takže
platí i pro `Transfer-Encoding: chunked` a požadavky bez Content-Length. Třídy cest:
  import tahů správcem          APP_UPLOAD_MAX_BYTES + režie multipartu
  ostatní /api/*                1 MB (JSON těla, webhook Stripe)
  vše ostatní (statické soubory) žádné tělo
"""
import re

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.body_limit import RequestBodyLimitMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

API_BODY_LIMIT = 1024 * 1024
MULTIPART_OVERHEAD = 1024 * 1024  # hranice formuláře a pole kolem nahrávaného souboru
CESTA_IMPORTU = re.compile(r"^/api/admin/games/[^/]+/import$")

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
CSRF_EXEMPT = frozenset({"/api/billing/webhook"})  # Stripe posílá podepsané tělo bez cookie
# Sondy kubeletu posílají Host s IP podu, proto se u nich hostitel nekontroluje.
SONDY = frozenset({"/api/health", "/api/ready", "/healthz"})

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    # preload záměrně ne: zápis do seznamů prohlížečů se špatně vrací zpět
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}
# Statické soubory nemají v názvu hash obsahu, takže je prohlížeč musí pokaždé znovu ověřit
# (díky ETag / Last-Modified je to levná odpověď 304). Service worker je ukládá jen pro offline režim.
STATIC_CACHE_CONTROL = "no-cache"


def limit_tela(path: str, upload_max_bytes: int) -> int:
    """Největší povolená velikost těla požadavku na cestu `path` v bajtech."""
    if CESTA_IMPORTU.match(path):
        return upload_max_bytes + MULTIPART_OVERHEAD
    if path.startswith("/api/"):
        return API_BODY_LIMIT
    return 0


def zprava_o_limitu(limit: int) -> str:
    """Česká chybová zpráva pro odpověď 413."""
    if limit < 1024 * 1024:
        return "Tento požadavek nesmí mít tělo."
    return f"Požadavek je větší než {limit // (1024 * 1024)} MB."


HOST_RE = re.compile(r"(?P<jmeno>[a-z0-9.\-]+|\[[0-9a-f:.]+\])(?::[0-9]{1,5})?")


def _hostitel(headers: Headers) -> str:
    """Hostitel z hlavičky Host bez portu, malými písmeny ('' pro neplatnou hodnotu, např. `x/y?`)."""
    shoda = HOST_RE.fullmatch(headers.get("host", "").strip().lower())
    return shoda["jmeno"].strip("[]") if shoda else ""


class OchranaPozadavku:
    """Kontrola hostitele a CSRF, limit těla a hlavičky odpovědí pro každý HTTP požadavek."""

    def __init__(self, app: ASGIApp, upload_max_bytes: int, povolene_hosty: frozenset[str] | None) -> None:
        self.app = app
        self.upload_max_bytes = upload_max_bytes
        self.povolene_hosty = povolene_hosty  # None = hostitel se nekontroluje (vývoj)
        self._s_limitem: dict[int, ASGIApp] = {}

    def _aplikace_s_limitem(self, limit: int) -> ASGIApp:
        if limit not in self._s_limitem:
            self._s_limitem[limit] = RequestBodyLimitMiddleware(self.app, max_body_size=limit)
        return self._s_limitem[limit]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        headers = Headers(scope=scope)
        send = self._pridej_hlavicky(path, send)
        chyba = self._zamitnuti(scope["method"], path, headers)
        if chyba is not None:
            await chyba(scope, receive, send)
            return
        limit = limit_tela(path, self.upload_max_bytes)
        try:
            delka = int(headers.get("content-length") or 0)
        except ValueError:
            await JSONResponse({"detail": "Neplatná hlavička Content-Length."}, status_code=400)(scope, receive, send)
            return
        if delka > limit:  # přesná česká odpověď ještě před čtením těla
            await JSONResponse({"detail": zprava_o_limitu(limit)}, status_code=413)(scope, receive, send)
            return
        await self._aplikace_s_limitem(limit)(scope, receive, send)

    def _zamitnuti(self, method: str, path: str, headers: Headers) -> JSONResponse | None:
        """Odpověď pro zamítnutý požadavek (cizí hostitel, chybějící hlavička CSRF), jinak None."""
        if (self.povolene_hosty is not None and path not in SONDY
                and _hostitel(headers) not in self.povolene_hosty):
            return JSONResponse({"detail": "Neplatná hlavička Host."}, status_code=400)
        # Vlastní hlavičku nejde poslat z cizího webu bez CORS preflightu, který tohle API nikdy
        # nepovolí — vyžadovat ji proto blokuje CSRF útoky na relaci v cookie.
        if (method in UNSAFE_METHODS and path.startswith("/api/") and path not in CSRF_EXEMPT
                and headers.get("x-requested-with") != "fetch"):
            return JSONResponse({"detail": "Chybí hlavička X-Requested-With."}, status_code=403)
        return None

    @staticmethod
    def _pridej_hlavicky(path: str, send: Send) -> Send:
        """Obalí `send` tak, aby odpověď dostala bezpečnostní hlavičky (statické soubory i Cache-Control)."""
        async def odesli(message: Message) -> None:
            if message["type"] == "http.response.start":
                hlavicky = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    hlavicky.setdefault(name, value)
                if not path.startswith("/api/"):
                    hlavicky.setdefault("Cache-Control", STATIC_CACHE_CONTROL)
            await send(message)

        return odesli


async def odpoved_413(request, exc: HTTPException) -> JSONResponse:
    """Obsluha 413 z počítadla Starlette (anglické „Content Too Large“) s českou zprávou."""
    detail, path = exc.detail, request.scope["path"]
    if detail == "Content Too Large":
        detail = "Nahrávaný soubor je příliš velký." if CESTA_IMPORTU.match(path) else zprava_o_limitu(
            limit_tela(path, 0))
    return JSONResponse({"detail": detail}, status_code=413)
