"""Předplatné per loterie: migrace, přístup, ceník, objednávka, webhook, administrace cen."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
import stripe
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app import stripe_api
from app.billing import zpracuj_udalost
from app.config import nacti_nastaveni
from app.db import ted_utc
from app.deps import ma_pristup, pristupne_hry, vyzaduj_pristup_ke_hre
from app.games import GAMES
from app.models import Price, Subscription, User
from tests.falesny_stripe import FalesnyStripe

NOW = datetime(2026, 12, 19, 12, 0)
CREDS = {"email": "admin@example.com", "password": "correct horse battery"}
SOUHLAS = {"accept_terms": True, "waive_withdrawal": True}


def _uzivatel(db, email="p@example.com"):
    user = User(email=email, password_hash="x")
    db.add(user)
    db.commit()
    return user


def _predplatne(db, user, product, days=7, **kw):
    db.add(Subscription(user_id=user.id, product=product, plan=kw.pop("plan", "weekly"), status="active",
                        valid_until=NOW + timedelta(days=days), **kw))
    db.commit()
    db.refresh(user)


def _udalost(kind, obj):
    return {"type": kind, "data": {"object": obj}}


@pytest.fixture()
def spravce(monkeypatch, url_testovaci_db):
    monkeypatch.setenv("APP_ADMIN_EMAILS", CREDS["email"])
    nacti_nastaveni.cache_clear()
    yield
    nacti_nastaveni.cache_clear()


def _prihlas(klient, db, creds=CREDS):
    assert klient.post("/api/auth/register", json=creds).status_code == 201
    user = db.scalars(select(User).where(User.email == creds["email"])).one()
    user.email_verified_at = ted_utc()
    db.commit()
    return user


def test_klient_stripe_ma_pevnou_verzi_api():
    klient = stripe_api.stripe_klient("sk_test_x")
    assert isinstance(klient, stripe.StripeClient)
    assert klient._requestor._options.stripe_version == stripe_api.STRIPE_API_VERZE


def test_migrace_prevede_predplatne_na_balicek(url_testovaci_db):
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    from app.db import nacti_engine

    root = Path(__file__).resolve().parents[1]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    with nacti_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(cfg, "0001")
    with nacti_engine().begin() as conn:
        conn.execute(text("INSERT INTO users (id, email, password_hash, created_at) VALUES (1, 'a@b.cz', 'x', now())"))
        conn.execute(text("INSERT INTO subscriptions (user_id, plan, status, updated_at) "
                          "VALUES (1, 'monthly', 'active', now())"))
    command.upgrade(cfg, "0002")
    with nacti_engine().begin() as conn:
        assert conn.execute(text("SELECT product FROM subscriptions")).scalars().all() == ["vse"]
        conn.execute(text("INSERT INTO subscriptions (user_id, product, plan, status, updated_at) "
                          "VALUES (1, 'maxa', 'weekly', 'active', now())"))
    with pytest.raises(Exception), nacti_engine().begin() as conn:  # noqa: B017
        conn.execute(text("INSERT INTO subscriptions (user_id, product, plan, status, updated_at) "
                          "VALUES (1, 'maxa', 'weekly', 'active', now())"))
    command.downgrade(cfg, "0001")
    with nacti_engine().begin() as conn:
        assert conn.execute(text("SELECT plan FROM subscriptions")).scalars().all() == ["monthly"]
    command.upgrade(cfg, "head")


def test_pristup_ke_hre_a_balicek(relace_db):
    user = _uzivatel(relace_db)
    assert not ma_pristup(user, "maxa", NOW) and pristupne_hry(user, NOW) == []
    _predplatne(relace_db, user, "maxa")
    assert ma_pristup(user, "maxa", NOW) and not ma_pristup(user, "sportka", NOW)
    assert pristupne_hry(user, NOW) == ["maxa"]
    assert not ma_pristup(user, "maxa", NOW + timedelta(days=8))  # vypršelo
    _predplatne(relace_db, user, "vse", days=1)
    assert ma_pristup(user, "sportka", NOW) and pristupne_hry(user, NOW) == list(GAMES)
    assert pristupne_hry(user, NOW + timedelta(days=2)) == ["maxa"]


def test_zavislost_pristupu_ke_hre(klient, relace_db):
    app = FastAPI()

    @app.get("/hra/{slug}")
    def hra(slug: str, _u=Depends(vyzaduj_pristup_ke_hre)):
        return {"ok": slug}

    user = _prihlas(klient, relace_db, {"email": "u@example.com", "password": CREDS["password"]})
    c = TestClient(app, cookies=dict(klient.cookies))
    assert TestClient(app).get("/hra/maxa").status_code == 401
    assert c.get("/hra/maxa").status_code == 402
    relace_db.add(Subscription(user_id=user.id, product="maxa", plan="weekly", status="active",
                               valid_until=ted_utc() + timedelta(days=1)))
    relace_db.commit()
    assert c.get("/hra/maxa").json() == {"ok": "maxa"}
    assert c.get("/hra/sportka").status_code == 402
    assert c.get("/hra/neznama").status_code == 404


def test_webhook_predplatneho_per_produkt(relace_db):
    user = _uzivatel(relace_db)
    _predplatne(relace_db, user, "maxa")  # týdenní přístup ke Maxe zůstane nedotčený
    relace_db.add(Price(product="eurojackpot", plan="monthly", amount_czk=99, stripe_price_id="price_ej",
                        stripe_product_id="prod_ej"))
    relace_db.commit()
    meta = {"user_id": str(user.id), "product": "vse", "plan": "quarterly"}  # metadata se ignorují
    end = int(datetime(2027, 1, 19).timestamp())
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.created", {
        "id": "sub_9", "status": "active", "customer": "cus_9", "metadata": meta,
        "items": {"data": [{"current_period_end": end, "price": {"id": "price_ej", "product": "prod_ej",
                                                                  "recurring": {"interval": "month"}}}]}}), now=NOW)
    relace_db.refresh(user)
    subs = {s.product: s for s in user.subscriptions}
    assert set(subs) == {"maxa", "eurojackpot"} and subs["eurojackpot"].plan == "monthly"
    assert subs["eurojackpot"].stripe_subscription_id == "sub_9" and subs["eurojackpot"].je_aktivni(NOW)
    assert subs["maxa"].stripe_subscription_id is None
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.deleted", {
        "id": "sub_9", "status": "canceled", "customer": "cus_9", "metadata": meta}), now=NOW)
    assert subs["eurojackpot"].status == "canceled" and subs["maxa"].je_aktivni(NOW)


def test_overeni_objednavky(klient, relace_db, monkeypatch):
    user = _prihlas(klient, relace_db)
    post = lambda **kw: klient.post("/api/billing/checkout", json={**SOUHLAS, **kw})  # noqa: E731
    assert post(product="nope", plan="weekly").status_code == 400
    assert post(product="maxa", plan="yearly").status_code == 400
    assert post(product="maxa", plan="weekly").json()["detail"] == "Tento tarif není v nabídce."
    relace_db.add_all([Price(product="maxa", plan="weekly", amount_czk=49, active=True),
                       Price(product="vse", plan="monthly", amount_czk=290, active=False)])
    relace_db.commit()
    assert post(product="vse", plan="monthly").status_code == 400  # neaktivní cena
    assert post(product="maxa", plan="weekly").status_code == 503  # bez Stripe klíče
    fake = FalesnyStripe(monkeypatch)
    resp = post(product="maxa", plan="weekly")
    assert resp.status_code == 200 and resp.json()["url"].startswith("https://stripe.test/")
    session = fake.jen("checkout.create")[0][1]
    assert session["mode"] == "payment" and session["metadata"]["product"] == "maxa"
    relace_db.expire_all()
    price_id = relace_db.scalars(select(Price).where(Price.product == "maxa")).one().stripe_price_id
    assert price_id and session["line_items"][0]["price"] == price_id  # cena uložená bez klíče se doplní
    assert "?hra=maxa#checkout=success" in session["success_url"]
    relace_db.add(Subscription(user_id=user.id, product="maxa", plan="monthly", status="active",
                               stripe_subscription_id="sub_1", valid_until=ted_utc() + timedelta(days=30)))
    relace_db.commit()
    assert post(product="maxa", plan="weekly").status_code == 409


def test_cenik_a_ja(klient, relace_db):
    relace_db.add_all([Price(product="maxa", plan="monthly", amount_czk=99, active=True),
                       Price(product="maxa", plan="weekly", amount_czk=39, active=True),
                       Price(product="sportka", plan="weekly", amount_czk=59, active=True),
                       Price(product="vse", plan="monthly", amount_czk=290, active=True),
                       Price(product="vse", plan="weekly", amount_czk=1, active=False)])
    relace_db.commit()
    data = klient.get("/api/billing/prices?product=maxa").json()
    assert [(p["product"], p["plan"], p["amount_czk"]) for p in data["prices"]] == [
        ("maxa", "weekly", 39), ("maxa", "monthly", 99), ("vse", "monthly", 290)]
    assert data["prices"][0]["product_name"] == GAMES["maxa"].name and not data["prices"][0]["recurring"]
    assert klient.get("/api/billing/prices?product=keno").json()["prices"][0]["product"] == "vse"
    assert klient.get("/api/billing/prices?product=nope").status_code == 404

    user = _prihlas(klient, relace_db, {"email": "u@example.com", "password": CREDS["password"]})
    me = klient.get("/api/auth/me").json()
    assert me["pro"] is False and me["pristup"] == [] and me["predplatna"] == []
    relace_db.add(Subscription(user_id=user.id, product="sportka", plan="weekly", status="active",
                               valid_until=ted_utc() + timedelta(days=3)))
    relace_db.commit()
    me = klient.get("/api/auth/me").json()
    assert me["pro"] is True and me["pristup"] == ["sportka"] and not me["can_manage_billing"]
    p = me["predplatna"][0]
    assert p["product"] == "sportka" and p["plan"] == "weekly" and p["status"] == "active" and p["active"]
    assert p["valid_until"].endswith("Z")


def test_admin_ceny_bez_stripe(klient, relace_db, spravce):
    assert klient.get("/api/admin/prices").status_code == 401
    _prihlas(klient, relace_db)
    data = klient.get("/api/admin/prices").json()
    assert data["stripe"] is False and data["prices"] == []
    assert {"product": "vse", "name": "Všechny loterie"} in data["products"]
    body = [{"product": "maxa", "plan": "weekly", "amount_czk": 49, "active": True},
            {"product": "vse", "plan": "quarterly", "amount_czk": 690, "active": False}]
    res = klient.put("/api/admin/prices", json=body).json()["results"]
    assert all(r["ok"] for r in res) and "bez Stripe" in res[0]["stripe"]
    rows = {(r["product"], r["plan"]): r for r in klient.get("/api/admin/prices").json()["prices"]}
    assert rows[("maxa", "weekly")]["amount_czk"] == 49 and not rows[("vse", "quarterly")]["active"]
    assert klient.put("/api/admin/prices", json=[{**body[0], "product": "nope"}]).status_code == 400
    assert klient.put("/api/admin/prices", json=[{**body[0], "plan": "yearly"}]).status_code == 400
    assert klient.put("/api/admin/prices", json=[{**body[0], "amount_czk": 0}]).status_code == 422
    assert klient.put("/api/admin/prices", json=[body[0], body[0]]).status_code == 400


def test_admin_ceny_synchronizace_stripe(klient, relace_db, spravce, monkeypatch):
    _prihlas(klient, relace_db)
    fake = FalesnyStripe(monkeypatch)
    body = [{"product": "maxa", "plan": "weekly", "amount_czk": 49, "active": True},
            {"product": "maxa", "plan": "quarterly", "amount_czk": 249, "active": True}]
    res = klient.put("/api/admin/prices", json=body).json()["results"]
    assert all(r["ok"] for r in res)
    assert len(fake.jen("product.create")) == 1  # jeden Stripe Product na produkt
    weekly, quarterly = (c[1] for c in fake.jen("price.create"))
    assert weekly["currency"] == "czk" and weekly["unit_amount"] == 4900 and "recurring" not in weekly
    assert quarterly["recurring"] == {"interval": "month", "interval_count": 3}
    old = relace_db.scalars(select(Price).where(Price.plan == "weekly")).one().stripe_price_id

    res = klient.put("/api/admin/prices", json=[{**body[0], "amount_czk": 59}, body[1]]).json()["results"]
    assert res[1]["stripe"] == "beze změny" and len(fake.jen("price.create")) == 3
    assert fake.jen("price.modify") == [("price.modify", old, {"active": False})]
    relace_db.expire_all()
    assert relace_db.scalars(select(Price).where(Price.plan == "weekly")).one().stripe_price_id != old

    def selze(params=None, options=None):
        raise stripe.APIConnectionError("down")

    monkeypatch.setattr(fake.v1.prices, "create", selze)
    res = klient.put("/api/admin/prices", json=[{**body[0], "amount_czk": 79}]).json()["results"]
    assert res[0]["ok"] is False
    relace_db.expire_all()
    assert relace_db.scalars(select(Price).where(Price.plan == "weekly")).one().amount_czk == 59


def test_smazani_uctu_zrusi_vsechna_predplatna_ve_stripe(klient, relace_db, monkeypatch):
    user = _prihlas(klient, relace_db, {"email": "u@example.com", "password": CREDS["password"]})
    user.stripe_customer_id = "cus_u"
    uid = user.id
    relace_db.add(Subscription(user_id=uid, product="maxa", plan="monthly", status="active",
                               stripe_subscription_id="sub_a", valid_until=ted_utc() + timedelta(days=9)))
    relace_db.commit()
    fake = FalesnyStripe(monkeypatch)
    # Ve Stripe jsou i předplatná, o kterých databáze neví (souběžné objednávky).
    fake.seznamy["subscription"] = [SimpleNamespace(id="sub_a", status="active"),
                                    SimpleNamespace(id="sub_x", status="past_due"),
                                    SimpleNamespace(id="sub_old", status="canceled")]
    fake.seznamy["checkout"] = [SimpleNamespace(id="cs_open")]
    fake.chyby["subscription.cancel"] = stripe.APIConnectionError("down")
    resp = klient.request("DELETE", "/api/auth/me", json={"password": CREDS["password"]})
    assert resp.status_code == 502 and "beze změny" in resp.json()["detail"]
    relace_db.expire_all()
    assert relace_db.get(User, uid) is not None  # při chybě Stripe se účet nesmaže
    assert klient.get("/api/auth/me").status_code == 200

    del fake.chyby["subscription.cancel"]
    fake.volani.clear()
    resp = klient.request("DELETE", "/api/auth/me", json={"password": CREDS["password"]})
    assert resp.status_code == 204
    assert fake.jen("subscription.list")[0][1] == {"customer": "cus_u", "status": "all", "limit": 100}
    assert sorted(v[1] for v in fake.jen("subscription.cancel")) == ["sub_a", "sub_x"]
    assert fake.jen("checkout.expire") == [("checkout.expire", "cs_open")]
    assert fake.jen("customer.delete") == [("customer.delete", "cus_u")]
    relace_db.expire_all()
    assert relace_db.get(User, uid) is None and relace_db.scalars(select(Subscription)).first() is None


def test_smazani_uctu_bez_zakaznika_stripe_nevola(klient, relace_db, monkeypatch):
    _prihlas(klient, relace_db, {"email": "u@example.com", "password": CREDS["password"]})
    fake = FalesnyStripe(monkeypatch)
    assert klient.request("DELETE", "/api/auth/me", json={"password": CREDS["password"]}).status_code == 204
    assert fake.volani == []
