"""Statický frontend a HTTP hlavičky společné pro API i statické soubory.

Tentýž proces uvicornu obsluhuje `/api/*` i statický frontend (`frontend/public`, v obrazu
zkopírovaný do APP_STATIC_DIR), proto se bezpečnostní hlavičky a limity velikosti požadavků,
které dřív řešil nginx, nastavují tady.
"""
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

log = logging.getLogger(__name__)

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000",
}
# Statické soubory nemají v názvu hash obsahu, takže je prohlížeč musí pokaždé znovu ověřit
# (díky ETag / Last-Modified je to levná odpověď 304). Service worker je ukládá jen pro offline režim.
STATIC_CACHE_CONTROL = "no-cache"
API_BODY_LIMIT = 1024 * 1024  # ostatní požadavky na API (JSON těla, webhook Stripe)
MULTIPART_OVERHEAD = 1024 * 1024  # hranice formuláře a pole kolem nahrávaného souboru


def prilis_velke_telo(request: Request, upload_max_bytes: int) -> JSONResponse | None:
    """Odmítne příliš velký požadavek na /api podle Content-Length ještě před čtením těla."""
    path = request.url.path
    if not path.startswith("/api/"):
        return None
    try:
        length = int(request.headers.get("content-length") or 0)
    except ValueError:
        return JSONResponse({"detail": "Neplatná hlavička Content-Length."}, status_code=400)
    limit = upload_max_bytes + MULTIPART_OVERHEAD if path.startswith("/api/admin/") else API_BODY_LIMIT
    if length > limit:
        return JSONResponse({"detail": f"Požadavek je větší než {limit // (1024 * 1024)} MB."},
                            status_code=413)
    return None


def nastav_hlavicky(request: Request, response) -> None:
    """Doplní bezpečnostní hlavičky; statickým souborům navíc Cache-Control."""
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", STATIC_CACHE_CONTROL)


def pripoj_frontend(app: FastAPI, static_dir: str) -> None:
    """Zaregistruje /healthz, JSON 404 pro neznámé cesty pod /api a statické soubory na `/`.

    Volat až po všech API routerech: připojení na `/` zachytí vše, co zbylo.
    """
    @app.get("/healthz", include_in_schema=False)
    def zdravi_k8s() -> dict:
        """Kontrola živosti pro Kubernetes."""
        return {"status": "ok"}

    @app.api_route("/api/{rest:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
                   include_in_schema=False)
    def api_nenalezeno(rest: str) -> JSONResponse:
        return JSONResponse({"detail": "Nenalezeno."}, status_code=404)

    path = Path(static_dir)
    if not (path / "index.html").is_file():
        log.warning("adresář statických souborů %s nemá index.html; běží jen API", path)
        return
    # html=True: `/` (i každý adresář) vrací svůj index.html. Frontend nemá klientské cesty
    # (stav drží jen v #hash), takže záložní směrování SPA není potřeba.
    app.mount("/", StaticFiles(directory=path, html=True), name="frontend")
