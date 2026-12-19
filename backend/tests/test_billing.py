from datetime import datetime, timedelta

from app.billing import handle_event
from app.config import get_settings
from app.models import User

NOW = datetime(2026, 12, 19, 12, 0)


def _user(session):
    user = User(email="b@example.com", password_hash="x")
    session.add(user)
    session.commit()
    return user


def _event(kind, obj):
    return {"type": kind, "data": {"object": obj}}


def test_weekly_pass_is_one_time_and_stacks(session):
    user = _user(session)
    obj = {"id": "cs_1", "mode": "payment", "payment_status": "paid", "customer": "cus_1",
           "metadata": {"user_id": str(user.id), "plan": "weekly", "withdrawal_waiver_at": "2026-12-19T11:59:00"}}
    handle_event(session, get_settings(), _event("checkout.session.completed", obj), now=NOW)
    sub = user.subscription
    assert sub.status == "active" and sub.plan == "weekly"
    assert sub.valid_until == NOW + timedelta(days=7)
    assert sub.withdrawal_waiver_at == datetime(2026, 12, 19, 11, 59)
    assert user.stripe_customer_id == "cus_1"
    handle_event(session, get_settings(), _event("checkout.session.completed", obj), now=NOW)
    assert sub.valid_until == NOW + timedelta(days=14)


def test_unpaid_checkout_grants_nothing(session):
    user = _user(session)
    obj = {"mode": "payment", "payment_status": "unpaid", "metadata": {"user_id": str(user.id), "plan": "weekly"}}
    handle_event(session, get_settings(), _event("checkout.session.completed", obj), now=NOW)
    assert not user.subscription.is_active(NOW)


def test_subscription_lifecycle(session):
    user = _user(session)
    meta = {"user_id": str(user.id), "plan": "monthly"}
    handle_event(session, get_settings(), _event("checkout.session.completed", {
        "mode": "subscription", "subscription": "sub_1", "customer": "cus_2", "metadata": meta}), now=NOW)
    end = int(datetime(2027, 1, 19).timestamp())
    handle_event(session, get_settings(), _event("customer.subscription.updated", {
        "id": "sub_1", "status": "active", "customer": "cus_2", "metadata": meta,
        "items": {"data": [{"current_period_end": end}]}}), now=NOW)
    sub = user.subscription
    assert sub.stripe_subscription_id == "sub_1" and sub.is_active(NOW)
    assert sub.valid_until > datetime(2027, 1, 19)
    handle_event(session, get_settings(), _event("customer.subscription.deleted", {
        "id": "sub_1", "status": "canceled", "customer": "cus_2"}), now=NOW)
    assert sub.status == "canceled" and not sub.is_active(NOW)


def test_webhook_rejects_bad_signature(client, monkeypatch):
    monkeypatch.setenv("APP_STRIPE_WEBHOOK_SECRET", "whsec_test")
    get_settings.cache_clear()
    resp = client.post("/api/billing/webhook", content=b"{}", headers={"stripe-signature": "t=1,v1=bad"})
    assert resp.status_code == 400
