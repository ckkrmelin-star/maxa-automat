"""Statický frontend servírovaný procesem API a hlavičky, které dřív přidával nginx."""
from app.ochrana import CSP


def test_index_se_serviruje_s_bezpecnostnimi_hlavickami(klient):
    resp = klient.get("/")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "<html" in resp.text.lower()
    assert resp.headers["content-security-policy"] == CSP
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert resp.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
    assert resp.headers["cross-origin-opener-policy"] == "same-origin"
    assert resp.headers["cache-control"] == "no-cache"


def test_staticke_css_a_stranky(klient):
    resp = klient.get("/css/base.css")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/css")
    assert resp.headers["cache-control"] == "no-cache"
    assert "etag" in resp.headers
    assert klient.get("/css/base.css", headers={"If-None-Match": resp.headers["etag"]}).status_code == 304
    for page in ("/admin.html", "/metodika.html", "/sw.js", "/manifest.json"):
        assert klient.get(page).status_code == 200, page
    assert klient.get("/nope.html").status_code == 404


def test_staticke_soubory_gzip(klient):
    resp = klient.get("/css/base.css", headers={"Accept-Encoding": "gzip"})
    assert resp.headers.get("content-encoding") == "gzip"


def test_neznama_cesta_api_vraci_json_404(klient):
    for method in ("get", "post", "delete"):
        resp = getattr(klient, method)("/api/does-not-exist")
        assert resp.status_code == 404
        assert resp.headers["content-type"] == "application/json"
        assert resp.json() == {"detail": "Nenalezeno."}


def test_api_si_drzi_vlastni_hlavicky_cache(klient):
    assert klient.get("/api/health").headers.get("cache-control") is None
    assert klient.get("/api/health").headers["content-security-policy"] == CSP


def test_zdravi_k8s(klient):
    resp = klient.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_prilis_velke_telo_odmitnuto_pred_ctenim(klient):
    resp = klient.post("/api/auth/login", content=b"x" * (1024 * 1024 + 1),
                       headers={"Content-Type": "application/json"})
    assert resp.status_code == 413
    resp = klient.post("/api/admin/games/maxa/import", content=b"x",
                       headers={"Content-Length": str(100 * 1024 * 1024), "Content-Type": "text/plain"})
    assert resp.status_code == 413


def test_male_odpovedi_se_negzipuji(klient):
    resp = klient.get("/api/health", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in resp.headers
