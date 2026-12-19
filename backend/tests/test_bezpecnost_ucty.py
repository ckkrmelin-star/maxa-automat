"""Bezpečnost účtů: zneplatnění relace po odhlášení, klouzavé obnovení, cookie __Host-, jednorázové
tokeny, maily bez tokenů v logu, souběh u webhooku Stripe, validace parametrů karet, přístup k /pro."""
import logging
import threading
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import Nastaveni, nacti_nastaveni
from app.db import ted_utc
from app.models import AuthToken, Subscription, User
from app.security import novy_jednorazovy_token, vytvor_token_relace

CREDS = {"email": "user@example.com", "password": "correct horse battery"}


def _registruj(klient):
    assert klient.post("/api/auth/register", json=CREDS).status_code == 201
    return klient.cookies.get("session")


def test_odhlaseni_zneplatni_starou_cookie(klient):
    stara = _registruj(klient)
    assert klient.post("/api/auth/logout").status_code == 204
    klient.cookies.set("session", stara)
    assert klient.get("/api/auth/me").status_code == 401
    assert klient.post("/api/auth/login", json=CREDS).status_code == 200  # nové přihlášení funguje
    assert klient.get("/api/auth/me").status_code == 200


def test_odhlasit_vsude(klient):
    prvni = _registruj(klient)
    klient.post("/api/auth/login", json=CREDS)
    druha = klient.cookies.get("session")
    assert prvni != druha
    assert klient.post("/api/auth/logout-all").status_code == 204
    for cookie in (prvni, druha):
        klient.cookies.set("session", cookie)
        assert klient.get("/api/auth/me").status_code == 401


def test_klouzave_obnoveni_relace(klient, relace_db):
    _registruj(klient)
    user = relace_db.scalars(select(User)).one()
    s = nacti_nastaveni()
    skoro_prosla = vytvor_token_relace(user.id, user.password_hash, 0, s.jwt_secret, 1)
    klient.cookies.clear()
    klient.cookies.set("session", skoro_prosla)
    resp = klient.get("/api/auth/me")
    assert resp.status_code == 200 and "session=" in resp.headers["set-cookie"]
    nova = resp.cookies.get("session")
    assert nova and nova != skoro_prosla
    klient.cookies.clear()
    klient.cookies.set("session", nova)
    assert "set-cookie" not in klient.get("/api/auth/me").headers  # čerstvá relace se neobnovuje


def test_produkce_cookie_host_prefix_a_starsi_nazev(monkeypatch, url_testovaci_db, relace_db):
    from fastapi.testclient import TestClient

    from app.main import vytvor_aplikaci

    for k, v in {"APP_ENV": "prod", "APP_SMTP_HOST": "smtp.invalid", "APP_COOKIE_SECURE": "true",
                 "APP_PUBLIC_BASE_URL": "https://loterie.example"}.items():
        monkeypatch.setenv(k, v)
    nacti_nastaveni.cache_clear()
    monkeypatch.setattr("app.mailer.smtplib.SMTP", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    c = TestClient(vytvor_aplikaci(), base_url="https://loterie.example", headers={"X-Requested-With": "fetch"})
    resp = c.post("/api/auth/register", json=CREDS)
    cookie = resp.headers["set-cookie"]
    assert "__Host-session=" in cookie and "Secure" in cookie and "Path=/" in cookie and "Domain" not in cookie
    token = c.cookies.get("__Host-session")
    # Starší cookie `session` (před nasazením prefixu) platí a hned se vymění za __Host-session.
    c.cookies.clear()
    c.cookies.set("session", token)
    resp = c.get("/api/auth/me")
    assert resp.status_code == 200 and "__Host-session=" in resp.headers["set-cookie"]
    nacti_nastaveni.cache_clear()


def _token(relace_db, user, kind):
    raw, digest = novy_jednorazovy_token()
    relace_db.add(AuthToken(user_id=user.id, kind=kind, token_hash=digest, expires_at=ted_utc() + timedelta(hours=1)))
    relace_db.commit()
    return raw


def test_pouziti_tokenu_zneplatni_ostatni_stejneho_druhu(klient, relace_db):
    _registruj(klient)
    user = relace_db.scalars(select(User)).one()
    prvni, druhy, overeni = _token(relace_db, user, "reset"), _token(relace_db, user, "reset"), _token(
        relace_db, user, "verify")
    nove = {"password": "nove heslo 12345"}
    assert klient.post("/api/auth/password-reset/confirm", json={"token": prvni, **nove}).status_code == 200
    assert klient.post("/api/auth/password-reset/confirm", json={"token": prvni, **nove}).status_code == 400
    assert klient.post("/api/auth/password-reset/confirm", json={"token": druhy, **nove}).status_code == 400
    assert klient.post("/api/auth/verify", json={"token": overeni}).status_code == 200  # jiný druh platí


def test_prosly_token_neplati(klient, relace_db):
    _registruj(klient)
    user = relace_db.scalars(select(User)).one()
    raw = _token(relace_db, user, "verify")
    relace_db.execute(AuthToken.__table__.update().values(expires_at=ted_utc() - timedelta(seconds=1)))
    relace_db.commit()
    assert klient.post("/api/auth/verify", json={"token": raw}).status_code == 400


@pytest.mark.parametrize("env", ["prod", "dev"])
def test_mail_bez_smtp_nevypise_token_do_logu(caplog, env):
    from app.mailer import mail_obnovy_hesla

    settings = Nastaveni(env=env, smtp_host=None, public_base_url="https://loterie.example")
    with caplog.at_level(logging.DEBUG, logger="app.mailer"):
        mail_obnovy_hesla(settings, "alice@example.com", "TAJNY-TOKEN-123")
    text = caplog.text
    assert "nové heslo si nastavíte" not in text  # tělo mailu se nikdy neloguje
    if env == "prod":
        assert "TAJNY-TOKEN-123" not in text and "alice@example.com" not in text and "a***@example.com" in text
    else:
        assert "#reset=TAJNY-TOKEN-123" in text  # ve vývoji jen odkaz, aby šlo účet vyzkoušet


def test_soubezne_duplicitni_udalosti_stripe_se_zpracuji_jednou(url_testovaci_db):
    from app.billing import _zaber
    from app.db import nova_db_relace

    prvni, druha = nova_db_relace(), nova_db_relace()
    try:
        assert _zaber(prvni, "evt_souběh", "checkout.session.completed")
        vysledek = {}
        vlakno = threading.Thread(target=lambda: vysledek.setdefault("r", _zaber(druha, "evt_souběh", "x")))
        vlakno.start()
        vlakno.join(0.5)
        assert vlakno.is_alive()  # druhé doručení čeká na zámek unikátního klíče
        prvni.commit()
        vlakno.join(10)
        assert vysledek["r"] is False
    finally:
        prvni.close()
        druha.close()


def test_parametr_karty_odmitne_nan_a_nekonecno():
    from app.karty.zaklad import ChybaParametru, Parametr

    p = Parametr("prah", "float", 0.5, "Práh", min=0, max=1)
    for spatna in (float("nan"), float("inf"), float("-inf"), 10 ** 400):
        with pytest.raises(ChybaParametru):
            p.over(spatna)
    assert p.over(1) == 1.0
    with pytest.raises(ChybaParametru):
        Parametr("n", "int", 5, "Počet", min=1, max=10).over(float("inf"))


def test_predplatne_jedne_hry_neodemkne_pro_jine_hry(klient, relace_db):
    _registruj(klient)
    user = relace_db.scalars(select(User)).one()
    relace_db.add(Subscription(user_id=user.id, product="maxa", plan="weekly", status="active",
                               valid_until=ted_utc() + timedelta(days=7)))
    relace_db.commit()
    assert klient.get("/api/games/sportka/pro").status_code == 402
    assert klient.get("/api/games/maxa/pro").status_code in (200, 404)  # 404 = statistiky zatím nejsou
