"""The static frontend served by the API process, and the headers nginx used to add."""
from app.web import CSP


def test_index_served_with_security_headers(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "<html" in resp.text.lower()
    assert resp.headers["content-security-policy"] == CSP
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert resp.headers["strict-transport-security"] == "max-age=31536000"
    assert resp.headers["cache-control"] == "no-cache"


def test_static_css_and_pages(client):
    resp = client.get("/css/base.css")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/css")
    assert resp.headers["cache-control"] == "no-cache"
    assert "etag" in resp.headers
    assert client.get("/css/base.css", headers={"If-None-Match": resp.headers["etag"]}).status_code == 304
    for page in ("/admin.html", "/metodika.html", "/sw.js", "/manifest.json"):
        assert client.get(page).status_code == 200, page
    assert client.get("/nope.html").status_code == 404


def test_static_gzip(client):
    resp = client.get("/css/base.css", headers={"Accept-Encoding": "gzip"})
    assert resp.headers.get("content-encoding") == "gzip"


def test_unknown_api_path_is_json_404(client):
    for method in ("get", "post", "delete"):
        resp = getattr(client, method)("/api/does-not-exist")
        assert resp.status_code == 404
        assert resp.headers["content-type"] == "application/json"
        assert resp.json() == {"detail": "Not Found"}


def test_api_keeps_its_cache_headers(client):
    assert client.get("/api/health").headers.get("cache-control") is None
    assert client.get("/api/health").headers["content-security-policy"] == CSP


def test_healthz(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_oversized_body_rejected_before_reading(client):
    resp = client.post("/api/auth/login", content=b"x" * (1024 * 1024 + 1),
                       headers={"Content-Type": "application/json"})
    assert resp.status_code == 413
    resp = client.post("/api/admin/games/maxa/import", content=b"x",
                       headers={"Content-Length": str(100 * 1024 * 1024), "Content-Type": "text/plain"})
    assert resp.status_code == 413


def test_small_responses_not_gzipped(client):
    resp = client.get("/api/health", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in resp.headers
