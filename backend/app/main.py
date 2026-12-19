"""FastAPI application factory. Run with: uvicorn app.main:create_app --factory"""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import admin, auth, billing, games
from app.config import get_settings
from app.db import get_engine
from app.web import apply_headers, body_too_large, mount_frontend

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT = {"/api/billing/webhook"}


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_for_runtime()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    dev = settings.env == "dev"
    app = FastAPI(title="Loterie v číslech API", docs_url="/api/docs" if dev else None,
                  redoc_url=None, openapi_url="/api/openapi.json" if dev else None)

    # Added first = innermost, so it sees the real body size (the http middleware below re-streams it).
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def csrf_and_headers(request: Request, call_next):
        # A custom header cannot be sent cross-site without a CORS preflight, which this API never
        # allows, so requiring it blocks CSRF against the cookie session.
        if (request.method in UNSAFE_METHODS and request.url.path.startswith("/api/")
                and request.url.path not in CSRF_EXEMPT
                and request.headers.get("x-requested-with") != "fetch"):
            return JSONResponse({"detail": "Missing X-Requested-With header."}, status_code=403)
        response = body_too_large(request, settings.upload_max_bytes) or await call_next(request)
        apply_headers(request, response)
        return response

    @app.get("/api/health", tags=["ops"])
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/ready", tags=["ops"])
    def ready() -> JSONResponse:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001
            return JSONResponse({"status": "db-unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    app.include_router(games.router)
    app.include_router(auth.router)
    app.include_router(billing.router)
    app.include_router(admin.router)
    mount_frontend(app, settings.static_dir)  # last: `/` catches everything not matched above
    return app
