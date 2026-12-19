"""Statický frontend servírovaný stejným procesem jako API.

Tentýž proces uvicornu obsluhuje `/api/*` i statický frontend (`frontend/public`, v obrazu
zkopírovaný do APP_STATIC_DIR). Bezpečnostní hlavičky a limity velikosti požadavků, které dřív
řešil nginx, nastavuje app.ochrana.
"""
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

log = logging.getLogger(__name__)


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
