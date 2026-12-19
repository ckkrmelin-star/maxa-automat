"""Webhook Stripe: idempotence, produkt podle ceny (ne metadat), týdenní přístup a životní cyklus předplatného."""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.billing import zpracuj_udalost
from app.config import nacti_nastaveni
from app.db import ted_utc
from app.models import Price, StripeEvent, User
from tests.falesny_stripe import FalesnyStripe

NOW = datetime(2026, 12, 19, 12, 0)
MESICNI = {"interval": "month", "interval_count": 1}


@pytest.fixture()
def stripe_fake(monkeypatch, relace_db):
    """Falešný Stripe a ceny v databázi: maxa týdně/měsíčně, balíček měsíčně."""
    relace_db.add_all([
        Price(product="maxa", plan="weekly", amount_czk=39, stripe_price_id="price_mw", stripe_product_id="prod_m"),
        Price(product="maxa", plan="monthly", amount_czk=99, stripe_price_id="price_mm", stripe_product_id="prod_m"),
        Price(product="vse", plan="monthly", amount_czk=290, stripe_price_id="price_vm", stripe_product_id="prod_v"),
    ])
    relace_db.commit()
    return FalesnyStripe(monkeypatch)


def _uzivatel(relace_db):
    user = User(email="b@example.com", password_hash="x")
    relace_db.add(user)
    relace_db.commit()
    return user


def _sub(user, product="maxa"):
    return next(s for s in user.subscriptions if s.product == product)


def _udalost(kind, obj, event_id=None):
    return {"id": event_id, "type": kind, "data": {"object": obj}}


def _tydenni(fake, user, session_id="cs_1", price="price_mw", meta=None):
    fake.polozky[session_id] = [{"id": price, "product": "prod_m", "recurring": None}]
    return {"id": session_id, "mode": "payment", "payment_status": "paid", "customer": "cus_1",
            "metadata": meta or {"user_id": str(user.id), "plan": "weekly",
                                 "withdrawal_waiver_at": "2026-12-19T11:59:00"}}


def test_tydenni_pristup_se_pricte_jen_jednou_za_objednavku(relace_db, stripe_fake):
    user = _uzivatel(relace_db)
    obj = _tydenni(stripe_fake, user)
    akce = zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("checkout.session.completed", obj, "evt_1"), now=NOW)
    sub = _sub(user)
    assert sub.status == "active" and sub.plan == "weekly" and len(akce) == 1  # jeden potvrzovací mail
    assert sub.valid_until == NOW + timedelta(days=7)
    assert sub.withdrawal_waiver_at == datetime(2026, 12, 19, 11, 59)
    assert user.stripe_customer_id == "cus_1"
    # Opakované doručení téže události ani jiná událost téže objednávky nic nepřidají a mail nepošlou.
    for event_id, kind in (("evt_1", "checkout.session.completed"),
                           ("evt_2", "checkout.session.async_payment_succeeded")):
        assert zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost(kind, obj, event_id), now=NOW) == []
    relace_db.expire_all()
    assert _sub(user).valid_until == NOW + timedelta(days=7)
    # Druhá objednávka se přičte.
    zpracuj_udalost(relace_db, nacti_nastaveni(),
                    _udalost("checkout.session.completed", _tydenni(stripe_fake, user, "cs_2"), "evt_3"), now=NOW)
    assert _sub(user).valid_until == NOW + timedelta(days=14)
    assert relace_db.scalar(select(func.count()).select_from(StripeEvent)) == 5  # 3 události + 2 objednávky


def test_produkt_se_bere_z_ceny_ne_z_metadat(relace_db, stripe_fake):
    user = _uzivatel(relace_db)
    meta = {"user_id": str(user.id), "product": "vse", "plan": "quarterly"}
    zpracuj_udalost(relace_db, nacti_nastaveni(),
                    _udalost("checkout.session.completed", _tydenni(stripe_fake, user, meta=meta), "evt_1"), now=NOW)
    assert {s.product: s.plan for s in user.subscriptions} == {"maxa": "weekly"}


def test_neznama_cena_ani_chybejici_metadata_nedaji_pristup(relace_db, stripe_fake):
    user = _uzivatel(relace_db)
    obj = _tydenni(stripe_fake, user, price="price_cizi", meta={"user_id": str(user.id)})
    stripe_fake.polozky["cs_1"] = [{"id": "price_cizi", "product": "prod_cizi", "recurring": None}]
    udalost = _udalost("checkout.session.completed", obj, "e1")
    assert zpracuj_udalost(relace_db, nacti_nastaveni(), udalost, now=NOW) == []
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.created", {
        "id": "sub_1", "status": "active", "customer": "cus_1", "metadata": {"user_id": str(user.id)},
        "items": {"data": [{"current_period_end": int(datetime(2027, 1, 19).timestamp()),
                            "price": {"id": "price_cizi", "product": "prod_cizi", "recurring": MESICNI}}]}}), now=NOW)
    relace_db.refresh(user)
    assert user.subscriptions == []  # žádný výchozí balíček „vse“


def test_stara_cena_produktu_se_pozna_podle_stripe_productu(relace_db, stripe_fake):
    user = _uzivatel(relace_db)
    user.stripe_customer_id = "cus_1"
    relace_db.commit()
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.updated", {
        "id": "sub_1", "status": "active", "customer": "cus_1",
        "items": {"data": [{"current_period_end": int(datetime(2027, 1, 19).timestamp()),
                            "price": {"id": "price_stara", "product": "prod_v", "recurring": MESICNI}}]}}), now=NOW)
    relace_db.refresh(user)
    assert _sub(user, "vse").plan == "monthly" and _sub(user, "vse").stripe_subscription_id == "sub_1"


def test_zmena_tarifu_v_portalu_prevede_predplatne_na_novy_produkt(relace_db, stripe_fake):
    user = _uzivatel(relace_db)
    user.stripe_customer_id = "cus_2"
    relace_db.commit()
    end = int(datetime(2027, 1, 19).timestamp())

    def zmena(price, event_id):
        zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.updated", {
            "id": "sub_1", "status": "active", "customer": "cus_2",
            "items": {"data": [{"current_period_end": end, "price": {"id": price, "recurring": MESICNI}}]}},
            event_id), now=NOW)
        relace_db.refresh(user)

    zmena("price_vm", "evt_1")
    assert _sub(user, "vse").je_aktivni(NOW)
    zmena("price_mm", "evt_2")  # z balíčku na jednu loterii
    assert not _sub(user, "vse").je_aktivni(NOW) and _sub(user, "vse").stripe_subscription_id is None
    assert _sub(user, "maxa").je_aktivni(NOW) and _sub(user, "maxa").stripe_subscription_id == "sub_1"


def test_nezaplacena_objednavka_nic_neudeli(relace_db, stripe_fake):
    user = _uzivatel(relace_db)
    obj = {**_tydenni(stripe_fake, user), "payment_status": "unpaid"}
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("checkout.session.completed", obj, "e1"), now=NOW)
    assert user.subscriptions == []


def test_zivotni_cyklus_predplatneho(relace_db, stripe_fake):
    user = _uzivatel(relace_db)
    meta = {"user_id": str(user.id), "plan": "monthly"}
    stripe_fake.polozky["cs_s"] = [{"id": "price_mm", "product": "prod_m", "recurring": MESICNI}]
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("checkout.session.completed", {
        "id": "cs_s", "mode": "subscription", "subscription": "sub_1", "customer": "cus_2", "metadata": meta}), now=NOW)
    end = int(datetime(2027, 1, 19).timestamp())
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.updated", {
        "id": "sub_1", "status": "active", "customer": "cus_2", "metadata": meta,
        "items": {"data": [{"current_period_end": end, "price": {"id": "price_mm"}}]}}), now=NOW)
    sub = _sub(user)
    assert sub.stripe_subscription_id == "sub_1" and sub.je_aktivni(NOW)
    assert sub.valid_until > datetime(2027, 1, 19)
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.deleted", {
        "id": "sub_1", "status": "canceled", "customer": "cus_2"}), now=NOW)
    assert sub.status == "canceled" and not sub.je_aktivni(NOW)


def test_webhook_odmitne_spatny_podpis(klient, monkeypatch):
    monkeypatch.setenv("APP_STRIPE_WEBHOOK_SECRET", "whsec_test")
    nacti_nastaveni.cache_clear()
    resp = klient.post("/api/billing/webhook", content=b"{}", headers={"stripe-signature": "t=1,v1=bad"})
    assert resp.status_code == 400


def _podepsany(body: bytes) -> dict:
    ts = int(time.time())
    sig = hmac.new(b"whsec_test", f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return {"stripe-signature": f"t={ts},v1={sig}"}


def test_webhook_duplicitni_doruceni_je_no_op(klient, relace_db, stripe_fake, monkeypatch):
    monkeypatch.setenv("APP_STRIPE_WEBHOOK_SECRET", "whsec_test")
    nacti_nastaveni.cache_clear()
    maily = []
    monkeypatch.setattr("app.billing.mail_o_nakupu", lambda *a: maily.append(a))
    user = _uzivatel(relace_db)
    obj = {**_tydenni(stripe_fake, user, "cs_9"), "object": "checkout.session"}
    body = json.dumps({"id": "evt_1", "object": "event", "type": "checkout.session.completed",
                       "data": {"object": obj}}).encode()
    for _ in range(3):
        resp = klient.post("/api/billing/webhook", content=body, headers=_podepsany(body))
        assert resp.status_code == 200 and resp.json() == {"received": True}
    relace_db.expire_all()
    assert _sub(user).status == "active"
    assert abs(_sub(user).valid_until - (ted_utc() + timedelta(days=7))) < timedelta(minutes=1)
    assert len(maily) == 1 and maily[0][1] == "b@example.com"
