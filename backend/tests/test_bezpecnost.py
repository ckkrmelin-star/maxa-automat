"""Bezpečnost HTTP vrstvy: limit těla (i chunked), multipart až po přihlášení, CSRF podle surové cesty,
kontrola hlavičky Host, důvěryhodné proxy a limity pokusů podle IP i podle e-mailu."""
import pytest
from sqlalchemy import func, select

from app.config import nacti_nastaveni
from app.db import ted_utc
from app.models import AuthToken, User

CREDS = {"email": "user@example.com", "password": "correct horse battery"}
ADMIN = {"email": "admin@example.com", "password": "correct horse battery"}
IMPORT = "/api/admin/games/eurojackpot/import"


def _chunky(celkem: int, kus: int = 256 * 1024):
    """Tělo jako generátor: httpx ho pošle s Transfer-Encoding: chunked (bez Content-Length)."""
    while celkem > 0:
        yield b"x" * min(kus, celkem)
        celkem -= kus


def _multipart_chunky(celkem: int):
    """Platný začátek formuláře s polem `file`, pak `celkem` bajtů obsahu (chunked)."""
    yield (b'--XYZ\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n'
           b"Content-Type: text/csv\r\n\r\n")
    yield from _chunky(celkem)


@pytest.fixture()
def spravce(monkeypatch, url_testovaci_db):
    monkeypatch.setenv("APP_ADMIN_EMAILS", ADMIN["email"])
    monkeypatch.setenv("APP_UPLOAD_MAX_BYTES", "1000")
    nacti_nastaveni.cache_clear()
    yield
    nacti_nastaveni.cache_clear()


def _prihlas_spravce(klient, relace_db):
    assert klient.post("/api/auth/register", json=ADMIN).status_code == 201
    user = relace_db.scalars(select(User).where(User.email == ADMIN["email"])).one()
    user.email_verified_at = ted_utc()
    relace_db.commit()


def test_chunked_telo_nad_limit_api_413(klient):
    resp = klient.post("/api/auth/login", content=_chunky(3 * 1024 * 1024),
                       headers={"Content-Type": "application/json"})
    assert resp.status_code == 413 and "1 MB" in resp.json()["detail"]
    assert "content-length" not in resp.request.headers


def test_json_spravce_ma_limit_1_mb_i_bez_prihlaseni(spravce, klient):
    resp = klient.put("/api/admin/prices", content=_chunky(2 * 1024 * 1024),
                      headers={"Content-Type": "application/json"})
    assert resp.status_code == 413


def test_staticke_soubory_bez_tela(klient):
    assert klient.post("/", content=b"x").status_code == 413
    assert klient.get("/").status_code == 200


def test_import_anonymne_401_pred_parsovanim_multipartu(spravce, klient):
    rozbite = {"Content-Type": "multipart/form-data; boundary=XYZ"}
    assert klient.post(IMPORT, content=b"garbage", headers=rozbite).status_code == 401
    assert klient.post(IMPORT, content=_chunky(512 * 1024), headers=rozbite).status_code == 401
    assert klient.post(IMPORT, files={"file": ("a.csv", b"x", "text/csv")}).status_code == 401


def test_import_spravce_limity_multipartu(spravce, klient, relace_db):  # spravce dřív: limit 1000 B
    _prihlas_spravce(klient, relace_db)
    rozbite = {"Content-Type": "multipart/form-data; boundary=XYZ"}
    assert klient.post(IMPORT, content=b"garbage", headers=rozbite).status_code in (400, 422)
    dva_soubory = [("file", ("a.csv", b"x", "text/csv")), ("file", ("b.csv", b"y", "text/csv"))]
    assert klient.post(IMPORT, files=dva_soubory).status_code == 400
    pole = {f"p{i}": "x" for i in range(5)}
    assert klient.post(IMPORT, files={"file": ("a.csv", b"x", "text/csv")}, data=pole).status_code == 400
    assert klient.post(IMPORT, data={"dry_run": "true"}).status_code in (400, 422)  # chybí soubor
    # Soubor nad APP_UPLOAD_MAX_BYTES (1000 B) i chunked tělo nad limit + režii
    assert klient.post(IMPORT, files={"file": ("a.csv", b"x" * 2000, "text/csv")}).status_code == 413
    resp = klient.post(IMPORT, content=_multipart_chunky(3 * 1024 * 1024), headers=rozbite)
    assert resp.status_code == 413 and resp.json()["detail"] == "Nahrávaný soubor je příliš velký."


def test_csrf_podle_surove_cesty_i_s_podvrzenym_host(klient):
    for host in ("localhost:8080/x?", "x/y?"):
        resp = klient.post("/api/auth/logout", headers={"Host": host, "X-Requested-With": ""})
        assert resp.status_code == 403, host


@pytest.fixture()
def produkce(monkeypatch, url_testovaci_db):
    """Produkční nastavení (kontrola hostitele zapnutá)."""
    for k, v in {"APP_ENV": "prod", "APP_SMTP_HOST": "smtp.invalid", "APP_COOKIE_SECURE": "true",
                 "APP_PUBLIC_BASE_URL": "https://loterie.example"}.items():
        monkeypatch.setenv(k, v)
    nacti_nastaveni.cache_clear()
    yield
    nacti_nastaveni.cache_clear()


def test_produkce_povoli_jen_vlastni_host_a_sondy(produkce):
    from fastapi.testclient import TestClient

    from app.main import vytvor_aplikaci

    c = TestClient(vytvor_aplikaci(), base_url="https://loterie.example")
    assert c.get("/api/games").status_code == 200
    assert c.get("/api/games", headers={"Host": "loterie.example:443"}).status_code == 200
    for host in ("evil.example", "loterie.example/x?", "10.42.1.5:8000"):
        assert c.get("/api/games", headers={"Host": host}).status_code == 400, host
    for sonda in ("/api/health", "/healthz", "/api/ready"):
        assert c.get(sonda, headers={"Host": "10.42.1.5:8000"}).status_code == 200, sonda


def test_produkce_bez_smtp_https_nebo_s_hvezdickou_nenastartuje(produkce, monkeypatch):
    from app.main import vytvor_aplikaci

    for k, v, chyba in (("APP_SMTP_HOST", "", "APP_SMTP_HOST"),
                        ("APP_PUBLIC_BASE_URL", "http://loterie.example", "https://"),
                        ("APP_TRUSTED_PROXIES", "*", "APP_TRUSTED_PROXIES"),
                        ("APP_STRIPE_SECRET_KEY", "sk_test_x", "APP_STRIPE_WEBHOOK_SECRET")):
        with monkeypatch.context() as m:
            m.setenv(k, v)
            nacti_nastaveni.cache_clear()
            with pytest.raises(RuntimeError, match=chyba):
                vytvor_aplikaci()
    nacti_nastaveni.cache_clear()


def _prihlaseni(klient, xff, password="wrong password!!"):
    return klient.post("/api/auth/login", json={**CREDS, "password": password},
                       headers={"X-Forwarded-For": xff}).status_code


def test_podvrzeny_x_forwarded_for_neobejde_limit(klient):
    kody = [_prihlaseni(klient, f"203.0.113.{i}") for i in range(12)]
    assert kody[:10] == [401] * 10 and kody[10:] == [429, 429]


def test_duveryhodna_proxy_a_limit_podle_mailu(monkeypatch, url_testovaci_db):
    from fastapi.testclient import TestClient

    from app.deps import OMEZOVACE
    from app.main import vytvor_aplikaci

    monkeypatch.setenv("APP_TRUSTED_PROXIES", "testclient")
    nacti_nastaveni.cache_clear()
    for o in OMEZOVACE:
        o.vynuluj()
    c = TestClient(vytvor_aplikaci(), headers={"X-Requested-With": "fetch"})
    assert c.post("/api/auth/register", json=CREDS, headers={"X-Forwarded-For": "198.51.100.1"}).status_code == 201
    # IP z hlavičky proxy se respektuje, ale neúspěšná přihlášení k jednomu e-mailu se počítají přes všechny IP.
    kody = [_prihlaseni(c, f"203.0.113.{i}") for i in range(11)]
    assert kody == [401] * 10 + [429]
    assert _prihlaseni(c, "203.0.113.200", CREDS["password"]) == 429  # i se správným heslem
    assert c.post("/api/auth/login", json={"email": "jiny@example.com", "password": "x" * 12},
                  headers={"X-Forwarded-For": "203.0.113.201"}).status_code == 401
    nacti_nastaveni.cache_clear()


def test_reset_hesla_limit_na_cilovou_adresu(monkeypatch, url_testovaci_db, relace_db):
    from fastapi.testclient import TestClient

    from app.deps import OMEZOVACE
    from app.main import vytvor_aplikaci

    monkeypatch.setenv("APP_TRUSTED_PROXIES", "testclient")
    nacti_nastaveni.cache_clear()
    for o in OMEZOVACE:
        o.vynuluj()
    c = TestClient(vytvor_aplikaci(), headers={"X-Requested-With": "fetch"})
    c.post("/api/auth/register", json=CREDS, headers={"X-Forwarded-For": "198.51.100.1"})
    for i in range(5):  # každý pokus z jiné IP: limit podle IP nezabere, limit podle adresy ano
        resp = c.post("/api/auth/password-reset/request", json={"email": CREDS["email"]},
                      headers={"X-Forwarded-For": f"203.0.113.{i}"})
        assert resp.status_code == 204
    assert relace_db.scalar(select(func.count()).select_from(AuthToken).where(AuthToken.kind == "reset")) == 3
    nacti_nastaveni.cache_clear()


def test_znovu_poslani_overeni_limit_na_adresu(klient):
    from app.deps import mail_limiter

    assert klient.post("/api/auth/register", json=CREDS).status_code == 201  # 1. ověřovací mail
    kody = []
    for _ in range(3):
        mail_limiter.vynuluj()  # obejde limit podle IP (jako rotace IP)
        kody.append(klient.post("/api/auth/verify/resend").status_code)
    assert kody == [204, 204, 429]
