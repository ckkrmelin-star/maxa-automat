"""Static frontend and the HTTP headers shared by the API and the static files.

The same uvicorn process serves `/api/*` and the static frontend (`frontend/public`, copied to
APP_STATIC_DIR in the image), so the security headers and the request size limits that used to
live in nginx are applied here.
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
# Static files carry no content hash in their names, so the browser must revalidate every time
# (ETag / Last-Modified make that a cheap 304). The service worker caches only for offline use.
STATIC_CACHE_CONTROL = "no-cache"
API_BODY_LIMIT = 1024 * 1024  # non-upload API requests (JSON bodies, Stripe webhook)
MULTIPART_OVERHEAD = 1024 * 1024  # form boundaries and fields around the uploaded file


def body_too_large(request: Request, upload_max_bytes: int) -> JSONResponse | None:
    """Reject an oversized /api request from its Content-Length before the body is read."""
    path = request.url.path
    if not path.startswith("/api/"):
        return None
    try:
        length = int(request.headers.get("content-length") or 0)
    except ValueError:
        return JSONResponse({"detail": "Invalid Content-Length."}, status_code=400)
    limit = upload_max_bytes + MULTIPART_OVERHEAD if path.startswith("/api/admin/") else API_BODY_LIMIT
    if length > limit:
        return JSONResponse({"detail": f"Požadavek je větší než {limit // (1024 * 1024)} MB."},
                            status_code=413)
    return None


def apply_headers(request: Request, response) -> None:
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", STATIC_CACHE_CONTROL)


def mount_frontend(app: FastAPI, static_dir: str) -> None:
    """Register /healthz, the JSON 404 for unknown /api paths, and the static files at `/`.

    Must be called after every API router: the `/` mount matches everything that is left.
    """
    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict:
        return {"status": "ok"}

    @app.api_route("/api/{rest:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
                   include_in_schema=False)
    def api_not_found(rest: str) -> JSONResponse:
        return JSONResponse({"detail": "Not Found"}, status_code=404)

    path = Path(static_dir)
    if not (path / "index.html").is_file():
        log.warning("static dir %s has no index.html; serving the API only", path)
        return
    # html=True: `/` (and any directory) serves its index.html. The frontend has no client-side
    # path routes (only #hash state), so no SPA fallback is needed.
    app.mount("/", StaticFiles(directory=path, html=True), name="frontend")
