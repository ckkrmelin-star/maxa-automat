"""Továrna aplikace FastAPI. Spuštění: uvicorn app.main:vytvor_aplikaci --factory"""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import admin, admin_ceny, admin_karty, auth, billing, games
from app.config import nacti_nastaveni
from app.db import nacti_engine
from app.web import nastav_hlavicky, prilis_velke_telo, pripoj_frontend

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT = {"/api/billing/webhook"}


def vytvor_aplikaci() -> FastAPI:
    """Sestaví aplikaci: middleware, API routery a nakonec statický frontend."""
    settings = nacti_nastaveni()
    settings.over_pro_provoz()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    dev = settings.env == "dev"
    app = FastAPI(title="Loterie v číslech API", docs_url="/api/docs" if dev else None,
                  redoc_url=None, openapi_url="/api/openapi.json" if dev else None)

    # Přidáno první = nejvnitřnější, takže vidí skutečnou velikost těla (http middleware níže ho přeposílá).
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def csrf_a_hlavicky(request: Request, call_next):
        # Vlastní hlavičku nejde poslat z cizího webu bez CORS preflightu, který tohle API nikdy
        # nepovolí — vyžadovat ji proto blokuje CSRF útoky na relaci v cookie.
        if (request.method in UNSAFE_METHODS and request.url.path.startswith("/api/")
                and request.url.path not in CSRF_EXEMPT
                and request.headers.get("x-requested-with") != "fetch"):
            return JSONResponse({"detail": "Chybí hlavička X-Requested-With."}, status_code=403)
        response = prilis_velke_telo(request, settings.upload_max_bytes) or await call_next(request)
        nastav_hlavicky(request, response)
        return response

    @app.get("/api/health", tags=["ops"])
    def zdravi() -> dict:
        """Kontrola živosti procesu (bez databáze)."""
        return {"status": "ok"}

    @app.get("/api/ready", tags=["ops"])
    def pripravenost() -> JSONResponse:
        """Kontrola připravenosti: odpovídá 503, dokud není dostupná databáze."""
        try:
            with nacti_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001
            return JSONResponse({"status": "db-unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    app.include_router(games.router)
    app.include_router(auth.router)
    app.include_router(billing.router)
    app.include_router(admin.router)
    app.include_router(admin_ceny.router)
    app.include_router(admin_karty.router)
    pripoj_frontend(app, settings.static_dir)  # až nakonec: `/` zachytí vše, co nepobraly routery výše
    return app
