from datetime import timedelta

from sqlalchemy import select

from app.analysis import spocitej_a_uloz
from app.db import ted_utc
from app.games import najdi_hru
from app.models import AuthToken, Price, Subscription, User

CREDS = {"email": "Tester@Example.com", "password": "correct horse battery"}


def _registruj(klient):
    resp = klient.post("/api/auth/register", json=CREDS)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_zdravi(klient):
    assert klient.get("/api/health").json() == {"status": "ok"}
    assert klient.get("/api/ready").status_code == 200


def test_csrf_hlavicka_je_povinna(klient):
    resp = klient.post("/api/auth/login", json=CREDS, headers={"X-Requested-With": ""})
    assert resp.status_code == 403


def test_registrace_prihlaseni_ja_odhlaseni(klient):
    me = _registruj(klient)
    assert me["email"] == "tester@example.com" and not me["verified"] and not me["pro"]
    assert klient.post("/api/auth/register", json=CREDS).status_code == 409
    klient.post("/api/auth/logout")
    assert klient.get("/api/auth/me").status_code == 401
    assert klient.post("/api/auth/login", json={**CREDS, "password": "wrong password!"}).status_code == 401
    assert klient.post("/api/auth/login", json=CREDS).status_code == 200
    assert klient.get("/api/auth/me").json()["email"] == "tester@example.com"


def test_kratke_heslo_odmitnuto(klient):
    assert klient.post("/api/auth/register", json={"email": "a@b.cz", "password": "short"}).status_code == 422


def test_zmena_hesla_zneplatni_starou_relaci(klient, relace_db):
    _registruj(klient)
    old_cookie = klient.cookies.get("session")
    user = relace_db.scalars(select(User)).one()
    user.password_hash = "changed"
    relace_db.commit()
    klient.cookies.set("session", old_cookie)
    assert klient.get("/api/auth/me").status_code == 401


def test_hry_a_verejne_statistiky(klient, relace_db, tahy_maxa):
    assert any(g["slug"] == "maxa" for g in klient.get("/api/games").json())
    assert klient.get("/api/games/maxa/stats").status_code == 404
    spocitej_a_uloz(relace_db, najdi_hru("maxa"))
    stats = klient.get("/api/games/maxa/stats").json()
    assert stats["draws_count"] == 300
    assert set(stats["slices"]) == {"all", "odpoledne", "vecer"}
    free = {k["klic"] for k in stats["slices"]["all"]["karty"]}
    assert free == {"nejcastejsi_cisla", "markovuv_retezec", "dny_v_tydnu"}  # data PRO zůstávají neveřejná
    assert len(klient.get("/api/games/maxa/draws?limit=5").json()) == 5
    assert klient.get("/api/games/nope/stats").status_code == 404


def test_pro_vyzaduje_aktivni_predplatne(klient, relace_db, tahy_maxa):
    spocitej_a_uloz(relace_db, najdi_hru("maxa"))
    assert klient.get("/api/games/maxa/pro").status_code == 401
    _registruj(klient)
    assert klient.get("/api/games/maxa/pro").status_code == 402
    user = relace_db.scalars(select(User)).one()
    relace_db.add(Subscription(user_id=user.id, plan="weekly", status="active",
                               valid_until=ted_utc() + timedelta(days=7)))
    relace_db.commit()
    pro = klient.get("/api/games/maxa/pro?slice=vecer").json()
    karty = {k["klic"]: k["data"] for k in pro["karty"]}
    assert pro["slice"] == "vecer" and len(karty["srovnavaci_tabulka"]["rows"]) == 49
    assert karty["zpetny_test"]["rules"] and "kalendar" not in karty  # kalendář jen u všech tahů


def test_objednavka_vyzaduje_overeny_mail_a_souhlas(klient, relace_db):
    _registruj(klient)
    assert klient.post("/api/billing/checkout", json={"product": "maxa", "plan": "weekly"}).status_code == 403
    token_row = relace_db.scalars(select(AuthToken)).one()
    # Surový token se jen posílá mailem; odkaz simulujeme vydáním známého tokenu.
    from app.security import novy_jednorazovy_token

    raw, digest = novy_jednorazovy_token()
    token_row.token_hash = digest
    relace_db.commit()
    assert klient.post("/api/auth/verify", json={"token": raw}).status_code == 200
    assert klient.post("/api/auth/verify", json={"token": raw}).status_code == 400  # jednorázový
    resp = klient.post("/api/billing/checkout", json={"product": "maxa", "plan": "weekly"})
    assert resp.status_code == 400  # chybí souhlas
    relace_db.add(Price(product="maxa", plan="weekly", amount_czk=78, active=True))
    relace_db.commit()
    resp = klient.post("/api/billing/checkout",
                       json={"product": "maxa", "plan": "weekly", "accept_terms": True, "waive_withdrawal": True})
    assert resp.status_code == 503  # Stripe v testech není nakonfigurovaný


def test_smazani_uctu(klient, relace_db):
    _registruj(klient)
    assert klient.request("DELETE", "/api/auth/me", json={"password": "nope"}).status_code == 401
    assert klient.request("DELETE", "/api/auth/me", json={"password": CREDS["password"]}).status_code == 204
    assert relace_db.scalars(select(User)).first() is None
