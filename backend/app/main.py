"""Továrna aplikace FastAPI. Spuštění: uvicorn app.main:vytvor_aplikaci --factory --no-proxy-headers"""
import logging

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.api import admin, admin_ceny, admin_karty, auth, billing, games, generator
from app.config import nacti_nastaveni
from app.db import nacti_engine
from app.ochrana import OchranaPozadavku, odpoved_413
from app.web import pripoj_frontend


def vytvor_aplikaci() -> FastAPI:
    """Sestaví aplikaci: middleware, API routery a nakonec statický frontend."""
    settings = nacti_nastaveni()
    settings.over_pro_provoz()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    dev = settings.je_dev
    app = FastAPI(title="Loterie v číslech API", docs_url="/api/docs" if dev else None,
                  redoc_url=None, openapi_url="/api/openapi.json" if dev else None)
    app.add_exception_handler(413, odpoved_413)

    # Přidané později = vnější. Pořadí zvenku: proxy hlavičky (IP klienta pro omezovače) →
    # hostitel, CSRF, limit těla, hlavičky odpovědí → gzip → aplikace.
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(OchranaPozadavku, upload_max_bytes=settings.upload_max_bytes,
                       povolene_hosty=None if dev else settings.povolene_hosty)
    # X-Forwarded-For/-Proto jen od důvěryhodných proxy (uvicorn běží s --no-proxy-headers).
    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings.trusted_proxies)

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
    app.include_router(generator.router)
    pripoj_frontend(app, settings.static_dir)  # až nakonec: `/` zachytí vše, co nepobraly routery výše
    return app
