from datetime import datetime, timedelta

from app.billing import zpracuj_udalost
from app.config import nacti_nastaveni
from app.models import User

NOW = datetime(2026, 12, 19, 12, 0)


def _uzivatel(relace_db):
    user = User(email="b@example.com", password_hash="x")
    relace_db.add(user)
    relace_db.commit()
    return user


def _sub(user, product="vse"):
    return next(s for s in user.subscriptions if s.product == product)


def _udalost(kind, obj):
    return {"type": kind, "data": {"object": obj}}


def test_tydenni_pristup_je_jednorazovy_a_scita_se(relace_db):
    user = _uzivatel(relace_db)
    obj = {"id": "cs_1", "mode": "payment", "payment_status": "paid", "customer": "cus_1",
           "metadata": {"user_id": str(user.id), "plan": "weekly", "withdrawal_waiver_at": "2026-12-19T11:59:00"}}
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("checkout.session.completed", obj), now=NOW)
    sub = _sub(user)
    assert sub.status == "active" and sub.plan == "weekly"
    assert sub.valid_until == NOW + timedelta(days=7)
    assert sub.withdrawal_waiver_at == datetime(2026, 12, 19, 11, 59)
    assert user.stripe_customer_id == "cus_1"
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("checkout.session.completed", obj), now=NOW)
    assert sub.valid_until == NOW + timedelta(days=14)


def test_nezaplacena_objednavka_nic_neudeli(relace_db):
    user = _uzivatel(relace_db)
    obj = {"mode": "payment", "payment_status": "unpaid", "metadata": {"user_id": str(user.id), "plan": "weekly"}}
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("checkout.session.completed", obj), now=NOW)
    assert not _sub(user).je_aktivni(NOW)


def test_zivotni_cyklus_predplatneho(relace_db):
    user = _uzivatel(relace_db)
    meta = {"user_id": str(user.id), "plan": "monthly"}
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("checkout.session.completed", {
        "mode": "subscription", "subscription": "sub_1", "customer": "cus_2", "metadata": meta}), now=NOW)
    end = int(datetime(2027, 1, 19).timestamp())
    zpracuj_udalost(relace_db, nacti_nastaveni(), _udalost("customer.subscription.updated", {
        "id": "sub_1", "status": "active", "customer": "cus_2", "metadata": meta,
        "items": {"data": [{"current_period_end": end}]}}), now=NOW)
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


def test_webhook_s_platnym_podpisem_zpracuje_udalost(klient, relace_db, monkeypatch):
    import hashlib
    import hmac
    import json
    import time

    monkeypatch.setenv("APP_STRIPE_WEBHOOK_SECRET", "whsec_test")
    nacti_nastaveni.cache_clear()
    user = _uzivatel(relace_db)
    obj = {"id": "cs_9", "object": "checkout.session", "mode": "payment", "payment_status": "paid",
           "metadata": {"user_id": str(user.id), "product": "maxa", "plan": "weekly"}}
    body = json.dumps({"id": "evt_1", "object": "event", "type": "checkout.session.completed",
                       "data": {"object": obj}}).encode()
    ts = int(time.time())
    sig = hmac.new(b"whsec_test", f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    resp = klient.post("/api/billing/webhook", content=body, headers={"stripe-signature": f"t={ts},v1={sig}"})
    assert resp.status_code == 200 and resp.json() == {"received": True}
    relace_db.expire_all()
    assert _sub(user, "maxa").status == "active"
